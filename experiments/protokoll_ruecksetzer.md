# Testprotokoll: Strategie 3 – Rücksetzer im Aufwärtstrend

Festgeschrieben am 2026-12-19, **vor** der Auswertung. Angesehen wurden nur
Datenumfang und Abdeckung, keine Renditen. Änderungen nur als datierter
Eintrag unter "Abweichungen".

Frage: Bringt der Kauf kurzer Rücksetzer (RSI(2) < 10) in Titeln über ihrem
200-Tage-Schnitt bei steigendem Gesamtmarkt einen messbaren Vorteil, und
schlägt die Strategie den S&P 500 bei der Rendite?

## Datenlage (vorab gemessen)
- Mitgliedschaft im S&P 500 je Tag: fja05680/sp500 (GitHub, Basis Clenow/
  Norgate bis 2019, danach Wikipedia-Pflege), ab 1996.
- Kurse: Yahoo (bereinigt). Für 757 von 1.128 Titeln vorhanden. Abdeckung der
  Mitgliedstage: 2000 47 %, 2008 61 %, 2016 76 %, 2020 87 %, 2026 98 %;
  gesamt 72 %. Es fehlen vor allem Pleiten und Übernahmen – genau die Fälle,
  in denen Rücksetzer-Käufe verlieren. **Teil B ist deshalb zugunsten der
  Strategie verzerrt.** Mögliche Ticker-Wiederverwendung (anderes Unternehmen
  unter altem Kürzel) ist nicht bereinigt.
- 31 ETFs ohne Überlebensverzerrung, alle mit Daten ab spätestens 2001:
  SPY QQQ DIA IWM MDY, 9 Sektor-SPDRs (XLB XLE XLF XLI XLK XLP XLU XLV XLY),
  17 Länder-ETFs (EWJ EWG EWU EWC EWA EWH EWS EWL EWQ EWI EWP EWN EWD EWW EWT
  EWY EWZ).

## Regel (fest, keine Parametersuche)
- Marktfilter: SPY-Schluss > SMA200 von SPY am Signaltag.
- Titelfilter: Schluss > eigener SMA200; in Teil B zusätzlich S&P-500-Mitglied
  am Signaltag; mindestens 200 Tage Historie.
- Einstieg: RSI(2) nach Wilder < 10 am Schluss t → Kauf zum Schluss t
  (live: Berechnung kurz vor Schluss, Market-on-Close).
- Ausstieg: erster Schluss > SMA5 → Verkauf zu diesem Schluss; spätestens am
  10. Handelstag nach dem Einstieg zum Schluss. Kein Stop.
- Depot: max. 10 Positionen à 10 % der aktuellen Equity; je Titel nur eine
  Position; bei mehr Signalen als freien Plätzen zuerst niedrigster RSI(2),
  dann alphabetisch. Freies Kapital in Geldmarkt (T-Bill − 0,10 % p. a.).
- Kosten: 0,10 % je Seite.

## Vergleichsgruppe (Placebo)
Für jedes Signal 20 Zufallstrades (Startwert 42) in Titeln, die am selben Tag
Markt- und Titelfilter erfüllen (ohne RSI-Bedingung), mit gleichem Einstieg
und gleicher Haltedauer. Vorteil je Signal = Signalrendite − Mittel der
Placebos. Signifikanz: Vorteile je Einstiegstag gemittelt, t-Wert über die
Einstiegstage. Signal-Ebene: alle Signale, je Titel nacheinander (kein neues
Signal, solange ein Signal-Trade im Titel läuft), unabhängig von freien Plätzen.

## Teil A – Mechanismus ohne Überlebensverzerrung: 31 ETFs, 2001–2026
## Teil B – Einzelaktien: S&P-500-Mitglieder, 2000–2026, Kernzeitraum 2016–2026

## Bestehensgrenzen (alle sieben müssen erfüllt sein)
1. Teil A: Vorteil je Signal > 0 mit t ≥ 2.
2. Teil A: Vorteil > 0 in allen drei Teilzeiträumen 2001–2008, 2009–2017,
   2018–2026.
3. Teil A: Vorteil > 0 auch bei Einstieg zur Eröffnung des Folgetags
   (Placebo ebenso).
4. Teil B gesamt: Vorteil je Signal > 0 mit t ≥ 2.
5. Teil B 2016–2026: Vorteil je Signal > 0 mit t ≥ 2.
6. Teil B 2016–2026: Depotrendite p. a. (nach Kosten) über SPY (Gesamtrendite).
7. Teil B 2016–2026: größter Rückgang des Depots nicht größer als bei SPY.

