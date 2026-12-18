# viper_test.py - Kamera-Check fuer unseren Linien-Code (OpenMV Cam RT1062)
#
# Was es prueft:
#   1. Firmware-Version und welche Kamera-API es gibt (neues "csi" oder altes "sensor")
#   2. ob die Kamera schnellen Maschinencode aus Python erzeugen kann
#      (@micropython.native und @micropython.viper) - dann brauchen wir KEINE eigene Firmware
#   3. wie lange eine Zeilen-Suche nach den Streckenraendern pro Bild dauert
#
# Benutzung: in der OpenMV IDE oeffnen, Kamera verbinden, Run druecken.
# Nach ca. 20 Sekunden steht "FERTIG" im Terminal. Den ganzen Terminal-Text an Claude schicken.
# Die Kamera darf dabei auf irgendetwas zeigen (am besten auf die Strecke).

import time
import micropython
from array import array

print("=" * 50)

# ---------------------------------------------------------------- 1. Firmware
try:
    import omv
    print("Firmware:", omv.version_string())
    try:
        print("Board:", omv.board_type(), omv.board_id())
    except Exception:
        pass
except Exception as e:
    print("omv-Modul nicht lesbar:", e)
try:
    import os
    print("System:", os.uname())
except Exception:
    pass

# ---------------------------------------------------------------- Kamera starten
W, H = 320, 240
snap = None
try:
    import csi
    cam = csi.CSI()
    cam.reset()
    cam.pixformat(csi.GRAYSCALE)
    cam.framesize(csi.QVGA)
    cam.snapshot(time=1500)
    snap = cam.snapshot
    print("Kamera-API: csi (neu)")
except Exception as e:
    print("csi nicht nutzbar (", e, ") -> versuche sensor")
    import sensor
    sensor.reset()
    sensor.set_pixformat(sensor.GRAYSCALE)
    sensor.set_framesize(sensor.QVGA)
    sensor.skip_frames(time=1500)
    snap = sensor.snapshot
    print("Kamera-API: sensor (alt)")

img = snap()
print("Bildgroesse:", img.width(), "x", img.height())
try:
    buf = img.bytearray()
    print("img.bytearray(): ok,", len(buf), "Bytes")
except Exception as e:
    print("img.bytearray() geht nicht:", e)
    raise

# ---------------------------------------------------------------- Zeilensuche (reines Python)
# Von unten nach oben: pro Zeile ab der letzten Mitte nach links und rechts bis zur
# ersten starken Helligkeitsaenderung suchen, Mitte merken (wie das nxpcup-Modul 2025).
Y_START, Y_END, STEP, THR = 230, 60, 2, 25


def scan_py(buf, w, y_start, y_end, step, thr, out):
    center = w >> 1
    n = 0
    y = y_start
    while y > y_end:
        row = y * w
        x = center
        left = 0
        while x > 2:
            d = buf[row + x] - buf[row + x - 2]
            if d > thr or d < -thr:
                left = x
                break
            x -= 1
        x = center
        right = w - 1
        while x < w - 3:
            d = buf[row + x + 2] - buf[row + x]
            if d > thr or d < -thr:
                right = x
                break
            x += 1
        center = (left + right) >> 1
        out[n] = center
        n += 1
        y -= step
    return n


# Gleiche Funktion als @micropython.native und als @micropython.viper.
# Wird per exec() angelegt, damit das Skript auch ohne diese Funktionen weiterlaeuft.
NATIVE_SRC = """
@micropython.native
def scan_nat(buf, w, y_start, y_end, step, thr, out):
    center = w >> 1
    n = 0
    y = y_start
    while y > y_end:
        row = y * w
        x = center
        left = 0
        while x > 2:
            d = buf[row + x] - buf[row + x - 2]
            if d > thr or d < -thr:
                left = x
                break
            x -= 1
        x = center
        right = w - 1
        while x < w - 3:
            d = buf[row + x + 2] - buf[row + x]
            if d > thr or d < -thr:
                right = x
                break
            x += 1
        center = (left + right) >> 1
        out[n] = center
        n += 1
        y -= step
    return n
"""

VIPER_SRC = """
@micropython.viper
def scan_vp(buf, w: int, y_start: int, y_end: int, step: int, thr: int, out) -> int:
    p = ptr8(buf)
    o = ptr16(out)
    center = w >> 1
    n = 0
    y = y_start
    while y > y_end:
        row = y * w
        x = center
        left = 0
        while x > 2:
            d = int(p[row + x]) - int(p[row + x - 2])
            if d > thr or d < 0 - thr:
                left = x
                break
            x -= 1
        x = center
        right = w - 1
        while x < w - 3:
            d = int(p[row + x + 2]) - int(p[row + x])
            if d > thr or d < 0 - thr:
                right = x
                break
            x += 1
        center = (left + right) >> 1
        o[n] = center
        n += 1
        y -= step
    return n
"""

funcs = [("Python", scan_py)]
for name, src, fname in (("native", NATIVE_SRC, "scan_nat"), ("viper", VIPER_SRC, "scan_vp")):
    g = {"micropython": micropython}
    try:
        exec(src, g)
        funcs.append((name, g[fname]))
        print("@micropython." + name + ": verfuegbar")
    except Exception as e:
        print("@micropython." + name + ": NICHT verfuegbar (", e, ")")

# ---------------------------------------------------------------- Messen
FRAMES = 40
out = array("H", [0] * 200)

t0 = time.ticks_ms()
for _ in range(FRAMES):
    img = snap()
t_cap = time.ticks_diff(time.ticks_ms(), t0) / FRAMES
print("nur Bild aufnehmen: %.1f ms/Bild (%.0f Bilder/s)" % (t_cap, 1000 / max(t_cap, 0.1)))

results = {}
for name, fn in funcs:
    total_us = 0
    n = 0
    for _ in range(FRAMES):
        img = snap()
        buf = img.bytearray()
        t = time.ticks_us()
        n = fn(buf, W, Y_START, Y_END, STEP, THR, out)
        total_us += time.ticks_diff(time.ticks_us(), t)
    ms = total_us / FRAMES / 1000
    results[name] = ms
    print("%-7s Zeilensuche (%d Zeilen): %.2f ms/Bild, Mitte unten = %d px" % (name, n, ms, out[0]))

# Gegenprobe: liefern alle Varianten dasselbe?
img = snap()
buf = img.bytearray()
ref = None
for name, fn in funcs:
    o = array("H", [0] * 200)
    n = fn(buf, W, Y_START, Y_END, STEP, THR, o)
    vals = list(o[:n])
    if ref is None:
        ref = vals
    print(name, "gleich wie Python:", vals == ref)

print("FERTIG")
print("=" * 50)
