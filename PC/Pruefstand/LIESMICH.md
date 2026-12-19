# Prüfstand

Rechnet das Kamera-Programm 3.0 am PC nach, mit demselben Code wie auf der Kamera. So sehen wir vor jeder Fahrt, ob eine Änderung besser oder schlechter ist.

## Da (19.12.2026)

- **`pruefe.py`:** rechnet das ganze Kamera-Programm (`Kamera/spur.py`) nach.
  1. Alle Aufnahmen im Ordner `Fahrten` neben dem Repo (oder `--fahrten ORDNER`, oder nur einzelne Namen). Je Aufnahme: ungültige Bilder mit Grund, Anteil aus dem Gedächtnis, Not-Halte, längste Lücke, Sprünge von `mitte` über 300 / 600 ‰, Rechenzeit am PC. Daneben dieselben Zahlen der Version, die damals gefahren ist (aus `bilder.csv`).
  2. Mit `--sim` (oder `--nur-sim`): Fahrten in der Simulation über die Acht und die Beispielstrecke, bei denen die Wahrheit bekannt ist. Gemessen wird, wie weit die drei Zielpunkte neben der echten Spurmitte liegen (Median / 90 % / größter Wert in mm).

  Vorher/nachher: vor einer Änderung `--json vorher.json`, danach `--vergleich vorher.json`. Dauert für alle Aufnahmen mit Simulation ca. 1 Minute.
  ```
  python PC/Pruefstand/pruefe.py --sim --json vorher.json
  python PC/Pruefstand/pruefe.py --sim --vergleich vorher.json
  ```
- **`test_kantenbild.py`:** Rechnet `Kamera/kantenbild.py` auf allen Wegen Bit für Bit wie Sobel? Geprüft wird
  1. in normalem Python (Wege `python` und `numpy`) gegen eine ganz einfache Rechnung mit den 3×3-Kernen, auf künstlichen und echten Bildern;
  2. unter MicroPython am PC (`--micropython`, auch mehrmals): Viper, Python und `sobel.mpy` (`--sobel-x64`);
  3. im nachgebildeten Cortex-M7 (`--qemu`): MicroPython 1.28 wie auf der Kamera, ARM mit 32 Bit, mit der `sobel.mpy` für die Kamera (`--sobel-arm`). Die Zeiten dort sagen nichts über die Kamera, nur das Ergebnis zählt;
  4. mit `mpy-cross -march=armv7emsp`: Die Viper-Teile lassen sich für den Prozessor der Kamera übersetzen.

  Dazu jedes Mal die 1.0-Kantensuche aus `Kamera/werkzeuge/kanten_tempo.py` (Viper gegen Python). Ohne Angaben läuft nur Teil 1. Beispiel mit allem steht oben in der Datei.
- **`test_main.py`:** startet die echte `Kamera/main.py` am PC, mit Ersatz-Kamera und Ersatz-UART, verbunden mit dem echten K64 (Firmware-Logik aus `PC/Simulation/k64lib`, eingestellt wie am Auto). Prüft den ganzen Ablauf: Der K64 meldet sich, die Kamera schickt ihr Profil (`$P`), der K64 übernimmt es (`$Q`, Log), `$L` mit Krümmung kommt ohne Formatfehler an, FAHREN mit SW1 und Kurventempo, Not-Stopp, wenn die Kamera verstummt, Zeichnen mit Tupeln (Firmware 5). Bilder aus der Simulation (Acht) oder mit `--fahrt ORDNER` aus einer Aufnahme; `--profil` wählt das Profil.
- **`test_micropython.py`:** rechnet das ganze Kamera-Programm (`kamera_app.py`, Bild für Bild mit Gedächtnis) unter echtem MicroPython und vergleicht die `$L`-Zeilen mit normalem Python: MicroPython am PC (`--micropython`, muss genau gleich sein), im nachgebildeten Cortex-M7 mit 32-Bit-Kommazahlen wie auf der Kamera (`--qemu`, kleine Unterschiede bis `--toleranz` Promille erlaubt) und `mpy-cross -march=armv7emsp` für alle Viper-Teile. Bilder aus der Simulation (Acht, auf eine Kreuzung zu), mit `--aufnahmen` auch echte. Stand 19.12.: am PC 13 von 13 Bildern gleich, im Cortex-M7 11 von 13 gleich und die anderen höchstens 1 ‰ daneben (mit `sobel.mpy` und mit Viper).
- **`sobel_bauen.sh`:** baut `sobel.mpy` aus dem Quelltext des anderen Teams, für die Kamera (`armv7emsp`) und für die PC-Tests (`x64`). Der Quelltext und `build_sobel/` kommen nicht ins Repo.

Werkzeuge für die Tests (einmal, unter Linux oder WSL):
```
git clone --depth 1 --branch v1.28.0 https://github.com/micropython/micropython.git
make -C micropython/mpy-cross
make -C micropython/ports/unix FROZEN_MANIFEST= MICROPY_PY_FFI=0 MICROPY_PY_BTREE=0 MICROPY_PY_SSL=0 MICROPY_SSL_AXTLS=0 MICROPY_SSL_MBEDTLS=0
sudo apt install qemu-system-arm gcc-arm-none-eabi
make -C micropython/ports/qemu BOARD=MPS2_AN500 FROZEN_MANIFEST= MICROPY_HEAP_SIZE=1048576
make -C micropython/ports/qemu BOARD=MPS2_AN500 BUILD=build-MPS2_AN500_f32 MICROPY_FLOAT_IMPL=float MICROPY_HEAP_SIZE=2097152 FROZEN_MANIFEST=
pip install pyserial
```
(Der größere Speicher für den nachgebildeten Cortex-M7 ist nötig, weil ein Bild 76.800 Byte groß ist. Achtung: Das Board `MPS2_AN500` rechnet von sich aus mit 64-Bit-Kommazahlen; wie die Kamera mit 32 Bit nur mit `MICROPY_FLOAT_IMPL=float`, also die zweite Zeile für `test_micropython.py`. Für `test_kantenbild.py` ist das egal, dort gibt es nur ganze Zahlen.)

## Geplant

- **Tests der Teile:** Mittelpunkte, Bogen, Zielpunkte, Gedächtnis mit Bewegung, Knicke.
- **`test_micropython.py`:** Läuft das Programm unter echtem MicroPython (am PC gebaut, 32-Bit-Kommazahlen wie die Kamera, mit und ohne ulab)? Die Viper-Teile werden zusätzlich mit `mpy-cross -march=armv7emsp` für den Prozessor der Kamera übersetzt; Fehler, die nur bei 32 Bit auftreten, fallen so am PC auf.
- **Testfälle Kreuzung**, vor allem **aus der Kurve in die Kreuzung** (Acht, z. B. `auto_003`), und die engen Schleifen der offiziellen Strecke (`auto_012`, `auto_1812_…`).

## Grundlage

Im Release `archiv-2026-12-18`, Ordner `Version2/pruefstand/` (Prüfstand von 2.0) und `Version2/entwurf_2.1_modell/pruefstand/` (Sobel-Nachbau und Tests). Dort steht oben in `test_micropython.py` auch, wie man MicroPython am PC baut. Die Anleitung kommt mit dem neuen Test hierher.

Die Ergebnisse von 2.0 und vom Entwurf 2.1 stehen in `Version2/README.md` und `Version2/entwurf_2.1_modell/LIESMICH.md` im selben Release.
