# NXP Cup – Projektnotizen (Gedächtnis für Claude & Team)

> Claude liest diese Datei zu Beginn jeder Sitzung und hält sie aktuell.
> Ordner: `C:\Users\dylan\Dropbox\Studium\Auto` · GitHub: https://github.com/LinkPlayer/autonomes-fahren · Stand: 29.11.2026 (5. Sitzung)

## 0. Ordnerstruktur

Das GitHub-Repo hat dieselbe Struktur wie der Dropbox-Ordner, nur ohne `Rapid3r-Kamera-Kalibrierung` (Fremdcode) und ohne Rohbilder. Dazu kommen `README.md`, `CLAUDE.md`, `.gitignore`, `.gitattributes`.

| Ordner / Datei | Inhalt |
|---|---|
| `PROJEKT_NOTIZEN.md` | diese Datei (Gedächtnis) |
| `Rapid3r-Kamera-Kalibrierung\` | Kalibrierwerkzeug der anderen Gruppe – **nicht verändern** (nur `out\`, `aufnahmen\`, `selbsttest\` entstehen darin beim Benutzen) |
| `Kamera\Kalibrierung\` | unsere Anleitung (Windows), Analyse, Selbsttest-Skript, Umbenenn-Skript, später `Ergebnisse\` |
| `Kamera\Alter_Code_Analyse.md` | Analyse des Codes der alten Gruppen (Rapid-Cars) + Plan für unseren Kamera-Code |
| `Kamera\OpenMV\` | Skripte für die Kamera: `viper_test.py`, `uart_test.py`, `main.py` (Linienerkennung v0), `pc_test\` |
| `Kamera\Schnittstelle_Kamera_K64.md` | Protokoll Kamera ↔ K64 (`$L` / `$S`), Verkabelung |
| `K64\` | `ANLEITUNG_K64.md` (installieren, flashen, kalibrieren, fahren) + `Firmware\source` (Code) + `Firmware\test` (PC-Tests) |
| `CAD\` | Vierkant-Makro, Toleranzringe, Schnittbild |
| `Simulation\` | Regler-Simulation (P/PD/PID) |

## 1. Rahmen

- **Wettbewerb:** NXP Cup EMEA, Rennen 2027. Registrierung 01.10.2026 – 31.01.2027 (Anmeldung im Blick behalten). Regelwerk 2026/27 noch lesen (bisher nur 2024/25).
- **Dylan:** Lenkung (Servo + Regler), Simulation/Analyse-Tool, jetzt auch **Kamera-Programmierung** (zeitkritisch, viel Hilfe von Claude gewünscht).
- **Meilenstein:** Freitag nach dem 29.11.2026 → „eine 0 fahren“ = Strecke erkennen und eine Runde abfahren.

## 2. Hardware (Teileliste „Modell HSD-2024“, Stand 07.10.2026)

| Bereich | Teil | Notizen |
|---|---|---|
| Chassis | Carten M210R (NBA101), 1:10 M-Chassis 4WD | laut `footprint.json`: Radstand 210 mm, Spur vorn 145 / hinten 141 mm (Radmitte), Rad 53 × 25 mm |
| Lenkservo | AGF-RC B45BHL V2, digital, 0,065 s/60°, 18 kg | 4,8–8,4 V; vermutlich Mitte 1520 µs, bis 333 Hz (Datenblatt prüfen) → mit 50 Hz starten |
| Antrieb | Pichler Boost 18S + Pulsar B-30 ESC | **B-30 = Auto-Regler mit Vor/Rück → Stillstand ≈ 1500 µs** (nicht 1000). Rote ESC-Ader nicht an J8 Pin 2 |
| Akku | LiPo 3S 3000 mAh, XT60 | |
| Hauptboard | RDDRONE-CUPK64 (K64F, Cortex-M4) | Programmieren nur mit J-Link EDU mini an J13 (USB kann nicht flashen). **J7/J8 Pin 2 = Akkuspannung (über 1 Ω)** → Servo nicht direkt bei 3S! Schaltplan: gitbook-nxpcup (hardware-reference) |
| Kamera | OpenMV Cam RT1062 (NXP, regelkonform) + Ultra-Weitwinkel M12, 1,7 mm | Sichtfeld laut Quellen 100–180°, mit OV5640 grob 120° × 90° → Kalibrierung misst es |
| Kameramast | Carbon-Vierkantrohr 8×8 / 7×7 | gemessen 8,02 / 6,92 mm, Länge 329 mm |
| Sensorik | 2× Hall SS443R, VL53L1X ToF, IMU SEN0142, PIM453 | Hall → Geschwindigkeit; ToF → Stopp vor Hindernis |
| Bedienung | Potis, DIP, I2C-Display, NeoPixel, HC-06 | Potis → Reglerwerte an der Strecke; HC-06 nur beim Testen |
| Sonstiges | 2× DFR0379, ruthex M3, Not-Aus | Servo braucht eigene starke Versorgung |

## 3. Regeln (Stand 2024/25 – für 2026/27 prüfen!)

- Strecke 55 cm, mattweiß, je 2 cm schwarze Randlinie; Kreuzungen 45°/90°.
- Stopp-Hindernis: Würfel 20 cm, innerhalb 10 cm davor halten.
- „Lap of honor“ (2026): nach schneller Runde langsam weiter, vor Hindernis einparken.
- MCU NXP. Ersatzkamera: NXP-Prozessor oder ohne Prozessor (SPI). Kein Funk im Rennen.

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

## 6b. K64-Firmware v0.1 (29.11.)

- Basis: HE-ARC-Treiber (Takt 100 MHz, Pins, ADC, DIP, LEDs) + eigene Module in `Car\`. Alle Einstellwerte in `Car\car_config.h`.
- Betriebsarten über DIP2/3: FAHREN, SERVO-KAL, LENKTEST, MOTORTEST. DIP1 = Motorfreigabe, DIP4 = Kp/Kd-Wahl bzw. Schwenk-Test. SW1 Start/Stopp, SW2 Stopp. Poti 1 = Gas, Poti 2 = Kp/Kd-Faktor 0,5–2.
- Sicherheit: 3 s Neutral nach Start, Not-Stopp (Taster, DIP1, Kamera-Timeout, Linie weg, Moduswechsel), Gas-Rampe, harte Grenzen, Watchdog 200 ms.
- Log: SEGGER RTT → „J-Link RTT Viewer“ (kein printf!).
- Geprüft: ARM-Build (clang, 14 KB), 117 PC-Tests, Kreuztest Python↔C, Regelkreis-Simulation (Oval R 0,5–0,8 m, 1–2 m/s: max. 6 cm Abweichung). **Noch nie auf echter Hardware gelaufen.**
- Startwerte: Servo 1520/1220/1820 µs (kalibrieren!), ESC Neutral 1500, Start +60, Max +150 µs, Kp 1,2, Kd 0,08 s.
- Kamera v0 (`Kamera\OpenMV\main.py`): Zeilensuche von unten (viper, sonst Python), Zeilen 210/160/120 ≈ 25/42/66 cm vor der Hinterachse; mit künstlichen Fisheye-Bildern getestet (`pc_test\strecke_sim.py`). Kreuzungs-Flag nur Versuch.

## 7. Simulation / Analyse-Tool – Plan

- **Vorbild (andere Gruppe):**
  - Videos nachträglich ansehen: Rohbild, Schwarz-Weiß, Vogelperspektive, Sobel.
  - Die **berechnete Mittellinie** wird eingeblendet.
1. **Wiedergabe-Tool (Python + OpenCV):**
   - Rohbild | Binär | Sobel | Vogelperspektive nebeneinander, mit Schiebereglern.
   - Mittellinie und Versatz eingeblendet.
   - Vogelperspektive direkt aus `lens.json` + `pose.json`.
2. **Fahrsimulation:**
   - Einspurmodell (L = 0,21 m), Strecke aus Regelwerk-Elementen.
   - Virtuelle Kamera mit echter Linse und Einbaulage, dazu Latenz und Servo-Trägheit.
   - Derselbe Regler-Code wie auf dem Auto.
- Prototyp: `Simulation\sim_pid.py`. Benötigt: echte Aufnahmen der OpenMV auf der Strecke.

## 8. Offene Fragen / To-dos

- [x] GitHub-Link der alten Gruppe (Rapid-Cars) → Code analysiert
- [x] Selbsttest der Kalibrierung auf Dylans PC → PASS
- [ ] `Kamera\OpenMV\viper_test.py` auf der Kamera laufen lassen (zeigt auch die Firmware-Version) → Ausgabe an Claude
- [x] Kamera ↔ K64: UART, K64 regelt (entschieden 29.11.)
- [x] Versionsverwaltung: GitHub-Repo `LinkPlayer/autonomes-fahren` (29.11.), Claude hat Schreibzugriff. Repo ist öffentlich → ggf. auf privat stellen. GitLab der Uni später ggf. spiegeln.
- [ ] Repo bei allen klonen (außerhalb der Dropbox, z. B. GitHub Desktop); nach dem Anlegen das komplette MCUXpresso-Projekt ins Repo (`K64/`) übernehmen
- [ ] Stufe 1 Linse (Monitor) – Objektiv vorher scharf stellen und fixieren
- [ ] Vierkant-Umbau: Toleranzringe drucken → Makro → Halter drucken → montieren
- [ ] Stufe 2 Einbaulage auf der Matte (nach dem Umbau)
- [ ] Renn-Auflösung festlegen (QVGA/QQVGA) und Linse dafür prüfen (Pose-Fit mit Bildern in dieser Auflösung)
- [ ] **Spannung J7 Pin 1–2 messen**; Servo-Plus ggf. vom ESC-BEC / eigenem BEC
- [ ] MCUXpresso IDE + K64-SDK + J-Link Software installieren, J-Link-Test (ANLEITUNG_K64 Abschn. 2–3)
- [ ] Projekt anlegen, flashen, RTT-Log sehen (Abschn. 4–6)
- [ ] Servo kalibrieren (SERVO-KAL), ESC einrichten (MOTORTEST, Räder in der Luft)
- [ ] Kamera: `uart_test.py` (Verbindung), dann `main.py`, `X_MITTE` einstellen, Bildrate prüfen
- [ ] Erste Fahrt „0“ (FAHREN), Kp/Kd mit Poti 2 einstellen und in `car_config.h` übernehmen
- [ ] Wie ist die Kamera versorgt (5 V)? BEC-Spannung des Pulsar B-30 (Anleitung)?
- [ ] Später: Würfel mit Ultraschall (laut Dylan) oder VL53L1X-ToF (laut Teileliste)? HC-06 als Funk-Log beim Testen, I2C-Display für Reglerwerte an der Strecke
- [ ] Was ist am oberen Halter schlecht?
- [ ] Regelwerk 2026/27 lesen

## 9. Dateien

| Datei | Inhalt |
|---|---|
| `CAD\Vierkant_Umbau.FCMacro` | FreeCAD-Makro Umbau beider Halter |
| `CAD\Toleranztest_Vierkant_8mm.stl` | 5 Testringe |
| `CAD\Schnittbild_Vierkant_Aufnahme.png` | Schnitt durch die neuen Aufnahmen |
| `Simulation\sim_pid.py` | Mini-Simulation P/PD/PID |
| `Kamera\Kalibrierung\ANLEITUNG_WINDOWS.md` | Kalibrierung Schritt für Schritt |
| `Kamera\Kalibrierung\ANALYSE.md` | Prüfung des Werkzeugs, Testergebnisse, Befunde |
| `Kamera\Kalibrierung\selbsttest_bilder.py` | künstliche Testbilder mit bekannter Wahrheit |
| `Kamera\Kalibrierung\umbenennen.py` | Matten-Bilder 0000.bmp → a1.bmp … |
| `Kamera\Kalibrierung\beispiel_pose_preview.jpg` | so sieht ein gutes Pose-Ergebnis aus |
| `Kamera\Alter_Code_Analyse.md` | Analyse Rapid3 / Tom-NXP2025 + Plan Kamera-Code |
| `Kamera\OpenMV\viper_test.py` | Kamera-Check: Firmware, viper, Zeit pro Bild |
| `Kamera\OpenMV\uart_test.py` | Verbindungstest: schickt Sinus-Versatz an den K64, zeigt dessen Status |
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
