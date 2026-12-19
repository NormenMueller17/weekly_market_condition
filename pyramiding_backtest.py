"""Auswertung nach experiments/protokoll_nachkauf.md (Nachkaufen in Gewinner).

    python pyramiding_backtest.py

Teil A: Tages-OHLCV des heutigen Universums (.cache/gdr_ohlcv_10y.pkl), 10 Jahre.
Teil B: S&P-500-Mitglieder 2000–2026 (Caches aus pullback_backtest.py), nur Open/Close.
"""
from __future__ import annotations

import math
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from experiment_log import log_experiment

TD = 252
ROOT = Path(__file__).parent
VARIANTS = {  # name: (Einheit beim Einstieg, [(Schwelle, Zukauf), ...])
    "Basis": (1.0, []),
    "P": (0.5, [(0.05, 0.25), (0.10, 0.25)]),
    "P1": (1.0, [(0.10, 0.5), (0.20, 0.5)]),
    "P2": (0.5, [(0.10, 0.25), (0.20, 0.25)]),
}
THRESH = (0.05, 0.10, 0.20)
SUBS = (("2017-01-01", "2019-12-31"), ("2020-01-01", "2022-12-31"), ("2023-01-01", "2026-12-31"))


# ── Daten ────────────────────────────────────────────────────────────────────

def load_a():
    d = pickle.load(open(ROOT / ".cache" / "gdr_ohlcv_10y.pkl", "rb"))
    days = d["SPY"].index
    mats = {}
    for f in ("Open", "High", "Low", "Close", "Volume"):
        mats[f] = pd.DataFrame({t: df[f] for t, df in d.items() if f in df}).reindex(days)
    return mats, None


def load_b():
    import pullback_backtest as pb
    C, O, rf, member = pb.load()
    stocks = [t for t in C.columns if t not in pb.ETFS]
    mats = {"Open": O[stocks], "Close": C[stocks], "High": None, "Low": None, "Volume": None}
    return mats, member, C["SPY"]


def rf_series(days):
    yfi = pickle.load(open(ROOT / ".cache" / "indexkern" / "yf.pkl", "rb"))
    return (yfi["^IRX"] / 100).reindex(days).ffill().fillna(0.0)


# ── Signale ──────────────────────────────────────────────────────────────────

def signals(m: dict, spy: pd.Series, member: pd.DataFrame | None):
    C = m["Close"]
    s50, s150, s200 = (C.rolling(n, min_periods=n).mean() for n in (50, 150, 200))
    lo52 = C.rolling(252, min_periods=252).min()
    hi52 = C.rolling(252, min_periods=252).max()
    rs = (C / C.shift(252) - 1).rank(axis=1, pct=True) * 100
    brk = C > C.shift(1).rolling(50, min_periods=50).max()
    mkt = (spy > spy.rolling(200, min_periods=200).mean()).reindex(C.index).fillna(False).values[:, None]
    tmpl = ((C > s50) & (s50 > s150) & (s150 > s200) & (s200 > s200.shift(21))
            & (C >= 1.30 * lo52) & (C >= 0.75 * hi52) & (rs >= 70) & (C >= 5))
    sig = mkt & tmpl.values & brk.values
    if m["Volume"] is not None:
        V = m["Volume"]
        sig &= (V >= 1.4 * V.shift(1).rolling(50, min_periods=50).mean()).values
        H, L = m["High"], m["Low"]
        pc = C.shift(1)
        tr = pd.DataFrame(np.fmax(np.fmax((H - L).values, (H - pc).abs().values), (L - pc).abs().values),
                          index=C.index, columns=C.columns)
    else:
        tr = (C - C.shift(1)).abs()
    atr = tr.rolling(14, min_periods=14).mean()
    if member is not None:
        sig &= member.reindex(index=C.index, columns=C.columns, fill_value=False).values
    return sig, (atr / C).values, s50.values, rs.values


# ── Trades ───────────────────────────────────────────────────────────────────

