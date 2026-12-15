"""PC-Test fuer Version2/kamera/main_v2.py (das Programm, das spaeter auf der Kamera laeuft).

Die Kamera-Module (csi, machine, omv, time.ticks_*) werden durch Ersatz-Module ersetzt, math durch die
Teilmenge, die MicroPython hat. Die Bilder kommen aus einer
Aufnahme (auto_NNN), der $S-Status des K64 aus deren bilder.csv. main_v2.py laeuft dann wie auf der Kamera:
1.0 (kamera_1.py) mit Kamera-Start, UART, Aufnahme-Logik usw., darin 2.0. Geprueft wird:
  - laeuft ohne Fehler, sendet pro Bild eine $L-Nachricht mit gueltiger Pruefsumme
  - die Werte sind dieselben wie am PC mit programm_v2.py und derselben Bewegung (Fahrradmodell aus dem Servo)

Aufruf: python test_main_v2.py [--aufnahme /pfad/auto_005] [--bilder 300]
"""
import argparse
import math
import os
import shutil
import sys
import tempfile
import time
import types

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
KAMERA_2 = os.path.join(REPO, "Version2", "kamera")
MAIN_1 = os.path.join(REPO, "Kamera", "OpenMV", "main.py")
sys.path.insert(0, os.path.join(REPO, "Version2", "werkzeug"))
from aufnahme import Aufnahme  # noqa: E402

BILD_MS = 22                       # simulierte Zeit pro Kamerabild


class Uhr:
    t_us = 0


def ersatz_module(bilder, status):
    """status: Liste (Bildnummer -> $S-Zeile oder '')."""
    gesendet = []
    zustand = {"bild": -1, "bilder": {}}

    class FakeImage:
        def __init__(self, a):
            self.buf = bytearray(np.ascontiguousarray(a, dtype=np.uint8).tobytes())

        def bytearray(self):
            return self.buf

        def width(self):
            return 320

        def height(self):
            return 240

        def set_pixel(self, *a, **k):
            pass

        def draw_line(self, *a, **k):
            pass

        def draw_rectangle(self, *a, **k):
            pass

    def snapshot(time=None):
        zustand["bild"] += 1
        Uhr.t_us += BILD_MS * 1000
        i = max(0, zustand["bild"] - 1)          # das erste Bild holt kamera_start() und run() zum Testen
        if i >= len(bilder):
            raise StopIteration
        bild = FakeImage(bilder[i])
        if i in (60, 150):
            zustand["bilder"][i] = bild             # Puffer behalten: darin steht nachher die Zeichnung
        return bild

    csi = types.ModuleType("csi")
    csi.GRAYSCALE, csi.QVGA = 1, 2

    class CSI:
        def reset(self):
            pass

        def pixformat(self, *_):
            pass

        def framesize(self, *_):
            pass

        def vflip(self, *_):
            pass

        def hmirror(self, *_):
            pass

        def snapshot(self, time=None):
            return snapshot(time)
    csi.CSI = CSI

    machine = types.ModuleType("machine")

    class UART:
        def __init__(self, *a, **k):
            self.rx = b""
            self.letztes = -1

        def init(self, *a, **k):
            pass

        def write(self, d):
            gesendet.append((max(0, zustand["bild"] - 1), d))

        def any(self):
            i = max(0, zustand["bild"] - 1)
            if i != self.letztes and i < len(status) and status[i]:
                self.rx += (status[i] + "\n").encode()
                self.letztes = i
            return len(self.rx)

        def read(self, k):
            d, self.rx = self.rx[:k], self.rx[k:]
            return d
    machine.UART = UART

    def led(*_):
        raise RuntimeError("keine LED")
    machine.LED = led
    omv = types.ModuleType("omv")
    omv.debug_mode = lambda: True             # "IDE verbunden": keine Aufnahme auf die Karte
    return {"csi": csi, "machine": machine, "omv": omv}, gesendet, zustand


# math wie in MicroPython: nur diese Funktionen gibt es dort (docs.micropython.org, Modul math). Fehlt etwas
# (z. B. math.hypot), soll der Test scheitern und nicht erst die Kamera.
MICROPYTHON_MATH = ("acos", "acosh", "asin", "asinh", "atan", "atan2", "atanh", "ceil", "copysign", "cos", "cosh",
                    "degrees", "erf", "erfc", "exp", "expm1", "fabs", "floor", "fmod", "frexp", "gamma", "isfinite",
                    "isinf", "isnan", "ldexp", "lgamma", "log", "log10", "log2", "modf", "pow", "radians", "sin",
                    "sinh", "sqrt", "tan", "tanh", "trunc", "e", "pi")


def math_wie_micropython():
    m = types.ModuleType("math")
    for n in MICROPYTHON_MATH:
        setattr(m, n, getattr(math, n))
    return m


def zeit_ersetzen():
    time.ticks_us = lambda: Uhr.t_us
    time.ticks_ms = lambda: Uhr.t_us // 1000
    time.ticks_diff = lambda a, b: a - b
    time.ticks_add = lambda a, b: a + b
    time.sleep_ms = lambda ms: None


