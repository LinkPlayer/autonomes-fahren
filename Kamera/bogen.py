"""Bogen (3.0): aus den Kanten Mittelpunkte, ein Kreisbogen durch die Mittelpunkte und die Zielpunkte fuer den K64.

Ablauf (Dylans Weg, Doku/Notizen.md):
  1. Kanten -> Bodenpunkte (mm) mit der Tabelle aus boden.py, je Randlinie eine Kette ohne Spruenge.
  2. Je Punkt ein Mittelpunkt: Richtung der Linie aus den Nachbarn, dann HALB_MM senkrecht nach innen.
  3. Kreisbogen durch die Mittelpunkte: A (x^2 + y^2) + x + C y + D = 0 (A = 0 ist eine Gerade), kleinste Quadrate,
     danach nach dem echten Abstand gewichtet; Punkte weiter als AUSREISSER_MM vom Bogen fliegen raus.
     Gerechnet in Metern, damit die Zahlen auch mit 32-Bit-Kommazahlen der Kamera genau genug bleiben.
  4. Zielpunkte: wo der Weg der Spurmitte die Kreise mit ZIEL_MM um die Hinterachse schneidet -> nah / mitte / fern.
     Der Weg ist der Bogen, soweit Mittelpunkte gesehen sind. Davor (zum Auto hin, z. B. mitten in einer Kreuzung)
     und dahinter geht er gerade weiter, in Richtung des Bogens am ersten bzw. letzten gesehenen Punkt.
Jedes "ungueltig" hat einen Grund (GRUENDE).
"""
import math

import einstellungen as E

GRUENDE = {
    0: "ok",
    1: "zu wenig Kanten",
    2: "Bogen nicht bestimmbar",
    3: "Kurve zu eng",
    4: "Zielpunkt nicht erreichbar",
    5: "Not-Halt: zu lange keine passenden Kanten",
}


class Ergebnis:
    """Was bei einem Bild herauskommt (alles in mm bzw. 1/m)."""

    def __init__(self):
        self.gueltig = False
        self.grund = 1
        self.links = []          # Bodenpunkte der Randlinien (x, y), Kette
        self.rechts = []
        self.mitten = []         # Mittelpunkte (x, y)
        self.benutzt = []        # True/False je Mittelpunkt (nach Ausreissern)
        self.bogen = None        # (A, C, D) in Metern
        self.kruemmung = 0.0     # 1/m, + = Kurve nach rechts
        self.ziele = [None, None, None]   # (x, y) in mm
        self.werte = [0, 0, 0]   # nah, mitte, fern in Promille der halben Spurbreite (+ = Mitte rechts)
        self.rest_mm = 0.0       # mittlerer Abstand der benutzten Mittelpunkte zum Bogen
        self.naehe = 0.0         # ab diesem Abstand (mm) ist der Bogen gesehen, davor geht es gerade weiter
        self.reichweite = 0.0    # bis zu diesem Abstand (mm) ist der Bogen gesehen, dahinter geht es gerade weiter
        self.knicke = []         # (seite, x, y): Knick einer Randlinie (Kreuzung)
        self.gedaechtnis = False # Werte kommen aus dem Gedaechtnis (in diesem Bild nichts Passendes gesehen)
        self.weg_ohne_mm = 0.0   # so weit seit dem letzten gesehenen Bogen

    def text(self):
        if self.gueltig:
            t = "Gedaechtnis %.0f mm" % self.weg_ohne_mm if self.gedaechtnis else \
                "ok, %d Mittelpunkte" % sum(1 for b in self.benutzt if b)
            return "%s, R %s, Ziele %s%s" % (t, radius_text(self.kruemmung), self.werte,
                                              ", Knick" if self.knicke else "")
        return "ungueltig: " + GRUENDE.get(self.grund, "?")


def radius_text(k):
    if abs(k) < 0.05:
        return "gerade"
    return "%.2f m %s" % (1.0 / abs(k), "rechts" if k > 0 else "links")


