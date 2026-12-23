"""Bildpunkt <-> Boden (3.0). Laeuft auf der Kamera und am PC gleich.

Koordinaten am Boden: x quer (+ rechts), y vor der Hinterachse, in mm. Bild: Spalte u (0 ... 319), Zeile v (0 ... 239).
Gerechnet wird mit dem Fischauge-Modell wie in OpenCV; die Zahlen stehen in kamera_geometrie.py (erzeugt aus der
Kalibrierung mit PC/Kalibrierung/geometrie_erzeugen.py).

Die Kamera sitzt nicht genau in Fahrtrichtung: schraege() dreht die Kalibrierung um KAMERA_SCHRAEG_GRAD (einstellungen.py),
damit y wirklich dorthin zeigt, wohin das Auto geradeaus faehrt.

Fuer die Suchzeilen rechnet Zeilen() beim Start eine Tabelle (x und y fuer jede Spalte). Danach ist ein Punkt nur noch
Nachschlagen und Mitteln zwischen zwei Spalten, das ist auf der Kamera viel schneller als das Fischauge-Modell.
"""
import math
from array import array

import einstellungen as E
import kamera_geometrie as G

W = 320
KEIN = 1.0e9            # in den Tabellen: diese Spalte sieht keinen Boden (ueber dem Horizont oder sehr weit)
WEIT_MM = 6000.0        # weiter weg zaehlt nicht als Boden

_R = G.R                # Kamera -> Auto, von schraege() gedreht
_CX, _CY, _CZ = G.C
_FX, _FY = G.F
_MX, _MY = G.MITTE
_K1, _K2, _K3, _K4 = G.K


def schraege(grad):
    """Kalibrierung um die Hochachse drehen. grad > 0: Geradeaus faehrt das Auto so viel Grad rechts neben der
    Kamera-Achse (die Kamera schaut nach links). Danach neue Zeilen() anlegen."""
    global _R
    w = grad * math.pi / 180.0
    c, s = math.cos(w), math.sin(w)
    R = list(G.R)
    for k in (0, 3, 6):
        x, y = G.R[k], G.R[k + 1]
        R[k], R[k + 1] = x * c - y * s, x * s + y * c
    _R = tuple(R)


schraege(getattr(E, "KAMERA_SCHRAEG_GRAD", 0.0))


def _theta(td):
    """Fischauge rueckwaerts: Winkel th zur Blickachse aus dem verzeichneten Abstand td (Newton)."""
    th = td
    for _ in range(8):
        th2 = th * th
        f = th * (1.0 + th2 * (_K1 + th2 * (_K2 + th2 * (_K3 + th2 * _K4)))) - td
        df = 1.0 + th2 * (3.0 * _K1 + th2 * (5.0 * _K2 + th2 * (7.0 * _K3 + th2 * 9.0 * _K4)))
        d = f / df
        th -= d
        if -1e-7 < d < 1e-7:
            break
    return th


def strahl(u, v):
    """Blickrichtung des Bildpunkts (u, v) in Autokoordinaten (nicht auf Laenge 1 gebracht)."""
    a = (u - _MX) / _FX
    b = (v - _MY) / _FY
    td = math.sqrt(a * a + b * b)
    s = 1.0
    if td > 1e-9:
        th = _theta(td)
        if th >= 1.5:          # fast 90 Grad zur Blickachse: kein brauchbarer Strahl
            return None
        s = math.tan(th) / td
    xc, yc = a * s, b * s
    R = _R
    return (R[0] * xc + R[3] * yc + R[6], R[1] * xc + R[4] * yc + R[7], R[2] * xc + R[5] * yc + R[8])


def boden(u, v):
    """Bildpunkt (u, v) -> Bodenpunkt (x, y) in mm, oder None (kein Boden)."""
    r = strahl(u, v)
    if r is None or r[2] > -1e-6:
        return None
    t = -_CZ / r[2]
    x, y = _CX + t * r[0], _CY + t * r[1]
    if abs(x) > WEIT_MM or y > WEIT_MM:
        return None
    return (x, y)


