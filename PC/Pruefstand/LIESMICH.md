# Prüfstand

Rechnet das Kamera-Programm 3.0 am PC nach, mit demselben Code wie auf der Kamera. So sehen wir vor jeder Fahrt, ob eine Änderung besser oder schlechter ist.

## Da (23.12.2026)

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
- **`test_main.py`:** startet die echte `Kamera/main.py` am PC, mit Ersatz-Kamera und Ersatz-UART, verbunden mit dem echten K64 (Firmware-Logik aus `PC/Simulation/k64lib`, eingestellt wie am Auto). Prüft den ganzen Ablauf: Der K64 meldet sich, die Kamera schickt ihr Profil (`$P`), der K64 übernimmt es (`$Q`, Log), `$L` mit Krümmung kommt ohne Formatfehler an, FAHREN mit SW1 und Kurventempo, Not-Stopp, wenn die Kamera verstummt, Zeichnen mit Tupeln (Firmware 5). Bilder aus der Simulation (Acht) oder mit `--fahrt ORDNER` aus einer Aufnahme; `--profil` wählt das Profil. Seit 20.12. auch: Rechenzeit je Stufe im Terminal und mit `--aufnahme` ohne IDE auf eine Ersatz-SD-Karte (`bilder.csv` mit allen Spalten). Mit `--ablehnen` prüft er, dass das Auto nicht losfährt, wenn der K64 einen Wert nicht annimmt. Mit `--halt 3` prüft er das Anhalten von selbst (`HALT` im Profil): erst langsam, dann Motor aus, danach wieder startbereit.
- **`test_micropython.py`:** rechnet das ganze Kamera-Programm (`kamera_app.py`, Bild für Bild mit Gedächtnis) unter echtem MicroPython und vergleicht die `$L`-Zeilen mit normalem Python: MicroPython am PC (`--micropython`, muss genau gleich sein), im nachgebildeten Cortex-M7 mit 32-Bit-Kommazahlen wie auf der Kamera (`--qemu`, kleine Unterschiede bis `--toleranz` Promille erlaubt) und `mpy-cross -march=armv7emsp` für alle Viper-Teile. Bilder aus der Simulation (Acht, auf eine Kreuzung zu), mit `--aufnahmen` auch echte. Stand 19.12.: am PC 13 von 13 Bildern gleich, im Cortex-M7 11 von 13 gleich und die anderen höchstens 1 ‰ daneben (mit `sobel.mpy` und mit Viper). Seit 20.12. auch MicroPython mit 32-Bit-Kommazahlen und ulab wie die Kamera (`--micropython-32`, Kreisbogen dann mit ulab): 10 von 13 gleich, Rest höchstens 1 ‰.
- **`zeit_micropython.py`:** misst Rechenzeit und neuen Speicher pro Bild unter MicroPython am PC, Stufe für Stufe (Kantenbild, Suche, Kette, Knick, Mittelpunkte, Kreisbogen, Vorhersage, Merken), an aufeinanderfolgenden Bildern einer Aufnahme. Auf der Kamera ist alles grob 30- bis 40-mal langsamer; das Verhältnis der Stufen passt ungefähr. Stand 20.12. (`auto_2012_lenktest`, MicroPython mit 32 Bit und ulab): 0,59 ms pro Bild, davon Vorhersage 0,16, Kreisbogen 0,10, Merken 0,04 ms.
- **`streckenplan.py`** (22.12.): legt eine Aufnahme auf den Plan der Strecke und zeigt, **wo das Auto wirklich gefahren ist**. Der Plan ist die Acht zu Hause (Kurvenradius 45 cm in der Mitte, Kreuzung 90 Grad, eine Runde 6,04 m). Bei jeder Fahrt auf die Kreuzung zu sucht das Werkzeug die Stelle, an der die gesehenen Randlinien am besten auf den Plan passen (im Mittel 6 mm daneben), dazwischen rechnet es weiter. Ergebnis: Runden und Rundenzeit, Tempo, Abstand zur Spurmitte je Abschnitt, Einbauwinkel der Kamera, Drehpunkt, Verzögerung der Lenkung und die Lenkkurve (Servo-Puls → Kurvenradius).
  ```
  python PC/Pruefstand/streckenplan.py ../Fahrten/2026-12-22/auto_017
  python PC/Pruefstand/streckenplan.py ../Fahrten/2026-12-22/auto_017 --tabelle --json ergebnis.json
  ```
  Nach einem Umbau an Kamera, Lenkung oder Antrieb: ein paar Runden auf der Acht aufnehmen, damit messen und die Werte eintragen (`KAMERA_SCHRAEG_GRAD`, `TEMPO_TABELLE`, `LENK_TABELLE` in `Kamera/einstellungen.py`, `LENK_KURVE`, `PP_…` in `K64/Firmware/source/Car/car_config.h`).
