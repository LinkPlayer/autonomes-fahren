# Ideallinie (Konzept)

> Stand 23.12.2026. Dylans Wunsch: erst darüber reden. **Im Programm ist davon noch nichts.**
> Die Zahlen sind gerechnet, außer es steht „gemessen“ dabei. Womit gerechnet wurde, steht in Abschnitt 6.

## 1. Das Wichtigste

- **Eine Regel für alle Strecken: so kurz wie möglich, nur so rund wie nötig.** „Außen hinein, innen, außen hinaus“ muss man nicht einprogrammieren. Es kommt von selbst heraus, wenn eine Kurve sonst das Tempo begrenzt.
- **Auf der Acht zu Hause bringt die Linie wenig:** 4,5 % bei heutigem Tempo (1,26 m/s), das sind ca. 0,2 s pro Runde. Auf der Beispielstrecke aus dem Regelwerk bringt sie 6 % bei heutigem Tempo und 13 % bei 2 m/s.
- **Die Schwachstelle sind S-Kurven.** Auf der Acht gibt es keine. Auf der Beispielstrecke kommt das simulierte Auto mit dem heutigen Programm dort ab Gas 210 mit einem Rad auf die Linie, bei Gas 230 steht es darüber.
- **1 m Sicht reicht auf der Beispielstrecke bis etwa 2 m/s.** Heute nutzt das Programm in Kurven ca. 0,7 m (gemessen).

![Ideallinie auf der Acht, auf der Beispielstrecke und in einer S-Kurve, dazu der Gewinn je Sichtweite](bilder/ideallinie_konzept.png)

Orange ist die schnellste Linie, gestrichelt die Spurmitte. Bei der S-Kurve zeigen die hellen Bänder die Breite des Autos.

## 2. Welche Linie ist die schnellste?

Zwei Dinge ziehen in verschiedene Richtungen: Der **kurze Weg** will nach innen, der **weite Bogen** erlaubt mehr Tempo in der Kurve. Wie viel der weite Bogen bringt, hängt davon ab, wie lang die Kurve ist:

| Höchstes Tempo durch die Kurve (zwischen zwei Geraden) | in der Mitte | Linie, ±8 cm Platz | Linie, ±12 cm Platz |
|---|---|---|---|
| 45° | 2,05 m/s | 3,28 m/s | 3,88 m/s |
| 90° | 1,59 m/s | 2,01 m/s | 2,25 m/s |
| 180° | 1,46 m/s | 1,54 m/s | 1,60 m/s |
| 270° (wie die Schleifen der Acht) | 1,43 m/s | 1,45 m/s | 1,46 m/s |
| S-Kurve: 90° links, dann 90° rechts | 1,52 m/s | 2,01 m/s | 2,42 m/s |

- **Kurze Kurven und S-Kurven:** Die Linie bringt sehr viel, eine S-Kurve wird fast gerade.
- **Lange Kurven:** Man kann nicht 270° lang „weit außen herum“ fahren. Dort begrenzen der Lenkeinschlag und die Haftung das Tempo, egal welche Linie.
- **Acht:** Die ausgerechnete Linie sieht genau so aus, wie Dylan sie beschrieben hat: ca. 5 cm außen hinein, in der Mitte der Schleife 12 cm innen, ca. 4 cm außen hinaus, in der Kreuzung auf die andere Seite wechseln. Sie spart nur wenig Zeit, weil die Schleifen so lang sind. Mit der Sicht, die wir haben, bleibt davon fast nichts übrig.
- **Rennstrecke:** Mit einem festen Gas für die ganze Runde wären auf der Beispielstrecke in der Mitte höchstens ca. 1,5 m/s möglich, auf der Linie ca. 2,1 m/s. Die Linie ist also die Voraussetzung für mehr Tempo.
- **Andere Strecken:** Auf 20 ausgewürfelten Strecken aus offiziellen Teilen bringt die Linie bei höchstens 2 m/s im Median 6 % (2 bis 11 %). Je mehr lange Kurven, desto weniger.

## 3. Wie weit vorausschauen, und wofür?

| Bereich vor dem Auto | wofür | heute |
|---|---|---|
| 0 bis 0,5 m | **Lenken.** Vom Bild bis zur Wirkung vergehen 0,16 s, bei 2 m/s sind das schon 32 cm. | wird genutzt |
| 0,5 bis 1 m | **Linie.** Wo muss das Auto am Anfang der nächsten Kurve sein? | endet bei ca. 0,7 m (gemessen) |
| bis zum Ende der Sicht | **Tempo.** Reicht der Platz, um rechtzeitig langsamer zu werden? | nur über die Krümmung |

