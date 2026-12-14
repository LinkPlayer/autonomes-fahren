# Version 2.0 – Spurmodell statt Einzelbild

Branch `v2.0`. Version 1.0 bleibt unverändert (`Kamera/OpenMV/main.py`, Firmware in `K64/`, Branches `simulation` und `main`). 2.0 entsteht hier daneben und ersetzt 1.0 erst, wenn es auf dem Auto besser fährt.

**Stand 14.12.:** In der Simulation und auf deinen Aufnahmen deutlich ruhiger und genauer als 1.0. **Auf der Kamera ist 2.0 noch nie gelaufen.** Der erste Schritt dort ist der Schattenbetrieb: 1.0 lenkt wie bisher, 2.0 rechnet nur mit und malt sein Modell ins Bild der IDE (siehe „Was du ohne Strecke tun kannst“).

## Warum

1.0 wertet jedes Bild für sich aus, in Pixeln, mit harten Entscheidungen (welche Zeile zählt, welches Fenster, kopieren oder messen). Kippt eine Entscheidung von einem Bild zum nächsten, springt der Wert, und der D-Anteil verstärkt den Sprung. Jeder neue Fehlerfall brauchte eine neue Regel. 2.0 rechnet stattdessen mit wenigen physikalischen Größen:

- Die Spur liegt fest auf dem Boden, 51 cm zwischen den Innenkanten, mit Geraden und Kurven (R 47,5 cm).
- Nur das Auto bewegt sich, und wie (Strecke, Drehung), wissen wir ungefähr.
- Was die Kamera jetzt „fern“ sieht, muss sie später „mitte“ und „nah“ wiedersehen (deine Formel). Passt eine Messung nicht dazu, ist sie wahrscheinlich falsch.

## So funktioniert 2.0

Das **Spurmodell** (`kamera/spurmodell.py`) weiß in jedem Moment:

| Größe | Bedeutung |
|---|---|
| `d` | seitliche Lage der Hinterachse zur Spurmitte (mm, + = Auto rechts der Mitte) |
| `th` | Richtung der Spur gegen die Längsachse des Autos (Grad) |
| Krümmung an Stützstellen alle 25 cm | wie stark die Spur dort biegt (Radius = 1 / Krümmung) |
| Tempo-Faktor | wie weit das angenommene Tempo daneben liegt (1,0 = stimmt), seit 14.12. |
| Unsicherheit (Kovarianz) | wie genau es das alles weiß |

Die Stützstellen liegen **fest am Boden**, wie Markierungen auf der Strecke. Pro Bild (Kalman-Filter):

1. **Vorhersage:** Das Auto ist ein Stück gefahren und hat sich gedreht. Die Spur bleibt liegen; im Auto gesehen rutscht sie nach hinten. Was eben „fern“ war, ist jetzt „mitte“. Der Weg ist angenommenes Tempo × Zeit × Tempo-Faktor. Die Unsicherheit wächst etwas (Tempo nur geschätzt, Lenkung mit Spiel), am fernen Ende kommt unbekannte Spur dazu.
2. **Kanten suchen:** Das Modell rechnet vor, wo die Randlinien in jeder Bildzeile liegen müssen. Gesucht wird nur in einem Fenster darum (`kamera/kantensuche.py`). Wie breit das Fenster ist, hängt davon ab, wie sicher sich das Modell ist. So sieht die Kamera an einer Kreuzung die eigene Spur statt der kreuzenden. Beim Start und wenn das Modell unsicher ist, nimmt sie die Kanten des Scanners von 1.0.

   Auf der Kamera läuft die Suche in den Fenstern als Viper-Funktion. Beim ersten Bild rechnet sie einmal zusätzlich in Python; gibt es einen Unterschied, bleibt sie bei Python.
3. **Vergleichen:** Jede Kante soll 255 mm links oder rechts der Spurmitte liegen. Die Abweichung von der Vorhersage heißt Innovation. Eine Kante zählt nicht, wenn
   - sie weiter weg liegt, als Modell und Messung zusammen erklären können (3 Sigma),
   - ihre Linie quer zur Spur läuft (Rand einer Kreuzung, Seitenarm),
   - oder sie hinter einer Lücke, einem Sprung oder einem Knick liegt und nicht genau zur Vorhersage passt (andere Seite des Ovals, Spur nach einer Kreuzung).

   Hinter der fernsten Kante, die im letzten Bild gepasst hat, ist die Vorhersage nur hochgerechnet. Dort gibt die Prüfung (und das Suchfenster) mehr Spielraum, so viel wie eine unerwartete Kurve R 47,5 cm seitlich ausmacht. Sonst hielt das Modell an einer falschen Hochrechnung fest und warf die echten Kanten weg (seit 14.12.).
