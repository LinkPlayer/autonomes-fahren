"""Wahrheit fuer die Simulation: Wo liegen Streckenmitte und Spurkanten wirklich im Kamerabild?

Die Kamera misst in jeder Bildzeile die linke und rechte Kante (Uebergang weiss -> schwarz,
also die Innenkante der schwarzen Linien) und rechnet daraus den Versatz in Promille der
halben Spurbreite. Hier wird dasselbe aus der bekannten Strecke und Fahrzeuglage
ausgerechnet - ohne Bildverarbeitung. Der Unterschied zur Kamera ist der Messfehler.
"""
import math

import numpy as np

from .strecke import LINIE_MM, SPURBREITE_MM

KANTE_MM = SPURBREITE_MM / 2.0 - LINIE_MM      # Mitte -> Innenkante der schwarzen Linie


def strecke_im_bild(kamera, strecke, pose, idx, vor_mm=3000.0, zurueck_mm=300.0):
    """Projiziert Mittellinie und beide Kanten ins Kamerabild.
    -> dict name -> (u, v, k) mit k = Index entlang der Strecke (aufsteigend = vorwaerts)."""
    n = len(strecke.x)
    ds = strecke.laenge / max(1, n - 1) if not strecke.geschlossen else strecke.laenge / n
    k = np.arange(idx - int(zurueck_mm / ds), idx + int(vor_mm / ds))
    if strecke.geschlossen:
        kk = k % n
    else:
        ok = (k >= 0) & (k < n)
        k, kk = k[ok], k[ok]
    x0, y0, psi = pose
    c, s = math.cos(psi), math.sin(psi)
    nx, ny = -np.sin(strecke.psi[kk]), np.cos(strecke.psi[kk])
    erg = {}
    for name, o in (("links", KANTE_MM), ("mitte", 0.0), ("rechts", -KANTE_MM)):
        dx = strecke.x[kk] + o * nx - x0
        dy = strecke.y[kk] + o * ny - y0
        xr = dx * s - dy * c            # rechts
        yv = dx * c + dy * s            # vorn
        u, v = kamera.boden_zu_bild(xr, yv)
        erg[name] = (u, v, k)
    return erg


def _schnitte(u, v, k, y):
    """Alle Stellen, an denen die Bildlinie die Zeile y kreuzt -> Liste (u, k)."""
    a, b = v[:-1] - y, v[1:] - y
    ok = np.isfinite(a) & np.isfinite(b) & (a * b <= 0) & (np.abs(u[1:] - u[:-1]) < 40)
    erg = []
    for i in np.where(ok)[0]:
        t = a[i] / (a[i] - b[i]) if a[i] != b[i] else 0.0
        erg.append((u[i] + t * (u[i + 1] - u[i]), k[i] + t))
    return erg


def wahre_zeilen(kamera, strecke, pose, idx, zeilen, x_mitte):
    """Fuer jede Bildzeile: (links_px, rechts_px, mitte_px, promille) - NaN, wenn nicht sichtbar."""
    p = strecke_im_bild(kamera, strecke, pose, idx)
    erg = []
    for y in zeilen:
        sm = [s for s in _schnitte(*p["mitte"], y) if 0 <= s[0] <= 319]
        if not sm:
            sm = _schnitte(*p["mitte"], y)
        if not sm:
            erg.append((np.nan, np.nan, np.nan, np.nan))
            continue
        um, km = min(sm, key=lambda s: s[1])            # erste Kreuzung vor dem Auto
        kanten = []
        for name in ("links", "rechts"):
            sk = _schnitte(*p[name], y)
            kanten.append(min(sk, key=lambda s: abs(s[1] - km))[0] if sk else np.nan)
        ul, ur = kanten
        prom = (um - x_mitte) * 2000.0 / (ur - ul) if np.isfinite(ul) and np.isfinite(ur) and ur > ul \
            else np.nan
        erg.append((ul, ur, um, prom))
    return erg


def breite_gerade(kamera, zeilen):
    """Breite (Pixel) einer geraden Spur, auf der das Auto mittig steht, in jeder Bildzeile.
    Damit wird der wahre Versatz in Promille umgerechnet (so wie die Kamera auf der Geraden)."""
    ys = np.linspace(80.0, 6000.0, 3000)
    erg = []
    lin = {}
    for name, x in (("l", -KANTE_MM), ("r", KANTE_MM)):
        u, v = kamera.boden_zu_bild(np.full_like(ys, x), ys)
        lin[name] = (u, v, np.arange(len(ys)))
    for y in zeilen:
        sl, sr = _schnitte(*lin["l"], y), _schnitte(*lin["r"], y)
        if sl and sr:
            erg.append(min(sr, key=lambda s: s[1])[0] - min(sl, key=lambda s: s[1])[0])
        else:
            erg.append(np.nan)
    return np.array(erg)


def wahre_mitte(kamera, strecke, pose, idx, zeilen):
    """Bildspalte, an der die Streckenmitte die jeweilige Zeile kreuzt (erste Kreuzung vor
    dem Auto). NaN, wenn die Mittellinie diese Zeile nicht kreuzt (z. B. hinter einer engen
    Kurve)."""
    p = strecke_im_bild(kamera, strecke, pose, idx)
    erg = []
    for y in zeilen:
        s = _schnitte(*p["mitte"], y)
        erg.append(min(s, key=lambda t: t[1])[0] if s else np.nan)
    return np.array(erg)
