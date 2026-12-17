"""Gezielte Kantensuche (Version 2.0): die Innenkanten der Randlinien dort suchen, wo das Spurmodell sie erwartet.

Der Zeilen-Scanner von 1.0 sucht von der Mitte nach aussen und meldet die ERSTE dunkle Linie. An einer Kreuzung
ist das oft eine Linie der kreuzenden Spur, die mitten durch unsere Spur laeuft; die eigene Randlinie dahinter
sieht er dann nicht. Hier rechnet das Modell vor, wo die Randlinie in jeder Zeile liegen muss (Vorhersage),
und gesucht wird nur in einem Fenster darum. Wie breit das Fenster ist, sagt die Unsicherheit des Modells.

Kante wie in 1.0: Helligkeit faellt um mehr als SCHWELLE und auf hoechstens KONTRAST Prozent (2 Pixel Abstand).

Zwei Schritte, damit es auf der Kamera schnell geht:
  1. auftraege(): pro Bildzeile und Seite das Suchfenster (Gleitkomma, Python, nur ca. 200 Fenster pro Bild)
  2. Suche in allen Fenstern auf einmal (nur ganze Zahlen): auf der Kamera als Viper-Funktion wie der Scanner von
     1.0. Beim ersten Bild werden Viper und Python verglichen; nur wenn beide dasselbe finden, wird Viper benutzt.
"""
import math
from array import array

from boden import bild, boden

FENSTER_MIN = 4          # Pixel links und rechts der Vorhersage, mindestens ...
FENSTER_MAX = 30         # ... hoechstens
S_BIS = 1500.0           # so weit (mm entlang der Spur) wird vorhergesagt
RANDLINIEN_JEDE = 1      # 2 = Randlinien nur an jedem 2. Kurvenpunkt (spart wenig, auto_002 etwas schlechter, 17.12.)
AUFTRAEGE_MAX = 500      # Fenster pro Bild hoechstens
KEINE = 0xFFFF

_auftraege = array("H", [0] * (5 * AUFTRAEGE_MAX))     # je Fenster: Zeile v, Seite (0 links, 1 rechts), von, bis, u
_ergebnis = array("H", [0] * AUFTRAEGE_MAX)
_suche = [None]          # gewaehlte Suchfunktion (Viper oder Python), beim ersten Aufruf bestimmt
_mmpx = {}               # mm pro Pixel quer, je Bildzeile (fuer die Fensterbreite)


def randlinien(modell):
    """Vorhergesagte Innenkanten beider Randlinien im Bild: {seite: [(u, v, sigma_quer_mm), ...]} entlang der Spur."""
    import spurmodell as SM
    if SM.VEKTOR and hasattr(modell, "_kurve_np"):
        return _randlinien_np(modell)
    q, u0 = modell.q, modell.u
    kurve = modell._kurve(q, u0, True) if hasattr(modell, "_kurve") else SM.abtasten(q, u0, True)
    xs, ys, ths = kurve[0], kurve[1], kurve[2]
    P = modell.P
    s_best = getattr(modell, "s_bestaetigt", 1e9)      # dahinter nur hochgerechnet: Fenster weiter
    erg = {-1: [], 1: []}
    n = int(S_BIS / SM.SCHRITT)
    for i in range(0, n + 1):
        nx, ny = math.cos(ths[i]), -math.sin(ths[i])
        if i < SM.M:
            H = SM._jacobi_m(kurve, i, 0.0, nx, ny)
        else:
            t = ths[i - 1] + 1.0 * (ths[i] - ths[i - 1])
            H = SM._jacobi_m(kurve, i - 1, 1.0, math.cos(t), -math.sin(t))
        sq = math.sqrt(max(0.0, SM._quad_m(H, P)) + SM.spielraum(i * SM.SCHRITT - s_best) ** 2)
        for seite in (-1, 1):
            b = bild(xs[i] + seite * SM.HALB * nx, ys[i] + seite * SM.HALB * ny)
            erg[seite].append(None if b is None else (b[0], b[1], sq))
    return erg