4. **Verbessern:** Die übrigen Kanten verschieben das Modell (iteriertes Kalman-Update). Dabei passt auch der Tempo-Faktor sich an: Rutschen die Kanten schneller durchs Bild als vorhergesagt, fährt das Auto schneller als angenommen.

   Vorwissen dabei:
   - Die Spur ist eher gerade.
   - Die Krümmung ändert sich glatt (kein Hin und Her).
   - Kein Radius unter 28 cm (engste Kurve R 47,5 cm, die „Welle“ aus dem Regelwerk hat R 32 cm).
5. **Ausgabe:** Punkte auf der Spurmitte im Abstand **26 / 39 / 60 cm** von der Hinterachse, als `nah`/`mitte`/`fern` in Promille wie bei 1.0. Der K64 merkt keinen Unterschied.

**Warum 26/39/60 cm und nicht 30/48/95 cm wie bei 1.0:** Der K64 rechnet `e = 0,5 nah + 0,35 mitte + 0,15 fern` und lenkt mit Kp · e. Mit diesen Abständen lenkt er wie ein „Pure Pursuit“-Regler und fährt Kurven ohne bleibenden Fehler, solange Kp ≈ 1,3 ist. Mit 30/48/95 cm lenkte er in Kurven zu stark und schnitt sie im Mittel 11 cm nach innen; die Werte in `v2.py` erklären die Rechnung. Wird Kp auf dem Auto deutlich anders, passen die Abstände nicht mehr genau.

Aus 1.0 bleibt alles andere:
- Zeilen-Scanner
- Kreuzungs- und Ziellinien-Flag
- Prüfung „neben der Strecke“
- Not-Stopps, Potis, Glättung, Aufnahme, Simulation

## Ergebnisse (14.12.)

**Geschlossener Kreis in der Simulation** (2.0 lenkt, K64-Firmware unverändert, echte Kamerageometrie, Oval/Kurs/Acht/Beispiel je mit Gas 0,25/0,35/0,45). Die Bewegung kommt so ins Modell, wie es auf dem Auto heute schon geht: Servo-Wert aus dem `$S`-Status (10×/s, 0,1 s alt) und ein angenommenes Tempo.

| | 1.0 | 2.0 |
|---|---|---|
| Spur verlassen (12 Fälle) | 0 | 0 |
| Rucke > 100 µs pro Fahrt | 1–9 | **0** |
| Abstand zur Mitte im Mittel | 27–51 mm | **13–26 mm** |
| größter Abstand | 48–116 mm | 37–49 mm (Ausnahme unten) |
| Kamerafehler nah / mitte / fern (Median) | 3–11 / 6–31 / 8–212 mm | 1–3 / 1–2 / 3–4 mm |

**Schattenbetrieb** (1.0 lenkt, 2.0 rechnet auf denselben Bildern mit). Die Bewegung kommt wie oben aus Servo und angenommenem Tempo. Fehler gegen die Wahrheit der Simulation, Gas 0,35, Median / 95 %:

| Strecke | 1.0 nah | 2.0 nah | 1.0 mitte | 2.0 mitte | 1.0 fern | 2.0 fern |
|---|---|---|---|---|---|---|
| Oval | 5 / 18 mm | 2 / 4 mm | 12 / 184 mm | 2 / 5 mm | 17 / 102 mm | 3 / 9 mm |
| Kurs | 11 / 29 | 2 / 6 | 14 / 79 | 2 / 5 | 31 / 630 | 3 / 10 |
| Acht | 5 / 23 | 2 / 5 | 31 / 510 | 1 / 7 | 212 / 548 | 5 / 14 |
| Beispiel | 4 / 32 | 2 / 8 | 6 / 51 | 2 / 8 | 8 / 444 | 3 / 11 |