- **`regelkreis.py`** (22.12., Auto zuletzt vermessen 23.12. nachts): lässt ein nachgebautes Auto auf dieser Acht fahren, mit dem **echten Kamera-Programm und der echten K64-Firmware-Logik**. Das Auto hat **Reifen mit begrenzter Haftung** an Vorder- und Hinterachse, dazu Verzögerung und Hängen der Lenkung, Tempo und die schräge Kamera, gemessen an 12 Fahrten (`auto_032` … `auto_037`). Im gerechneten Bild ist auch das eigene Auto zu sehen. So sieht man vor dem Testen auf der Strecke, was eine Änderung am Lenken bringt, auch bei mehr Tempo und mit absichtlich falschen Annahmen.
  ```
  python PC/Pruefstand/regelkreis.py --profil gas_210_innen gas_210_aussen --starts 4 --runden 2.9
  python PC/Pruefstand/regelkreis.py --profil gas_210_aussen --stress
  python PC/Pruefstand/regelkreis.py --profil gas_210_aussen --dinge 5    mit Schuhen, Papier usw. neben der Strecke
  ```
  Gegen die Fahrten geprüft (4 Starts; größter Abstand nach außen links / rechts, und wie viel der Servo hin und her läuft):

  | Profil | Runde gerechnet / gefahren | Abstand gerechnet | gefahren | Lenkweg gerechnet / gefahren |
  |---|---|---|---|---|
  | `gas_210_innen` | 4,71 / 4,57 s | 115 / 83 mm | 125 / 89 mm | 570 / 539 µs/s |
  | `gas_250_kurve_200` | 4,64 / 4,64 s | 116 / 43 mm | 181 / 101 mm | 565 / 698 µs/s |
  | `gas_210_frueh` | 4,68 / 4,78 s | 91 / 82 mm | 153 / 140 mm | 817 / 1100 µs/s |
  | `gas_210_frueh_innen` | 4,61 / 4,62 s | 56 / 75 mm | 108 / 114 mm | 857 / 938 µs/s |
  | `gas_250_frueh_innen` | 4,55 / 4,71 s | 37 / 48 mm | 183 / 175 mm | 1229 / 1278 µs/s |
  | `gas_210_beide` (beta.8, vor der Fahrt gerechnet) | 4,61 / 4,60 s | 55 / 55 mm | 80 / 102 mm | 589 / 635 µs/s |
  | `gas_210_aussen` (ebenso) | 4,56 / 4,59 s | 37 / 50 mm | 50 / 94 mm | 471 / 608 µs/s |
  | `gas_250_aussen` (ebenso) | 4,43 / 4,47 s | 49 / 71 mm | 72 / 110 mm | 500 / 533 µs/s |

  **Grenzen:** Das echte Auto treibt weiter hinaus als das gerechnete, mit Gas 250 um 6 bis 15 cm. Die Runde liegt bis 0,16 s daneben, mal zu schnell, mal zu langsam: Welches von zwei Profilen schneller ist, sagt die Rechnung erst ab ca. 0,3 s Unterschied sicher. Die Bilder sind sauberer als echte (keine Bewegungsunschärfe), und gemessen ist das Auto nur auf der Acht.

  **Vor jeder Vorhersage erst nachmachen** (23.12.): Bis beta.7 drehte das gerechnete Auto 180 bis 190 ms nach dem Servo-Puls, das echte nach 110 bis 120 ms. `VOR` 200 sah damit gut aus, auf der Strecke pendelte Otto. Neue Werte in `AUTO` deshalb immer an vier Zahlen prüfen, auf beiden Seiten gleich gemessen: Runde, Abstand nach außen, Lenkweg und Verzögerung.

  **Genaue Servo-Pulse aus einer Aufnahme:** Schickt man die aufgenommenen `$L`-Zeilen noch einmal durch die K64-Logik (`PC/Simulation/nxpsim/k64.py`, zwischen zwei gespeicherten Bildern gemittelt), kommen dieselben Pulse heraus wie im `$S`-Status (in 16 Fahrten im Median höchstens 2 µs daneben), aber alle 10 ms statt alle 100 ms. Der Status in `bilder.csv` ist im Mittel 60 ms alt: für Verzögerungen nicht direkt benutzen.