def _randlinien_np(modell):
    """randlinien() mit numpy/ulab: Unsicherheit und Bildpunkte fuer alle Kurvenpunkte auf einmal."""
    import spurmodell as SM
    from boden import bild_np
    np = SM.np
    xs, ys, ths, DX, DY = modell._kurve_np(modell.q, modell.u)
    j = RANDLINIEN_JEDE
    n = int(S_BIS / SM.SCHRITT) // j + 1               # Punkte 0, j, 2j ... bis S_BIS
    th = ths[0:n * j:j]
    nx = np.cos(th)
    ny = -np.sin(th)
    H = -(nx.reshape((n, 1)) * DX[0:n * j:j] + ny.reshape((n, 1)) * DY[0:n * j:j]) * SM._skala_np()
    hph = np.sum(np.dot(H, np.array(modell.P)) * H, axis=1)
    s_best = getattr(modell, "s_bestaetigt", 1e9)     # dahinter nur hochgerechnet: Fenster weiter
    sp = np.array([i * j * SM.SCHRITT for i in range(n)]) - s_best
    spiel = np.where(sp > 0.0, sp * sp * (0.5 * SM.KAP_UNBESTAETIGT), 0.0)
    sq = np.sqrt(np.maximum(hph, 0.0) + spiel * spiel).tolist()
    x0, y0 = xs[0:n * j:j], ys[0:n * j:j]
    erg = {}
    for seite in (-1, 1):
        u, v, ok = bild_np(x0 + nx * (seite * SM.HALB), y0 + ny * (seite * SM.HALB))
        ul, vl, okl = u.tolist(), v.tolist(), ok.tolist()
        erg[seite] = [(ul[i], vl[i], sq[i]) if okl[i] > 0.5 else None for i in range(n)]
    return erg


