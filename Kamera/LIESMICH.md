# Kamera-Programm 3.0

Läuft auf der OpenMV Cam RT1062 (Firmware 5.0.1, MicroPython 1.28, Kamera-Modul `csi`, ulab 6.12). Es wertet das Bild aus und schickt pro Bild eine `$L`-Nachricht an den K64. Das Protokoll bleibt wie bisher: [`Schnittstelle_Kamera_K64.md`](Schnittstelle_Kamera_K64.md).

**Stand 19.12.2026:** Es gibt das Kantenbild (`kantenbild.py` mit `viper.py` und `einstellungen.py`) und ein Messskript dafür (`werkzeuge/kanten_tempo.py`). Der Rest ist noch Plan.

## Ablauf pro Bild (Dylans Weg)

1. **Bild** in Graustufen, 320 × 240.
2. **Kantenbild** mit Sobel, nur in einem Band von ca. 15–17 Zeilen. Ob das Modul `sobel.mpy` eines anderen Teams oder unser eigener Nachbau rechnet (Bit für Bit dasselbe), entscheidet ein Vergleich auf der Kamera. Außerdem vergleichen wir Sobel mit unserer bisherigen Kantensuche (Helligkeitssprünge entlang einer Linie wie in 1.0 und 2.0), siehe `Doku/Notizen.md`.
3. **Kanten suchen** (Zahl einstellbar, Start ca. 30; mehr, wenn der Prüfstand zeigt, dass es hilft und die Bildrate reicht):
   - mit Gedächtnis: nur in Fenstern um die gemerkten Randlinien;
   - ohne Gedächtnis (Start, Spur verloren): von der Mitte nach außen; die Seite zur Spur muss heller sein.
4. **Auf den Boden umrechnen:** jede Kante in mm vor dem Auto (Tabelle aus [`../PC/Kalibrierung/`](../PC/Kalibrierung/)).
5. **Mittelpunkte:** Je Kante die Richtung der Linie aus den Nachbarkanten bestimmen, dann 255 mm senkrecht nach innen. Das klappt auch, wenn nur eine Randlinie zu sehen ist, und liegt in Kurven richtig in der Mitte.
6. **Bogen** durch die Mittelpunkte: ein Kreisbogen, auf Geraden gerade, in Kurven gekrümmt. Punkte, die mehr als 40 mm daneben liegen, fliegen raus. Nahe Punkte zählen mehr.
7. **Prüfen.** Passt etwas nicht, ist das Bild „ungültig“, **immer mit Grund** (siehe Einblick):
   - genug Punkte, Bogen möglich, Auto nicht neben der Spur oder neben der Strecke;
   - die Kanten passen zu den Regeln: gleiche Spurbreite, Kurven nicht enger als erlaubt, eine Randlinie knickt nicht;
   - **Not-Halt:** Gibt es ca. 40–50 cm lang keine passenden Kanten, wird es „ungültig“. Der K64 hält dann nach 300 ms an.
8. **Zielpunkte** 26 / 39 / 60 cm von der Hinterachse auf dem Bogen → `$L` mit nah / mitte / fern in Promille der halben Spurbreite.

## Gedächtnis und Bewegung

- Die Mittelpunkte des letzten Bogens bleiben gemerkt und werden in jedem Bild benutzt.
- Jedes Bild werden sie um die Bewegung des Autos zurückgeschoben: der Weg aus dem angenommenen Tempo, die Drehung aus dem Lenkwinkel im `$S`-Status des K64. Ohne das blieben die Zielpunkte gleich, der K64 lenkte gleich weiter, und das Auto führe einen Kreis.
- Hinter dem letzten sicheren Punkt geht es gerade weiter (Tangente).

## Kreuzungen

- Ein scharfer Knick in einer Randlinie heißt: Die Linie endet (Kreuzung oder Seitenarm). Laut Regelwerk gibt es Kreuzungen mit 45° und 90°. Kanten hinter dem Knick zählen nicht.
- Der Bogen geht nur bis zum Knick. Danach geht es gerade weiter, in Richtung der Tangente am Knick. Das gilt auch, wenn das Auto **aus einer Kurve in die Kreuzung** fährt (z. B. in der Acht). Das ist unser wichtigster Testfall.
- Gegenprobe: Die Ecken auf der anderen Seite der Kreuzung liegen auf dieser Geraden, ungefähr eine Spurbreite weiter.
- Auf der offiziellen Strecke kommt man oft direkt aus einer engen Schleife (Innenradius ca. 20 cm) in die Kreuzung. Die Innenlinie der Schleife endet dann in einer Spitze an der Kreuzung (der „Tropfen“ in den Bildern).
- Die Striche der Start-/Ziellinie liegen quer in der Spurmitte. Sie dürfen nicht als Randlinie zählen (zu breit, Mittelpunkt weit neben den anderen, mit Gedächtnis außerhalb der Fenster).
- Später vielleicht ein Kreuzungs-Bit an den K64 (Protokoll nur zusammen mit `Schnittstelle_Kamera_K64.md` ändern).

