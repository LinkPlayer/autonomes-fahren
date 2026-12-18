"""Version 2.0, Kern fuer Kamera und PC: 1.0 (Scanner, Kreuzung, Ziellinie) + Spurmodell -> nah/mitte/fern.

Laeuft unveraendert auf der Kamera (MicroPython, ohne numpy) und am PC (programm_v2.py, Simulation, Pruefstand).
Das Programm von 1.0 wird als Modul uebergeben (M1); von dort kommen Scanner und Einstellungen.
"""
import math

import kantensuche as KS
import spurmodell as SM
from boden import boden

from kantensuche import TEILE, _teil, _ticks_us  # noqa: E402  (Rechenzeit je Teil, siehe kantensuche.py)

GRAD = 0.017453292519943295      # pi / 180 (math.radians fehlt in manchen MicroPython-Versionen)

Y_FAHRZEUG = 170        # Zeile kurz vor der Stossstange: dort liegt die Fahrzeugmitte in Spalte X_MITTE
# Zielpunkte: Punkt der Spurmitte im Abstand L von der Hinterachse, gemeldet als seitlicher Versatz wie bei 1.0.
# Der K64 rechnet e = 0,5 nah + 0,35 mitte + 0,15 fern und lenkt u = Kp * e. Liegt das Auto auf einer Kreisbahn
# (Radius R) in der Spurmitte, ist der Versatz eines Zielpunkts L^2 / 2R; der Regler wirkt dann wie "Pure Pursuit"
# mit dem Abstand L_ers, L_ers^2 = 0,5 L_nah^2 + 0,35 L_mitte^2 + 0,15 L_fern^2, und faehrt Kurven ohne bleibenden
# Fehler, wenn Kp dazu passt: L_ers^2 = 2 * Radstand / (Kp * Lenkwinkel je mm Versatz). Echtes Auto (34,5 Grad bei
# u = 1, Radstand 210 mm, Kp 1,3): L_ers ~ 370 mm (ohne Lenkspiel und Schlupf). Mit 260/390/600 mm: L_ers = 375 mm.
# Simulation mit gemessener Kamera (15.12., Kp 2,0 wie in der Firmware): 0,9-fach waere im Mittel genauer, faehrt aber
# bei 20 Bildern/s raus; 0,8-fach schon bei 30. 260/390/600 ist der robuste Wert und passt am besten zu Kp 2,0.
# Die Zeilen von 1.0 liegen mit der gemessenen Kamera 421/619/1112 mm vor der Hinterachse, also L_ers ~ 640 mm:
# das Auto lenkt in Kurven zu stark und schneidet sie (Simulation 15.12.: 1.0 im Mittel 6-13 cm neben der Mitte,
# in der Acht raus).
ZIEL_MM = (260.0, 390.0, 600.0)
VERSION = "2.0-modell"


_abstaende = {}


def _abstaende_fuer(y_nah, y_mitte, y_fern, x_mitte):
    """Abstaende der drei Zielpunkte (mm von der Hinterachse, ZIEL_MM) und Querlage der Fahrzeugmitte (mm).
    (Die Zeilen von 1.0 bleiben Argumente, damit Aufrufer wie bisher fragen koennen.)"""
    key = (y_nah, y_mitte, y_fern, x_mitte, ZIEL_MM)
    if key not in _abstaende:
        p = boden(Y_FAHRZEUG, x_mitte)
        _abstaende[key] = (list(ZIEL_MM), p[0] if p else 0.0)
    return _abstaende[key]


GEZIELT = True          # Kanten dort suchen, wo das Modell sie erwartet (kantensuche.py), statt die ersten von innen
GEZIELT_SIGMA = 40.0    # ... aber nur, wenn das Modell die seitliche Lage so genau kennt (mm, 1 Sigma)
GEZIELT_MIN = 12        # ... und so viele Kanten findet (bei voller Zeilenzahl; wird durch ZEILEN_JEDE geteilt), sonst Scanner
ZEILEN_JEDE = 3         # gezielte Suche nur in jeder 3. Zeile des Scanners (6 Pixel Abstand): weniger Kanten, spart
                        # auf der Kamera viel Rechenzeit (Python-Arbeit je Kante); Simulation und Aufnahmen gleich (17.12.)
