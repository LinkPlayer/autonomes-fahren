"""Kantensuche (Version 2.1): die Innenkanten der Randlinien im Kantenbild (Sobel, kantenbild.py) finden.

Zwei Arten zu suchen, beide in denselben Bildzeilen (v2.ZEILEN_ABSTAND):
  - gezielt (suchen): Das Spurmodell rechnet vor, wo die Randlinie in jeder Zeile liegen muss, gesucht wird nur in
    einem Fenster darum (so breit, wie das Modell unsicher ist). Die Kante, die der Vorhersage am naechsten liegt,
    gewinnt. An einer Kreuzung bleibt die Suche so bei der eigenen Randlinie, statt die kreuzende Linie zu nehmen.
  - Startsuche (startsuche): ohne Modell (Start, Spur verloren) wie der Zeilen-Scanner von 1.0, von der Mitte nach
    aussen bis zur ersten Kante, die Mitte wandert von Zeile zu Zeile mit.

Kante = Anfang eines Laufs von Kantenpixeln, von der Spur her gesehen (wie 1.0: das letzte helle Pixel vor der
schwarzen Linie). Das Kantenbild hat kein Vorzeichen, deshalb zaehlt eine Kante nur, wenn die Spurseite im Graubild
heller ist als die Linienseite (2 Pixel je Seite, mindestens 'heller' mehr). So werden Aussenkanten der Linie
(schwarz -> Boden) und dunkle Flecken auf der Spur nicht genommen.

Dazu prueft seiten_zaehlen() an jeder gefundenen Kante wie 1.0, ob das Auto neben der Strecke steht (hinter der
Linie heller als davor).

Die Pixelarbeit machen Viper-Funktionen (Maschinencode auf der Kamera). Jede steht als Text im Programm; beim Laden
werden Viper- und Python-Fassung mit kuenstlichen Daten verglichen, Viper nur, wenn beide gleich rechnen.
Schalter: VIPER und VIPER_AUS in spurmodell.py (Namen: fenster, suche, start, seiten).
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
_ergebnis = array("H", [0] * AUFTRAEGE_MAX)            # je Fenster: gefundene Spalte oder KEINE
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


def _randlinien_arrays(modell):
    """Randlinien mit numpy/ulab: (n, u, v, ok, sq), u/v/ok erst n Punkte links, dann n rechts; sq (n) =
    Unsicherheit quer (mm) an den n Kurvenpunkten 0, j, 2j ... bis S_BIS."""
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
    if _s_np[0] != (n, j):
        _s_np[0] = (n, j)
        _s_np[1] = np.array([i * j * SM.SCHRITT for i in range(n)])
    sp = _s_np[1] - s_best
    spiel = np.where(sp > 0.0, sp * sp * (0.5 * SM.KAP_UNBESTAETIGT), 0.0)
    sq = np.sqrt(np.maximum(hph, 0.0) + spiel * spiel)
    x0, y0 = xs[0:n * j:j], ys[0:n * j:j]
    ox, oy = nx * SM.HALB, ny * SM.HALB
    u, v, ok = bild_np(np.concatenate((x0 - ox, x0 + ox)), np.concatenate((y0 - oy, y0 + oy)))
    return n, u, v, ok, sq


_s_np = [None, None]     # (n, j), Bogenlaenge der Randlinien-Punkte als Array


def _randlinien_np(modell):
    """randlinien() mit numpy/ulab (Tupel, z. B. fuers Zeichnen)."""
    n, u, v, ok, sq = _randlinien_arrays(modell)
    ul, vl, okl, sql = u.tolist(), v.tolist(), ok.tolist(), sq.tolist()
    return {-1: [(ul[i], vl[i], sql[i]) if okl[i] > 0.5 else None for i in range(n)],
            1: [(ul[n + i], vl[n + i], sql[i]) if okl[n + i] > 0.5 else None for i in range(n)]}


def _mm_pro_pixel(v, w):
    m = _mmpx.get(v)
    if m is None:
        p0, p1 = boden(v, w // 2), boden(v, w // 2 + 1)
        m = math.sqrt((p1[0] - p0[0]) ** 2 + (p1[1] - p0[1]) ** 2) if (p0 and p1) else 3.0
        _mmpx[v] = m
    return m


def auftraege(zeilen, linien, w, maske=None):
    """Suchfenster fuer die Bildzeilen 'zeilen' (gleichmaessiger Abstand, absteigend, z. B. 230, 224, ...) aus den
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
            # Zeilen im halboffenen Bereich [lo_v, hi_v) (jede Zeile nur einmal pro Linienstueck)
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


