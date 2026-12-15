"""Erzeugt die Geometrie-Tabelle fuer die Kamera (Version 2.0): Bildpunkt -> Bodenpunkt ohne numpy.

Fuer jede ausgewertete Bildzeile v (Y_START bis Y_ENDE, Schritt SCHRITT) stehen x und y alle
RASTER Pixel in der Tabelle, dazwischen wird linear gerechnet:
    x(u) = Querlage in mm (+ = rechts von der Fahrzeugmitte),  y(u) = Abstand vor der Hinterachse in mm
Polynome waren an den fernen Zeilen bis 14 cm daneben, das Raster ist genauer und einfacher.
Grundlage ist eine Kalibrierung im pose.json-Format (kamera_auto.json: aus Aufnahmen, Hoehe und Abstand gemessen).
Das Ergebnis ist eine kleine Python-Datei, die auch auf der Kamera (MicroPython) laeuft.

Aufruf: python tabelle_erzeugen.py [--kalibrierung datei.json] [--aus ../kamera/geometrie_tabelle.py]
"""
import argparse
import datetime
import json
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "werkzeug"))
from aufnahme import SIMULATION, lade_main_1  # noqa: E402

sys.path.insert(0, SIMULATION)
from nxpsim.kamera_modell import KameraModell  # noqa: E402

RASTER = 8          # Pixel zwischen zwei Tabellenwerten
KEIN_WERT = 32767   # Bildpunkt sieht keinen Boden (ueber dem Horizont / sehr weit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalibrierung", default=os.path.join(HIER, "kamera_auto.json"))
    ap.add_argument("--aus", default=os.path.join(HIER, "..", "kamera", "geometrie_tabelle.py"))
    a = ap.parse_args()
    km = KameraModell.aus_kalibrierung(a.kalibrierung)
    M = lade_main_1()
    stuetz = np.arange(0, 320 + RASTER, RASTER, dtype=float)
    stuetz[-1] = 319.0
    fein = np.arange(0, 320, dtype=float)
    zeilen = []
    max_fehler = 0.0
    for v in range(M.Y_START, M.Y_ENDE, -M.SCHRITT):
        xs, ys = km.bild_zu_boden(stuetz, np.full_like(stuetz, float(v)))
        gueltig = np.isfinite(xs) & np.isfinite(ys) & (ys < 4000.0) & (np.abs(xs) < 3000.0)
        xs = np.where(gueltig, xs, KEIN_WERT)
        ys = np.where(gueltig, ys, KEIN_WERT)
        # Pruefung: lineare Interpolation gegen das Modell, nur wo die Spur liegen kann
        xf, yf = km.bild_zu_boden(fein, np.full_like(fein, float(v)))
        i = np.minimum((fein // RASTER).astype(int), len(stuetz) - 2)
        w = (fein - stuetz[i]) / (stuetz[i + 1] - stuetz[i])
        beide = gueltig[i] & gueltig[i + 1]
        xi = xs[i] * (1 - w) + xs[i + 1] * w
        yi = ys[i] * (1 - w) + ys[i + 1] * w
        pruef = beide & np.isfinite(xf) & (np.abs(xf) < 1200.0) & (yf < 2500.0)
        fe = float(np.max(np.hypot(xi[pruef] - xf[pruef], yi[pruef] - yf[pruef]))) if np.any(pruef) else 0.0
        max_fehler = max(max_fehler, fe)
        zeilen.append((v, [int(round(x)) for x in xs], [int(round(y)) for y in ys], fe))
    with open(a.kalibrierung, encoding="utf-8") as f:
        kal = json.load(f)
    with open(a.aus, "w", encoding="utf-8") as f:
        f.write('"""Geometrie-Tabelle fuer Version 2.0 (erzeugt von Version2/geometrie/tabelle_erzeugen.py).\n\n')
        f.write("Kalibrierung: %s\n" % os.path.basename(a.kalibrierung))
        f.write("Hinweis: %s\n" % kal.get("hinweis", ""))
        f.write("Erzeugt: %s. Groesster Fehler der Interpolation (|x| < 1,2 m, y < 2,5 m): %.1f mm.\n" % (
            datetime.date.today().isoformat(), max_fehler))
        f.write("Je Zeile v: (x-Werte, y-Werte) in mm bei u = 0, %d, %d, ... , 319; %d = kein Boden.\n" % (
            RASTER, 2 * RASTER, KEIN_WERT))
        f.write('Zwischen zwei Werten linear rechnen."""\n\n')
        f.write("HOEHE_MM = %.1f\n" % kal["position_mm"]["z"])
        # Gegenrichtung (Boden -> Bild) fuer die gezielte Kantensuche: Lage, Drehung und Linse der Kamera
        R = [float(v) for v in np.asarray(km.R).ravel()]
        C = [float(v) for v in np.asarray(km.C).ravel()]
        K = np.asarray(km.K)
        D = [float(v) for v in np.asarray(km.D).ravel()]
        f.write("# Boden -> Bild: P = R (Punkt - C), Fischauge (OpenCV): th = atan(r), th_d = th (1 + k1 th^2 + ...)\n")
        f.write("KAMERA_R = (%s)\n" % ", ".join("%.9f" % v for v in R))
        f.write("KAMERA_C = (%s)\n" % ", ".join("%.3f" % v for v in C))
        f.write("KAMERA_F = (%.6f, %.6f)\n" % (K[0, 0], K[1, 1]))
        f.write("KAMERA_MITTE = (%.6f, %.6f)\n" % (K[0, 2], K[1, 2]))
        f.write("KAMERA_K = (%s)\n" % ", ".join("%.9f" % v for v in D))
        f.write("RASTER = %d\nKEIN_WERT = %d\n" % (RASTER, KEIN_WERT))
        f.write("ZEILEN = {\n")
        for v, xs, ys, _fe in zeilen:
            f.write("    %d: ((%s),\n          (%s)),\n" % (v, ",".join(str(x) for x in xs), ",".join(str(y) for y in ys)))
        f.write("}\n")
    print("Tabelle mit %d Zeilen geschrieben: %s (groesster Fehler %.1f mm)" % (len(zeilen), os.path.abspath(a.aus), max_fehler))


if __name__ == "__main__":
    main()
