# Prüfung des Rapid3r-Kalibrierwerkzeugs

Stand 29.11.2026 · geprüft: alle Dateien in `Auto\Rapid3r-Kamera-Kalibrierung` (Code, Kamera-Skripte, Matten-PDF + JSON, Kurzanleitung) und ein vollständiger Testlauf mit künstlichen Bildern.

## Kurzfazit

Das Werkzeug ist durchdacht und rechnet richtig. Im Test mit einer Weitwinkel-Linse und einer bekannten Einbaulage hat es die Kamera auf etwa **1 mm und 0,05°** genau wiedergefunden. Getestet wurde mit OpenCV 5.0; verlangt ist ≥ 4.8. Die größte Fehlerquelle ist nicht die Software, sondern **wie genau das Auto in den Kästen der Matte steht**. Dazu kommen ein paar Stolpersteine unter Windows und in der Kurzanleitung (Liste unten).

## Wie es funktioniert

**Stufe 1 – Linse** (`cam_calib monitor` und `fit`)
- Ein ChArUco-Muster (Schachbrett mit ArUco-Markern) wird auf dem Monitor angezeigt und aus vielen Blickwinkeln fotografiert.
- Linsenmodell: Fisheye nach Kannala-Brandt (`cv2.fisheye`) mit Brennweite fx/fy, Bildmitte cx/cy und 4 Verzeichnungswerten k1…k4.
- Die echte Größe des Monitors spielt keine Rolle, nur die Form des Musters.
- Automatisch werden 30 scharfe und möglichst verschiedene Bilder ausgewählt. Jedes 5. Bild wird zurückgehalten und dient zur Gegenprobe gegen Überanpassung. Ausreißer werden verworfen, und die Bildabdeckung wird auf einem 4 × 3-Raster geprüft.

**Stufe 2 – Einbaulage** (`cam_calib pose`)
- Die Matte ist 904 × 2500 mm groß und trägt 75 ArUco-Marker (80 mm groß, alle 160 mm), dazu 4 Stationen: A/B/C an der kurzen Kante, D quer an der langen Kante.
- Weil man weiß, wo das Auto steht, kennt man jeden Markerpunkt auch im Koordinatensystem des Autos. Alle Bilder zusammen ergeben eine einzige Rechenaufgabe (PnP), deren Lösung **eine** Kamerapose ist.
- Gegenprobe: Jede Station wird mit der Pose vorhergesagt, die nur aus den anderen Stationen berechnet wurde. Bestanden, wenn der Bodenfehler ≤ 2 % des Abstands ist (p95) und der Gesamtfehler ≤ 2 px.
- Koordinaten: Ursprung ist die Mitte der Hinterachse auf dem Boden, x nach rechts, d nach vorne, z nach oben, alles in mm.

## Test mit künstlichen Bildern

Ich habe Kamerabilder erzeugt, für die die richtige Antwort bekannt ist. Die Annahmen:
- VGA-Weitwinkel mit fx = fy = 300 px und k1 = −0,03.
- Kamera 365 mm hoch, 95 mm vor der Hinterachse, 2 mm rechts.
- 32° nach unten geneigt, 0,8° nach rechts gedreht, −0,5° gekippt.
- Matte mit 299/300 Druckfehler auf der langen Seite.

Darüber liefen die unveränderten Befehle `fit` und `pose`.

**Linse:** PASS, Fehler 0,13 px. Gefunden wurden fx = 299,93, cx = 322,55, cy = 236,77, k1 = −0,0298. Im ganzen Bild weicht die gefundene Linse höchstens 0,3 px von der echten ab.

**Einbaulage** je nach Genauigkeit beim Aufstellen des Autos (Streuung pro Aufstellen):

| Aufstellen | x / d / z (mm) | pitch / yaw / roll (°) | Fehler | Urteil |
|---|---|---|---|---|
| Wahrheit | 2,0 / 95,0 / 365,0 | 32,00 / 0,80 / −0,50 | – | – |
| exakt | 2,2 / 94,6 / 365,0 | 31,98 / 0,74 / −0,46 | 0,59 px | PASS |
| sorgfältig (0,5 mm / 0,15°) | 2,4 / 94,3 / 365,1 | 31,98 / 0,77 / −0,45 | 0,80 px | PASS |
| ungenau (1 mm / 0,3°) | 2,4 / 94,4 / 365,3 | 31,99 / 0,60 / −0,43 | 1,78 px | **FAIL** (Station D 2,1 % > 2 %) |

