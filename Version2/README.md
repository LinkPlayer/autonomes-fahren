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
- **Simulation:** Ihre Standardkamera ist die alte Einbaulage (flacher, ohne Auto im Bild); dafür benutzt sie eigene Zeilen (210/160/120, ohne Kette), die etwa 25/42/66 cm vorausschauen. Neu: `regressionstest.py --kamera ../Version2/geometrie/kamera_auto_vorlaeufig.json` rechnet mit der echten Geometrie **und** den Einstellungen des echten Autos (Zeilen 158/110/56, Kette, Auto-Ausschnitt). 1.0 bleibt damit überall in der Spur, liegt aber im Mittel weiter neben der Mitte (Oval 29–35 mm statt 14–19 mm, Kurs 47–51 statt 21–26, Beispiel 35–39 statt 21–24) und die Kamera irrt sich bei „mitte“/„fern“ öfter (Oval F_mit 110–133 ‰ statt 71–74 ‰; an den Kreuzungen der Acht liegt „fern“ weit daneben). Das ist der Maßstab für 2.0 (`Version2/pruefstand/`).
  - Korrektur zum Commit caec791: Dort stand, die Simulation habe 2,7 m vorausgeschaut und 1.0 verlasse mit echter Geometrie die Acht. Beides war falsch (Zeilen der alten Kamera auf die neue angewendet).

- **Prüfstand (`pruefstand/pruefe.py`):** wertet jedes Kamera-Programm gleich aus, auf den Aufnahmen (offen nachgerechnet, Rucke eines nachgerechneten K64-Reglers) und in der Simulation (geschlossener Kreis). Testfälle in `pruefstand/testfaelle.py`: 19 Brennpunkte, an denen 1.0 gescheitert ist. Basis 1.0 (Stand 26639f2): Kreuzungen in `auto_005` noch 1–3 Rucke über 100 µs je Durchfahrt, Linkskurve behoben, Simulation nirgends raus.
- **Schattenbetrieb (`werkzeug/schatten_sim.py`):** 1.0 fährt in der Simulation, 2.0 rechnet auf denselben Bildern mit (genaue Bewegung) und wird Bild für Bild gegen die Wahrheit geprüft.
- **Spurgedächtnis, erster Entwurf (`kamera/spurgedaechtnis.py`, `kamera/programm_v2.py`):** Kantenpunkte → Boden (Tabelle `kamera/geometrie_tabelle.py`) → Mittelpunkte (Paar: Mitte der beiden Kanten; einzeln: 255 mm senkrecht zur Kante) → Gedächtnis (Stellen alle 20 mm, mit Fahrt und Drehung verschoben, Ausreißer gegen das Gedächtnis, Richtungs- und Breitenprüfung aus dem Gedächtnis). **Noch schlechter als 1.0:**
  - Oval (Schattenbetrieb): Fehler wie 1.0 (nah/mitte/fern 6/13/11 mm Median gegen 5/12/17 mm), kein Verzug mehr, aber viel mehr Sprünge (mitte 148 statt 5).
  - Acht: Fehler größer, 17 ungültige Bilder an der Kreuzung.
  - Aufnahmen: viel mehr Rucke (Bewegung dort nur grob aus Lenkung und angenommenem Tempo).
  - Ursache vor allem: Die Spur ist als „Querlage x für jeden Abstand y“ gespeichert. In unseren engen Kurven (R 47,5 cm) dreht die Spur nach 48 cm schon um 60°; x(y) ist dort schlecht oder gar nicht darstellbar. **Nächster Schritt:** Spur entlang ihrer eigenen Länge speichern (Bogenlänge, Punkte mit Richtung).

## Ordner

- `werkzeug/aufnahme.py` – Aufnahmen lesen, 1.0 darauf anwenden
- `werkzeug/schatten_sim.py` – Schattenbetrieb in der Simulation
- `geometrie/` – Kalibrierung Pixel → Boden, Tabelle für die Kamera (`tabelle_erzeugen.py`)
- `pruefstand/` – Testfälle und Prüfprogramm (`python pruefe.py --aufnahmen <Karte> --sim`)
- `kamera/` – Programm 2.0 (Entwurf): Spurgedächtnis, Geometrie-Tabelle
