"""PC-Test fuer Version2/kamera/kantenbild.py: rechnen alle Wege Bit fuer Bit dasselbe Kantenbild?

Verglichen werden auf echten Bildern einer Aufnahme (Suchzeilen von 2.1 und Histogramm):
  - numpy (PC) gegen die Python-Fassung der Viper-Funktion (auf der Kamera der Ersatz, wenn sobel.mpy fehlt)
  - der Weg ueber sobel.mpy, hier mit sobel_ersatz.py (gleiche Aufrufe wie das Modul)
  - wahlweise der echte C-Code des anderen Teams: --sobel-quelle /pfad/sobel_core.c (wird mit gcc in einen
    temporaeren Ordner uebersetzt und per ctypes aufgerufen; der Quelltext liegt nicht in diesem Repo)
  - level() gegen sobel_ersatz.level (und gegen C)

Aufruf: python test_kantenbild.py [--aufnahme /tmp/karte/auto_005] [--bilder 40] [--sobel-quelle .../sobel_core.c]
"""
import argparse
import ctypes
import os
import subprocess
import sys
import tempfile
from array import array

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "Version2", "kamera"))
sys.path.insert(0, os.path.join(REPO, "Version2", "werkzeug"))
sys.path.insert(0, HIER)
import kantenbild as KB  # noqa: E402
import spurmodell as SM  # noqa: E402
import sobel_ersatz  # noqa: E402
import v2  # noqa: E402
from aufnahme import Aufnahme  # noqa: E402


def c_bibliothek(quelle):
    d = tempfile.mkdtemp(prefix="sobel_c_")
    so = os.path.join(d, "libsobel.so")
    subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", so, quelle], check=True)
    lib = ctypes.CDLL(so)
    lib.sobel_core_into_hist.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                         ctypes.c_void_p]
    lib.sobel_core_level.argtypes = [ctypes.c_void_p, ctypes.c_int]
    return lib


def mit_c(lib):
    def rechnen(buf, dst, w, A, thr, mit_hist):
        a, b = A.y0 * w, (A.y1 + 1) * w
        src = bytes(buf[a:b])
        aus = ctypes.create_string_buffer(b - a)
        h = (ctypes.c_uint32 * 64)()
        r = lib.sobel_core_into_hist(src, aus, w, A.y1 - A.y0 + 1, thr, ctypes.cast(h, ctypes.c_void_p))
        assert r == 0
        dst[a:b] = aus.raw
        if mit_hist:
            for i in range(64):
                KB.hist[i] = h[i]
    return rechnen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aufnahme", default="/tmp/karte/auto_005")
    ap.add_argument("--bilder", type=int, default=40)
    ap.add_argument("--sobel-quelle", default="", help="sobel_core.c des anderen Teams (optional)")
    a = ap.parse_args()
    A = Aufnahme(a.aufnahme)
    idx = A.indizes[::max(1, len(A.indizes) // a.bilder)][:a.bilder]
    band = KB.Band(list(range(v2.Y_START, v2.Y_ENDE - 1, -v2.ZEILEN_ABSTAND)))
    wege = {"numpy": KB._mit_numpy,
            "Python (Ersatz)": KB._mit_funktion(SM.uebersetzen(KB._SOBEL_SRC, "sobel_zeilen", False)[0])}
    KB._sobel[0] = sobel_ersatz
    wege["sobel.mpy (Ersatz)"] = KB._mit_sobel_mpy
    lib = None
    if a.sobel_quelle:
        lib = c_bibliothek(a.sobel_quelle)
        wege["C (sobel_core.c)"] = mit_c(lib)
    w, h = 320, 240
    ok = True
    abw = {k: 0 for k in wege}
    level_falsch = 0
    kanten_anteil = []
    for i in idx:
        img = A.bild(i)
        if img is None:
            continue
        buf = bytearray(np.ascontiguousarray(img, dtype=np.uint8).tobytes())
        for thr, mit_hist in ((200, True), (130, False), (0, True), (2040, False)):
            erg = {}
            for name, f in wege.items():
                dst = bytearray(w * h)
                for j in range(64):
                    KB.hist[j] = 0
                f(buf, dst, w, band, thr, mit_hist)
                K = np.frombuffer(dst, np.uint8).reshape(h, w)
                zeilen = band.alle if mit_hist else band.zeilen
                erg[name] = (K[list(zeilen), :].copy(), list(KB.hist) if mit_hist else None)
            ref = erg["numpy"]
            for name, e in erg.items():
                if not np.array_equal(e[0], ref[0]) or e[1] != ref[1]:
                    abw[name] += 1
            if mit_hist and thr == 200:
                kanten_anteil.append(float(np.mean(ref[0])))
                hh = array("I", ref[1])
                for p in (10, 50, 200, 1000):
                    l1 = KB.level(hh, p)
                    l2 = sobel_ersatz.level(hh, p)
                    l3 = lib.sobel_core_level(ctypes.cast((ctypes.c_uint32 * 64)(*hh), ctypes.c_void_p), p) \
                        if lib else l1
                    if not (l1 == l2 == l3):
                        level_falsch += 1
    print("%d Bilder aus %s, %d Suchzeilen (Band %d-%d), Kantenanteil bei Schwelle 200: %.1f %%" % (
        len(idx), a.aufnahme, len(band.zeilen), band.y0, band.y1, 100 * float(np.mean(kanten_anteil))))
    for name, n in abw.items():
        print("  %-20s %s" % (name, "gleich" if n == 0 else "WEICHT AB (%d Faelle)" % n))
        ok = ok and n == 0
    print("  level(): %s" % ("gleich" if level_falsch == 0 else "WEICHT AB (%d)" % level_falsch))
    ok = ok and level_falsch == 0
    if not a.sobel_quelle:
        print("  (C-Code nicht verglichen: --sobel-quelle /pfad/sobel_core.c)")
    print("BESTANDEN" if ok else "NICHT BESTANDEN")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