## Einblick

- **OpenMV IDE:** Zeichnung (Kanten, Mittelpunkte, Bogen, Zielpunkte) und eine Statuszeile.
- **Terminal:** Grund für jedes „ungültig“, Rechenzeit.
- **Aufnahme auf der SD-Karte:** Bilder und `bilder.csv` mit dem Grund, damit der Betrachter am PC ([`../PC/Betrachter/`](../PC/Betrachter/)) alles zeigen kann.

## Geplante Dateien

| Datei | Inhalt | Grundlage |
|---|---|---|
| `main.py` | Kamera starten, Schleife, UART (`$L` senden, `$S` lesen, neu: K64-Werte mit `$P` schicken und prüfen), LEDs, Aufnahme | `main_v2.py` aus dem Entwurf 2.1 |
| `einstellungen.py` | alle Einstellwerte der Kamera an einer Stelle, dazu die Werte für den K64 (Kp, Kd, Glättung, Gas, was die Potis verstellen; siehe `Doku/Notizen.md`, 19.12.) | **angefangen**: Viper-Schalter, Sobel-Schwelle und -Weg |
| `viper.py` | Viper-Funktionen übersetzen, mit Ersatz in Python und Startmeldung | **da** (19.12.) |
| `kantenbild.py` | Kantenbild in den Suchzeilen: Sobel mit `sobel.mpy` (Zeile für Zeile oder am Stück) oder unserem Nachbau (Viper), alle Bit für Bit gleich; später für den Vergleich umschaltbar auf die bisherige Kantensuche | **da** (19.12.), aus dem Entwurf 2.1 |
| `kanten.py` | Kanten suchen mit und ohne Gedächtnis, Linien verfolgen, Knicke finden | `kantensuche.py` aus dem Entwurf 2.1, teils neu |
| `boden.py`, `geometrie_tabelle.py` | Bildpunkt → Boden in mm | aus 2.0; die Tabelle wird aus `PC/Kalibrierung/kamera_auto.json` erzeugt |
| `bogen.py` | Mittelpunkte, Bogen, Gedächtnis mit Bewegung, Prüfungen, Zielpunkte | neu (Skizze vom 18.12.) |

„Grundlage“ heißt: Die Datei liegt im Release `archiv-2026-12-18` (Ordner `Version2/entwurf_2.1_modell/` bzw. `Version2/kamera/`). Wir übernehmen nur, was wir brauchen, und prüfen es neu.

Nicht ins Repo: `sobel.mpy` und der Quelltext des anderen Teams (stehen in `.gitignore`).

## Regeln für den Code

- Es muss in MicroPython laufen: keine PC-Bibliotheken wie numpy. ulab ist erlaubt (steckt in der Kamera-Firmware).
- Rechenzeit zählt: Auf der Kamera ist MicroPython ca. 10- bis 20-mal langsamer als am PC. Ziel: mindestens 30 Bilder pro Sekunde (1.0 schaffte mit Aufnahme 39–45).
- Viper (Maschinencode) läuft am PC mit 64 Bit, auf der Kamera mit 32 Bit: feste Zahlen unter 2^30, Produkte unter 2^31. Neue Viper-Teile erst mit Startmeldung und Schalter zum Abschalten auf die Kamera, denn eine hängende Viper-Schleife kann die IDE nicht anhalten.
- Zeichenbefehle der Firmware 5: Positionen immer als Tupel, z. B. `draw_line((x0, y0, x1, y1))`.
- Steckt eine SD-Karte, startet die Kamera die Dateien **von der Karte**. Beim Testen aus der IDE also Karte raus oder dort auch die neuen Dateien.
- Jede Änderung zuerst am PC prüfen ([`../PC/Pruefstand/`](../PC/Pruefstand/)).

## Werkzeuge (`werkzeuge/`)

Kleine Skripte für die OpenMV IDE, unverändert aus der Zeit vor 3.0:

| Datei | wofür |
|---|---|
| `scharfstellen.py` | Live-Bild mit Schärfewert zum Scharfstellen des Objektivs |
| `ausrichten.py` | Live-Bild mit Hilfslinien zum Einstellen des Kamerawinkels |
| `uart_test.py` | Verbindung zum K64: schickt einen Sinus-Versatz, zeigt den `$S`-Status |
| `uart_diagnose.py` | Fehlersuche, wenn die UART-Verbindung nicht geht |
| `uart_schleife.py` | Test nur mit der Kamera (P4 mit P5 verbinden) |
| `viper_test.py` | Firmware-Version, Viper, Zeit pro Bild |
| `kanten_tempo.py` | Tempo des Kantenbilds auf der Kamera: `sobel.mpy`, unser Viper-Nachbau, Python und die 1.0-Kantensuche bei 15, 30 und 60 Suchzeilen. Braucht `kantenbild.py`, `viper.py`, `einstellungen.py` und, wenn vorhanden, `sobel.mpy` auf der Kamera |