**Warum endet es heute bei 0,7 m?** Das Programm sucht die Linien Bildzeile für Bildzeile. Es kommt nur bis zu der Stelle, an der sich die Spur um ca. 90° gedreht hat, denn dort liegt der höchste Punkt der Linie im Bild. Was nach einer 90°-Kurve kommt, sieht es erst in der Kurve. Im Bild ist mehr da (gemessen): in Linkskurven ca. 0,9 m, in Rechtskurven ca. 1,3 m, auf Geraden über 1,5 m. Die Mittelpunkte selbst sind genau: bis 0,8 m im Median 4 mm daneben, bis 1,2 m 9 mm.

**Unbekannte Strecke, zwei Regeln:**

1. **Am Ende der Sicht muss alles möglich sein.** Der Plan endet immer nahe der Mitte, parallel zur Spur, mit fast gerader Lenkung und höchstens ca. 1,9 m/s. Von dort ist jede offizielle Kurve noch fahrbar.
2. **Solange das Ende einer Kurve nicht zu sehen ist, geht sie weiter.** Erst wenn der Ausgang im Bild ist, darf sich das Auto nach außen treiben lassen.

**Bremsen:** Weniger Gas bremst kräftig: von 1,2 auf 0,5 m/s in 0,3 s, also 2,5 bis 3 m/s² (gemessen 23.12., sechs Fahrten). Auf einer Geraden wären deshalb schon mit der heutigen Sicht gut 2 m/s möglich (gerechnet). Die Sicht begrenzt vor allem, wie gut die Linie wird.

**Eine Karte merken bringt kaum etwas:** Auf der Rennstrecke darf man nicht üben, und ein Versuch ist nur eine Runde lang. Ob sich das Auto nach einem ungültigen Versuch etwas merken darf, steht nicht im Regelwerk.

## 4. So könnte das Programm aussehen

1. **Weg statt Kreisbogen.** Die Kamera liefert Punkte der Spurmitte, alle 8 cm bis zum Ende der Sicht. Ein einziger Kreisbogen kann „erst links, dann rechts“ nicht darstellen. Dafür muss das Programm der Linie auch über ihren höchsten Punkt hinaus folgen.
2. **Schlauch.** Um die Mitte liegt ein erlaubter Streifen, am Anfang ±4 cm, später ±8 und ±12 cm. Bei ±12 cm bleiben 5 cm zwischen Rad und Linie. Wo die Kamera unsicher ist, wird er schmaler.
3. **Gummiband.** Im Schlauch liegt ein Band vom Auto bis zum Ende der Sicht. Es zieht sich kurz (wie ein Faden) und lässt sich nicht knicken (wie ein Draht). Wie steif es ist, ist der eine wichtige Einstellwert. In jedem neuen Bild wird es nur ein Stück nachgezogen, das kostet wenig Rechenzeit.
4. **Tempo.** Vom Ende der Sicht rückwärts: Wie schnell darf das Auto an jedem Punkt sein, damit es vor der nächsten Kurve noch rechtzeitig langsamer wird?
5. **Der K64 bleibt fast gleich.** Die Kamera schickt weiter `nah` / `mitte` / `fern`, nur gemessen zum Band statt zur Spurmitte. `INNEN_R` macht heute schon etwas Ähnliches, aber fest und ohne vorauszuschauen.
6. **Rückfall.** Ist das Bild unsicher oder kommt der Weg aus dem Gedächtnis, gilt wieder die Mitte wie heute.

**Besondere Stellen**, für die es keine eigene Regel braucht:

| Stelle | was das Band macht |
|---|---|
| Kreuzung | geradeaus, aber schräg durch den Schlauch: gut zum Seitenwechsel (Dylans Idee) |
| S-Kurve | fast gerade durch, der Ausgang der ersten Kurve ist die Einfahrt der zweiten |
| Welle (±4,5 cm) | gerade durch |
| Ziel und Würfel | Schlauch auf 0: zurück in die Mitte, dann halten |

## 5. Reihenfolge

1. **`3.0.0-beta.5` auf der Acht fahren** (Dylan, 23.12., erledigt): Gas 210 sauber mit 4,5 s pro Runde, mit Gas 230 rutschte Otto in der linken Schleife hinaus. Damit kennen wir die Haftung: ca. 3,5 m/s² links, 4 m/s² rechts. Ab `3.0.0-beta.6` gibt er deshalb auf den Geraden mehr Gas als in den Schleifen, das ist der erste einfache Schritt zu Punkt 6.
   - **Von außen anfahren, die einfache Form** (Dylans Idee, 23.12., ab `3.0.0-beta.8`, `SEITE` im Profil): Nach einer Schleife bleibt Otto auf der Seite, auf der er herauskommt. Auf der Acht ist das die Außenseite der nächsten Schleife. Das ist ein Stück Ideallinie ohne Vorausschauen, geht aber nur, weil sich die Schleifen immer abwechseln. Auf der Beispielstrecke ist es gerechnet 0,2 bis 0,5 s pro Runde langsamer als ohne: Dort muss Otto sehen, wohin die nächste Kurve geht, also Punkt 2 und 3.
