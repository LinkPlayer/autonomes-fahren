# scharfstellen.py - Objektiv scharf stellen (OpenMV IDE, Live-Bild mit Schaerfewert)
#
# In der OpenMV IDE oeffnen und auf "Start" (gruener Pfeil) druecken. Oben im Bild stehen:
#   jetzt = Schaerfe im Kasten in der Bildmitte (groesser = schaerfer)
#   best  = bester Wert seit dem Start
#   Balken = jetzt im Vergleich zu best (voll = so scharf wie am besten Punkt)
#
# So geht's:
#   1. Etwas Bedrucktes ca. 50 cm vor die Kamera legen, so dass es moeglichst den ganzen Kasten
#      fuellt. Mit dem Weitwinkel-Objektiv reicht ein A4-Blatt dafuer nicht: aufgeschlagene Zeitung
#      oder 2-3 Blaetter nebeneinander. Ist die Kamera schon am Auto: etwa 50 cm vor dem Auto auf
#      den Boden legen, so dass es im Kasten liegt. Licht und Blatt dabei nicht mehr bewegen.
#   2. Sicherung loesen. Neuere OpenMV-Kameras haben keine Madenschraube mehr, sondern einen
#      duennen Konterring auf dem Gewinde des Objektivs, direkt vor dem Halter: diesen ein paar
#      Umdrehungen nach vorn drehen. (Aeltere Kameras: Madenschraube seitlich am Halter.)
#      Gibt es beides nicht, haelt das Objektiv nur durch Reibung im Gewinde.
#   3. Objektiv langsam in eine Richtung drehen. Der Wert steigt, erreicht ein Maximum und faellt
#      wieder. Dann langsam zurueckdrehen, bis der Balken wieder (fast) voll ist.
#      (Von vorn gesehen im Uhrzeigersinn = Objektiv geht rein = weiter Entferntes wird scharf.
#      Am Ende des Gewindes nichts mit Gewalt drehen.)
#   4. Sichern: Objektiv festhalten und den Konterring wieder handfest gegen den Halter drehen.
#      Ohne Ring: ein Tropfen Nagellack aussen auf die Stelle, wo Objektiv und Halter
#      zusammenkommen (nicht aufs Glas). Danach den Wert noch einmal pruefen.
# Wurde das Blatt verschoben: Skript stoppen und neu starten (setzt "best" zurueck).
# Der Vergleich mit "best" stimmt nur, wenn sich Kamera und Bildinhalt nicht bewegen. Kamera
# beim Drehen festhalten oder fest montieren. Ein unruhiges Motiv (Schreibtisch mit Gegenstaenden)
# aendert den Wert schon bei kleinsten Bewegungen. Ein halber Balken heisst dann nicht "unscharf".
#
# Aufloesung VGA (640 x 480): kleine Unschaerfe ist hier besser zu sehen als in QVGA (main.py).
# Was in VGA scharf ist, ist es in QVGA erst recht.
# Firmware 5.x: Positionen bei draw_* immer als Tupel.

import time

W, H = 640, 480
KASTEN = (W // 2 - 100, H // 2 - 75, 200, 150)   # Messbereich: x, y, Breite, Hoehe
SCHRITT = 2                                        # nur jede 2. Zeile rechnen (schneller)
WEISS = (255, 255, 255)
SCHWARZ = (0, 0, 0)


def kamera_start():
    try:
        import csi
        cam = csi.CSI()
        cam.reset()
        cam.pixformat(csi.GRAYSCALE)
        cam.framesize(csi.VGA)
        cam.snapshot(time=1000)
        return cam.snapshot
    except ImportError:
        import sensor
        sensor.reset()
        sensor.set_pixformat(sensor.GRAYSCALE)
        sensor.set_framesize(sensor.VGA)
        sensor.skip_frames(time=1000)
        return sensor.snapshot


def schaerfe(buf, w, kasten, schritt):
    """Helligkeitsspruenge zwischen Nachbarpixeln (quadriert), geteilt durch die mittlere
    Helligkeit im Kasten (auch quadriert). Unschaerfe verteilt jeden Sprung auf mehrere Pixel,
    dann sinkt der Wert deutlich (ohne Quadrat bliebe die Summe der Spruenge gleich). Die mittlere
    Helligkeit aendert sich durch Unschaerfe nicht. Durch das Teilen bleibt der Wert gleich,
    wenn die Kamera die Helligkeit nachregelt. None = zu wenig Kontrast oder zu dunkel.
    Jede Spalte zaehlt, sonst rutschen scharfe Kanten zwischen den Messpunkten durch."""
    x0, y0, bw, bh = kasten
    energie = 0.0
    summe = 0.0
    summe_q = 0.0
    n = 0
    for y in range(y0, y0 + bh - 1, schritt):
        i = y * w + x0
        e = 0
        s = 0
        q = 0
        for j in range(i, i + bw - 1):
            p = buf[j]
            dx = buf[j + 1] - p
            dy = buf[j + w] - p
            e += dx * dx + dy * dy
            s += p
            q += p * p
        energie += e
        summe += s
        summe_q += q
        n += bw - 1
    mittel = summe / n
    varianz = summe_q / n - mittel * mittel
    if varianz < 16 or mittel < 8:
        return None
    return 1000.0 * energie / n / (mittel * mittel)


bild = kamera_start()
best = 0.0
bilder = 0
while True:
    img = bild()
    s = schaerfe(img.bytearray(), W, KASTEN, SCHRITT)

    img.draw_rectangle(KASTEN, color=WEISS, thickness=2)
    img.draw_rectangle((0, 0, W, 46), color=SCHWARZ, fill=True)
    if s is None:
        img.draw_string((6, 4), "Zu wenig Kontrast im Kasten", color=WEISS, scale=2)
    else:
        if s > best:
            best = s
        anteil = s / best
        img.draw_string((6, 4), "jetzt %5.1f    best %5.1f" % (s, best), color=WEISS, scale=2)
        img.draw_rectangle((6, 28, max(1, int((W - 12) * anteil)), 12), color=WEISS, fill=True)
        bilder += 1
        if bilder % 10 == 0:
            print("Schaerfe %5.1f   best %5.1f   %3d %%" % (s, best, int(100 * anteil)))
