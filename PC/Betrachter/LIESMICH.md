# Betrachter (geplant)

Zum Nachsehen nach einer Fahrt: Was hat die Kamera gesehen, und warum hat das Auto so gelenkt? Damit du schnell eingreifen kannst, wenn das Auto von der Strecke fährt.

## Geplant

- **Kamerabild** mit Kanten, Mittelpunkten, Bogen und Zielpunkten, so wie auf der Kamera gezeichnet.
- **Sicht von oben** (Boden in mm) mit Bogen, Gedächtnis und dem Weg des Autos.
- **Zeitleiste:** nah / mitte / fern, Lenkung (Servo), Gas, gültig oder ungültig **mit Grund**.
- Springen zum nächsten „ungültig“, zum nächsten großen Sprung oder zur nächsten Kreuzung.

Liest das Aufnahme-Format der Kamera (JPG-Bilder, `bilder.csv`, `meta.json`) und rechnet bei Bedarf mit dem Prüfstand nach.

`PC/Simulation/auswertung.py` kann Aufnahmen schon anzeigen, aber nur mit dem Kamera-Programm 1.0.
