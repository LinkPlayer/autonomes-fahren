"""Test des Spurmodells mit kuenstlichen Kanten (ohne Kamera, ohne Simulation).

Eine Strecke aus Geraden und Kreisboegen, das Auto faehrt mit Schlangenlinie die Mittellinie entlang.
Pro Bild: Kanten in Zeilen 200 ... 1300 mm vor der Hinterachse (wie der Scanner), mit Rauschen,
Aussetzern und falschen Kanten. Verglichen werden d, th, Kruemmung und die Zielpunkte mit der Wahrheit.

Aufruf: python test_spurmodell.py [--kreuzung] [--ohne-bewegung] [--bild]
"""
import argparse
import math
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "kamera"))
import spurmodell as SM  # noqa: E402


def strecke(teile, ds=5.0):
    """Mittellinie aus ("g", L) und ("k", R, grad) (+grad = links). Liefert x, y, psi (Welt, psi gegen x-Achse)."""
    x, y, p = 0.0, 0.0, math.pi / 2
    X, Y, PS, K = [x], [y], [p], [0.0]
    for t in teile:
        if t[0] == "g":
            n = int(t[1] / ds)
            for _ in range(n):
                x += ds * math.cos(p)
                y += ds * math.sin(p)
                X.append(x); Y.append(y); PS.append(p); K.append(0.0)
        else:
            R, grad = t[1], t[2]
            L = abs(math.radians(grad)) * R
            n = int(L / ds)
            k = (1 if grad > 0 else -1) / R
            for _ in range(n):
                p += ds * k
                x += ds * math.cos(p)
                y += ds * math.sin(p)
                X.append(x); Y.append(y); PS.append(p); K.append(k)
    return np.array(X), np.array(Y), np.array(PS), np.array(K)


def ins_auto(pose, X, Y):
    x0, y0, psi = pose
    dx, dy = X - x0, Y - y0
    return dx * math.sin(psi) - dy * math.cos(psi), dx * math.cos(psi) + dy * math.sin(psi)


def kanten_fuer(pose, ST, rng, kreuzung=None, rauschen=True):
    X, Y, PS, _ = ST
    xs, ys = ins_auto(pose, X, Y)
    nx, ny = -np.sin(PS), np.cos(PS)          # Weltnormale nach links
    kanten = []
    zeilen = [200 + 12 * i + 0.35 * i * i for i in range(45)]
    zeilen = [z for z in zeilen if z < 1350]
    linien = []
    for seite in (-1, 1):
        LX = X + nx * (-seite) * SM.HALB       # seite -1 = links: in Weltnormale nach links verschieben
        LY = Y + ny * (-seite) * SM.HALB
        linien.append((seite, ins_auto(pose, LX, LY)))
    if kreuzung is not None:
        cx, cy, cpsi = kreuzung
        t = np.arange(-1500, 1500, 5.0)
        for off in (-1, 1):
            KX = cx + t * math.cos(cpsi) - off * SM.HALB * math.sin(cpsi)
            KY = cy + t * math.sin(cpsi) + off * SM.HALB * math.cos(cpsi)
            linien.append((0, ins_auto(pose, KX, KY)))
    for z in zeilen:
        breite = 0.9 * z + 150.0
        for seite, (lx, ly) in linien:
            # Schnitt der Linie mit der Zeile y = z (alle Schnitte, nur in der Naehe der Strecke vor dem Auto)
            s = np.sign(ly - z)
            idx = np.where(s[:-1] * s[1:] < 0)[0]
            for i in idx:
                f = (z - ly[i]) / (ly[i + 1] - ly[i])
                xx = lx[i] + f * (lx[i + 1] - lx[i])
                if abs(xx) > breite:
                    continue
                if rauschen:
                    if rng.random() < 0.05:
                        continue                                   # Aussetzer
                    xx += rng.normal(0, SM.sigma_messung(z) * 0.7)
                kanten.append((float(xx), float(z), -1 if xx < 0 else 1) if seite == 0 else (float(xx), float(z), seite))
        if rauschen and rng.random() < 0.03:
            kanten.append((float(rng.uniform(-breite, breite)), float(z), 1))   # Stoerkante
    # ohne Kreuzung: Kanten im Bereich der Kreuzung fehlen nicht; mit Kreuzung: dort Luecke in der eigenen Spur
    return kanten


def wahr_ziel(pose, ST, i_auto, L, faktor=1.2):
    X, Y, _, _ = ST
    x0, y0, _ = pose
    s = 0.0
    for j in range(i_auto, len(X) - 1):
        s += math.hypot(X[j + 1] - X[j], Y[j + 1] - Y[j])
        if math.hypot(X[j + 1] - x0, Y[j + 1] - y0) >= L or s >= faktor * L:
            xa, ya = ins_auto(pose, np.array([X[j + 1]]), np.array([Y[j + 1]]))
            return float(xa[0]), float(ya[0])
    return None