# ---------------------------------------------------------------------------------- Viper-Funktionen
# Kante im Fenster: Anfang eines Laufs von Kantenpixeln von der Spurseite her (linke Linie: Spur rechts davon, also
# das rechte Ende des Laufs), Spurseite heller als die Linienseite. Die naechste zur Vorhersage uv gewinnt.
# Fenster liegen in 2 ... w-3 (auftraege, fenster): alle Zugriffe x-2 ... x+2 bleiben in der Zeile.
_SUCHE_SRC = """
@micropython.viper
def suche(karte, grau, w: int, jobs, n: int, heller: int, erg) -> int:
    K = ptr8(karte)
    G = ptr8(grau)
    J = ptr16(jobs)
    O = ptr16(erg)
    gefunden = 0
    k = 0
    while k < n:
        i = 5 * k
        row = int(J[i]) * w
        s = int(J[i + 1])
        lo = int(J[i + 2])
        hi = int(J[i + 3])
        uv = int(J[i + 4])
        beste = 0xFFFF
        bd = 0xFFFF
        if s == 0:
            x = hi
            while x >= lo:
                p = row + x
                if int(K[p]) != 0:
                    if x == hi or int(K[p + 1]) == 0:
                        if int(G[p + 1]) + int(G[p + 2]) > int(G[p - 1]) + int(G[p - 2]) + heller:
                            d = x - uv
                            if d < 0:
                                d = 0 - d
                            if d < bd:
                                bd = d
                                beste = x
                x -= 1
        else:
            x = lo
            while x <= hi:
                p = row + x
                if int(K[p]) != 0:
                    if x == lo or int(K[p - 1]) == 0:
                        if int(G[p - 1]) + int(G[p - 2]) > int(G[p + 1]) + int(G[p + 2]) + heller:
                            d = x - uv
                            if d < 0:
                                d = 0 - d
                            if d < bd:
                                bd = d
                                beste = x
                x += 1
        O[k] = beste
        if beste != 0xFFFF:
            gefunden += 1
        k += 1
    return gefunden
"""

