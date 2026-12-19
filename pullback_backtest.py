"""Auswertung nach experiments/protokoll_ruecksetzer.md (Strategie 3: Rücksetzer im Aufwärtstrend).

    python pullback_backtest.py [--refresh]

Teil A: 31 ETFs (ohne Überlebensverzerrung), 2001–2026.
Teil B: S&P-500-Mitglieder am jeweiligen Tag, 2000–2026, Kernzeitraum 2016–2026.
"""
from __future__ import annotations

import argparse
import math
import pickle
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from experiment_log import log_experiment

TD = 252
CACHE = Path(__file__).parent / ".cache" / "strategie3"
DL = CACHE / "download"
COMP_URL = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
            "S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv")
SE_URL = "https://raw.githubusercontent.com/fja05680/sp500/master/sp500_ticker_start_end.csv"
ETFS = ["SPY", "QQQ", "DIA", "IWM", "MDY", "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV",
        "XLY", "EWJ", "EWG", "EWU", "EWC", "EWA", "EWH", "EWS", "EWL", "EWQ", "EWI", "EWP", "EWN",
        "EWD", "EWW", "EWT", "EWY", "EWZ"]
SEED, N_PLACEBO = 42, 20


@dataclass(frozen=True)
class Cfg:
    slots: int = 10
    size: float = 0.10
    tc: float = 0.0010
    cash_fee: float = 0.0010
    borrow_spread: float = 0.01
    rsi_max: float = 10.0
    max_hold: int = 10
    idle_in_spy: bool = False


# ── Daten ────────────────────────────────────────────────────────────────────

def fetch(refresh: bool) -> None:
    import urllib.request
    DL.mkdir(parents=True, exist_ok=True)
    for url, name in ((COMP_URL, "components.csv"), (SE_URL, "ticker_start_end.csv")):
        if refresh or not (DL / name).exists():
            (DL / name).write_bytes(urllib.request.urlopen(url, timeout=60).read())
    if refresh or not (CACHE / "prices.pkl").exists():
        import yfinance as yf
        se = pd.read_csv(DL / "ticker_start_end.csv")
        se["end_date"] = se["end_date"].fillna("2099-12-31")
        tick = sorted(se[se["end_date"] >= "2000-01-01"]["ticker"].unique()) + ETFS
        data = {}
        for i in range(0, len(tick), 80):
            ch = tick[i:i + 80]
            yt = [t.replace(".", "-") for t in ch]
            df = yf.download(yt, start="1998-01-01", auto_adjust=True, progress=False, group_by="ticker")
            for t, y in zip(ch, yt):
                try:
                    sub = df[y][["Open", "Close"]].dropna()
                except KeyError:
                    continue
                if len(sub):
                    data[t] = sub
            time.sleep(2)
        pickle.dump(data, open(CACHE / "prices.pkl", "wb"))


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.DataFrame]:
    data = pickle.load(open(CACHE / "prices.pkl", "rb"))
    days = data["SPY"].index
    C = pd.DataFrame({t: d["Close"] for t, d in data.items()}).reindex(days)
    O = pd.DataFrame({t: d["Open"] for t, d in data.items()}).reindex(days)
    yfi = pickle.load(open(Path(__file__).parent / ".cache" / "indexkern" / "yf.pkl", "rb"))
    rf = (yfi["^IRX"] / 100).reindex(days).ffill().fillna(0.0)

    comp = pd.read_csv(DL / "components.csv")
    comp["date"] = pd.to_datetime(comp["date"])
    stocks = [t for t in C.columns if t not in ETFS]
    col = {t: j for j, t in enumerate(stocks)}
    rows = np.zeros((len(comp), len(stocks)), dtype=bool)
    for k, s in enumerate(comp["tickers"]):
        for t in s.split(","):
            j = col.get(t.strip())
            if j is not None:
                rows[k, j] = True
    pos = comp["date"].searchsorted(days, side="right") - 1
    mem = np.zeros((len(days), len(stocks)), dtype=bool)
    ok = pos >= 0
    mem[ok] = rows[pos[ok]]
    member = pd.DataFrame(mem, index=days, columns=stocks)
    return C, O, rf, member


# ── Indikatoren ──────────────────────────────────────────────────────────────

def rsi2(C: pd.DataFrame) -> pd.DataFrame:
    d = C.diff()
    up = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    r = 100 - 100 / (1 + up / dn)
    return r.where(dn > 0, 100.0).where(C.notna() & C.shift(1).notna())


@dataclass
class Universe:
    C: pd.DataFrame
    O: pd.DataFrame
    Cff: np.ndarray
    elig: np.ndarray
    sig: np.ndarray
    rsi: np.ndarray
    exit_ok: np.ndarray
    days: pd.DatetimeIndex
    names: list


