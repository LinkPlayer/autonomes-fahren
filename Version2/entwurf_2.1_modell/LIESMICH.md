# Entwurf 2.1 mit Spurmodell und Sobel (Archiv)

Stand 18.12.2026 abends. **Lief nie auf der Kamera, wurde nicht freigegeben.** Gebaut, nachdem ein anderes Team uns
sein Sobel-Modul gegeben hatte und Dylan „eine Version ohne 1.0“ wollte. Noch am selben Abend haben wir uns für einen
einfacheren Weg entschieden (Version 3.0: Kanten → Mittelpunkte senkrecht zur Linie → Kreisbogen, siehe
`PROJEKT_NOTIZEN.md`, Verlauf 18.12.). Dieser Ordner hebt den Entwurf auf, weil 3.0 Teile davon weiterverwendet.

## Was der Entwurf macht

Wie 2.0 (Spurmodell mit Kalman-Filter, gezielte Suche um die vorhergesagten Randlinien), aber ein Programm ohne 1.0:

- `kantenbild.py`: Sobel-Kantenbild wie `sobel.mpy` des anderen Teams (`|gx| + |gy| >= Schwelle`). Nutzt
  `sobel.mpy`, wenn es auf der Kamera liegt, sonst einen eigenen Ersatz (am PC numpy, auf der Kamera Viper, sonst
  Python). Alle Wege rechnen Bit für Bit gleich, auch gegen den C-Code des Teams geprüft (`pruefstand/test_kantenbild.py`).
  Der Quelltext von `sobel.mpy` gehört dem anderen Team und liegt nicht im Repo.
- `kantensuche.py`: Kanten im Kantenbild. Kante = Anfang eines Laufs von Kantenpixeln von der Spur her, die Spurseite
  muss im Graubild heller sein (das Kantenbild hat kein Vorzeichen). Startsuche wie der Scanner von 1.0 (Zeilen mit
  zwei Kanten, die keine halbe Breite der Zeile darunter auseinander liegen, zählen nicht: Stoßstange). Prüfung
  „neben der Strecke“ wie `seite()` in 1.0. Alles als Viper mit Python-Zwilling und Probe beim Laden.
- `spurmodell.py`: wie 2.0, aber höchstens 30 Kanten beim Nachführen (beim Start alle) und neu aufsetzen, wenn das
  Modell die Hinterachse mehr als 300 mm neben der Spurmitte sieht (`D_MAX`).
- `main_v2.py`: Kamera-Hauptprogramm ohne 1.0 (Kamera, UART zum K64, LEDs, Aufnahme, Bewegung aus dem K64-Status,
  Zeitmessung). Ohne `v2.py` oder nach einem Fehler meldet die Kamera nur noch „ungültig“.
- `programm_v2.py`: dieselbe Schnittstelle wie 1.0 für Prüfstand und Simulation.

## Ergebnisse (Prüfstand, 17 Aufnahmen und 12 Simulationsläufe, gegen 2.0.0-alpha.12)

| | alpha.12 | Entwurf 2.1 | ohne `D_MAX` | Sobel-Schwelle 150 |
|---|---|---|---|---|
| ungültige Bilder (Summe) | 401 | 260 | 295 | 264 |
| längste Lücken (Summe, ms) | 7000 | 3575 | 5100 | 3150 |
| Sprünge > 40 mm / > 75 mm | 30 / 5 | 19 / 7 | 26 / 4 | 18 / 5 |
| Lenkrucke > 50 µs / > 100 µs | 15 / 6 | 7 / 0 | 11 / 2 | 19 / 3 |
| Simulation: Abstand zur Spurmitte (Mittel, mm) | 19,3 | 19,1 | 19,1 | 19,1 |

Rechenzeit unter MicroPython am PC (32 Bit, ulab, 300 Bilder auto_009): 0,75 ms pro Bild statt 1,25 ms für
alpha.12 (1.0 + 2.0). Davon das Modell (Messen, Randlinien, Vorhersage, Fenster, Zusammenhang) gut 70 %.
Tests am PC bestanden: `test_kantenbild.py` (auch gegen den C-Code), `test_main_v2.py` (auto_005, auch mit
`sobel_ersatz.py` als `sobel.mpy`, Fehlerfälle), `test_micropython.py` (ulab 4D, auto_009, Viper für ARM).

Schwäche, die zum Umstieg beigetragen hat: Auf der Mattenstrecke an der Tropfen-Insel folgt das Modell der falschen
Seite und meldet das eine halbe Sekunde lang als gültig (auto_1812_001 Bild 692–717, auto_012 Bild 326–343).

## Benutzen (falls nötig)

- Kamera: alle Dateien aus `kamera/` außer `programm_v2.py` auf die SD-Karte, `main_v2.py` als `main.py`,
  dazu `sobel.mpy` (sonst rechnet der Ersatz).
- PC: `python Version2/pruefstand/pruefe.py --programm Version2/entwurf_2.1_modell/kamera/programm_v2.py --aufnahmen <Ordner> --sim`
- Die Tests in `pruefstand/` gehörten zur Ordnerstruktur des Entwurfs (`Version2/kamera`, `Version2/auf_die_kamera`)
  und laufen von hier aus nicht ohne Anpassen der Pfade (`micropython_lauf.py` war `pruefstand/micropython/lauf.py`).