# Startsuche wie der Zeilen-Scanner von 1.0, im Kantenbild: von der Mitte nach aussen bis zum ersten Lauf, dessen
# Spurseite heller ist (Laeufe mit falscher Richtung werden uebersprungen). Mitte wandert mit (Breite der letzten
# Zeile mit beiden Kanten). Ab Zeile mo zwischen ml und mr ist das eigene Auto: dort beginnt die Suche an dessen
# Rand. Sind beide Kanten einer Zeile keine halbe Breite der letzten Zeile auseinander, liegt etwas auf der Spur
# (18.12.: die Stossstange knapp ueber der Maske, auto_007): diese Zeile zaehlt nicht. Ausgabe wie die gezielte Suche (jobs/erg: erst alle linken, dann alle rechten Kanten, je Zeile absteigend)
# und fuer die Anzeige wie 1.0 (out: Zeile, links, rechts). par: Mitte, mo, ml, mr, heller; zurueck in par[5]: Mitte
# der untersten Zeile mit beiden Kanten (Start fuers naechste Bild) oder 0xFFFF.
_START_SRC = """
@micropython.viper
def start(karte, grau, w: int, zeilen, nz: int, par, jobs, erg, out) -> int:
    K = ptr8(karte)
    G = ptr8(grau)
    Z = ptr16(zeilen)
    P = ptr32(par)
    J = ptr16(jobs)
    E = ptr16(erg)
    O = ptr16(out)
    center = int(P[0])
    mo = int(P[1])
    ml = int(P[2])
    mr = int(P[3])
    heller = int(P[4])
    unten = 0xFFFF
    lastw = 0
    gefunden = 0
    r = 0
    while r < nz:
        v = int(Z[r])
        row = v * w
        xl = center
        xr = center
        if v >= mo and mr > ml:
            if xl > ml:
                xl = ml
            if xr < mr:
                xr = mr
        if xl > w - 3:
            xl = w - 3
        if xr < 2:
            xr = 2
        left = 0xFFFF
        x = xl
        while x >= 2:
            p = row + x
            if int(K[p]) != 0:
                if int(G[p + 1]) + int(G[p + 2]) > int(G[p - 1]) + int(G[p - 2]) + heller:
                    left = x
                    break
                while x >= 2 and int(K[row + x]) != 0:
                    x -= 1
            else:
                x -= 1
        right = 0xFFFF
        x = xr
        while x <= w - 3:
            p = row + x
            if int(K[p]) != 0:
                if int(G[p - 1]) + int(G[p - 2]) > int(G[p + 1]) + int(G[p + 2]) + heller:
                    right = x
                    break
                while x <= w - 3 and int(K[row + x]) != 0:
                    x += 1
            else:
                x += 1
        if left != 0xFFFF and right != 0xFFFF and lastw > 0 and 2 * (right - left) < lastw:
            left = 0xFFFF
            right = 0xFFFF
        O[3 * r] = v
        O[3 * r + 1] = left
        O[3 * r + 2] = right
        i = 5 * r
        J[i] = v
        J[i + 1] = 0
        J[i + 2] = 0
        J[i + 3] = 0
        J[i + 4] = 0
        E[r] = left
        i = 5 * (nz + r)
        J[i] = v
        J[i + 1] = 1
        J[i + 2] = 0
        J[i + 3] = 0
        J[i + 4] = 0
        E[nz + r] = right
        if left != 0xFFFF:
            gefunden += 1
        if right != 0xFFFF:
            gefunden += 1
        if left != 0xFFFF and right != 0xFFFF:
            lastw = right - left
            center = (left + right) >> 1
            if unten == 0xFFFF:
                unten = center
        elif left != 0xFFFF and lastw > 0:
            center = left + (lastw >> 1)
        elif right != 0xFFFF and lastw > 0:
            center = right - (lastw >> 1)
        if center < 2:
            center = 2
        if center > w - 3:
            center = w - 3
        r += 1
    P[5] = unten
    return gefunden
"""