def bodenpunkte(tab, spalten):
    """Spalte je Suchzeile (oder -1) -> Liste (x, y, Zeilenindex) fuer alle gefundenen Kanten."""
    P = []
    for i, u in enumerate(spalten):
        if u >= 0:
            p = tab.punkt(i, u)
            if p is not None:
                P.append((p[0], p[1], i))
    return P


def kette(P):
    """Zusammenhaengende Kette einer Randlinie ab der naechsten Kante: Spruenge (falsche Kanten) fliegen raus."""
    if not P:
        return []
    K = [P[0]]
    for p in P[1:]:
        q = K[-1]
        schritte = p[2] - q[2]
        erlaubt = (E.SPRUNG_MM + E.SPRUNG_JE_M * q[1] / 1000.0) * schritte
        if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 <= erlaubt * erlaubt:
            K.append(p)
        elif schritte > 3 and len(K) >= 3:
            break
    return K


def knick(K):
    """Erster Knick der Kette (Kreuzung): Index des Eckpunkts oder -1.

    Knick = die Richtung aendert sich an einem Punkt um mehr als KNICK_GRAD, und zwar schneller als KNICK_JE_M pro
    Meter. Eine enge Kurve (Innenlinie der Schleife, ca. 5 pro Meter) zaehlt so nicht als Knick."""
    grenze = math.radians(E.KNICK_GRAD)
    for k in range(1, len(K) - 1):
        ax, ay = K[k][0] - K[k - 1][0], K[k][1] - K[k - 1][1]
        bx, by = K[k + 1][0] - K[k][0], K[k + 1][1] - K[k][1]
        la, lb = math.sqrt(ax * ax + ay * ay), math.sqrt(bx * bx + by * by)
        if la < 1e-6 or lb < 1e-6:
            continue
        cosw = (ax * bx + ay * by) / (la * lb)
        w = math.acos(max(-1.0, min(1.0, cosw)))
        if w > grenze and w / ((la + lb) / 2000.0) > E.KNICK_JE_M:
            return k
    return -1


def mittelpunkte(K, seite):
    """Kette einer Randlinie -> Mittelpunkte. seite -1 = linke Randlinie (Mitte liegt rechts davon), +1 = rechte."""
    n = len(K)
    M = []
    if n < 2:
        return M
    for i in range(n):
        a = K[i - 1] if i > 0 else K[i]
        b = K[i + 1] if i < n - 1 else K[i]
        tx, ty = b[0] - a[0], b[1] - a[1]
        lang = math.sqrt(tx * tx + ty * ty)
        if lang < 1e-6:
            continue
        nx, ny = ty / lang, -tx / lang          # Normale nach rechts (in Fahrtrichtung)
        d = -seite * E.HALB_MM
        M.append((K[i][0] + d * nx, K[i][1] + d * ny))
    return M


def _loesen3(S, b):
    """3x3-Gleichungssystem S z = b (Cramer). -> z oder None."""
    a11, a12, a13, a21, a22, a23, a31, a32, a33 = S
    det = a11 * (a22 * a33 - a23 * a32) - a12 * (a21 * a33 - a23 * a31) + a13 * (a21 * a32 - a22 * a31)
    groesse = abs(a11 * a22 * a33) + 1e-12
    if abs(det) < 1e-7 * groesse:
        return None
    b1, b2, b3 = b
    z1 = (b1 * (a22 * a33 - a23 * a32) - a12 * (b2 * a33 - a23 * b3) + a13 * (b2 * a32 - a22 * b3)) / det
    z2 = (a11 * (b2 * a33 - a23 * b3) - b1 * (a21 * a33 - a23 * a31) + a13 * (a21 * b3 - b2 * a31)) / det
    z3 = (a11 * (a22 * b3 - b2 * a32) - a12 * (a21 * b3 - b2 * a31) + b1 * (a21 * a32 - a22 * a31)) / det
    return (z1, z2, z3)


