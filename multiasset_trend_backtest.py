"""Auswertung nach experiments/protokoll_multiasset_trend.md (Strategie 2).

    python multiasset_trend_backtest.py

Monatlich: absoluter 12M-Trendfilter, Gewicht ∝ 1/σ63, Skalierung auf 12 % Ziel-Vola,
Engagement max. 100 %, Rest Geldmarkt. Handel Schluss t+1.
"""
from __future__ import annotations

import math
import pickle
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from experiment_log import log_experiment

TD = 252
ROOT = Path(__file__).parent
ETFS = ["SPY", "EFA", "EEM", "VNQ", "IEF", "TLT", "GLD", "DBC"]
A_START = "2007-03-01"
B_START = "1970-01-01"
A_SUBS = (("2007-2013", "2007-03-01", "2013-12-31"), ("2014-2019", "2014-01-01", "2019-12-31"),
          ("2020-heute", "2020-01-01", None))


@dataclass(frozen=True)
class Cfg:
    tvol: float = 0.12
    cap: float = 1.0
    trend: bool = True
    inv_vol: bool = True
    delay: int = 1
    tc: float = 0.0010
    cash_fee: float = 0.0010
    borrow_spread: float = 0.008
    fixed: tuple | None = None     # feste Gewichte (Benchmark), z. B. (("SPY", .6), ("IEF", .4))


# ── Daten ────────────────────────────────────────────────────────────────────

def load():
    etf = pickle.load(open(ROOT / ".cache" / "strategie2" / "etf.pkl", "rb"))
    yfi = pickle.load(open(ROOT / ".cache" / "indexkern" / "yf.pkl", "rb"))
    return etf, yfi


def part_a(etf, yfi):
    days = etf["SPY"].index
    R = pd.DataFrame({t: etf[t].reindex(days).pct_change(fill_method=None) for t in ETFS})
    rf = (yfi["^IRX"] / 100).reindex(days).ffill().fillna(0.0)
    return R, rf


def bond_returns(tnx: pd.Series) -> pd.Series:
    y = tnx / 100
    yp = y.shift(1)
    h = y / 2
    disc = (1 + h) ** -20
    price = (yp / 2) * (1 - disc) / h + disc
    return (price - 1 + yp / TD).iloc[1:]


def part_b(etf, yfi):
    gspc = yfi["^GSPC"]
    days = gspc.loc["1960-01-01":].index
    r_px = gspc.reindex(days).pct_change(fill_method=None)
    tr = yfi["^SP500TR"].reindex(days).pct_change(fill_method=None)
    us = r_px + 0.035 / TD
    us = us.where(days < pd.Timestamp("1988-01-05"), tr)
    R = pd.DataFrame({"US-Aktien": us})
    R["US-Anleihe 10J"] = bond_returns(etf["^TNX"]).reindex(days)
    for name, t, div in (("Nikkei", "^N225", 0.015), ("FTSE", "^FTSE", 0.035),
                         ("DAX", "^GDAXI", 0.0), ("Hang Seng", "^HSI", 0.035)):
        px = yfi[t]
        px = px.reindex(days.union(px.index)).ffill().reindex(days)
        px = px.where(days >= yfi[t].index[0])
        R[name] = px.pct_change(fill_method=None) + div / TD
    rf = (yfi["^IRX"] / 100).reindex(days).ffill().fillna(0.0)
    return R, rf


# ── Signal und Simulation ────────────────────────────────────────────────────