def bild(x, y):
    """Bodenpunkt (x, y) in mm -> Bildpunkt (u, v), oder None (hinter der Kamera)."""
    px, py, pz = x - _CX, y - _CY, -_CZ
    R = _R
    X = R[0] * px + R[1] * py + R[2] * pz
    Y = R[3] * px + R[4] * py + R[5] * pz
    Z = R[6] * px + R[7] * py + R[8] * pz
    if Z <= 1.0:
        return None
    a, b = X / Z, Y / Z
    r = math.sqrt(a * a + b * b)
    s = 1.0
    if r > 1e-9:
        th = math.atan(r)
        th2 = th * th
        s = th * (1.0 + th2 * (_K1 + th2 * (_K2 + th2 * (_K3 + th2 * _K4)))) / r
    return (_FX * a * s + _MX, _FY * b * s + _MY)


class Zeilen:
    """Tabellen fuer feste Bildzeilen: x(u) und y(u) fuer jede Spalte (float). Zeile i = zeilen[i]."""

    def __init__(self, zeilen):
        self.zeilen = list(zeilen)
        self.index = {}
        self.x = []
        self.y = []
        self.von = []        # erste und letzte Spalte mit Boden
        self.bis = []
        leer = array("f", [KEIN] * W)
        alle = [leer[:] for _ in range(2 * len(self.zeilen))]   # erst alle Felder am Stueck holen (Kopie)
        for i, v in enumerate(self.zeilen):
            self.index[v] = i
            xs, ys = alle[2 * i], alle[2 * i + 1]
            for u in range(W):
                p = boden(u, v)
                if p is not None:
                    xs[u] = p[0]
                    ys[u] = p[1]
            # Zusammenhaengendes Stueck um die Bildmitte, in dem x nach rechts zunimmt. In der Ecke unten rechts ist das
            # Fischauge-Modell nicht mehr umkehrbar und lieferte dort Unsinn (bis 23.12. mitbenutzt)
            von = bis = E.X_AUTO
            if xs[von] < KEIN:
                while bis + 1 < W and xs[bis] < xs[bis + 1] < KEIN:
                    bis += 1
                while von > 0 and xs[von - 1] < xs[von]:
                    von -= 1
                for u in range(W):
                    if u < von or u > bis:
                        xs[u] = ys[u] = KEIN
            else:
                von, bis = W, -1
            self.x.append(xs)
            self.y.append(ys)
            self.von.append(von)
            self.bis.append(bis)

    def punkt(self, i, u):
        """Zeile i, Spalte u (auch mit Nachkomma) -> (x, y) in mm oder None."""
        if u < self.von[i] or u > self.bis[i]:
            return None
        j = int(u)
        if j >= self.bis[i]:
            j = self.bis[i] - 1
        f = u - j
        xs, ys = self.x[i], self.y[i]
        if f == 0:                       # ganze Spalte (so liefert die Kantensuche): genau der Tabellenwert
            return (xs[j], ys[j])
        return (xs[j] + (xs[j + 1] - xs[j]) * f, ys[j] + (ys[j + 1] - ys[j]) * f)

    def spalte(self, i, x):
        """Zeile i: Spalte u (mit Nachkomma), an der der Boden die Querlage x (mm) hat, oder None.
        x(u) steigt in jeder Zeile von links nach rechts, also halbieren."""
        lo, hi = self.von[i], self.bis[i]
        if hi <= lo:
            return None
        xs = self.x[i]
        if x < xs[lo] or x > xs[hi]:
            return None
        while hi - lo > 1:
            m = (lo + hi) >> 1
            if xs[m] <= x:
                lo = m
            else:
                hi = m
        d = xs[hi] - xs[lo]
        return lo + ((x - xs[lo]) / d if d > 0 else 0.0)
