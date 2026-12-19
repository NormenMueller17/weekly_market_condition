# Testprotokoll: Strategie 1 – Index-Kern mit Volatilitätssteuerung

Festgeschrieben am 2026-12-19, **vor** der Auswertung. Änderungen nur als
datierter Eintrag unter "Abweichungen".

Frage: Schlägt ein täglich gesteuertes S&P-500-Engagement von 0 bis 200 %
(Trendtor + Volatilitätssteuerung) den S&P 500 bei der Rendite nach Kosten,
ohne einen größeren Rückgang als Buy & Hold?

## Vorbelastung (offen benannt)
Eine eng verwandte Variante (SSO 2x, SMA 40 Wochen ±3 %, Ziel-Vola 35 %) wurde
am 2026-11-15 mit `zertifikate/backtest_letf.py` auf S&P-Daten ab 1990 gesehen
(13,5 % p. a. / −35 % gegen 10,8 % / −55 %). Teil A ist daher **kein**
unbeeinflusster Test. Darum entscheidet Teil B mit, dessen Renditen für diese
Regel noch nicht angesehen wurden.

## Hauptvariante M (fest, keine Parametersuche)
- Signal: Tagesschluss des Index.
- Trendtor T: Schluss > SMA200 × 1,03 → an; Schluss < SMA200 × 0,97 → aus;
  dazwischen bleibt der Zustand. Start: aus.
- Volatilität σ20: Standardabweichung der letzten 20 Tagesrenditen × √252.
- Zielengagement e = T × min(2,0; 0,35 / σ20).
- Umschichten nur bei |e_Ziel − e_gehalten| > 0,10 oder bei Wechsel von/auf 0.
- Ausführung: Signal Schluss t, Handel Schluss t+1, Rendite ab t+2.
- Bausteine: e ≤ 1 → Index-ETF e, Geldmarkt 1−e. e > 1 → 2x-ETF (e−1),
  Index-ETF (2−e).

## Kostenmodell
- Index-ETF 0,09 % p. a. Gebühr.
- 2x-ETF: 2·r − (rf + Aufschlag) − 0,89 % p. a.; Aufschlag gegen echte
  SSO-Kurse kalibriert (gleiche Endrendite).
- Geldmarkt: rf − 0,10 % p. a.
- Handelskosten 0,10 % je Seite auf den umgeschichteten Depotanteil
  (Summe der absoluten Gewichtsänderungen aller Bausteine).

## Benchmark
Buy & Hold desselben Index, Gesamtrendite, abzüglich 0,09 % p. a.

## Teil A – S&P 500, 1990-01-01 bis heute
Kurs `^GSPC` für Signale, `^SP500TR` für Renditen, `^IRX` für rf.

## Teil B – noch nicht angesehene Märkte
1. US-Gesamtmarkt (CRSP, Kenneth French: Tages-Mkt-RF + RF), 1926-07 bis 1960-12.
   Signal aus dem kumulierten Gesamtrendite-Index (kein Kursindex vorhanden).
2. DAX (`^GDAXI`, Performanceindex), ab Datenbeginn.
3. Nikkei 225 (`^N225`), ab Datenbeginn, + 1,5 % p. a. Dividende.
4. FTSE 100 (`^FTSE`), ab Datenbeginn, + 3,5 % p. a. Dividende.
5. Hang Seng (`^HSI`), ab Datenbeginn, + 3,5 % p. a. Dividende.

Für 2–5 fehlen lokale Zinsen: gerechnet wird mit rf = 0 für Leihzins und
Geldmarkt zugleich. Der Fehler wirkt in beide Richtungen (zu billiger Hebel,
zu wenig Geldmarktzins) und gleicht sich grob aus. Aufschlag und Gebühren wie
in Teil A.

## Bestehensgrenzen (alle sieben müssen erfüllt sein)
1. Teil A: Rendite p. a. von M mindestens 2,0 Punkte über Buy & Hold.
2. Teil A: größter Rückgang von M nicht größer als bei Buy & Hold.
3. Teil A: Sharpe von M mindestens 0,10 über Buy & Hold.
4. Teil A, Teilzeiträume 1990–2002, 2003–2014, 2015–heute: M schlägt
   Buy & Hold bei der Rendite in mindestens 2 von 3.
5. Teil A unter Stress (Aufschlag +1,0 Punkte, Handelskosten ×2): M schlägt
   Buy & Hold bei der Rendite weiterhin.
6. Teil B: M schlägt Buy & Hold bei der Rendite in mindestens 4 von 5 Märkten.
7. Teil B: größter Rückgang von M nicht größer als bei Buy & Hold in
   mindestens 4 von 5 Märkten.

Nur zur Information (keine Grenze): t-Wert der täglichen Renditedifferenz,
mittleres Engagement, Anteil Zeit außerhalb des Markts, Anteil Tage mit
2x-ETF, Umschichtungen pro Jahr, schlechtestes Kalenderjahr.