# "Neben der Strecke?" wie seite() in 1.0, fuer jede gefundene Kante: innen (3-6 Pixel zur Spur hin) gegen hinter der
# Linie (dort, wo es nach der Linie wieder hell wird, hoechstens lim[v] Pixel weit). 1: innen heller (auf der Spur),
# -1: hinter der Linie heller (Auto steht neben der Spur und sieht die Linie von aussen), 0: unklar (Bildrand,
# Nachbarspur). Zurueck: Anzahl 1 + 4096 * Anzahl -1.
_SEITEN_SRC = """
@micropython.viper
def seiten(grau, w: int, jobs, erg, n: int, lim, abst0: int) -> int:
    G = ptr8(grau)
    J = ptr16(jobs)
    E = ptr16(erg)
    L = ptr8(lim)
    n_innen = 0
    n_aussen = 0
    k = 0
    while k < n:
        x = int(E[k])
        if x != 0xFFFF:
            v = int(J[5 * k])
            r = 1
            if int(J[5 * k + 1]) == 0:
                r = -1
            row = v * w
            ergebnis = 0
            ok = 1
            s = 0
            j = 3
            while j < 7:
                xx = x - r * j
                if xx < 0 or xx >= w:
                    ok = 0
                    break
                s += int(G[row + xx])
                j += 1
            if ok != 0:
                innen = s >> 2
                tief = int(G[row + x])
                hell = 0
                xx = x
                m = int(L[v])
                j = 1
                while j < m:
                    xx = x + r * j
                    if xx < 0 or xx >= w:
                        ok = 0
                        break
                    g = int(G[row + xx])
                    if g < tief:
                        tief = g
                    elif g - tief > ((innen - tief) >> 1):
                        hell = 1
                        break
                    j += 1
                if ok != 0:
                    if hell == 0:
                        ergebnis = 1
                    else:
                        s = 0
                        j = 1
                        while j < 5:
                            x2 = xx + r * j
                            if x2 < 0 or x2 >= w:
                                ok = 0
                                break
                            s += int(G[row + x2])
                            j += 1
                        if ok != 0:
                            aussen = s >> 2
                            ab = innen >> 3
                            if ab < abst0:
                                ab = abst0
                            if aussen > innen + ab:
                                ergebnis = 0 - 1
                            elif innen > aussen + ab:
                                ergebnis = 1
            if ergebnis > 0:
                n_innen += 1
            elif ergebnis < 0:
                n_aussen += 1
        k += 1
    return n_innen + (n_aussen << 12)
"""

# auftraege() in ganzen Zahlen (Viper): Bildpunkte der Randlinien, u in 1/32 Pixel, v in 1/16 Pixel (je + 32768,
# v = 0: ungueltig), sigma in 1/16 mm, je Bildzeile g = 3 / mm_pro_pixel * 1024. Ausgabe je Seite nach Zeile
# absteigend (nah -> fern), bei gleicher Zeile nach Linienstueck: so, wie v2.zusammenhang die Kanten braucht.
# Produkte bleiben unter 2^31, weil u auf +-1000 und v auf -500 ... 740 Pixel begrenzt werden (Punkte weit
# ausserhalb des Bilds) und sigma auf 4000 mm (das Fenster ist dann ohnehin am breitesten).
_FENSTER_SRC = """
@micropython.viper
def fenster(pts, npt: int, zeilen, gz, nz: int, par, jobs) -> int:
    P = ptr16(pts)
    Z = ptr16(zeilen)
    G = ptr16(gz)
    Q = ptr32(par)
    J = ptr16(jobs)
    w = int(Q[0])
    m0 = int(Q[1])
    m1 = int(Q[2])
    m2 = int(Q[3])
    nmax = int(Q[4])
    fmin = int(Q[5])
    fmax = int(Q[6])
    sb = 4 * npt
    n = 0
    s = 0
    while s < 2:
        ub = s * npt
        vb = 2 * npt + s * npt
        r = 0
        while r < nz:
            v = int(Z[r])
            v16 = (v << 4) + 32768
            g = int(G[r])
            i = 0
            while i < npt - 1:
                va = int(P[vb + i])
                vc = int(P[vb + i + 1])
                if va != 0 and vc != 0 and va != vc:
                    lo_v = va
                    hi_v = vc
                    if vc < va:
                        lo_v = vc
                        hi_v = va
                    if v16 >= lo_v and v16 < hi_v:
                        num = v16 - va
                        den = vc - va
                        if den < 0:
                            num = 0 - num
                            den = 0 - den
                        d = int(P[ub + i + 1]) - int(P[ub + i])
                        if d < 0:
                            du = 0 - (num * (0 - d)) // den
                        else:
                            du = (num * d) // den
                        d = int(P[sb + i + 1]) - int(P[sb + i])
                        if d < 0:
                            ds = 0 - (num * (0 - d)) // den
                        else:
                            ds = (num * d) // den
                        uv = (int(P[ub + i]) + du - 32752) >> 5
                        fen = fmin + (((int(P[sb + i]) + ds) * g) >> 14)
                        if fen > fmax:
                            fen = fmax
                        lo = uv - fen
                        if lo < 2:
                            lo = 2
                        hi = uv + fen
                        if hi > w - 3:
                            hi = w - 3
                        if lo <= hi and n < nmax:
                            if v < m0 or hi < m1 or lo > m2:
                                k = 5 * n
                                J[k] = v
                                J[k + 1] = s
                                J[k + 2] = lo
                                J[k + 3] = hi
                                if uv < 0:
                                    uv = 0
                                J[k + 4] = uv
                                n += 1
                i += 1
            r += 1
        s += 1
    return n
"""