Nur zur Information: Depotkennzahlen Teil A und Teil B gesamt, Trefferquote,
Ø Haltedauer, Ø Investitionsgrad, Trades pro Jahr, Kosten 0,20 % je Seite,
Variante „freies Kapital in SPY statt Geldmarkt“, Variante 20 Plätze à 10 %
(2x Margin, Leihzins T-Bill + 1,0 %).

## Folgen
- Alle sieben erfüllt: Strategie 3 wird als eigenes Repo mit eigenem
  Alpaca-Paper-Konto aufgebaut. Vor Echtgeld zusätzlich ein Test mit
  überlebensfreien Kaufdaten (z. B. Norgate), weil Teil B verzerrt ist.
- 1–3 erfüllt, 4–7 nicht alle: Der Mechanismus existiert, aber der Nachweis,
  dass er mit Einzelaktien den S&P schlägt, fehlt. Kein Aufbau als
  Renditemotor; Entscheidung über Kaufdaten oder ETF-Variante beim Nutzer.
- 1–3 nicht erfüllt: Strategie 3 wird nicht weiterverfolgt, auch wenn Teil B
  gut aussieht (dann wäre es vermutlich Überlebensverzerrung).
- In keinem Fall nachträgliche Suche nach Parametern, die bestehen.

## Bekannte Schwächen
Kauf zum Schluss am Signaltag setzt voraus, dass die Berechnung kurz vor
Börsenschluss das Signal trifft. Keine Steuern. Mitgliedsliste vor 2001 laut
Quelle evtl. unvollständig. Ticker-Wiederverwendung nicht bereinigt.

## Ergebnis (2026-12-19, `pullback_backtest.py`, Register: tool `pullback_backtest`)

**Nicht bestanden, 6 von 7 Grenzen** – verfehlt ist Grenze 6 (Rendite über SPY).

| | Vorteil ggü. Zufallseinstieg je Signal | t | Ø Rendite je Signal |
|---|---|---|---|
| A: ETFs 2001–2026 | +0,10 % | 3,00 | +0,41 % |
| A: 2001–2008 / 2009–2017 / 2018–2026 | +0,21 / +0,06 / +0,08 % | 4,7 / 0,8 / 0,8 | |
| A: Einstieg Folgetag-Eröffnung | +0,09 % | 2,56 | |
| B: Aktien 2000–2026 | +0,12 % | 5,82 | +0,41 % |
| B: 2000–07 / 2008–15 / 2016–26 | +0,18 / +0,14 / +0,09 % | 5,0 / 3,2 / 2,0 | |

Depot: Aktien 2016–2026 **3,0 % p. a.** (DD −29 %) gegen SPY **14,2 %** (DD −34 %);
2000–2026 6,5 % gegen 8,0 %. ETFs 2001–2026 3,8 % gegen 8,8 % (21 % investiert).
Kosten 0,20 % je Seite: −6,4 % p. a. Freies Kapital in SPY und 2x Margin schlechter.

Deutung: Der Mechanismus besteht, ist aber klein (≈ 0,1 % je Trade) und seit
2008 deutlich schwächer. Er ist kleiner als die Kosten eines Hin- und
Rückwegs (0,20 %). Rechnerisch läge das Aktiendepot 2016–2026 selbst ohne
Kosten bei etwa 12–13 % p. a. und damit noch unter SPY – trotz
Überlebensverzerrung zugunsten der Strategie. Bessere Kaufdaten würden das
Ergebnis nur verschlechtern.

Folge laut Protokoll: kein Aufbau als Renditemotor, keine Parametersuche.

## Abweichungen
2026-12-19, vor der Auswertung: Die Kontrolle mit Zufallssignalen statt
RSI-Signalen ergab einen Scheinvorteil (t 1,86), weil der Signal-Trade bei
steigendem Kurs endet (Schluss > SMA5), das Placebo aber nach fester
Haltedauer. Placebos nutzen deshalb **dieselbe Ausstiegsregel** (eigener
Schluss > SMA5, spätestens 10 Tage) statt der gleichen Haltedauer. Danach
Zufallskontrolle t 0,10 bzw. 1,31 (zwei Startwerte) – Rauschen. Echte
Signale waren zu diesem Zeitpunkt noch nicht ausgewertet.
