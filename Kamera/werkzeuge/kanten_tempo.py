# Kanten-Tempo (3.0, 19.12.2026): Wie schnell rechnet das Kantenbild auf der Kamera?
#
# Vergleicht auf demselben Kamerabild (320 x 240, Graustufen):
#   sobel.mpy       C-Modul eines anderen Teams (aus ihrem Quelltext selbst gebaut), Zeile fuer Zeile
#   sobel.mpy band  dasselbe, aber das ganze Band am Stueck (so benutzt es das Team)
#   viper           unser Nachbau in Viper, rechnet Bit fuer Bit dasselbe
#   python          ohne Viper (nur ein Durchlauf und nur bei 15 Zeilen, sehr langsam)
#   1.0-suche       die bisherige Kantensuche aus 1.0 (Viper): je Zeile von der Mitte aus die erste Kante links
#                   und rechts. Findet weniger (nur die naechste Kante je Seite), ist aber ein Vergleich fuer die Zeit.
# jeweils fuer 15, 30 und 60 Suchzeilen zwischen Bildzeile 230 (unten) und 36 (oben, wie 1.0).
#
# So geht's:
#   1. Auf die Kamera kopieren: kantenbild.py, viper.py und einstellungen.py (aus Kamera/), dazu sobel.mpy, wenn da.
#   2. Diese Datei in der OpenMV IDE oeffnen und starten. Die Kamera sollte auf die Strecke schauen.
#   3. Die Ausgabe aus dem Terminal an Claude schicken.
# Das Skript laeuft einmal durch (ca. 10-20 s) und endet dann.

import gc
import sys
import time
from array import array

import einstellungen as E
import kantenbild as K
import viper as V

W, H = 320, 240
Y_UNTEN, Y_OBEN = 230, 36
ZEILENZAHLEN = (15, 30, 60)
SCHWELLE = 200
RUNDEN = 50
WEGE = ("sobel.mpy", "sobel.mpy band", "viper", "python")
KEINE = 0xFFFF

# 1.0-Kantensuche (aus Kamera/OpenMV/main.py von 1.0, Release archiv-2026-12-18), Einstellungen wie in 1.0
SUCHE10_SCHWELLE, SUCHE10_KONTRAST, SUCHE10_START = 30, 70, 148
SUCHE10_MASKE = (165 & 0x1FF) | ((95 & 0x1FF) << 9) | ((212 & 0x1FF) << 18)
_SUCHE10_SRC = """
@micropython.viper
def suche10(buf, w: int, y0: int, y1: int, step: int, thr: int, kon: int, start: int, out, maske: int) -> int:
    p = ptr8(buf)
    o = ptr16(out)
    mo = maske & 0x1FF
    ml = (maske >> 9) & 0x1FF
    mr = (maske >> 18) & 0x1FF
    center = start
    lastw = 0
    n = 0
    y = y0
    while y > y1:
        row = y * w
        xl = center
        xr = center
        if y >= mo and mr > ml:
            if xl > ml:
                xl = ml
            if xr < mr:
                xr = mr
        left = 0xFFFF
        x = xl
        while x >= 2:
            a = int(p[row + x])
            b = int(p[row + x - 2])
            if a - b > thr and b * 100 < a * kon:
                left = x - 1
                break
            x -= 1
        right = 0xFFFF
        x = xr
        while x < w - 2:
            a = int(p[row + x])
            b = int(p[row + x + 2])
            if a - b > thr and b * 100 < a * kon:
                right = x + 1
                break
            x += 1
        i = 3 * n
        o[i] = y
        o[i + 1] = left
        o[i + 2] = right
        if left != 0xFFFF and right != 0xFFFF:
            lastw = right - left
            center = (left + right) >> 1
        elif left != 0xFFFF and lastw > 0:
            center = left + (lastw >> 1)
        elif right != 0xFFFF and lastw > 0:
            center = right - (lastw >> 1)
        if center < 2:
            center = 2
        if center > w - 3:
            center = w - 3
        n += 1
        y -= step
    return n
"""


def bild_holen():
    """Ein Graubild von der Kamera (Kopie) und Zeit pro Bild in ms; am PC ein kuenstliches Bild."""
    try:
        import csi
        cam = csi.CSI()
        cam.reset()
        cam.pixformat(csi.GRAYSCALE)
        cam.framesize(csi.QVGA)
        cam.snapshot(time=1000)
        schnapp = cam.snapshot
    except ImportError:
        try:
            import sensor
            sensor.reset()
            sensor.set_pixformat(sensor.GRAYSCALE)
            sensor.set_framesize(sensor.QVGA)
            sensor.skip_frames(time=1000)
            schnapp = sensor.snapshot
        except ImportError:
            return kuenstlich(), None
    n = 30
    t0 = time.ticks_us()
    for _ in range(n):
        img = schnapp()
    ms = time.ticks_diff(time.ticks_us(), t0) / 1000 / n
    return bytearray(img.bytearray()), ms


def kuenstlich():
    """Am PC: helle Spur mit zwei dunklen Randlinien und etwas Rauschen."""
    buf = bytearray(W * H)
    s = 1
    for y in range(H):
        links = 40 + (H - y) // 3
        rechts = 280 - (H - y) // 3
        for x in range(W):
            s = (s * 75 + 74) % 65537
            v = 60 if (links <= x < links + 6 or rechts - 6 < x <= rechts) else 200
            buf[y * W + x] = max(0, min(255, v + s % 21 - 10))
    return buf