def lauf(teile, kreuzung_bei=None, ohne_bewegung=False, schritt=40.0, seed=1, bild=False):
    rng = np.random.default_rng(seed)
    ST = strecke(teile)
    X, Y, PS, K = ST
    S = np.concatenate([[0], np.cumsum(np.hypot(np.diff(X), np.diff(Y)))])
    G = SM.Spurmodell()
    pose_alt = None
    fehler = {"d": [], "th": [], "kap": [], "nah": [], "mitte": [], "fern": []}
    spruenge = []
    letzte = None
    kreuzung = None
    if kreuzung_bei is not None:
        j = int(np.searchsorted(S, kreuzung_bei))
        kreuzung = (X[j], Y[j], PS[j] + math.radians(70))
    s_auto = 0.0
    zeilen = []
    while s_auto < S[-1] - 2200:
        j = int(np.searchsorted(S, s_auto))
        d_wahr = 60.0 * math.sin(s_auto / 700.0)
        th_wahr = 60.0 / 700.0 * math.cos(s_auto / 700.0)    # Auto schwenkt mit der Schlangenlinie
        nxl, nyl = -math.sin(PS[j]), math.cos(PS[j])
        x0 = X[j] - nxl * d_wahr                          # d + = rechts der Mitte
        y0 = Y[j] - nyl * d_wahr
        psi = PS[j] - th_wahr
        pose = (x0, y0, psi)
        if pose_alt is not None and not ohne_bewegung:
            ds = math.hypot(x0 - pose_alt[0], y0 - pose_alt[1])
            G.vorhersagen(ds, psi - pose_alt[2])
        elif pose_alt is not None:
            G.vorhersagen(None, None)
        pose_alt = pose
        G.messen(kanten_fuer(pose, ST, rng, kreuzung))
        if G.q is not None:
            # Wahrheit: d, th (Spur gegen Auto, + = rechts), Kruemmung am Fusspunkt (+ = rechts)
            fehler["d"].append(G.q[0] - d_wahr)
            fehler["th"].append(math.degrees(G.q[1] + th_wahr))   # th_wahr: Auto gegen Spur, + = Auto nach rechts gedreht
            fehler["kap"].append((G.kruemmung(0.0) - (-K[j])) * 1000.0)
            werte = []
            for name, L in (("nah", 299.0), ("mitte", 483.0), ("fern", 951.0)):
                z = G.zielpunkt(L)
                w = wahr_ziel(pose, ST, j, L)
                if z and w:
                    fehler[name].append(z[0] - w[0])
                werte.append(z[0] - w[0] if (z and w) else np.nan)     # Spruenge des Fehlers zaehlen
            if letzte is not None:
                spruenge.append(np.abs(np.array(werte) - np.array(letzte)))
            letzte = werte
            zeilen.append((s_auto, G.q[0], d_wahr, G.kruemmung(0.0) * 1000, -K[j] * 1000, G.angenommen, G.abgelehnt))
        s_auto += schritt
    erg = {k: (float(np.median(np.abs(v))), float(np.percentile(np.abs(v), 95))) for k, v in fehler.items() if v}
    sp = np.array(spruenge)
    erg["spruenge_25"] = [int(np.sum(sp[:, i] > 25)) for i in range(3)] if len(sp) else None
    erg["neustarts"] = G.neustarts
    erg["bilder"] = len(zeilen)
    return erg, zeilen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ohne-bewegung", action="store_true")
    a = ap.parse_args()
    faelle = {
        "gerade": [("g", 4000)],
        "kurve_links": [("g", 1200), ("k", 475, 180), ("g", 2500)],
        "s_kurve": [("g", 1000), ("k", 475, 90), ("k", 475, -90), ("g", 2500)],
        "acht_kreuzung": [("g", 3000), ("k", 475, 90), ("g", 2500)],
    }
    for name, teile in faelle.items():
        erg, _ = lauf(teile, kreuzung_bei=1500.0 if "kreuzung" in name else None, ohne_bewegung=a.ohne_bewegung)
        print("%-14s Bilder %3d Neustarts %d Spruenge des Fehlers >25mm %s" % (name, erg["bilder"], erg["neustarts"], erg["spruenge_25"]))
        for k in ("d", "th", "kap", "nah", "mitte", "fern"):
            if k in erg:
                einheit = {"th": "Grad", "kap": "1/m"}.get(k, "mm")
                print("    %-6s Median %7.2f  95%% %7.2f %s" % (k, erg[k][0], erg[k][1], einheit))


if __name__ == "__main__":
    main()