Der Vergleich ist nicht ganz gleich: 1.0 wird mit der Wahrheit in seinen Bildzeilen verglichen, 2.0 mit der in seinen Zielpunkten. Sprünge des Fehlers über 25 mm von Bild zu Bild: 1.0 bis 179 pro Fahrt, 2.0 auf Oval, Kurs und Acht höchstens 1, auf der Beispielstrecke beim fernen Punkt 19 (Welle und S-Kurven; 1.0 dort 113).

**Tempo-Annahme falsch** (Acht und Kurs, Gas 0,35, wahr ca. 1000 mm/s, angenommen 650 oder 1350 mm/s, also 35 % daneben):
- Bewegung aus dem Servo: Abstand im Mittel 21–23 mm, größter 41–43 mm. So gut wie mit richtigem Tempo.
- Mit Gyro (Drehung gemessen, nur in der Simulation): 20–25 mm, größter 40–42 mm.

Vor dem Tempo-Faktor fuhr das Auto mit 35 % Fehler auf Acht und Kurs je einmal raus. Der geschätzte Faktor selbst ist nur grob (wahr 1,54 → geschätzt 1,29) und taugt nicht als Tempo-Messung; er hält aber die Vorhersage passend.

**Kamerahöhe falsch** (Tabelle für 360 mm Höhe, Gas 0,35, Mittel / größter Abstand):

| wirkliche Höhe | 2.0 Acht | 2.0 Kurs | 1.0 Acht | 1.0 Kurs |
|---|---|---|---|---|
| 320 mm | 17 / 38 mm | 16 / 43 mm | 18 / 46 mm, 4 Rucke | 19 / 55 mm |
| 400 mm | 66 / 110 mm | 52 / 108 mm | 65 / 131 mm, 13 Rucke | 69 / 133 mm, 2 Rucke |

Keiner fährt raus. Ist die Kamera aber höher als angenommen, werden beide Versionen deutlich schlechter. → Die Höhe zu messen ist die wichtigste Aufgabe unten.

**Echte Aufnahmen** (`auto_002`–`auto_008`, offen nachgerechnet, Bewegung aus dem Servo und 500 mm/s angenommen):

| | 1.0 | 2.0 |
|---|---|---|
| Sprünge der Werte > 40 mm pro Fahrt | 1–15 | **0** |
| Rucke > 50 µs im nachgerechneten Servo | 10–69 | 0–2 |
| Kreuzungen `auto_005` (4 Durchfahrten): größter Sprung | 46–81 mm | 15–29 mm |
| `auto_002` Bild 526–546 (falsch herum um die Insel, nur eine Kante) | | 1 Bild „ungültig“ (am 12.12. noch 41) |

In `auto_002` folgt das Modell dort dem Außenrand und dem Rand der Insel. Das sieht in den Bildern stimmig aus.

**Grenze dieser Prüfung:** Bei den Aufnahmen fährt das Auto den Weg, den 1.0 gefahren ist. Ob die Werte von 2.0 dort auch *stimmen*, zeigen die Bilder mit eingezeichnetem Modell: Kreuzung und Linkskurve in `auto_005` passen sichtbar. Eine Wahrheit gibt es dort aber nicht.

**Rechnen auf der Kamera:** MicroPython rechnet mit 32-Bit-Zahlen statt 64 wie der PC. Nachgerechnet mit 32 Bit: Die Matrix-Inverse im Kalman-Update bleibt genau genug (Fehler im Median 1 zu 10 Millionen, höchstens 1,5 zu 100 000).

**Noch nicht gut:**
- Beispielstrecke, Gas 0,45: Auf die „Welle“ folgt eine S-Kurve. Je nach kleinen Unterschieden (Zufallszahlen der Simulation, Rundung in der Kantensuche) war der größte Abstand dort 39 mm oder ca. 100 mm (etwa jeder dritte Lauf). Ursache: Das Modell verlängerte die Linkskurve der Welle zu weit und warf die echten Kanten dahinter als Ausreißer weg. Mit dem Spielraum hinter der fernsten passenden Kante (siehe oben) noch 1 von 9 Läufen mit ca. 105 mm. Raus fährt es dort bei 30 Bilder/s nie; 1.0 liegt dort bei 103 mm.
- Die Welle in der Simulation (2 Schwingungen auf 1,5 m, R 32 cm) ist aus dem Bild im Regelwerk geschätzt. Ist sie in echt sanfter, ist das Problem kleiner.

