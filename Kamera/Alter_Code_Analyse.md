# Alter Code (github.com/Rapid-Cars) – Analyse und Plan für uns

Stand 29.11.2026 · gelesen: kompletter Kamera- und Steuer-Code beider Projekte, das Firmware-Modul und der Firmware-Fork.

## Was dort liegt

| Repo | Wer / wann | Inhalt |
|---|---|---|
| `Rapid3` | Team „Rapid3“, HSD 2024 | Python-Code für die OpenMV (alles läuft auf der Kamera), Teensy nur für den Hindernis-Stopp, Abspiel-Werkzeug `virtual_cam.py`, 3D-Teile (schräger Kamerahalter mit M6-Gewindestange) |
| `openmv` (Fork) | gehört zu Rapid3 | eigene OpenMV-Firmware: genau 1 Änderung („Add sobel filter“ → `img.sobel()`), 1694 Commits hinter dem Original |
| `Tom-NXP2025` | Tom Seiffert, NXP Cup 2025 | Kamera mit eigenem Firmware-Modul `nxpcup.c` (C) → Spurmitten per SPI → Teensy 4.1 (PlatformIO/Arduino) macht Lenkung, Geschwindigkeit, Sensoren, Display; dazu eigene Platine (KiCad) und FreeCAD-Teile |

Beide nutzen dieselbe Kamera wie wir (OpenMV RT1062), aber kein Weitwinkel-Objektiv, und als Mikrocontroller einen **Teensy 4.1** statt unseres K64-Boards.

## Rapid3 (2024) – wie es funktioniert

- **Bild:** Graustufen in 160 × 120. Dann `img.sobel()`, das es nur in ihrer eigenen Firmware gibt, danach Schwelle und 1-Bit-Bild.
- **Spursuche:** auf 5 festen Bildzeilen (y = 45–85). Gesucht wird von der Bildmitte bzw. von der Position im letzten Bild nach außen bis zum ersten Kantenpixel. Regeln fangen Verwechslungen von linkem und rechtem Rand ab.
- **Lenkung:**
  - Gemessen wird die Abweichung der Spurmitte von der Bildmitte in mehreren Zeilen, gewichtet.
  - Danach wird sie in Stufen gerundet (0 / 0,15 / 0,35 / 0,6 / 0,9).
  - Das ist ein reiner P-Regler mit Stufen, ohne D-Anteil.
- **Geschwindigkeit:** hängt davon ab, wie weit die Strecke nach vorne sichtbar ist. Dafür werden zwei Bildspalten von unten nach oben abgesucht.
- **Kreuzungen** werden über eine Faustregel erkannt. Eine **Ziellinien-Erkennung** ist vorhanden, aber abgeschaltet.
- **Ansteuerung:** Die Kamera steuert Servo (P7) und Fahrtregler (P9) direkt per PWM. Der Teensy liest nur den ToF-Sensor und meldet über einen Pin, wenn ein Hindernis näher als 300 mm ist.
- **Aufnahme und Abspielen:**
  - Gespeichert wird nur das fertige Schwarz-Weiß-Kantenbild (MJPEG auf SD).
  - `virtual_cam.py` spielt diese Videos am PC mit **demselben** Python-Code ab und zeichnet Spurpunkte, Lenkung und Geschwindigkeit ein.

## Tom-NXP2025 (2025) – wie es funktioniert

- **Kamera (C-Modul in eigener Firmware):** Graustufen in 320 × 240.
  - Sobel wird nur dort gerechnet, wo es gebraucht wird.
  - Die Spurmitte wird **Zeile für Zeile von unten nach oben** verfolgt: In jeder Zeile wird ab der letzten Mitte nach links und rechts die erste Kante gesucht.
  - Abbruch, sobald die Mitte auf eine Kante fällt (Kurve) oder eine Kreuzung vermutet wird.
  - Ergebnis: bis zu 240 Spurmitten, als 240 Byte per SPI mit 16 MHz an den Teensy, plus Ziellinien-Bit.
- **Teensy:**
  - Wählt eine „Lenkzeile“ 10–85 Zeilen über der Unterkante, je nachdem wie weit die Strecke gerade ist.
  - Nimmt dort die Pixelabweichung, multipliziert mit 0,1 und quadriert (mit Vorzeichen) → Servowinkel.
  - Wieder nur P, kein D.
- **Geschwindigkeit:** Grundstufe per DIP-Schalter plus Zuschlag, je weiter die Strecke gerade ist.
- **Ziellinie:** langsam weiterfahren, dann Stopp, wenn der ToF-Sensor < 230 mm misst.
- **Schiefe Kamera:** wird mit einem festen Korrekturwert (`camOffset = 25` Pixel) ausgeglichen.

## Was wir übernehmen

