"""Prueft mit der Simulation, ob main.py die gedruckte A4-Strecke (teststrecke_a4.py) richtig sieht.

Boden = Holz, darauf Reihen aus je 2 Blaettern A4 quer (1 cm Ueberlappung), Linien 2 cm,
aussen 55 cm, Luecken in den Linien an den Blattgrenzen (Druckrand), schwache Naehte.
Das Kamerabild wird mit dem Kameramodell der Simulation berechnet (Standardwerte).

    python pruefe_mit_simulation.py
"""
import math
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "PC", "Simulation"))
import numpy as np
from nxpsim.kamera_modell import KameraModell
from nxpsim.kamera_algo import KameraAlgo, sim_parameter

K = KameraModell.standard()
SS = 3  # Unterabtastung je Pixel (Unschaerfe)
us, vs = np.meshgrid((np.arange(320 * SS) + 0.5) / SS - 0.5, (np.arange(240 * SS) + 0.5) / SS - 0.5)
GX, GY = K.bild_zu_boden(us.ravel(), vs.ravel())
GX = GX.reshape(us.shape); GY = GY.reshape(us.shape)
rng = np.random.default_rng(1)

def textur(X, Y, luecke, reihen=5, naht=True):
    holz = 150 + 8 * np.sin(Y / 7.0 + 0.3 * np.sin(X / 40.0)) + rng.normal(0, 4, X.shape)
    papier_y = (Y >= 0) & (Y <= 200 * (reihen - 1) + 210)
    papier_x = (X >= -292) & (X <= 292)
    p = papier_x & papier_y
    v = np.where(p, 226 + rng.normal(0, 3, X.shape), holz)
    if naht:  # Kante des oberen Blatts: schwacher Schatten
        v = np.where(p & (np.abs(X - 5) < 0.5), v - 18, v)
        for k in range(1, reihen):
            v = np.where(p & (np.abs(Y - 200 * k) < 0.5), v - 18, v)
    linie = ((X >= -275) & (X <= -255)) | ((X >= 255) & (X <= 275))
    gap = np.zeros_like(p)
    for k in range(1, reihen):
        gap |= (Y >= 200 * k) & (Y < 200 * k + luecke)
    gap |= (Y < 5) | (Y > 200 * (reihen - 1) + 205)   # Druckrand ganz vorn / hinten
    v = np.where(p & linie & ~gap, 35 + rng.normal(0, 3, X.shape), v)
    return v

def bild(x0, psi_grad, y0=-210.0, luecke=5, naht=True, reihen=5):
    s, c = math.sin(math.radians(psi_grad)), math.cos(math.radians(psi_grad))
    X = x0 + GX * c + GY * s
    Y = y0 - GX * s + GY * c
    v = np.where(np.isnan(GX), 110.0, textur(np.nan_to_num(X), np.nan_to_num(Y), luecke, reihen, naht))
    v = v.reshape(240, SS, 320, SS).mean(axis=(1, 3))
    return np.clip(v, 0, 255).astype(np.uint8)

def lauf(name, posen, **kw):
    a = KameraAlgo(sim_parameter())
    for _ in range(8):  # Spurbreite lernen (gerade, mittig)
        a.bild(bild(0.0, 0.0, **kw))
    print(name)
    for x0, psi in posen:
        e = a.bild(bild(x0, psi, **kw))
        e = a.bild(bild(x0, psi, **kw))
        print('  Auto %+4.0f mm, %+5.1f Grad: gueltig=%d kreuzung=%d  nah/mitte/fern = %5d %5d %5d  qual %3d' % (
            x0, psi, e['gueltig'], e['kreuzung'], e['werte'][0], e['werte'][1], e['werte'][2], e['qualitaet']))
    return a



def lauf(name, posen, wdh=3, **kw):
    a = KameraAlgo(sim_parameter())
    for _ in range(8):  # Spurbreite lernen (gerade, mittig)
        a.bild(bild(0.0, 0.0, **kw))
    print(name)
    probleme = 0
    for x0, psi in posen:
        res = [a.bild(bild(x0, psi, **kw)) for _ in range(wdh)]
        ok = all(r["gueltig"] for r in res)
        kr = sum(r["kreuzung"] for r in res)
        w = res[-1]["werte"]
        # Erwartung: Auto rechts der Mitte / nach rechts gedreht -> Spurmitte links -> negative Werte
        erwartet = -1 if (x0 > 0 or psi > 0) else (1 if (x0 < 0 or psi < 0) else 0)
        vz_ok = erwartet == 0 or all((v > 0) == (erwartet > 0) for v in w)
        probleme += (not ok) + kr + (not vz_ok)
        print("  Auto %+4.0f mm, %+5.1f Grad: gueltig=%d Kreuzung=%d  nah/mitte/fern = %5d %5d %5d %s" % (
            x0, psi, ok, kr, w[0], w[1], w[2], "" if vz_ok else "  <- Vorzeichen falsch"))
    return probleme


if __name__ == "__main__":
    posen = [(0, 0), (100, 0), (-100, 0), (-140, 0), (140, 0), (0, 10), (0, -10), (60, 5), (-60, -5)]
    p = 0
    p += lauf("Papier ab Hinterachse, 5 Reihen, Luecken 5 mm", posen, y0=0.0, luecke=5)
    p += lauf("Papier ab Hinterachse, 5 Reihen, Luecken 12 mm", posen, y0=0.0, luecke=12)
    p += lauf("Papier ab Hinterachse, 4 Reihen", posen, y0=0.0, luecke=5, reihen=4)
    print("Probleme gesamt:", p)
    print("(Faengt das Papier erst an der Vorderachse an, sehen die unteren Zeilen den Boden: "
          "dann gelegentlich 'keine Linie'.)")
    sys.exit(1 if p else 0)
