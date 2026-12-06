"""
Portfolio Performance Dashboard — generates docs/performance.html.

Metrics from trades.json (always available):
  Win Rate, Profit Factor, Ø Win/Loss %, Largest Win/Loss,
  Ø Haltedauer, P&L by Sector, P&L by Pattern

Metrics from Alpaca portfolio history (fetched weekly):
  Equity Curve, Max Drawdown, CAGR, Current Equity
"""

import json
import datetime
import math
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Optional

import pandas as pd
import yfinance as yf

TRADES_FILE  = Path("docs/data/trades.json")
EQUITY_FILE  = Path("docs/data/equity_history.json")
PERF_HTML    = Path("docs/performance.html")

# Grobe Richtwerte zur Orientierung, keine Tagesnotierung und keine Kauf-/
# Verkaufsregel — nur um die eigene Depotkonzentration einordnen zu koennen.
# Angelehnt an die ungefaehre Sektorgewichtung des S&P 500 (GICS), in derselben
# Taxonomie wie unser `sector`-Feld (Nasdaq-Screener/Yahoo-Tag, 11 Sektoren).
SECTOR_BENCHMARK_PCT = {
    "Technology":             33.0,
    "Financial Services":     13.0,
    "Healthcare":             10.0,
    "Consumer Cyclical":      10.0,
    "Communication Services":  9.0,
    "Industrials":             8.0,
    "Consumer Defensive":      6.0,
    "Energy":                  3.0,
    "Real Estate":             3.0,
    "Utilities":               2.5,
    "Basic Materials":         2.5,
}


# ── Data loading ──────────────────────────────────────────────────────────────

def _load_trades() -> dict:
    if TRADES_FILE.exists():
        try:
            return json.loads(TRADES_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"open": [], "closed": []}