- Toms **Zeilenverfolgung von unten nach oben**: schnell, und sie merkt von selbst, wo eine Kurve beginnt.
- Rapid3s **Aufbau mit austauschbaren Algorithmen** und das **Abspielen am PC mit demselben Code**.
- Ziellinie, Stopp vor dem Hindernis, Geschwindigkeit nach „freier Strecke“, Videoaufnahme auf SD.

## Was wir anders machen – und warum

1. **Keine eigene Firmware.**
   - Beide Projekte brauchen eine selbst gebaute OpenMV-Firmware.
   - Die basiert auf einem alten Stand, liegt nicht als fertige Datei im Repo und müsste für die aktuelle Firmware 5 neu gebaut werden.
   - Stattdessen nehmen wir die Standard-Firmware und MicroPython-„viper“ (wird zu Maschinencode, fast so schnell wie C). Ob das auf unserer Kamera geht, prüft `OpenMV\viper_test.py`.
   - Plan B: eingebaute C-Funktionen der Kamera (`img.morph` mit Sobel-Kern, `find_blobs`, `get_regression`).
2. **In mm statt in Pixeln rechnen.**
   - Beide arbeiten nur mit Pixelwerten, abgestimmt auf ihren Kamerawinkel und ihr schmales Objektiv. Unser Weitwinkel verbiegt das Bild stark; derselbe Pixelversatz bedeutet je nach Bildstelle einen ganz anderen Abstand.
   - Mit Linse und Einbaulage aus der Kalibrierung rechnen wir die gefundenen Randpunkte in mm auf dem Boden um. Dafür gibt es eine Tabelle, die vorab am PC berechnet wird.
   - Vorausschau, Abstände und Reglerwerte bleiben dann gültig, auch wenn Mast oder Kamerawinkel geändert werden: einfach neu kalibrieren.
   - Das ersetzt auch den `camOffset`-Trick.
3. **PD-Regler auf dem K64** mit Vorausschau in mm statt „Zeile 70“.
4. **Rohbilder aufnehmen**, nicht nur das fertige Kantenbild. So lassen sich Schwellen am PC nachträglich neu einstellen.
5. **Mikrocontroller:** Deren Teensy-Code (Arduino) läuft nicht auf dem K64. Wir übernehmen nur die Logik.

## Fehler und Stolperstellen im alten Code

- **Rapid3 `DirectPWM.py`:** Der Timer läuft mit `freq=100000`, also 100 000 Aufrufe pro Sekunde; laut Kommentar waren 100 gemeint. Das kostet viel Rechenzeit und ist ohnehin unnötig, weil die PWM-Hardware ihren Wert selbst hält.
- **Rapid3-Firmware-Sobel:** Der Zwischenspeicher liegt auf dem Stack (`uint8_t temp[w*h]`). Das reicht nur für kleine Auflösungen; im Code steht das selbst als offene Frage („Memory overflow?“).
- **Rapid3:** Die Ziellinien-Erkennung ist per `return` abgeschaltet, und die Videos enthalten nur das Kantenbild.
- **Tom:**
  - Daten werden über feste Sonderwerte geprüft (255 → 322 nach Umrechnung). Das ist fehleranfällig.
  - Die schiefe Kamera wird nur per Pixelkorrektur ausgeglichen.
  - Die Lenkung ist quadratisch und ohne D-Anteil.
- **Beide:** Die Pulsbreiten für Servo und Fahrtregler passen zu deren Hardware. Unser AGF-Servo braucht eine eigene Kalibrierung.

## Plan für unseren Kamera-Code

| Schritt | Was | Wann |
|---|---|---|
| 0 | `OpenMV\viper_test.py` auf der Kamera laufen lassen → Firmware-Version, viper ja/nein, Zeit pro Bild | sobald die Kamera da ist |
| 1 | **v0 ohne Kalibrierung:** Graustufen, Zeilenverfolgung, Spurmitte in Pixeln an 2–3 Vorausschau-Zeilen → UART an den K64 (`L,<versatz>,<ok>\n`); K64: PD-Regler + Servo | Meilenstein Freitag |
| 2 | Kalibrierung (nach dem Vierkant-Umbau) → Pixel-zu-mm-Tabelle → Versatz in mm bei z. B. 300 / 500 / 800 mm, dazu Richtung und Krümmung | danach |
| 3 | Abspiel-Werkzeug am PC: Rohbild, Kanten, Vogelperspektive, Mittellinie – mit demselben Code | parallel |
| 4 | Kreuzungen, Ziellinie, Hindernis-Stopp, Geschwindigkeit je nach freier Strecke | danach |

**Verbindung Kamera → K64:** UART1 der Kamera ist TX = P4, RX = P5 (3,3 V, gemeinsame Masse). Für Freitag ginge alternativ auch die Rapid3-Variante, bei der die Kamera den Servo direkt ansteuert (PWM-Pins P0, P2, P4, P5, P7–P10). Das muss die Gruppe entscheiden.
