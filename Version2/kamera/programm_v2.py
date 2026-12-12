"""Kamera-Programm 2.0 (am PC; fuer Pruefstand und Simulation): 1.0 + Spurmodell.

Gleiche Schnittstelle wie Kamera/OpenMV/main.py (neuer_zustand, verarbeite, nachricht_L, ...),
damit Simulation, Pruefstand und spaeter der K64 nichts merken. 1.0 laeuft unveraendert mit:
Zeilen-Scanner, Kreuzungs- und Ziellinien-Erkennung, Pruefung "neben der Strecke". Neu ist nur, woher
nah/mitte/fern kommen: aus dem Spurmodell (Kruemmungsverlauf + Kalman-Filter, spurmodell.py) statt aus dem
einzelnen Bild. Alle Kanten aller Zeilen gehen in das Modell ein, nicht nur drei Zeilen.

Vor jedem Bild kann der Aufrufer die Bewegung seit dem letzten Bild eintragen:
    zustand["bewegung"] = {"ds_mm": ..., "dpsi_rad": ...}     (+dpsi = nach links)
Ohne Angabe waechst nur die Unsicherheit des Modells.

Auf der Kamera kommt spaeter eine eigene main.py, die 1.0 als Modul laedt (folgt).
"""
import math
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import kantensuche as KS  # noqa: E402
import spurmodell as SM  # noqa: E402
from boden import boden  # noqa: E402

_PFAD_1 = os.environ.get("NXP_MAIN_1") or os.path.normpath(os.path.join(HIER, "..", "..", "Kamera", "OpenMV", "main.py"))


def _lade_1():
    import importlib.util
    spec = importlib.util.spec_from_file_location("kamera_main_1_fuer_v2", _PFAD_1)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


M1 = _lade_1()
# Alle Einstellungen von 1.0 auch hier, damit Aufrufer sie lesen und aendern koennen (Simulation)
_NAMEN = [k for k in dir(M1) if k.isupper()]
for _k in _NAMEN:
    globals()[_k] = getattr(M1, _k)
zeilen_scan_py = M1.zeilen_scan_py
nachricht_L = M1.nachricht_L
maske_wert = M1.maske_wert

Y_FAHRZEUG = 170        # Zeile kurz vor der Stossstange: dort liegt die Fahrzeugmitte in Spalte X_MITTE
# Zielpunkte: Punkt der Spurmitte im Abstand L von der Hinterachse, gemeldet als seitlicher Versatz wie bei 1.0.
# Der K64 rechnet e = 0,5 nah + 0,35 mitte + 0,15 fern und lenkt u = Kp * e. Liegt das Auto auf einer Kreisbahn
# (Radius R) in der Spurmitte, ist der Versatz eines Zielpunkts L^2 / 2R; der Regler wirkt dann wie "Pure Pursuit"
# mit dem Abstand L_ers, L_ers^2 = 0,5 L_nah^2 + 0,35 L_mitte^2 + 0,15 L_fern^2, und faehrt Kurven ohne bleibenden
# Fehler, wenn Kp dazu passt: L_ers^2 = 2 * Radstand / (Kp * Lenkwinkel je mm Versatz). Echtes Auto (34,5 Grad bei
# u = 1, Radstand 210 mm, Kp 1,3): L_ers ~ 370 mm; Simulation: ~ 390 mm. Mit 260/390/600 mm: L_ers = 375 mm.
# Mit den Zeilenabstaenden von 1.0 (299/483/951 mm) waere L_ers ~ 510 mm (und fern in Kurven abgeschnitten):
# das Auto lenkt in Kurven zu stark und schneidet sie (Simulation: im Mittel 11 cm nach innen statt 5 cm).
ZIEL_MM = (260.0, 390.0, 600.0)
VERSION = "2.0-modell"