def zeilen_fuer(n):
    z = []
    for i in range(n):
        y = Y_UNTEN - (i * (Y_UNTEN - Y_OBEN) + (n - 1) // 2) // (n - 1)
        if y not in z:
            z.append(y)
    return z


def zeilen_kopie(karte, zeilen):
    return b"".join(bytes(karte[y * W:(y + 1) * W]) for y in zeilen)


def kanten_zaehlen(karte, zeilen):
    """Kanten = Uebergaenge 0 -> 1 in den Suchzeilen (eine Kante ist im Kantenbild 2-3 Pixel breit)."""
    n = 0
    for y in zeilen:
        a = y * W
        vorher = 0
        for x in range(W):
            v = karte[a + x]
            if v and not vorher:
                n += 1
            vorher = v
    return n


def zeit_ms(f, runden):
    gc.collect()
    t0 = time.ticks_us()
    for _ in range(runden):
        f()
    return time.ticks_diff(time.ticks_us(), t0) / 1000 / runden


def main():
    print("Kanten-Tempo 3.0")
    print("System:", sys.implementation)
    buf, bild_ms = bild_holen()
    if bild_ms is None:
        print("Keine Kamera gefunden: kuenstliches Bild (Test am PC)")
    else:
        print("Kamera-Bild holen: %.1f ms pro Bild (%.0f Bilder/s ohne Auswertung)" % (bild_ms, 1000 / bild_ms))
    V.meldung("Viper suche10 (1.0-Kantensuche) ...")
    suche10, ist_viper = V.uebersetzen(_SUCHE10_SRC, "suche10")
    vorhanden = [weg for weg in WEGE if K.waehlen(weg) == weg]
    print("Vorhanden:", ", ".join(vorhanden) + (", 1.0-suche" if ist_viper else ", 1.0-suche (ohne Viper)"))
    if "sobel.mpy" not in vorhanden:
        print("(sobel.mpy fehlt oder rechnet anders: die Spalten fuer sobel.mpy bleiben leer)")
    E.MELDEN = False
    print("Schwelle %d, je %d Durchlaeufe, Zeit pro Bild in ms" % (SCHWELLE, RUNDEN))
    print("Zeilen | sobel.mpy | sobel.mpy band |  viper |   python | 1.0-suche")
    gleich = True
    zaehlung = []
    for n in ZEILENZAHLEN:
        zeilen = zeilen_fuer(n)
        A = K.Band(zeilen)
        werte = {}
        ergebnis = {}
        for weg in WEGE:
            if weg == "python" and n != ZEILENZAHLEN[0]:
                continue
            try:
                if K.waehlen(weg) != weg:
                    continue
                runden = 1 if weg == "python" else RUNDEN
                werte[weg] = zeit_ms(lambda: K.rechnen(buf, W, H, A, SCHWELLE), runden)
                ergebnis[weg] = zeilen_kopie(K.rechnen(buf, W, H, A, SCHWELLE), zeilen)
            except Exception as e:
                print("  %s bei %d Zeilen: Fehler %r" % (weg, n, e))
        schritt = max(1, (Y_UNTEN - Y_OBEN) // (len(zeilen) - 1))
        # Platz fuer jede Zeile, die suche10 abarbeitet (y = Y_UNTEN, Y_UNTEN - schritt, ... > Y_OBEN - 1).
        # Viper prueft keine Grenzen: zu klein waere ein Schreiben ueber das Ende hinaus.
        out = array("H", [0] * (3 * ((Y_UNTEN - (Y_OBEN - 1)) // schritt + 2)))

        def suchen():
            return suche10(buf, W, Y_UNTEN, Y_OBEN - 1, schritt, SUCHE10_SCHWELLE, SUCHE10_KONTRAST,
                           SUCHE10_START, out, SUCHE10_MASKE)
        werte["1.0-suche"] = zeit_ms(suchen, RUNDEN if ist_viper else 1)
        m = suchen()
        gefunden = sum(1 for i in range(m) for j in (1, 2) if out[3 * i + j] != KEINE)
        bezug = ergebnis.get("viper") or ergebnis.get("python")
        for weg, e in ergebnis.items():
            if bezug is not None and e != bezug:
                gleich = False
                print("  ANDERS: %s bei %d Zeilen" % (weg, n))
        if bezug is not None:
            karte = K.rechnen(buf, W, H, A, SCHWELLE)
            zaehlung.append((len(zeilen), kanten_zaehlen(karte, zeilen), gefunden))

        def f(weg):
            return ("%.2f" % werte[weg]) if weg in werte else "-"
        print("%6d | %9s | %14s | %6s | %8s | %9s" % (len(zeilen), f("sobel.mpy"), f("sobel.mpy band"), f("viper"),
                                                     f("python"), f("1.0-suche")))
    print("Ergebnis aller Sobel-Wege gleich: %s" % ("ja" if gleich else "NEIN (siehe oben)"))
    for nz, k, g in zaehlung:
        print("%d Zeilen: Sobel %d Kanten, 1.0-suche %d Kanten" % (nz, k, g))
    print("Viper:", V.STAND)
    print("fertig")


main()