_f = {}                  # Name -> (Funktion, Viper ja/nein), beim Laden bestimmt (_pruefen)
_zeilen_merk = [None, None, None]     # Schluessel, Bildzeilen und g je Zeile (array H)


def _probe_bild(z, w, h):
    """Kuenstliches Bild fuer die Proben: helle Spur, schwarze Linien, Rauschen; dazu ein Kantenbild."""
    grau = bytearray(w * h)
    karte = bytearray(w * h)
    for y in range(h):
        l, r = 40 + z(30) + y // 3, 250 - z(30) - y // 3
        for x in range(w):
            if l - 8 <= x < l or r < x <= r + 8:
                g = 20 + z(30)                  # Linie
            elif l <= x <= r:
                g = 190 + z(50)                 # Spur
            else:
                g = 100 + z(60)                 # Boden
            if z(17) == 0:
                g = z(256)
            grau[y * w + x] = g
            karte[y * w + x] = 1 if (z(9) == 0 or x in (l - 1, l, r, r + 1, l - 9, r + 9)) else 0
    return grau, karte


def _pruefen():
    """Alle Viper-Funktionen dieses Moduls beim Laden mit kuenstlichen Daten pruefen (viper_waehlen)."""
    import spurmodell as SM
    np = SM.np
    w, h = 320, 10
    z = SM.Zufall(11)
    grau, karte = _probe_bild(z, w, h)
    jobs = array("H", [0] * (5 * 40))
    nj = 0
    for v in range(2, h - 1, 2):
        for s in (0, 1):
            lo = 2 + z(150) if s == 0 else 120 + z(150)
            hi = min(w - 3, lo + z(60))
            k = 5 * nj
            jobs[k], jobs[k + 1], jobs[k + 2], jobs[k + 3], jobs[k + 4] = v, s, lo, hi, lo + z(hi - lo + 1)
            nj += 1
    lim = bytearray([6 + z(30) for _ in range(h)])
    zeilen = array("H", list(range(h - 2, 0, -1)))

    def probe_suche(f, viper):
        erg = array("H", [0] * nj)
        n = f(karte, grau, w, jobs, nj, 20, erg)
        return n, list(erg)
    _f["suche"] = SM.viper_waehlen(_SUCHE_SRC, "suche", probe_suche)

    def probe_start(f, viper):
        aus = []
        for mitte, maske in ((150, (8, 95, 212)), (60, (240, 0, 0)), (300, (5, 0, 319)), (2, (240, 0, 0))):
            par = array("i", [mitte, maske[0], maske[1], maske[2], 20, 0])
            j = array("H", [0] * (10 * len(zeilen)))
            e = array("H", [0] * (2 * len(zeilen)))
            o = array("H", [0] * (3 * len(zeilen)))
            n = f(karte, grau, w, zeilen, len(zeilen), par, j, e, o)
            aus.append((n, par[5], list(j), list(e), list(o)))
        return aus
    _f["start"] = SM.viper_waehlen(_START_SRC, "start", probe_start)

    erg_s = array("H", [z(w) if z(4) else KEINE for _ in range(nj)])

    def probe_seiten(f, viper):
        return f(grau, w, jobs, erg_s, nj, lim, 15)
    _f["seiten"] = SM.viper_waehlen(_SEITEN_SRC, "seiten", probe_seiten)
    if np is None:
        _f["fenster"] = (SM.uebersetzen(_FENSTER_SRC, "fenster", False)[0], False)
        return
    z = SM.Zufall(5)
    npt = 31
    pts = []
    for seite in (0, 1):
        u = 32768 + 32 * (60 + 140 * seite + z(80))
        for i in range(npt):
            u += 32 * (z(30) - 15) + z(32)
            pts.append(u)
    for seite in (0, 1):
        v = 32768 + 16 * 236
        for i in range(npt):
            v -= 16 * (z(9) - 1) + z(16)                        # meist nach oben, manchmal zurueck
            pts.append(0 if z(15) == 0 else v)
    for i in range(npt):
        pts.append(16 * (5 + z(300)))
    zl = array("H", list(range(230, 35, -6)))
    g = array("H", [400 + 60 * i for i in range(len(zl))])
    par = array("i", [320, 165, 95, 212, AUFTRAEGE_MAX, FENSTER_MIN, FENSTER_MAX])

    def probe_fenster(f, viper):
        jb = array("H", [0] * (5 * AUFTRAEGE_MAX))
        n = f(np.array(pts, dtype=np.uint16) if viper else pts, npt, zl, g, len(zl), par, jb)
        return n, list(jb[:5 * n])
    _f["fenster"] = SM.viper_waehlen(_FENSTER_SRC, "fenster", probe_fenster)


