# Tests am PC (optional)

Brauchen einen normalen C-Compiler für den PC, z. B. gcc. Unter Windows geht MSYS2/MinGW oder WSL.
MCUXpresso bringt nur den ARM-Compiler mit.

```
gcc -std=c99 -Wall -Wextra -I../source -o test_host test_host.c ../source/Car/camproto.c ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/car_fmt.c ../source/Car/car_app.c -lm
./test_host                      # 194 Pruefungen ok, 0 Fehler

gcc -std=c99 -O2 -I../source -o sim_regelkreis sim_regelkreis.c ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/camproto.c ../source/Car/car_fmt.c -lm
./sim_regelkreis                 # Regelkreis auf dem Oval

gcc -std=c99 -I../source -o parse_stdin parse_stdin.c ../source/Car/camproto.c ../source/Car/car_fmt.c
python kreuztest.py              # Kamera-Python <-> K64-C
```

| Datei | prüft |
|---|---|
| `test_host.c` | Textausgabe, Protokoll (gültig/kaputt/Grenzen), PD-Regler, Umrechnungen, Taster-Entprellung, Start/Stopp/Not-Stopp aller Betriebsarten, `car_app.c` (Ablauf ohne Hardware: Statusmeldungen, Kamera-Ausfall, Grenzen) |
| `sim_regelkreis.c` | Lenkregler mit Automodell (Radstand 0,21 m, 25° Einschlag, Servo 40 ms, Kamera 30 Hz + 1 Bild Verzögerung) auf einem Oval |
| `kreuztest.py` + `parse_stdin.c` | Nachrichten aus `nachricht_L()` des Kamera-Programms werden vom C-Parser identisch gelesen. Beim Umbau auf 3.0 meldet er „übersprungen“, bis `Kamera/main.py` da ist |

Nach Änderungen an `car_logic.c`, `controller.c`, `camproto.c` oder `car_app.c` bitte `test_host` laufen lassen.

`sim_regelkreis.c` rechnet mit idealen Kamerawerten. Realistischer ist die Simulation in `PC/Simulation/`: Dort laufen das echte `main.py` mit gerenderten Bildern und die echte K64-Logik (`PC/Simulation/ANLEITUNG_SIMULATION.md`, Regressionstest: `python regressionstest.py`).
