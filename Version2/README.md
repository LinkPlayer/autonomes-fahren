# Version 2.0 – Spurgedächtnis statt Einzelbild

Branch `v2.0`. Version 1.0 bleibt unverändert (`Kamera/OpenMV/main.py`, Firmware in `K64/`, Branch `simulation` und `main`). 2.0 entsteht hier daneben und ersetzt 1.0 erst, wenn der Prüfstand zeigt, dass es besser ist.

## Warum

1.0 wertet jedes Bild für sich aus, in Pixeln, mit harten Entscheidungen (welche Zeile zählt, welches Fenster, kopieren oder messen). Kippt eine Entscheidung von einem Bild zum nächsten, springt der Wert, und der D-Anteil verstärkt den Sprung. Jeder neue Fehlerfall brauchte eine neue Regel. 2.0 rechnet stattdessen mit wenigen physikalischen Größen, die immer stimmen:

- Die Spur liegt fest auf dem Boden, 51 cm zwischen den Innenkanten.
- Nur das Auto bewegt sich, und wie (Strecke, Drehung), wird gemessen.
- Was die Kamera jetzt bei „fern“ sieht, muss sie später bei „mitte“ und „nah“ wiedersehen (Dylans Vergleich). Passt eine Messung nicht dazu, ist sie wahrscheinlich falsch.

## Aufbau

| Schicht | Aufgabe | Stand |
|---|---|---|
| Messen | Kantenpunkte (Zeilen-Scanner aus 1.0) → Boden in mm | Geometrie vorläufig (`geometrie/`) |
| Modell pro Bild | glatte Spur durch alle Kantenpunkte, Ausreißer fallen raus | offen |
| Gedächtnis | Spur der letzten ca. 80 cm auf dem Boden, bei jedem Bild um Fahrt und Drehung verschoben und mit der Messung verglichen | offen |
| Regler | lenkt auf das Gedächtnis; anfangs weiter nah/mitte/fern an den K64 | offen |
| Sensoren | Gyro (FXAS21002C auf dem K64-Board), später Hall | offen |

## Was aus 1.0 bleibt

- Zeilen-Scanner, Prüfung „neben der Strecke“, Ziellinie, Not-Stopps, Potis, Glättung, Aufnahme, Simulation, Regressionstest.
- Kreuzungserkennung und Armsuche: sagen dem Gedächtnis, wo es den Seitenkanten nicht trauen darf.
- Die Sonderfälle von 1.0 werden Testfälle: 2.0 muss diese Stellen ohne eigene Regel schaffen.

## Stand 12.12.

- **Geometrie (`geometrie/kalibrierung_aus_aufnahmen.py`):** vorläufige Kalibrierung aus den Aufnahmen auto_002–008 (`geometrie/kamera_auto_vorlaeufig.json`). Quer zur Fahrt gut bestimmt (die Spur misst in jeder Zeile 506–516 mm, Rest 0,6 px). Wie weit jede Zeile vor dem Auto liegt, hängt an der Kamerahöhe; angenommen sind 360 mm (dann nah/mitte/fern ≈ 30/48/95 cm vor der Hinterachse). **Eine Messung der Höhe oder die Kalibrierung auf der Matte legt das fest.**
- **Simulation:** Ihre Standardkamera sah viel weiter voraus als die echte (Zeile „fern“ 2,7 m statt ca. 0,95 m). Mit `--kamera ../Version2/geometrie/kamera_auto_vorlaeufig.json` rechnet der Regressionstest mit der echten Geometrie. 1.0 fährt damit deutlich schlechter (Oval e_mit 34–42 mm statt 15–19 mm, Acht raus). Das ist der Maßstab für 2.0.

## Ordner

- `werkzeug/aufnahme.py` – Aufnahmen lesen, 1.0 darauf anwenden
- `geometrie/` – Kalibrierung Pixel → Boden