def trades(m: dict, sig, atrp, s50, rs, intraday: bool) -> pd.DataFrame:
    Cm, Om = m["Close"].values, m["Open"].values
    Lm = m["Low"].values if intraday else None
    days = m["Close"].index
    n = len(days)
    out = []
    for i in range(Cm.shape[1]):
        col_c, col_o = Cm[:, i], Om[:, i]
        valid = np.flatnonzero(~np.isnan(col_c))
        if len(valid) == 0:
            continue
        last = valid[-1]
        busy = -1
        for t in np.flatnonzero(sig[:, i]):
            if t <= busy or t + 1 > last or np.isnan(col_o[t + 1]):
                continue
            e = col_o[t + 1]
            s = min(max(2.5 * atrp[t, i], 0.05), 0.15) if not np.isnan(atrp[t, i]) else 0.10
            stop = e * (1 - s)
            hit = {th: None for th in THRESH}     # Ausführungstag des Zukaufs
            pend_exit = False
            x_t, x_px, at_open = last, col_c[last], False
            d = t + 1
            while d <= last:
                o, c = col_o[d], col_c[d]
                if np.isnan(c) or np.isnan(o):
                    d += 1
                    continue
                if pend_exit:
                    x_t, x_px, at_open = d, o, True
                    break
                if intraday:
                    lo = Lm[d, i]
                    if d > t + 1 and o <= stop:
                        x_t, x_px, at_open = d, o, True
                        break
                    if not np.isnan(lo) and lo <= stop:
                        x_t, x_px = d, stop
                        break
                if c < s50[d, i] or (not intraday and c <= stop):
                    pend_exit = True
                else:
                    for th in THRESH:
                        if hit[th] is None and c >= e * (1 + th):
                            hit[th] = d + 1
                d += 1
            busy = x_t
            fills = {}
            for th, a in hit.items():
                if a is not None and (a < x_t or (a == x_t and not at_open)) and a <= last and not np.isnan(col_o[a]):
                    fills[th] = (a, col_o[a])
            out.append((t, i, t + 1, e, x_t, x_px, rs[t, i], fills))
    df = pd.DataFrame(out, columns=["sig_t", "i", "entry_t", "entry", "exit_t", "exit_px", "rs", "fills"])
    df["date"] = days[df["entry_t"].values]
    return df


def legs(row, variant):
    u0, adds = VARIANTS[variant]
    lg = [(u0, row.entry_t, row.entry)]
    for th, w in adds:
        if th in row.fills:
            a, px = row.fills[th]
            lg.append((w, a, px))
    return lg


def trade_ret(row, variant, c):
    return sum(w * (row.exit_px * (1 - c) / (px * (1 + c)) - 1) for w, _, px in legs(row, variant))


def trade_table(tr: pd.DataFrame, c: float) -> pd.DataFrame:
    for v in VARIANTS:
        tr[v] = [trade_ret(r, v, c) for r in tr.itertuples()]
    return tr


def paired(tr, v, a=None, z=None):
    d = tr
    if a:
        d = d[d["date"] >= a]
    if z:
        d = d[d["date"] <= z]
    diff = d[v] - d["Basis"]
    g = diff.groupby(d["date"].dt.to_period("M")).mean()
    t = g.mean() / g.std() * math.sqrt(len(g)) if len(g) > 1 else float("nan")
    return float(diff.mean()), float(t), len(d)


def pf(x: pd.Series) -> float:
    return float(x[x > 0].sum() / -x[x < 0].sum())


# ── Depot ────────────────────────────────────────────────────────────────────

def portfolio(m, tr: pd.DataFrame, variant: str, c: float, rf: pd.Series, slots=10, unit=0.10):
    C = m["Close"].ffill(limit=10).values
    days = m["Close"].index
    by_entry = {k: g.sort_values("rs", ascending=False) for k, g in tr.groupby("entry_t")}
    rfv = rf.values
    cash, pos, eq = 1.0, {}, []
    for d in range(len(days)):
        cash *= 1 + (rfv[d] - 0.001) / TD
        prev_eq = eq[-1] if eq else 1.0
        # Zukäufe
        for p in pos.values():
            for w, a, px in p["legs"][1:]:
                if a == d:
                    amt = min(w * unit * prev_eq, max(cash, 0.0))
                    if amt > 0:
                        cash -= amt
                        p["sh"] += amt / (px * (1 + c))
        # Einstiege
        if d in by_entry:
            for r in by_entry[d].itertuples():
                if len(pos) >= slots:
                    break
                if r.i in {p["i"] for p in pos.values()}:
                    continue
                lg = legs(r, variant)
                amt = min(lg[0][0] * unit * prev_eq, max(cash, 0.0))
                if amt <= 0:
                    break
                cash -= amt
                pos[r.Index] = {"i": r.i, "sh": amt / (r.entry * (1 + c)), "exit_t": r.exit_t,
                                "exit_px": r.exit_px, "legs": lg}
        # Ausstiege (nach Einstiegen: Stop am Einstiegstag möglich)
        for k in list(pos):
            p = pos[k]
            if p["exit_t"] == d:
                cash += p["sh"] * p["exit_px"] * (1 - c)
                del pos[k]
        val = sum(p["sh"] * C[d, p["i"]] for p in pos.values() if not np.isnan(C[d, p["i"]]))
        eq.append(cash + val)
    e = pd.Series(eq, index=days)
    return e.pct_change().fillna(0.0)


def stats(ret, rf):
    eq = (1 + ret).cumprod()
    yrs = len(ret) / TD
    ex = ret - rf.reindex(ret.index).fillna(0) / TD
    return {"cagr": float(eq.iloc[-1] ** (1 / yrs) - 1), "dd": float((eq / eq.cummax() - 1).min()),
            "sharpe": float(ex.mean() / ret.std() * math.sqrt(TD))}


