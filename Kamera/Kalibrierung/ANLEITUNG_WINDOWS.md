# Kamera kalibrieren – Schritt für Schritt (Windows)

Werkzeug: `Auto\Rapid3r-Kamera-Kalibrierung` (von der anderen Gruppe, unverändert).
Diese Anleitung ersetzt die Linux-Befehle aus deren `KURZANLEITUNG.md` durch Windows-Befehle und ergänzt, was beim Testen aufgefallen ist (Details: `ANALYSE.md`).

**Zwei Stufen:**

| Stufe | Was | Wo | Wann neu machen |
|---|---|---|---|
| 1 Linse | Verzerrung des Weitwinkel-Objektivs | vor einem Monitor | nur wenn am Objektiv gedreht wurde (Schärfe) |
| 2 Einbaulage | Höhe, Position, Winkel der Kamera am Auto | Matte im ZDD | nach **jeder** Änderung an Mast, Halter oder Kamerawinkel |

> Wichtig: Stufe 2 erst machen, wenn der neue Vierkant-Mast mit den neuen Haltern fertig montiert und der Kamerawinkel festgezogen ist.

---

## 0. Einmalig: Python einrichten (ca. 10 min)

1. Python **3.12** von python.org installieren, beim Installieren „Add python.exe to PATH“ anhaken.
2. **PowerShell** öffnen und eine eigene Umgebung anlegen – **außerhalb von Dropbox**, sonst synchronisiert Dropbox tausende Dateien:

   ```powershell
   py -3.12 -m venv $env:USERPROFILE\venvs\nxpcup
   & $env:USERPROFILE\venvs\nxpcup\Scripts\Activate.ps1
   ```

   Meldet PowerShell beim Aktivieren einen Fehler wegen Skripten: einmalig `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` ausführen, dann nochmal aktivieren.
3. Pakete installieren:

   ```powershell
   cd C:\Users\dylan\Dropbox\Studium\Auto\Rapid3r-Kamera-Kalibrierung
   pip install -r requirements.txt
   ```

**In jedem neuen PowerShell-Fenster** zuerst wieder aktivieren und in den Ordner wechseln:

```powershell
& $env:USERPROFILE\venvs\nxpcup\Scripts\Activate.ps1
cd C:\Users\dylan\Dropbox\Studium\Auto\Rapid3r-Kamera-Kalibrierung
```

### Selbsttest ohne Kamera (2 min) – unbedingt vorher machen

Erzeugt künstliche Kamerabilder mit bekannter Linse und bekannter Einbaulage und lässt beide Stufen darüber laufen. So weißt du, dass am PC alles funktioniert, bevor du Zeit am Monitor oder an der Matte verbringst.

```powershell
python -m cam_calib monitor
python ..\Kamera\Kalibrierung\selbsttest_bilder.py
python -m cam_calib fit selbsttest\lens_frames --out selbsttest\lens.json
python -m cam_calib pose selbsttest\mat_frames --mat "sheets\mat_A0+++_lowink.json" --lens selbsttest\lens.json --scale-v 299/300 --out selbsttest\pose.json
```

Erwartung: zweimal **PASS**, Pose ungefähr `x=2 d=95 z=365 mm pitch=32 yaw=0.8 roll=-0.5`.

---

## Vorbereitung am Auto

