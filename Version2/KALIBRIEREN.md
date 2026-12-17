# Kamera kalibrieren im ZDD – Kurzfassung

Zwei Wege. **A** dauert 5 Minuten und reicht für 2.0. **B** (Matte) misst alles, dauert aber 30–45 Minuten.

**Mitnehmen:** Auto mit Kamera und SD-Karte, Akku, Laptop mit OpenMV IDE, schwarzes Klebeband (mindestens 4 cm breit, sonst zwei Streifen nebeneinander), Maßband.

**Wichtig:** Kamera danach nicht mehr verstellen (Mast, Halter, Winkel, Objektiv). Sonst stimmt die Kalibrierung nicht mehr.

## A. Klebeband-Test (`hoehe_pruefen.py`)

1. Auto auf ebenen, hellen Boden stellen. Räder gerade, Regler-Stecker ab.
2. Zwei Bänder quer und mittig vor das Auto legen, je ca. 40 cm lang, parallel zur Hinterachse.
   - Abstand von der Hinterachse (Mitte Radnabe, senkrecht auf den Boden) bis zur **nahen** Kante des Bands: **50 cm** und **100 cm**.
   - Genau messen, auf ½ cm.
3. In der IDE `hoehe_pruefen.py` öffnen (liegt auch auf der SD-Karte) und oben `BAND_MM = (500.0, 1000.0)` prüfen. Wenn du anders gemessen hast, die echten Werte eintragen. Dann Start.
4. Im Bild müssen die kurzen weißen Linien genau auf den **nahen** Kanten der Bänder liegen.
5. Nach ein paar Sekunden steht im Terminal: „… passt zu Höhe … mm, Linse … mm vor der Hinterachse“.
6. Auto einmal neu hinstellen und wiederholen. Beide Zeilen an Claude schicken (Foto vom Bildschirm reicht).

Steht dort „Keine Höhe passt“ oder etwas weit weg von 39 cm, wurde die Kamera vermutlich seit den Aufnahmen (Anfang Dezember) umgebaut. Dann Weg B, oder eine kurze Fahrt aufnehmen (siehe unten).

## B. Matte mit Rapid3r (alles messen)

Ausführlich in `Kamera/Kalibrierung/ANLEITUNG_WINDOWS.md`, hier nur die Schritte:

0. Es muss schon eine `lens.json` aus Stufe 1 geben (Monitor, ca. 30 min). Sonst zuerst Stufe 1 machen.
1. Matte **flach** auf den Boden kleben, gleichmäßiges Licht.
2. Die `main.py` von der SD-Karte sichern. Dann `camera_skripte\mat_capture.py` **als `main.py`** auf die SD-Karte kopieren.
3. Stationen **A, B, C, D je 6 Bilder**:
   - Auto in die weißen Kästen stellen, jedes Rad mittig, Räder gerade.
   - Kamera einschalten, warten bis die LED **grün** leuchtet, ausschalten.
   - Auto anheben, neu hinstellen, nächstes Bild.
   - Liste führen: A = 0–5, B = 6–11, C = 12–17, D = 18–23.
4. Am Laptop in PowerShell (in `Rapid3r-Kamera-Kalibrierung`, Umgebung aktiviert):

   ```powershell
   python ..\Kamera\Kalibrierung\umbenennen.py aufnahmen\mat A=0-5 B=6-11 C=12-17 D=18-23 --probe
   python ..\Kamera\Kalibrierung\umbenennen.py aufnahmen\mat A=0-5 B=6-11 C=12-17 D=18-23
   python -m cam_calib pose aufnahmen\mat --mat "sheets\mat_A0+++_lowink.json" --lens out\cam_calib\lens.json --scale-v 299/300
   ```

5. Es muss **PASS** dastehen. In `out\cam_calib\pose.preview.png` müssen sich grüne und rote Punkte decken. Bei FAIL die genannte Station sorgfältiger neu aufnehmen.
6. `lens.json`, `pose.json` und `pose.preview.png` an Claude schicken.
7. `main.py` (mat_capture) von der SD-Karte löschen und die 2.0-Dateien wieder draufkopieren (`Version2/auf_die_kamera`).

## Wenn eine Strecke da ist: kurze Fahrt aufnehmen

In `kamera_1.py` auf der SD-Karte `AUFNAHME = 4` setzen, **ohne USB** starten und ein paar Runden fahren (gerade Stücke sind am wichtigsten). Während der Aufnahme leuchtet die blaue LED dauerhaft. Danach den neuen Ordner `fahrten/auto_NNN` von der Karte an Claude schicken, und `AUFNAHME = 0` zurücksetzen. Daraus lässt sich die Kamera auch nach einem Umbau neu berechnen, und 2.0 kann darauf nachgerechnet werden.

## Danach

Claude rechnet die Geometrie von 2.0 mit den neuen Werten neu (`geometrie/kalibrierung_aus_aufnahmen.py` bzw. die `pose.json`, dann `geometrie/tabelle_erzeugen.py` und `auf_die_kamera_bauen.py`). Dann den aktualisierten Ordner `Version2/auf_die_kamera` wieder auf die SD-Karte kopieren.