2. Kamera am PC: Weg aus Punkten, Ziel 1 m Sicht. Das macht auch das Lenken ruhiger: Heute ist der fernste Zielpunkt nur 60 cm weit weg, deshalb pendelt Otto, sobald der K64 weiter vorausrechnet (`VOR` 200, `3.0.0-beta.7`). Geprüft an den Aufnahmen von der Acht, dort ist die Lage des Autos genau bekannt.
3. Gummiband in der Simulation: Acht, S-Strecke, Beispielstrecke, viele ausgewürfelte Strecken. Erst weiter, wenn das Auto nie hinausfährt und überall schneller ist als heute.
4. Am Auto auf der Acht: Schlauch ±4, dann ±8, dann ±12 cm, zuerst immer mit bekanntem Gas.
5. **S-Kurven auf einer echten Strecke, erst nächstes Jahr** (siehe unten). Vorher geht das nur in der Simulation.
6. Gas nach Plan. Dafür braucht der K64 eine schnellere Gas-Rampe (heute 150 µs pro Sekunde, das sind nur ca. 0,75 m/s mehr pro Sekunde).

**S-Strecke:** Dylans Kurventeile lassen sich nicht andersherum anstecken, für S-Kurven müssen sie getauscht werden. Das geht erst nächstes Jahr (Dylan 23.12.). Gebraucht werden dann zehn Kurventeile in die eine und zwei in die andere Richtung. Das gibt eine geschlossene Strecke ohne weitere Teile: ca. 1,5 × 2,1 m, 4,2 m pro Runde. Vorhersage mit dem heutigen Programm, größte Abweichung von der Mitte: Gas 140 4 bis 11 cm, Gas 170 8 bis 15 cm, Gas 190 14 bis 19 cm (je nach Richtung; ab 17 cm steht ein Rad auf der Linie). Mit Gas 230 fliegt das simulierte Auto rechts herum in einer von drei Fahrten hinaus.

![Teststrecke mit S-Kurven aus 12 Kurventeilen](bilder/teststrecke_s_kurven.png)

## 6. Womit gerechnet wurde, und was unsicher ist

- **Auto:** engste Bahn 0,42 bis 0,45 m Radius je nach Tempo (gemessen). Haftung 4,3 m/s² quer. **Gemessen am 23.12. abends sind es weniger: ca. 3,5 links und 4 rechts.** Die Tempi in der Tabelle sind also für unsere Reifen ca. 5 bis 10 % zu hoch, der Vergleich der Linien bleibt richtig. Mit 6 m/s² wären sie 15 bis 20 % höher. Beschleunigen 2, Bremsen 2,5 m/s².
- **S-Kurven (Abschnitt 1 und 5):** ganze Kette simuliert, mit dem echten Kamera- und K64-Programm und dem vermessenen Auto. Dieses nachgebaute Auto ist nur auf der Acht geprüft, noch nie an einer echten S-Kurve, und es kannte die Haftgrenze noch nicht: In echt treibt es ab Gas 210 eher weiter hinaus. Am ähnlichsten ist dort der Wechsel von einer Schleife in die andere: Bei Gas 190 liegt das gerechnete Auto dabei typisch 3 bis 4 cm neben dem echten, an der schlechtesten Stelle 8 cm. Die Zahlen für S-Kurven sind also nur ungefähr.
- **Mit vorgegebener Linie** (±12 cm) bleibt dasselbe simulierte Auto in der S-Kurve bei Gas 230 bei 13 cm statt 25 cm neben der Mitte und fährt die Runde in 14,9 statt 15,6 s. Der heutige Lenkregler kann der Linie also folgen, aber nicht genau: An manchen Stellen liegt er 5 bis 7 cm daneben. Deshalb der schmale Schlauch am Anfang.
- **Gummiband:** Ein erster grober Versuch am PC holt bei heutigem Tempo gut die Hälfte des möglichen Gewinns (3 von 6 %). Da ist noch Arbeit nötig.
- **Beispielstrecke:** aus dem Bild im Regelwerk ausgemessen. Sie hat nur 90°-Kurven, das ist für die Linie günstig. Auf ausgewürfelten Strecken mit vielen langen Kurven holt 1 m Sicht bei 2 m/s nur etwa ein Drittel des möglichen Gewinns.

## 7. Offen, mit Dylan klären

- Wie nah an die Linie? Laut Regelwerk ist ein Versuch erst ungültig, wenn mehr als 51 % der Räder den Kontakt zur Strecke verlieren. Ein Rad auf der Linie wäre also noch gültig. Vorschlag: trotzdem mit ±8 cm planen und erst später mehr.