- **Objektiv scharf stellen:** `Kamera\OpenMV\scharfstellen.py` in der OpenMV IDE starten. Es zeigt das Live-Bild mit einem Kasten in der Mitte und einem Schärfewert.
  1. Etwas Bedrucktes ca. 50 cm vor die Kamera legen, so dass es möglichst den ganzen Kasten füllt. Mit dem Weitwinkel-Objektiv reicht ein A4-Blatt nicht, besser eine aufgeschlagene Zeitung oder 2–3 Blätter nebeneinander. Ist die Kamera schon am Auto, kommt es etwa 50 cm vor dem Auto auf den Boden.
  2. Die Sicherung lösen. Neuere OpenMV-Kameras haben keine Madenschraube mehr, sondern einen dünnen Konterring auf dem Gewinde des Objektivs, direkt vor dem Halter. Den ein paar Umdrehungen nach vorn drehen. Ältere Kameras haben eine Madenschraube seitlich am Halter. Gibt es beides nicht, hält das Objektiv nur durch Reibung im Gewinde.
  3. Das Objektiv langsam drehen, bis „jetzt“ am höchsten ist und der Balken voll ist. Nach dem Maximum fällt der Wert wieder, dann ein Stück zurückdrehen. Am Ende des Gewindes nichts mit Gewalt drehen. Die Kamera dabei nicht bewegen, sonst ändert sich der Bildinhalt und der Vergleich mit „best“ stimmt nicht mehr.
  4. Sichern: Objektiv festhalten und den Konterring handfest gegen den Halter drehen. Ohne Ring einen Tropfen Nagellack außen auf die Stelle geben, wo Objektiv und Halter zusammenkommen (nicht aufs Glas). Oder einen Konterring M12 × 0,5 besorgen, das ist ein Feingewinde, eine normale M12-Mutter passt nicht. Danach den Wert noch einmal prüfen.
- **Danach das Objektiv nicht mehr drehen.** Jede Drehung macht Stufe 1 ungültig. Mach einen Strich mit Lackstift über Objektiv und Halter, dann siehst du sofort, ob es sich verdreht hat.
- **Kamera ausrichten:** `Kamera\OpenMV\ausrichten.py` in der OpenMV IDE starten (Live-Bild mit Hilfslinien). Auto mittig auf eine Gerade stellen, Räder gerade. Neigen, bis die Fahrzeugfront gerade unter der Linie `Y_START` verschwindet und die Spur über `Y_ENDE` hinausreicht. Die Spurmitte muss auf der senkrechten Linie liegen. Dann festziehen.
- SD-Karte in die Kamera stecken.
- Für Stufe 2: **Räder geradeaus** (Servo in Mittelstellung bzw. Räder von Hand gerade ausrichten).

---

## Stufe 1: Linse (ca. 30 min)

1. Native Auflösung des Monitors nachsehen (Einstellungen → System → Bildschirm) und das Muster dafür erzeugen, z. B. für 1920 × 1080:

   ```powershell
   python -m cam_calib monitor --width-px 1920 --height-px 1080
   ```

2. `out\cam_calib\sheets\monitor.png` im **Vollbild** öffnen (z. B. Windows-Fotos, dann F11).
   - Helligkeit auf 100 %, Raum hell, keine Spiegelungen auf dem Bildschirm.
   - Kurz mit dem Lineal prüfen, dass die Felder **quadratisch** sind. Ein verzerrt angezeigtes Bild verfälscht das Ergebnis.
3. OpenMV IDE: Kamera anschließen, `camera_skripte\calib_capture.py` öffnen und auf Run drücken. Die Kamera speichert alle 0,9 s ein Bild (grüne LED), höchstens 150.
4. Kamera vor dem Monitor bewegen, **je Haltung ca. 1 s ruhig halten**:
   - nah und fern
   - das Muster in **alle vier Bildecken** und an alle Ränder bringen
   - bis ca. 45° gekippt und leicht verdreht
5. In der IDE stoppen. Den Ordner `calib` von der SD-Karte nach `Rapid3r-Kamera-Kalibrierung\aufnahmen\calib` kopieren. Die SD-Karte am PC danach „Auswerfen“.
6. Auswerten:

   ```powershell
   python -m cam_calib fit aufnahmen\calib
   ```

7. Ergebnis prüfen:
   - **PASS** muss dastehen.
   - `out\cam_calib\lens.preview.png` öffnen: links das Rohbild, rechts entzerrt. Gerade Kanten (Monitor, Türrahmen) müssen rechts gerade sein.
   - Meldung „empty image cells“: In diesen Bildbereichen nachfotografieren (Raster 4 × 3, oben = fern). Neue Bilder landen im selben Ordner, danach nochmal fitten.
   - Meldung „train RMS > 0.5“: Die Bilder sind verwackelt oder unscharf. Ruhiger halten, Raum heller machen.

