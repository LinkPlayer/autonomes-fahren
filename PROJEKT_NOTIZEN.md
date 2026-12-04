# NXP Cup – Projektnotizen (Gedächtnis für Claude & Team)

> Claude liest diese Datei zu Beginn jeder Sitzung und hält sie aktuell.
> Ordner: `C:\Users\dylan\Dropbox\Studium\Auto` · GitHub: https://github.com/LinkPlayer/autonomes-fahren (Klon: `C:\Users\dylan\Auto\autonomes-fahren`, Aufnahmen: `C:\Users\dylan\Auto\Fahrten`) · Stand: 30.11.2026 (6. Sitzung)

## 0. Ordnerstruktur

Das GitHub-Repo hat dieselbe Struktur wie der Dropbox-Ordner, nur ohne `Rapid3r-Kamera-Kalibrierung` (Fremdcode) und ohne Rohbilder. Dazu kommen `README.md`, `CLAUDE.md`, `.gitignore`, `.gitattributes`.

| Ordner / Datei | Inhalt |
|---|---|
| `PROJEKT_NOTIZEN.md` | diese Datei (Gedächtnis) |
| `Rapid3r-Kamera-Kalibrierung\` | Kalibrierwerkzeug der anderen Gruppe – **nicht verändern** (nur `out\`, `aufnahmen\`, `selbsttest\` entstehen darin beim Benutzen) |
| `Kamera\Kalibrierung\` | unsere Anleitung (Windows), Analyse, Selbsttest-Skript, Umbenenn-Skript, später `Ergebnisse\` |
| `Kamera\Alter_Code_Analyse.md` | Analyse des Codes der alten Gruppen (Rapid-Cars) + Plan für unseren Kamera-Code |
| `Kamera\OpenMV\` | Skripte für die Kamera: `viper_test.py`, `uart_test.py`, `main.py` (Linienerkennung v0, Aufnahme auf SD-Karte), `pc_test\` |
| `Kamera\Schnittstelle_Kamera_K64.md` | Protokoll Kamera ↔ K64 (`$L` / `$S`), Verkabelung |
| `Kamera\Teststrecke\` | gerade Teststrecke zum Ausdrucken (A4), Erzeuger-Skript, Prüfung mit der Simulation |
| `K64\` | `ANLEITUNG_K64.md` (installieren, flashen, kalibrieren, fahren) + `Firmware\source` (Code) + `Firmware\test` (PC-Tests) |
| `CAD\` | Vierkant-Makro, Toleranzringe, Schnittbild |
| `Simulation\` | Simulator + Auswertung (`ANLEITUNG_SIMULATION.md`), alte Mini-Simulation `sim_pid.py` |

## 1. Rahmen

- **Wettbewerb:** NXP Cup EMEA, Rennen 2027. Registrierung 01.10.2026 – 31.01.2027 (Anmeldung im Blick behalten). Regelwerk 2026/27: siehe Abschnitt 3.
- **Dylan:** Lenkung (Servo + Regler), Simulation/Analyse-Tool, jetzt auch **Kamera-Programmierung** (zeitkritisch, viel Hilfe von Claude gewünscht).
- **Meilenstein:** Freitag nach dem 29.11.2026 → „eine 0 fahren“ = Strecke erkennen und eine Runde abfahren.

## 2. Hardware (Teileliste „Modell HSD-2024“, Stand 07.10.2026)

| Bereich | Teil | Notizen |
|---|---|---|
| Chassis | Carten M210R (NBA101), 1:10 M-Chassis 4WD | laut `footprint.json`: Radstand 210 mm, Spur vorn 145 / hinten 141 mm (Radmitte), Rad 53 × 25 mm |
| Lenkservo | AGF-RC B45BHL V2, digital, 0,065 s/60°, 18 kg | 4,8–8,4 V; **kalibriert 03.12. (Dylan):** Anschläge 1780 µs (links) / 930 µs (rechts), **größere Pulse = links**, Mitte 1355 µs (Mitte der Anschläge, Augenmaß ≈ 1350), Grenzen 1740/980 µs (dort ruhig); ≈ 12 µs/° (Annahme Anschlag = 35°) → Grenzen ≈ 31°. Die ±190 µs aus dem Teamtest wären nur ≈ 15° gewesen. Bis 333 Hz (Datenblatt prüfen) → mit 50 Hz starten |
| Antrieb | Pichler Boost 18S + Pulsar B-30 ESC | **Flugregler (geklärt 03.12.):** 1000 µs = aus, längere Pulse = vorwärts, kein Rückwärts, keine Bremse. Wird nur scharf, wenn er beim Einschalten 1000 µs sieht; mit 1500 µs piept er rhythmisch weiter. Die Firmware sendet seit 03.12. 1000 µs als „aus“. Teamtest: fährt ab ca. +60–70 µs, +150 und +200 µs schon deutlich verschieden. Rote ESC-Ader nicht an J8 Pin 2 |
| Akku | LiPo 3S 3000 mAh, XT60 | |
| Hauptboard | RDDRONE-CUPK64 (K64F, Cortex-M4); Lenkservo an **Servo1 = J7**, Fahrtregler an **Servo2 = J8** (so verkabelt und so in der Firmware) | Programmieren nur mit J-Link EDU mini an J13 (USB kann nicht flashen). **J7/J8 Pin 2 = Spannung von J2 (über 1 Ω)**; bei uns Wandler 7,3 V → Servo direkt an J7 ok (ohne Wandler wäre es die Akkuspannung!) Schaltplan: gitbook-nxpcup (hardware-reference) |
| Kamera | OpenMV Cam RT1062 (NXP, regelkonform) + Ultra-Weitwinkel M12, 1,7 mm | Sichtfeld laut Quellen 100–180°, mit OV5640 grob 120° × 90° → Kalibrierung misst es |
| Kameramast | Carbon-Vierkantrohr 8×8 / 7×7 | gemessen 8,02 / 6,92 mm, Länge 329 mm |
| Sensorik | 2× Hall SS443R, VL53L1X ToF, IMU SEN0142, PIM453 | Hall → Geschwindigkeit (wird **erst spät montiert** → bis dahin Tempo aus dem Kamerabild); ToF → Stopp vor Hindernis |
| auf dem Board | **Gyro U27 FXAS21002C** (I2C0, 0x20), **Beschleunigung/Kompass U5 FXOS8700CQ** (I2C0, 0x1E) | beide bestückt (Dylan, 30.11.; U5 ist auf der Platine nicht beschriftet). In der Firmware noch nicht benutzt |
| Lenkung (gemessen) | Spiel vorn ca. 3 mm am Reifen bei stehendem Servo; **max. Einschlag ca. 35° je Seite** (70° gesamt, Geodreieck, 30.11.) | ≈ 6° Spiel gesamt; wenn der Servo dreht, folgen die Räder direkt. In der Simulation als „Nachgeben unter Last“ modelliert. **03.12.:** Dylan findet die Lenkung „sehr locker“. Im Schwenk-Video liegt die Mitte nach einem Schwenk von links ca. 3–4° anders als nach einem von rechts. Wo das Spiel sitzt, ist noch offen (Video zu unscharf) |
| Bedienung | Potis, DIP, I2C-Display, NeoPixel, HC-06 | Potis → Reglerwerte an der Strecke; HC-06 nur beim Testen |
| Sonstiges | 2× DFR0379, ruthex M3 | Servo braucht eigene starke Versorgung. **Kein Not-Aus-Schalter** verbaut, nur ein Kippschalter für die Versorgung (Dylan, 01.12.) |

## 3. Regeln (Rulebook 2026/27, Version 1.0, gelesen 30.11.)

Quelle: https://www.nxp.com/docs/en/supporting-information/NXP-CUP-RULEBOOK-2027.pdf (17 Seiten; Bilder noch nicht ausgewertet)
- **Strecke:**
  - 55 cm breit, mattweiß, 2 cm schwarze Randlinie, Kreuzungen 45°/90°.
  - Die Maße der Teile stehen nicht im Text. **Aus dem Bild der Beispielstrecke ausgemessen** (Maßstab Spurbreite):
    - Gerade 75 cm, Kreuzungsteil 75 × 75 cm
    - Kurve 45° mit R ≈ 47,5 cm (Mitte; innen ≈ 20, außen ≈ 75 cm)
    - „Welle“ 1,5 m mit ±4,5 cm
    - Puzzle-Teile; gesamt ≈ 7 × 4,5 m, 22,5 m lang
    - Im Simulator als Vorlage „beispiel“.
  - Der Würfel steht auf der Geraden nach den ersten zwei Kurven.
  - Die Rennstrecke wird erst kurz vorher gezeigt; Training darauf ist verboten.
- **Start/Ziel:**
  - Das Auto steht höchstens 30 cm vor der Startlinie.
  - Die Zeit läuft, sobald der erste Teil des Autos die Linie überquert.
  - Im Bild: gestrichelte Querlinie in der Spurmitte (2 Striche, ≈ 11 cm lang, ≈ 3 cm breit, ≈ 5 cm Lücke). Wird jetzt erkannt (Flag-Bit 2), der K64 zählt sie.
- **Ablauf:**
  - 1 Runde pro Versuch, 3 Versuche; gewertet wird der **erste** gültige.
  - Losfahren innerhalb von 30 s nach „Ready“ (sonst +2 s), Ziel innerhalb von 120 s.
  - 2 min Vorbereitung ohne Computer.
- **Ungültig:** mehr als 51 % der Räder neben der Strecke, Kreuzung auf der falschen Seite verlassen, Anfassen ohne Erlaubnis.
- **Würfel (Bonus 150 Punkte):**
  - weiß, 20 × 20 × 20 cm, mittig auf einer Geraden nach den ersten beiden Kurven
  - Über die „end of race“-Linie fahren, deutlich langsamer werden, ≤ 10 cm davor halten, nicht berühren.
- **Auto:**
  - max. 4 Räder, 4 Motoren, Akku ≤ 13 V und ≤ 6000 mAh, kein Spannungs-Boost
  - Kamera mit NXP-Prozessor oder ohne Prozessor über SPI; Prozessoren nur NXP
  - Fahrtregler nur als Black Box (nur Parameter einstellen)
  - kein Funk im Rennen

## 4. Architektur-Entscheidungen

- **Regler getrennt von Hardware:** `lenkwinkel = regler(versatz, geschwindigkeit)` rein rechnend; darunter `servo_set(winkel)`. Derselbe Regler-Code läuft auf dem Auto und in der Simulation.
- **Servo:** `lenkung_setzen(wert)` mit wert ∈ [−1, +1], hart auf kalibrierte Anschläge begrenzt.
- **Aufgabenteilung (entschieden 29.11.):** Kamera = nur Bildauswertung, schickt Versatz. **K64 = PD-Regler, Servo, Fahrtregler, Not-Stopp, Bedienung, Log.** Grund: Kamera-CPU frei für Bilder, Hardware-PWM/Timer auf dem K64, K64 hält an, wenn die Kamera hängt; Sensoren (Hall, ToF) hängen später auch am K64.
- **Schnittstelle Kamera ↔ K64 v1:** UART 115200 8N1, Kamera P4/P5 ↔ J12 Pin 4/5, GND Pin 1. Pro Bild `$L,seq,flags,nah,mitte,fern,qual*CS` (Versatz in Promille der halben Spurbreite, + = rechts); K64 → Kamera `$S,...` 10×/s. 150 ms ohne Nachricht / 300 ms ohne Linie → Not-Stopp. Details: `Kamera\Schnittstelle_Kamera_K64.md`.
- **Regler:** PD. I-Anteil nur bedingt (nur bei kleinem Lenkwinkel, begrenzt, Reset bei Linienverlust). D leicht glätten.
- **Kamera-Code:**
  - OpenMV-Firmware 5 → neues `csi`-Modul statt `sensor`.
  - Pixel → Boden mit Linse + **voller Drehmatrix** aus `pose.json`, nicht nur Pitch.
  - Auf der Kamera nur gefundene Linienpunkte umrechnen (Tabelle, vorab am PC berechnet), nicht das ganze Bild entzerren.

## 5. Kamerahalter (Vierkantrohr)

- Makro `CAD\Vierkant_Umbau.FCMacro` baut beide alten Halter um (Ringnut füllen → Vierkant 8,25 mit Zapfen 6,70 → M3-Querbohrung; unten Planflächen). Maße in Tabelle „Parameter“.
  - unten: Schraube M3×20; oben: M3×35 (durch die Rippen).
  - Rohr mit 3-mm-Bohrer durch das Druckteil als Schablone bohren.
- Toleranzringe `CAD\Toleranztest_Vierkant_8mm.stl` (8,10–8,50 mm) → Ergebnis in Parameter „Loch“.
- **Offen:** Makro in echtem FreeCAD noch nicht gelaufen; was am oberen Halter schlecht ist.

## 6. Kamera & Kalibrierung

- Werkzeug „Rapid3r“ geprüft → funktioniert (Test mit künstlichen Bildern: Pose auf ~1 mm / 0,05° genau). Details: `Kamera\Kalibrierung\ANALYSE.md`, Ablauf: `ANLEITUNG_WINDOWS.md`.
- Stufe 1 Linse am Monitor; Stufe 2 Einbaulage auf der Matte (A0+++, 904 × 2500 mm, gedruckt im ZDD, lange Seite 299/300 → `--scale-v 299/300`).
- Größte Fehlerquelle: wie genau das Auto in den Kästen steht → 6 Bilder pro Station, Lenkung gerade.
- Stufe 2 erst **nach** dem Vierkant-Umbau; bei jeder Änderung an Mast/Halter/Winkel wiederholen.
- Ergebnisse ablegen unter `Kamera\Kalibrierung\Ergebnisse\<Datum>_<Aufbau>\` (lens.json, pose.json, Previews).
- **Selbsttest auf Dylans PC: PASS** (29.11.) – Python/OpenCV/cam_calib laufen.
- **Alter Code:** github.com/Rapid-Cars → `Rapid3` (HSD 2024, alles in Python auf der Kamera, steuert Servo direkt), `Tom-NXP2025` (2025, C-Modul in eigener Kamera-Firmware → SPI → Teensy), `openmv` (Firmware-Fork mit `img.sobel()`). Beide: Teensy 4.1, kein Weitwinkel, nur Pixel-Logik, nur P-Regler. Details: `Kamera\Alter_Code_Analyse.md`.
- **Entscheidung Kamera-Code:** keine eigene Firmware; Standard-Firmware + MicroPython-viper (prüfen mit `Kamera\OpenMV\viper_test.py`); Tom's Zeilenverfolgung als Idee; Ergebnis in mm über Kalibrier-Tabelle.
- **Kamera-Anschlüsse (RT1062):** UART1 TX = P4, RX = P5; SPI1 P0–P3; PWM auf P0, P2, P4, P5, P7–P10.
- **Notfall-Wiederherstellung (RT1062, hat keinen DFU-Bootloader):** IDE schließen, Kamera abziehen, Jumper SBL ↔ 3,3 V stecken, erst dann einstecken, in der IDE verbinden → „RT1062 SBL“. Vorher alle Kabel zum Auto abziehen. Sonst kann das K64-Board die Kamera über P4/P5 mitversorgen, und sie wird beim Abstecken nie ganz stromlos. Wenn es hakt: mehrmals neu anstecken und andere Datenkabel probieren (so ging es am 01.12. wieder, Tipp einer anderen Gruppe).
- **Scharfstellen:** auf ca. 50 cm. Das ist die Mitte des genutzten Bereichs (ca. 0,3–1,5 m vor der Kamera), beides ist dann ausreichend scharf. Werkzeug: `scharfstellen.py`. Danach nicht mehr am Objektiv drehen, sonst ist die Linsen-Kalibrierung ungültig. Unsere RT1062 hat **keine Madenschraube** (OpenMV hat sie durch einen Konterring auf dem Gewinde ersetzt). Ohne Ring hält das Objektiv nur durch Reibung, also sichern: Konterring M12 × 0,5 (Feingewinde) oder ein Tropfen Nagellack außen am Übergang Objektiv/Halter.
- **Firmware 5.x, Zeichenbefehle:** Positionen immer als Tupel: `draw_line((x0, y0, x1, y1))`, `draw_string((x, y), text)`, `set_pixel((x, y), farbe)`. Getrennte Zahlen ergeben `TypeError: object 'int' isn't a tuple or list`. Die Farbe darf eine Zahl oder ein Tupel sein (geprüft im Quelltext `modules/py_image.c`, v5.0.1).

