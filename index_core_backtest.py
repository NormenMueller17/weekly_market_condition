"""Auswertung nach experiments/protokoll_indexkern.md (Strategie 1: Index-Kern).

    python index_core_backtest.py [--refresh]

Hauptvariante M: Engagement 0..200 % = Trendtor(SMA200 ±3 %) × min(2; 0,35 / σ20).
e <= 1: Index-ETF e + Geldmarkt; e > 1: 2x-ETF (e-1) + Index-ETF (2-e).
Signal Schluss t, Handel Schluss t+1, Rendite ab t+2.
"""
from __future__ import annotations

import argparse
import io
import math
import pickle
import sys
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from experiment_log import log_experiment

TD = 252
CACHE = Path(__file__).parent / ".cache" / "indexkern"
FF_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"
YF_TICKERS = ["^GSPC", "^SP500TR", "^IRX", "^VIX", "SSO", "SPY", "^GDAXI", "^N225", "^FTSE", "^HSI"]
PART_B = [  # name, ticker, Dividende p. a.
    ("DAX", "^GDAXI", 0.0),
    ("Nikkei 225", "^N225", 0.015),
    ("FTSE 100", "^FTSE", 0.035),
    ("Hang Seng", "^HSI", 0.035),
]
A_START = "1990-01-01"
A_SUBS = [("1990-2002", "1990-01-01", "2002-12-31"), ("2003-2014", "2003-01-01", "2014-12-31"),
          ("2015-heute", "2015-01-01", None)]
WARMUP = 250


@dataclass(frozen=True)
class Cost:
    fee_idx: float = 0.0009
    fee_2x: float = 0.0089
    cash_fee: float = 0.0010
    tc: float = 0.0010
    spread: float = 0.0   # wird kalibriert


@dataclass(frozen=True)
class Rule:
    tgt_vol: float = 0.35
    cap: float = 2.0
    band: float = 0.03
    sma: int = 200
    use_trend: bool = True
    vol_source: str = "s20"       # "s20" | "vix"
    gate: str = "sma"             # "sma" | "ampel"
    pullback_boost: bool = False
    weekly: bool = False
    reb_band: float = 0.10


# ── Daten ────────────────────────────────────────────────────────────────────

def _yf(t: str) -> pd.Series:
    import yfinance as yf
    df = yf.download(t, start="1920-01-01", auto_adjust=t in ("SSO", "SPY"), progress=False)
    s = df["Close"]
    s = s.iloc[:, 0] if isinstance(s, pd.DataFrame) else s
    return s.dropna()


def load(refresh: bool) -> tuple[dict, pd.DataFrame]:
    CACHE.mkdir(parents=True, exist_ok=True)
    f_yf = CACHE / "yf.pkl"
    if refresh or not f_yf.exists():
        pickle.dump({t: _yf(t) for t in YF_TICKERS}, open(f_yf, "wb"))
    raw = pickle.load(open(f_yf, "rb"))

    f_ff = CACHE / "F-F_Research_Data_Factors_daily.csv"
    if refresh or not f_ff.exists():
        import urllib.request
        data = urllib.request.urlopen(FF_URL, timeout=60).read()
        zipfile.ZipFile(io.BytesIO(data)).extractall(CACHE)
    rows = [l for l in f_ff.read_text(encoding="latin-1").splitlines()
            if l[:8].strip().isdigit() and len(l.split(",")) == 5]
    ff = pd.read_csv(io.StringIO("\n".join(rows)), header=None,
                     names=["d", "mkt_rf", "smb", "hml", "rf"])
    ff.index = pd.to_datetime(ff["d"].astype(str), format="%Y%m%d")
    return raw, ff[["mkt_rf", "rf"]] / 100.0


def frame_a(raw: dict) -> pd.DataFrame:
    px = raw["^GSPC"]
    tr = raw["^SP500TR"]
    d = pd.DataFrame({"px": px}).loc[tr.index[0]:]
    d["r"] = tr.reindex(d.index).pct_change()
    d["rf"] = (raw["^IRX"] / 100).reindex(d.index).ffill()
    d["vix"] = (raw["^VIX"] / 100).reindex(d.index)
    d["r_px"] = d["px"].pct_change()
    d = d.iloc[1:].dropna(subset=["r", "rf"])
    d.attrs["px_long"] = px      # volle Historie für die 200-Wochen-Linie der Marktampel
    return d