def pline(name, s):
    return f"  {name:<22} {s['cagr']*100:6.1f}% p.a. | DD {s['dd']*100:6.1f}% | Sharpe {s['sharpe']:5.2f}"


def trade_summary(tr, label):
    print(f"\n  {label}: {len(tr)} Trades, Gewinner {(tr['Basis'] > 0).mean()*100:.0f}% (Basis)")
    for v in VARIANTS:
        x = tr[v]
        print(f"    {v:<6} Ø {x.mean()*100:+6.2f}% je Trade | Median {x.median()*100:+6.2f}% | PF {pf(x):4.2f}"
              f" | Summe {x.sum()*100:8.0f}%")
    for v in ("P", "P1", "P2"):
        dm, t, n = paired(tr, v)
        print(f"    Differenz {v} − Basis: {dm*100:+.2f}% je Trade, t {t:5.2f}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    checks, metrics = {}, {}

    print("=== Teil A: heutiges Universum, Tages-OHLCV ===")
    mA, _ = load_a()
    spyA = mA["Close"]["SPY"]
    for k in mA:
        if mA[k] is not None:
            mA[k] = mA[k].drop(columns="SPY")
    sig, atrp, s50, rs = signals(mA, spyA, None)
    trA = trade_table(trades(mA, sig, atrp, s50, rs, intraday=True), 0.0015)
    trA = trA[trA["date"] >= "2017-01-01"]
    trade_summary(trA, "Trades ab 2017")
    dm, t, n = paired(trA, "P")
    checks["1 A: P − Basis > 0, t ≥ 2"] = dm > 0 and t >= 2
    checks["2 A: PF P > PF Basis"] = pf(trA["P"]) > pf(trA["Basis"])
    metrics.update({"A_n": n, "A_diff": dm, "A_t": t, "A_pf_base": pf(trA["Basis"]), "A_pf_P": pf(trA["P"])})
    wins = 0
    for a, z in SUBS:
        dd_, tt, nn = paired(trA, "P", a, z)
        wins += dd_ > 0
        print(f"    Teilzeitraum {a[:4]}–{z[:4]}: Differenz {dd_*100:+.2f}%, t {tt:5.2f}, n {nn}")
    checks["5 A: Differenz > 0 in ≥ 2/3 Teilzeiträumen"] = wins >= 2

    rfA = rf_series(mA["Close"].index)
    start = mA["Close"].index.searchsorted(pd.Timestamp("2017-01-01"))
    print("\n  Depot (10 Plätze, ab 2017):")
    spy_s = stats(spyA.pct_change().fillna(0).iloc[start:], rfA)
    print(pline("SPY", spy_s))
    port = {}
    for v in VARIANTS:
        r = portfolio(mA, trA, v, 0.0015, rfA).iloc[start:]
        port[v] = stats(r, rfA)
        print(pline(v, port[v]))
    checks["3 A: Sharpe P ≥ Basis + 0,10"] = port["P"]["sharpe"] >= port["Basis"]["sharpe"] + 0.10
    checks["4 A: DD P nicht größer als Basis"] = port["P"]["dd"] >= port["Basis"]["dd"]
    checks["7 A: Rendite P über SPY"] = port["P"]["cagr"] > spy_s["cagr"]
    metrics.update({f"A_port_{v}": port[v] for v in port})
    metrics["A_spy"] = spy_s

    print("\n=== Teil B: S&P-500-Mitglieder 2000–2026 (nur Open/Close) ===")
    mB, member, spyB = load_b()
    sig, atrp, s50, rs = signals(mB, spyB, member)
    trB = trade_table(trades(mB, sig, atrp, s50, rs, intraday=False), 0.0010)
    trade_summary(trB, "Trades 2000–2026")
    dmB, tB, nB = paired(trB, "P")
    checks["6 B: P − Basis > 0, t ≥ 2"] = dmB > 0 and tB >= 2
    metrics.update({"B_n": nB, "B_diff": dmB, "B_t": tB})

    print("\n=== Bestehensgrenzen ===")
    for k in sorted(checks):
        print(f"  {'✅' if checks[k] else '❌'} {k}")
    passed = all(checks.values())
    print(f"  ⇒ {'BESTANDEN' if passed else 'NICHT BESTANDEN'} ({sum(checks.values())}/7)")
    log_experiment("pyramiding_backtest", params={"variants": {k: str(v) for k, v in VARIANTS.items()}},
                   metrics={**metrics, "checks": {k: bool(v) for k, v in checks.items()}, "passed": passed},
                   note="Protokoll experiments/protokoll_nachkauf.md")


if __name__ == "__main__":
    main()