---

## Stufe 2: Einbaulage (ca. 30–45 min, Matte im ZDD)

1. Matte **flach** auf den Boden kleben, ohne Wellen. Gleichmäßiges Licht, keine harten Schatten.
2. `camera_skripte\mat_capture.py` **als `main.py`** auf die SD-Karte der Kamera kopieren. Ab dann macht die Kamera bei jedem Einschalten genau ein Bild. Hinterher wieder löschen!
3. Für jede Station **A, B, C, D je 6 Bilder**:
   - Auto in die weißen Kästen stellen: **jedes Rad mittig im Kasten**, Fahrtrichtung zeigt zum großen Buchstaben. Bei D steht das Auto quer.
   - Kamera einschalten, warten bis die LED grün leuchtet (= gespeichert), ausschalten.
   - Auto anheben, neu und sorgfältig hineinstellen, nächstes Bild.
   - Eine **Liste führen**: welche Nummer zu welcher Station gehört. Die erste Datei heißt `0000.bmp`, z. B. A = 0–5, B = 6–11, C = 12–17, D = 18–23.
   - Zwischendurch **keine Dateien auf der SD-Karte löschen**. Der Zähler zählt die Dateien im Ordner, sonst wird ein Bild überschrieben.
4. Den Ordner `mat` nach `aufnahmen\mat` kopieren und umbenennen. Erst mit `--probe` prüfen, dann ohne:

   ```powershell
   python ..\Kamera\Kalibrierung\umbenennen.py aufnahmen\mat A=0-5 B=6-11 C=12-17 D=18-23 --probe
   python ..\Kamera\Kalibrierung\umbenennen.py aufnahmen\mat A=0-5 B=6-11 C=12-17 D=18-23
   ```

   Verwackelte Bilder einfach weglassen, z. B. `A=0,1,2,4,5`.
5. Auswerten (alles **in einer Zeile**; `--scale-v 299/300` gleicht den Druckfehler der langen Mattenseite aus):

   ```powershell
   python -m cam_calib pose aufnahmen\mat --mat "sheets\mat_A0+++_lowink.json" --lens out\cam_calib\lens.json --scale-v 299/300
   ```

6. Ergebnis prüfen:
   - **PASS** muss dastehen.
   - `out\cam_calib\pose.preview.png` öffnen: Grüne Punkte (erkannt) und rote Punkte (berechnet) müssen sich decken, das gelbe 10-cm-Raster muss gerade vor dem Auto liegen (Beispiel: `beispiel_pose_preview.jpg`).
   - „joint RMS > 2 px“ oder „station X … > 2 %“: Meist stand das Auto nicht exakt (Rad nicht mittig, Lenkung schräg). Die genannte Station nochmal sorgfältig aufnehmen. Im Test reichten schon 0,3° Schiefstand für ein FAIL, mit 0,15° gab es PASS.
   - „rejected frames“: Einzelne Bilder waren unbrauchbar (Matte wellig, Bild verwackelt).
7. `main.py` von der SD-Karte löschen.
8. **Ergebnis sichern:**
   - `out\cam_calib\lens.json`, `pose.json` und beide `*.preview.png` nach `Auto\Kamera\Kalibrierung\Ergebnisse\<Datum>_<Aufbau>\` kopieren.
   - Den Aufbau notieren (Masthöhe, Halter-Version, Kamerawinkel).

---

## Was am Ende herauskommt

- `lens.json`: Brennweite, Bildmitte und Verzeichnung der Linse für VGA. Für kleinere Auflösungen mit gleichem Seitenverhältnis (QVGA, QQVGA) wird umgerechnet.
- `pose.json`: Position der Kamera in mm ab Mitte der Hinterachse am Boden (x rechts, d vorwärts, z hoch), dazu pitch/yaw/roll und die volle Drehmatrix `rotation_car_to_cam`.

Damit kann unser Kamera-Code jedes Pixel in eine Position auf dem Boden umrechnen: Vogelperspektive, Abstand der Linie in mm, Mittellinie.