def targets(R: pd.DataFrame, rf: pd.Series, cfg: Cfg) -> dict[int, np.ndarray]:
    """Zielgewichte je Signaltag (Positionsindex) – letzter Handelstag des Monats."""
    idx = R.index
    ends = pd.Series(np.arange(len(idx)), index=idx).groupby(idx.to_period("M")).last().values
    Rv = R.values
    rfd = rf.values / TD
    out = {}
    for t in ends:
        if t < 252:
            continue
        if cfg.fixed:
            w = np.zeros(R.shape[1])
            for name, x in cfg.fixed:
                w[list(R.columns).index(name)] = x
            out[t] = w
            continue
        win = Rv[t - 251:t + 1]
        vwin = Rv[t - 62:t + 1]
        ok = ~np.isnan(win).any(axis=0) & ~np.isnan(vwin).any(axis=0)
        if not ok.any():
            continue
        mom = np.prod(1 + np.nan_to_num(win), axis=0) - 1
        cash = np.prod(1 + rfd[t - 251:t + 1]) - 1
        el = ok & (mom > cash) if cfg.trend else ok
        w = np.zeros(R.shape[1])
        if el.any():
            sig = np.nanstd(vwin[:, el], axis=0, ddof=1) * math.sqrt(TD)
            raw = 1 / sig if cfg.inv_vol else np.ones(el.sum())
            raw = raw / raw.sum()
            cov = np.cov(vwin[:, el], rowvar=False) * TD
            cov = np.atleast_2d(cov)
            sp = math.sqrt(float(raw @ cov @ raw))
            k = min(cfg.cap, cfg.tvol / sp) if sp > 0 else 0.0
            w[el] = raw * k
        out[t] = w
    return out


def simulate(R: pd.DataFrame, rf: pd.Series, cfg: Cfg) -> pd.DataFrame:
    tg = targets(R, rf, cfg)
    trade_on = {t + cfg.delay: w for t, w in tg.items() if t + cfg.delay < len(R)}
    Rv = np.nan_to_num(R.values)
    rfv = rf.values
    first = min(trade_on) if trade_on else len(R)
    h = np.zeros(R.shape[1])
    cash = 1.0
    eq, expo, turn_sum = [], [], 0.0
    for d in range(len(R)):
        h = h * (1 + Rv[d])
        cash *= 1 + ((rfv[d] - cfg.cash_fee) if cash >= 0 else (rfv[d] + cfg.borrow_spread)) / TD
        e = cash + h.sum()
        if d in trade_on:
            new = trade_on[d] * e
            to = np.abs(new - h).sum()
            turn_sum += to / e
            cash = e - new.sum() - cfg.tc * to
            h = new
            e = cash + h.sum()
        eq.append(e)
        expo.append(h.sum() / e)
    df = pd.DataFrame({"eq": eq, "expo": expo}, index=R.index).iloc[first:]
    df["ret"] = df["eq"].pct_change().fillna(0.0)
    df.attrs["turn_pa"] = turn_sum / (len(df) / TD)
    df.attrs["avg_w"] = pd.Series({R.columns[k]: np.mean([w[k] for w in tg.values()]) for k in range(R.shape[1])})
    return df


def stats(ret: pd.Series, rf: pd.Series) -> dict:
    eq = (1 + ret).cumprod()
    yrs = len(ret) / TD
    ex = ret - rf.reindex(ret.index).fillna(0) / TD
    yr = (1 + ret).groupby(ret.index.year).prod() - 1
    return {"cagr": float(eq.iloc[-1] ** (1 / yrs) - 1), "dd": float((eq / eq.cummax() - 1).min()),
            "sharpe": float(ex.mean() / ret.std() * math.sqrt(TD)), "worst_year": float(yr.min())}


def pline(name, s, extra=""):
    return (f"  {name:<34} {s['cagr']*100:6.1f}% p.a. | DD {s['dd']*100:6.1f}% | Sharpe {s['sharpe']:5.2f}"
            f" | schl. J {s['worst_year']*100:6.1f}%{extra}")


def run(R, rf, cfg, a, z=None):
    sim = simulate(R, rf, cfg)
    r = sim["ret"].loc[a:z]
    return stats(r, rf), sim