def bogen_fit(M, runden=4):
    """Kreisbogen durch Mittelpunkte M (mm). -> ((A, C, D) in Metern, benutzt[], Restabstand mm) oder (None, ...)."""
    n = len(M)
    xs = [p[0] / 1000.0 for p in M]
    ys = [p[1] / 1000.0 for p in M]
    w0 = [1.0 / (1.0 + (y / E.NAH_GEWICHT_M) ** 2) for y in ys]
    benutzt = [True] * n
    g = list(w0)
    z = None
    for runde in range(runden):
        s = [0.0] * 9
        b = [0.0] * 3
        for i in range(n):
            if not benutzt[i]:
                continue
            x, y, w = xs[i], ys[i], g[i]
            r2 = x * x + y * y
            s[0] += w * r2 * r2
            s[1] += w * r2 * y
            s[2] += w * r2
            s[4] += w * y * y
            s[5] += w * y
            s[8] += w
            b[0] -= w * r2 * x
            b[1] -= w * y * x
            b[2] -= w * x
        s[3], s[6], s[7] = s[1], s[2], s[5]
        z = _loesen3(s, b)
        if z is None:
            return None, benutzt, 0.0
        A, C, D = z
        for i in range(n):
            x, y = xs[i], ys[i]
            gx, gy = 2.0 * A * x + 1.0, 2.0 * A * y + C
            q = gx * gx + gy * gy
            g[i] = w0[i] / q if q > 1e-9 else w0[i]
            if runde >= 1:
                d = abs(A * (x * x + y * y) + x + C * y + D) / math.sqrt(q) if q > 1e-9 else 1.0
                benutzt[i] = d * 1000.0 <= E.AUSREISSER_MM
        if sum(1 for u in benutzt if u) < E.MIN_PUNKTE:
            return None, benutzt, 0.0
    A, C, D = z
    rest = 0.0
    k = 0
    for i in range(n):
        if benutzt[i]:
            x, y = xs[i], ys[i]
            gx, gy = 2.0 * A * x + 1.0, 2.0 * A * y + C
            rest += abs(A * (x * x + y * y) + x + C * y + D) / math.sqrt(gx * gx + gy * gy)
            k += 1
    return z, benutzt, (rest / k * 1000.0 if k else 0.0)


def kruemmung(z):
    """Kruemmung des Bogens in 1/m (+ = nach rechts)."""
    A, C, D = z
    q = 1.0 + C * C - 4.0 * A * D
    if q <= 0.0:
        return 0.0
    return -2.0 * A / math.sqrt(q)


def bogen_punkt(z, y_mm):
    """Punkt des Bogens auf Hoehe y (mm vor der Hinterachse) -> x in mm oder None."""
    A, C, D = z
    y = y_mm / 1000.0
    c = A * y * y + C * y + D
    if abs(A) < 1e-9:
        return -c * 1000.0
    q = 1.0 - 4.0 * A * c
    if q < 0.0:
        return None
    return (-1.0 + math.sqrt(q)) / (2.0 * A) * 1000.0


def tangente(z, x_mm, y_mm):
    """Richtung (Einheitsvektor, nach vorn) des Bogens im Punkt (x, y)."""
    A, C, D = z
    gx, gy = 2.0 * A * x_mm / 1000.0 + 1.0, 2.0 * A * y_mm / 1000.0 + C
    tx, ty = gy, -gx
    if tx * x_mm + ty * y_mm < 0.0:
        tx, ty = -tx, -ty
    lang = math.sqrt(tx * tx + ty * ty)
    return (tx / lang, ty / lang) if lang > 1e-12 else (0.0, 1.0)


def ziel_gerade(z, reich_mm, L_mm):
    """Zielpunkt hinter der Reichweite: bis zur Reichweite auf dem Bogen, dann gerade weiter (Tangente)."""
    p = zielpunkt(z, reich_mm)
    if p is None:
        return None
    tx, ty = tangente(z, p[0], p[1])
    # |p + t T| = L, t > 0
    b = p[0] * tx + p[1] * ty
    c = p[0] * p[0] + p[1] * p[1] - L_mm * L_mm
    disk = b * b - c
    if disk < 0.0:
        return None
    t = -b + math.sqrt(disk)
    return (p[0] + t * tx, p[1] + t * ty)