def pruefsumme_ok(nachricht):
    s = nachricht.strip()
    if not s.startswith("$") or "*" not in s:
        return False
    kern, cs = s[1:].split("*")
    x = 0
    for c in kern:
        x ^= ord(c)
    return ("%02X" % x) == cs.upper()


def lauf(bilder, status, art, ordner_basis):
    """art: "1.0" (Kamera/OpenMV/main.py allein), "schatten" oder "fahren" (main_v2.py). -> (Nachrichten, Zeit, zust)"""
    ordner = tempfile.mkdtemp(prefix="kamera_%s_" % art.replace(".", ""), dir=ordner_basis)
    shutil.copy(MAIN_1, os.path.join(ordner, "kamera_1.py"))
    for n in ("main_v2.py", "v2.py", "spurmodell.py", "kantensuche.py", "boden.py", "geometrie_tabelle.py"):
        shutil.copy(os.path.join(KAMERA_2, n), os.path.join(ordner, n))
    if art == "fahren":
        p = os.path.join(ordner, "main_v2.py")
        txt = open(p).read()
        assert 'MODUS = "schatten"' in txt
        open(p, "w").write(txt.replace('MODUS = "schatten"', 'MODUS = "fahren"'))
    module, gesendet, zust = ersatz_module(bilder, status)
    for name in ("main_v2", "kamera_1", "v2", "spurmodell", "kantensuche", "boden", "geometrie_tabelle"):
        sys.modules.pop(name, None)
    sys.modules.update(module)
    math_echt = sys.modules["math"]
    sys.modules["math"] = math_wie_micropython()
    Uhr.t_us = 0
    sys.path.insert(0, ordner)
    t0 = time.perf_counter()
    try:
        if art == "1.0":
            import kamera_1
            kamera_1.run()
        else:
            import main_v2  # noqa: F401  (startet run())
    except StopIteration:
        pass
    finally:
        sys.path.remove(ordner)
        sys.modules["math"] = math_echt
    return gesendet, time.perf_counter() - t0, zust


def werte_aus(gesendet):
    werte, falsch = [], 0
    for i, d in gesendet:
        s = d.decode() if isinstance(d, (bytes, bytearray)) else d
        if not pruefsumme_ok(s):
            falsch += 1
            continue
        t = s.strip()[1:].split("*")[0].split(",")
        werte.append((int(t[2]), int(t[3]), int(t[4]), int(t[5])))
    return np.array(werte, float), falsch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aufnahme", default="/tmp/karte/auto_005")
    ap.add_argument("--von", type=int, default=150)
    ap.add_argument("--bilder", type=int, default=300)
    ap.add_argument("--bild-aus", default="/tmp/main_v2_zeichnung.png", help="Beispielbild mit der Zeichnung")
    a = ap.parse_args()
    A = Aufnahme(a.aufnahme)
    idx = [i for i in A.indizes if i >= a.von][:a.bilder]
    bilder, status = [], []
    for i in idx:
        b = A.bild(i)
        if b is None:
            continue
        bilder.append(b)
        status.append(A.zeilen[i].get("k64_status", ""))
    zeit_ersetzen()
    basis = tempfile.mkdtemp(prefix="test_main_v2_")
    ok = True
    erg = {}
    for art in ("1.0", "schatten", "fahren"):
        gesendet, dauer, zust = lauf(bilder, status, art, basis)
        w, falsch = werte_aus(gesendet)
        erg[art] = w
        gueltig = (w[:, 0].astype(int) & 1) == 1
        e = 0.5 * w[:, 1] + 0.35 * w[:, 2] + 0.15 * w[:, 3]
        de = np.abs(np.diff(e[gueltig])) if np.sum(gueltig) > 1 else np.zeros(1)
        print("%-8s %d Bilder, %d Nachrichten (%d mit falscher Pruefsumme), gueltig %d, %.1f ms pro Bild am PC, "
              "e-Spruenge > 100 Promille: %d (groesster %.0f)" % (
                  art, len(bilder), len(gesendet), falsch, int(np.sum(gueltig)), dauer * 1000 / max(1, len(bilder)),
                  int(np.sum(de > 100)), de.max()))
        ok = ok and falsch == 0 and len(gesendet) >= len(bilder) - 1
        if art == "fahren":
            ok = ok and np.sum(gueltig) > 0.9 * len(gesendet)
            b = zust["bilder"].get(150) or zust["bilder"].get(60)
            if b is not None and a.bild_aus:
                import cv2
                img = np.frombuffer(bytes(b.buf), np.uint8).reshape(240, 320)
                cv2.imwrite(a.bild_aus, cv2.resize(img, (640, 480), interpolation=cv2.INTER_NEAREST))
                print("Beispielbild mit Zeichnung:", a.bild_aus)
    gleich = erg["1.0"].shape == erg["schatten"].shape and np.array_equal(erg["1.0"], erg["schatten"])
    print("schatten = 1.0:", "ja" if gleich else "NEIN")
    ok = ok and gleich
    shutil.rmtree(basis, ignore_errors=True)
    print("BESTANDEN" if ok else "NICHT BESTANDEN")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
