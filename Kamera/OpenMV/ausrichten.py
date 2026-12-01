# ausrichten.py - Kamera am Auto ausrichten (OpenMV IDE, Live-Bild)
#
# In der OpenMV IDE oeffnen und auf "Start" (gruener Pfeil) druecken. Rechts oben im
# Bildpuffer siehst du das Live-Bild mit Hilfslinien, genau in der Aufloesung, die main.py
# auswertet (320 x 240, Graustufen).
#
#   - senkrechte Linie = X_MITTE (sollte auf der Spurmitte liegen, wenn das Auto mittig
#     und gerade auf einer Geraden steht)
#   - lange waagrechte Linien = Y_START (unten) und Y_ENDE (oben): dazwischen wird ausgewertet
#   - kurze Linien links/rechts = die drei Messzeilen nah / mitte / fern
#
# Ziel beim Ausrichten (Auto mittig auf einer Geraden, Raeder gerade):
#   1. Die Front des Autos verschwindet gerade unter der Linie Y_START.
#   2. Die Spur reicht bis ueber Y_ENDE hinaus (ca. 1,5 m Sicht).
#   3. Die Spurmitte liegt auf der senkrechten Linie und laeuft gerade nach oben
#      (sonst ist die Kamera seitlich verdreht oder gekippt).
# Dann festziehen und kalibrieren (Kamera/Kalibrierung/ANLEITUNG_WINDOWS.md).
#
# Die Werte unten muessen zu main.py passen.

import time

X_MITTE = 160
Y_START = 230
Y_ENDE = 70
Y_NAH = 210
Y_MITTE = 160
Y_FERN = 120
BILD_DREHEN = False   # True, wenn die Kamera auf dem Kopf montiert ist (wie in main.py)

# Firmware 5.x: Positionen immer als Tupel, z. B. draw_string((x, y), text) und
# draw_line((x0, y0, x1, y1)). Getrennte Zahlen gehen nicht mehr (TypeError ... isn't a tuple
# or list). Die Farbe darf eine Zahl oder ein Tupel sein.
WEISS = (255, 255, 255)


def kamera_start():
    try:
        import csi
        cam = csi.CSI()
        cam.reset()
        cam.pixformat(csi.GRAYSCALE)
        cam.framesize(csi.QVGA)
        if BILD_DREHEN:
            cam.vflip(True)
            cam.hmirror(True)
        cam.snapshot(time=1000)
        return cam.snapshot
    except ImportError:
        import sensor
        sensor.reset()
        sensor.set_pixformat(sensor.GRAYSCALE)
        sensor.set_framesize(sensor.QVGA)
        if BILD_DREHEN:
            sensor.set_vflip(True)
            sensor.set_hmirror(True)
        sensor.skip_frames(time=1000)
        return sensor.snapshot


bild = kamera_start()
uhr = time.clock()
while True:
    uhr.tick()
    img = bild()
    w = img.width()
    # Auswertebereich
    img.draw_line((0, Y_START, w - 1, Y_START), color=WEISS, thickness=1)
    img.draw_line((0, Y_ENDE, w - 1, Y_ENDE), color=WEISS, thickness=1)
    img.draw_string((2, Y_START - 10), "Y_START", color=WEISS)
    img.draw_string((2, Y_ENDE + 2), "Y_ENDE", color=WEISS)
    # Messzeilen
    for y, name in ((Y_NAH, "nah"), (Y_MITTE, "mitte"), (Y_FERN, "fern")):
        img.draw_line((0, y, 25, y), color=WEISS, thickness=2)
        img.draw_line((w - 26, y, w - 1, y), color=WEISS, thickness=2)
        img.draw_string((28, y - 4), name, color=WEISS)
    # Mitte
    img.draw_line((X_MITTE, 0, X_MITTE, img.height() - 1), color=WEISS, thickness=1)
    img.draw_string((w - 60, 2), "%.0f fps" % uhr.fps(), color=WEISS)