def ziel_zurueck(z, nah_mm, L_mm):
    """Zielpunkt vor dem ersten gesehenen Mittelpunkt (zum Auto hin): vom Bogen bei nah_mm gerade zurueck."""
    p = zielpunkt(z, nah_mm)
    if p is None:
        return None
    tx, ty = tangente(z, p[0], p[1])
    # |p - t T| = L, kleinstes t > 0
    b = p[0] * tx + p[1] * ty
    c = p[0] * p[0] + p[1] * p[1] - L_mm * L_mm
    disk = b * b - c
    if disk < 0.0:
        return None
    t = b - math.sqrt(disk)
    if t < 0.0:
        t = b + math.sqrt(disk)
    q = (p[0] - t * tx, p[1] - t * ty)
    return q if q[1] > 0.0 else None


def weg_punkt(z, nah_mm, reich_mm, L_mm):
    """Punkt des Wegs der Spurmitte im Abstand L von der Hinterachse: vor nah_mm und hinter reich_mm gerade."""
    if L_mm < nah_mm:
        return ziel_zurueck(z, nah_mm, L_mm)
    if L_mm <= reich_mm:
        return zielpunkt(z, L_mm)
    return ziel_gerade(z, reich_mm, L_mm)


def zielpunkt(z, L_mm):
    """Punkt des Bogens im Abstand L (mm) von der Hinterachse, vor dem Auto. -> (x, y) in mm oder None."""
    A, C, D = z
    L = L_mm / 1000.0
    k = -(A * L * L + D)                 # x = k - C y
    a = 1.0 + C * C
    disk = (k * C) ** 2 - a * (k * k - L * L)
    if disk < 0.0:
        return None
    y = (k * C + math.sqrt(disk)) / a
    if y <= 0.0:
        return None
    return ((k - C * y) * 1000.0, y * 1000.0)


def auswerten(tab, links_spalten, rechts_spalten):
    """Kanten (Spalten je Suchzeile) -> Ergebnis."""
    e = Ergebnis()
    e.links = kette(bodenpunkte(tab, links_spalten))
    e.rechts = kette(bodenpunkte(tab, rechts_spalten))
    for seite, K in ((-1, e.links), (1, e.rechts)):
        k = knick(K)
        if k >= 0:
            e.knicke.append((seite, K[k][0], K[k][1]))
            del K[k + 1:]            # hinter dem Knick gehoert die Linie zum Seitenarm der Kreuzung
    e.mitten = mittelpunkte(e.links, -1) + mittelpunkte(e.rechts, 1)
    if len(e.mitten) < E.MIN_PUNKTE:
        e.grund = 1
        return e
    z, e.benutzt, e.rest_mm = bogen_fit(e.mitten)
    if z is None:
        e.grund = 2
        return e
    e.bogen = z
    e.kruemmung = kruemmung(z)
    if abs(e.kruemmung) > 1.0 / E.R_MIN_M:
        e.grund = 3
        return e
    nah, reich = 1e9, 0.0
    for j, m in enumerate(e.mitten):
        if e.benutzt[j]:
            d = math.sqrt(m[0] * m[0] + m[1] * m[1])
            nah = min(nah, d)
            reich = max(reich, d)
    e.naehe, e.reichweite = nah, reich
    for j, L in enumerate(E.ZIEL_MM):
        e.ziele[j] = weg_punkt(z, nah, reich, L)
    if e.ziele[0] is None:
        e.grund = 4
        return e
    for j in (1, 2):                     # fehlt ein Zielpunkt, gilt der naechstnaehere (wie bei 1.0)
        if e.ziele[j] is None:
            e.ziele[j] = e.ziele[j - 1]
    e.werte = [max(-2000, min(2000, int(round(p[0] / E.HALB_MM * 1000.0)))) for p in e.ziele]
    e.gueltig = True
    e.grund = 0
    return e
