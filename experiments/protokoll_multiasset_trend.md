# Testprotokoll: Strategie 2 – Trendfolge über Anlageklassen

Festgeschrieben am 2026-12-19, **vor** der Auswertung. Angesehen wurden nur
Datenbeginn und Lücken der Reihen, keine Renditen. Änderungen nur als
datierter Eintrag unter "Abweichungen".

Frage: Schlägt ein monatlich gesteuertes Depot aus acht Anlageklassen-ETFs
mit absolutem 12-Monats-Trendfilter und Gewichtung nach umgekehrter
Schwankung den S&P 500 bei der Rendite – oder liefert es wenigstens
deutlich bessere Rendite je Risiko?

Erwartung vorab (aus der Strategievorstellung): eher Stabilisator als
Renditemotor. Die Renditegrenzen werden trotzdem gestellt, weil das Ziel des
Nutzers ist, den S&P bei der Rendite zu schlagen.

## Regel M (fest, keine Parametersuche)
- Universum Teil A: SPY, EFA, EEM, VNQ, IEF, TLT, GLD, DBC (bereinigte Kurse,
  ETF-Gebühren sind darin enthalten).
- Am letzten Handelstag jedes Monats (Schluss t):
  - Trendfilter: Anlage zulässig, wenn ihre Rendite der letzten 252
    Handelstage über der des Geldmarkts im selben Zeitraum liegt.
  - Gewicht je zulässiger Anlage ∝ 1 / σ63 (Schwankung der letzten 63 Tage).
  - Skalierung auf 12 % Ziel-Schwankung des Depots (Kovarianz der letzten
    63 Tage), Gesamtengagement höchstens 100 %. Rest Geldmarkt.
- Handel zum Schluss t+1. Zwischen den Terminen laufen die Gewichte mit
  den Kursen (keine tägliche Neugewichtung).
- Geldmarkt: T-Bill (^IRX) − 0,10 % p. a. Handelskosten 0,10 % je Seite auf
  den umgeschichteten Anteil.

## Teil A – echte ETFs, gewertet 2007-03-01 bis heute
Erster vollständiger Signaltermin nach 252 Tagen Historie aller acht ETFs
(DBC ab 2006-02). Benchmark: SPY (Gesamtrendite). Zur Information: 60/40
SPY/IEF, monatlich neu gewichtet.

## Teil B – Langzeit-Ersatz, gewertet 1970-01-01 bis heute (noch nicht angesehen)
Anlagen, sobald Daten für Signal und Schwankung vorliegen:
- US-Aktien: ^GSPC + 3,5 % p. a. Dividende bis 1987, ab 1988 ^SP500TR.
- US-Staatsanleihe 10 J. synthetisch aus ^TNX: täglicher Neupreis einer
  Par-Anleihe (Kupon = Vortagesrendite, halbjährlich, 10 J.) plus Kupon.
- Nikkei 225 (+1,5 % p. a.), FTSE 100 (+3,5 %), DAX (Performanceindex),
  Hang Seng (+3,5 %), jeweils Lokalwährung, ohne Wechselkurs.
- Kein Gold, keine Rohstoffe, keine Immobilien (keine freien Langzeitreihen).
Benchmark: US-Aktien wie oben.

## Bestehensgrenzen (alle sieben müssen erfüllt sein)
1. Teil A: Rendite p. a. von M über SPY.
2. Teil A: Sharpe von M mindestens 0,10 über SPY.
3. Teil A: größter Rückgang von M höchstens halb so groß wie bei SPY.
4. Teil A, Teilzeiträume 2007-03–2013, 2014–2019, 2020–heute: M schlägt SPY
   bei der Rendite in mindestens 2 von 3.
5. Teil A unter Stress (Kosten 0,20 % je Seite, Handel erst zum Schluss t+2):
   Rendite von M weiterhin über SPY.
6. Teil B: Sharpe von M mindestens 0,10 über US-Aktien und größter Rückgang
   höchstens halb so groß.
7. Teil B: Rendite p. a. von M über US-Aktien.

Nur zur Information: mittleres Engagement, Anteil je Anlage, Umschlag pro
Jahr, schlechtestes Jahr; Varianten gleichgewichtet statt nach Schwankung,
ohne Trendfilter, sowie mit Hebel bis 2,0 und 20 % Ziel-Schwankung
(Leihzins T-Bill + 0,8 %).

## Folgen
- Alle sieben erfüllt: Strategie 2 wird als eigenes Repo mit eigenem
  Alpaca-Paper-Konto aufgebaut.
- 2, 3 und 6 erfüllt, Renditegrenzen nicht: Strategie 2 ist ein
  Stabilisator. Sie erfüllt das Ziel des Nutzers nicht; Aufbau nur, wenn der
  Nutzer das Ziel ändert.
- Sonst: Strategie 2 wird nicht weiterverfolgt.
- In keinem Fall nachträgliche Suche nach Parametern, die bestehen.

## Bekannte Schwächen
Teil A nur 20 Jahre. Teil B ohne Gold/Rohstoffe und ohne Wechselkurse,
Dividenden pauschal, Anleihe synthetisch. Keine Steuern. Für den deutschen
Broker später UCITS-Ersatz nötig.

## Ergebnis (2026-12-19, `multiasset_trend_backtest.py`, Register: tool `multiasset_trend_backtest`)

Vorab-Kontrollen: 100 % SPY im Simulator = SPY (10,67 %); synthetische
10J-Anleihe korreliert 0,95 mit IEF.

**Nicht bestanden, 2 von 7 Grenzen** (erfüllt: 3 und 6).

| | Rendite p. a. | max. Rückgang | Sharpe |
|---|---|---|---|
| A: M 2007-03–2026 | 5,4 % | −23 % | 0,44 |
| A: SPY | 10,7 % | −55 % | 0,54 |
| A: 60/40 SPY/IEF (Info) | 8,0 % | −32 % | 0,62 |
| B: M 1970–2026 | 9,6 % | −25 % | 0,53 |
| B: US-Aktien | 10,7 % | −55 % | 0,42 |

Teilzeiträume A: M schlägt SPY nur 2007–2013 (8,3 vs. 6,3 %, Finanzkrise),
2014–2019 2,5 vs. 11,9 %, 2020–heute 5,1 vs. 14,1 %. Stress 5,0 %.
Varianten: gleichgewichtet und ohne Trendfilter ähnlich; mit Hebel bis 2,0
A 8,0 % (DD −44 %), B 13,0 % (DD −48 %).

Deutung: In echten ETFs seit 2007 schlechter als ein einfaches 60/40-Depot,
auch je Risikoeinheit. Der Trendfilter trägt kaum bei (ohne Filter gleiche
Rendite, Sharpe sogar höher). In der Langzeitreihe guter Drawdown-Schutz bei
etwas weniger Rendite – das bekannte Muster „Versicherung, kein Motor“.
Folge laut Protokoll („sonst“): nicht weiterverfolgen, da auch Grenze 2
verfehlt ist.

## Abweichungen
(keine)