## Was du ohne Strecke tun kannst

1. **Kamera ausmessen** (für die Geometrie, siehe `geometrie/`):
   - Höhe der Linse über dem Boden (am wichtigsten, siehe „Kamerahöhe falsch“)
   - Abstand Linse – Hinterachse
   - Neigung, falls möglich

   Bisher ist die Höhe nur angenommen (360 mm). Davon hängt ab, wie weit vorn jede Bildzeile liegt.
2. **Schattenbetrieb auf der Kamera** (Rechenzeit und erster Blick aufs Modell):
   - Auto auf die Papierstrecke stellen. Räder in der Luft, Regler-Stecker ab.
   - Dateien auf die Kamera legen (oben in `kamera/main_v2.py` steht, welche). `MODUS = "schatten"` ist voreingestellt: 1.0 lenkt, 2.0 rechnet nur mit.
   - Mit der IDE starten. Im Terminal stehen jede Sekunde die Bilder/s und alle 50 Bilder die Rechenzeit von 1.0 und 2.0, dazu Lage, Richtung und Tempo-Faktor.
   - Im Bild der IDE malt 2.0 die erwarteten Randlinien gestrichelt und die drei Zielpunkte als Kreuze. Die Striche sollen auf den Randlinien liegen.
   - Schick mir die Terminal-Ausgabe und ein Bildschirmfoto. Mit 1.0 allein schafft die Kamera ca. 45 Bilder/s.
   - Wie viele Bilder/s reichen? In der Simulation (Kamera sonst 30 Bilder/s, 35 ms Verzug):
     - 20 Bilder/s mit 60 ms Verzug: genauso gut.
     - 15 Bilder/s mit 80 ms Verzug: Oval, Kurs, Acht bleiben in der Spur (größter Abstand bis 85 mm), auf der Beispielstrecke bei Gas 0,45 fährt das Auto raus. 1.0 bleibt dort mit 15 Bilder/s drin (größter Abstand 180 mm). Also für 2.0 mindestens ca. 20 Bilder/s anpeilen, sonst langsamer fahren oder bei 1.0 bleiben.
   - Ist die Kamera zu langsam, gibt es einen schnellen Hebel: `ITER = 1` in `spurmodell.py` (eine statt zwei Iterationen). Das spart ca. 25 % der Rechenzeit von 2.0. In der Simulation fast gleich gut, nur Beispielstrecke Gas 0,25 einmal 70 statt 48 mm. Nicht zusätzlich `KANTEN_MAX` senken: mit 40 Kanten und einer Iteration fuhr das Auto an der Welle einmal raus.
3. **Tempo grob messen** bei der festen Gas-Stellung (`FAHR_GAS_FEST_US` 70 = 1070 µs): Zeit für 3 m Gerade. Den Wert in `main_v2.py` bei `TEMPO_MM_S` eintragen. Das Modell gleicht bis ca. 35 % Fehler selbst aus, ein guter Startwert hilft trotzdem.
4. **Schaltplan des Boards ansehen:** An welchen Pins hängen Gyro U27 (FXAS21002C) und U5 (FXOS8700CQ)? Laut K64-Datenblatt kommen für I2C0 u. a. PTB2/PTB3, PTD8/PTD9 und PTE24/PTE25 in Frage; PTB0/PTB1 sind bei uns Analog-Eingänge (Strom der H-Brücke). Erst mit den Pins schreibe ich den Treiber. Die Pins nicht durch Ausprobieren suchen.
5. Danach mit Strecke:
   - zuerst Schattenbetrieb mit Aufnahme fahren (1.0 lenkt). Dann kann ich 2.0 auf echten Bildern mit echter Bewegung nachrechnen.
   - dann LENKTEST mit 2.0 (`MODUS = "fahren"`), dann langsam fahren.

## Prüfen (am PC)