## 6b. K64-Firmware v0.1 (29.11.)

- Basis: HE-ARC-Treiber (Takt 100 MHz, Pins, ADC, DIP, LEDs) + eigene Module in `Car\`. Alle Einstellwerte in `Car\car_config.h`.
- Betriebsarten über DIP2/3: FAHREN, SERVO-KAL, LENKTEST, MOTORTEST. DIP1 = Motorfreigabe, DIP4 = Kp/Kd-Wahl bzw. Schwenk-Test. SW1 Start/Stopp, SW2 Stopp. Poti 1 = Gas, Poti 2 = Kp/Kd-Faktor 0,5–2.
- Sicherheit: 3 s Neutral nach Start, Not-Stopp (Taster, DIP1, Kamera-Timeout, Linie weg, Moduswechsel), Gas-Rampe, harte Grenzen, Watchdog 200 ms.
- Log: SEGGER RTT → „J-Link RTT Viewer“ (kein printf!).
- Geprüft: ARM-Build (clang, 14 KB), 117 PC-Tests, Kreuztest Python↔C, Regelkreis-Simulation (Oval R 0,5–0,8 m, 1–2 m/s: max. 6 cm Abweichung). **Noch nie auf echter Hardware gelaufen.**
- Startwerte: Servo **1355/1740/980 µs** (Mitte/links/rechts, kalibriert 03.12.; vorher 1350/1160/1540 aus dem Teamtest), ESC aus = 1000 µs (Flugregler, seit 03.12.; vorher 1500), Start +60, Max +150 µs, ~~Kp 1,2~~ **Kp 2,0** (seit 30.11., aus der Simulation), Kd 0,08 s.
- **v0.2 (30.11.):** Die ganze Fahrlogik steckt jetzt in `Car\car_app.c` (ohne Hardware: Kamera-Nachrichten, Regler, Start/Stopp, Status `$S`, Log). `car_main.c` liest nur noch Eingänge und setzt Ausgänge. So läuft dieselbe Logik in der Simulation. 148 PC-Tests, ARM-Build 14 KB.
- Kamera v0 (`Kamera\OpenMV\main.py`): Zeilensuche von unten (viper, sonst Python), Zeilen 210/160/120 ≈ 25/42/66 cm vor der Hinterachse; mit künstlichen Fisheye-Bildern getestet (`pc_test\strecke_sim.py`). Kreuzungs-Flag nur Versuch.

## 7. Simulation / Analyse-Tool (gebaut 30.11.)

- **Software-in-the-Loop:** Die echte K64-Logik (`Car\*.c` + `car_config.h`) läuft als DLL, gebaut mit `Simulation\k64lib\build_k64lib.py`. Eine Quell-Prüfsumme sorgt dafür, dass sie bei Änderungen automatisch neu gebaut wird (Windows: `pip install ziglang`). Dazu läuft das echte `Kamera\OpenMV\main.py` (Python-Variante der Zeilensuche). Simuliert werden:
  - Strecke aus Regelwerk-Teilen
  - Fischauge-Kamera im Rapid3r-Format (Standardkamera, bis die Kalibrierung da ist)
  - Licht: dunkel, Schatten, Glanz, Flackern, Rauschen, Unschärfe, Belichtungsautomatik
  - Einspurmodell mit Reifenschlupf/Allrad, Lenkspiel und Servo-Geschwindigkeit
  - Zeitablauf: 1 ms, Regler 10 ms, Servo 20 ms, Kamera 30 Hz + 35 ms Latenz, UART
- **Programme:**
  - `simulator.py`: Fenster mit virtuellem Board
  - `auswertung.py`: Aufnahmen ansehen; dazu Tempo und Drehrate aus dem Kamerabild und Kamera-Parameter an alten Aufnahmen testen
  - `strecke_bauen.py`: Strecken-Baukasten (Dylans Idee); speichert nach `Simulation\strecken\*.json`, der Simulator bietet sie an
  - Vorlage `beispiel`: Strecke aus dem Regelwerk 2026/27 mit Start-/Ziellinie (Simulation kennt die wahren Überfahrten → prüft die Erkennung)
  - Auswertung: „Streckenkarte“ setzt die Vogelperspektiven entlang des Wegs aus der Bodenbewegung zusammen (ohne Schleifenschluss) → prüft Kalibrierung/Odometrie, Teile ausmessen
  - `regressionstest.py`: Tabelle vorher/nachher
  - `selbsttest.py`
- **Aufnahmeformat `nxp-fahrt/1`:** gleich für Simulation und echtes Auto; Rohbilder + CSV + Log. Videos und Bilderordner lassen sich importieren.
- **Oberfläche:** matplotlib, weil in Dylans venv `opencv-contrib-python-headless` ist (kein `cv2.imshow`).
- **Tempo ohne Hall-Sensor:** Bodenbewegung zwischen zwei Bildern in der Vogelperspektive (ECC, Verschiebung + Drehung). In der Simulation Fehler ≈ 0,02 m/s bei 0,9 m/s und ≈ 2°/s bei der Drehrate.
- **Befunde und Änderungen (30.11.):**
  - Kamera: falsche Kreuzungen in Kurven, Sprung von „fern“ auf die Gegenseite enger Kurven, zu kleine Werte in Kurven → `auswerten()` neu: Kanten müssen stetig sein, Ein-Kanten-Schätzung nahe der letzten guten Zeile (`HALB_MAX`), Kreuzung = Lücke ohne Kanten (`LUECKE_MIN` = 7), Bezug = auf Geraden gelernte Spurbreite. `verarbeite()` bekommt dafür einen Zustand (`neuer_zustand()`).
  - Kp 1,2 → 2,0. Rastersuche Kp 1,6/2,0/2,5 × Kd 0,08/0,15 auf Oval/Acht/Kurs bei Gas 0,3/0,5.
  - Ergebnis: alle Strecken und alle Licht-Vorlagen ohne Spurverlust. Einzige Ausnahme: Acht mit starker Bewegungsunschärfe. Dort verliert die Kamera an der Einmündung zur Kreuzung die Linie, und der K64 stoppt richtig.
  - Achtung: Das passende Kp hängt davon ab, wie stark die Kamera Kurven unterschätzt (zurzeit 25–30 % in der Ferne). Die alte `sim_regelkreis.c` rechnet mit idealen Kamerawerten und bevorzugt deshalb kleinere Kp.
  - Mit 25° Einschlag hatte der Servo in den Kurven Anschlag. Mit den gemessenen 35° und R 0,475 m: Beispielstrecke ohne Spurverlust bis Gas 0,45 (≈ 1,1 m/s), max. 13 cm neben der Mitte.
  - Kreuzung: Das Auto bog in den Querarm ab, weil die gebogenen Kreuzungs-Randlinien als Spurkanten galten → Kanten werden mit ihrer Steigung vorhergesagt.

## 8. Offene Fragen / To-dos

- [x] GitHub-Link der alten Gruppe (Rapid-Cars) → Code analysiert
- [x] Selbsttest der Kalibrierung auf Dylans PC → PASS
- [ ] `Kamera\OpenMV\viper_test.py` auf der Kamera laufen lassen (zeigt auch die Firmware-Version) → Ausgabe an Claude
- [x] Kamera ↔ K64: UART, K64 regelt (entschieden 29.11.)
- [x] Versionsverwaltung: GitHub-Repo `LinkPlayer/autonomes-fahren` (29.11.), Claude hat Schreibzugriff. Repo ist öffentlich → ggf. auf privat stellen. GitLab der Uni später ggf. spiegeln.
- [ ] Repo bei allen klonen (außerhalb der Dropbox, z. B. GitHub Desktop); nach dem Anlegen das komplette MCUXpresso-Projekt ins Repo (`K64/`) übernehmen
- [ ] Objektiv scharf stellen mit `scharfstellen.py` (Zeitung in ca. 50 cm), sichern (Konterring oder Nagellack), Lackstrich
- [ ] Stufe 1 Linse (Monitor) – Objektiv vorher scharf stellen und fixieren
- [ ] Vierkant-Umbau: Toleranzringe drucken → Makro → Halter drucken → montieren
- [ ] Stufe 2 Einbaulage auf der Matte (nach dem Umbau)
- [ ] Renn-Auflösung festlegen (QVGA/QQVGA) und Linse dafür prüfen (Pose-Fit mit Bildern in dieser Auflösung)
- [x] Spannung J7 Pin 1–2 gemessen: **7,3 V** (Dylan, 01.12.). Grund: **Spannungswandler zwischen Akku und Board** (Board will 7,3 V). → Servo direkt an J7 (4,8–8,4 V erlaubt). Folge: Der K64 misst an J2 nur die Wandler-Spannung, nicht den Akku → `VBAT_WARN_V` = 6,8 V; Akku über Fahrtregler-Tiefentladeschutz/LiPo-Warner überwachen
- [x] Akku-Überwachung: Der Spannungswandler zeigt Ein- und Ausgangsspannung an → Akkuspannung ablesen (3S nicht unter ca. 9 V). Zusätzlich sinnvoll: Tiefentladeschutz im Pulsar B-30 prüfen
- [ ] BEC-Spannung (5,15 V) beim Anfahren messen (Dylan)
- [x] BEC des Fahrtreglers (rote Ader) gemessen: **5,15 V** → für die Kamera (VIN) vorgesehen; Elko (ca. 470 µF, ≥ 10 V) an VIN besorgen. Alternative: eigener 5-V-Wandler am Akku
- [x] J-Link-Test bestanden (02.12.): SW-DP 0x2BA01477, Cortex-M4 erkannt
- [ ] MCUXpresso-Projekt anlegen, Firmware flashen, erster Test (ANLEITUNG_K64 Abschn. 4–6)
- [ ] Projekt anlegen, flashen, RTT-Log sehen (Abschn. 4–6)
- [x] **Betriebsart des Fahrtreglers geklärt (03.12.):** Flugregler, Firmware auf 1000 µs = aus umgestellt. Beim Flashen weiterhin Regler ab (ein anderes Programm mit 1500 µs wäre halbes Gas).
- [x] Motortest mit der neuen Firmware (04.12.): Regler wird scharf, Räder drehen ab 1060 µs (in der Luft), `ESC_FWD_START_US` bleibt 60.
- [x] Stetigkeitsprüfung in `auswerten` (main.py) nach Lücken begrenzt (04.12., `NEUSTART_TOL`/`NEUSTART_BREITE`, siehe Verlauf).
- [ ] **Flackern der Auswertung** (04.12., Video 14:08): Eine Ursache gefunden und behoben (waagrechtes Inselende vergiftet die Kante, `KANTE_FEST`), laut Dylan flackert es aber noch. Bilder der echten Stelle besorgen (Screenshots/Aufnahme) und weiter suchen.
- [ ] Lenk-Glättung (`LENK_GLAETT_S` 0,12) und Kd (DIP4 + Poti 2) auf der Strecke ausprobieren, gute Werte in `car_config.h` eintragen.
- [ ] Kamera braucht mit SD-Karte ~50 s bis zur ersten Nachricht (04.12.): ohne Karte prüfen, andere Karte (8–32 GB, FAT32).
- [ ] Prüfung „neben der Strecke“ (`AUSSEN_PRUEFEN`) auf der echten Strecke testen: Auto neben die Randlinie → LED rot.
- [ ] Aufnahme mit **neuer SD-Karte** (Dylan besorgt eine; 16–32 GB, FAT32): `main_aufnahme.py` als `main.py` auf die Karte, ohne USB fahren, danach `kamera_log.txt` und `fahrten/` ansehen. `K64: -` war kein Leitungsfehler (Board war aus); mit Board an muss `K64: $S,…` erscheinen.
- [ ] Kreuzungserkennung für den Meilenstein „8“ neu machen: Seit 04.12. meldet die Kamera eine Kreuzung nur noch, wenn die Spur dahinter gerade weitergeht (in der Sim-Acht fast nie). Idee: die quer liegenden Randlinien der Querstraße direkt suchen.
- [ ] Nach der ersten echten Fahrt, in der Simulation (Regressionstest als Schiedsrichter): (1) Sicherheit pro Linie (nah/mitte/fern) von der Kamera mitschicken und im K64 danach gewichten, (2) Tempo nach „Kurve voraus“ (fern − nah) und Sicherheit, (3) Vorausschau abhängig vom Tempo, (4) „fern“ je nach Zahl der stützenden Zeilen weich mit „mitte“ mischen statt hart umzuschalten. Gewichte nur langsam ändern, sonst springt e und der D-Anteil zuckt (Dylans Ideen aus der Konzeptpräsentation und vom 04.12.).
- [x] Servo kalibriert (03.12.): 1355/1740/980 µs, größere Pulse = links, Schwenk-Test ohne Brummen
- [x] Richtung bestätigt (03.12.): Im LENKTEST auf der Papierstrecke lenkt das Auto in beiden Videos zurück zur Mitte (ganze Kette Kamera → K64 → Servo)
- [ ] **Zucken beim Geradestehen** klären: Aufnahme im LENKTEST auf der Papierstrecke (SD-Karte, `auto_NNN`) in `auswertung.py` ansehen: In welchen Bildern springen die Werte, welche Kanten findet `main.py` dort? Auf der echten Strecke prüfen, ob es dort auch auftritt
- [ ] **Lenkspiel finden und verringern** (Rad bei stehendem Servo bewegen, Kette Rad → Servo absuchen; Gegenprobe ohne Servo). Vorher/nachher an der Reifenkante messen, Ziel < 1 mm. Danach `lenkungsspiel_grad` in der Simulation anpassen
- [ ] Lenkwinkel an den Grenzen 1740/980 mit dem Geodreieck messen → `servo_us_pro_grad` in der Simulation
- [ ] ESC einrichten (MOTORTEST, Räder in der Luft), erst nach der Klärung der Betriebsart
- [x] Kamera RT1062 startete nach einem fehlgeschlagenen Update nicht mehr (01.12.) → läuft wieder nach mehrmaligem Neu-Anstecken mit anderen Kabeln (siehe Verlauf 01.12. (4) und (5))
- [ ] Kamera: `uart_test.py` (Verbindung), dann `main.py`, `X_MITTE` einstellen, Bildrate prüfen
- [ ] Erste Fahrt „0“ (FAHREN), Kp/Kd mit Poti 2 einstellen und in `car_config.h` übernehmen
- [ ] Kamera-Versorgung 5 V (siehe Messung oben): Das Board hat **keinen** 5-V-Ausgang (J1/J4/J5/J6 = 3,3 V, J9/J10 = geschaltete Akkuspannung → nie für die Kamera!). BEC-Spannung des Pulsar B-30 messen: Bis 5,0 V ist sie für VIN ok, 6 V ist zu viel. Sonst einen eigenen 5-V-UBEC am LiPo verwenden; GND der Kamera an J12 Pin 1.
- [x] Maximaler Lenkeinschlag ≈ 35° je Seite (Dylan, Geodreieck). Bei der Servo-Kalibrierung prüfen, dass der volle Einschlag erreicht wird; enge Kurven (R 0,475 m) brauchen ≈ 25°.
- [ ] Kamera: Auswertung auf dem Boden statt in Pixeln (Tabelle aus `lens.json` + `pose.json`), sobald kalibriert; danach Kp neu bestimmen (Simulation)
- [ ] Kamera: Aufnahme auf SD-Karte in `main.py` (Rohbilder + Nachrichten) für die Auswertung echter Fahrten
- [ ] Gyro U27 in der Firmware nutzen: beim Start WHO_AM_I prüfen, Drehrate loggen, später als innere Regelschleife gegen Lenkspiel
- [ ] Fahrzeugmodell der Simulation mit den ersten echten Aufnahmen abgleichen (Lenkgeschwindigkeit, Gas → Tempo, Grip)
- [ ] Später: Würfel mit Ultraschall (laut Dylan) oder VL53L1X-ToF (laut Teileliste)? HC-06 als Funk-Log beim Testen, I2C-Display für Reglerwerte an der Strecke
- [ ] Was ist am oberen Halter schlecht?
- [x] Regelwerk 2026/27 gelesen, Beispielstrecke ausgemessen, Start-/Ziellinie erkannt (Flag-Bit 2) und gezählt
- [ ] Echte Streckenteile nachmessen und mit dem Regelwerk-Bild vergleichen (`nxpsim/strecke.py`)
- [ ] Nach der Ziellinie: langsamer werden und vor dem Würfel halten (braucht ToF/Ultraschall oder Würfel-Erkennung in der Kamera)

## 9. Dateien

| Datei | Inhalt |
|---|---|
| `CAD\Vierkant_Umbau.FCMacro` | FreeCAD-Makro Umbau beider Halter |
| `CAD\Toleranztest_Vierkant_8mm.stl` | 5 Testringe |
| `CAD\Schnittbild_Vierkant_Aufnahme.png` | Schnitt durch die neuen Aufnahmen |
| `Simulation\sim_pid.py` | Mini-Simulation P/PD/PID |
| `Simulation\ANLEITUNG_SIMULATION.md` | Simulator, Auswertung, Regressionstest: Bedienung, Befunde, Grenzen |
| `Simulation\simulator.py`, `auswertung.py`, `regressionstest.py`, `selbsttest.py` | Startprogramme |
| `Simulation\nxpsim\` | Module (Strecke, Kamera, Rendering, Fahrzeug, Ablauf, Aufnahme, Analyse, Oberfläche) |
| `Simulation\k64lib\` | K64-Logik als DLL (`bin\carsim_win64.dll` eingecheckt) |
| `K64\Firmware\source\Car\car_app.c` | Fahrlogik ohne Hardware (von Firmware und Simulation benutzt) |
| `Kamera\Kalibrierung\ANLEITUNG_WINDOWS.md` | Kalibrierung Schritt für Schritt |
| `Kamera\Kalibrierung\ANALYSE.md` | Prüfung des Werkzeugs, Testergebnisse, Befunde |
| `Kamera\Teststrecke\Teststrecke_A4.pdf` | 1 m gerade Strecke aus 10 Blättern A4 quer (55 cm, Linien 2 cm), Seite 1 = Anleitung + Legeplan |
| `Kamera\Teststrecke\teststrecke_a4.py`, `pruefe_mit_simulation.py` | erzeugt das PDF (reportlab); prüft mit dem Kameramodell, ob `main.py` die Papierstrecke erkennt |
| `Kamera\Kalibrierung\selbsttest_bilder.py` | künstliche Testbilder mit bekannter Wahrheit |
| `Kamera\Kalibrierung\umbenennen.py` | Matten-Bilder 0000.bmp → a1.bmp … |
| `Kamera\Kalibrierung\beispiel_pose_preview.jpg` | so sieht ein gutes Pose-Ergebnis aus |
| `Kamera\Alter_Code_Analyse.md` | Analyse Rapid3 / Tom-NXP2025 + Plan Kamera-Code |
| `Kamera\OpenMV\viper_test.py` | Kamera-Check: Firmware, viper, Zeit pro Bild |
| `Kamera\OpenMV\uart_schleife.py` | Schleifentest nur für die Kamera (P4 mit P5 verbinden) |
| `Kamera\OpenMV\uart_diagnose.py` | Fehlersuche: UART einfach, UART mit init, Kabel P4→P5 ohne UART (Pin-Test) |
| `Kamera\OpenMV\uart_test.py` | Verbindungstest: schickt Sinus-Versatz an den K64, zeigt dessen Status |
| `Kamera\OpenMV\ausrichten.py` | Live-Bild mit Hilfslinien zum Einstellen des Kamerawinkels |
| `Kamera\OpenMV\scharfstellen.py` | Live-Bild mit Schärfewert zum Scharfstellen des Objektivs |
| `Kamera\OpenMV\main.py` | Linienerkennung v0 → `$L` an K64 |
| `Kamera\OpenMV\pc_test\strecke_sim.py` | künstliche Fisheye-Streckenbilder, prüft `main.py` am PC (+ `strecke_sim.png`) |
| `Kamera\Schnittstelle_Kamera_K64.md` | Protokoll und Verkabelung |
| `K64\ANLEITUNG_K64.md` | Installation, Flashen, Kalibrieren, erste Fahrt, Spickzettel, Fehlersuche |
| `K64\Firmware\source\` | Firmware (in MCUXpresso-Projekt `source` kopieren) |
| `K64\Firmware\test\` | PC-Tests, Regelkreis-Simulation, Kreuztest |

## 10. Verlauf

- **29.11.2026 (1):** Projektstart. Board und Regeln recherchiert, Teileliste ausgewertet, PD vs. PID simuliert, Toleranzringe und Vierkant-Makro gebaut, Notizdatei angelegt.
- **29.11.2026 (2):** Ordner freigegeben. Kalibrierwerkzeug komplett gelesen und mit künstlichen Bildern getestet (funktioniert, auch mit OpenCV 5). Windows-Anleitung, Analyse, Selbsttest und Umbenenn-Skript geschrieben, Ordnerstruktur angelegt.
- **29.11.2026 (3):** Selbsttest bei Dylan: PASS. Rapid-Cars-Repos (Rapid3, Tom-NXP2025, openmv-Fork) gelesen und analysiert; Plan für Kamera-Code; `viper_test.py` geschrieben. Frage GitLab: Claude kommt an ein Uni-GitLab nicht heran → Dropbox-Ordner oder GitHub.
- **29.11.2026 (4):** Entscheidung: K64 regelt, Kamera liefert nur Versatz. ARC-Schaltplan + HE-ARC-Beispielcode ausgewertet (J7/J8 = Akkuspannung!, J12 = UART4, J13 = SWD). Pulsar B-30 als Auto-Regler erkannt. K64-Firmware v0.1, Protokoll v1, Kamera-Skripte `uart_test.py` + `main.py`, Anleitung K64 geschrieben und getestet (PC). GitHub-Verbindung erklärt (claude.ai → Connectors → GitHub).
- **29.11.2026 (5):** GitHub-Repo eingerichtet: Ordnerstruktur wie Dropbox, README (Überblick, Struktur, Schnellstart, Sicherheit, Zusammenarbeit, Lizenzen), CLAUDE.md, .gitignore. Stand als Pull Request #1. Beschreibung/Themen des Repos kann Claude nicht setzen (Verbindung erlaubt keine Repo-Einstellungen) → Dylan trägt sie unter „About“ ein.
- **30.11.2026 (6):** Simulation gebaut (Software-in-the-Loop mit echter K64-Logik als DLL und echtem `main.py`), dazu Auswertungsfenster, Regressionstest und Selbsttest. Ergänzt um Rauschen und Lichtverhältnisse (Dylans Idee), Lenkspiel (≈ 3 mm am Reifen), Reifenschlupf und einen Strecken-Baukasten (Dylans Idee). Firmware v0.2: Logik nach `car_app.c`. Die Simulation hat Schwächen der Kamera-Auswertung gefunden (Rauschen, falsche Kreuzungen in Kurven, Sprünge in engen Kurven) → `main.py` überarbeitet. Kp 1,2 → 2,0. Fragen beantwortet: 5 V für die Kamera (UBEC), Gyro/Beschleunigungssensor sind auf dem Board (U27/U5, von Dylan bestätigt), Tempo ohne Hall-Sensor aus dem Kamerabild. Branch `simulation` → Pull Request.
- **30.11.2026 (6b):** Regelwerk 2026/27 als PDF von Dylan. Beispielstrecke ausgemessen (Gerade 0,75 m, Kurve R 0,475 m) und als Vorlage `beispiel` nachgebaut, mit Welle und gestrichelter Start-/Ziellinie. Start-/Ziellinie: Erkennung in `main.py` (Flag-Bit 2), der K64 zählt sie und loggt die Rundenzeit (`ZIEL_SPERRE_MS`). Kreuzungsfehler gefunden und behoben (Kanten mit Steigung vorhersagen). Lenkeinschlag 35° (Dylan) im Modell. Strecken-Rekonstruktion aus Aufnahmen besprochen: nützlich zum Prüfen von Kalibrierung und Odometrie und zum Ausmessen der Teile, fürs Rennen (1 Runde, unbekannte Strecke) kaum.
- **01.12.2026:** Anschlüsse geklärt: Servo1 = J7 = Lenkservo, Servo2 = J8 = Fahrtregler (passt zur Firmware). Kein Not-Aus, nur Kippschalter. Spannungswandler Akku → Board 7,3 V → Servo direkt an J7; Akku-Warnung im K64 auf 6,8 V (misst nur den Wandler). Kamera über den BEC des Fahrtreglers (5,15 V); eigener 5-V-Wandler + Elko als spätere, sauberere Lösung.
- **01.12.2026 (2):** Frage Kamerawinkel, mit der Simulation geprüft. Neigung 26–40° fährt etwa gleich gut, wenn die Auswertezeilen dieselben Bodenentfernungen sehen (ab ca. 31 cm vor der Hinterachse). 20° ist zu flach, ab ca. 44° liegt die Ferne am oberen Bildrand und es wird schlecht. Großer Gewinn nur, wenn die Kamera den Boden dicht vor dem Auto sieht (ab ca. 14 cm; Simulation: max. Abweichung 65 statt 130 mm). Das geht aber nur, wenn das Auto selbst nicht im Bild ist (die Simulation zeichnet das Auto nicht). Empfehlung: 32–38°, so neigen, dass die Fahrzeugfront gerade unten aus dem Bild verschwindet. Danach fest montieren, kalibrieren, `Y_START` knapp über die Front setzen und Kp neu prüfen. Kamera weiter vorn am Auto wäre besser als ein steilerer Winkel.
- **01.12.2026 (3):** Kamera läuft an der OpenMV IDE (erst Ladekabel ohne Daten erwischt). Firmware **OpenMV 5.0.1** (MicroPython 1.28), Sensor OV5640. In 5.x gehen die Zeichenbefehle nicht mehr mit getrennten Zahlen für die Position → in `main.py` und `ausrichten.py` Koordinaten (und Farben) als Tupel. (Anfangs für ein Farbproblem gehalten, siehe (5).)
- **01.12.2026 (4):** Kamera nach einem fehlgeschlagenen Update in der IDE 5.1.1 nicht mehr startfähig. Zuerst schlug `flash-erase-region 0x60001000` mit 20106 „Command Failure“ fehl, danach brach jede Wiederherstellung mit 20107 „SFDP Not Found“ ab. Eigene Tests mit dem spsdk der IDE (nur lesen): ROM-Modus und das Ladeprogramm im RAM (K2.8.0) laufen, aber der Flash-Chip antwortet weder bei 30 noch bei 80 oder 133 MHz („SFDP Not Found“, Lesen → „Memory Not Configured“). Die Abfrage über 4 oder 2 Leitungen lehnt das Ladeprogramm ab („Invalid Argument“). Verdacht: Defekt am Flash-Chip. Nächste Schritte: alle Kabel zum Auto ab, Wiederherstellung einmal wiederholen, sonst an OpenMV (Forum/E-Mail, englischer Text mit Messwerten liegt bei Dylan).
- **01.12.2026 (5):** Kamera läuft wieder (Firmware 5.0.1), nachdem Dylan sie auf Tipp einer anderen Gruppe mehrmals neu angesteckt und andere Kabel probiert hat. Die Ursache ist unklar, ein Defekt war es nicht. Dann `TypeError` in `ausrichten.py` bei `draw_string`. Im Quelltext der Firmware 5.0.1 nachgesehen: Die **Position** muss ein Tupel sein, die Farbe darf Zahl oder Tupel sein (Abschnitt 6). Korrigiert: `draw_string` in `ausrichten.py` und `set_pixel` in `main.py` (hätte beim ersten Start mit `DEBUG_ZEICHNEN` ebenfalls abgebrochen). Beide Skripte am PC mit einem Ersatz-Bild geprüft, das die Argumente wie die Firmware prüft (alte Fassung → derselbe Fehler, neue → läuft). Regressionstest vorher/nachher identisch.
- **02.12.2026:** Andere Gruppe arbeitet wegen USB-Problemen nur noch mit der SD-Karte. Besprochen: am PC weiter über USB (Live-Bild zum Ausrichten, Scharfstellen und Kalibrieren), im Auto mit SD-Karte. Das Fahrprogramm kommt nur auf die Karte. Die SD-Aufnahme in `main.py` ist angeboten. Neues Werkzeug `scharfstellen.py`: VGA-Live-Bild mit Schärfewert im Kasten in der Bildmitte, Bestwert und Balken. Das Maß sind die quadrierten Helligkeitssprünge geteilt durch die mittlere Helligkeit zum Quadrat. Es fällt mit Unschärfe stetig und hängt nicht von der Belichtung ab. Die erste Idee (Beträge, geteilt durch die Streuung) stieg bei Unschärfe sogar an und wurde verworfen. Geprüft mit Testbildern (Schachbrett, Text, mit/ohne Rauschen) und am Firmware-Ersatz. Fokus auf ca. 50 cm.
- **02.12.2026 (2):** Dylan findet keine Madenschraube, er kann das Objektiv nur rein- und rausschrauben. Laut OpenMV-Forum haben neuere Kameras statt der Schraube einen Konterring auf dem M12-Gewinde. Anleitung und `scharfstellen.py` angepasst: Ring lösen, scharf stellen, Ring kontern. Ohne Ring mit Nagellack oder einem Konterring M12 × 0,5 sichern. Mit dem Weitwinkel-Objektiv reicht ein A4-Blatt in 50 cm nicht für den Messkasten, deshalb Zeitung oder mehrere Blätter. Geprüft: Die Simulation rechnet mit ca. 126° × 93° Sichtfeld, das passt zum 1,7-mm-Weitwinkel aus Abschnitt 1, nicht zum Standardobjektiv (2,8 mm, 70,8° × 55,6°).
- **02.12.2026 (3):** Erstes Scharfstellen, Bild vom Schreibtisch (VGA). Kantenbreite (10–90 %) gemessen: Median 2,75 px, und zwar nah (Tisch, 2,75), mittel (Monitore, 2,5) und weit (Tür, 3,0) gleich scharf. Zum Vergleich: dasselbe Bild leicht weichgezeichnet (σ = 0,8 px) ergibt 3,5 px. In QVGA (Fahrbetrieb) sind das ca. 1,4 px, das reicht. Der Balken stand nur halb, weil „best“ von einem anderen Bildinhalt stammte (unruhiges Motiv, Kamera bewegt). Hinweis dazu in Skript und Anleitung ergänzt.
- **02.12.2026 (4):** Ausrichten: Bumper erst 7 px über `Y_START`, nach dem Hochkippen 4–5 px darunter. Das Maßband in Fahrtrichtung lag bei „nah“ 17 px und bei „fern“ 10 px links der Mitte: Kamera sitzt etwas rechts und ist leicht nach rechts gedreht → bei „fern“ auf die Linie drehen. Abstände der Linien (nah/mitte/fern/Y_ENDE), Linsenhöhe und Abstand Linse–Bumper stehen noch aus.
- **02.12.2026 (5):** Verbindungstest Kamera ↔ K64 vorbereitet. Neu ist `uart_schleife.py` (Kamera allein, P4–P5 gebrückt). Dann `uart_test.py` mit dem K64 in LENKTEST. Geprüft: Auf der RT1062 ist `UART(1)` = P4/P5, der einzige UART am Stecker. Beide Skripte am PC gegen einen UART-Ersatz getestet (Schleife, kein Kabel, gestört, K64 mit `$S`). Servo erst nach SERVO-KAL anstecken, die Startwerte 1220/1820 µs sind ungeprüft. Einschaltreihenfolge: Kamera zuerst an, zuletzt aus. **Entscheidung: Wir bleiben bei UART**, auch wenn die andere Gruppe SPI benutzt. Eine `$L`-Zeile (ca. 30 Zeichen) braucht bei 115200 Baud ca. 2,6 ms, bei 30–50 Bildern/s ist die Leitung nur zu ca. 8–13 % ausgelastet. SPI brächte höchstens ca. 2 ms pro Bild, kostet aber 4 Leitungen und ein zeitkritisches Slave-Programm auf der Kamera. Falls nötig, zuerst die Baudrate erhöhen (beide Seiten + Schnittstellen-Doku).
- **02.12.2026 (6):** Erster Teamtest `Antrieb.c` (HE-ARC-Board, SDK, FTM2 mit 100 Hz, PTB18/19 ALT3, FTMEN aus; das macht unsere `car_pwm.c` genauso). Servo: Mitte 1350 µs, ±190 µs lenkt weit, aber nicht bis zum Anschlag → in `car_config.h` übernommen (1350/1160/1540). Die Richtung ist im Teamtest widersprüchlich kommentiert, deshalb gilt die Annahme „kleiner = links“; mit dem Schwenk-Test prüfen. Simulation angepasst: wahre Mitte 1350, ±190 µs ≈ 30° (Annahme). Regressionstest vorher/nachher: keine neuen Spurverlassen (acht 0,45: 1 statt 2), Oval etwas unruhiger (Mittel 42–56 statt 32–34 mm), weil die Lenkung pro Befehl schwächer ist. PC-Tests 152/152, DLL neu gebaut. **Fahrtregler:** Laut Teamtest ist der Pulsar B-30 ab Werk ein Flugregler (1000 µs = aus, armt nur mit 1000 µs) und lässt sich auf einen 4D-Modus (vor/zurück) umkalibrieren. Die frühere Annahme „Auto-Regler, 1500 µs“ war also so nicht sicher. Gefahr bei falscher Betriebsart: Flugmodus + 1500 µs = halbes Gas, 4D + 1000 µs = voll rückwärts. Entscheidung offen, Firmware-Werte für den ESC unverändert. Warnung in `car_config.h`, ANLEITUNG_K64 und CLAUDE.md ergänzt.
- **02.12.2026 (7):** J-Link EDU Mini an J13: erst „Communication error while accessing MDM-AP“ mit VTref 2,77 V. Ursache: Flachkabel am J-Link verdreht, dort ist die Richtung nicht zu sehen. Umgedreht → `Found SW-DP with ID 0x2BA01477`, `Cortex-M4 identified`. Die J-Link-Firmware wurde dabei automatisch aktualisiert. Hinweis in ANLEITUNG_K64 Abschn. 3 und 12 ergänzt.
- **02.12.2026 (8):** Firmware auf dem K64 läuft (alter Stand mit Servo 1520). Der Verbindungstest zeigt zuerst viele UART-Fehler beim K64 und nichts bei der Kamera. Ursache 1: Die Masse fehlte. Danach kommt in beiden Richtungen nichts an, und auch die Brücke P4–P5 an der Kamera kommt nicht zurück. Der Fehler liegt also auf der Kamera-Seite (Pins oder Kabel). Neu ist `uart_diagnose.py`, das UART und Kabel getrennt prüft. Auf der Kamera die beschrifteten Pins P4/P5 nehmen, nicht den 4./5. Pin der Reihe. P4/P5 nie direkt auf 3,3 V legen.
- **02.12.2026 (9):** Ursache 2: An der Kamera waren die falschen Pins belegt, weil die Beschriftung neben dem Pin steht. Mit den richtigen P4/P5 klappt die Brücke. Am K64 kommen in **beiden Richtungen** Daten an: Der K64 empfängt fehlerfrei (`UART-Fehler=0`), die Kamera bekommt 10 `$S`-Zeilen pro Sekunde. `uart_schleife.py` erkennt K64-Zeilen jetzt extra („vom K64“), statt sie als Fehler zu zählen. Nächster Schritt: `uart_test.py` in LENKTEST.
- **02.12.2026 (10):** `uart_test.py` gegen die K64-Firmware: `ok` steigt um 30/s, 0 Prüfsummen-, Format- und UART-Fehler, 0 Lücken. Die Kamera bekommt die `$S`-Zeilen. Erst stand der K64 auf MOTORTEST (DIP2 noch an). Danach LENKTEST: Laut Video folgt der Servo dem Sinus. Die Kette Kamera → UART → K64 → Servo funktioniert. Auf dem Board ist noch der alte Stand: Mitte 1520, Grenzen 1220/1820, also bis zu 470 µs neben der echten Mitte 1350. Bei Vollausschlag drückt der Servo wahrscheinlich gegen den Anschlag (im Video nicht sicher zu erkennen, Ton zu leise). Deshalb vor weiteren Servotests die neuen Werte flashen.
- **03.12.2026 (1):** Die Anleitung zur Servo-Kalibrierung (ANLEITUNG_K64, Abschnitt 7) ist jetzt genauer:
  - Richtung: Mit SW2 tippen und von hinten schauen.
  - Anschlag: Das Rad bewegt sich nicht mehr oder der Servo brummt. Dann 20 µs zurück.
  - Mitte: Wegen des Lenkspiels von beiden Seiten herantippen und den Mittelwert nehmen. 10 µs Fehler ergeben knapp 1 cm Versatz auf der Geraden.
  - Beide Seiten bekommen den kleineren Ausschlag.
  - Schwenk-Test: Erst DIP4, dann DIP2. So beginnt er immer links (am PC mit `car_logic.c` geprüft).
  - Richtungstest mit Kamera ohne Strecke: zwei Klebestreifen (Abschnitt 9).
  - Nebenbei: Dylans alte microSD aus einem Raspberry Pi ließ sich am eigenen PC nicht formatieren (auch nicht mit SD Card Formatter). Gerade wird sie an einem anderen Rechner formatiert.
- **03.12.2026 (2):** Dylan hat den Servo kalibriert (SERVO-KAL).
  - Anschläge 1780 µs (links) und 930 µs (rechts). Größere Pulse lenken also nach **links**, anders als bisher angenommen. Das passt zum Kommentar im Teamtest („1300 zu weit rechts, 1400 zu weit links“).
  - Grenzen 1740/980 µs, dort ist der Servo ruhig. Die Mitte ist wegen des Spiels nur grob zu sehen (≈ 1350). Deshalb nehmen wir die Mitte der Anschläge: 1355. Das Spiel hebt sich an den Anschlägen auf.
  - **Erkenntnis:** Der Lenkbereich ist etwa doppelt so groß wie die ±190 µs aus dem Teamtest. Mit ±190 µs hätte Otto nur ≈ 15° eingeschlagen, die engen Kurven (R 0,475 m) brauchen ≈ 24°. Jetzt sind es ≈ 31° (≈ 12 µs/°, Annahme Anschlag = 35°). Das ist pro Reglerbefehl etwa so viel wie bisher in der Simulation (30°). Kp 2,0 bleibt der Startwert.
  - Schwenk-Video ausgewertet: 1,5-s-Takt sauber, in der Tonspur kein Dauerbrummen an den Enden, Einschlag im Bild grob 30–35°. Die Richtung ist im Video nicht prüfbar (von vorne gefilmt, Schwenk lief schon) → Dylan prüft von hinten. Spiel: Die Mitte nach links/rechts unterscheidet sich um ≈ 3–4°. Das zweite Video (Rad von Hand bewegt) ist zu unscharf, um die Stelle zu finden.
  - Geändert: `car_config.h` 1355/1740/980. In `test_host.c` hingen zwei Prüfungen von „rechts = größere Pulse“ und von der Rundung ab, sie sind jetzt richtungsunabhängig (152/152). Simulation: wahre Mitte 1355, 850 µs für 70°, `servo_richtung = -1`. Außerdem `ERSATZ_CONFIG` (auch Kp 2,0) und `batch.py --lenkung` (nimmt den Ausschlag aus der Firmware statt fest 300 µs). DLL und Linux-Bibliothek neu gebaut.
  - Regressionstest vorher/nachher: nirgends mehr Spur verlassen (acht 0,45 vorher 1×). Oval im Mittel 36–46 statt 42–56 mm, acht 35–39 statt 36–52 mm, kurs und beispiel ±2 mm gleich.
- **03.12.2026 (3):** Das Lenkspiel wird erst nach der Fahrt am 04.12. angegangen. Dylan hat kein schwarzes Klebeband, deshalb gibt es jetzt eine Teststrecke zum Ausdrucken (`Kamera\Teststrecke\`).
  - Aufbau: 5 Reihen aus je 2 Blättern A4 quer, ca. 1 m. Die Blätter überlappen 1 cm in der Mitte und 1 cm zwischen den Reihen. Linien 2 cm, 17 mm vom Außenrand, außen 55 cm.
  - Am PC nachgemessen: Linien bei 17,0–37,0 mm, Kontrollbalken 100,0 mm.
  - Mit dem Kameramodell gerendert (Holzboden, Nähte, 5–12 mm Lücken in den Linien an den Blatträndern): `main.py` erkennt die Spur immer, ohne Kreuzung, mit den richtigen Vorzeichen (Auto 10 cm rechts → ca. −340 ‰).
  - Wichtig: Das Papier muss schon unter dem Auto anfangen (Hinterräder auf Reihe 1). Beginnt es erst an der Vorderachse, sehen die unteren Bildzeilen den Boden, und manchmal kommt „keine Linie“.
  - Damit lassen sich daheim prüfen: die Lenkrichtung im LENKTEST, `X_MITTE` (mittig: nah/mitte/fern zwischen −50 und +50) und ob die Kamera verdreht ist (Werte nach fern hin größer).
- **03.12.2026 (4):** Lenktest auf der Papierstrecke, zwei Videos von Dylan, Bild für Bild ausgewertet.
  - **Richtung stimmt.** Wird das Auto gedreht, lenken die Räder gegen. Steht es links an der Linie, lenken sie nach rechts. Damit ist „größere Pulse = links“ über die ganze Kette bestätigt.
  - **Zucken beim Geradestehen:** Das Auto stand still. Trotzdem zucken die Räder 3–6× pro Sekunde für ca. 0,1 s zur selben Seite und wieder zurück, im Bildmaß ca. 8°. Das passt zu Ausreißern in einzelnen Kamerabildern. Der Regler verstärkt sie: Ein Ausreißer Δe ergibt im selben Bild u ≈ 3,5·Δe (P 2·Δe, D ≈ 1,5·Δe), im nächsten Bild D ≈ −0,9·Δe. Ist das Auto stärker gedreht, steht u an der Grenze ±1, dann sieht man es nicht.
  - Verdacht: Nähte des Papiers. Die Mittelnaht liegt genau am Startpunkt der Zeilensuche, eine Schattennaht dort gibt eine falsche Kante auf einer Seite, also einseitige Zucker. Im zweiten Video hängt außerdem ein schwarzes Kabel vor dem Auto im Kamerabild. Die Linien sind grau statt schwarz gedruckt (im Handyvideo ca. 50 % der Papierhelligkeit; reicht für `KONTRAST` 70 %).
  - Simulation: Schwache Nähte (−18 bzw. −60 Helligkeit) sind unkritisch. Dunkle Schattennähte (−100, 2 mm) werden als Kante genommen, dann springen die Werte um bis zu ±1000 ‰.
  - Getestet und **nicht übernommen:** Median aus 3 Kamerawerten im K64. Er kostet ein Bild Verzögerung, im Regressionstest verlässt das Auto dann auf der Acht bei 0,35 und 0,45 die Spur (vorher nie). Erst die Ursache im Bild finden.
- **03.12.2026 (5):** Die Kamera läuft jetzt ohne USB vom Board aus, mit SD-Karte. **Aufnahme in `main.py` eingebaut** (Dylans Wunsch, um das Zucken zu finden).
  - Gespeichert wird im Format `nxp-fahrt/1`: Rohbilder `bilder.u8`, `bilder.csv` mit Zeit, Werten, `$L`, letzter `$S`-Zeile, Rechen- und Schreibzeit, dazu `meta.json` mit den Kamera-Parametern. Ziel: SD-Karte `/sdcard/fahrten/auto_NNN` (Firmware 5: SD unter `/sdcard`, interner Speicher `/flash`, nachgesehen in `_boot.py` von v5.0.1).
  - Aufgenommen wird nur im LENKTEST und beim Fahren (Countdown/Fahrt + 2 s), erkannt an den `$S`-Zeilen. `AUFNAHME = 2` nimmt immer auf, `0` nie. Blaue LED = Aufnahme läuft.
  - Nicht mit IDE (`omv.debug_mode()`), weil die Karte dann auch am PC hängt. Der Ordner entsteht erst, wenn sich der K64 meldet, sonst würde schon beim Kopieren über USB geschrieben. Leere Ordner früherer Starts werden aufgeräumt.
  - Gesichert wird alle 2 s und am Ende jeder Aufnahmephase. Ein Schreibfehler schaltet nur die Aufnahme ab, nie die Erkennung. Das Bild wird nach dem Senden von `$L` gespeichert, und Zeichnen nur noch mit IDE.
  - Auswertung: `Fahrt` rechnet bei echten Aufnahmen die `$S`-Zeilen in Lenkbefehl, Servo und Zustand um, dazu `e` aus den Kamerawerten. Der Betrachter zeigt das. Kp/Kd stehen nicht in `$S` und werden dann nicht angezeigt.
  - Am PC getestet mit Ersatz-Modulen und gerenderten Papierstrecken-Bildern (200 Bilder): Ordner, Größen, CSV, Nachrichten, Pausen und Nachlauf stimmen. Ebenso getestet: IDE verbunden, keine Karte, jedes 2. Bild, Schreibfehler, leere Ordner. Nachgerechnet sind 132 von 146 Bildern gleich, der Rest weicht um wenige Promille ab (vorher gelernte Spurbreite). Regressionstest unverändert, Selbsttest ok.
  - Offen: Schreibgeschwindigkeit der echten Karte. Falls die Bildrate einbricht: `AUFNAHME_JEDES = 2`.
- **03.12.2026 (6):** Erste echte Aufnahme (`auto_001`, 2 s, LENKTEST auf der Papierstrecke, Kamera ohne USB).
  - Technisch läuft sie: ohne IDE ca. 45 Bilder/s, Schreiben meist 7–9 ms, ca. jedes 7. Bild ca. 40 ms.
  - Aber in **keinem** Bild wurde eine Linie gefunden (Qualität 1 %). Der K64 hielt den Servo deshalb auf 1350.
  - Die Bilddaten sind keine brauchbaren Graustufenbilder: Benachbarte Zeilen passen nicht zusammen (Korrelation 0,1–0,46 statt ca. 0,98), dazu ein Muster mit 3 Byte Periode und Bruchstücke eines Raumbilds.
  - Dylan: Das Auto reagierte lange gar nicht, dann bewegte es sich plötzlich „panisch“. Auf der anderen Streckenseite war es etwas besser, lenkte aber zu weit nach links. Das passt zu einem kaputten Live-Bild: Meist „keine Linie“, dann hält der K64 die Lenkung. Ab und zu kommt ein falscher gültiger Wert, und nach > 300 ms ohne Linie setzt der K64 den PD-Regler zurück, also springt die Lenkung auf Kp·e.
  - Verdacht: Stromversorgung der Kamera ohne USB (Spannungseinbrüche, z. B. beim Schreiben auf die Karte; Elko an VIN fehlt noch) oder der Start direkt beim Einschalten. Die erste Vermutung „alte Pi-Karte verliert Daten“ ist weniger wahrscheinlich, weil schon die Live-Erkennung versagt hat.
  - Nächste Tests: VIN messen; ohne Aufnahme (`AUFNAHME = 0`); Kamera an einer Powerbank statt am Auto.
- **03.12.2026 (7):** Video: Das Auto lenkt im LENKTEST deutlich zu weit nach links. Es reagiert also, die Erkennung lief in diesem Durchgang.
  - **Ursache `X_MITTE`:** Laut Messung vom 02.12. liegt die Fahrzeugmitte im Bild bei Spalte 143 (nah) bzw. 150 (fern), `main.py` nahm 160 an. Die Kamera hält die Spur deshalb immer für links.
  - Nachgerechnet mit dem Kameramodell: Ein Einbau ca. 4 cm rechts und 0,75° nach rechts gedreht erklärt die Messung. Steht das Auto mittig, gibt `X_MITTE = 160` die Werte −135/−142/−169, also e = −0,15 und ca. 9° links. Mit `X_MITTE = 150` ist e ≈ 0 (−27/−6/+18); 1 Pixel entspricht ca. 0,015 in e.
  - **`main.py`: `X_MITTE = 150`.** Die Simulation benutzt jetzt ihren eigenen Wert für die ideal eingebaute Kamera (`kamera_algo.SIM_X_MITTE = 160`, `sim_parameter()` in Simulation, Selbsttest und Papierstrecken-Prüfung). So gilt `X_MITTE` in `main.py` für das echte Auto. Regressionstest unverändert.
  - Noch zu tun: auf der Papierstrecke nachprüfen (Auto mittig und gerade, nah/mitte/fern um 0). Besser wäre, die Kamera etwas nach links zu drehen, dann `X_MITTE` neu einstellen.
- **03.12.2026 (8):** Mit `X_MITTE = 150` lenkt das Auto laut Dylan deutlich besser, aber noch etwas nach links; nächster Versuch 147–148. Es zuckt weiterhin öfter. Dylans Vermutung: Teile der unordentlichen Umgebung werden erkannt. Noch nicht geprüft; dafür das Live-Bild der IDE mit den eingezeichneten Kanten ansehen.
  - **Nach dem Einschalten war das Auto längere Zeit „tot“, und es wurde nichts aufgenommen.** Wahrscheinlich hielt die SD-Karte die Kamera auf: `os.statvfs` zählt bei FAT32 unter Umständen die ganze Zuordnungstabelle durch (Sekunden bei 16–32 GB). Oder Ordner und Dateien ließen sich auf der vermutlich beschädigten Karte erst nach Fehlversuchen anlegen. In der Zeit schickt die Kamera nichts.
  - Geändert: `AUFNAHME = 0` ist jetzt Standard, nur zur Fehlersuche einschalten (mit frisch formatierter oder neuer Karte). Kein `statvfs` mehr; die Anlegezeit wird ausgegeben. Aufgenommen wird jetzt in FAHREN (auch stehend) und LENKTEST, also immer, wenn die Kamera lenkt. Vorher nur in LENKTEST/Countdown/Fahrt; in FAHREN BEREIT kam deshalb keine Aufnahme zustande.
  - Am Ersatz getestet: aus, an, keine Karte, Schreibfehler. Regressionstest unverändert.
- **03.12.2026 (9):** Motortest: Die Räder drehen bei keiner Poti-Stellung, der Fahrtregler piept rhythmisch (ca. 2× pro Sekunde). Die Anleitung des Pulsar B ist eine für Flugmodelle: Dauerndes Piepen heißt dort „Gashebel nicht auf 0“, das Umkehrkabel dient nur zum Bremsen nach der Landung, einen Vor/Rück-Modus mit Neutral in der Mitte gibt es nicht. Zusammen mit dem Teamtest vom 02.12. (scharf mit 1000 µs, dreht ab +60–70 µs) ist die Betriebsart damit geklärt: **Flugregler, 1000 µs = aus.** Der „4D-Modus“ aus den Notizen vom 02.12. war vermutlich das Umkehrkabel. Unsere Firmware schickte 1500 µs, deshalb wurde der Regler nie scharf (sicher, aber ohne Antrieb).
  - Geändert: `ESC_NEUTRAL_US` 1000 (vorher 1500), Kommentare in `car_config.h`, Simulation (Fahrzeug: Nullpunkt 1000, kürzere Pulse = aus statt Bremse), ANLEITUNG_K64 (Abschnitt 1, 8, Fehlertabelle), README, CLAUDE.md.
  - PC-Tests 152/152. Regressionstest unverändert (das Gas wird relativ zum Nullpunkt gerechnet). DLL neu gebaut.
  - Weiter gilt: beim Flashen Fahrtregler ab. Ist er scharf und startet ein Programm mit 1500 µs, läuft der Motor mit halbem Gas.
- **03.12.2026 (10):** Screenshot der OpenMV IDE (Papierstrecke, `X_MITTE = 150`, 46,6 Bilder/s) Pixel für Pixel nachgebaut. `auswerten` liefert daraus genau die Werte der Kamera (nah −29, mitte −16, fern 26, Qualität 73).
  - Beide Papierkanten werden sauber gefunden. Die Spurmitte liegt unten bei x 147–148, oben bei 150–151. Das ergibt e ≈ −0,006, also nur ca. 0,4° nach links: praktisch geradeaus. Zeigen die Räder in dieser Lage sichtbar nach links, liegt es eher am Lenkspiel als an `X_MITTE`. **`X_MITTE` bleibt 150** (der Vorschlag 147–148 von (8) ist damit hinfällig).
  - In Zeile 198 ist die rechte Randlinie im Bild deutlich heller (Naht zwischen zwei Blättern?). Dort springt die rechte Kante roh auf den Boden (x 269). `auswerten` verwirft das richtig.
  - Über dem Papierende (ab Zeile ca. 110) findet der Scanner Kanten in der Umgebung (Tasche, Kiste, Türrahmen). Zwei davon (Zeilen 88 und 90) nimmt `auswerten` als halbe Zeilen an, weil die Toleranz der Stetigkeitsprüfung mit der Lücke wächst (4 + d). Hier ohne Folgen. Fährt das Auto aber auf das Papierende zu, können solche Zeilen ins Fenster von „fern“ rutschen → möglicher Grund für das Zucken auf der kurzen Papierstrecke. Für Tests: Papier bis zum oberen Bildrand legen oder nichts Kontrastreiches hinter das Papierende.
  - Im Stand sind die Werte ruhig (nah und fern konstant, mitte springt einmal um 9 ≈ 0,5 Pixel). Rauschen ist also nicht die Ursache des Zuckens.
  - Dylans Repo-Ordner steht noch auf fbd802b (Pull 20:36) mit den alten Servowerten. Gebaut wird also aus einer eigenen Kopie in MCUXpresso → Änderungen an `car_config.h` dort selbst eintragen.
- **04.12.2026 (1):** **Motortest bestanden** (neue Firmware mit 1000 µs, Räder in der Luft). Der Regler wird scharf, die Räder drehen „wie geplant“. Laut Log (RTT):
  - Bis P1 = 0,03 (Totzone) sendet die Firmware 1000 µs, danach sofort 1060 µs. Die Räder drehen schon bei 1060, also beim kleinsten Wert. Die echte Anlaufgrenze liegt also bei höchstens +60 µs (in der Luft). `ESC_FWD_START_US` bleibt 60. Auf dem Boden braucht es mehr; für die erste Fahrt P1 zügig auf ca. 0,15 (1073 µs), wegen des Anlaufschutzes des Reglers (schaltet ab, wenn der Motor 2 s nicht anläuft).
  - Poti zurück → der Wert fällt sofort (ohne Rampe), unter 0,03 auf 1000 → Motor aus. Hoch steigt er mit Rampe.
  - UART zur Kamera auch bei laufendem Motor fehlerfrei (ok = 5128, 0 Fehler, 0 Lücken), Kamera 46–47 Bilder/s, Board 7,3 V.
  - ANLEITUNG_K64 Abschnitt 8 klarer (wo `ESC …` im Log steht), Abschnitt 10 mit Startwert für den Boden.
- **04.12.2026 (2):** **Hintergrund-Problem in `main.py` behoben.** Nachgestellt mit dem Screenshot vom 03.12. als echtem Testbild (eingezeichnete Punkte entfernt; liefert genau die Kamerawerte) und Varianten, in denen das Papierende näher kommt:
  - Vorher: Ab ca. 20 Zeilen näher sprang „fern“ auf 252, dann auf −462 (e bis −0,15, das ist ein kräftiger Lenkruck), dazu falsche Kreuzungen. Ursache: Nach einer Lücke wuchs die Toleranz der Stetigkeitsprüfung mit dem Abstand (4 + d, bis über 100 Pixel), und eine einzelne Kante reichte für eine halbe Zeile. So wurden Türrahmen und Kisten zur Spur. Wahrscheinlich ein Hauptgrund für das Zucken auf der kurzen Papierstrecke.
  - Neu: Nach mindestens 2 verworfenen Zeilen (Neustart) geht es nur mit **beiden** Kanten weiter, je höchstens 4 + `NEUSTART_TOL` (8) Pixel neben der geraden Fortsetzung, Breite höchstens `NEUSTART_BREITE` (20 %) neben der erwarteten. Ergebnis: „fern“ bleibt ruhig (26 → 11 → −16, fällt dann auf „mitte“ zurück), keine falschen Kreuzungen.
  - Regressionstest: Oval und Kurs identisch. Acht fährt gleich (kein Spurverlassen, Abweichung gleich), meldet aber keine Kreuzungen mehr (vorher 41–44 Bilder; die kamen oft zufällig zustande, z. B. mit Kanten 87 Pixel neben der Fortsetzung). Ungültige Bilder auf der Acht 8–9 statt 5–7. Kamera-PC-Test (`pc_test/strecke_sim.py`, gerade Kreuzung 0,6 m voraus) unverändert, wird weiter erkannt. Selbsttest ok. Der K64 nutzt das Kreuzungs-Bit noch nicht.
  - Dylans Konzept (Konzeptpräsentation, Lenkregelung) besprochen: Messlinien, Verhältnis links/rechts ((r − l)/(r + l) = unser Versatz), l_n/r_n und Mehrfachmessung sind drin. Es fehlen Sicherheit pro Linie, Vergleich über die Zeit (genau mit Hall-Sensor und kalibrierter Kamera, vorerst Bild zu Bild) und Tempo nach Kurve und Sicherheit. Seine Idee vom 04.12.: Gewichte je nach Lage (Kurve/Gerade) dynamisch → als nächster Schritt nach der ersten Fahrt, siehe To-dos.
  - Poti 1 ist schon so skaliert, wie Dylan es vorschlug: 0 bis 0,03 = aus, danach 1060 µs (kleinster Wert) bis 1,0 = 1150 µs (`ESC_FWD_MAX_US`). Für feinere oder vorsichtigere Einstellung `ESC_FWD_MAX_US` kleiner machen.
- **04.12.2026 (3):** Video IMG_3647 (LENKTEST mit der neuen `main.py`, Bildschirm + Auto von oben). „Klappt noch nicht so gut wie gedacht.“ Befund:
  - Das Auto steht hinten auf dem Boden vor dem Papier und ist etwa 10° nach links verdreht. Die Kamera sieht die Spur nach rechts laufen (Mittelpunkte rechts der grauen Linie, alle drei Querstriche nach rechts). Der K64 lenkt stark rechts (Lenkwert 0,62–1,0, Servo 980–1122 µs). Für diese Lage ist das richtig; bei Kp 2,0 ist ab ca. 10° Verdrehung Vollausschlag normal.
  - Das Papier endet im Kamerabild bei Zeile ca. 127, also genau bei „fern“ (120). „fern“ kommt dann mal aus den letzten Papierzeilen, mal aus dem Ersatz von „mitte“; bei verdrehtem Auto liegen beide weit auseinander. Vermutlich deshalb schwankt der Lenkwert zwischen 0,39 und 1,0, obwohl nichts bewegt wird. Auf einer geschlossenen Strecke so nicht; für Papiertests das Auto ganz aufs Papier stellen (Hinterräder auf Reihe 1), gerade und mittig, alle 5 Reihen.
  - Im Terminal stehen rechts nur die K64-Zeilen (`$S,seq,Betriebsart,Zustand,Stopp,Lenkung,Servo,ESC,Spannung`), die Kamerawerte (`$L`) schneidet das Fenster ab.
  - Board-Spannung fällt beim Lenken im Stand kurz auf 6,8 V (sonst 7,29 V).
  - Poti 2 stand im Motortest auf 0,00 → im FAHREN wäre Kp nur 1,0. Für die erste Fahrt Poti 2 in die Mitte (Kp 2,0).
- **04.12.2026 (4):** **Erste Fahrt auf der echten Teststrecke** (Video IMG_3650): Das Auto fährt selbstständig, auf den Geraden ungefähr mittig. In den engen Linkskurven (Teile wie im Regelwerk: Mitte R ≈ 47 cm, innen ≈ 20 cm) schneidet es die Innenecke, die linken Räder fahren über die innere Linie. Dazu „zuckt“ es an manchen Stellen. (Startproblem vorher: DIP1 war aus; DIP1 = Motorfreigabe.)
  - Ursache Kurvenschneiden: zu viel Vorausschau für so enge Kurven. „fern“ liegt ca. 66 cm vor der Hinterachse, also weiter als der Kurvenradius. Mit 0,2 / 0,5 / 0,3 zielt das Auto auf Punkte hinter der Kurve und lenkt zu früh ein.
  - Simulation, Regelwerk-Strecke („beispiel“), 40 s, 2 Seeds: Kp 1,0 / 1,5 / 2,0 / 3,0 → größte Abweichung 123–129 / 107–112 / 124–132 (1× raus) / 145–153 mm. Gewichte 0,35 / 0,45 / 0,20 → 90–100 mm; **0,5 / 0,35 / 0,15 mit Kp 2,0 → 79–80 mm** (mit Kp 1,5: 96–99).
  - Geändert: `CTRL_W_NEAR/MID/FAR` = 0,5 / 0,35 / 0,15. Regressionstest: auf allen Strecken besser (mittlere Abweichung Oval 36–46 → 29–37, Kurs 45 → 26, Acht 34–39 → 28–35, Regelwerk 37–40 → 21–24 mm; größte Abweichung Regelwerk 124–126 → 70–78 mm), nirgends raus, Rundenzeiten bis ca. 5 % länger (keine Abkürzung mehr). PC-Tests 152/152, DLL neu gebaut.
  - Nebeneffekt gegen das Zucken: „fern“ zählt nur noch halb so viel (0,3 → 0,15). Springt „fern“ an Kurveneingängen, ruckt die Lenkung entsprechend weniger. Zuckt es weiter: eine Runde mit `AUFNAHME = 1` aufnehmen (frisch formatierte Karte), dann ist zu sehen, woher der Sprung kommt.
  - Dylan muss die drei Werte in seiner MCUXpresso-Kopie von `car_config.h` eintragen und neu flashen. Poti 2 in die Mitte (Kp 2,0).
- **04.12.2026 (5):** Vor der Vorstellung fuhr das Auto nicht los („erkennt die Strecke nicht“). Gearbeitet wurde an einem anderen Rechner mit dem `main`-Stand als ZIP (geprüft: aktuell und stimmig). Checkliste gegeben: SD-Karte aus der Kamera (mit Karte startet die Kamera `main.py` von der Karte), Kamera-LED grün/rot/aus, LED2 am K64, Kamera-Mast, Startreihenfolge. `main_vorher.py` (Stand vor dem Neustart-Filter) als Notlösung auf den Laptop gelegt.
  - Rückmeldung anderer Gruppen und von Dylan: Kamera weiter nach unten schauen lassen, damit die Umgebung weniger stört. Ohne Umbau umgesetzt: **`Y_ENDE` 70 → 100**. Die Kamera wertet nur noch bis ca. 1 m voraus aus. Regressionstest: Oval größte Abweichung 97–116 → 30–31 mm, mittlere 29–37 → 11–14 mm, Messfehler „mitte“ (95 %) ca. 1220 → 250–270 (vorher sah die Kamera auf dem Oval über die Kurve hinweg die andere Seite der Strecke); Kurs etwas besser; Acht und Regelwerk-Strecke gleich. Selbsttest, Kamera-PC-Test (Kreuzung 0,6 m wird weiter erkannt) und Hintergrund-Test ok.
  - Mechanisch neigen geht auch, dann aber `X_MITTE` neu prüfen (LENKTEST, Auto mittig: Lenkwert ≈ 0), und in der untersten Zeile müssen beide Randlinien im Bild bleiben. Nicht beides auf einmal ändern.
- **04.12.2026 (6):** Teststrecke: Das Auto blieb in Kurven stehen. Screenshot im Stopp-Punkt: Die Kamera sah in der Kurve fast nur Halle, Wand und spiegelnden Boden, nur ein Stück der äußeren Linie (Qualität 2–3 %, nah = mitte = fern = 418, kurz danach „keine Linie“ → Not-Stopp). → **Kamera deutlich steiler nach unten geneigt** (Dylan, mit Rückmeldung anderer Gruppen). Jetzt ist das eigene Auto unten im Bild (Stoßstange ab Zeile ~171, Vorderräder Zeile ~187–210, Spalte ~105–200), daneben die Randlinien.
  - `main.py` auf die neue Neigung eingestellt (aus dem Screenshot 12:08, Auto vor einer Haarnadelkurve): `X_MITTE` 148 (Mitte von Stoßstange und Vorderrädern), `Y_ENDE` 36, `Y_NAH/MITTE/FERN` 158/110/56 (etwa dieselben Abstände wie vorher, gleiche Spurbreite im Bild), `ZIEL_BIS` 110.
  - **Auto-Ausschnitt:** ab Zeile `AUTO_OBEN` 165 zwischen Spalte `AUTO_L` 95 und `AUTO_R` 212 sucht die Zeilensuche keine Kanten (großzügig wegen Rädern und Kabeln, Dylans Wunsch). Links und rechts davon schon, so werden die Linien neben dem Auto mit genutzt. Umsetzung: Die Suche nach links beginnt höchstens bei `AUTO_L`, nach rechts frühestens bei `AUTO_R` (Python- und Viper-Version gleich; ein Zahlenwert `maske_wert()` als 10. Argument). Start-/Ziellinie: Zeilen mit Auto werden übersprungen. Die IDE zeigt den Ausschnitt als graues Rechteck.
  - Test mit dem echten Bild (Punkte entfernt): ohne Ausschnitt ungültig (Qualität 1 %, wie auf der Kamera), mit Ausschnitt gültig, **Qualität 79 %**, rechte Linie bis Zeile 228 neben dem Auto, Werte 122/169/279 (Auto ca. 3 cm links der Spurmitte).
  - Die Simulation hat noch die alte Kamera und nimmt dafür `SIM_KAMERA` in `nxpsim/kamera_algo.py` (alte Zeilen, `Y_ENDE` 100, ohne Ausschnitt). Regressionstest damit identisch zum Stand davor, Selbsttest und Kamera-PC-Test ok. Kameramodell der Simulation neu vermessen, sobald Höhe, Winkel und Maßband-Bild da sind.
  - Kp und Gewichte im K64 sind noch für die alte Kamera abgestimmt. Erst langsam fahren. `X_MITTE` prüfen: Auto mittig und gerade auf eine Gerade, LENKTEST → Lenkwert ≈ 0.
- **04.12.2026 (7):** Mit der neuen Neigung fährt das Auto, mit Poti 2 höher (mehr Kp) „fast einwandfrei“ ganze Runden um die Haarnadel-Schleife. Es blieb aber manchmal in der Kurve stehen und zuckt beim Einfahren in die Kurve (Video 12:49).
  - Zwei Screenshots aus Kurven nachgerechnet: Die innere Linie ist aus dem Bild, die äußere läuft schräg durchs Bild. Bild 1: Die äußere Linie liegt neben dem Auto im Ausschnitt → Lücke → Neustart-Regel verlangt beide Linien → nichts mehr angenommen → „nah“ fehlt → ungültig → Stopp. Bild 2: gültig, aber nur knapp (nah aus 12 halben Zeilen, mitte = fern = nah kopiert).
  - **Neu in `main.py` („Kette“):** Läuft eine einzelne Linie Zeile für Zeile weiter, gibt sie bis zur Zeile `Y_MITTE` die Mitte vor: halbe Spurbreite einer Geraden (gelernt, sonst `BREITE_UNTEN`/`BREITE_STEIG` aus dem Bild vom 04.12.), **quer zur Linie gemessen** (Dylans Idee: Richtung der Linie aus den Punkten darunter; Faktor √(1+s²)/√(1+0,45²), höchstens 2,5). Eine Lücke durch den Auto-Ausschnitt gilt nicht als Neustart und nicht als Kreuzung. „gültig“ auch ohne 2 gute Zeilen, wenn mind. `KETTE_MIN` (10) Ketten-Zeilen da sind.
  - Ergebnis: Kurven-Bild 1 vorher ungültig, jetzt gültig (nah −732, mitte/fern −2000 → voll links); Bild 2 nah −427..−504, mitte/fern −2000 statt alle −491. Gerade unverändert. Simulation (alte Kamera, `KETTE` aus): Regressionstest identisch. Mit Kette an verschlechterte sich die Simulation mit der alten, weit vorausschauenden Kamera (Oval: Messfehler „mitte“ 95 % ca. 270 → 600), deshalb dort aus; neu bewerten, sobald das Kameramodell die neue Neigung hat.
  - Zucken beim Einfahren: vermutlich Sprünge von „mitte“/„fern“, wenn sie von gemessen auf „von nah kopiert“ umschalten (D-Anteil macht daraus einen Ruck). Mit der Kette bleibt „mitte“ an der äußeren Linie und springt seltener. Noch offen: den von Dylan eingestellten Kp-Wert in `car_config.h` übernehmen.
- **04.12.2026 (8):** Mit der Kette „läuft deutlich besser, nimmt die Kurven enger“. Es zuckt noch beim Einfahren in die Kurve (keine Probleme, sieht nur nicht schön aus).
  - **Sprungbegrenzung** in `verarbeite()`: nah/mitte/fern ändern sich pro Bild höchstens um `SPRUNG_MAX` = 200 ‰ (nach ungültigen Bildern neu). Aus einem Sprung (z. B. „mitte“ wechselt beim Einfahren von gemessen auf die Kette) wird eine Rampe von wenigen Bildern statt eines Rucks über den D-Anteil. Simulation (gilt für jede Kamera): 150 / 200 / 300 ‰ → Kurs bei Gas 0,45 größte Abweichung 111 → 60 / 71 / 109 mm, Regelwerk-Strecke 71 → 62 / 66 / 71 mm, sonst gleich. Gewählt 200 (bei 47 Bildern/s ist die Rampe zeitlich kürzer als in der Simulation mit 30).
  - **Aufnahme als einzelne JPG-Bilder** (Vorschlag einer anderen Gruppe): `AUFNAHME_JPG = 1`, `AUFNAHME_JEDES = 2`, Qualität 90, `b00000.jpg` … + `bilder.csv` + `meta.json`. `nxpsim/aufzeichnung.py` liest die JPGs, wenn keine `bilder.u8` da ist. Am PC mit Ersatz-Modulen getestet (200 Bilder → 99 JPGs, wieder einlesbar; Rohformat geht weiter). Hinweis in ANLEITUNG_K64: Mit SD-Karte startet die Kamera `main.py` von der Karte. Weil das Terminal heute immer `K64: -` zeigte (Kamera bekommt keinen K64-Status), für Aufnahmen `AUFNAHME = 2`.
  - Offen: Leitung K64 → Kamera prüfen (`K64: -`), Kp-Wert von der Teststrecke in `car_config.h` übernehmen.
- **04.12.2026 (9):** Dylan (13:37): Mit der neusten `main.py` (Sprungbegrenzung + JPG-Aufnahme) keine Aufnahmen, das Auto reagierte nach dem Einschalten wieder ca. 30 s gar nicht und fuhr mehrfach von der Strecke. Wunsch: Die Lenkung nur ansteuern, wenn gefahren wird oder im LENKTEST (sonst zappelt sie beim Hochheben).
  - **Firmware (`car_logic.c`):** In FAHREN folgt der Servo der Kamera nur noch in `RUN_DRIVING`, sonst Mitte (Startphase, BEREIT, Countdown, nach einem Stopp). LENKTEST unverändert. PC-Tests 155/155 (neu: Mitte im Stand und im Countdown, Lenken beim Fahren). Regressionstest praktisch gleich (kleine Unterschiede durch den geraden Start). DLL neu. Dylan bekam die Zeilen und die fertige Datei `C:\Users\dylan\Auto\car_logic.c` für sein MCUXpresso-Projekt.
  - **Video 13:48:** Das Auto fuhr neben der Strecke auf dem grauen Boden weiter, an der Wand entlang und in den Flur, ohne anzuhalten. Ursache: Die Kette (seit 42f774b) baut aus einer einzelnen Linie eine Mitte, egal von welcher Seite die Linie gesehen wird. Neben der Strecke ist das die Randlinie von außen (Boden | Linie | weiße Spur) oder eine Kante an der Wand → „gültig“ → kein Not-Stopp. Die Sprungbegrenzung machte das Einlenken träger (Verdacht für das Abkommen).
  - **`main.py`:** `SPRUNG_MAX = 0`. Neu **`AUSSEN_PRUEFEN`**: An jeder 3. angenommenen Zeile wird an jeder Kante die Helligkeit innen (4 Pixel Richtung Mitte) mit der hinter der schwarzen Linie verglichen (`seite()`). Auf der Spur ist innen heller (weiße Spur gegen Boden), neben der Spur hinter der Linie. Mehr „außen“ als „innen“ (mind. `AUSSEN_MIN` = 3) → ungültig. Neu **`KETTE_MAX_BILDER` = 100**: Nach so vielen Bildern in Folge nur mit Kette (weniger als 2 gute Zeilen) ungültig, bis wieder ein Bild mit beiden Linien kommt (Notbremse). Das Terminal zeigt `innen/aussen`.
  - Messung in den echten Bildern: Spur 180–210, Boden 100–145, Linie 10–70. Die drei echten Bilder (Gerade, 2 Kurven) bleiben gültig mit gleichen Werten, „außen“ 0 (innen 57/22/24). 40 künstliche Bilder mit der Geometrie der neuen Neigung: Auto parallel neben der Spur (links/rechts, 0,1–0,8 Spurbreiten daneben), in Kurven, neben einer Wand → alle ungültig, vorher alle gültig. Ausnahme: Läuft die Spur quer vor dem Auto, sieht die Kamera sie von innen und darf zurück auf die Spur. Simulation (alte Kamera, ohne Kette) identisch, Selbsttest und Kamera-PC-Test ok, Lauf mit Ersatz-Modulen ok.
  - Ausgeliefert 14:00: `main.py` und `main_aufnahme.py` (dieselbe mit `AUFNAHME = 2`) auf Dylans Laptop. Test auf der Strecke: Auto neben die Strecke → Kamera-LED rot, `innen/aussen` z. B. 0/12.
  - **Aufnahme weiter offen.** Aus dem OpenMV-Forum: Manche Karten sind beim Einschalten nach ca. 1 s noch nicht bereit. Dann startet die Kamera aus dem internen Speicher und nimmt nichts auf. Wird der Strom beim Schreiben abgeschaltet, kann das Dateisystem kaputtgehen. Mit verbundener IDE nimmt `main.py` absichtlich nicht auf. Nächste Schritte: Inhalt der Karte ansehen, andere Karte frisch formatieren, Test ohne USB.
- **04.12.2026 (10):** Video bei höherem Tempo (14:00): mehrere Runden um die Haarnadel-Schleife ohne Abflug, aber die Lenkung schwankt deutlich stärker, „als wolle er geradeaus fahren und nur lenken, wenn nötig“. Dylans Frage: die „smoothe Lenkung“ aus seinem Testprogramm `Antrieb.c` übernehmen?
  - `Antrieb.c` (Servo-/ESC-Test): `Steer_GlideTo()` fährt den Servo in Schritten von 2 µs alle 25 ms (80 µs/s), die ersten 10 Schritte 1 µs. Von der Mitte bis voll eingeschlagen (ca. 385 µs) dauert das ca. 5 s. Gedacht für den Pendeltest, nicht zum Regeln.
  - **Simulation** (alte Kamera, Oval/Kurs/Regelwerk-Strecke, 30 s, Gas 0,35 und 0,5): Kp 2 → mittlere Abweichung 18–20 mm, max. ~100 mm, nie raus. Kp 3 → 27–30 / ~90 mm. Kp 3 + Tiefpass 60 ms → bei Gas 0,5 schlechter (max. 143 mm, Schwanken 19 statt 13 mm). Tiefpass 150 ms → 2–3× raus, max. 215–228 mm. Gleiten 300 µs/s → 5× raus, bis 1264 mm daneben. Gleiten 80 µs/s (wie `Antrieb.c`) → auf jeder Strecke raus. Mehr Kd (0,16) → kaum Unterschied. **Ergebnis: Glätten verzögert die Lenkung und macht das Schwanken bei mehr Tempo schlimmer, nicht besser.**
  - **Video 14:08 (`main_aufnahme.py` mit IDE, Auto steht in der Haarnadel):** nah und fern „flackern“. Laut Terminal wechselt die Auswertung desselben Bildes zwischen zwei Deutungen: A = nah +89…96, mitte 115–138, fern −264…−318, Qualität 68 %, innen/außen 42/0. B = nah −58…−76, mitte = fern 101–155 (fern fehlt), Qualität 1 %, innen/außen 18/0. Die Außen-Prüfung ist nicht beteiligt (außen 0). Mit der IDE nimmt die Kamera nicht auf, also liegt es an der Linienerkennung selbst (wohl schon seit der steilen Neigung, auch in `main_kette.py`). Vermutlich der Grund für das Zucken und einen Teil des Schwankens. Ein Rückkoppeln über den Startpunkt fürs nächste Bild ist es nicht (mit den drei echten Bildern stabil). Verdacht: eine Kette von Entscheidungen in `auswerten`, die am Bildrand von Rauschen abhängt (z. B. `l_weg`/`r_weg`: Eine Kante, die unten kurz gefunden wurde und dann fehlt, wird danach für das ganze Bild verworfen). Zum Nachbauen braucht es Screenshots der IDE von dieser Stelle.
- **04.12.2026 (11):** Dylan (14:19): Nach dem Umstellen auf FAHREN dauert es „eine Heidenewigkeit“, bis das Auto gestartet werden kann. Die Firmware wartet dabei nicht (nur 3 s nach dem Einschalten). SW1 wird nur abgelehnt bei DIP1 aus, ohne Kamera-Nachrichten (LED2 aus) oder ohne gültige Linie (LED2 blinkt). Verdacht: `main_aufnahme.py` ohne USB, die alte Aufnahme schrieb ab dem ersten Bild auf die Karte und hielt die Kamera auf (wie die „30 s tot“). Rückfrage an Dylan: LED2-Zustand, welche Datei.
  - **Aufnahme umgebaut (nur aktiv bei `AUFNAHME` ≠ 0):** Beginn frühestens 2 s nach dem Start (`AUFNAHME_START_MS`). Abschalten, wenn das Speichern eines Bildes länger als 120 ms dauert (`AUFNAHME_STAU_MS`). Fehlt `/sdcard`, wird die Karte einmal selbst eingehängt (`sd_bereit()`, Forum: Karte beim Einschalten nicht bereit). Neue Art `AUFNAHME = 3`: nur solange die Linie gültig ist, plus 2 s (Auto hochheben → Pause → gefahrlos ausschalten, ohne K64-Status). `kamera_log.txt` auf der Karte (`sd_log()`): Start mit Firmware, Startordner (`/sdcard` oder `/flash`) und Karte, Anlegezeit, Laufen/Pause, alle 10 s Bilder, Bildrate, längstes und mittleres Speichern, Grund fürs Abschalten. Am PC mit Ersatz-Modulen geprüft: aus, Art 2, Art 3, langsame Karte (200 ms → abgeschaltet, Log-Eintrag), keine Karte. `main_aufnahme.py` jetzt mit `AUFNAHME = 3`. Ausgeliefert 14:25.
- **04.12.2026 (12): Flackern behoben (`KANTE_FEST`).** Die Stelle aus dem Video 14:08 künstlich nachgebaut (Insel links mit fast waagrechtem unterem Ende, Außenrand rechts, Auto unten): Das Nachbild ergab immer Zustand B (nah ≈ +45, mitte = fern ≈ 135, Qualität 1 %). Zeile für Zeile: In Zeile 168 wird das waagrechte Inselende als linke Kante gefunden (x = 34, zusammen mit dem Außenrand eine „gute“ Zeile). In Zeile 166 fehlt die Kante (`l_weg`). Ab Zeile 164 liegt die echte Inselkante bei x = 50…98. Sie passt nicht zur Fortsetzung von x = 34 und wird wegen `l_weg` für den Rest des Bildes verworfen. Übrig bleibt nur der Außenrand (Kette bis Zeile 104, darüber nichts → fern fehlt). Ob das Inselende gefunden wird, entscheidet das Rauschen → Flackern zwischen A und B.
  - **Neu:** Eine Kante gilt erst nach `KANTE_FEST` = 3 angenommenen Zeilen als bekannt (`l_n`/`r_n`). Davor wird sie bei einer unpassenden Fortsetzung durch die neue Kante ersetzt. Geht sie verloren, wird sie vergessen statt `l_weg` zu setzen. Bekannte Kanten werden wie bisher geschützt (enge Kurven).
  - Nachbild: 300 von 300 Fällen (Rauschen 3 und 6, Lichtflackern, Inselende ±3 Zeilen) jetzt Zustand A (Qualität ~69 %, fern −69). Echte Bilder (Gerade, 2 Kurven) unverändert, die 40 künstlichen Neben-der-Strecke-Bilder unverändert. Regressionstest: Oval und Kurs identisch, Acht weniger ungültige Bilder (7→1, 9→2) und etwas kleinere Fehler bei „fern“, Regelwerk-Strecke praktisch gleich. Selbsttest, Kamera-PC-Test, Lauf mit Ersatz-Modulen ok. Ausgeliefert 14:30 (`main.py`, `main_aufnahme.py`).
- **04.12.2026 (13):** Dylan: Vom Einschalten bis die rote LED (vermutlich LED2 am K64) leuchtet, vergehen fast 50 s. `main.py` selbst braucht beim Start nur 2–3 s. Verdacht: Die Kamera-Firmware bindet beim Einschalten die SD-Karte ein, und das dauert mit dieser Karte so lange (passt zu „30 s tot“ und „keine Aufnahmen“). Rückfrage: Test ohne Karte, welche LED, USB dran?
- **04.12.2026 (14):** Dylan: Ohne SD-Karte leuchtet LED2 deutlich schneller (dabei lief allerdings nicht `main_aufnahme.py`). → **Die Karte ist sehr wahrscheinlich die Ursache** der langen Startzeit und der fehlenden Aufnahmen; Dylan besorgt eine neue Karte. LED-Farben am K64: LED1 gelb, LED2 rot, LED3 blau, LED4 orange (in ANLEITUNG_K64 eingetragen). `K64: -` im Kamera-Terminal kam daher, dass bei den IDE-Tests nur die Kamera am USB hing und das Board aus war, also kein Hinweis auf eine fehlende Leitung. Kp: Dylan will noch weiter mit Poti 2 testen, bevor ein Wert in `car_config.h` kommt.
- **04.12.2026 (15), abends:** Dylan (18:43): Es flackert immer noch (mit der Version von 14:30). Idee: die Lenkung glätten. Wie oft wird gelenkt, wird der Ist-Lenkwinkel beachtet? Soll-Ist-Vergleich und Stück für Stück annähern, jeder Schritt begrenzt. (18:55): Mit mehr D-Anteil könnte es besser aussehen, wie stellt man den ein?
  - **Wie oft:** Kamera ca. 46 Werte/s. Der K64 rechnet bei jedem neuen Kamera-Wert den PD-Regler neu. Die Hauptschleife gibt alle 10 ms den letzten Wert aus, der Servo bekommt alle 20 ms (50 Hz) einen Puls. Den Ist-Winkel kennt der K64 nicht: Der Servo hat keine Rückleitung, er regelt seinen Winkel intern selbst (eigener Soll-Ist-Kreis mit Poti, ca. 0,1 s von gerade bis voll).
  - **Simulation Glättung** (Kp 3, Oval/Kurs/Regelwerk, Gas 0,35/0,5, ohne und mit 30 % Flackern wie Dylans Zustand B; Ruck = mittlere Änderung des Servo-Pulses je 20 ms, R99 = größte 1 %): ohne Glättung mit Flackern Ruck 34, R99 280–310 µs. Begrenzung 3000 µs/s (≈ 0,13 s gerade→voll): Ruck 23, R99 60, Spurfehler gleich, nie raus. 2000 µs/s (0,19 s): ohne Flackern gut, mit Flackern bei Gas 0,5 1× raus. 1500 µs/s (0,26 s) und langsamer: mehrfach raus. Median über 3 Bilder: wenig Wirkung. Dieselbe Rechnung mit der Firmware-Glättung (0,125 s): R99 366 → 62, Spurfehler gleich. 0,25 s: 4× raus.
  - **Simulation Kd** (Kp 3, Gas 0,5): Pendeln kaum anders (12,5–14 mm für Kd 0 … 0,32). Ruck wächst mit Kd, mit Flackern stark (Ruck 24 / 34 / 45 / 71 für Kd 0 / 0,08 / 0,16 / 0,32, bei 0,32 auch größerer Spurfehler). Mit Glättung 0,125 s bleibt der Ruck bei allen Kd klein (R99 62).
  - **Firmware:** Neu `LENK_GLAETT_S` (Zeit gerade→voll, 0 = aus, Standard 0): In FAHREN und LENKTEST nähert sich der Servo-Puls dem Sollwert mit begrenzten Schritten (`car_logic.c`, `servo_f`). SERVO-KAL und MOTORTEST ohne Glättung. Poti 2 wirkt jetzt auch in LENKTEST. **DIP4 an: Poti 2 = Kd, Kp bleibt** auf dem zuletzt mit DIP4 aus eingestellten Wert (vorher fiel Kp auf `CTRL_KP` zurück). Kd bleibt mit DIP4 aus ebenso erhalten (`kp_poti`/`kd_poti`). `CTRL_POT2_DIP4 = 2`: Poti 2 stellt mit DIP4 an die Glättung ein (0 … `LENK_GLAETT_MAX_S` = 0,25 s). Log zeigt `Glaett=`. PC-Tests 179/179 (auch mit `CTRL_POT2_DIP4 = 2` und `LENK_GLAETT_S = 0.12` geprüft). Simulation: `SimEinstellungen.glaett_s`, `K64.set_glaett()`, Bibliothek mit `sim_set_glaett`. Regressionstest identisch, DLL neu.
  - Das Flackern selbst ist nicht gelöst: Der Nachbau aus dem Video hat nur eine Ursache getroffen. Es braucht Bilder von der echten Stelle (Screenshots oder Aufnahme mit der neuen Karte).
