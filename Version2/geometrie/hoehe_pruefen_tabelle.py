"""Schreibt die Tabelle fuer Version2/kamera/hoehe_pruefen.py: Bodenabstand je Bildzeile (Spalte X_MITTE) fuer
mehrere Kamerahoehen aus der Familie gleich guter Loesungen in kamera_auto.json (alle sehen eine gerade Spur gleich,
unterscheiden sich aber darin, wie weit vorn jede Zeile liegt).

Aufruf: python hoehe_pruefen_tabelle.py [--kalibrierung kamera_auto.json] [--skript ../kamera/hoehe_pruefen.py]
"""
import argparse
import json
import os
import re
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "werkzeug"))
from aufnahme import SIMULATION, lade_main_1  # noqa: E402

sys.path.insert(0, SIMULATION)
from nxpsim.kamera_modell import KameraModell  # noqa: E402

ANFANG = "# --- TABELLE ANFANG"
ENDE = "# --- TABELLE ENDE ---"


def familien_modell(kal, f):
    """KameraModell eines Familienmitglieds; der Abstand zur Hinterachse spielt hier keine Rolle (d = 0)."""
    lens = kal["lens"]
    return KameraModell(f["fx"], f["fx"], f["cx"], lens["cy"], [f["k1"], 0.0, 0.0, 0.0], tuple(lens["resolution_px"]),
                        (0.0, 0.0, f["hoehe_mm"]), None, "Familie %.0f mm" % f["hoehe_mm"], f["pitch_deg"], 0.0,
                        f["roll_deg"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalibrierung", default=os.path.join(HIER, "kamera_auto.json"))
    ap.add_argument("--skript", default=os.path.join(HIER, "..", "kamera", "hoehe_pruefen.py"))
    a = ap.parse_args()
    kal = json.load(open(a.kalibrierung, encoding="utf-8"))
    M = lade_main_1()
    familie = sorted([f for f in kal["familie"] if 340.0 <= f["hoehe_mm"] <= 440.0], key=lambda f: f["hoehe_mm"])
    zeilen = list(range(M.Y_ENDE, M.Y_START + 1, 2))
    txt = open(a.skript, encoding="utf-8").read()
    x_mitte = int(re.search(r"^X_MITTE = (\d+)", txt, re.M).group(1))
    spalten = int(re.search(r"^SPALTEN = (\d+)", txt, re.M).group(1))
    hoehen, tabelle = [], []
    for f in familie:
        km = familien_modell(kal, f)
        # Das Skript mittelt die Spalten x_mitte - spalten ... x_mitte + spalten. Eine Kante quer auf dem Boden ist
        # im Bild leicht gebogen und geneigt (Linse, Rollwinkel): also fuer jeden Abstand y die mittlere Zeile ueber
        # diese Spalten nehmen und daraus Abstand je Zeile machen.
        ys = np.arange(80.0, 2600.0, 2.0)
        xs = np.linspace(-700.0, 700.0, 141)
        v_mittel = []
        for y in ys:
            u, v = km.boden_zu_bild(xs, np.full_like(xs, y))
            ok = np.isfinite(u) & np.isfinite(v)
            u, v = u[ok], v[ok]
            o = np.argsort(u)
            sp = np.arange(x_mitte - spalten, x_mitte + spalten + 1, dtype=float)
            v_mittel.append(float(np.mean(np.interp(sp, u[o], v[o]))))
        v_mittel = np.array(v_mittel)            # faellt mit y (weiter weg = weiter oben im Bild)
        if np.any(np.diff(v_mittel) >= 0):
            sys.exit("Zeile nicht eindeutig bei Hoehe %.0f" % f["hoehe_mm"])
        g = np.interp(np.array(zeilen, float), v_mittel[::-1], ys[::-1])
        hoehen.append(f["hoehe_mm"])
        tabelle.append([int(round(v)) for v in g])
    block = [ANFANG + " (erzeugt von Version2/geometrie/hoehe_pruefen_tabelle.py, nicht von Hand aendern) ---",
             "HOEHEN = (%s)" % ", ".join("%.0f.0" % h for h in hoehen),
             "ZEILE_0 = %d" % zeilen[0],
             "ZEILE_SCHRITT = 2",
             "ABSTAND = ("]
    for h, t in zip(hoehen, tabelle):
        block.append("    (  # %.0f mm" % h)
        for i in range(0, len(t), 16):
            block.append("        " + ", ".join(str(v) for v in t[i:i + 16]) + ",")
        block.append("    ),")
    block += [")",
              "TABELLE_ABSTAND_MM = %.1f      # Lage der Linse in der Tabelle von 2.0 (%s)" % (
                  kal["position_mm"]["d"], os.path.basename(a.kalibrierung)),
              "TABELLE_HOEHE_MM = %.1f" % kal["position_mm"]["z"],
              ENDE]
    i0, i1 = txt.index(ANFANG), txt.index(ENDE) + len(ENDE)
    open(a.skript, "w", encoding="utf-8").write(txt[:i0] + "\n".join(block) + txt[i1:])
    print("Tabelle fuer %d Hoehen (%s mm), Zeilen %d-%d in %s" % (
        len(hoehen), "/".join("%.0f" % h for h in hoehen), zeilen[0], zeilen[-1], a.skript))


if __name__ == "__main__":
    main()