def frame_crsp(ff: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame(index=ff.index)
    d["r"] = ff["mkt_rf"] + ff["rf"]
    d["rf"] = ff["rf"] * TD
    d["px"] = (1 + d["r"]).cumprod()
    d["r_px"] = d["r"]
    d["vix"] = np.nan
    return d.loc[:"1960-12-31"]


def frame_intl(raw: dict, t: str, div: float) -> pd.DataFrame:
    px = raw[t]
    d = pd.DataFrame({"px": px})
    d["r_px"] = d["px"].pct_change()
    d["r"] = d["r_px"] + div / TD
    d["rf"] = 0.0
    d["vix"] = np.nan
    return d.iloc[1:]


# ── Signale ──────────────────────────────────────────────────────────────────

def _hyst(close: np.ndarray, ma: np.ndarray, band: float) -> np.ndarray:
    st, out = 0.0, np.zeros(len(close))
    for i, (c, m) in enumerate(zip(close, ma)):
        if not np.isnan(m):
            if c > m * (1 + band):
                st = 1.0
            elif c < m * (1 - band):
                st = 0.0
        out[i] = st if not np.isnan(m) else 0.0
    return out


def _to_weekly(s: pd.Series) -> pd.Series:
    """Wert am letzten Handelstag der Woche festhalten, bis zum nächsten Wochenschluss."""
    idx = s.index
    last = pd.Series(idx, index=idx).groupby(pd.Grouper(freq="W-FRI")).last().dropna()
    out = pd.Series(np.nan, index=idx)
    out.loc[last.values] = s.loc[last.values].values
    return out.ffill().fillna(0.0)


def ampel_factor(d: pd.DataFrame) -> pd.Series:
    """Marktampel aus zertifikate/ampel.py: GRÜN 1, GELB 0,5, ROT 0 — Wochenschluss."""
    wk = d.attrs.get("px_long", d["px"]).resample("W-FRI").last().dropna()
    vix = (d["vix"] * 100).resample("W-FRI").last().reindex(wk.index)
    ef, es = wk.ewm(span=10, adjust=False).mean(), wk.ewm(span=50, adjust=False).mean()
    ma = wk.rolling(200).mean()
    above = wk > ma.fillna(wk)
    ema_up = ef > es
    dist = (ef - es).abs() / es * 100
    red = (~ema_up).astype(int) + (~above).astype(int) + (vix >= 25).astype(int)
    green = ema_up & above & (vix <= 20) & (dist >= 1.0)
    f = pd.Series(0.5, index=wk.index)
    f[green] = 1.0
    f[red >= 2] = 0.0
    f[vix.isna()] = np.nan
    last = pd.Series(d.index, index=d.index).groupby(pd.Grouper(freq="W-FRI")).last().dropna()
    out = pd.Series(np.nan, index=d.index)
    out.loc[last.values] = f.reindex(last.index).values
    return out.ffill()


def target(d: pd.DataFrame, rule: Rule) -> pd.Series:
    px = d["px"]
    if rule.vol_source == "vix":
        sig = d["vix"]
    else:
        sig = d["r_px"].rolling(20).std() * math.sqrt(TD)
    e = (rule.tgt_vol / sig).clip(upper=rule.cap)
    if rule.gate == "ampel":
        gate = ampel_factor(d)
    elif rule.use_trend:
        gate = pd.Series(_hyst(px.values, px.rolling(rule.sma).mean().values, rule.band), index=d.index)
    else:
        gate = pd.Series(1.0, index=d.index)
    e = gate * e
    if rule.pullback_boost:
        dd63 = px / px.rolling(63).max() - 1
        boost = (gate > 0) & dd63.between(-0.15, -0.05) & (sig < 0.25)
        e = e.where(~boost, min(2.0, rule.cap))
    e = e.fillna(0.0)
    if rule.weekly:
        e = _to_weekly(e)
    return e


# ── Simulation ───────────────────────────────────────────────────────────────

def simulate(d: pd.DataFrame, e_tgt: pd.Series, rule: Rule, cost: Cost) -> pd.DataFrame:
    tgt = e_tgt.shift(1).fillna(0.0).values          # Handel Schluss t+1
    held = np.empty_like(tgt)
    cur, n_reb = 0.0, 0
    for i, t in enumerate(tgt):
        if (t == 0.0 and cur != 0.0) or (t > 0 and cur == 0.0) or abs(t - cur) > rule.reb_band:
            if t != cur:
                n_reb += 1
            cur = t
        held[i] = cur
    e = pd.Series(held, index=d.index)
    a = np.where(e <= 1, e, 2 - e)
    b = np.where(e <= 1, 0.0, e - 1)
    c = 1 - a - b
    a, b, c = (pd.Series(x, index=d.index) for x in (a, b, c))
    turn = a.diff().abs().fillna(a) + b.diff().abs().fillna(b)
    aw, bw, cw = a.shift(1).fillna(0.0), b.shift(1).fillna(0.0), c.shift(1).fillna(1.0)
    r, rf = d["r"], d["rf"]
    ret = (aw * (r - cost.fee_idx / TD)
           + bw * (2 * r - (rf + cost.spread) / TD - cost.fee_2x / TD)
           + cw * (rf - cost.cash_fee) / TD
           - turn * cost.tc)
    out = pd.DataFrame({"ret": ret, "e": e.shift(1).fillna(0.0), "b": bw})
    out.attrs["n_reb"] = n_reb
    return out


def bench(d: pd.DataFrame, cost: Cost) -> pd.Series:
    return d["r"] - cost.fee_idx / TD


def calibrate_spread(d: pd.DataFrame, sso: pd.Series, cost: Cost) -> tuple[float, float]:
    sso = sso.dropna()
    dd = d.loc[sso.index[1]:sso.index[-1]]
    real = sso.pct_change().reindex(dd.index).fillna(0.0)
    target_mult = (1 + real).prod()
    lo, hi = -0.05, 0.05
    for _ in range(60):
        m = (lo + hi) / 2
        syn = 2 * dd["r"] - (dd["rf"] + m) / TD - cost.fee_2x / TD
        if (1 + syn).prod() > target_mult:
            lo = m
        else:
            hi = m
    s = (lo + hi) / 2
    syn = 2 * dd["r"] - (dd["rf"] + s) / TD - cost.fee_2x / TD
    return s, float(np.corrcoef(syn, real)[0, 1])


# ── Kennzahlen ───────────────────────────────────────────────────────────────

def stats(ret: pd.Series, rf: pd.Series) -> dict:
    eq = (1 + ret).cumprod()
    yrs = len(ret) / TD
    ex = ret - rf / TD
    yr = (1 + ret).groupby(ret.index.year).prod() - 1
    return {"cagr": eq.iloc[-1] ** (1 / yrs) - 1,
            "dd": float((eq / eq.cummax() - 1).min()),
            "sharpe": float(ex.mean() / ret.std() * math.sqrt(TD)),
            "worst_year": float(yr.min()),
            "years": yrs}


def info(sim: pd.DataFrame, b: pd.Series) -> dict:
    diff = sim["ret"] - b
    yrs = len(sim) / TD
    return {"avg_e": float(sim["e"].mean()), "out": float((sim["e"] == 0).mean()),
            "lev_days": float((sim["b"] > 0).mean()),
            "reb_pa": sim.attrs.get("n_reb", 0) / yrs,
            "t_diff": float(diff.mean() / diff.std() * math.sqrt(len(diff)))}


def pct(x):
    return f"{x * 100:6.1f}%"


def line(name: str, s: dict, extra: dict | None = None) -> str:
    out = f"  {name:<34} {pct(s['cagr'])} p.a. | DD {pct(s['dd'])} | Sh {s['sharpe']:5.2f} | schl. J {pct(s['worst_year'])}"
    if extra:
        out += (f" | Ø e {extra['avg_e']:.2f} | raus {extra['out']*100:4.0f}% | 2x {extra['lev_days']*100:4.0f}%"
                f" | Umsch./J {extra['reb_pa']:4.1f} | t {extra['t_diff']:5.2f}")
    return out


def run(d, rule, cost, start=None, end=None, warmup=0):
    sim = simulate(d, target(d, rule), rule, cost)
    b = bench(d, cost)
    if warmup:
        sim, b = sim.iloc[warmup:], b.iloc[warmup:]
    n_reb_total = sim.attrs.get("n_reb", 0)
    full_len = len(d)
    sim = sim.loc[start:end] if start or end else sim
    b = b.loc[sim.index]
    sim.attrs["n_reb"] = n_reb_total * len(sim) / full_len
    rf = d["rf"].loc[sim.index]
    return stats(sim["ret"], rf), stats(b, rf), info(sim, b)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    raw, ff = load(args.refresh)

    cost0 = Cost()
    A = frame_a(raw)
    spread, corr = calibrate_spread(A, raw["SSO"], cost0)
    cost = replace(cost0, spread=spread)
    print(f"Kalibrierung SSO: Finanzierungsaufschlag {spread*100:.2f} % p.a. über T-Bill, Korrelation {corr:.4f}")

    M = Rule()
    checks = {}
    metrics = {"spread": spread}

    # Teil A
    print(f"\n=== Teil A: S&P 500 ab {A_START} ===")
    sm, sb, inf = run(A, M, cost, A_START)
    print(line("Buy & Hold", sb))
    print(line("M (Hauptvariante)", sm, inf))
    checks["1 Rendite +2 Pkt"] = sm["cagr"] - sb["cagr"] >= 0.02
    checks["2 DD nicht größer"] = sm["dd"] >= sb["dd"]
    checks["3 Sharpe +0,10"] = sm["sharpe"] - sb["sharpe"] >= 0.10
    metrics.update({"A_cagr": sm["cagr"], "A_bh_cagr": sb["cagr"], "A_dd": sm["dd"], "A_bh_dd": sb["dd"],
                    "A_sharpe": sm["sharpe"], "A_bh_sharpe": sb["sharpe"], "A_t": inf["t_diff"],
                    "A_avg_e": inf["avg_e"]})

    wins = 0
    for n, a0, z in A_SUBS:
        s1, s2, _ = run(A, M, cost, a0, z)
        wins += s1["cagr"] > s2["cagr"]
        print(f"  Teilzeitraum {n:<11} M {pct(s1['cagr'])} / DD {pct(s1['dd'])}   B&H {pct(s2['cagr'])} / DD {pct(s2['dd'])}")
        metrics[f"A_{n}_diff"] = s1["cagr"] - s2["cagr"]
    checks["4 Teilzeiträume ≥2/3"] = wins >= 2

    stress = replace(cost, spread=cost.spread + 0.01, tc=cost.tc * 2)
    ss, sb2, _ = run(A, M, stress, A_START)
    print(line("M unter Stress", ss))
    checks["5 Stress schlägt B&H"] = ss["cagr"] > sb2["cagr"]
    metrics["A_stress_cagr"] = ss["cagr"]

    # Teil B
    print("\n=== Teil B: unabhängige Märkte (Wertung nach 250 Tagen Vorlauf) ===")
    markets = [("US CRSP 1926-1960", frame_crsp(ff))] + [(n, frame_intl(raw, t, dv)) for n, t, dv in PART_B]
    rw = dw = 0
    for n, d in markets:
        s1, s2, inf = run(d, M, cost, warmup=WARMUP)
        rw += s1["cagr"] > s2["cagr"]
        dw += s1["dd"] >= s2["dd"]
        print(f" {n} ({d.index[WARMUP].year}-{d.index[-1].year})")
        print(line("Buy & Hold", s2))
        print(line("M", s1, inf))
        metrics[f"B_{n}_diff"] = s1["cagr"] - s2["cagr"]
        metrics[f"B_{n}_dd"] = s1["dd"]
        metrics[f"B_{n}_bh_dd"] = s2["dd"]
    checks["6 Rendite ≥4/5 Märkte"] = rw >= 4
    checks["7 DD ≥4/5 Märkte"] = dw >= 4
    metrics.update({"B_return_wins": rw, "B_dd_wins": dw})

    print("\n=== Bestehensgrenzen ===")
    for k, v in checks.items():
        print(f"  {'✅' if v else '❌'} {k}")
    passed = all(checks.values())
    print(f"  ⇒ {'BESTANDEN' if passed else 'NICHT BESTANDEN'} ({sum(checks.values())}/7)")

    # Varianten (nur Information)
    print("\n=== Varianten (nur Information) ===")
    variants = [
        ("V0 ohne Hebel (max 1,0)", replace(M, cap=1.0), True),
        ("V1 ohne Trendtor", replace(M, use_trend=False), True),
        ("V2 VIX statt σ20", replace(M, vol_source="vix"), False),
        ("V3 Marktampel statt Trendtor", replace(M, gate="ampel"), False),
        ("V4 Rücksetzer-Zuschlag", replace(M, pullback_boost=True), True),
        ("V5 Wochensignal", replace(M, weekly=True), True),
    ]
    for vn, r, in_b in variants:
        s1, _, inf = run(A, r, cost, A_START)
        print(line(f"{vn} [A]", s1, inf))
        metrics[f"{vn[:2]}_A_cagr"] = s1["cagr"]
        metrics[f"{vn[:2]}_A_dd"] = s1["dd"]
        if in_b:
            res = []
            for n, d in markets:
                s1, s2, _ = run(d, r, cost, warmup=WARMUP)
                res.append(f"{n.split()[0]} {s1['cagr']*100:+.1f}/{(s1['cagr']-s2['cagr'])*100:+.1f}/{s1['dd']*100:.0f}")
            print("      Teil B (Rendite / ggü. B&H / DD): " + " | ".join(res))

    log_experiment("index_core_backtest", params={"rule": M.__dict__, "cost": cost.__dict__},
                   metrics={**metrics, "checks": {k: bool(v) for k, v in checks.items()}, "passed": passed},
                   note="Protokoll experiments/protokoll_indexkern.md")


if __name__ == "__main__":
    main()
