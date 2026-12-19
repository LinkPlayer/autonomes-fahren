"""Erzeugt Kamera/kamera_geometrie.py aus kamera_auto.json (3.0).

kamera_geometrie.py enthaelt nur Zahlen: Brennweite, Bildmitte und Verzeichnung (Fischauge) fuer 320 x 240, dazu Lage
(C, mm) und Drehung (R, Auto -> Kamera) der Kamera. Daraus rechnet Kamera/boden.py Bildpunkt <-> Boden (mm), auf der
Kamera und am PC gleich. Umgerechnet wird mit dem Kameramodell der Simulation (wie bisher die Tabelle von 2.0).

Aufruf (aus dem Repo-Ordner):  python PC/Kalibrierung/geometrie_erzeugen.py [--kalibrierung datei.json]
Nach jeder neuen Kalibrierung neu erzeugen und mit einchecken.
"""
import argparse
import datetime
import json
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "PC", "Simulation"))
from nxpsim.kamera_modell import KameraModell  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalibrierung", default=os.path.join(HIER, "kamera_auto.json"))
    ap.add_argument("--aus", default=os.path.join(REPO, "Kamera", "kamera_geometrie.py"))
    a = ap.parse_args()
    km = KameraModell.aus_kalibrierung(a.kalibrierung)
    with open(a.kalibrierung, encoding="utf-8") as f:
        kal = json.load(f)
    K, D, C, R = km.K, km.D.ravel(), km.C, km.R
    zeilen = [
        '"""Geometrie der Kamera am Auto (erzeugt von PC/Kalibrierung/geometrie_erzeugen.py, nicht von Hand aendern).',
        "",
        "Kalibrierung: %s (%s)" % (os.path.basename(a.kalibrierung), kal.get("erstellt", "?")),
        "Erzeugt: %s" % datetime.date.today().isoformat(),
        "Koordinaten am Boden: x quer (+ rechts), y vor der Hinterachse, z nach oben, alles in mm.",
        "Kamera: X_kamera = R (X_auto - C); Fischauge wie OpenCV: th = atan(r), th_d = th (1 + k1 th^2 + ...).",
        '"""',
        "",
        "BREITE, HOEHE = 320, 240",
        "F = (%.6f, %.6f)" % (K[0, 0], K[1, 1]),
        "MITTE = (%.6f, %.6f)" % (K[0, 2], K[1, 2]),
        "K = (%s)" % ", ".join("%.9f" % v for v in D),
        "C = (%.3f, %.3f, %.3f)" % tuple(C),
        "R = (%s)" % ", ".join("%.9f" % v for v in R.ravel()),
        "",
    ]
    with open(a.aus, "w", encoding="utf-8") as f:
        f.write("\n".join(zeilen))
    print("geschrieben:", os.path.relpath(a.aus, REPO))


if __name__ == "__main__":
    main()
