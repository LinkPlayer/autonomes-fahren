# Version 2.0 – Spurmodell statt Einzelbild

Branch `v2.0`. Version 1.0 bleibt unverändert (`Kamera/OpenMV/main.py`, Firmware in `K64/`, Branches `simulation` und `main`). 2.0 entsteht hier daneben und ersetzt 1.0 erst, wenn es auf dem Auto besser fährt.

**Stand 12.12.:** In der Simulation und auf deinen Aufnahmen deutlich ruhiger und genauer als 1.0. **Auf der Kamera ist 2.0 noch nie gelaufen.** Offen sind vor allem die Rechenzeit auf der Kamera und das echte Tempo des Autos (siehe „Was du ohne Strecke tun kannst“).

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
| Unsicherheit (Kovarianz) | wie genau es das alles weiß |

Die Stützstellen liegen **fest am Boden**, wie Markierungen auf der Strecke. Pro Bild (Kalman-Filter):

1. **Vorhersage:** Das Auto ist ein Stück gefahren und hat sich gedreht. Die Spur bleibt liegen; im Auto gesehen rutscht sie nach hinten. Was eben „fern“ war, ist jetzt „mitte“. Die Unsicherheit wächst etwas (Tempo nur geschätzt, Lenkung mit Spiel), am fernen Ende kommt unbekannte Spur dazu.
2. **Kanten suchen:** Das Modell rechnet vor, wo die Randlinien in jeder Bildzeile liegen müssen. Gesucht wird nur in einem Fenster darum (`kamera/kantensuche.py`). Wie breit das Fenster ist, hängt davon ab, wie sicher sich das Modell ist. So sieht die Kamera an einer Kreuzung die eigene Spur statt der kreuzenden. Beim Start und wenn das Modell unsicher ist, nimmt sie die Kanten des Scanners von 1.0.
3. **Vergleichen:** Jede Kante soll 255 mm links oder rechts der Spurmitte liegen. Die Abweichung von der Vorhersage heißt Innovation. Eine Kante zählt nicht, wenn
   - sie weiter weg liegt, als Modell und Messung zusammen erklären können (3 Sigma),
   - ihre Linie quer zur Spur läuft (Rand einer Kreuzung, Seitenarm),
   - oder sie hinter einer Lücke, einem Sprung oder einem Knick liegt und nicht genau zur Vorhersage passt (andere Seite des Ovals, Spur nach einer Kreuzung).
4. **Verbessern:** Die übrigen Kanten verschieben das Modell (iteriertes Kalman-Update).

   Vorwissen dabei:
   - Die Spur ist eher gerade.
   - Die Krümmung ändert sich glatt (kein Hin und Her).
   - Kein Radius unter 35 cm.
5. **Ausgabe:** Punkte auf der Spurmitte im Abstand **26 / 39 / 60 cm** von der Hinterachse, als `nah`/`mitte`/`fern` in Promille wie bei 1.0. Der K64 merkt keinen Unterschied.

**Warum 26/39/60 cm und nicht 30/48/95 cm wie bei 1.0:** Der K64 rechnet `e = 0,5 nah + 0,35 mitte + 0,15 fern` und lenkt mit Kp · e. Mit diesen Abständen lenkt er wie ein „Pure Pursuit“-Regler und fährt Kurven ohne bleibenden Fehler, solange Kp ≈ 1,3 ist. Mit 30/48/95 cm lenkte er in Kurven zu stark und schnitt sie im Mittel 11 cm nach innen; die Werte in `v2.py` erklären die Rechnung. Wird Kp auf dem Auto deutlich anders, passen die Abstände nicht mehr genau.

Aus 1.0 bleibt alles andere:
- Zeilen-Scanner
- Kreuzungs- und Ziellinien-Flag
- Prüfung „neben der Strecke“
- Not-Stopps, Potis, Glättung, Aufnahme, Simulation

## Ergebnisse (12.12.)

**Geschlossener Kreis in der Simulation** (2.0 lenkt, K64-Firmware unverändert, echte Kamerageometrie). Die Bewegung kommt so ins Modell, wie es auf dem Auto heute schon geht: Servo-Wert aus dem `$S`-Status (10×/s, 0,1 s alt) und ein angenommenes Tempo.

| | 1.0 | 2.0 |
|---|---|---|
| Spur verlassen (12 Fälle) | 0 | 0 |
| Rucke > 100 µs pro Fahrt | 1–9 | **0** |
| Abstand zur Mitte im Mittel | 27–51 mm | **13–26 mm** |
| größter Abstand | 48–116 mm | 37–48 mm, einmal 114 mm (Beispielstrecke, Gas 0,45, S-Schikane) |
| Kamerafehler nah / mitte (Median) | 3–11 / 6–31 mm | 1–3 / 1–2 mm |

**Schattenbetrieb** (1.0 lenkt, 2.0 rechnet auf denselben Bildern mit). Die Bewegung kommt wie oben aus Servo und angenommenem Tempo. Fehler gegen die Wahrheit der Simulation, Gas 0,35, Median / 95 %:

| Strecke | 1.0 nah | 2.0 nah | 1.0 mitte | 2.0 mitte | 1.0 fern | 2.0 fern |
|---|---|---|---|---|---|---|
| Oval | 5 / 18 mm | 2 / 5 mm | 12 / 184 mm | 2 / 5 mm | 17 / 102 mm | 3 / 9 mm |
| Kurs | 11 / 29 | 2 / 6 | 14 / 79 | 2 / 6 | 31 / 630 | 3 / 9 |
| Acht | 5 / 23 | 2 / 6 | 31 / 510 | 1 / 6 | 212 / 548 | 5 / 13 |
| Beispiel | 4 / 32 | 2 / 8 | 6 / 51 | 2 / 8 | 8 / 444 | 3 / 13 |

Der Vergleich ist nicht ganz gleich: 1.0 wird mit der Wahrheit in seinen Bildzeilen verglichen, 2.0 mit der in seinen Zielpunkten. Sprünge des Fehlers über 25 mm von Bild zu Bild: 1.0 bis 179 pro Fahrt, 2.0 höchstens 3.

**Tempo-Annahme falsch:**
- 15 % daneben: genauso gut.
- 35 % daneben: auf Acht und Kurs je einmal raus.

→ Das Tempo muss ungefähr stimmen (Aufgabe unten).

**Echte Aufnahmen** (`auto_002`–`auto_008`, offen nachgerechnet, Bewegung aus dem Servo und 500 mm/s angenommen):

| | 1.0 | 2.0 |
|---|---|---|
| Sprünge der Werte > 40 mm pro Fahrt | 1–15 | 0–1 |
| Rucke > 50 µs im nachgerechneten Servo | 10–69 | **0** |
| Kreuzungen `auto_005` (4 Durchfahrten): größter Sprung | 46–81 mm | 17–29 mm |

**Grenze dieser Prüfung:** Bei den Aufnahmen fährt das Auto den Weg, den 1.0 gefahren ist. Ob die Werte von 2.0 dort auch *stimmen*, zeigen die Bilder mit eingezeichnetem Modell: Kreuzung und Linkskurve in `auto_005` passen sichtbar. Eine Wahrheit gibt es dort aber nicht.

**Noch nicht gut:**
- `auto_002` Bild 526–546: Das Auto fährt dort (mit 1.0) falsch herum um die Insel, und man sieht nur eine Kante. 2.0 meldet dann 1 s lang „ungültig“, also hielte der K64 an. 1.0 meldete voll links und hielt kurz danach auch.
- In der S-Schikane der Beispielstrecke bei Gas 0,45 einmal 114 mm neben der Mitte.

## Was du ohne Strecke tun kannst

1. **Kamera ausmessen** (für die Geometrie, siehe `geometrie/`):
   - Höhe der Linse über dem Boden
   - Abstand Linse – Hinterachse
   - Neigung, falls möglich

   Bisher ist die Höhe nur angenommen (360 mm). Davon hängt ab, wie weit vorn jede Bildzeile liegt.
2. **Tempo messen** bei der festen Gas-Stellung (`FAHR_GAS_FEST_US` 70 = 1070 µs): Zeit für 3 m Gerade, mehrmals. Den Wert in `main_v2.py` bei `TEMPO_MM_S` eintragen.
3. **Rechenzeit auf der Kamera messen:**
   - Auto auf die Papierstrecke stellen. Räder in der Luft, Regler-Stecker ab.
   - Dateien auf die Kamera legen (oben in `kamera/main_v2.py` steht, welche).
   - Mit der IDE starten. Im Terminal stehen jede Sekunde die Bilder/s und alle 50 Bilder die Rechenzeit von 1.0 und 2.0.
   - Schick mir beides. Mit 1.0 allein schafft die Kamera ca. 45 Bilder/s. Unter ca. 25 Bilder/s muss 2.0 erst schneller werden:
     - Suchschleifen als Viper-Funktion
     - weniger Kanten
     - eine statt zwei Iterationen
     - evtl. `ulab`
4. Danach (mit Strecke): zuerst LENKTEST mit 2.0, dann langsam fahren.

## Prüfen (am PC)

```
cd Version2/pruefstand
python test_spurmodell.py                     # Modell mit künstlichen Kanten (Gerade, Kurve, S, Kreuzung)
python test_main_v2.py --aufnahme <auto_005>  # Kamera-Programm mit Ersatz-Modulen auf einer Aufnahme
python pruefe.py --programm ../kamera/programm_v2.py --sim --bewegung k64 --vergleich basis_1_0.json
python pruefe.py --programm ../kamera/programm_v2.py --aufnahmen <Ordner mit auto_NNN>
cd ../werkzeug
python schatten_sim.py --strecke acht --bewegung k64   # 1.0 fährt, 2.0 rechnet mit, Fehler gegen die Wahrheit
python modell_ansehen.py --strecke acht --bilder 200-236   # Modell, Kanten und Wahrheit von oben als Bilder
```

`--bewegung`:
- `wahr`: genau
- `sensor`: Gyro der Simulation + Tempo
- `k64`: Servo-Wert + angenommenes Tempo, wie heute auf dem Auto
- `ohne`

Ohne Bewegung wird es deutlich schlechter (Acht: mitte 95 % 90 mm statt 5 mm).

## Ordner

- `kamera/`:
  - `spurmodell.py`: Kalman-Filter
  - `kantensuche.py`: gezielte Kantensuche
  - `boden.py`: Pixel ↔ Boden
  - `geometrie_tabelle.py`: Tabelle, erzeugt
  - `v2.py`: Kern, läuft auch auf der Kamera
  - `main_v2.py`: Kamera, Entwurf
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
