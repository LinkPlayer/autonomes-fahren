# Tests am PC (optional)

Brauchen einen normalen C-Compiler für den PC, z. B. gcc. Unter Windows geht MSYS2/MinGW oder WSL.
MCUXpresso bringt nur den ARM-Compiler mit.

```
gcc -std=c99 -Wall -Wextra -I../source -o test_host test_host.c ../source/Car/camproto.c ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/car_fmt.c ../source/Car/car_app.c -lm
./test_host                      # 511 Pruefungen ok, 0 Fehler (22.12., Firmware 3.2)

gcc -std=c99 -O2 -I../source -o sim_regelkreis sim_regelkreis.c ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/camproto.c ../source/Car/car_fmt.c -lm
./sim_regelkreis                 # Regelkreis auf dem Oval

gcc -std=c99 -I../source -o parse_stdin parse_stdin.c ../source/Car/camproto.c ../source/Car/car_fmt.c
python kreuztest.py              # Kamera-Python (Kamera/protokoll.py) <-> K64-C
```

| Datei | prüft |
|---|---|
| `test_host.c` | Textausgabe, Protokoll (gültig/kaputt/Grenzen, seit 3.0 auch `$P`, `$Q`, Krümmung in `$L`), PD-Regler, Pure Pursuit (seit 3.1: Lenkkurve, Kreise, Vorausrechnen, Umschalten mit `PP`; seit 3.2 Lenkmitte `LV`), Umrechnungen, Taster-Entprellung, Start/Stopp/Not-Stopp aller Betriebsarten, `car_app.c` (Ablauf ohne Hardware: Statusmeldungen, Kamera-Ausfall, Grenzen, Kamera-Werte nur im Stand, Potis mit DIP4, Kurventempo, MESSFAHRT mit Zeitgrenze) |
| `sim_regelkreis.c` | Lenkregler mit Automodell (Radstand 0,21 m, 25° Einschlag, Servo 40 ms, Kamera 30 Hz + 1 Bild Verzögerung) auf einem Oval |
| `kreuztest.py` + `parse_stdin.c` | Nachrichten aus `Kamera/protokoll.py` (`$L` mit und ohne Krümmung, `$P`) liest der C-Parser identisch; die Antworten des K64 (`$Q`, `$S`) liest `protokoll.py` identisch |

Nach Änderungen an `car_logic.c`, `controller.c`, `camproto.c` oder `car_app.c` bitte `test_host` laufen lassen.

`sim_regelkreis.c` rechnet mit idealen Kamerawerten. Realistischer ist **`PC/Pruefstand/regelkreis.py`** (seit 22.12.): Dort fahren das echte Kamera-Programm 3.0 und die echte K64-Logik zusammen auf der Acht zu Hause, mit einem Automodell, das an Dylans Fahrten gemessen ist. Dazu die ältere Simulation in `PC/Simulation/` (`ANLEITUNG_SIMULATION.md`, Regressionstest: `python regressionstest.py`; braucht bis jetzt die Kamera-`main.py` von 1.0).