def build(C: pd.DataFrame, O: pd.DataFrame, spy: pd.Series, member: pd.DataFrame | None,
          rsi_max: float) -> Universe:
    sma200 = C.rolling(200, min_periods=200).mean()
    sma5 = C.rolling(5, min_periods=5).mean()
    mkt = (spy > spy.rolling(200, min_periods=200).mean()).values[:, None]
    elig = mkt & (C > sma200).values & C.notna().values
    if member is not None:
        elig &= member.reindex(columns=C.columns, fill_value=False).values
    r = rsi2(C)
    sig = elig & (r < rsi_max).values
    return Universe(C, O, C.ffill(limit=10).values, elig, sig, r.values,
                    (C > sma5).values, C.index, list(C.columns))


def exit_matrix(u: Universe, max_hold: int) -> np.ndarray:
    """Ausstiegsindex je möglichem Einstieg (t, i): erster Schluss > SMA5, Datenende
    oder spätestens max_hold Tage – für Signale und Placebos dieselbe Regel."""
    n, m = u.exit_ok.shape
    stop = u.exit_ok | np.isnan(u.C.values)
    X = np.minimum(np.arange(n) + max_hold, n - 1)[:, None].repeat(m, axis=1)
    for k in range(max_hold, 0, -1):
        cond = np.zeros_like(stop)
        cond[:n - k] = stop[k:]
        X = np.where(cond, (np.arange(n) + k)[:, None], X)
    return X


# ── Signal-Ebene mit Placebo ─────────────────────────────────────────────────