Ein t ≥ 2 wird bewusst nicht verlangt: Der Mehrertrag eines Hebels hat hohe
Spurabweichung und wird über 36 Jahre kaum signifikant. Die Breite über fünf
unabhängige Märkte ersetzt die Signifikanz.

## Varianten (nur Information, ändern die Hauptvariante NICHT)
- V0: M ohne Hebel (e max. 1,0) – zeigt, was der Hebel beiträgt.
- V1: M ohne Trendtor – zeigt, was das Trendtor beiträgt.
- V2: M mit VIX statt σ20 (nur Teil A, VIX ab 1990).
- V3: Marktampel aus dem Zertifikate-Regelwerk statt Trendtor (Wochenschluss,
  EMA10/50, 200-Wochen-Linie, VIX ≤ 20 / ≥ 25): GRÜN → e wie M ohne Trendtor,
  GELB → halbes e, ROT → 0. Nur Teil A.
- V4: Rücksetzer-Zuschlag aus Pfad A des Zertifikate-Regelwerks: Trendtor an,
  Index 5–15 % unter dem 63-Tage-Hoch und σ20 < 25 % → e = 2,0.
- V5: M mit Wochensignal (Freitagsschluss) statt täglich.

Soll eine Variante M ersetzen, braucht sie ein neues Protokoll.

## Folgen
- Alle sieben erfüllt: Strategie 1 wird als eigenes Repo mit eigenem
  Alpaca-Paper-Konto aufgebaut.
- Grenzen 1–5 erfüllt, 6 oder 7 nicht: Der Vorteil hängt am US-Markt der
  letzten 36 Jahre. Kein Aufbau als Renditemotor.
- Nur Grenzen 2 und 7 erfüllt: Strategie 1 ist Drawdown-Schutz, kein
  Renditemotor, und erfüllt das Ziel des Nutzers (S&P bei der Rendite
  schlagen) nicht.
- In keinem Fall nachträgliche Suche nach Parametern, die bestehen.

## Bekannte Schwächen
Synthetischer 2x-ETF vor 2006. Keine Steuern. Wechselkurse ignoriert (Teil B
in Lokalwährung). Dividenden in Teil B pauschal. Spätere Umsetzung mit
UCITS-Produkten (deutscher Broker) kann andere Kosten haben.

## Ergebnis (2026-12-19, `index_core_backtest.py`, Register: tool `index_core_backtest`)

**Nicht bestanden, 5 von 7 Grenzen.** Kalibrierter SSO-Aufschlag 0,79 % über T-Bill.

| Markt | M Rendite | B&H Rendite | M DD | B&H DD | M Sharpe | B&H Sharpe |
|---|---|---|---|---|---|---|
| A: S&P 500 1990–2026 | 14,2 % | 10,6 % | −38 % | −55 % | 0,58 | 0,50 |
| B: US CRSP 1927–1960 | 13,0 % | 7,8 % | −68 % | −84 % | 0,67 | 0,45 |
| B: DAX 1988– | 11,3 % | 7,9 % | −48 % | −73 % | 0,55 | 0,46 |
| B: Nikkei 1966– | 9,7 % | 8,0 % | −60 % | −77 % | 0,51 | 0,48 |
| B: FTSE 100 1984– | 9,5 % | 9,0 % | **−55 %** | −47 % | 0,53 | 0,59 |
| B: Hang Seng 1988– | 11,2 % | 9,6 % | **−76 %** | −64 % | 0,54 | 0,49 |

Verfehlt: Grenze 3 (Sharpe +0,08 statt +0,10) und Grenze 7 (DD nur in 3 von 5
Märkten besser). Rendite schlägt Buy & Hold in allen sechs Datensätzen, auch
unter Stress (13,1 %); kein t-Wert erreicht 2.

Varianten: ohne Hebel (V0) beste Sharpe in A (0,63), aber unter B&H-Rendite;
ohne Trendtor (V1) t 2,42, aber DD −76 bis −97 %. Der Mehrertrag kommt aus dem
Hebel, das Trendtor ist Drawdown-Versicherung. Aus dem Zertifikate-Regelwerk:
VIX statt σ20 (V2) und Marktampel (V3) schlechter, Rücksetzer-Zuschlag (V4)
ohne Wirkung. Wochensignal (V5) etwas weniger Rendite, halbe Umschichtungen.

Folge laut Protokoll: kein Aufbau als Renditemotor, keine Parametersuche.

## Abweichungen
2026-12-19, vor der Auswertung (nur Datenumfang angesehen): In Teil B beginnt
die Wertung für Strategie und Buy & Hold gleichermaßen erst nach 250
Handelstagen Vorlauf, damit SMA200 und σ20 gefüllt sind. Sonst stünde M im
ersten Jahr zwangsweise in Geldmarkt. Teil A nutzt die Daten ab 1988 als
Vorlauf, gewertet wird wie festgelegt ab 1990-01-01. Im Modell werden die
Gewichte zwischen den Umschichtungen nicht fortgeschrieben (Drift laut
TQQQ-Projekt < 0,1 Punkte).
