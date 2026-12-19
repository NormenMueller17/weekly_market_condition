# Testprotokoll: Nachkaufen in Gewinner (Pyramidisieren)

Festgeschrieben am 2026-12-19, **vor** der Auswertung. Angesehen wurden nur
Datenumfang und Aufbau der Caches, keine Renditen. Änderungen nur als
datierter Eintrag unter "Abweichungen".

Frage: Verbessert es ein Ausbruchssystem nach Minervini/O'Neil, mit halber
Position zu starten und erst bei Bestätigung auf die volle Position
aufzustocken – bei gleichem maximalem Kapitaleinsatz je Trade? Und schlägt
das System damit den S&P 500?

## Daten
- Teil A: `.cache/gdr_ohlcv_10y.pkl` – Tages-OHLCV, 3.586 Titel des heutigen
  Nasdaq-Screener-Universums (Marktkapitalisierung ≥ 300 Mio. $), ca.
  2016-12 bis 2026-12. Nur heutige Überlebende ⇒ Verzerrung zugunsten von
  Momentum- und Nachkauf-Strategien.
- Teil B: S&P-500-Mitglieder am jeweiligen Tag (fja05680/sp500), Yahoo-Kurse
  (nur Eröffnung und Schluss, 72 % Abdeckung der Mitgliedstage), 2000–2026.

## Basissystem (Ersatz für unser Live-System, fest)
- Marktfilter: SPY-Schluss > SMA200.
- Trend-Template: Schluss > SMA50 > SMA150 > SMA200; SMA200 > SMA200 vor
  21 Tagen; Schluss ≥ 1,30 × 52-Wochen-Tief; Schluss ≥ 0,75 × 52-Wochen-Hoch;
  RS (252-Tage-Rendite, Perzentil im Universum des Tages) ≥ 70.
- Ausbruch: Schluss > höchster Schluss der vorherigen 50 Tage; Teil A
  zusätzlich Volumen ≥ 1,4 × 50-Tage-Durchschnitt; Kurs ≥ 5 $.
- Einstieg: Eröffnung am Folgetag.
- Stop: Einstieg × (1 − s), s = 2,5 × ATR14 / Kurs, begrenzt auf 5–15 %.
  Teil A: Tagestief ≤ Stop ⇒ Ausstieg zum Stop (bei Gap zur Eröffnung).
  Teil B: Schluss ≤ Stop ⇒ Ausstieg zur Folgeeröffnung. ATR in Teil B aus
  absoluten Schlusskurs-Änderungen.
- Trendausstieg: Schluss < SMA50 ⇒ Ausstieg zur Folgeeröffnung.
- Je Titel nur eine Position zur Zeit.

## Varianten
- **Basis:** volle Einheit (1,0) beim Einstieg.
- **P (Hauptvariante):** 0,5 beim Einstieg; +0,25 zur Folgeeröffnung, sobald
  ein Schluss ≥ Einstieg × 1,05; weitere +0,25, sobald ein Schluss ≥
  Einstieg × 1,10. Ausstiege gelten für die ganze Position und sind identisch
  mit der Basis. Maximal 1,0 Einheiten wie die Basis.
- Nur Information: P1 (1,0 + 0,5 + 0,5 bei +10 % / +20 %, also mehr Kapital)
  und P2 (wie P, Schwellen +10 % / +20 %).

## Messung
- Trade-Ebene: Ergebnis je Trade in % einer vollen Einheit, nach Kosten.
  Gepaarte Differenz P − Basis je Trade; t-Wert über Einstiegsmonate
  (Monatsmittel der Differenzen).
- Depot: max. 10 Positionen, volle Einheit = 10 % der Equity zum Einstieg
  (bei P: 5 % + 2,5 % + 2,5 % der Equity zum jeweiligen Zeitpunkt). Bei mehr
  Signalen als Plätzen zuerst höchster RS. Freies Kapital T-Bill − 0,10 %.
- Kosten je Seite: Teil A 0,15 %, Teil B 0,10 %.
- Benchmark: SPY Gesamtrendite.

## Bestehensgrenzen (alle sieben müssen erfüllt sein)
1. Teil A: gepaarte Differenz P − Basis > 0 mit t ≥ 2.
2. Teil A: Profit-Faktor P > Profit-Faktor Basis.
3. Teil A, Depot: Sharpe P ≥ Sharpe Basis + 0,10.
4. Teil A, Depot: größter Rückgang P nicht größer als Basis.
5. Teil A: Differenz > 0 in mindestens 2 von 3 Teilzeiträumen
   (2017–2019, 2020–2022, 2023–2026, nach Einstiegsdatum).
6. Teil B: gepaarte Differenz P − Basis > 0 mit t ≥ 2.
7. Teil A, Depot: Rendite p. a. von P über SPY.

## Folgen
- Alle sieben erfüllt: Nachkauf-Regel wird für das Live-System vorgeschlagen
  (eigenes Umsetzungsprotokoll, Paper-Betrieb).
- 1–6 erfüllt, 7 nicht: Nachkauf verbessert das System, macht es aber nicht
  besser als den Index. Kein Renditemotor; Umsetzung im Live-System
  optional als Risikoverbesserung.
- 1 oder 6 nicht erfüllt: Nachkauf bringt keinen Vorteil, wird nicht
  umgesetzt. Keine Suche nach Schwellen, die bestehen.

## Bekannte Schwächen
Das Ersatzsystem ist nicht identisch mit dem Live-System (keine
Fundamentalfilter, keine Muster, keine Gewinnmitnahme-Stufen). Teil A nur
Überlebende. Teil B ohne Tageshoch/-tief und Volumen. Keine Steuern.

## Ergebnis (2026-12-19, `pyramiding_backtest.py`, Register: tool `pyramiding_backtest`)

**Nicht bestanden, 2 von 7 Grenzen** (erfüllt nur PF knapp höher und DD nicht größer).

| | Basis Ø/Trade | P Ø/Trade | Differenz P − Basis | t | PF Basis / P |
|---|---|---|---|---|---|
| A: 16.074 Trades 2017–2026 | +0,90 % | +0,73 % | −0,17 % | 0,28 | 1,18 / 1,20 |
| B: 9.008 Trades 2000–2026 | +0,83 % | +0,55 % | −0,28 % | −1,25 | 1,27 / 1,27 |

Teilzeiträume A: Differenz in allen drei negativ. Depot A ab 2017: Basis
1,3 % p. a. (DD −69 %), P 2,5 % (DD −63 %), P1 3,1 %, P2 1,8 %; SPY 14,6 %
(DD −34 %). Plausibilisiert: Das Depot nimmt 717 Trades (Ø +0,47 %, PF 1,07),
keine Datenlücken in Haltephasen.

Deutung: Der Profit-Faktor ist in allen Varianten praktisch gleich – ein
Titel, der +5 % oder +10 % geschafft hat, läuft danach nicht besser als
vorher. Gewinner sind früh nicht erkennbar; Nachkaufen verschiebt nur
Kapital, ohne Information zu nutzen. Mehr Kapital (P1) skaliert nur das
Engagement. Nebenbefund: Das Ersatzsystem nach Trend-Template selbst
erreicht im Depot nur 1,3 % p. a. gegen 14,6 % SPY – trotz
Überlebensverzerrung, im Einklang mit FFTY (IBD 50: 2,0 % vs. 13,1 % seit 2015).

Folge laut Protokoll: Nachkauf wird nicht umgesetzt, keine Schwellensuche.

## Abweichungen
(keine)