def _mm_pro_pixel(v, w):
    m = _mmpx.get(v)
    if m is None:
        p0, p1 = boden(v, w // 2), boden(v, w // 2 + 1)
        m = math.sqrt((p1[0] - p0[0]) ** 2 + (p1[1] - p0[1]) ** 2) if (p0 and p1) else 3.0
        _mmpx[v] = m
    return m


def auftraege(zeilen, linien, w, maske=None):
    """Suchfenster fuer die Bildzeilen 'zeilen' (gleichmaessiger Abstand, z. B. 230, 228, ... wie der Scanner) aus den
    vorhergesagten Randlinien. Traegt sie in _auftraege ein und gibt ihre Anzahl zurueck.
    maske = (ab_zeile, spalte_links, spalte_rechts): dort ist das eigene Auto im Bild."""
    if not zeilen:
        return 0
    v_max, v_min = max(zeilen), min(zeilen)
    schritt = abs(zeilen[0] - zeilen[1]) if len(zeilen) > 1 else 1
    n = 0
    a_ = _auftraege
    for seite in (-1, 1):
        pts = linien[seite]
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if a is None or b is None or a[1] == b[1]:
                continue
            lo_v, hi_v = (a[1], b[1]) if a[1] < b[1] else (b[1], a[1])
            # Scanner-Zeilen im halboffenen Bereich [lo_v, hi_v) (jede Zeile nur einmal pro Linienstueck)
            if lo_v > v_max:
                continue
            v = v_max - schritt * int((v_max - lo_v) // schritt)
            if v < lo_v:
                v += schritt
            while v < hi_v and v <= v_max:
                if v >= v_min:
                    f = (v - a[1]) / (b[1] - a[1])
                    u = a[0] + f * (b[0] - a[0])
                    sigma = a[2] + f * (b[2] - a[2])
                    fen = int(min(FENSTER_MAX, FENSTER_MIN + 3.0 * sigma / max(_mm_pro_pixel(int(v), w), 0.5)))
                    uv = int(u + 0.5)
                    lo = uv - fen if uv - fen > 2 else 2
                    hi = uv + fen if uv + fen < w - 3 else w - 3
                    frei = lo <= hi
                    if frei and maske is not None and v >= maske[0] and hi >= maske[1] and lo <= maske[2]:
                        frei = False                    # Fenster liegt (teilweise) auf dem eigenen Auto
                    if frei and n < AUFTRAEGE_MAX:
                        k = 5 * n
                        a_[k] = int(v)
                        a_[k + 1] = 0 if seite < 0 else 1
                        a_[k + 2] = lo
                        a_[k + 3] = hi
                        a_[k + 4] = uv if uv >= 0 else 0
                        n += 1
                v += schritt
    return n


def fenster_suche_py(buf, w, jobs, n, thr, kon, erg):
    """In jedem Fenster die Kante suchen, die der Vorhersage am naechsten liegt (KEINE, wenn keine)."""
    gefunden = 0
    for k in range(n):
        i = 5 * k
        v, seite, lo, hi, uv = jobs[i], jobs[i + 1], jobs[i + 2], jobs[i + 3], jobs[i + 4]
        row = v * w
        beste = KEINE
        bd = KEINE
        if seite == 0:
            # linke Randlinie: Linie liegt links von der Kante, also nach links hell -> dunkel
            x = hi
            while x >= lo:
                a, b = buf[row + x], buf[row + x - 2]
                if a - b > thr and b * 100 < a * kon:
                    d = abs(x - 1 - uv)
                    if d < bd:
                        bd, beste = d, x - 1
                x -= 1
        else:
            x = lo
            while x <= hi:
                a, b = buf[row + x], buf[row + x + 2]
                if a - b > thr and b * 100 < a * kon:
                    d = abs(x + 1 - uv)
                    if d < bd:
                        bd, beste = d, x + 1
                x += 1
        erg[k] = beste
        if beste != KEINE:
            gefunden += 1
    return gefunden


_VIPER_SRC = """
@micropython.viper
def fenster_suche_vp(buf, w: int, jobs, n: int, thr: int, kon: int, erg) -> int:
    p = ptr8(buf)
    j = ptr16(jobs)
    o = ptr16(erg)
    gefunden = 0
    k = 0
    while k < n:
        i = 5 * k
        v = int(j[i])
        seite = int(j[i + 1])
        lo = int(j[i + 2])
        hi = int(j[i + 3])
        uv = int(j[i + 4])
        row = v * w
        beste = 0xFFFF
        bd = 0xFFFF
        if seite == 0:
            x = hi
            while x >= lo:
                a = int(p[row + x])
                b = int(p[row + x - 2])
                if a - b > thr and b * 100 < a * kon:
                    d = x - 1 - uv
                    if d < 0:
                        d = 0 - d
                    if d < bd:
                        bd = d
                        beste = x - 1
                x -= 1
        else:
            x = lo
            while x <= hi:
                a = int(p[row + x])
                b = int(p[row + x + 2])
                if a - b > thr and b * 100 < a * kon:
                    d = x + 1 - uv
                    if d < 0:
                        d = 0 - d
                    if d < bd:
                        bd = d
                        beste = x + 1
                x += 1
        o[k] = beste
        if beste != 0xFFFF:
            gefunden += 1
        k += 1
    return gefunden
"""


def _waehle(buf, w, n, thr, kon):
    """Viper nehmen, wenn es geht und auf diesem Bild dasselbe findet wie Python, sonst Python."""
    try:
        import micropython
        g = {"micropython": micropython}
        exec(_VIPER_SRC, g)
        vp = g["fenster_suche_vp"]
        e1 = array("H", [0] * AUFTRAEGE_MAX)
        e2 = array("H", [0] * AUFTRAEGE_MAX)
        n1 = fenster_suche_py(buf, w, _auftraege, n, thr, kon, e1)
        n2 = vp(buf, w, _auftraege, n, thr, kon, e2)
        if n1 == n2 and list(e1[:n]) == list(e2[:n]):
            print("Kantensuche 2.0: Viper (schnell)")
            return vp
        print("WARNUNG: Kantensuche 2.0, Viper-Ergebnis weicht ab -> Python")
    except Exception as e:
        print("Kantensuche 2.0: Viper nicht verfuegbar (%s) -> Python" % e)
    return fenster_suche_py


try:
    from time import ticks_diff as _ticks_diff
    from time import ticks_us as _ticks_us
except ImportError:                     # PC
    import time as _time

    def _ticks_us():
        return int(_time.perf_counter() * 1000000)

    def _ticks_diff(a, b):
        return a - b

TEILE = {}      # Rechenzeit je Teil von 2.0 (us, aufsummiert); main_v2.py gibt sie alle 50 Bilder aus und leert sie


def _teil(name, t0):
    t = _ticks_us()
    TEILE[name] = TEILE.get(name, 0) + _ticks_diff(t, t0)
    return t


def suchen(buf, w, h, zeilen, modell, schwelle, kontrast, maske=None):
    """Kanten (x, y, seite, v) in mm fuer die Bildzeilen 'zeilen' (Liste von v), gesucht um die Vorhersage."""
    t = _ticks_us()
    linien = randlinien(modell)
    t = _teil("Suche: Randlinien", t)
    n = auftraege(zeilen, linien, w, maske)
    t = _teil("Suche: Fenster", t)
    if n == 0:
        return []
    if _suche[0] is None:
        _suche[0] = _waehle(buf, w, n, schwelle, kontrast)
    _suche[0](buf, w, _auftraege, n, schwelle, kontrast, _ergebnis)
    t = _teil("Suche: Viper", t)
    kanten = []
    for k in range(n):
        u = _ergebnis[k]
        if u == KEINE:
            continue
        v = _auftraege[5 * k]
        p = boden(v, u)
        if p is not None:
            kanten.append((p[0], p[1], -1 if _auftraege[5 * k + 1] == 0 else 1, v))
    _teil("Suche: Boden", t)
    return kanten