def signal_level(u: Universe, cfg: Cfg, open_entry: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    Cv, Ov, Cff = u.C.values, u.O.values, u.Cff
    X = exit_matrix(u, cfg.max_hold)
    out = []
    for i in range(len(u.names)):
        busy = -1
        for t in np.flatnonzero(u.sig[:, i]):
            if t <= busy:
                continue
            x = X[t, i]
            busy = x
            h = x - t
            if open_entry:
                if t + 1 >= len(u.days) or np.isnan(Ov[t + 1, i]):
                    continue
                e_px = Ov[t + 1, i]
            else:
                e_px = Cv[t, i]
            r = Cff[x, i] / e_px - 1
            pool = np.flatnonzero(u.elig[t])
            if len(pool) == 0 or np.isnan(r):
                continue
            pick = rng.choice(pool, size=N_PLACEBO, replace=len(pool) < N_PLACEBO)
            xe = X[t, pick]                      # Placebo: eigene Ausstiegsregel
            if open_entry:
                base = Ov[min(t + 1, len(u.days) - 1), pick]
            else:
                base = Cv[t, pick]
            pr = Cff[xe, pick] / base - 1
            pr = pr[~np.isnan(pr)]
            if len(pr) == 0:
                continue
            out.append((u.days[t], u.names[i], h, r, pr.mean()))
    df = pd.DataFrame(out, columns=["date", "ticker", "hold", "ret", "placebo"])
    df["edge"] = df["ret"] - df["placebo"]
    return df


def edge_stats(df: pd.DataFrame, a=None, z=None) -> dict:
    d = df
    if a:
        d = d[d["date"] >= a]
    if z:
        d = d[d["date"] <= z]
    g = d.groupby("date")["edge"].mean()
    t = g.mean() / g.std() * math.sqrt(len(g)) if len(g) > 1 else float("nan")
    return {"n": len(d), "days": len(g), "edge": float(d["edge"].mean()), "edge_day": float(g.mean()),
            "t": float(t), "ret": float(d["ret"].mean()), "hit": float((d["ret"] > 0).mean()),
            "hold": float(d["hold"].mean())}


# ── Depot ────────────────────────────────────────────────────────────────────

def portfolio(u: Universe, cfg: Cfg, rf: pd.Series, spy_ret: pd.Series, start: str) -> dict:
    days = u.days
    s0 = days.searchsorted(pd.Timestamp(start))
    Cff = u.Cff
    rfv = rf.values
    spyv = spy_ret.fillna(0.0).values
    cash, pos = 1.0, {}           # i -> [entry_t, value]
    eq, expo, trades = [], [], []
    last_exit_day = {}
    for t in range(s0, len(days)):
        # 1) Bewertung
        for i, p in pos.items():
            prev, cur = Cff[t - 1, i], Cff[t, i]
            if not np.isnan(prev) and not np.isnan(cur):
                p[1] *= cur / prev
        if cfg.idle_in_spy:
            cash *= 1 + spyv[t] if cash > 0 else 1
        if cash < 0:
            cash *= 1 + (rfv[t] + cfg.borrow_spread) / TD
        elif not cfg.idle_in_spy:
            cash *= 1 + (rfv[t] - cfg.cash_fee) / TD
        # 2) Ausstiege
        side_cost = cfg.tc * (2 if cfg.idle_in_spy else 1)
        for i in list(pos):
            ent, val, _ = pos[i]
            k = t - ent
            ended = np.isnan(u.C.values[t, i])
            if k >= 1 and (u.exit_ok[t, i] or k >= cfg.max_hold or ended):
                cash += val * (1 - side_cost)
                trades.append((days[ent], u.names[i], k, val * (1 - side_cost) / pos[i][2] - 1))
                del pos[i]
                last_exit_day[i] = t
        # 3) Einstiege
        equity = cash + sum(p[1] for p in pos.values())
        free = cfg.slots - len(pos)
        if free > 0:
            cand = [i for i in np.flatnonzero(u.sig[t]) if i not in pos and last_exit_day.get(i) != t]
            cand.sort(key=lambda i: (u.rsi[t, i], u.names[i]))
            floor = -equity * (cfg.slots * cfg.size - 1) if cfg.slots * cfg.size > 1 else 0.0
            for i in cand[:free]:
                alloc = min(cfg.size * equity, cash - floor)
                if alloc <= 1e-6:
                    break
                cash -= alloc
                v = alloc * (1 - side_cost)
                pos[i] = [t, v, alloc]
        equity = cash + sum(p[1] for p in pos.values())
        eq.append(equity)
        expo.append(sum(p[1] for p in pos.values()) / equity)
    e = pd.Series(eq, index=days[s0:])
    ret = e.pct_change().fillna(e.iloc[0] - 1)
    tr = pd.DataFrame(trades, columns=["date", "ticker", "hold", "net"])
    return {"equity": e, "ret": ret, "expo": float(np.mean(expo)), "trades": tr}


def stats(ret: pd.Series, rf: pd.Series) -> dict:
    eq = (1 + ret).cumprod()
    yrs = len(ret) / TD
    ex = ret - rf.reindex(ret.index).fillna(0) / TD
    yr = (1 + ret).groupby(ret.index.year).prod() - 1
    return {"cagr": float(eq.iloc[-1] ** (1 / yrs) - 1), "dd": float((eq / eq.cummax() - 1).min()),
            "sharpe": float(ex.mean() / ret.std() * math.sqrt(TD)), "worst_year": float(yr.min())}


def pct(x):
    return f"{x * 100:6.1f}%"


def pline(name, s, extra=""):
    return (f"  {name:<36} {pct(s['cagr'])} p.a. | DD {pct(s['dd'])} | Sh {s['sharpe']:5.2f}"
            f" | schl. J {pct(s['worst_year'])}{extra}")


def eline(name, s):
    return (f"  {name:<36} n {s['n']:6d} | Vorteil {s['edge']*100:+6.2f}% je Signal | t {s['t']:5.2f}"
            f" | Ø Rendite {s['ret']*100:+5.2f}% | Treffer {s['hit']*100:4.0f}% | Ø {s['hold']:.1f} T")


def run_portfolio(u, cfg, rf, spy_ret, start, label):
    p = portfolio(u, cfg, rf, spy_ret, start)
    s = stats(p["ret"], rf)
    tr = p["trades"]
    yrs = len(p["ret"]) / TD
    extra = (f" | Invest. {p['expo']*100:3.0f}% | Trades/J {len(tr)/yrs:5.0f}"
             f" | Treffer {(tr['net'] > 0).mean()*100:3.0f}%")
    print(pline(label, s, extra))
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    fetch(args.refresh)
    C, O, rf, member = load()
    spy = C["SPY"]
    spy_ret = spy.pct_change()
    cfg = Cfg()
    checks, metrics = {}, {}

    # ── Teil A ──
    print("=== Teil A: 31 ETFs, 2001–2026 (ohne Überlebensverzerrung) ===")
    uA = build(C[ETFS], O[ETFS], spy, None, cfg.rsi_max)
    sA = signal_level(uA, cfg)
    sA = sA[sA["date"] >= "2001-01-01"]
    eA = edge_stats(sA)
    print(eline("Signale gesamt", eA))
    checks["1 A: Vorteil > 0, t ≥ 2"] = eA["edge_day"] > 0 and eA["t"] >= 2
    subs_ok = True
    for a, z in (("2001-01-01", "2008-12-31"), ("2009-01-01", "2017-12-31"), ("2018-01-01", None)):
        es = edge_stats(sA, a, z)
        print(eline(f"  {a[:4]}–{(z or '2026')[:4]}", es))
        subs_ok &= es["edge_day"] > 0
        metrics[f"A_edge_{a[:4]}"] = es["edge_day"]
    checks["2 A: Vorteil in 3/3 Teilzeiträumen"] = subs_ok
    sAo = signal_level(uA, cfg, open_entry=True)
    eAo = edge_stats(sAo[sAo["date"] >= "2001-01-01"])
    print(eline("Einstieg Folgetag-Eröffnung", eAo))
    checks["3 A: Vorteil > 0 bei Eröffnungs-Einstieg"] = eAo["edge_day"] > 0
    metrics.update({"A_edge": eA["edge_day"], "A_t": eA["t"], "A_n": eA["n"], "A_edge_open": eAo["edge_day"]})
    bA = stats(spy_ret.loc["2001-01-01":].fillna(0), rf)
    print(pline("SPY Buy & Hold 2001–", bA))
    sPA = run_portfolio(uA, cfg, rf, spy_ret, "2001-01-01", "Depot ETFs 2001–")
    metrics.update({"A_cagr": sPA["cagr"], "A_dd": sPA["dd"]})

    # ── Teil B ──
    print("\n=== Teil B: S&P-500-Mitglieder (Überlebensverzerrung zugunsten der Strategie) ===")
    stocks = [t for t in C.columns if t not in ETFS]
    uB = build(C[stocks], O[stocks], spy, member, cfg.rsi_max)
    sB = signal_level(uB, cfg)
    sB = sB[sB["date"] >= "2000-01-01"]
    eB = edge_stats(sB)
    eB16 = edge_stats(sB, "2016-01-01")
    print(eline("Signale 2000–2026", eB))
    for a, z in (("2000-01-01", "2007-12-31"), ("2008-01-01", "2015-12-31")):
        print(eline(f"  {a[:4]}–{z[:4]}", edge_stats(sB, a, z)))
    print(eline("  2016–2026 (Kern)", eB16))
    checks["4 B: Vorteil > 0, t ≥ 2"] = eB["edge_day"] > 0 and eB["t"] >= 2
    checks["5 B 2016+: Vorteil > 0, t ≥ 2"] = eB16["edge_day"] > 0 and eB16["t"] >= 2
    metrics.update({"B_edge": eB["edge_day"], "B_t": eB["t"], "B16_edge": eB16["edge_day"], "B16_t": eB16["t"]})

    b16 = stats(spy_ret.loc["2016-01-01":].fillna(0), rf)
    print(pline("SPY Buy & Hold 2016–", b16))
    p16 = run_portfolio(uB, cfg, rf, spy_ret, "2016-01-01", "Depot Aktien 2016–")
    checks["6 B 2016+: Rendite über SPY"] = p16["cagr"] > b16["cagr"]
    checks["7 B 2016+: DD nicht größer als SPY"] = p16["dd"] >= b16["dd"]
    metrics.update({"B16_cagr": p16["cagr"], "B16_dd": p16["dd"], "SPY16_cagr": b16["cagr"], "SPY16_dd": b16["dd"]})

    print("\n  -- nur Information --")
    b00 = stats(spy_ret.loc["2000-01-01":].fillna(0), rf)
    print(pline("SPY Buy & Hold 2000–", b00))
    run_portfolio(uB, cfg, rf, spy_ret, "2000-01-01", "Depot Aktien 2000–")
    run_portfolio(uB, replace(cfg, tc=0.002), rf, spy_ret, "2016-01-01", "Kosten 0,20 %/Seite 2016–")
    run_portfolio(uB, replace(cfg, idle_in_spy=True), rf, spy_ret, "2016-01-01", "freies Kapital in SPY 2016–")
    run_portfolio(uB, replace(cfg, slots=20), rf, spy_ret, "2016-01-01", "20 Plätze (2x Margin) 2016–")
    run_portfolio(uA, replace(cfg, idle_in_spy=True), rf, spy_ret, "2001-01-01", "ETFs, freies Kapital in SPY 2001–")

    print("\n=== Bestehensgrenzen ===")
    for k, v in checks.items():
        print(f"  {'✅' if v else '❌'} {k}")
    passed = all(checks.values())
    print(f"  ⇒ {'BESTANDEN' if passed else 'NICHT BESTANDEN'} ({sum(checks.values())}/7)")
    log_experiment("pullback_backtest", params=cfg.__dict__,
                   metrics={**metrics, "checks": {k: bool(v) for k, v in checks.items()}, "passed": passed},
                   note="Protokoll experiments/protokoll_ruecksetzer.md")


if __name__ == "__main__":
    main()
