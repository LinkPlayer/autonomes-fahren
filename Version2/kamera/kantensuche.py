"""Gezielte Kantensuche (Version 2.0): die Innenkanten der Randlinien dort suchen, wo das Spurmodell sie erwartet.

Der Zeilen-Scanner von 1.0 sucht von der Mitte nach aussen und meldet die ERSTE dunkle Linie. An einer Kreuzung
ist das oft eine Linie der kreuzenden Spur, die mitten durch unsere Spur laeuft; die eigene Randlinie dahinter
sieht er dann nicht. Hier rechnet das Modell vor, wo die Randlinie in jeder Zeile liegen muss (Vorhersage),
und gesucht wird nur in einem Fenster darum. Wie breit das Fenster ist, sagt die Unsicherheit des Modells.

Kante wie in 1.0: Helligkeit faellt um mehr als SCHWELLE und auf hoechstens KONTRAST Prozent (2 Pixel Abstand).
Reines Python (auf der Kamera spaeter als Viper-Funktion wie der Scanner von 1.0).
"""
import math

from boden import bild, boden

FENSTER_MIN = 4          # Pixel links und rechts der Vorhersage, mindestens ...
FENSTER_MAX = 30         # ... hoechstens
S_BIS = 1500.0           # so weit (mm entlang der Spur) wird vorhergesagt


def randlinien(modell):
    """Vorhergesagte Innenkanten beider Randlinien im Bild: {seite: [(u, v, sigma_quer_mm), ...]} entlang der Spur."""
    import spurmodell as SM
    q, u0 = modell.q, modell.u
    kurve = SM.abtasten(q, u0, True)
    xs, ys, ths = kurve[0], kurve[1], kurve[2]
    P = modell.P
    erg = {-1: [], 1: []}
    n = int(S_BIS / SM.SCHRITT)
    for i in range(0, n + 1):
        nx, ny = math.cos(ths[i]), -math.sin(ths[i])
        H = SM._jacobi(kurve, i, 0.0) if i < SM.M else SM._jacobi(kurve, i - 1, 1.0)
        sq = math.sqrt(max(0.0, SM._quad(H, P)))
        for seite in (-1, 1):
            b = bild(xs[i] + seite * SM.HALB * nx, ys[i] + seite * SM.HALB * ny)
            erg[seite].append(None if b is None else (b[0], b[1], sq))
    return erg


def _kreuzungen(punkte, v):
    """Wo schneidet die Linie (Liste von (u, v, sigma)) die Bildzeile v? -> [(u, sigma), ...]"""
    erg = []
    for i in range(len(punkte) - 1):
        a, b = punkte[i], punkte[i + 1]
        if a is None or b is None:
            continue
        if (a[1] - v) * (b[1] - v) <= 0.0 and a[1] != b[1]:
            f = (v - a[1]) / (b[1] - a[1])
            erg.append((a[0] + f * (b[0] - a[0]), a[2] + f * (b[2] - a[2])))
    return erg


def suchen(buf, w, h, zeilen, modell, schwelle, kontrast, maske=None):
    """Kanten (x, y, seite, v) in mm fuer die Bildzeilen 'zeilen' (Liste von v), gesucht um die Vorhersage.
    maske = (ab_zeile, spalte_links, spalte_rechts): dort ist das eigene Auto im Bild."""
    linien = randlinien(modell)
    kanten = []
    for v in zeilen:
        row = v * w
        for seite in (-1, 1):
            for (u_vor, sigma) in _kreuzungen(linien[seite], v):
                # Fenster: 3 Sigma der Vorhersage, umgerechnet in Pixel (mm pro Pixel aus der Tabelle)
                p0, p1 = boden(v, u_vor), boden(v, u_vor + 1.0)
                mmpx = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) if (p0 and p1) else 3.0
                fen = FENSTER_MIN + 3.0 * sigma / max(mmpx, 0.5)
                fen = int(min(FENSTER_MAX, fen))
                lo = max(2, int(u_vor) - fen)
                hi = min(w - 3, int(u_vor) + fen)
                if maske is not None and v >= maske[0]:
                    if hi >= maske[1] and lo <= maske[2]:
                        continue                       # Fenster liegt (teilweise) auf dem eigenen Auto
                beste = None
                if seite < 0:
                    # linke Randlinie: Linie liegt links von der Kante, also nach links hell -> dunkel
                    for x in range(hi, lo - 1, -1):
                        a, b = buf[row + x], buf[row + x - 2]
                        if a - b > schwelle and b * 100 < a * kontrast:
                            k = x - 1
                            if beste is None or abs(k - u_vor) < abs(beste - u_vor):
                                beste = k
                else:
                    for x in range(lo, hi + 1):
                        a, b = buf[row + x], buf[row + x + 2]
                        if a - b > schwelle and b * 100 < a * kontrast:
                            k = x + 1
                            if beste is None or abs(k - u_vor) < abs(beste - u_vor):
                                beste = k
                if beste is not None:
                    p = boden(v, beste)
                    if p is not None:
                        kanten.append((p[0], p[1], seite, v))
    return kanten
