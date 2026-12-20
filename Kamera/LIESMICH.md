# Kamera-Programm 3.0

Läuft auf der OpenMV Cam RT1062 (Firmware 5.0.1, MicroPython 1.28, Kamera-Modul `csi`, ulab 6.12). Es wertet das Bild aus und schickt pro Bild eine `$L`-Nachricht an den K64, dazu am Anfang die Werte des Profils (`$P`). Protokoll Version 2: [`Schnittstelle_Kamera_K64.md`](Schnittstelle_Kamera_K64.md).

**Stand 20.12.2026:** Läuft auf der Kamera mit der K64-Firmware 3.0 (Protokoll Version 2; mit der alten Firmware sendet die Kamera das alte Format und keine Werte). `3.0.0-alpha.2` braucht auf der Kamera ca. 18 ms pro Bild (Lenktest 20.12.). `3.0.0-alpha.3` fährt gerade durch die Kreuzung: Kanten hinter der Kreuzung zählen mit, Ränder der Querspur nicht (siehe [Kreuzungen](#kreuzungen)); auf dem Auto noch zu testen, erst im LENKTEST, dann mit FAHREN über die Kreuzung.

## So kommt es auf die Kamera

1. Alle `.py`-Dateien aus `Kamera/` (ohne `werkzeuge/`) und `sobel.mpy` (nicht im Repo) in denselben Ordner auf die Kamera kopieren. Steckt eine SD-Karte, auf die Karte.
2. In `einstellungen.py` das Profil wählen (`PROFIL`, Werte für den K64) und die Aufnahme (`AUFNAHME`).
3. Erst ohne Auto in der OpenMV IDE starten: Im Terminal stehen Version, Profil, der Weg fürs Kantenbild (`sobel.mpy` oder `viper`) und für den Kreisbogen (ulab oder Python), jede Sekunde Bilder/s, wie viele Bilder ok waren und die Gründe der anderen, alle 50 Bilder die Rechenzeit, aufgeteilt in Kantenbild, Suche+Bogen, Gedächtnis und Rest (Zeichnen extra). Holt die IDE das Bild ab, rechnet die Kamera langsamer; für die echte Zeit in der IDE oben rechts „Disable“ anhaken oder mit Aufnahme ohne USB fahren (`bilder.csv`: Spalten `dauer_ms` und `us_kantenbild`, `us_suche_bogen`, `us_gedaechtnis`). Im Bild: weiße Kreuze auf den Kanten, schwarze Kreise = Mittelpunkte, schwarze Linie = Weg der Spurmitte (grau = Gedächtnis), große Kreuze = Zielpunkte, weißer Kreis = Ecke einer Kreuzung, oben eine Statuszeile.
4. Dann mit dem K64 (Firmware 3.0) in LENKTEST schieben: Die Statuszeile zeigt `LENKTEST bereit | Werte 12/12`, sobald der K64 die Werte übernommen hat. Im RTT-Log des K64 steht jeder Wert (`Kamera-Wert KP = 130 …`).
5. Läuft das, als `main.py` auf der Karte lassen; die Kamera startet dann ohne PC.

## Ablauf pro Bild (Dylans Weg)

1. **Bild** in Graustufen, 320 × 240.
2. **Kantenbild** mit Sobel, nur in den Suchzeilen. Standard ist das Modul `sobel.mpy` eines anderen Teams (Dylan 19.12.), Zeile für Zeile aufgerufen; fehlt es, rechnet unser Viper-Nachbau Bit für Bit dasselbe, nur langsamer.
3. **Kanten suchen** in 30 Suchzeilen von 230 bis 36 (`ZEILEN_ANZAHL`, je Zeile eine Kante links und rechts):
   - mit Gedächtnis: nur in Fenstern um die gemerkten Randlinien;
   - ohne Gedächtnis (Start, Spur verloren): von der Mitte nach außen; die Seite zur Spur muss heller sein.
4. **Auf den Boden umrechnen:** jede Kante in mm vor dem Auto (Tabelle aus [`../PC/Kalibrierung/`](../PC/Kalibrierung/)).
5. **Mittelpunkte:** Je Kante die Richtung der Linie aus den Nachbarkanten bestimmen, dann 255 mm senkrecht nach innen. Das klappt auch, wenn nur eine Randlinie zu sehen ist, und liegt in Kurven richtig in der Mitte.
6. **Bogen** durch die Mittelpunkte: ein Kreisbogen, auf Geraden gerade, in Kurven gekrümmt. Punkte, die mehr als 40 mm daneben liegen, fliegen raus. Nahe Punkte zählen mehr. Liegen alle Mittelpunkte nah beieinander, ist der Bogen kaum bestimmt und kippt leicht zwischen Links- und Rechtskurve (Lenktest 20.12. an der Einfahrt in die Kreuzung). Dort helfen die Kanten hinter der Kreuzung (siehe [Kreuzungen](#kreuzungen)). `GERADE_ZUG` (Zug zur Geraden bei kurzer Spanne) ist da, aber aus: Es biegt enge Kurven gerade.
7. **Prüfen.** Passt etwas nicht, ist das Bild „ungültig“, **immer mit Grund** (siehe Einblick):
   - genug Punkte, Bogen möglich, Auto nicht neben der Spur oder neben der Strecke;
   - die Kanten passen zu den Regeln: gleiche Spurbreite, Kurven nicht enger als erlaubt, eine Randlinie knickt nicht;
   - **Not-Halt:** Gibt es 45 cm lang (`NOTHALT_MM`) oder 1 s lang keine passenden Kanten, wird es „ungültig“. Der K64 hält dann nach 300 ms an.
8. **Zielpunkte** 26 / 39 / 60 cm von der Hinterachse auf dem Weg der Spurmitte (Bogen, davor und dahinter gerade) → `$L` mit nah / mitte / fern in Promille der halben Spurbreite, dazu die Krümmung des Bogens fürs Kurventempo.

## Gedächtnis und Bewegung

- Gemerkt wird der Weg der Spurmitte des letzten gültigen Bildes (Punkte alle 5 cm bis 1,6 m). Im nächsten Bild sucht die Kamera die Kanten nur in Fenstern um die vorhergesagten Randlinien (±7 cm); findet sie dort nichts Brauchbares, sucht sie wie beim Start.
- Jedes Bild wird der Weg um die Bewegung des Autos zurückgeschoben: der Weg aus dem Gas-Puls, die Drehung aus dem Servo-Puls im `$S`-Status des K64 (beides als Tabelle in `einstellungen.py`, aus den Aufnahmen gemessen). Ohne das blieben die Zielpunkte gleich, der K64 lenkte gleich weiter, und das Auto führe einen Kreis.
- Vor und hinter dem gesehenen Stück geht es gerade weiter (Tangente).

## Kreuzungen

- Ein scharfer Knick in einer Randlinie heißt: Die Linie endet (Kreuzung oder Seitenarm). Laut Regelwerk gibt es Kreuzungen mit 45° und 90°. Hinter dem Knick gehört die Linie zum Seitenarm.
- **Durch eine Kreuzung geht die Spur gerade** (Idee Dylan 20.12.: „Wenn nah nichts zu sehen ist, in die Ferne schauen“). Hinter der Kreuzung sieht die Kamera den Rand der Spur, die geradeaus weitergeht. Kanten ab der Ecke, die zusammen mit dem Stück vor der Ecke auf einer Geraden liegen, gehören deshalb zur Spur (`WEITER_HINTER_KNICK`, Toleranz `WEITER_TOLERANZ_MM` plus `WEITER_TOLERANZ_JE_M` je m). Die Richtung bestimmen die fernen Kanten mit, denn das kurze Stück vor der Ecke allein ist dafür zu ungenau. Die Ecke selbst zählt nur, wenn sie auch auf der Geraden liegt. So hat der Bogen nahe und ferne Punkte und kippt nicht mehr von Bild zu Bild (Lenktest 20.12.).
- Findet sich hinter der Ecke nichts auf der Geraden, geht der Bogen nur bis zum Knick und danach gerade weiter, in Richtung der Tangente am Knick. Das gilt auch, wenn das Auto **aus einer Kurve in die Kreuzung** fährt (z. B. in der Acht). Das ist unser wichtigster Testfall.
- **Mitten in der Kreuzung** sehen die nahen Suchzeilen die Ränder der Querspur (quer zur Fahrt), dann kommt eine große Lücke ohne Kanten, dahinter der Rand der Spur. Ist das nahe Stück kürzer als das ferne und liegen mindestens `LUECKE_ZEILEN` Suchzeilen dazwischen, zählen nahe Kanten nur, wenn sie auf der Geraden durch den Anfang des fernen Stücks liegen (höchstens `WEITER_TOLERANZ_MM` daneben).
- Noch offen: Sieht die Kamera in der Kreuzung nah gar keine Mitte, geht ein einziger Kreisbogen durch das gerade Stück hinter der Kreuzung *und* die Kurve danach. Die Richtung vorne wackelt dann etwas (Lenktest 20.12., 4,0–4,4 s).
- Auf der offiziellen Strecke kommt man oft direkt aus einer engen Schleife (Innenradius ca. 20 cm) in die Kreuzung. Die Innenlinie der Schleife endet dann in einer Spitze an der Kreuzung (der „Tropfen“ in den Bildern).
- Die Striche der Start-/Ziellinie liegen quer in der Spurmitte. Sie dürfen nicht als Randlinie zählen (zu breit, Mittelpunkt weit neben den anderen, mit Gedächtnis außerhalb der Fenster).
- Später vielleicht ein Kreuzungs-Bit an den K64 (Protokoll nur zusammen mit `Schnittstelle_Kamera_K64.md` ändern).

## Einblick

- **OpenMV IDE:** Zeichnung (Kanten, Mittelpunkte, Bogen, Zielpunkte) und eine Statuszeile.
- **Terminal:** Grund für jedes „ungültig“, Rechenzeit.
- **Aufnahme auf der SD-Karte:** Bilder und `bilder.csv` mit dem Grund, damit der Betrachter am PC ([`../PC/Betrachter/`](../PC/Betrachter/)) alles zeigen kann.

## Dateien

| Datei | Inhalt |
|---|---|
| `main.py` | Kamera starten, Schleife, UART, LEDs, Aufnahme auf die SD-Karte, Zeichnen in der IDE |
| `kamera_app.py` | alles ohne Hardware: ein Bild auswerten, mit dem K64 reden (`$S`, `$P`, `$Q`), Statuszeile, Zeichnung. Benutzen auch die PC-Tests |
| `einstellungen.py` | alle Einstellwerte: Profile für den K64, Aufnahme, Anzeige, Auswertung |
| `protokoll.py` | Nachrichten an den K64 bauen und seine lesen (`Schnittstelle_Kamera_K64.md`, Version 2) |
| `spur.py` | ein Bild auswerten: Kantenbild → Kanten → Bogen, Gedächtnis mit Bewegung, Not-Halt |
| `kantenbild.py` | Kantenbild (Sobel) in den Suchzeilen: `sobel.mpy` oder unser Viper-Nachbau, Bit für Bit gleich |
| `kanten.py` | Kanten suchen: Startsuche wie 1.0, mit Gedächtnis in Fenstern (Viper mit Probe) |
| `bogen.py` | Kette je Randlinie, Knick (Kreuzung), Mittelpunkte, Kreisbogen, Weg der Spurmitte, Zielpunkte, Gründe |
| `boden.py`, `kamera_geometrie.py` | Bildpunkt ↔ Boden in mm. `kamera_geometrie.py` wird aus `PC/Kalibrierung/kamera_auto.json` erzeugt (`PC/Kalibrierung/geometrie_erzeugen.py`), nicht von Hand ändern |
| `viper.py` | Viper-Funktionen übersetzen, mit Ersatz in Python und Startmeldung |

Teile stammen aus 1.0 und dem nie gefahrenen Entwurf 2.1 (Release `archiv-2026-12-18`), alles ist neu geprüft.

Nicht ins Repo: `sobel.mpy` und der Quelltext des anderen Teams (stehen in `.gitignore`).

## Regeln für den Code

- Es muss in MicroPython laufen: keine PC-Bibliotheken wie numpy. ulab ist erlaubt (steckt in der Kamera-Firmware).
- Rechenzeit zählt: Auf der Kamera ist MicroPython ca. 10- bis 20-mal langsamer als am PC, bei Rechnungen mit vielen Kommazahlen eher 30- bis 40-mal (jede neue Kommazahl braucht Speicher). Ziel: mindestens 30 Bilder pro Sekunde (1.0 schaffte mit Aufnahme 39–45). Messen am PC: Zeit und Speicher pro Bild unter MicroPython (`PC/Pruefstand/LIESMICH.md`).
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
