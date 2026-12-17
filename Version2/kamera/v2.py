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
    """Kanten des Scanners von 1.0 als Bodenpunkte (x, y, seite, v)."""
    kanten = []
    for seite, spalte in ((-1, 1), (1, 2)):
        for i in range(n):
            u = out[3 * i + spalte]
            if u != keine:
                p = boden(out[3 * i], u)
                if p is not None:
                    kanten.append((p[0], p[1], seite, out[3 * i]))
    return kanten


def _richtung(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.sqrt(dx * dx + dy * dy)
    return (dx / n, dy / n) if n > 1e-9 else None


def zusammenhang(kanten, schritt):
    """(x, y, seite, v) -> (x, y, seite, verbunden, richtung).
    verbunden = die Kante haengt ohne Luecke, ohne Sprung und ohne Knick an den Kanten derselben Seite naeher am Auto.
    Was dahinter liegt, kann zu einem anderen Teil der Strecke gehoeren (Kreuzung: dort endet die eigene Randlinie
    und geht in die der kreuzenden Spur ueber). richtung = Laufrichtung der Linie an der Kante (Einheitsvektor,
    aus den Nachbarkanten derselben Seite) oder None."""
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


def verarbeite(M1, buf, scanner, out, start, zustand):
    """Ein Bild auswerten: 1.0 (Scanner, Kreuzung, Ziellinie, "neben der Strecke") + Spurmodell.
    M1 = Modul von 1.0 (Einstellungen werden dort gelesen). zustand["bewegung"] (falls gesetzt) = Bewegung seit dem
    letzten Bild: {"ds_mm", "dpsi_rad"[, "sigma_ds_mm", "sigma_dpsi_rad", "tempo_geschaetzt", "dpsi_aus_tempo"]}.
    -> wie 1.0: (n, gueltig, werte, qualitaet, kreuzung, flags, start_naechstes_bild)"""
    if "g2" not in zustand:
        zustand["g2"] = SM.Spurmodell()
    # 1.0 auswerten (auf der Kamera hat main_v2.py M1.verarbeite ersetzt und das Original als verarbeite_1 gemerkt)
    verarbeite_1 = getattr(M1, "verarbeite_1", None) or M1.verarbeite
    n, g1, w1, q1, kr1, fl1, st1 = verarbeite_1(buf, scanner, out, start, zustand)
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
    kanten = None
    if GEZIELT and G.q is not None and G.sigma_d() <= GEZIELT_SIGMA:
        zeilen = [out[3 * i] for i in range(0, n, ZEILEN_JEDE)]
        kanten = KS.suchen(buf, M1.W, M1.H, zeilen, G, M1.SCHWELLE, M1.KONTRAST,
                           (M1.AUTO_OBEN, M1.AUTO_L, M1.AUTO_R))
        if len(kanten) < max(GEZIELT_MIN_KLEIN, GEZIELT_MIN // ZEILEN_JEDE):
            kanten = None
    zustand["gezielt"] = kanten is not None
    if kanten is None:
        kanten = kanten_aus_zeilen(out, n, M1.KEINE)
    t = _teil("Suche", t)
    kanten = zusammenhang(kanten, M1.SCHRITT)
    zustand["kanten_zuletzt"] = kanten
    t = _teil("Zusammenhang", t)
    G.messen(kanten)
    t = _teil("Messen", t)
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
