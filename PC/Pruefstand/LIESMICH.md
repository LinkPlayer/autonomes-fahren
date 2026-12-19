# Prüfstand

Rechnet das Kamera-Programm 3.0 am PC nach, mit demselben Code wie auf der Kamera. So sehen wir vor jeder Fahrt, ob eine Änderung besser oder schlechter ist.

## Da (19.12.2026)

- **`test_kantenbild.py`:** Rechnet `Kamera/kantenbild.py` auf allen Wegen Bit für Bit wie Sobel? Geprüft wird
  1. in normalem Python (Wege `python` und `numpy`) gegen eine ganz einfache Rechnung mit den 3×3-Kernen, auf künstlichen und echten Bildern;
  2. unter MicroPython am PC (`--micropython`, auch mehrmals): Viper, Python und `sobel.mpy` (`--sobel-x64`);
  3. im nachgebildeten Cortex-M7 (`--qemu`): MicroPython 1.28 wie auf der Kamera, ARM mit 32 Bit, mit der `sobel.mpy` für die Kamera (`--sobel-arm`). Die Zeiten dort sagen nichts über die Kamera, nur das Ergebnis zählt;
  4. mit `mpy-cross -march=armv7emsp`: Die Viper-Teile lassen sich für den Prozessor der Kamera übersetzen.

  Dazu jedes Mal die 1.0-Kantensuche aus `Kamera/werkzeuge/kanten_tempo.py` (Viper gegen Python). Ohne Angaben läuft nur Teil 1. Beispiel mit allem steht oben in der Datei.
- **`sobel_bauen.sh`:** baut `sobel.mpy` aus dem Quelltext des anderen Teams, für die Kamera (`armv7emsp`) und für die PC-Tests (`x64`). Der Quelltext und `build_sobel/` kommen nicht ins Repo.

Werkzeuge für die Tests (einmal, unter Linux oder WSL):
```
git clone --depth 1 --branch v1.28.0 https://github.com/micropython/micropython.git
make -C micropython/mpy-cross
make -C micropython/ports/unix FROZEN_MANIFEST= MICROPY_PY_FFI=0 MICROPY_PY_BTREE=0 MICROPY_PY_SSL=0 MICROPY_SSL_AXTLS=0 MICROPY_SSL_MBEDTLS=0
sudo apt install qemu-system-arm gcc-arm-none-eabi
make -C micropython/ports/qemu BOARD=MPS2_AN500 FROZEN_MANIFEST= MICROPY_HEAP_SIZE=1048576
pip install pyserial
```
(Der größere Speicher für den nachgebildeten Cortex-M7 ist nötig, weil ein Bild 76.800 Byte groß ist.)

## Geplant

- **`pruefe.py`:** alle Aufnahmen und ein paar Simulationsfahrten durchrechnen. Ergebnis je Aufnahme:
  - ungültige Bilder, jeweils mit Grund
  - längste Lücke ohne gültiges Bild
  - Sprünge von nah / mitte / fern und Lenkrucke
  - Rechenzeit

  Dazu der Vergleich mit gespeicherten Ergebnissen alter Versionen (1.0, `v2.0.0-alpha.12`).
- **Tests der Teile:** Mittelpunkte, Bogen, Zielpunkte, Gedächtnis mit Bewegung, Knicke.
- **`test_micropython.py`:** Läuft das Programm unter echtem MicroPython (am PC gebaut, 32-Bit-Kommazahlen wie die Kamera, mit und ohne ulab)? Die Viper-Teile werden zusätzlich mit `mpy-cross -march=armv7emsp` für den Prozessor der Kamera übersetzt; Fehler, die nur bei 32 Bit auftreten, fallen so am PC auf.
- **Testfälle Kreuzung**, vor allem **aus der Kurve in die Kreuzung** (Acht, z. B. `auto_003`), und die engen Schleifen der offiziellen Strecke (`auto_012`, `auto_1812_…`).

## Grundlage

Im Release `archiv-2026-12-18`, Ordner `Version2/pruefstand/` (Prüfstand von 2.0) und `Version2/entwurf_2.1_modell/pruefstand/` (Sobel-Nachbau und Tests). Dort steht oben in `test_micropython.py` auch, wie man MicroPython am PC baut. Die Anleitung kommt mit dem neuen Test hierher.

Die Ergebnisse von 2.0 und vom Entwurf 2.1 stehen in `Version2/README.md` und `Version2/entwurf_2.1_modell/LIESMICH.md` im selben Release.