def _funktion(name):
    if name not in _f:
        _pruefen()
    return _f[name][0]


def _auftraege_np(zeilen, n_p, u, v, ok, sq, w, maske):
    """auftraege() fuer die Randlinien als Arrays (_randlinien_arrays), in ganzen Zahlen: Fenster in _auftraege,
    je Seite nach Zeile absteigend. -> Anzahl."""
    import spurmodell as SM
    np = SM.np
    if not zeilen:
        return 0
    key = (zeilen[0], zeilen[-1], len(zeilen), w)
    if _zeilen_merk[0] != key:
        z = sorted(zeilen, reverse=True)
        _zeilen_merk[0] = key
        _zeilen_merk[1] = array("H", z)
        _zeilen_merk[2] = array("H", [min(65535, int(3.0 / max(_mm_pro_pixel(int(a), w), 0.5) * 1024.0 + 0.5))
                                      for a in z])
    Z, G = _zeilen_merk[1], _zeilen_merk[2]
    U = np.floor(np.clip(u, -1000.0, 1000.0) * 32.0 + 32768.5)
    V = np.floor(np.clip(v, -500.0, 740.0) * 16.0 + 32768.5) * ok
    S = np.floor(np.clip(sq, 0.0, 4000.0) * 16.0 + 0.5)
    pts = np.array(np.concatenate((U, V, S)), dtype=np.uint16)
    par = array("i", [w, maske[0] if maske else 65535, maske[1] if maske else 0, maske[2] if maske else 0,
                      AUFTRAEGE_MAX, FENSTER_MIN, FENSTER_MAX])
    if "fenster" not in _f:
        _pruefen()
    f, viper = _f["fenster"]
    if viper and pts.itemsize == 2:
        SM.spur("Viper fenster ...")
        n = f(pts, n_p, Z, G, len(Z), par, _auftraege)
        SM.spur("Viper fenster ok")
        return n
    if viper:
        f = SM.uebersetzen(_FENSTER_SRC, "fenster", False)[0]
    return f(pts.tolist(), n_p, Z, G, len(Z), par, _auftraege)


from spurmodell import TEILE, _teil, _ticks_us  # noqa: E402,F401  (Rechenzeit je Teil, main_v2.py gibt sie aus)