GEZIELT_MIN_KLEIN = 6   # ... GEZIELT_MIN wird durch ZEILEN_JEDE geteilt, aber nicht unter diese Zahl (sonst auto_002 Sprung)
SPRUNG_MM = 120.0       # Kanten zweier Zeilen hintereinander (derselben Seite) hoechstens so weit auseinander ...
LUECKE_ZEILEN = 3       # ... hoechstens so viele ausgewertete Zeilen ohne Kante dazwischen ...
KNICK_GRAD = 35.0       # ... und kein Knick: eine Randlinie biegt sich auf 6 cm hoechstens ~16 Grad (innen in der
KNICK_BASIS = 60.0      #     Kurve, R 22 cm). Ein Knick ist das Ende der Linie (Kreuzung, Seitenarm).
NAH_MM = 450.0          # verbunden heisst auch: die Linie beginnt nah am Auto (sonst ist es ein loses Stueck weiter vorn)


def kanten_aus_zeilen(out, n, keine):
    """Kanten des Scanners von 1.0 als Bodenpunkte (x, y, seite, v); mit numpy/ulab als SM.Kanten (Arrays)."""
    if SM.VEKTOR:
        return _kanten_aus_zeilen_np(out, n, keine)
    kanten = []
    for seite, spalte in ((-1, 1), (1, 2)):
        for i in range(n):
            u = out[3 * i + spalte]
            if u != keine:
                p = boden(out[3 * i], u)
                if p is not None:
                    kanten.append((p[0], p[1], seite, out[3 * i]))
    return kanten


def _kanten_aus_zeilen_np(out, n, keine):
    np = SM.np
    from boden import boden_np
    if n <= 0:
        return SM.Kanten(np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.uint16), 0)
    try:
        O = np.frombuffer(out, dtype=np.uint16)
    except (TypeError, ValueError):
        O = np.array(list(out[:3 * n]), dtype=np.uint16)
    V = O[0:3 * n:3]
    teile = []
    for spalte in (1, 2):
        U = O[spalte:3 * n:3]
        da = U != keine
        Vs = V[da]
        X, Y, ok = boden_np(Vs, U[da])
        g = ok > 0.5
        teile.append((X[g], Y[g], Vs[g]))
    nl, nr = len(teile[0][0]), len(teile[1][0])
    return SM.Kanten(np.concatenate((teile[0][0], teile[1][0])), np.concatenate((teile[0][1], teile[1][1])),
                     np.concatenate((np.zeros(nl) - 1.0, np.ones(nr))), np.concatenate((teile[0][2], teile[1][2])),
                     nl)