Ohne `--scale-v 299/300` ändern sich Höhe und Neigung nur um 0,4 mm bzw. 0,04°. Der Effekt ist klein, die Option gehört trotzdem in den Befehl.

Das Ganze lässt sich mit `selbsttest_bilder.py` auf dem eigenen PC wiederholen (siehe ANLEITUNG_WINDOWS.md).

## Befunde

1. **Funktioniert mit OpenCV 5.0.0.** Hier getestet; die requirements verlangen ≥ 4.8. Python ≥ 3.10 ist nötig.
2. **Stationsbuchstaben auf der Matte liegen auf Markern.** Das ist harmlos: Getestet werden die Marker 39, 70, 72 und 74 in allen Größen mit der richtigen Nummer erkannt.
3. **Druckfehler der Matte:** Laut Kurzanleitung ist die lange Seite um 299/300 zu kurz. Dann muss beim Pose-Fit `--scale-v 299/300` angegeben werden (lange Seite = v). Die Beispielzeile in der Kurzanleitung lässt das weg. Am besten einmal selbst nachmessen: Lineal-Markierungen 0 bis 2400 auf der langen Kante.
4. **Wie genau das Auto steht, entscheidet über PASS oder FAIL.** Schon 0,3° Schiefstand pro Aufstellen kann ein FAIL ergeben, die Pose selbst bleibt dabei fast richtig. Abhilfe:
   - 6 Bilder pro Station, jedes Mal neu aufstellen (Fehler mitteln sich heraus),
   - Lenkung exakt gerade,
   - jedes Rad mittig im Kasten.
5. **Bildzähler der Kamera-Skripte:** Die nächste Nummer ist die Anzahl der Dateien im Ordner. Löscht man zwischendurch ein Bild, wird beim nächsten Mal ein vorhandenes **überschrieben**. Die erste Datei heißt `0000.bmp`, nicht `0001`.
6. **OpenMV-Firmware:** Die Kamera-Skripte benutzen das alte `sensor`-Modul. Seit Firmware 4.8/5.0 ist es veraltet, läuft aber über eine Kompatibilitätsschicht weiter. Für unseren eigenen Renn-Code nehmen wir das neue `csi`-Modul. → Firmware-Version der Kamera nachsehen (OpenMV IDE zeigt sie an).
7. **`camera_model_mount` in pose.json ist unvollständig.** Es enthält nur Höhe, Pitch, Quer- und Längsversatz; **Yaw und Roll fehlen**. Unser Code soll die volle Drehmatrix `rotation_car_to_cam` benutzen. Schon 1° Yaw ergibt auf 1 m Entfernung 17 mm seitlichen Fehler, und das zieht die Lenkung dauerhaft zur Seite.
8. **Andere Auflösung:** Die Linse wird für QVGA/QQVGA nur umgerechnet. Das setzt voraus, dass der Sensor dann denselben Bildausschnitt liefert. Prüfen: einige Matten-Bilder in der späteren Renn-Auflösung aufnehmen und `pose` darüber laufen lassen. Bei PASS stimmt die Annahme, sonst Linse in Renn-Auflösung neu kalibrieren.
9. **Windows:** Die Kurzanleitung ist für Linux geschrieben (`python3`, `source`, `\` als Zeilenfortsetzung, `udisksctl`). → `ANLEITUNG_WINDOWS.md`.
10. **Python-Umgebung nicht in Dropbox anlegen** (tausende Dateien).
11. **footprint.json** passt zu unserem Auto (Carten M210R): Radstand 210 mm, Spur 145/141 mm, Rad 53 × 25 mm. Laut Datei sind alle Fahrzeuge identisch.
12. **Wann neu kalibrieren:**
    - Stufe 1, wenn am Objektiv gedreht wurde.
    - Stufe 2 nach jeder Änderung an Mast, Haltern oder Kamerawinkel, also auch **nach dem Umbau auf den Vierkant-Mast**.
