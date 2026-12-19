# Strategieprüfung Dezember 2026 – Erkenntnisse und Entscheidungen

Stand 2026-12-19. Zweck: Entscheidungsgrundlage für künftige Strategiefragen.
Vor jeder neuen Strategieidee hier nachsehen, was schon geprüft wurde und warum
es scheiterte.

## 1. Ausgangslage: Live-System (O'Neil/Minervini-Ansatz), 21.04.–18.12.2026

| | Depot | S&P 500 (SPY) |
|---|---|---|
| Rendite | −11 bis −15 % | +3,5 % |
| Apr–Jun / Jul–Sep / Okt–Dez | +11,1 / **−14,3** / −5,9 % | +5,6 / +3,1 / −5,1 % |
| Tagesvola annualisiert | 43 % | 16 % |
| Upside- / Downside-Capture | 1,53 / 1,76 | 1 / 1 |

- 55 Trades, 19 von 46 geschlossenen im Plus, Profit-Faktor 1,02, Median
  −0,31 R, 41 von 46 Ausstiegen per Stop. VSH + NTRA = 23k $ von 34k $
  Bruttogewinn; ohne sie −22k $.
- 45 von 55 Käufen ohne Basismuster; 54 von 55 im Regime „bullish“ – der
  Kauffilter hat live nie gebremst.
- Der größte Verlust (Q3) entstand im **steigenden** Markt. Das Marktumfeld ist
  daher nicht die Hauptursache; die Titelauswahl hat keinen Vorteil (Forward-
  Test 78 Wochen: +0,7 Pkt., Rauschen).
- Offen: Journal netto ≈ ±0 $, Konto ≈ −11k $. Ohne Broker-Abgleich ungeklärt.
- 15,2k $ (≈ 17 %) seit Juli in AVNS eingefroren.

## 2. Getestete Alternativen (alle mit vorab festgeschriebenem Protokoll)

| Test | Ergebnis | Kern der Aussage | Protokoll |
|---|---|---|---|
| Index 2x + Vola-Steuerung + Trendtor (Strategie 1) | nicht bestanden 5/7 | schlägt B&H bei der Rendite in allen 6 Datensätzen (S&P 1990+: 14,2 vs. 10,6 %), aber Sharpe-Plus nur 0,08 und Drawdown bei FTSE/Hang Seng schlechter. Mehrertrag = Hebel, Trendtor = Drawdown-Versicherung | `protokoll_indexkern.md` |
| Rücksetzer-Kauf RSI(2) im Aufwärtstrend (Strategie 3) | nicht bestanden 6/7 | Vorteil real (≈ +0,1 % je Trade, t 3,0 ETFs / 5,8 Aktien), seit 2008 schwächer, aber kleiner als 0,20 % Kosten: Aktiendepot 2016+ 3,0 % vs. SPY 14,2 % | `protokoll_ruecksetzer.md` |
| Nachkaufen in Gewinner (Pyramidisieren) | nicht bestanden 2/7 | +5/+10 % sagt nichts über den weiteren Verlauf; PF in allen Varianten gleich. Trend-Template-System selbst im Depot 1,3 % p. a. vs. SPY 14,6 % | `protokoll_nachkauf.md` |
| Multi-Asset-Trend, 8 ETFs inkl. Gold/Rohstoffe (Strategie 2) | nicht bestanden 2/7 | ETFs 2007–2026: 5,4 % vs. SPY 10,7 %, Sharpe 0,44 – schlechter als einfaches 60/40 (8,0 %, Sharpe 0,62). Nur in der Finanzkrise vorn. Langzeit 1970+ (ohne Gold): 9,6 vs. 10,7 %, DD −25 vs. −55 %. Trendfilter trägt kaum bei | `protokoll_multiasset_trend.md` |

Früher verworfen (siehe Gedächtnis/Protokolle): 12-1-Momentum (auch CRSP, nach
1994 verblasst), Sektor-Rotation (Walk-Forward ohne Vorteil), RS-Hoch vor Kurs,
Gap Down Reversal, VCP-Varianten, EasyVelope (nur Drawdown-Schutz).

Bausteine aus dem Zertifikate-Regelwerk im Index-Test: VIX statt eigener
Vola schlechter, Marktampel schlechter als der S&P selbst, Rücksetzer-Zuschlag
ohne Wirkung.

## 3. Warum O'Neil/Minervini trotzdem große Gewinner zeigen

- Belegt ist bei Minervini nur die Championship 1997 (155 %, Kleinkonten);
  der Rest ist selbst berichtet. O'Neils Model Book betrachtet Gewinner im
  Nachhinein, ohne Basisrate der Fehlschläge.
- Die regelbasierte Umsetzung existiert: **FFTY (IBD 50) seit 2015: 2,0 % p. a.,
  DD −59 %, gegen SPY 13,1 %, DD −34 %.**
- Große Gewinner sind kein Beleg für einen Vorteil: wenige Aktien erzeugen den
  gesamten Marktgewinn (Bessembinder 2018), jede Ausbruchsstrategie trifft
  zwangsläufig einige. Entscheidend ist, ob sie die vielen Stops bezahlen –
  bei uns nicht.
- Was nicht automatisierbar ist (Story-Urteil, Tape-Reading), lässt sich auch
  nicht prüfen; Konzentration ist mehr Risiko, kein Vorteil.

## 4. Methodische Lehren

- Protokoll mit Bestehensgrenzen **vor** dem Lauf; Urteile nicht nachträglich
  aufweichen, keine Parametersuche nach einem Fehlschlag.
- Wenn eine Variante schon einmal gesehen wurde, muss ein unberührter
  Datensatz mitentscheiden (z. B. CRSP 1926–1960, Auslandsindizes).
- Placebo-Vergleiche brauchen **dieselbe Ausstiegsregel**, nicht dieselbe
  Haltedauer – sonst entsteht ein Scheinvorteil (bei Zufallssignalen t 1,86).
- Kostenlose Kursdaten (Yahoo) decken nur 72 % der historischen
  S&P-Mitgliedstage ab (2000: 47 %). Die Lücken begünstigen Kauf-Strategien;
  ein Fehlschlag trotz dieser Verzerrung ist belastbar.
- Für Einzeltitel braucht ein positives Ergebnis überlebensfreie Kaufdaten
  (z. B. Norgate), bevor Echtgeld fließt.

## 5. Gesamtbild und Entscheidungen

- Kein Auswahl- oder Timing-Ansatz hat mit frei verfügbaren Daten einen
  Vorteil gezeigt, der die Kosten deckt. Mehrrendite über SPY entstand nur
  durch mehr Marktengagement (Hebel).
- Entscheidungen des Nutzers (2026-12-19): Ziel bleibt, den S&P bei der
  Rendite zu schlagen; Hebel 2x wäre akzeptabel gewesen, Strategie 1 wurde
  trotzdem **nicht** aufgesetzt. Das aktuelle Portfolio bleibt unverändert;
  der Vorschlag Kern (SPY) + Satellit (Live-System) wurde abgelehnt.
- Strategie 2 auf Wunsch des Nutzers nachgetestet (2026-12-19): nicht
  bestanden, nicht weiterverfolgt.
- Offene Optionen für später: Strategie 1 als bewusste
  Risikoentscheidung (kein Edge); Konto/Journal-Lücke abgleichen;
  überlebensfreie Daten kaufen, falls ein Einzeltitel-Ansatz je besteht.