def save_equity_history(portfolio_history: Optional[dict]) -> None:
    """Persist Alpaca portfolio history to docs/data/equity_history.json."""
    if not portfolio_history:
        return
    EQUITY_FILE.parent.mkdir(parents=True, exist_ok=True)
    EQUITY_FILE.write_text(
        json.dumps({"updated": datetime.date.today().isoformat(), **portfolio_history},
                   indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _load_equity_history() -> Optional[dict]:
    if EQUITY_FILE.exists():
        try:
            return json.loads(EQUITY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


# ── Metric computation ────────────────────────────────────────────────────────

def _trade_metrics(closed: list, open_: list) -> dict:
    """Handelskennzahlen.

    Zwei Grundmengen, weil zwei verschiedene Fragen beantwortet werden:
    Trefferquote, Profit-Faktor und Haltedauer messen die REGELGUETE und
    lassen Nicht-Markt-Ausstiege aus (siehe trade_journal.NICHT_MARKT_EXITS);
    `total_realized_pl` ist geflossenes Geld und zaehlt alles.
    """
    alle   = list(closed or [])
    try:
        import trade_journal
        closed = trade_journal.markt_trades(alle)
    except Exception:
        closed = alle
    n = len(closed)
    wins   = [t for t in closed if (t.get("realized_plpc") or 0) > 0]
    losses = [t for t in closed if (t.get("realized_plpc") or 0) <= 0]

    win_pl  = sum(t.get("realized_pl", 0) for t in wins)
    loss_pl = abs(sum(t.get("realized_pl", 0) for t in losses))

    holding = []
    for t in closed:
        try:
            e = datetime.date.fromisoformat(t["entry_date"])
            x = datetime.date.fromisoformat(t["exit_date"])
            holding.append((x - e).days)
        except Exception:
            pass

    by_sector = {}
    for t in closed:
        key = t.get("sector") or "–"
        by_sector.setdefault(key, {"pl": 0.0, "count": 0})
        by_sector[key]["pl"]    += t.get("realized_pl", 0)
        by_sector[key]["count"] += 1

    by_pattern = {}
    for t in closed:
        key = t.get("pattern") or "–"
        by_pattern.setdefault(key, {"pl": 0.0, "count": 0})
        by_pattern[key]["pl"]    += t.get("realized_pl", 0)
        by_pattern[key]["count"] += 1

    return {
        "total_trades":      n,
        "wins":              len(wins),
        "losses":            len(losses),
        "win_rate":          len(wins) / n * 100 if n else None,
        "total_realized_pl": sum(t.get("realized_pl", 0) for t in alle),
        "excluded_trades":   len(alle) - n,
        "profit_factor":     round(win_pl / loss_pl, 2) if loss_pl > 0 else None,
        "avg_win_pct":       sum(t.get("realized_plpc", 0) for t in wins)   / len(wins)   if wins   else None,
        "avg_loss_pct":      sum(t.get("realized_plpc", 0) for t in losses) / len(losses) if losses else None,
        "largest_win_pct":   max((t.get("realized_plpc", 0) for t in wins),   default=None),
        "largest_loss_pct":  min((t.get("realized_plpc", 0) for t in losses), default=None),
        "avg_holding_days":  round(sum(holding) / len(holding), 1) if holding else None,
        "unrealized_pl":     sum(t.get("unrealized_pl", 0) for t in open_),
        "open_count":        len(open_),
        "by_sector":         by_sector,
        "by_pattern":        by_pattern,
    }


_NY = ZoneInfo("America/New_York")


def _sitzungsdatum(ts) -> str:
    """Handelstag (YYYY-MM-DD), dessen Schlusskurs ein Punkt der Alpaca-Historie zeigt.

    Alpaca stempelt die Tagespunkte von get_portfolio_history() auf 00:00 UTC des
    *Folgetags*: das Label D ist der Schlusskurs von D-1. Belegt an den echten
    Daten: es gibt nur Labels von Di bis Sa (nie Mo/So), nach Feiertagen fehlt
    das Label des Folgetags (Labor Day 2026-09-07 -> kein Label 09-08).

    Ohne diese Korrektur liegt jeder Depotpunkt einen Tag neben dem SPY-Kurs, den
    Yahoo unter dem echten Datum liefert, und ein Resample auf Freitags-Wochen
    schneidet Do->Do statt Fr->Fr (Stand 2026-09-19: Mail +2,53 % gegen
    Heatmap -0,5 % fuer dieselbe Woche).
    """
    # Das Datum in New York ist der Handelstag: normale Punkte liegen um 20:00 ET
    # des Handelstags (= 00/01:00 UTC des Folgetags), Halbtage (Fr nach Thanksgiving,
    # 24.12.) um 17:00 ET am selben Tag. Ein pauschales "UTC minus 1 Tag" verschob
    # solche Halbtage auf den Vortag (2026-11-27 -> 11-26) und liess den Freitag
    # in der Wochenrendite-Heatmap ausfallen.
    d = datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).astimezone(_NY)
    return d.strftime("%Y-%m-%d")


def _equity_metrics(history: Optional[dict], trim_from: Optional[str] = None) -> dict:
    empty = {"max_drawdown_pct": None, "cagr": None,
             "current_equity": None, "start_equity": None,
             "chart_labels": [], "chart_values": [], "eingefroren": 0.0}
    if not history:
        return empty

    ts  = history.get("timestamps", [])
    eq  = history.get("equity", [])
    pairs = [(t, e) for t, e in zip(ts, eq) if e is not None and e > 0]
    if not pairs:
        return empty

    labels = []
    values = []
    for t, e in pairs:
        try:
            d = _sitzungsdatum(t)
        except Exception:
            d = str(t)
        labels.append(d)
        values.append(round(e, 2))

    # Trim to trim_from date (keep the latest point before it as anchor)
    if trim_from:
        idx = next((i for i, lbl in enumerate(labels) if lbl >= trim_from), None)
        if idx is not None:
            anchor = max(0, idx - 1)
            labels = labels[anchor:]
            values = values[anchor:]

    max_dd, cagr = _drawdown_and_cagr(labels, values)

    return {
        "max_drawdown_pct": max_dd,
        "cagr":             cagr,
        "current_equity":   values[-1],
        "start_equity":     values[0],
        "chart_labels":     labels,
        "chart_values":     values,
        "eingefroren":      0.0,
    }


def _drawdown_and_cagr(labels: list, values: list) -> tuple:
    """Max Drawdown (%) und CAGR (%) aus einer Equity-Zeitreihe. labels sind
    'YYYY-MM-DD'-Strings, parallel zu values."""
    if not values:
        return None, None

    peak   = values[0]
    max_dd = 0.0
    for v in values:
        peak = max(peak, v)
        dd   = (peak - v) / peak * 100 if peak > 0 else 0
        max_dd = max(max_dd, dd)

    cagr = None
    if len(values) >= 2:
        try:
            t0    = datetime.date.fromisoformat(labels[0])
            t1    = datetime.date.fromisoformat(labels[-1])
            years = (t1 - t0).days / 365.25
            if years > 0.02 and values[0] > 0:  # at least ~1 week of data
                cagr = round(((values[-1] / values[0]) ** (1 / years) - 1) * 100, 1)
        except Exception:
            pass

    return (round(max_dd, 2) if max_dd else None), cagr


def _reconcile_frozen_gap(values: list, labels: list, eintraege: list) -> list:
    """Rechnet jeden eingefrorenen Block einzeln wieder in die Historie ein,
    ab dem Tag, an dem Alpacas eigene portfolio_history ihn stillschweigend
    fallen liess.

    Anlass (2026-09-05): Nach dem AVNS-Delisting (2026-07-27) enthielt
    get_portfolio_history() die eingefrorene Position zunaechst weiter (Kurve
    lag bei ~90-92k, wie die Live-Equity). Am 2026-08-19 fiel die Kurve
    einmalig um ~16.5k -- fast exakt der eingefrorene Betrag -- auf ~75-76k
    und blieb seitdem dort, obwohl sich am realen Bestand nichts geaendert
    hat. Ohne Korrektur zeigt die Kurve einen Kurssturz, den es nie gab, UND
    ihr letzter Punkt weicht dauerhaft von der (jetzt live berechneten) KPI
    "Aktuelles Depot-Equity" ab.

    Der Bruch wird JE delisteter Position gesucht, nicht als ein einzelner
    globaler Bruch fuer die Summe. Zwei Anker schraenken die Suche ein:
    (1) das registrierte Delisting-Datum (delisted.py) -- gesucht wird nur ab
    diesem Tag, nie davor; (2) innerhalb dieses Fensters der ERSTE Ein-Tages-
    Ruecksetzer, dessen Betrag in der Groessenordnung des jeweiligen
    eingefrorenen Werts liegt (0.5x-2x, fuer normales Trading-Rauschen am
    selben Tag). Ein optionales drittes Element, `ende` (ISO-Datum), begrenzt
    die Korrektur nach hinten: Wird eine Uebernahme tatsaechlich abgewickelt
    (Aktientausch/Bar statt Dauerzustand), reflektiert Alpacas Rohhistorie ab
    dem Abwicklungstag wieder den echten Wert -- die Korrektur muss dort
    aufhoeren, sonst wird der echte Wert doppelt gezaehlt. `ende=None` heisst
    "noch gehalten", Korrektur laeuft bis zum aktuellen Rand durch.

    Anlass fuer beide Anker (2026-10-10): Mit nur der Betragsheuristik und
    "juengster Treffer gewinnt" (fruehere Fassung) traf die Suche fuer AVNS
    (15.194 $) faelschlich den viel spaeteren QRVO-Bruch vom 2026-10-07
    (11.915 $, liegt zufaellig auch in AVNS' 0.5x-2x-Fenster) statt des
    echten AVNS-Bruchs vom 2026-08-19 -- und uebersah dabei frueheres,
    voellig regulaeres Kursrauschen (z. B. 2026-06-06, -15.137 $ an einem
    normalen Handelstag), das zufaellig in dieselbe Groessenordnung fiel.
    Das Delisting-Datum als Startpunkt schliesst diese Zufallstreffer vor
    der eigentlichen Uebernahme aus; der ERSTE Treffer danach ist der
    naheliegendste echte Bruch, kein spaeterer handelt von einer anderen
    Position.
    """
    out = list(values)
    for e in eintraege or []:
        betrag = e.get("wert")
        if not out or not betrag:
            continue
        start_i = 0
        d0 = e.get("delisted_date")
        if d0:
            start_i = next((i for i, l in enumerate(labels) if l >= d0), len(out))
        lo, hi = 0.5 * betrag, 2.0 * betrag
        break_idx = None
        for i in range(max(1, start_i), len(out)):
            drop = out[i - 1] - out[i]
            if lo <= drop <= hi:
                break_idx = i
                break  # ERSTER Treffer ab dem Delisting-Datum, nicht der juengste
        if break_idx is None:
            continue
        stop_i = len(out)
        ende = e.get("ende")
        if ende:
            stop_i = next((i for i, l in enumerate(labels) if l >= ende), len(out))
        out = (out[:break_idx]
               + [round(v + betrag, 2) for v in out[break_idx:stop_i]]
               + out[stop_i:])
    return out


def _apply_live_equity(em: dict, live_portfolio: Optional[dict],
                       today: Optional[datetime.date] = None) -> dict:
    """Ersetzt current_equity durch die echte Live-Equity aus Alpaca und zieht
    die Kurve nach, statt dem letzten Punkt der taeglichen Alpaca-Portfolio-
    Historie blind zu vertrauen.

    Warum: get_portfolio_history() lag nach dem AVNS-Delisting (2026-07-27) bis
    zu 6 Tage hinter dem echten Konto zurueck, wenn Positionen ausserhalb des
    normalen Order-Flows dazukamen ("eingebucht"). get_portfolio()/get_account()
    ist immer aktuell.

    current_equity bleibt die ECHTE Kontoequity (matcht Alpaca 1:1) — es wird
    NICHTS abgezogen. Der Anteil, der in delisteten Positionen zum letzten
    bekannten Kurs eingefroren ist (Alpaca storniert sie nie, siehe delisted.py),
    wird nur zusaetzlich ausgewiesen (em["eingefroren"]), fuer die Fussnote in
    build_html — nicht um die Hauptzahl zu ersetzen. Eine niedrigere Zahl als
    das, was im Alpaca-Konto steht, anzuzeigen, waere schlicht falsch.

    Die Kurve wird per `_reconcile_frozen_gap` um denselben eingefrorenen
    Betrag korrigiert (siehe dort) und um die Live-Equity ergaenzt, damit Kurve
    und KPI nie wieder auseinanderlaufen. Max Drawdown/CAGR werden aus der
    korrigierten Kurve neu berechnet, sonst wuerde der Alpaca-interne Bruch als
    realer Verlust in die Kennzahlen einfliessen.

    Ergaenzen heisst: an einem Wochentag, dessen Schlusskurs die Historie noch
    nicht kennt (siehe `_sitzungsdatum`: der letzte Punkt ist der Vortag), kommt
    die Live-Equity als neuer Punkt fuer heute dazu. Sonst -- Wochenende, oder
    Historie schon auf dem neuesten Stand -- ersetzt sie den letzten Punkt.
    Blind zu ersetzen wuerde den Vortag mit dem heutigen Kurs ueberschreiben.
    """
    if not live_portfolio or live_portfolio.get("equity") is None:
        return em
    try:
        import delisted
        # Fuer die KPI-Anzeige ("Darin enthalten: X $ ..."): nur, was HEUTE
        # noch als eingefrorene Position im Konto steht.
        eingefroren = sum(e["wert"] for e in
                          delisted.eingefrorene_eintraege(live_portfolio.get("positions", [])))

        # Fuer die Kurven-Korrektur: ALLE registrierten Eintraege, auch laengst
        # abgewickelte (siehe _reconcile_frozen_gap). Wird eine Position nicht
        # mehr gehalten, endet ihre Korrektur am Tag ihres Journal-Austritts --
        # ab dann zeigt Alpacas Rohhistorie wieder den echten (getauschten)
        # Wert, siehe QRVO -> SWKS, 2026-10-14.
        gehalten = {p.get("symbol") for p in (live_portfolio.get("positions") or [])}
        letzter_exit: dict[str, str] = {}
        for t in _load_trades().get("closed", []):
            sym, ex = t.get("symbol"), t.get("exit_date")
            if sym and ex and ex > letzter_exit.get(sym, ""):
                letzter_exit[sym] = ex
        eintraege = [
            {**e, "ende": None if e["symbol"] in gehalten else letzter_exit.get(e["symbol"])}
            for e in delisted.alle_eintraege()
        ]
    except Exception:
        eintraege, eingefroren = [], 0.0

    live_equity = float(live_portfolio["equity"])
    em = dict(em)
    em["current_equity"] = live_equity
    em["eingefroren"]    = eingefroren

    values = _reconcile_frozen_gap(em.get("chart_values") or [], em.get("chart_labels") or [],
                                    eintraege)
    if values:
        live_val = round(live_equity, 2)
        labels   = list(em.get("chart_labels") or [])
        heute    = today or datetime.date.today()
        # Letzter Handelstag: heute, am Wochenende der Freitag. Alpaca liefert dessen
        # Punkt erst nach dem Wochenendlauf (2026-12-05: Historie endete am Do) --
        # dann ersetzte die Live-Equity den Donnerstag, statt den Freitag zu ergaenzen.
        letzter = heute - datetime.timedelta(days=max(heute.weekday() - 4, 0))
        if letzter.isoformat() > labels[-1]:
            values = values + [live_val]
            labels = labels + [letzter.isoformat()]
        else:
            values = values[:-1] + [live_val]
        em["chart_labels"] = labels
        em["chart_values"] = values
        em["max_drawdown_pct"], em["cagr"] = _drawdown_and_cagr(
            em.get("chart_labels") or [], values
        )
    return em


# Echte SPY-Tagesschluesse der letzten Abfrage; die Heatmap rechnet damit statt mit
# der label-ausgerichteten Kurve (siehe _weekly_heatmap).
_SPY_CLOSES = None


def _fetch_spy_benchmark(labels: list, start_equity: float) -> list:
    """SPY closing prices aligned to equity dates, normalized to start_equity. Returns [] on failure."""
    if not labels:
        return []
    try:
        end_dt = datetime.date.fromisoformat(labels[-1]) + datetime.timedelta(days=2)
        spy = yf.download("SPY", start=labels[0], end=end_dt.isoformat(),
                          auto_adjust=True, progress=False)
        if spy.empty:
            return []
        close_col = spy["Close"]
        # yfinance may return MultiIndex columns — flatten to single ticker
        if hasattr(close_col, "columns"):
            close_col = close_col.iloc[:, 0]
        spy_map = {k.strftime("%Y-%m-%d"): float(v)
                   for k, v in close_col.items()}
        global _SPY_CLOSES
        _SPY_CLOSES = pd.Series(list(spy_map.values()),
                                index=pd.to_datetime(list(spy_map.keys())), dtype=float)
        base_price = None
        last_val = None
        result = []
        for lbl in labels:
            price = spy_map.get(lbl)
            if price is not None:
                if base_price is None:
                    base_price = price
                last_val = round(start_equity * price / base_price, 2)
            result.append(last_val)  # None until first trading day matched
        return result
    except Exception:
        return []


# ── Wochenrendite-Heatmap: Depot vs. SPY ────────────────────────────────────────

def _heatmap_cell(v, max_abs: float) -> dict:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return {"bg": "transparent", "label": "–"}
    alpha = 0.10 + 0.70 * min(abs(v) / max_abs, 1.0) if max_abs else 0.10
    color = "26,138,26" if v > 0 else ("204,34,34" if v < 0 else "0,0,0")
    bg = f"rgba({color},{alpha:.2f})" if v != 0 else "transparent"
    return {"bg": bg, "label": f"{v:+.1f}%"}


def _weekly_heatmap(labels: list, eq_values: list, spy_values: list, weeks: int = 13) -> dict:
    """Wochenrendite Depot vs. SPY als Heatmap-Daten (letzte `weeks` Wochen).

    Nutzt dieselbe tägliche Equity-Historie wie die Equity-Kurve und dieselbe
    normierte SPY-Kurve aus `_fetch_spy_benchmark` (kein zweiter Datenabruf),
    damit Chart und Heatmap nicht auseinanderlaufen können. Dritte Zeile
    (Differenz) beantwortet direkt die eigentliche Frage — schlägt das Depot
    den Markt in der jeweiligen Woche oder nicht.
    """
    if not labels or not eq_values:
        return {"dates": [], "rows": []}

    idx = pd.to_datetime(labels)
    eq = pd.Series(eq_values, index=idx, dtype=float)
    eq_w = eq.resample("W-FRI").last().dropna()
    port_ret = (eq_w.pct_change() * 100).dropna().tail(weeks)
    if port_ret.empty:
        return {"dates": [], "rows": []}
    dates = port_ret.index

    rows = [{"label": "Depot", "series": port_ret}]

    if spy_values and any(v is not None for v in spy_values):
        # Echte SPY-Schluesse bis zum letzten Depot-Label. Die label-ausgerichtete
        # Kurve traegt an Feiertagen den Vortag fort und zieht so die Wochenkante
        # auf einen veralteten Kurs (Thanksgiving 2026: 04.12. zeigte +3,1 % statt
        # ~0 %, weil 25.11. -> 03.12. gerechnet wurde).
        if _SPY_CLOSES is not None and len(_SPY_CLOSES):
            spy = _SPY_CLOSES[_SPY_CLOSES.index <= idx[-1]]
        else:
            spy = pd.Series(spy_values, index=idx, dtype=float)
        spy_w = spy.resample("W-FRI").last().dropna()
        spy_ret = (spy_w.pct_change() * 100).dropna().reindex(dates)
        rows.append({"label": "S&P 500 (SPY)", "series": spy_ret})
        rows.append({"label": "Differenz (Depot − SPY)", "series": port_ret - spy_ret})

    max_abs = 0.0
    for r in rows:
        vals = r["series"].dropna()
        if not vals.empty:
            max_abs = max(max_abs, float(vals.abs().max()))
    max_abs = max_abs or 1.0

    out_rows = [
        {"label": r["label"], "cells": [_heatmap_cell(r["series"].get(d), max_abs) for d in dates]}
        for r in rows
    ]
    return {"dates": [d.strftime("%d.%m.") for d in dates], "rows": out_rows}


def _heatmap_table_html(heatmap: dict) -> str:
    if not heatmap.get("rows"):
        return '<p class="empty-note">Noch keine ausreichende Wochenhistorie (mind. 2 Wochen Equity-Daten nötig).</p>'
    head = "".join(
        f'<th style="text-align:center;padding:.5em .6em;font-size:.72em;color:#888;'
        f'text-transform:uppercase;letter-spacing:.03em;white-space:nowrap;">{d}</th>'
        for d in heatmap["dates"]
    )
    body_rows = []
    for row in heatmap["rows"]:
        cells = "".join(
            f'<td style="text-align:center;padding:.5em .6em;background-color:{c["bg"]};'
            f'font-weight:600;white-space:nowrap;">{c["label"]}</td>'
            for c in row["cells"]
        )
        body_rows.append(
            f'<tr><td style="text-align:left;padding:.5em .8em;white-space:nowrap;'
            f'font-weight:600;">{row["label"]}</td>{cells}</tr>'
        )
    return (
        '<table style="border-collapse:collapse;width:100%;font-size:.88em;">'
        f'<tr><th style="text-align:left;padding:.5em .8em;"></th>{head}</tr>'
        + "".join(body_rows) +
        '</table>'
    )


# ── Formatting helpers ────────────────────────────────────────────────────────

def _fmt(v, suffix="", decimals=1, plus=False):
    if v is None:
        return "–"
    sign = "+" if plus and v > 0 else ""
    return f"{sign}{v:.{decimals}f}{suffix}"

def _fmt_money(v, plus=False):
    if v is None:
        return "–"
    sign = "+" if plus and v > 0 else ""
    return f"{sign}{v:,.0f} $"

def _color(v):
    if v is None:
        return ""
    return "color:#1a8a1a;font-weight:600" if v > 0 else "color:#cc2222;font-weight:600"


def _sector_allocation(open_: list) -> dict:
    """$-gewichtete Sektorverteilung der offenen Positionen vs. SECTOR_BENCHMARK_PCT.

    Marktwert = qty * current_price (Fallback entry_price, falls current_price
    fehlt), nicht nur Anzahl Positionen — damit zaehlt eine grosse Position
    tatsaechlich mehr als eine kleine. Positionen mit qty<=0 (z.B. per Teilverkauf
    leergeraeumt) haben keinen Marktwert mehr und fliessen nicht ein.

    Sector Balance Score (0-100): 100 minus die halbe Summe der absoluten
    Abweichungen je Sektor in Prozentpunkten (Total Variation Distance zur
    Benchmark-Verteilung) — 100 = Depot-Mix entspricht der Benchmark exakt,
    0 = komplett disjunkt. Sektoren ohne Zuordnung und Sektoren, die die
    Benchmark nicht kennt, zaehlen als volle Abweichung (fail-safe statt
    stiller Unterschlagung von Exposure).
    """
    by_sector: dict = {}
    total = 0.0
    for t in open_:
        price = t.get("current_price") or t.get("entry_price") or 0
        qty   = t.get("qty") or 0
        value = price * qty
        if value <= 0:
            continue
        total += value
        sector = (t.get("sector") or "").strip() or "Ohne Zuordnung"
        by_sector[sector] = by_sector.get(sector, 0.0) + value

    if total <= 0:
        return {"rows": [], "score": None, "top_sector": None, "top_pct": None,
                "covered": 0, "benchmark_count": len(SECTOR_BENCHMARK_PCT)}

    rows = []
    abs_diff_sum = 0.0
    seen = set()
    for sector, bench_pct in SECTOR_BENCHMARK_PCT.items():
        port_pct = by_sector.get(sector, 0.0) / total * 100
        rows.append({"sector": sector, "portfolio_pct": port_pct, "benchmark_pct": bench_pct})
        abs_diff_sum += abs(port_pct - bench_pct)
        seen.add(sector)

    for sector, value in by_sector.items():
        if sector in seen:
            continue
        port_pct = value / total * 100
        rows.append({"sector": sector, "portfolio_pct": port_pct, "benchmark_pct": 0.0})
        abs_diff_sum += port_pct

    rows.sort(key=lambda r: r["portfolio_pct"], reverse=True)
    top = rows[0] if rows and rows[0]["portfolio_pct"] > 0 else None
    covered = sum(1 for s in SECTOR_BENCHMARK_PCT if by_sector.get(s, 0.0) > 0)

    return {
        "rows":            rows,
        "score":           round(max(0.0, 100.0 - abs_diff_sum / 2.0)),
        "top_sector":      top["sector"] if top else None,
        "top_pct":         top["portfolio_pct"] if top else None,
        "covered":         covered,
        "benchmark_count": len(SECTOR_BENCHMARK_PCT),
    }


def _sector_table_html(rows: list) -> str:
    if not rows:
        return '<p class="empty-note">Keine offenen Positionen.</p>'
    body = []
    for r in rows:
        diff = r["portfolio_pct"] - r["benchmark_pct"]
        diff_str = f"{'+' if diff > 0 else ''}{diff:.1f}pp"
        diff_style = _color(diff) if abs(diff) >= 0.1 else "color:#888"
        body.append(
            '<tr>'
            f'<td style="text-align:left;padding:.45em .8em;">{r["sector"]}</td>'
            f'<td style="text-align:center;padding:.45em .8em;">{r["portfolio_pct"]:.1f}%</td>'
            f'<td style="text-align:center;padding:.45em .8em;color:#888;">{r["benchmark_pct"]:.1f}%</td>'
            f'<td style="text-align:center;padding:.45em .8em;{diff_style}">{diff_str}</td>'
            '</tr>'
        )
    return (
        '<table style="border-collapse:collapse;width:100%;font-size:.88em;">'
        '<tr>'
        '<th style="text-align:left;padding:.45em .8em;">Sektor</th>'
        '<th style="text-align:center;padding:.45em .8em;">Depot</th>'
        '<th style="text-align:center;padding:.45em .8em;color:#888;">Benchmark</th>'
        '<th style="text-align:center;padding:.45em .8em;">Differenz</th>'
        '</tr>' + "".join(body) + '</table>'
    )


# ── Chart data helpers ────────────────────────────────────────────────────────

def _bar_chart_data(by_dict: dict) -> tuple[list, list, list]:
    """Return (labels, values, colors) sorted by P&L descending."""
    items = sorted(by_dict.items(), key=lambda x: x[1]["pl"], reverse=True)
    labels = [k for k, _ in items]
    values = [round(v["pl"], 2) for _, v in items]
    colors = ["rgba(26,138,26,.75)" if v >= 0 else "rgba(204,34,34,.75)" for v in values]
    return labels, values, colors


# ── HTML builder ──────────────────────────────────────────────────────────────

def _latest_report_link() -> str:
    reports_dir = Path("docs/reports")
    # Fester Pfad statt Datum: diese Seite wird vor dem Wochenreport gebaut, ein
    # eingetragenes Datum waere bis zum naechsten Werktag-Lauf veraltet.
    if (reports_dir / "latest.html").exists():
        return "reports/latest.html"
    if reports_dir.exists():
        htmls = sorted(reports_dir.glob("????-??-??.html"), reverse=True)
        if htmls:
            return f"reports/{htmls[0].name}"
    return "reports/"


def build_html(tm: dict, em: dict, spy_values: list = None, sector_alloc: dict = None) -> str:
    today = datetime.date.today().isoformat()
    sector_alloc = sector_alloc or {"rows": [], "score": None, "top_sector": None,
                                     "top_pct": None, "covered": 0,
                                     "benchmark_count": len(SECTOR_BENCHMARK_PCT)}

    # ── KPI card helper ───────────────────────────────────────────────────────
    def kpi(val, label, style=""):
        return (f'<div class="kpi"><div class="val" style="{style}">{val}</div>'
                f'<div class="lbl">{label}</div></div>')

    # ── KPI values ───────────────────────────────────────────────────────────
    wr_str   = _fmt(tm["win_rate"],  "%", 0)
    pf_str   = _fmt(tm["profit_factor"], decimals=2)
    rpl_str  = _fmt_money(tm["total_realized_pl"], plus=True)
    upl_str  = _fmt_money(tm["unrealized_pl"],     plus=True)
    aw_str   = _fmt(tm["avg_win_pct"],  "%", 1, plus=True)
    al_str   = _fmt(tm["avg_loss_pct"], "%", 1)
    lw_str   = _fmt(tm["largest_win_pct"],  "%", 1, plus=True)
    ll_str   = _fmt(tm["largest_loss_pct"], "%", 1)
    hd_str   = f"{tm['avg_holding_days']} Tage" if tm["avg_holding_days"] is not None else "–"
    dd_str   = _fmt(em["max_drawdown_pct"], "%", 1)
    cagr_str = _fmt(em["cagr"], "%", 1, plus=True)
    eq_str   = _fmt_money(em["current_equity"])

    eingefroren_hinweis = ""
    if em.get("eingefroren") and em.get("current_equity"):
        anteil = em["eingefroren"] / em["current_equity"] * 100
        handelbar = em["current_equity"] - em["eingefroren"]
        eingefroren_hinweis = (
            f'<p style="background:#fff3cd;border-left:4px solid #ffc107;'
            f'padding:.6em .9em;font-size:.9em;margin:-.6em 0 1.4em;">'
            f'Darin enthalten: {_fmt_money(em["eingefroren"])} ({anteil:.0f} %) in delisteten '
            f'Positionen (Übernahme), die Alpaca zum letzten bekannten Kurs eingefroren hat — '
            f'nicht handelbar, kein Cash-Ausstieg (siehe delisted.py). '
            f'Handelbare Equity ohne diesen Block: {_fmt_money(handelbar)}.</p>'
        )

    rpl_color     = _color(tm["total_realized_pl"])
    upl_color     = _color(tm["unrealized_pl"])
    latest_report = _latest_report_link()

    # ── Equity chart ──────────────────────────────────────────────────────────
    eq_labels = json.dumps(em["chart_labels"])
    eq_values = json.dumps(em["chart_values"])
    spy_vals  = spy_values or []
    spy_js    = json.dumps(spy_vals)
    has_spy   = "true" if any(v is not None for v in spy_vals) else "false"

    all_vals  = em["chart_values"] + [v for v in spy_vals if v is not None]
    eq_min    = min(all_vals) * 0.98 if all_vals else 0
    eq_max    = max(all_vals) * 1.02 if all_vals else 100000
    eq_empty  = "true" if not em["chart_values"] else "false"

    # ── Wochenrendite-Heatmap ────────────────────────────────────────────────
    heatmap_html = _heatmap_table_html(_weekly_heatmap(em["chart_labels"], em["chart_values"], spy_vals))

    # ── Sector chart ──────────────────────────────────────────────────────────
    sec_labels, sec_values, sec_colors = _bar_chart_data(tm["by_sector"])
    sec_labels_js = json.dumps(sec_labels)
    sec_values_js = json.dumps(sec_values)
    sec_colors_js = json.dumps(sec_colors)
    sec_empty  = "true" if not sec_labels else "false"

    # ── Pattern chart ─────────────────────────────────────────────────────────
    pat_labels, pat_values, pat_colors = _bar_chart_data(tm["by_pattern"])
    pat_labels_js = json.dumps(pat_labels)
    pat_values_js = json.dumps(pat_values)
    pat_colors_js = json.dumps(pat_colors)
    pat_empty  = "true" if not pat_labels else "false"

    # ── Sector allocation vs. Benchmark ──────────────────────────────────────
    alloc_rows       = sector_alloc["rows"]
    alloc_labels_js  = json.dumps([r["sector"] for r in alloc_rows])
    alloc_port_js    = json.dumps([round(r["portfolio_pct"], 1) for r in alloc_rows])
    alloc_bench_js   = json.dumps([round(r["benchmark_pct"], 1) for r in alloc_rows])
    alloc_empty      = "true" if not alloc_rows else "false"
    score_str        = f"{sector_alloc['score']}/100" if sector_alloc["score"] is not None else "–"
    top_sector_str   = (f"{sector_alloc['top_sector']} ({sector_alloc['top_pct']:.0f}%)"
                        if sector_alloc.get("top_sector") else "–")
    covered_str      = f"{sector_alloc['covered']}/{sector_alloc['benchmark_count']}"
    sector_table_html = _sector_table_html(alloc_rows)

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none'><circle cx='10' cy='10' r='6.3' stroke='%231f4fa3' stroke-width='2'/><line x1='14.6' y1='14.6' x2='20.5' y2='20.5' stroke='%231f4fa3' stroke-width='2.4' stroke-linecap='round'/><polyline points='6.3,11.6 8.7,8.6 10.9,10.2 13.4,6.4' fill='none' stroke='%231f4fa3' stroke-width='1.4' stroke-linecap='round' stroke-linejoin='round'/></svg>">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Portfolio Performance</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; }}
    body     {{ font-family: Arial, sans-serif; margin: 0; color: #333; }}
    .g-nav   {{ --gnav-bg:#fff; --gnav-border:#dde3ef; --gnav-text:#4d5b73; --gnav-text-muted:#8593ab;
                --gnav-accent:#1f4fa3; --gnav-accent-soft:#e8eefa; --gnav-accent-text:#163c80;
                background: var(--gnav-bg); border-bottom: 1px solid var(--gnav-border);
                display: flex; align-items: center; padding: 0 1.5em; flex-wrap: wrap;
                position: sticky; top: 0; z-index: 100; }}
    @media (prefers-color-scheme: dark) {{
      .g-nav {{ --gnav-bg:#121a2b; --gnav-border:#223049; --gnav-text:#a3b1c9; --gnav-text-muted:#6b7a97;
                --gnav-accent:#6c9bef; --gnav-accent-soft:#16233e; --gnav-accent-text:#9dbdf5; }}
    }}
    .g-brand {{ font-weight: 700; color: var(--gnav-text-muted); text-decoration: none; padding: .72em 0;
                margin-right: auto; white-space: nowrap; font-size: .95em;
                display: inline-flex; align-items: center; gap: .4em; }}
    .g-brand-icon {{ flex-shrink: 0; }}
    .g-nav-toggle {{ display: none; background: none; border: none; font-size: 1.4em; line-height: 1;
                color: var(--gnav-text); cursor: pointer; padding: .5em .2em; }}
    .g-nav-links  {{ display: flex; flex-wrap: wrap; }}
    .g-nav a {{ color: var(--gnav-text); text-decoration: none; padding: .72em .85em;
                font-size: .84em; white-space: nowrap; }}
    .g-nav a:hover  {{ color: var(--gnav-accent); background: var(--gnav-accent-soft); }}
    .g-nav a.active {{ color: var(--gnav-accent-text); box-shadow: inset 0 -2px var(--gnav-accent); font-weight: 600; }}
    @media (max-width: 720px) {{
      .g-nav-toggle {{ display: block; }}
      .g-nav-links  {{ display: none; width: 100%; flex-direction: column; border-top: 1px solid var(--gnav-border); }}
      .g-nav.open .g-nav-links {{ display: flex; }}
      .g-nav a {{ padding: .85em 1em; }}
    }}
    .page    {{ max-width: 1200px; margin: 0 auto; padding: 2em 1em 3em; }}
    h1       {{ color: #003d99; margin-bottom: .15em; }}
    h2       {{ color: #003d99; margin: 1.8em 0 .5em; border-bottom: 2px solid #003d99; padding-bottom: .2em; }}
    .meta    {{ color: #888; font-size: .85em; margin-bottom: 1.5em; }}
    .kpis    {{ display: flex; gap: 1em; flex-wrap: wrap; margin-bottom: 1.5em; }}
    .kpi     {{ background: #f5f7fa; border: 1px solid #dde; border-radius: 8px;
                padding: 10px 18px; min-width: 110px; text-align: center; flex: 1; }}
    .kpi .val {{ font-size: 1.35em; font-weight: bold; color: #003d99; }}
    .kpi .lbl {{ font-size: .78em; color: #888; margin-top: 3px; }}
    .charts2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1.5em; margin-bottom: 1.5em; }}
    .chart-box {{ background: #f9fafc; border: 1px solid #dde; border-radius: 8px; padding: 1em; }}
    .chart-box h3 {{ margin: 0 0 .6em; color: #003d99; font-size: .95em; }}
    .empty-note {{ color:#aaa; font-size:.85em; text-align:center; padding:2em 0; }}
    canvas   {{ max-height: 260px; }}
    @media(max-width:700px) {{ .charts2 {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <nav class="g-nav">
    <a href="index.html" class="g-brand"><svg class="g-brand-icon" viewBox="0 0 24 24" width="15" height="15" fill="none"><circle cx="10" cy="10" r="6.3" stroke="currentColor" stroke-width="2"/><line x1="14.6" y1="14.6" x2="20.5" y2="20.5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><polyline points="6.3,11.6 8.7,8.6 10.9,10.2 13.4,6.4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>Weekly Screener</a>
    <button type="button" class="g-nav-toggle" aria-label="Menü" onclick="this.closest('.g-nav').classList.toggle('open')">☰</button>
    <div class="g-nav-links">
      <a href="{latest_report}">Aktueller Report</a>
      <a href="trades.html">Trade Journal</a>
      <a href="performance.html" class="active">Performance</a>
      <a href="zertifikate/index.html">Zertifikate</a>
      <a href="zertifikate/portfolio.html">Portfolio</a>
      <a href="zertifikate/regelwerk.html">Regelwerk</a>
      <a href="blueprint.html">Blueprint</a>
    </div>
  </nav>
  <div class="page">
  <h1>Portfolio Performance</h1>
  <p class="meta">Stand: {today} &nbsp;|&nbsp; {tm['total_trades']} abgeschlossene Trades &nbsp;|&nbsp; {tm['open_count']} offene Positionen</p>

  <!-- KPI Row 1: Trade-Metriken -->
  <h2>Trade-Statistik</h2>
  <div class="kpis">
    {kpi(f"{tm['wins']}/{tm['total_trades']}", "Wins / Gesamt")}
    {kpi(wr_str, "Win Rate")}
    {kpi(pf_str, "Profit Factor")}
    {kpi(aw_str, "Ø Gewinner", "color:#1a8a1a")}
    {kpi(al_str, "Ø Verlierer", "color:#cc2222")}
    {kpi(lw_str, "Größter Gewinn", "color:#1a8a1a")}
    {kpi(ll_str, "Größter Verlust", "color:#cc2222")}
    {kpi(hd_str, "Ø Haltedauer")}
  </div>
  <div class="kpis">
    {kpi(rpl_str, "Realized P&amp;L", rpl_color)}
    {kpi(upl_str, "Unrealized P&amp;L (offen)", upl_color)}
    {kpi(eq_str,  "Aktuelles Depot-Equity")}
    {kpi(dd_str,  "Max. Drawdown", "color:#cc2222" if em["max_drawdown_pct"] else "")}
    {kpi(cagr_str,"CAGR (ann.)", "color:#1a8a1a" if em["cagr"] and em["cagr"] > 0 else "")}
  </div>
  {eingefroren_hinweis}

  <!-- Equity Chart -->
  <h2>Equity-Kurve</h2>
  <div class="chart-box" style="margin-bottom:1.5em">
    <canvas id="chartEquity"></canvas>
    <p class="empty-note" id="emptyEquity" style="display:none">Noch keine Daten verfügbar.</p>
  </div>

  <!-- Wochenrendite Heatmap -->
  <h2>Wochenrendite: Depot vs. S&amp;P 500 (13 Wochen)</h2>
  <div class="chart-box" style="margin-bottom:1.5em;overflow-x:auto;">
    {heatmap_html}
  </div>

  <!-- P&L by Sector + Pattern -->
  <h2>P&amp;L-Analyse (abgeschlossene Trades)</h2>
  <div class="charts2">
    <div class="chart-box">
      <h3>P&amp;L nach Sektor</h3>
      <canvas id="chartSector"></canvas>
      <p class="empty-note" id="emptySector" style="display:none">Noch keine abgeschlossenen Trades.</p>
    </div>
    <div class="chart-box">
      <h3>P&amp;L nach Pattern</h3>
      <canvas id="chartPattern"></canvas>
      <p class="empty-note" id="emptyPattern" style="display:none">Noch keine abgeschlossenen Trades.</p>
    </div>
  </div>

  <!-- Sektor-Allokation vs. Benchmark -->
  <h2>Sektor-Allokation (offene Positionen)</h2>
  <div class="kpis">
    {kpi(score_str, "Sektor-Balance-Score")}
    {kpi(top_sector_str, "Größte Position")}
    {kpi(covered_str, "Abgedeckte Sektoren")}
  </div>
  <p class="meta" style="margin-top:-.8em">
    Marktwert-gewichtet (Kurs × Stück) gegen einen groben, typischen US-Markt-Mix.
    Balance-Score = 100 minus halbe Summe der Abweichungen in Prozentpunkten — reine
    Orientierung zur Depotkonzentration, keine Kauf-/Verkaufsregel.
  </p>
  <div class="charts2">
    <div class="chart-box">
      <h3>Depot vs. Benchmark (%)</h3>
      <canvas id="chartSectorAlloc"></canvas>
      <p class="empty-note" id="emptySectorAlloc" style="display:none">Keine offenen Positionen.</p>
    </div>
    <div class="chart-box" style="overflow-x:auto;">
      <h3>Abweichung je Sektor</h3>
      {sector_table_html}
    </div>
  </div>

  <script>
    // ── shared options ───────────────────────────────────────────────────────
    const fmtMoney = v => (v >= 0 ? '+' : '') + v.toLocaleString('de-DE', {{minimumFractionDigits:0, maximumFractionDigits:0}}) + ' $';

    // ── Equity curve ─────────────────────────────────────────────────────────
    const eqLabels = {eq_labels};
    const eqValues = {eq_values};
    const spyValues = {spy_js};
    const hasSpy = {has_spy};
    if ({eq_empty}) {{
      document.getElementById('chartEquity').style.display = 'none';
      document.getElementById('emptyEquity').style.display = 'block';
    }} else {{
      const datasets = [{{
        label: 'Depot-Equity',
        data: eqValues,
        borderColor: '#003d99',
        backgroundColor: 'rgba(0,61,153,.08)',
        fill: true,
        pointRadius: eqValues.length > 60 ? 0 : 3,
        tension: 0.3,
        order: 1,
      }}];
      if (hasSpy) {{
        datasets.push({{
          label: 'SPY (100k Benchmark)',
          data: spyValues,
          borderColor: 'rgba(180,180,180,0.85)',
          backgroundColor: 'transparent',
          fill: false,
          pointRadius: 0,
          borderDash: [4, 3],
          tension: 0.3,
          order: 2,
        }});
      }}
      new Chart(document.getElementById('chartEquity'), {{
        type: 'line',
        data: {{ labels: eqLabels, datasets }},
        options: {{
          responsive: true,
          plugins: {{
            legend: {{ display: hasSpy, labels: {{ boxWidth: 14, font: {{ size: 11 }} }} }},
            tooltip: {{ callbacks: {{ label: ctx => ctx.dataset.label + ': ' + fmtMoney(ctx.parsed.y) }} }},
          }},
          scales: {{
            x: {{ ticks: {{ maxTicksLimit: 10 }} }},
            y: {{
              min: {eq_min:.2f},
              max: {eq_max:.2f},
              ticks: {{ callback: v => '$' + (v/1000).toFixed(0) + 'k' }},
            }},
          }},
        }},
      }});
    }}

    // ── horizontal bar helper ─────────────────────────────────────────────────
    function makeBarChart(id, emptyId, labels, values, colors) {{
      if ({sec_empty} && id === 'chartSector' || {pat_empty} && id === 'chartPattern') {{
        document.getElementById(id).style.display    = 'none';
        document.getElementById(emptyId).style.display = 'block';
        return;
      }}
      new Chart(document.getElementById(id), {{
        type: 'bar',
        data: {{
          labels: labels,
          datasets: [{{ data: values, backgroundColor: colors, borderRadius: 4 }}]
        }},
        options: {{
          indexAxis: 'y',
          responsive: true,
          plugins: {{
            legend: {{ display: false }},
            tooltip: {{ callbacks: {{ label: ctx => fmtMoney(ctx.parsed.x) }} }},
          }},
          scales: {{
            x: {{ ticks: {{ callback: v => '$' + (v/1000).toFixed(0) + 'k' }} }},
          }},
        }},
      }});
    }}

    makeBarChart('chartSector',  'emptySector',  {sec_labels_js}, {sec_values_js}, {sec_colors_js});
    makeBarChart('chartPattern', 'emptyPattern', {pat_labels_js}, {pat_values_js}, {pat_colors_js});

    // ── Sektor-Allokation vs. Benchmark ─────────────────────────────────────
    const allocLabels = {alloc_labels_js};
    const allocPort   = {alloc_port_js};
    const allocBench  = {alloc_bench_js};
    if ({alloc_empty}) {{
      document.getElementById('chartSectorAlloc').style.display = 'none';
      document.getElementById('emptySectorAlloc').style.display = 'block';
    }} else {{
      new Chart(document.getElementById('chartSectorAlloc'), {{
        type: 'bar',
        data: {{
          labels: allocLabels,
          datasets: [
            {{ label: 'Depot',     data: allocPort,  backgroundColor: 'rgba(0,61,153,.75)',  borderRadius: 4 }},
            {{ label: 'Benchmark', data: allocBench, backgroundColor: 'rgba(160,160,160,.55)', borderRadius: 4 }},
          ]
        }},
        options: {{
          indexAxis: 'y',
          responsive: true,
          plugins: {{
            legend: {{ display: true, labels: {{ boxWidth: 14, font: {{ size: 11 }} }} }},
            tooltip: {{ callbacks: {{ label: ctx => ctx.dataset.label + ': ' + ctx.parsed.x.toFixed(1) + '%' }} }},
          }},
          scales: {{
            x: {{ ticks: {{ callback: v => v + '%' }} }},
          }},
        }},
      }});
    }}
  </script>
  </div><!-- .page -->
</body>
</html>"""


# ── Entry point ───────────────────────────────────────────────────────────────

def build_and_save(portfolio_history: Optional[dict] = None,
                    live_portfolio: Optional[dict] = None) -> Path:
    """Compute metrics, save equity history, write docs/performance.html.

    live_portfolio: optionales alpaca_client.get_portfolio()-Ergebnis (frischer
    als portfolio_history, siehe _apply_live_equity). Wenn der Aufrufer es schon
    fuer den Coverage-Check/Journal-Sync geholt hat, hier durchreichen statt
    erneut abzufragen.
    """
    if portfolio_history is not None:
        save_equity_history(portfolio_history)

    trades = _load_trades()
    eq_history = _load_equity_history()

    all_trades = trades.get("closed", []) + trades.get("open", [])
    entry_dates = [t["entry_date"] for t in all_trades if t.get("entry_date")]
    trim_from = min(entry_dates) if entry_dates else None

    tm = _trade_metrics(trades.get("closed", []), trades.get("open", []))
    em = _equity_metrics(eq_history, trim_from=trim_from)
    em = _apply_live_equity(em, live_portfolio)
    spy = _fetch_spy_benchmark(em["chart_labels"], em["start_equity"] or 100_000)
    sector_alloc = _sector_allocation(trades.get("open", []))

    PERF_HTML.parent.mkdir(parents=True, exist_ok=True)
    PERF_HTML.write_text(build_html(tm, em, spy, sector_alloc), encoding="utf-8")
    print(f"[PERF] Performance-Dashboard gespeichert → {PERF_HTML}")
    return PERF_HTML
