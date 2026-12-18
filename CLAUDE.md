# Hinweise für Claude

- Zuerst `PROJEKT_NOTIZEN.md` lesen: Entscheidungen, Hardware, offene Punkte. Neue Entscheidungen dort und im Abschnitt „Verlauf“ nachtragen.
- Antworten und Doku auf Deutsch, Dylan duzen, einfache Sprache.
- Einstellwerte der Firmware nur in `K64/Firmware/source/Car/car_config.h`.
- Nach Änderungen an `car_logic.c`, `controller.c`, `camproto.c` oder `car_app.c` die PC-Tests laufen lassen (`K64/Firmware/test/LIESMICH.md`).
- Die Fahrlogik steht in `Car/car_app.c` (ohne Hardware), `car_main.c` ist nur die Anbindung. So kann die Simulation dieselbe Logik benutzen.
- Nach Änderungen an der Firmware-Logik oder an `Kamera/OpenMV/main.py`: `python Simulation/regressionstest.py` vorher/nachher vergleichen. Nach Firmware-Änderungen die Windows-DLL neu bauen (`python Simulation/k64lib/build_k64lib.py --windows-cross`) und mit einchecken.
- `main.py` muss auf der Kamera (MicroPython) laufen: keine PC-Bibliotheken wie numpy. Die Simulation lädt die Datei unverändert.
- Kein `printf` in der Firmware (hängt ohne Debugger), Log über `log_line()` / RTT.
- Protokoll Kamera ↔ K64 nur zusammen mit `Kamera/Schnittstelle_Kamera_K64.md` ändern, beide Seiten gleichzeitig.
- Sicherheit: Der Pulsar B-30 ist ein Flugregler: 1000 µs = Motor aus (`ESC_NEUTRAL_US`), längere Pulse = Gas vorwärts, kein Rückwärts, keine Bremse (geklärt 03.12., siehe PROJEKT_NOTIZEN). 1500 µs wären halbes Gas, nie als Stillstand nehmen. Not-Stopp-Logik nicht abschwächen, J7/J8 Pin 2 führen die Spannung von J2 (bei uns 7,3 V vom Wandler, ohne Wandler die volle Akkuspannung).
- Das Kalibrierwerkzeug „Rapid3r“ gehört einem anderen Team und kommt nicht ins Repo.
- Versionen: Jede Zwischenversion für `main` bekommt einen Eintrag in `versionen.json` (neueste unten) mit einer Versionsnummer nach SemVer (Dylans Wunsch 17.12.): 2.0 vor dem ersten Fahren `v2.0.0-alpha.N`, nach den ersten erfolgreichen Fahrten `v2.0.0-beta.N`, dann `v2.0.0`; danach Fehlerbehebung = PATCH, neue Funktion = MINOR. Danach `python .github/versionen.py --md` (erzeugt `VERSIONEN.md`). Nach Dylans Merge legt die GitHub-Action `versionen.yml` Tag und Release an. Claude kann aus der Sitzung keine Releases oder Tags anlegen (HTTP 403).
- 2.0 läuft auf der Kamera in MicroPython: Nach Änderungen an `Version2/kamera` außer `pruefe.py` (Simulation, Aufnahmen) auch `test_main_v2.py` und `test_micropython.py` laufen lassen (MicroPython 32 Bit, mit und ohne ulab, Bauanleitung in der Datei). Rechenzeit zählt: auf der Kamera ist MicroPython ca. 10- bis 20-mal langsamer als am PC. Viper (Maschinencode) läuft am PC als x64 mit 64-Bit-Zahlen, auf der Kamera als ARM mit 32 Bit: `test_micropython.py` übersetzt die Viper-Funktionen deshalb auch mit `mpy-cross -march=armv7emsp`. Feste Zahlen in Viper unter 2^30, Produkte unter 2^31. Neue Viper-Teile erst mit Startmeldung und Schalter (`VIPER`, `VIPER_AUS` in `spurmodell.py`) auf die Kamera, denn eine hängende Viper-Schleife kann die IDE nicht anhalten.
