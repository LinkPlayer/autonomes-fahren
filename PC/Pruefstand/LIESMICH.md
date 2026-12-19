# Prüfstand (geplant)

Rechnet das Kamera-Programm 3.0 am PC nach, mit demselben Code wie auf der Kamera. So sehen wir vor jeder Fahrt, ob eine Änderung besser oder schlechter ist.

## Geplant

- **`pruefe.py`:** alle Aufnahmen und ein paar Simulationsfahrten durchrechnen. Ergebnis je Aufnahme:
  - ungültige Bilder, jeweils mit Grund
  - längste Lücke ohne gültiges Bild
  - Sprünge von nah / mitte / fern und Lenkrucke
  - Rechenzeit

  Dazu der Vergleich mit gespeicherten Ergebnissen alter Versionen (1.0, `v2.0.0-alpha.12`).
- **Tests der Teile:** Mittelpunkte, Bogen, Zielpunkte, Gedächtnis mit Bewegung, Knicke; Kantenbild Bit für Bit wie `sobel.mpy`.
- **`test_micropython.py`:** Läuft das Programm unter echtem MicroPython (am PC gebaut, 32-Bit-Kommazahlen wie die Kamera, mit und ohne ulab)? Die Viper-Teile werden zusätzlich mit `mpy-cross -march=armv7emsp` für den Prozessor der Kamera übersetzt; Fehler, die nur bei 32 Bit auftreten, fallen so am PC auf.
- **Testfälle Kreuzung**, vor allem **aus der Kurve in die Kreuzung** (Acht, z. B. `auto_003`), und die engen Schleifen der offiziellen Strecke (`auto_012`, `auto_1812_…`).

## Grundlage

Im Release `archiv-2026-12-18`, Ordner `Version2/pruefstand/` (Prüfstand von 2.0) und `Version2/entwurf_2.1_modell/pruefstand/` (Sobel-Nachbau und Tests). Dort steht oben in `test_micropython.py` auch, wie man MicroPython am PC baut. Die Anleitung kommt mit dem neuen Test hierher.

Die Ergebnisse von 2.0 und vom Entwurf 2.1 stehen in `Version2/README.md` und `Version2/entwurf_2.1_modell/LIESMICH.md` im selben Release.
