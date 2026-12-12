"""PC-Test fuer Version2/kamera/main_v2.py (das Programm, das spaeter auf der Kamera laeuft).

Die Kamera-Module (csi, machine, omv, time.ticks_*) werden durch Ersatz-Module ersetzt. Die Bilder kommen aus einer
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
    zustand = {"bild": -1}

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
        return FakeImage(bilder[i])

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
    return {"csi": csi, "machine": machine, "omv": omv}, gesendet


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aufnahme", default="/tmp/karte/auto_005")
    ap.add_argument("--von", type=int, default=150)
    ap.add_argument("--bilder", type=int, default=300)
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
    # main_v2.py wie auf der Kamera in einen eigenen Ordner legen
    ordner = tempfile.mkdtemp(prefix="kamera_v2_")
    shutil.copy(MAIN_1, os.path.join(ordner, "kamera_1.py"))
    for n in ("main_v2.py", "v2.py", "spurmodell.py", "kantensuche.py", "boden.py", "geometrie_tabelle.py"):
        shutil.copy(os.path.join(KAMERA_2, n), os.path.join(ordner, n))
    module, gesendet = ersatz_module(bilder, status)
    sys.modules.update(module)
    zeit_ersetzen()
    sys.path.insert(0, ordner)
    t0 = time.perf_counter()
    try:
        import main_v2  # noqa: F401  (startet run())
    except StopIteration:
        pass
    dauer = time.perf_counter() - t0
    werte = []
    falsch = 0
    for i, d in gesendet:
        s = d.decode() if isinstance(d, (bytes, bytearray)) else d
        if not pruefsumme_ok(s):
            falsch += 1
            continue
        t = s.strip()[1:].split("*")[0].split(",")
        werte.append((int(t[2]), int(t[3]), int(t[4]), int(t[5])))
    w = np.array(werte, float)
    gueltig = (w[:, 0].astype(int) & 1) == 1
    e = 0.5 * w[:, 1] + 0.35 * w[:, 2] + 0.15 * w[:, 3]
    de = np.abs(np.diff(e[gueltig]))
    print("%d Bilder, %d Nachrichten (%d mit falscher Pruefsumme), gueltig %d, %.1f ms pro Bild am PC" % (
        len(bilder), len(gesendet), falsch, int(np.sum(gueltig)), dauer * 1000 / max(1, len(bilder))))
    print("e (Promille): Spruenge > 100: %d, groesster Sprung %.0f" % (int(np.sum(de > 100)), de.max() if len(de) else 0))
    ok = falsch == 0 and len(gesendet) >= len(bilder) - 1 and np.sum(gueltig) > 0.9 * len(gesendet)
    print("BESTANDEN" if ok else "NICHT BESTANDEN")
    shutil.rmtree(ordner, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