def suchen(karte, grau, w, zeilen, modell, maske, heller):
    """Gezielte Suche: Fenster um die vorhergesagten Randlinien in den Bildzeilen 'zeilen' (absteigend), darin die
    Kante im Kantenbild 'karte', die der Vorhersage am naechsten liegt. -> (Anzahl Fenster, Anzahl gefunden);
    Fenster in _auftraege, Spalten in _ergebnis (kanten() macht daraus Bodenpunkte)."""
    import spurmodell as SM
    t = _ticks_us()
    SM.spur("gezielte Suche: Randlinien ...")
    if SM.VEKTOR and hasattr(modell, "_kurve_np"):
        n_p, u, v, ok, sq = _randlinien_arrays(modell)
        t = _teil("Suche: Randlinien", t)
        SM.spur("Fenster ...")
        n = _auftraege_np(zeilen, n_p, u, v, ok, sq, w, maske)
    else:
        linien = randlinien(modell)
        t = _teil("Suche: Randlinien", t)
        n = auftraege(zeilen, linien, w, maske)
    t = _teil("Suche: Fenster", t)
    SM.spur("%d Fenster; Kantensuche ..." % n)
    gefunden = _funktion("suche")(karte, grau, w, _auftraege, n, heller, _ergebnis) if n else 0
    _teil("Suche: Viper", t)
    return n, gefunden


def startsuche(karte, grau, w, zeilen, start, maske, heller, out):
    """Suche ohne Modell wie der Scanner von 1.0 (Zeilen absteigend, array H). -> (Anzahl Eintraege in
    _auftraege/_ergebnis = 2 * Zeilen, Mitte der untersten Zeile mit beiden Kanten oder KEINE). out: Zeile, links,
    rechts je Zeile (Anzeige)."""
    nz = len(zeilen)
    par = array("i", [int(start), maske[0], maske[1], maske[2], heller, 0])
    _funktion("start")(karte, grau, w, zeilen, nz, par, _auftraege, _ergebnis, out)
    return 2 * nz, par[5]


def seiten_zaehlen(grau, w, n, lim, abstand):
    """Fuer die gefundenen Kanten in _auftraege/_ergebnis (n Eintraege): (von innen gesehen, von aussen gesehen)."""
    if n == 0:
        return 0, 0
    c = _funktion("seiten")(grau, w, _auftraege, _ergebnis, n, lim, abstand)
    return c & 4095, c >> 12


def kanten(n):
    """Gefundene Kanten (n Eintraege in _auftraege/_ergebnis) als Bodenpunkte: mit numpy/ulab spurmodell.Kanten
    (Arrays), sonst Liste (x, y, seite, v); je Seite von nah nach fern."""
    import spurmodell as SM
    t = _ticks_us()
    if SM.VEKTOR:
        from boden import boden_np
        np = SM.np
        if n == 0:
            return SM.Kanten(np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.uint16), 0)
        J = np.frombuffer(_auftraege, dtype=np.uint16)
        U = np.frombuffer(_ergebnis, dtype=np.uint16)[0:n]
        da = U != KEINE
        V = J[0:5 * n:5][da]
        S = J[1:5 * n:5][da]
        U = U[da]
        if len(V) == 0:
            return SM.Kanten(np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.uint16), 0)
        X, Y, ok = boden_np(V, U)
        da = ok > 0.5
        V = V[da]
        S = S[da]
        k = SM.Kanten(X[da], Y[da], S * 2.0 - 1.0, V, 0)
        k.n_links = len(V) - int(np.sum(S))
        _teil("Suche: Boden", t)
        return k
    erg = []
    for k in range(n):
        u = _ergebnis[k]
        if u == KEINE:
            continue
        v = _auftraege[5 * k]
        p = boden(v, u)
        if p is not None:
            erg.append((p[0], p[1], -1 if _auftraege[5 * k + 1] == 0 else 1, v))
    _teil("Suche: Boden", t)
    return erg


_pruefen()