- **`randtest.py`** (23.12.): Hält die Kamera die Spur auch, wenn das Auto halb neben der Strecke fährt? Das Auto treibt auf einen festen Abstand neben die Mitte (bis 25 cm), bleibt dort und kommt zurück, mit und ohne Dinge auf dem Boden daneben. Je Abstand steht da, wie viele Bilder richtig, falsch (mittlerer Zielpunkt mehr als 6 cm daneben) oder ungültig waren. Dauert ca. 3 Minuten. Nach jeder Änderung an `kanten.py`, `bogen.py` oder `spur.py` vorher/nachher vergleichen.
  ```
  python PC/Pruefstand/randtest.py
  python PC/Pruefstand/randtest.py --d 200 -200 --dinge 5
  ```
  Stand beta.6: bis 22 cm neben der Mitte höchstens 1,2 % falsche Bilder (beta.5 bis 10,6 %), bei 25 cm 4–5 % falsch und 10–29 % ungültig.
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
# MicroPython am PC mit 32-Bit-Kommazahlen und ulab (wie die Kamera; fuer --micropython-32 und zeit_micropython.py)
git clone --depth 1 --branch 6.12.1 https://github.com/v923z/micropython-ulab.git ulab
make -C micropython/ports/unix BUILD=build-ulab PROG=micropython-ulab USER_C_MODULES=$PWD/ulab MICROPY_FLOAT_IMPL=float FROZEN_MANIFEST= MICROPY_PY_FFI=0 MICROPY_PY_BTREE=0 MICROPY_PY_SSL=0 MICROPY_SSL_AXTLS=0 MICROPY_SSL_MBEDTLS=0
```
(Der Test vom 20.12. lief mit MicroPython 1.26.1 und ulab 6.12; die Kamera hat 1.28 mit ulab 6.12.)
(Der größere Speicher für den nachgebildeten Cortex-M7 ist nötig, weil ein Bild 76.800 Byte groß ist. Achtung: Das Board `MPS2_AN500` rechnet von sich aus mit 64-Bit-Kommazahlen; wie die Kamera mit 32 Bit nur mit `MICROPY_FLOAT_IMPL=float`, also die zweite Zeile für `test_micropython.py`. Für `test_kantenbild.py` ist das egal, dort gibt es nur ganze Zahlen.)

## Geplant

- **Tests der Teile:** Mittelpunkte, Bogen, Zielpunkte, Gedächtnis mit Bewegung, Knicke.
- **Testfälle Kreuzung**, vor allem **aus der Kurve in die Kreuzung** (Acht, z. B. `auto_003`), und die engen Schleifen der offiziellen Strecke (`auto_012`, `auto_1812_…`).

## Grundlage

Im Release `archiv-2026-12-18`, Ordner `Version2/pruefstand/` (Prüfstand von 2.0) und `Version2/entwurf_2.1_modell/pruefstand/` (Sobel-Nachbau und Tests). Dort steht oben in `test_micropython.py` auch, wie man MicroPython am PC baut. Die Anleitung kommt mit dem neuen Test hierher.

Die Ergebnisse von 2.0 und vom Entwurf 2.1 stehen in `Version2/README.md` und `Version2/entwurf_2.1_modell/LIESMICH.md` im selben Release.