def _richtung(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.sqrt(dx * dx + dy * dy)
    return (dx / n, dy / n) if n > 1e-9 else None


def zusammenhang(kanten, schritt):
    """(x, y, seite, v) -> (x, y, seite, verbunden, richtung).
    verbunden = die Kante haengt ohne Luecke, ohne Sprung und ohne Knick an den Kanten derselben Seite naeher am Auto.
    Was dahinter liegt, kann zu einem anderen Teil der Strecke gehoeren (Kreuzung: dort endet die eigene Randlinie
    und geht in die der kreuzenden Spur ueber). richtung = Laufrichtung der Linie an der Kante (Einheitsvektor,
    aus den Nachbarkanten derselben Seite) oder None.
    SM.Kanten (Arrays, je Seite schon von nah nach fern) rechnet _zusammenhang_np: Viper auf der Kamera."""
    if isinstance(kanten, SM.Kanten):
        return _zusammenhang_np(kanten, schritt)
    erg = []
    cos_knick = math.cos((KNICK_GRAD) * GRAD)
    b2 = KNICK_BASIS * KNICK_BASIS
    h2 = (0.5 * KNICK_BASIS) * (0.5 * KNICK_BASIS)
    s2 = SPRUNG_MM * SPRUNG_MM
    luecke_px = (LUECKE_ZEILEN + 1) * schritt      # Luecke in Pixeln (gilt auch, wenn nur jede 2. Zeile gesucht wird)
    sqrt = math.sqrt
    for seite in (-1, 1):
        pts = sorted([k for k in kanten if k[2] == seite], key=lambda k: -k[3])     # nah -> fern
        n = len(pts)
        xs = [k[0] for k in pts]
        ys = [k[1] for k in pts]
        # Abschnitte ohne Luecke und ohne Sprung; je Kante Anfang und Ende ihres Abschnitts
        anfang = [0] * n
        ende = [0] * n
        a0 = 0
        abschnitt0 = n                              # erste Kante hinter dem ersten Abschnitt
        for i in range(1, n):
            dx, dy = xs[i - 1] - xs[i], ys[i - 1] - ys[i]
            if pts[i - 1][3] - pts[i][3] > luecke_px or dx * dx + dy * dy > s2:
                for j in range(a0, i):
                    ende[j] = i - 1
                if abschnitt0 == n:
                    abschnitt0 = i
                a0 = i
            anfang[i] = a0
        for j in range(a0, n):
            ende[j] = n - 1
        # Richtung je Kante aus Nachbarn im selben Abschnitt, mindestens KNICK_BASIS mm vor und zurueck. Zwei Zeiger
        # wandern mit (Rechenzeit): der Nachbar dahinter ist der naechste mit mindestens KNICK_BASIS Abstand, davor
        # ebenso; nur wenn die Linie sich zurueckkruemmt, wird wie frueher Schritt fuer Schritt gesucht.
        vor = [None] * n
        nach = [None] * n
        jp = 0
        kp = 0
        for i in range(n):
            px, py = xs[i], ys[i]
            a_i = anfang[i]
            e_i = ende[i]
            # zurueck
            j = i
            dd_j = 0.0
            if i > a_i:
                if jp < a_i or jp >= i:
                    jp = a_i
                while jp + 1 < i:
                    dx, dy = xs[jp + 1] - px, ys[jp + 1] - py
                    if dx * dx + dy * dy >= b2:
                        jp += 1
                    else:
                        break
                dx, dy = xs[jp] - px, ys[jp] - py
                dd = dx * dx + dy * dy
                if dd >= b2:
                    j, dd_j = jp, dd
                else:
                    j = jp                          # selten: Linie kruemmt sich zurueck -> wie frueher suchen
                    while j > a_i:
                        dx, dy = xs[j] - px, ys[j] - py
                        dd_j = dx * dx + dy * dy
                        if dd_j >= b2:
                            break
                        j -= 1
                    dx, dy = xs[j] - px, ys[j] - py
                    dd_j = dx * dx + dy * dy
            # vor
            k = i
            dd_k = 0.0
            if i < e_i:
                if kp <= i or kp > e_i:
                    kp = i + 1
                while kp < e_i:
                    dx, dy = xs[kp] - px, ys[kp] - py
                    if dx * dx + dy * dy >= b2:
                        break
                    kp += 1
                k = kp
                dx, dy = xs[k] - px, ys[k] - py
                dd_k = dx * dx + dy * dy
            if dd_j >= h2:
                dx, dy = px - xs[j], py - ys[j]
                d = sqrt(dx * dx + dy * dy)
                vor[i] = (dx / d, dy / d) if d > 1e-9 else None
            if dd_k >= h2:
                dx, dy = xs[k] - px, ys[k] - py
                d = sqrt(dx * dx + dy * dy)
                nach[i] = (dx / d, dy / d) if d > 1e-9 else None
        # verbunden: erster Abschnitt bis zum ersten Knick, und nur wenn er nah am Auto beginnt
        getrennt_ab = n if (n and pts[0][1] <= NAH_MM) else 0
        if abschnitt0 < getrennt_ab:
            getrennt_ab_abschnitt = abschnitt0
        else:
            getrennt_ab_abschnitt = getrennt_ab
        for i in range(getrennt_ab_abschnitt):
            r1, r2 = vor[i], nach[i]
            if r1 and r2 and r1[0] * r2[0] + r1[1] * r2[1] < cos_knick:
                getrennt_ab_abschnitt = i + 1
                break
        getrennt_ab = getrennt_ab_abschnitt
        for i in range(n):
            k = pts[i]
            r1, r2 = vor[i], nach[i]
            if r1 and r2:
                if r1[0] * r2[0] + r1[1] * r2[1] < cos_knick:
                    richtung = None                       # am Knick selbst: Richtung unklar
                else:
                    richtung = _richtung((0.0, 0.0), (r1[0] + r2[0], r1[1] + r2[1]))
            else:
                richtung = r1 or r2
            erg.append((k[0], k[1], seite, i < getrennt_ab, richtung))
    return erg


# zusammenhang() fuer Arrays in ganzen Zahlen (Viper): Lage in 1/4 mm (+ 32768, damit nie negativ), Abstaende im
# Quadrat. Je Seite wie oben: Abschnitte (Luecke, Sprung), Nachbarn zurueck/vor (mindestens KNICK_BASIS, sonst Ende des
# Abschnitts), Knick, verbunden; Richtung als ganzzahliger Vektor (Winkelhalbierende, ohne Laenge) oder (0, 0).
# Grenzen: Punkte eines Abschnitts liegen hoechstens SPRUNG_MM auseinander, die Nachbarn also unter
# KNICK_BASIS + SPRUNG_MM (180 mm = 720): alle Produkte bleiben unter 2^31. Feste Zahlen unter 2^30: auf der Kamera
# (32 Bit) waere 1 << 30 keine kleine Zahl mehr, Viper meldet dann einen Typfehler (18.12., mpy-cross).
_ZUS_SRC = """
@micropython.viper
def zus(xa, ya, va, n: int, nl: int, par, aus):
    X = ptr16(xa)
    Y = ptr16(ya)
    W = ptr16(va)
    P = ptr32(par)
    O = ptr16(aus)
    luecke = int(P[0])
    s_u = int(P[1])
    s2u = int(P[2])
    b2u = int(P[3])
    h2u = int(P[4])
    c1024 = int(P[5])
    nah_u = int(P[6])
    s0 = 0
    s1 = nl
    seite = 0
    while seite < 2:
        if seite == 1:
            s0 = nl
            s1 = n
        ab0 = s1
        m = s0 + 1
        while m < s1:
            dv = int(W[m - 1]) - int(W[m])
            dx = int(X[m - 1]) - int(X[m])
            dy = int(Y[m - 1]) - int(Y[m])
            if dx < 0:
                dx = 0 - dx
            if dy < 0:
                dy = 0 - dy
            if dv > luecke or dx > s_u or dy > s_u or dx * dx + dy * dy > s2u:
                ab0 = m
                break
            m += 1
        gaa = s0
        if s1 > s0:
            if int(Y[s0]) <= nah_u:
                gaa = ab0
        i = s0
        while i < s1:
            xi = int(X[i])
            yi = int(Y[i])
            j = i
            ddj = 0
            m = i
            while m > s0:
                dv = int(W[m - 1]) - int(W[m])
                dx = int(X[m - 1]) - int(X[m])
                dy = int(Y[m - 1]) - int(Y[m])
                if dx < 0:
                    dx = 0 - dx
                if dy < 0:
                    dy = 0 - dy
                if dv > luecke or dx > s_u or dy > s_u or dx * dx + dy * dy > s2u:
                    break
                m -= 1
                dx = xi - int(X[m])
                dy = yi - int(Y[m])
                j = m
                ddj = dx * dx + dy * dy
                if ddj >= b2u:
                    break
            k = i
            ddk = 0
            m = i
            while m + 1 < s1:
                dv = int(W[m]) - int(W[m + 1])
                dx = int(X[m]) - int(X[m + 1])
                dy = int(Y[m]) - int(Y[m + 1])
                if dx < 0:
                    dx = 0 - dx
                if dy < 0:
                    dy = 0 - dy
                if dv > luecke or dx > s_u or dy > s_u or dx * dx + dy * dy > s2u:
                    break
                m += 1
                dx = int(X[m]) - xi
                dy = int(Y[m]) - yi
                k = m
                ddk = dx * dx + dy * dy
                if ddk >= b2u:
                    break
            ux = xi - int(X[j])
            uy = yi - int(Y[j])
            wx = int(X[k]) - xi
            wy = int(Y[k]) - yi
            bx = 0
            by = 0
            if ddj >= h2u and ddk >= h2u:
                x = ddj
                lu = 0
                b = 1 << 28
                while b > x:
                    b = b >> 2
                while b != 0:
                    if x >= lu + b:
                        x = x - lu - b
                        lu = (lu >> 1) + b
                    else:
                        lu = lu >> 1
                    b = b >> 2
                x = ddk
                lw = 0
                b = 1 << 28
                while b > x:
                    b = b >> 2
                while b != 0:
                    if x >= lw + b:
                        x = x - lw - b
                        lw = (lw >> 1) + b
                    else:
                        lw = lw >> 1
                    b = b >> 2
                if (ux * wx + uy * wy) * 1024 < c1024 * lu * lw:
                    if i < gaa:
                        gaa = i + 1
                else:
                    bx = (ux * lw + wx * lu) >> 6
                    by = (uy * lw + wy * lu) >> 6
            elif ddj >= h2u:
                bx = ux
                by = uy
            elif ddk >= h2u:
                bx = wx
                by = wy
            O[n + i] = bx
            O[n + n + i] = by
            i += 1
        i = s0
        while i < s1:
            if i < gaa:
                O[i] = 1
            else:
                O[i] = 0
            i += 1
        seite += 1
"""
_zus = [None]            # (Funktion, Viper ja/nein), beim Laden bestimmt (_zus_pruefen)


_zus_par = {}


def _zus_parameter(schritt):
    p = _zus_par.get(schritt)
    if p is None:
        p = _zus_par[schritt] = _zus_parameter_neu(schritt)
    return p


def _zus_parameter_neu(schritt):
    from array import array
    return array("i", [(LUECKE_ZEILEN + 1) * schritt, int(SPRUNG_MM * 4), int(SPRUNG_MM * 4) ** 2,
                       int(KNICK_BASIS * 4) ** 2, int(KNICK_BASIS * 2) ** 2,
                       int(math.cos(KNICK_GRAD * GRAD) * 1024.0 + 0.5), int(NAH_MM * 4) + 32768])


def _zus_python(f, XU, YU, VU, n, nl, par):
    aus = [0] * (3 * n)
    f(XU.tolist(), YU.tolist(), VU.tolist(), n, nl, par, aus)
    return aus


def _zus_pruefen():
    """Viper-Fassung von zus mit kuenstlichen Kanten pruefen (Luecken, Spruenge, Knicke, beide Seiten)."""
    np = SM.np
    if np is None:
        _zus[0] = (SM.uebersetzen(_ZUS_SRC, "zus", False)[0], False)
        return
    z = SM.Zufall(3)
    xs, ys, vs, nl = [], [], [], 0
    for seite in (0, 1):
        x, y, v = 32768 + (z(800) - 1400 if seite == 0 else z(800) + 600), 32768 + 600 + z(800), 230
        dx, dy = z(60) - 30, 40 + z(160)
        for _ in range(28):
            v -= 6 * (1 + (z(10) == 0) + 4 * (z(25) == 0))
            if v < 36:
                break
            if z(8) == 0:
                dx, dy = z(400) - 200, 20 + z(300)            # Knick
            x += dx * (1 + 3 * (z(20) == 0))                   # manchmal ein Sprung
            y += dy
            xs.append(x)
            ys.append(y)
            vs.append(v)
        if seite == 0:
            nl = len(xs)
    n = len(xs)
    par = _zus_parameter(2)

    def probe(f, viper):
        if viper:
            a = np.zeros(3 * n, dtype=np.int16)
            f(np.array(xs, dtype=np.uint16), np.array(ys, dtype=np.uint16), np.array(vs, dtype=np.uint16), n, nl,
              par, a)
            return a.tolist()
        a = [0] * (3 * n)
        f(xs, ys, vs, n, nl, par, a)
        return a
    _zus[0] = SM.viper_waehlen(_ZUS_SRC, "zus", probe)


def _zusammenhang_np(K, schritt):
    """zusammenhang() fuer SM.Kanten: setzt K.verb, K.rx, K.ry, K.hat_r (Arrays) und gibt K zurueck."""
    np = SM.np
    n = len(K)
    if n == 0:
        K.verb = K.rx = K.ry = K.hat_r = np.zeros(0)
        return K
    XU = np.array(np.floor(np.clip(K.x * 4.0 + 32768.0, 0.0, 65535.0)), dtype=np.uint16)
    YU = np.array(np.floor(np.clip(K.y * 4.0 + 32768.0, 0.0, 65535.0)), dtype=np.uint16)
    par = _zus_parameter(schritt)
    if _zus[0] is None:
        _zus_pruefen()
    f, viper = _zus[0]
    if viper and XU.itemsize == 2 and YU.itemsize == 2 and K.v.itemsize == 2:
        aus = np.zeros(3 * n, dtype=np.int16)
        SM.spur("Viper zus ...")
        f(XU, YU, K.v, n, K.n_links, par, aus)
        SM.spur("Viper zus ok")
    else:
        if viper:
            f = SM.uebersetzen(_ZUS_SRC, "zus", False)[0]
        aus = np.array(_zus_python(f, XU, YU, K.v, n, K.n_links, par), dtype=np.int16)
    K.verb = aus[0:n] * 1.0
    bx = aus[n:2 * n] * 1.0
    by = aus[2 * n:3 * n] * 1.0
    lb = np.sqrt(bx * bx + by * by)
    K.hat_r = (lb > 0.5) * 1.0
    lb = np.maximum(lb, 1e-9)
    K.rx = bx / lb
    K.ry = by / lb
    return K


_zus_pruefen()


def verarbeite(M1, buf, scanner, out, start, zustand):
    """Ein Bild auswerten: 1.0 (Scanner, Kreuzung, Ziellinie, "neben der Strecke") + Spurmodell.
    M1 = Modul von 1.0 (Einstellungen werden dort gelesen). zustand["bewegung"] (falls gesetzt) = Bewegung seit dem
    letzten Bild: {"ds_mm", "dpsi_rad"[, "sigma_ds_mm", "sigma_dpsi_rad", "tempo_geschaetzt", "dpsi_aus_tempo"]}.
    -> wie 1.0: (n, gueltig, werte, qualitaet, kreuzung, flags, start_naechstes_bild)"""
    if "g2" not in zustand:
        zustand["g2"] = SM.Spurmodell()
    # 1.0 auswerten (auf der Kamera hat main_v2.py M1.verarbeite ersetzt und das Original als verarbeite_1 gemerkt)
    verarbeite_1 = getattr(M1, "verarbeite_1", None) or M1.verarbeite
    SM.spur("Bild: 1.0 ...")
    n, g1, w1, q1, kr1, fl1, st1 = verarbeite_1(buf, scanner, out, start, zustand)
    SM.spur("1.0 fertig, %d Zeilen; Vorhersage ..." % n)
    t = _ticks_us()
    G = zustand["g2"]
    bew = zustand.pop("bewegung", None)
    if bew:
        G.vorhersagen(float(bew.get("ds_mm", 0.0)), float(bew.get("dpsi_rad", 0.0)),
                      bew.get("sigma_ds_mm"), bew.get("sigma_dpsi_rad"),
                      bool(bew.get("tempo_geschaetzt", False)), bool(bew.get("dpsi_aus_tempo", False)))
    else:
        G.vorhersagen(None, None)
    t = _teil("Vorhersage", t)
    SM.spur("Vorhersage fertig; Suche ...")
    kanten = None
    if GEZIELT and G.q is not None and G.sigma_d() <= GEZIELT_SIGMA:
        zeilen = [out[3 * i] for i in range(0, n, ZEILEN_JEDE)]
        kanten = KS.suchen(buf, M1.W, M1.H, zeilen, G, M1.SCHWELLE, M1.KONTRAST,
                           (M1.AUTO_OBEN, M1.AUTO_L, M1.AUTO_R))
        if len(kanten) < max(GEZIELT_MIN_KLEIN, GEZIELT_MIN // ZEILEN_JEDE):
            kanten = None
    zustand["gezielt"] = kanten is not None
    if kanten is None:
        SM.spur("Kanten aus dem Scanner von 1.0 ...")
        kanten = kanten_aus_zeilen(out, n, M1.KEINE)
    t = _teil("Suche", t)
    SM.spur("Suche fertig, %d Kanten; Zusammenhang ..." % len(kanten))
    kanten = zusammenhang(kanten, M1.SCHRITT)
    zustand["kanten_zuletzt"] = kanten
    t = _teil("Zusammenhang", t)
    SM.spur("Zusammenhang fertig; Messen ...")
    G.messen(kanten)
    t = _teil("Messen", t)
    SM.spur("Messen fertig")
    (d_nah, d_mitte, d_fern), x_auto = _abstaende_fuer(M1.Y_NAH, M1.Y_MITTE, M1.Y_FERN, M1.X_MITTE)
    werte = []
    for d in (d_nah, d_mitte, d_fern):
        z = G.zielpunkt(d)
        werte.append(None if z is None else int(max(-2000.0, min(2000.0, (z[0] - x_auto) * 1000.0 / SM.HALB))))
    # fehlende Werte wie in 1.0 von nah nach fern auffuellen
    for i in (1, 2):
        if werte[i] is None:
            werte[i] = werte[i - 1]
    for i in (1, 0):
        if werte[i] is None:
            werte[i] = werte[i + 1]
    innen, aussen = zustand.get("seiten", (0, 0))
    draussen = aussen >= M1.AUSSEN_MIN and aussen > innen
    gueltig = G.gueltig() and werte[0] is not None and not draussen
    if not gueltig:
        werte = [0, 0, 0]
    zustand["v1"] = (g1, w1)          # Werte von 1.0 zum Vergleichen
    zustand["erg1"] = (n, g1, w1, q1, kr1, fl1, st1)      # ganzes Ergebnis von 1.0 (Schattenbetrieb auf der Kamera)
    flags = (1 if gueltig else 0) | (fl1 & 6)
    qualitaet = min(100, G.angenommen)
    _teil("Rest", t)
    if SM.SPUR[0] > 0:
        SM.spur("Bild fertig, gueltig %s, Werte %s" % (gueltig, werte))
        SM.SPUR[0] -= 1
    return n, gueltig, werte, qualitaet, kr1, flags, st1


def _linie(buf, w, h, x0, y0, x1, y1, muster):
    """Linie ins Graubild (Bresenham). muster: Folge von Grauwerten, wird entlang der Linie wiederholt."""
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    i = 0
    for _ in range(2000):
        if 0 <= x0 < w and 0 <= y0 < h:
            buf[y0 * w + x0] = muster[i % len(muster)]
        i += 1
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def zeichne(buf, w, h, zustand):
    """Spurmodell ins Kamerabild malen (fuer die IDE): erwartete Randlinien gestrichelt schwarz-weiss, Zielpunkte als
    schwarze Kreuze. Nur zum Ansehen, nach der Auswertung; nie, wenn das Bild aufgenommen wird."""
    G = zustand.get("g2")
    if G is None or G.q is None:
        return
    SM.spur("Zeichnen ...")
    muster = (0, 0, 255, 255)
    linien = KS.randlinien(G)
    for seite in (-1, 1):
        pts = linien[seite]
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if a is None or b is None:
                continue
            if not (-50 < a[0] < w + 50 and -50 < a[1] < h + 50):
                continue
            _linie(buf, w, h, a[0], a[1], b[0], b[1], muster)
    from boden import bild
    for L in ZIEL_MM:
        z = G.zielpunkt(L)
        if z is None:
            continue
        p = bild(z[0], z[1])
        if p is None:
            continue
        u, v = int(p[0]), int(p[1])
        _linie(buf, w, h, u - 4, v, u + 4, v, (0,))
        _linie(buf, w, h, u, v - 4, u, v + 4, (0,))