def neuer_zustand():
    z = M1.neuer_zustand()
    z["g2"] = SM.Spurmodell()
    return z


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
GEZIELT_MIN = 12        # ... und so viele Kanten findet; sonst die Kanten des Scanners von 1.0
SPRUNG_MM = 120.0       # Kanten zweier Zeilen hintereinander (derselben Seite) hoechstens so weit auseinander ...
LUECKE_ZEILEN = 3       # ... hoechstens so viele ausgewertete Zeilen ohne Kante dazwischen ...
KNICK_GRAD = 35.0       # ... und kein Knick: eine Randlinie biegt sich auf 6 cm hoechstens ~16 Grad (innen in der
KNICK_BASIS = 60.0      #     Kurve, R 22 cm). Ein Knick ist das Ende der Linie (Kreuzung, Seitenarm).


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
    cos_knick = math.cos(math.radians(KNICK_GRAD))
    for seite in (-1, 1):
        pts = sorted([k for k in kanten if k[2] == seite], key=lambda k: -k[3])     # nah -> fern
        n = len(pts)
        # Abschnitte ohne Luecke und ohne Sprung
        abschnitt = [0] * n
        for i in range(1, n):
            a, b = pts[i - 1], pts[i]
            luecke = (a[3] - b[3]) // schritt - 1
            neu = luecke > LUECKE_ZEILEN or (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 > SPRUNG_MM * SPRUNG_MM
            abschnitt[i] = abschnitt[i - 1] + (1 if neu else 0)
        # Richtung je Kante aus Nachbarn im selben Abschnitt (mindestens KNICK_BASIS mm vor und zurueck)
        vor = [None] * n
        nach = [None] * n
        for i in range(n):
            p = pts[i]
            j = i
            while j > 0 and abschnitt[j - 1] == abschnitt[i] and (pts[j][0] - p[0]) ** 2 + (pts[j][1] - p[1]) ** 2 < KNICK_BASIS ** 2:
                j -= 1
            k = i
            while k < n - 1 and abschnitt[k + 1] == abschnitt[i] and (pts[k][0] - p[0]) ** 2 + (pts[k][1] - p[1]) ** 2 < KNICK_BASIS ** 2:
                k += 1
            if (pts[j][0] - p[0]) ** 2 + (pts[j][1] - p[1]) ** 2 >= (0.5 * KNICK_BASIS) ** 2:
                vor[i] = _richtung(pts[j], p)
            if (pts[k][0] - p[0]) ** 2 + (pts[k][1] - p[1]) ** 2 >= (0.5 * KNICK_BASIS) ** 2:
                nach[i] = _richtung(p, pts[k])
        # verbunden: erster Abschnitt bis zum ersten Knick
        getrennt_ab = n
        for i in range(n):
            if abschnitt[i] > 0:
                getrennt_ab = i
                break
            r1, r2 = vor[i], nach[i]
            if r1 and r2 and r1[0] * r2[0] + r1[1] * r2[1] < cos_knick:
                getrennt_ab = i + 1
                break
        for i, k in enumerate(pts):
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


def verarbeite(buf, scanner, out, start, zustand=None):
    # Einstellungen (evtl. vom Aufrufer geaendert) an 1.0 weitergeben
    g = globals()
    for k in _NAMEN:
        setattr(M1, k, g[k])
    if zustand is None:
        zustand = neuer_zustand()
    if "g2" not in zustand:
        zustand["g2"] = SM.Spurmodell()
    n, g1, w1, q1, kr1, fl1, st1 = M1.verarbeite(buf, scanner, out, start, zustand)
    G = zustand["g2"]
    bew = zustand.pop("bewegung", None)
    if bew:
        G.vorhersagen(float(bew.get("ds_mm", 0.0)), float(bew.get("dpsi_rad", 0.0)))
    else:
        G.vorhersagen(None, None)
    kanten = None
    if GEZIELT and G.q is not None and G.sigma_d() <= GEZIELT_SIGMA:
        zeilen = [out[3 * i] for i in range(n)]
        kanten = KS.suchen(buf, M1.W, M1.H, zeilen, G, g["SCHWELLE"], g["KONTRAST"],
                           (g["AUTO_OBEN"], g["AUTO_L"], g["AUTO_R"]))
        if len(kanten) < GEZIELT_MIN:
            kanten = None
    zustand["gezielt"] = kanten is not None
    if kanten is None:
        kanten = kanten_aus_zeilen(out, n, M1.KEINE)
    kanten = zusammenhang(kanten, g["SCHRITT"])
    zustand["kanten_zuletzt"] = kanten
    G.messen(kanten)
    (d_nah, d_mitte, d_fern), x_auto = _abstaende_fuer(g["Y_NAH"], g["Y_MITTE"], g["Y_FERN"], g["X_MITTE"])
    werte = []
    for d in (d_nah, d_mitte, d_fern):
        # Zielpunkt wie bei Pure Pursuit: Punkt der Spurmitte im Abstand d von der Hinterachse, seitlicher
        # Versatz gegen die Fahrzeugmitte in Promille der halben Spurbreite. Auf der Geraden genau wie 1.0.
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
    zustand["v1"] = (g1, w1)          # Werte von 1.0 zum Vergleichen (Schattenbetrieb)
    flags = (1 if gueltig else 0) | (fl1 & 6)
    qualitaet = min(100, G.angenommen)
    return n, gueltig, werte, qualitaet, kr1, flags, st1