def bench(R, rf, col, a, z=None):
    return stats(R[col].fillna(0).loc[a:z], rf)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    etf, yfi = load()
    M = Cfg()
    checks, metrics = {}, {}

    # Teil A
    RA, rfA = part_a(etf, yfi)
    print(f"=== Teil A: acht ETFs, ab {A_START} ===")
    sb = bench(RA, rfA, "SPY", A_START)
    sm, sim = run(RA, rfA, M, A_START)
    s64, _ = run(RA, rfA, Cfg(fixed=(("SPY", 0.6), ("IEF", 0.4))), A_START)
    print(pline("SPY", sb))
    print(pline("60/40 SPY/IEF (Info)", s64))
    print(pline("M", sm, f" | Ø Engagement {sim['expo'].loc[A_START:].mean()*100:3.0f}% | Umschlag/J {sim.attrs['turn_pa']:.1f}"))
    print("  Ø Zielgewichte: " + ", ".join(f"{k} {v*100:.0f}%" for k, v in sim.attrs["avg_w"].items()))
    checks["1 A: Rendite über SPY"] = sm["cagr"] > sb["cagr"]
    checks["2 A: Sharpe +0,10"] = sm["sharpe"] >= sb["sharpe"] + 0.10
    checks["3 A: DD höchstens halb so groß"] = sm["dd"] >= 0.5 * sb["dd"]
    wins = 0
    for n, a, z in A_SUBS:
        s1, _ = run(RA, rfA, M, a, z)
        s2 = bench(RA, rfA, "SPY", a, z)
        wins += s1["cagr"] > s2["cagr"]
        print(f"  Teilzeitraum {n:<11} M {s1['cagr']*100:6.1f}% / DD {s1['dd']*100:6.1f}%   SPY {s2['cagr']*100:6.1f}% / DD {s2['dd']*100:6.1f}%")
        metrics[f"A_{n}_diff"] = s1["cagr"] - s2["cagr"]
    checks["4 A: Teilzeiträume ≥ 2/3"] = wins >= 2
    ss, _ = run(RA, rfA, replace(M, tc=0.002, delay=2), A_START)
    print(pline("M unter Stress", ss))
    checks["5 A: Stress über SPY"] = ss["cagr"] > sb["cagr"]
    metrics.update({"A_cagr": sm["cagr"], "A_dd": sm["dd"], "A_sharpe": sm["sharpe"],
                    "A_spy_cagr": sb["cagr"], "A_spy_dd": sb["dd"], "A_spy_sharpe": sb["sharpe"]})

    # Teil B
    RB, rfB = part_b(etf, yfi)
    print(f"\n=== Teil B: Langzeit-Ersatz (Aktien, Anleihen), ab {B_START} ===")
    sbB = bench(RB, rfB, "US-Aktien", B_START)
    smB, simB = run(RB, rfB, M, B_START)
    print(pline("US-Aktien", sbB))
    print(pline("M", smB, f" | Ø Engagement {simB['expo'].loc[B_START:].mean()*100:3.0f}%"))
    print("  Ø Zielgewichte: " + ", ".join(f"{k} {v*100:.0f}%" for k, v in simB.attrs["avg_w"].items()))
    checks["6 B: Sharpe +0,10 und DD ≤ halb"] = smB["sharpe"] >= sbB["sharpe"] + 0.10 and smB["dd"] >= 0.5 * sbB["dd"]
    checks["7 B: Rendite über US-Aktien"] = smB["cagr"] > sbB["cagr"]
    metrics.update({"B_cagr": smB["cagr"], "B_dd": smB["dd"], "B_sharpe": smB["sharpe"],
                    "B_us_cagr": sbB["cagr"], "B_us_dd": sbB["dd"], "B_us_sharpe": sbB["sharpe"]})

    print("\n=== Bestehensgrenzen ===")
    for k in sorted(checks):
        print(f"  {'✅' if checks[k] else '❌'} {k}")
    passed = all(checks.values())
    print(f"  ⇒ {'BESTANDEN' if passed else 'NICHT BESTANDEN'} ({sum(checks.values())}/7)")

    print("\n=== Varianten (nur Information) ===")
    for vn, cfg in (("gleichgewichtet", replace(M, inv_vol=False)),
                    ("ohne Trendfilter", replace(M, trend=False)),
                    ("Hebel bis 2,0, Ziel-Vola 20 %", replace(M, cap=2.0, tvol=0.20))):
        sa, _ = run(RA, rfA, cfg, A_START)
        sb2, _ = run(RB, rfB, cfg, B_START)
        print(pline(f"{vn} [A]", sa))
        print(pline(f"{vn} [B]", sb2))

    log_experiment("multiasset_trend_backtest", params=M.__dict__,
                   metrics={**metrics, "checks": {k: bool(v) for k, v in checks.items()}, "passed": passed},
                   note="Protokoll experiments/protokoll_multiasset_trend.md")


if __name__ == "__main__":
    main()