```
cd Version2/pruefstand
python test_spurmodell.py                     # Modell mit künstlichen Kanten (Gerade, Kurve, S, Kreuzung)
python test_main_v2.py --aufnahme <auto_005>  # Kamera-Programm mit Ersatz-Modulen: 1.0, schatten, fahren
python pruefe.py --programm ../kamera/programm_v2.py --sim --bewegung k64 --vergleich basis_1_0.json
python pruefe.py --programm ../kamera/programm_v2.py --aufnahmen <Ordner mit auto_NNN>
cd ../werkzeug
python schatten_sim.py --strecke acht --bewegung k64   # 1.0 fährt, 2.0 rechnet mit, Fehler gegen die Wahrheit
python modell_ansehen.py --strecke acht --bilder 200-236   # Modell, Kanten und Wahrheit von oben als Bilder
```

`--bewegung`:
- `wahr`: genau
- `sensor`: Gyro der Simulation + wahres Tempo
- `gyro`: Gyro der Simulation + angenommenes Tempo (wie mit Gyro-Treiber auf dem Auto)
- `k64`: Servo-Wert + angenommenes Tempo, wie heute auf dem Auto
- `ohne`

Ohne Bewegung wird es deutlich schlechter (Acht: mitte 95 % 90 mm statt 5 mm).

`test_main_v2.py` prüft auch, dass im Schattenbetrieb genau die Werte von 1.0 zum K64 gehen, und speichert ein Beispielbild mit eingezeichnetem Modell.

## Ordner

- `kamera/`:
  - `spurmodell.py`: Kalman-Filter
  - `kantensuche.py`: gezielte Kantensuche (Viper und Python)
  - `boden.py`: Pixel ↔ Boden
  - `geometrie_tabelle.py`: Tabelle, erzeugt
  - `v2.py`: Kern, läuft auch auf der Kamera; zeichnet das Modell ins Bild
  - `main_v2.py`: Kamera, Entwurf (Schattenbetrieb oder fahren)
  - `programm_v2.py`: Hülle für PC und Simulation
- `geometrie/`: Kalibrierung aus den Aufnahmen (vorläufig), `tabelle_erzeugen.py`
- `pruefstand/`:
  - Testfälle und `pruefe.py`
  - `test_spurmodell.py`
  - `test_main_v2.py`
- `werkzeug/`:
  - Aufnahmen lesen
  - Schattenbetrieb
  - Ansichten (`modell_ansehen.py`, `kette_ansehen.py`)

## Wie wir hingekommen sind (aus den Entwürfen gelernt)

1. **Entwurf 1, Spurgedächtnis x(y)** (Commit 0ca9f67): Die Spur war als „Querlage für jeden Abstand“ gespeichert. In engen Kurven dreht die Spur nach 48 cm schon um 60°, das geht so nicht. Ergebnis: schlechter als 1.0.
2. **Entwurf 2, Kette entlang der Spur** (d158c6e):
   - Auf dem Oval besser als 1.0.
   - An der Kreuzung der Acht gescheitert: Lücken in den Kanten, und die Kanten der kreuzenden Spur zogen die Kette weg.
3. **Entwurf 3, Spurmodell mit Kalman-Filter** (102a048, 66582bd): Die Vorhersage überbrückt Lücken. Die gezielte Kantensuche und die Prüfungen (Richtung, Knick, Verbindung) halten die kreuzende Spur fern.

   Unterwegs gelernte Fehler:
   - **Stützstellen** zuerst mit dem Auto mitgeschoben und dabei gemittelt: Das Modell wurde dadurch fälschlich immer sicherer. Jetzt liegen sie am Boden fest.
   - **Zu selbstsicher:** Benachbarte Kanten haben ähnliche Fehler. Jetzt zählt jedes Bild höchstens wie 30 unabhängige Kanten, und für die Prüfung gibt es einen festen Grundfehler.
   - **Überschwingen** der Krümmung hinter einer Kurve: In der Kreuzung (keine Kanten) drehte sich das Modell dadurch weg. Jetzt gibt es Vorwissen „glatt“.
   - **Tempo falsch angenommen** (14.12.): Mit 35 % Fehler passte die Vorhersage nicht mehr zu den Kanten. Jetzt schätzt das Modell den Tempo-Faktor mit.
   - **Grenze für die Krümmung** (14.12.): Ein Fehler im Code prüfte nur die letzte Stützstelle und machte danach das Vorwissen „glatt“ ca. 280-mal so stark. Aufgefallen ist es, weil kleine Änderungen an der Kantensuche den größten Abstand auf der Beispielstrecke zwischen 39 und 102 mm springen ließen. Behoben; die Ergebnisse oben sind mit der Korrektur.
