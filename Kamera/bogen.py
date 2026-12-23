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

Rechenzeit (20.12.): Auf der Kamera kostet jede neue Kommazahl Speicher und damit Zeit. bogen_fit() rechnet deshalb
auf der Kamera mit ulab (Felder statt einzelner Zahlen, abschaltbar mit einstellungen.ULAB), sonst in Python wie
bisher. Weg rechnet den Weg der Spurmitte fuer viele Abstaende und den gemeinsamen Teil nur einmal.
"""
import math

import einstellungen as E

try:
    from ulab import numpy as _np        # auf der Kamera dabei (OpenMV), am PC normalerweise nicht
    if not all(hasattr(_np, n) for n in ("array", "dot", "ones", "sqrt", "sum", "where")):
        _np = None
except ImportError:
    _np = None


def ulab_an():
    """Rechnet bogen_fit gerade mit ulab?"""
    return _np is not None and getattr(E, "ULAB", True)

GRUENDE = {
    0: "ok",
    1: "zu wenig Kanten",
    2: "Bogen nicht bestimmbar",
    3: "Kurve zu eng",
    4: "Zielpunkt nicht erreichbar",
    5: "Not-Halt: zu lange keine passenden Kanten",
    6: "Startsuche weicht vom Gedaechtnis ab",
    7: "Testfahrt zu Ende (HALT im Profil)",
    8: "K64 nimmt Werte nicht an (Firmware 3.2 drauf?)",
    9: "Spur passt nicht zum letzten Bild",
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
        self.knicke = []         # (seite, x, y): Knick einer Randlinie (Kreuzung), hier abgeschnitten
        self.knick_kandidaten = []   # (seite, x, y): alle Knicke dieses Bildes (auch an der Kreuzung), fuers naechste Bild
        self.kreuzung = False    # in diesem Bild: beide Randlinien haben eine Luecke wie eine Kreuzung
        self.kreuz_gerade = False  # mindestens eine Randlinie geht als Gerade durch die Kreuzung
        self.kreuz_punkte = []   # (x, y): letzte Kante vor und erste hinter der Luecke (zum Zeichnen)
        self.nah_frei = False    # beide Randlinien beginnen nah und haben keine grosse Luecke (Kreuzung vorbei)
        self.gedaechtnis = False # Werte kommen aus dem Gedaechtnis (in diesem Bild nichts Passendes gesehen)
        self.weg_ohne_mm = 0.0   # so weit seit dem letzten gesehenen Bogen

    def text(self):
        if self.gueltig:
            t = "Gedaechtnis %.0f mm" % self.weg_ohne_mm if self.gedaechtnis else \
                "ok, %d Mittelpunkte" % sum(1 for b in self.benutzt if b)
            return "%s, R %s, Ziele %s%s%s" % (t, radius_text(self.kruemmung), self.werte,
                                                ", Knick" if self.knicke else "",
                                                ", Kreuzung" if self.kreuz_gerade else "")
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


def knick(K, halten=None):
    """Erster Knick der Kette (Kreuzung): Index des Eckpunkts oder -1.

    Knick = die Richtung aendert sich an einem Punkt um mehr als KNICK_GRAD, und zwar schneller als KNICK_JE_M pro
    Meter. Eine enge Kurve (Innenlinie der Schleife, ca. 5 pro Meter) zaehlt so nicht als Knick.
    halten: y (mm) der Knicke dieser Seite im letzten Bild. Dort reicht KNICK_HALTEN mal die Grenze (Hysterese gegen
    Flackern: ein Knick knapp an der Grenze geht nicht von Bild zu Bild an und aus)."""
    grenze = math.radians(E.KNICK_GRAD)
    je_m = E.KNICK_JE_M
    if halten:
        grenze *= E.KNICK_HALTEN
        je_m *= E.KNICK_HALTEN
    sicher_kleiner = math.cos(grenze) + 1e-9   # cos darueber: Winkel sicher unter der Grenze, acos sparen
    voll = math.radians(E.KNICK_GRAD)
    cos_voll = math.cos(voll)
    k = max(1, E.KNICK_MIN_VOR) - 1            # vor der Ecke mindestens KNICK_MIN_VOR Punkte
    while k + 2 < len(K):
        k += 1
        ax, ay = K[k][0] - K[k - 1][0], K[k][1] - K[k - 1][1]
        bx, by = K[k + 1][0] - K[k][0], K[k + 1][1] - K[k][1]
        la, lb = math.sqrt(ax * ax + ay * ay), math.sqrt(bx * bx + by * by)
        if la < 1e-6 or lb < 1e-6:
            continue
        cosw = (ax * bx + ay * by) / (la * lb)
        if cosw > sicher_kleiner:
            continue
        w = math.acos(max(-1.0, min(1.0, cosw)))
        rate = w / ((la + lb) / 2000.0)
        ecke = w > voll and rate > E.KNICK_JE_M
        if not ecke and halten and w > grenze and rate > je_m:
            for y in halten:
                if abs(K[k][1] - y) <= E.KNICK_HALTEN_MM:
                    ecke = True
        if ecke:
            if E.KNICK_PRUEFEN_MM and k + 2 < len(K):
                bx, by = K[k + 2][0] - K[k][0], K[k + 2][1] - K[k][1]
                lb = math.sqrt(bx * bx + by * by)
                if 1e-6 < lb <= E.KNICK_PRUEFEN_MM and (ax * bx + ay * by) / (la * lb) > cos_voll:
                    del K[k + 1]               # einen Punkt weiter geht die Linie wie vorher weiter: keine Ecke
                    k -= 1
                    continue
            return k
    return -1


def weiter_hinter_knick(K, k, P):
    """Kanten hinter einer Kreuzungsecke, die die Randlinie gerade fortsetzen (Idee Dylan 20.12.).

    An der Einfahrt in die Kreuzung sieht die Kamera nur ein kurzes Stueck Rand (K[:k]), dann die Ecke (K[k]) und
    hinter der Kreuzung den Rand der Spur, die geradeaus weitergeht. Durch eine Kreuzung geht die Spur gerade.
    Gesucht sind deshalb alle Kanten P mindestens WEITER_AB_MM hinter der Ecke, die zusammen mit dem nahen Stueck auf einer Geraden
    liegen: Gerade x = a + b*y durch nahes Stueck und Kanten, Kanten weiter als WEITER_TOLERANZ_MM
    (+ WEITER_TOLERANZ_JE_M je m) fliegen raus, bis zu 3 Runden. Das kurze nahe Stueck allein gibt die Richtung
    zu ungenau an, die fernen Kanten bestimmen sie mit. Das nahe Stueck muss auch auf der Geraden liegen.
    Rueckgabe: die Kanten ab der Ecke, die dazugehoeren (mindestens 2), sonst []."""
    if k < 2:
        return []
    zeile = K[k][2]
    y_ab = K[k][1] + E.WEITER_AB_MM            # direkt hinter der Ecke liegt der Anfang des Seitenarms (Fahrten 22.12.)
    kand = [p for p in P if p[2] >= zeile and p[1] >= y_ab]
    if len(kand) < 2:
        return []
    y0 = K[k - 1][1]
    t0 = E.WEITER_TOLERANZ_MM
    t1 = E.WEITER_TOLERANZ_JE_M / 1000.0
    n0 = ny = nx = nyy = nxy = 0.0                # Summen des nahen Stuecks (bleiben gleich)
    for i in range(k):
        dy = K[i][1] - y0
        x = K[i][0]
        n0 += 1.0
        ny += dy
        nx += x
        nyy += dy * dy
        nxy += dy * x
    nutz = [True] * len(kand)
    a = b = 0.0
    f = 1.0
    for _ in range(3):
        s0, sy, sx, syy, sxy = n0, ny, nx, nyy, nxy
        for j, p in enumerate(kand):
            if nutz[j]:
                dy = p[1] - y0
                s0 += 1.0
                sy += dy
                sx += p[0]
                syy += dy * dy
                sxy += dy * p[0]
        det = s0 * syy - sy * sy
        if det <= 1e-6:
            return []
        b = (s0 * sxy - sy * sx) / det
        a = (sx - b * sy) / s0
        f = 1.0 / math.sqrt(1.0 + b * b)          # Abstand quer zur Geraden statt in x
        neu = []
        for p in kand:
            dy = p[1] - y0
            neu.append(abs(p[0] - a - b * dy) * f <= t0 + t1 * (dy if dy > 0.0 else 0.0))
        if neu == nutz:
            break
        nutz = neu
    for i in range(k):
        if abs(K[i][0] - a - b * (K[i][1] - y0)) * f > t0:
            return []
    weiter = [p for j, p in enumerate(kand) if nutz[j]]
    return weiter if len(weiter) >= 2 else []


def nah_an_fern(K):
    """Kurzes nahes Stueck vor einer grossen Luecke (mindestens LUECKE_ZEILEN Suchzeilen ohne Kante), dahinter ein
    laengeres fernes Stueck: nahe Kanten zaehlen nur, wenn sie auf der Geraden durch den Anfang des fernen Stuecks
    liegen (hoechstens WEITER_TOLERANZ_MM daneben). Fall: Auto mitten in der Kreuzung. Nah sehen die Suchzeilen dort
    die Raender der Querspur (quer zur Fahrt), fern den Rand der Spur hinter der Kreuzung (Lenktest 20.12.)."""
    j = 1
    while j < len(K) and K[j][2] - K[j - 1][2] < E.LUECKE_ZEILEN:
        j += 1
    if j >= len(K) or len(K) - j < 4 or j >= len(K) - j:
        return
    s0 = sy = sx = syy = sxy = 0.0
    y0 = K[j][1]
    for p in K[j:j + 4]:
        dy = p[1] - y0
        s0 += 1.0
        sy += dy
        sx += p[0]
        syy += dy * dy
        sxy += dy * p[0]
    det = s0 * syy - sy * sy
    if det <= 1e-6:
        return
    b = (s0 * sxy - sy * sx) / det
    a = (sx - b * sy) / s0
    f = 1.0 / math.sqrt(1.0 + b * b)
    K[:j] = [p for p in K[:j] if abs(p[0] - a - b * (p[1] - y0)) * f <= E.WEITER_TOLERANZ_MM]


def luecke(P, auto=0):
    """Erste grosse Luecke einer Randlinie (Rohkanten oder Kette): mindestens LUECKE_ZEILEN Suchzeilen ohne Kante, davor
    und dahinter Kanten. auto: bis zu dieser Zeile liegt die Linie unter dem eigenen Auto, dort fehlende Kanten zaehlen
    nicht. -> Index der ersten Kante dahinter oder -1."""
    for j in range(1, len(P)):
        a = P[j - 1][2]
        if P[j][2] - (a if a > auto else auto) >= E.LUECKE_ZEILEN:
            return j
    return -1


def verdeckte_luecke(P, auto):
    """Randlinie unter dem eigenen Auto (bis Suchzeile auto) und davor mindestens LUECKE_ZEILEN Suchzeilen leer: Die Linie
    endet unter dem Auto, davor ist wohl die Kreuzung. -> Index der ersten Kante hinter der Luecke oder -1."""
    if auto:
        for k in range(len(P)):
            if P[k][2] > auto:
                return k if P[k][2] - auto >= E.LUECKE_ZEILEN else -1
    return -1


def ferne_einzelne_weg(K, auto=0):
    """Hinter einer Luecke der Kette (FERN_LUECKE_ZEILEN Suchzeilen ohne Kante) muessen insgesamt noch mindestens
    FERN_MIN_PUNKTE Kanten kommen, sonst zaehlen sie nicht. Fall 1 (22.12.): Kurz vor der Kreuzung endet die Randlinie an der
    Ecke, und das Suchfenster trifft weit vorne den Rand der Querspur. Fall 2 (23.12.): In der Kurve sucht das Fenster
    hinter dem sichtbaren Ende der Linie auf dem Boden neben der Strecke und findet dort irgendeine Kante. So ein ferner
    Punkt bestimmt sonst fast allein die Kruemmung, und die Fenster folgen dann dem krummen Weg.
    auto: bis zu dieser Zeile liegt die Linie unter dem eigenen Auto, dort fehlende Kanten zaehlen nicht."""
    n = len(K)
    vor = auto if auto else -1
    grenze = E.LUECKE_ZEILEN          # vor der ersten Kante (nah nichts zu sehen)
    for i in range(n):
        z = K[i][2]
        if z - vor >= grenze and n - i < E.FERN_MIN_PUNKTE:
            del K[i:]
            return
        vor = z if z > auto else auto
        grenze = E.FERN_LUECKE_ZEILEN


def gerade_fit(Q, y0, start=None):
    """Gerade x = a + b*(y - y0) durch die Punkte Q, erste Runde nur durch die Punkte mit start[i] (ohne start: alle).
    Danach zaehlen alle Punkte hoechstens KREUZUNG_TOL_MM neben der Geraden, neu rechnen (bis 3 Runden, ein Punkt darf
    auch wieder dazukommen). -> (a, b, f, nutz) oder None. Abstand quer zur Geraden: |x - a - b*(y - y0)| * f."""
    nutz = start if start is not None else [True] * len(Q)
    a = b = 0.0
    f = 1.0
    for _ in range(3):
        s0 = sy = sx = syy = sxy = 0.0
        for j, p in enumerate(Q):
            if nutz[j]:
                dy = p[1] - y0
                s0 += 1.0
                sy += dy
                sx += p[0]
                syy += dy * dy
                sxy += dy * p[0]
        det = s0 * syy - sy * sy
        if det <= 1e-6:
            return None
        b = (s0 * sxy - sy * sx) / det
        a = (sx - b * sy) / s0
        f = 1.0 / math.sqrt(1.0 + b * b)
        neu = []
        for p in Q:
            neu.append(abs(p[0] - a - b * (p[1] - y0)) * f <= E.KREUZUNG_TOL_MM)
        if neu == nutz:
            break
        nutz = neu
    return a, b, f, nutz


def kreuzung_gerade(P, j):
    """Randlinie an der Kreuzung (Luecke vor P[j], Idee Dylan 20.12.): Gerade durch die Kanten kurz davor
    (KREUZUNG_VOR_MM) und kurz dahinter (KREUZUNG_NACH_MM). Die Richtung kommt zuerst aus den Kanten dahinter (Rand
    der Spur hinter der Kreuzung), denn davor sieht die Kamera mitten in der Kreuzung oft nur die Raender der Querspur.
    Kanten daneben (Ecke, Querspur) und die Kurve weiter hinter der Kreuzung zaehlen nicht.
    -> (Kanten auf der Geraden, wie viele davon vor der Luecke) oder None (dahinter weniger als 3 auf der Geraden)."""
    y_vor, y_nach = P[j - 1][1], P[j][1]
    Q = [p for p in P[:j] if p[1] >= y_vor - E.KREUZUNG_VOR_MM]
    nv = len(Q)
    for p in P[j:]:
        if p[1] > y_nach + E.KREUZUNG_NACH_MM:
            break
        Q.append(p)
    if len(Q) - nv < 3:
        return None
    g = gerade_fit(Q, y_nach, [False] * nv + [True] * (len(Q) - nv))
    if g is None:
        return None
    nutz = g[3]
    if sum(1 for i in range(nv, len(Q)) if nutz[i]) < 3:
        return None
    return [Q[i] for i in range(len(Q)) if nutz[i]], sum(1 for i in range(nv) if nutz[i])


def kreuzung_innen(K, P):
    """Mitten in der Kreuzung (Kreuzung gilt noch, nah keine Kante): Gerade durch die ersten Kanten bis
    KREUZUNG_NACH_MM hinter der ersten. Die Kurve dahinter zaehlt noch nicht, sonst biegt sie den Weg vorne.
    -> True, wenn mindestens 3 Kanten auf der Geraden liegen."""
    y1 = P[0][1]
    Q = []
    for p in P:
        if p[1] > y1 + E.KREUZUNG_NACH_MM:
            break
        Q.append(p)
    if len(Q) < 3:
        return False
    g = gerade_fit(Q, y1)
    if g is None:
        return False
    nutz = g[3]
    if sum(1 for u in nutz if u) < 3:
        return False
    K[:] = [Q[i] for i in range(len(Q)) if nutz[i]]
    return True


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


def bogen_fit(M, runden=4, gerade=False):
    """Kreisbogen durch Mittelpunkte M (mm). -> ((A, C, D) in Metern, benutzt[], Restabstand mm) oder (None, ...).

    Runde 1: kleinste Quadrate, nahe Punkte zaehlen mehr (NAH_GEWICHT_M). Danach: gewichtet nach dem echten Abstand
    zum Bogen, Punkte weiter als AUSREISSER_MM fliegen raus. Mit ulab (Kamera) dieselbe Rechnung mit Feldern."""
    zug = E.KREUZUNG_ZUG if gerade else gerade_zug(M)
    if ulab_an() and runden >= 2:
        return _bogen_fit_ulab(M, runden, zug)
    return _bogen_fit_python(M, runden, zug)


def gerade_zug(M):
    """Zug zur Geraden fuer den Bogen: GERADE_ZUG, wenn die Mittelpunkte (Abstand voraus) kaum Spanne haben, und
    nichts mehr ab GERADE_ZUG_SPANNE_M. Kurze Stuecke bestimmen die Kruemmung kaum (Kreuzungseinfahrt)."""
    if E.GERADE_ZUG <= 0.0 or not M:
        return 0.0
    lo = hi = M[0][1]
    for p in M:
        if p[1] < lo:
            lo = p[1]
        elif p[1] > hi:
            hi = p[1]
    f = 1.0 - (hi - lo) / 1000.0 / E.GERADE_ZUG_SPANNE_M
    return E.GERADE_ZUG * f * f if f > 0.0 else 0.0


def ulab_probe():
    """Beim Start: rechnet ulab den Kreisbogen wie Python (Bogen mit Ausreisser)? Sonst ulab aus.
    -> Text fuer die Startmeldung."""
    global _np
    if _np is None:
        return "Kreisbogen in Python (ohne ulab)"
    if not getattr(E, "ULAB", True):
        return "Kreisbogen in Python (ULAB = False)"
    M = [(600.0 - 600.0 * math.cos(i * 0.08), 600.0 * math.sin(i * 0.08) + 200.0) for i in range(20)]
    M[7] = (M[7][0] + 120.0, M[7][1])                         # ein Ausreisser
    try:
        z1, b1, r1 = _bogen_fit_ulab(M, 4, 0.0)
        z2, b2, r2 = _bogen_fit_python(M, 4, 0.0)
        gleich = (z1 is not None and z2 is not None and b1 == b2 and abs(r1 - r2) < 0.5 and
                  all(abs(a - b) <= 1e-3 * (1.0 + abs(b)) for a, b in zip(z1, z2)))
    except Exception as e:
        _np = None
        return "Kreisbogen: ulab geht nicht (%r) -> Python" % (e,)
    if not gleich:
        _np = None
        return "Kreisbogen: ulab rechnet anders -> Python"
    return "Kreisbogen mit ulab"


def _bogen_fit_python(M, runden, zug=0.0):
    """bogen_fit in normalem Python (am PC immer, auf der Kamera ohne ulab)."""
    n = len(M)
    xs = [p[0] / 1000.0 for p in M]
    ys = [p[1] / 1000.0 for p in M]
    w0 = [1.0 / (1.0 + (y / E.NAH_GEWICHT_M) ** 2) for y in ys]
    r2s = [x * x + y * y for x, y in zip(xs, ys)]      # haengt nicht von der Runde ab
    benutzt = [True] * n
    g = list(w0)
    z = None
    dist = [1.0] * n
    for runde in range(runden):
        s0 = s1 = s2 = s4 = s5 = s8 = b0 = b1 = b2 = 0.0
        for i in range(n):
            if not benutzt[i]:
                continue
            x, y, w, r2 = xs[i], ys[i], g[i], r2s[i]
            wr2 = w * r2
            wy = w * y
            s0 += wr2 * r2
            s1 += wr2 * y
            s2 += wr2
            s4 += wy * y
            s5 += wy
            s8 += w
            b0 -= wr2 * x
            b1 -= wy * x
            b2 -= w * x
        z = _loesen3((s0 + zug, s1, s2, s1, s4, s5, s2, s5, s8), (b0, b1, b2))
        if z is None:
            return None, benutzt, 0.0
        A, C, D = z
        A2 = 2.0 * A
        for i in range(n):
            x, y = xs[i], ys[i]
            gx, gy = A2 * x + 1.0, A2 * y + C
            q = gx * gx + gy * gy
            g[i] = w0[i] / q if q > 1e-9 else w0[i]
            if runde >= 1:
                d = abs(A * r2s[i] + x + C * y + D) / math.sqrt(q) if q > 1e-9 else 1.0
                dist[i] = d
                benutzt[i] = d * 1000.0 <= E.AUSREISSER_MM
        if sum(1 for u in benutzt if u) < E.MIN_PUNKTE:
            return None, benutzt, 0.0
    if runden < 2:                                     # ohne zweite Runde sind die Abstaende noch nicht gerechnet
        A, C, D = z
        for i in range(n):
            x, y = xs[i], ys[i]
            gx, gy = 2.0 * A * x + 1.0, 2.0 * A * y + C
            dist[i] = abs(A * r2s[i] + x + C * y + D) / math.sqrt(gx * gx + gy * gy)
    rest = 0.0
    k = 0
    for i in range(n):
        if benutzt[i]:
            rest += dist[i]                            # Abstand zum Bogen aus der letzten Runde
            k += 1
    return z, benutzt, (rest / k * 1000.0 if k else 0.0)


def _bogen_fit_ulab(M, runden, zug=0.0):
    """bogen_fit mit ulab: dieselbe Rechnung, aber mit Feldern (wenige grosse statt sehr vieler kleiner Zahlen)."""
    np = _np
    n = len(M)
    X = np.array([p[0] for p in M]) / 1000.0
    Y = np.array([p[1] for p in M]) / 1000.0
    W0 = 1.0 / (1.0 + (Y / E.NAH_GEWICHT_M) ** 2)
    R2 = X * X + Y * Y
    # Je Punkt die neun Groessen der Normalgleichungen; Summen je Runde = P . Gewichte
    P = np.array([R2 * R2, R2 * Y, R2, Y * Y, Y, np.ones(n), R2 * X, Y * X, X])
    G = W0
    nutz = np.ones(n)
    dist = None
    z = None
    for runde in range(runden):
        s = np.dot(P, G * nutz)
        z = _loesen3((s[0] + zug, s[1], s[2], s[1], s[3], s[4], s[2], s[4], s[5]), (-s[6], -s[7], -s[8]))
        if z is None:
            return None, [bool(u) for u in nutz], 0.0
        A, C, D = z
        GX = (2.0 * A) * X + 1.0
        GY = (2.0 * A) * Y + C
        Q = GX * GX + GY * GY
        Q = np.where(Q > 1e-9, Q, 1.0)
        G = W0 / Q
        if runde >= 1:
            dist = abs(A * R2 + X + C * Y + D) / np.sqrt(Q)
            nutz = dist * 1000.0 <= E.AUSREISSER_MM
        if int(np.sum(nutz)) < E.MIN_PUNKTE:
            return None, [bool(u) for u in nutz], 0.0
    k = int(np.sum(nutz))
    rest = float(np.sum(dist * nutz)) / k * 1000.0 if k else 0.0
    return z, [bool(u) for u in nutz], rest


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


def _anker(z, d_mm):
    """Punkt p des Bogens im Abstand d_mm, Richtung T dort und zwei Hilfsgroessen fuer die Geraden davor und dahinter:
    (px, py, tx, ty, p.T, |p|^2) oder None. Haengt nicht vom Abstand L des gesuchten Punkts ab."""
    p = zielpunkt(z, d_mm)
    if p is None:
        return None
    tx, ty = tangente(z, p[0], p[1])
    return (p[0], p[1], tx, ty, p[0] * tx + p[1] * ty, p[0] * p[0] + p[1] * p[1])


def _gerade_weiter(a, L_mm):
    """Vom Anker gerade weiter (vom Auto weg) bis zum Abstand L: |p + t T| = L, t > 0."""
    if a is None:
        return None
    px, py, tx, ty, b, pp = a
    c = pp - L_mm * L_mm
    disk = b * b - c
    if disk < 0.0:
        return None
    t = -b + math.sqrt(disk)
    return (px + t * tx, py + t * ty)


def _gerade_zurueck(a, L_mm):
    """Vom Anker gerade zurueck (zum Auto hin) bis zum Abstand L: |p - t T| = L, kleinstes t > 0."""
    if a is None:
        return None
    px, py, tx, ty, b, pp = a
    c = pp - L_mm * L_mm
    disk = b * b - c
    if disk < 0.0:
        return None
    t = b - math.sqrt(disk)
    if t < 0.0:
        t = b + math.sqrt(disk)
    q = (px - t * tx, py - t * ty)
    return q if q[1] > 0.0 else None


def ziel_gerade(z, reich_mm, L_mm):
    """Zielpunkt hinter der Reichweite: bis zur Reichweite auf dem Bogen, dann gerade weiter (Tangente)."""
    return _gerade_weiter(_anker(z, reich_mm), L_mm)


def ziel_zurueck(z, nah_mm, L_mm):
    """Zielpunkt vor dem ersten gesehenen Mittelpunkt (zum Auto hin): vom Bogen bei nah_mm gerade zurueck."""
    return _gerade_zurueck(_anker(z, nah_mm), L_mm)


def weg_punkt(z, nah_mm, reich_mm, L_mm):
    """Punkt des Wegs der Spurmitte im Abstand L von der Hinterachse: vor nah_mm und hinter reich_mm gerade."""
    if L_mm < nah_mm:
        return ziel_zurueck(z, nah_mm, L_mm)
    if L_mm <= reich_mm:
        return zielpunkt(z, L_mm)
    return ziel_gerade(z, reich_mm, L_mm)


class Weg:
    """Weg der Spurmitte wie weg_punkt(), aber fuer viele Abstaende hintereinander: die Anker bei der Naehe und der
    Reichweite (Punkt und Richtung) werden nur einmal gerechnet. Gleiches Ergebnis, viel weniger Rechnen."""

    def __init__(self, z, nah_mm, reich_mm):
        self.z, self.nah, self.reich = z, nah_mm, reich_mm
        self.hinten = self.vorne = None
        self.hinten_da = self.vorne_da = False

    def punkt(self, L_mm):
        if L_mm < self.nah:
            if not self.hinten_da:
                self.hinten, self.hinten_da = _anker(self.z, self.nah), True
            return _gerade_zurueck(self.hinten, L_mm)
        if L_mm <= self.reich:
            return zielpunkt(self.z, L_mm)
        if not self.vorne_da:
            self.vorne, self.vorne_da = _anker(self.z, self.reich), True
        return _gerade_weiter(self.vorne, L_mm)


def schieben(z, v_mm):
    """Bogen (oder Gerade) parallel verschoben, v_mm nach rechts (-: nach links): Kreis mit demselben Mittelpunkt."""
    A, C, D = z
    v = v_mm / 1000.0
    q = 1.0 + C * C - 4.0 * A * D
    return (A, C, D - v * math.sqrt(q) - A * v * v) if q > 0.0 else z


def ziele_schieben(e, v_mm):
    """Zielpunkte auf dem um v_mm nach rechts verschobenen Weg (spur.Spur.innen). Bogen, Mittelpunkte und das
    Gedaechtnis bleiben bei der Spurmitte."""
    z = None if e.gedaechtnis or e.bogen is None else schieben(e.bogen, v_mm)
    for j, L in enumerate(E.ZIEL_MM):
        p = weg_punkt(z, e.naehe, e.reichweite, L) if z is not None else None
        e.ziele[j] = p if p is not None else (e.ziele[j][0] + v_mm, e.ziele[j][1])
        e.werte[j] = max(-2000, min(2000, int(round(e.ziele[j][0] / E.HALB_MM * 1000.0))))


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


def auswerten(tab, links_spalten, rechts_spalten, kreuzung=False, knicke_vorher=None, verdeckt=None):
    """Kanten (Spalten je Suchzeile) -> Ergebnis. kreuzung: vor kurzem eine Kreuzung gesehen (Spur, KREUZUNG_HALTEN_MS).
    knicke_vorher: Knicke des letzten Bildes (Spur), fuer die Hysterese KNICK_HALTEN. verdeckt: None bei der Startsuche;
    bei der Fenstersuche (links, rechts): bis zu dieser Suchzeile liegt die Randlinie unter dem eigenen Auto
    (kanten.Kanten.verdeckt), 0 = frei."""
    fenster = verdeckt is not None
    vl, vr = verdeckt if fenster else (0, 0)
    e = Ergebnis()
    P_links = bodenpunkte(tab, links_spalten)
    P_rechts = bodenpunkte(tab, rechts_spalten)
    e.links = kette(P_links)
    e.rechts = kette(P_rechts)
    jl = jr = -1
    ul = ur = -1                         # Luecke, die unter dem eigenen Auto beginnt
    beide = False
    if E.KREUZUNG_LUECKE:
        jl, jr = luecke(P_links, vl), luecke(P_rechts, vr)
        ul, ur = verdeckte_luecke(P_links, vl), verdeckte_luecke(P_rechts, vr)
        e.nah_frei = (jl < 0 and jr < 0 and ul < 0 and ur < 0 and len(P_links) > 0 and len(P_rechts) > 0 and
                      (vl > 0 or P_links[0][1] < E.NAH_FEHLT_MM) and (vr > 0 or P_rechts[0][1] < E.NAH_FEHLT_MM))
        if jl > 0 and not E.KREUZUNG_MIN_MM <= P_links[jl][1] - P_links[jl - 1][1] <= E.KREUZUNG_MAX_MM:
            jl = -1                      # Luecke passt nicht zu einer Kreuzung
        if jr > 0 and not E.KREUZUNG_MIN_MM <= P_rechts[jr][1] - P_rechts[jr - 1][1] <= E.KREUZUNG_MAX_MM:
            jr = -1
        if ul >= 0:
            jl = -1
        if ur >= 0:
            jr = -1
        beide = ((jl > 0 and jr > 0 and
                  abs(P_links[jl - 1][1] - P_rechts[jr - 1][1]) <= E.KREUZUNG_VERSATZ_MM) or
                 (jl > 0 and ur >= 0) or (jr > 0 and ul >= 0))
    gl = gr = None
    if (beide or kreuzung) and (jl > 0 or jr > 0):
        gl = kreuzung_gerade(P_links, jl) if jl > 0 else None
        gr = kreuzung_gerade(P_rechts, jr) if jr > 0 else None
        # neu gesehen nur, wenn auf einer Seite auch das Stueck vor der Luecke auf der Geraden liegt (sonst z. B. Rand
        # der Spur vorne und Insel dahinter, Aufnahme 18.12.)
        if beide and ((gl is not None and gl[1] >= 2) or (gr is not None and gr[1] >= 2)):
            e.kreuzung = True
            kreuzung = True
    gerade = False                       # Weg als Gerade: Kreuzung nah (KREUZUNG_GERADE_MM) oder Auto mitten drin
    for seite, K, P, j, g, auto, u in ((-1, e.links, P_links, jl, gl, vl, ul), (1, e.rechts, P_rechts, jr, gr, vr, ur)):
        if kreuzung:                     # Kreuzung: die Spur geht gerade durch (Gerade vor und hinter der Luecke)
            if g is not None:
                y_vor = P[j - 1][1]
                K[:] = [p for p in K if p[1] < y_vor - E.KREUZUNG_VOR_MM] + g[0]
                e.kreuz_gerade = True
                e.kreuz_punkte.append((P[j - 1][0], y_vor))
                e.kreuz_punkte.append((P[j][0], P[j][1]))
                if y_vor < E.KREUZUNG_GERADE_MM:
                    gerade = True
                continue
            if (kreuzung_innen(K, P[u:]) if u >= 0 else
                    not auto and P and P[0][1] > E.NAH_FEHLT_MM and kreuzung_innen(K, P)):
                e.kreuz_gerade = True
                gerade = True
                continue
        halten = None
        if E.KNICK_HALTEN < 1.0 and knicke_vorher:
            halten = [kk[2] for kk in knicke_vorher if kk[0] == seite]
        k = knick(K, halten)
        weiter = []
        if fenster and 0 <= k <= 2 and len(K) - 1 - k >= E.KNICK_FENSTER:
            # Davor nur 1 bis 3 Punkte, dahinter geht die Linie im Fenster noch lange weiter: keine Ecke (deren Seitenarm
            # liegt nach 1 bis 3 Zeilen ausserhalb des Fensters), sondern eine Stoerung ganz vorne (Hand, eigenes Auto)
            del K[:k + 1]
            k = -1
        if k >= 0:
            e.knick_kandidaten.append((seite, K[k][0], K[k][1]))
            e.knicke.append((seite, K[k][0], K[k][1]))
            weiter = weiter_hinter_knick(K, k, P) if E.WEITER_HINTER_KNICK else []
            if weiter:
                del K[k:]                # die Spur geht gerade durch die Kreuzung: Kanten in der Verlaengerung
                K.extend(weiter)         # gehoeren dazu, die Ecke nur, wenn sie auch auf der Geraden liegt
            else:
                del K[k + 1:]            # hinter dem Knick gehoert die Linie zum Seitenarm der Kreuzung
        if E.LUECKE_ZEILEN > 0:
            if not weiter:
                ferne_einzelne_weg(K, auto)
            if not auto:
                nah_an_fern(K)
    e.mitten = mittelpunkte(e.links, -1) + mittelpunkte(e.rechts, 1)
    if len(e.mitten) < E.MIN_PUNKTE:
        e.grund = 1
        return e
    z, e.benutzt, e.rest_mm = bogen_fit(e.mitten, gerade=gerade)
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
