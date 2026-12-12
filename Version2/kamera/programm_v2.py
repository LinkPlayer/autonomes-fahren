"""Kamera-Programm 2.0 (am PC; fuer Pruefstand und Simulation): 1.0 + Spurgedaechtnis.

Gleiche Schnittstelle wie Kamera/OpenMV/main.py (neuer_zustand, verarbeite, nachricht_L, ...),
damit Simulation, Pruefstand und spaeter der K64 nichts merken. 1.0 laeuft unveraendert mit:
Zeilen-Scanner, Kreuzungs- und Ziellinien-Erkennung, Pruefung "neben der Strecke". Neu ist nur, woher
nah/mitte/fern kommen: aus dem Spurgedaechtnis statt aus dem einzelnen Bild.

Vor jedem Bild kann der Aufrufer die Bewegung seit dem letzten Bild eintragen:
    zustand["bewegung"] = {"ds_mm": ..., "dpsi_rad": ...}     (+dpsi = nach links)
Ohne Angabe altert das Gedaechtnis pro Bild.

Auf der Kamera kommt spaeter eine eigene main.py, die 1.0 als Modul laedt (folgt).
"""
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import spurgedaechtnis as SG  # noqa: E402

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
VERSION = "2.0-entwurf"


def neuer_zustand():
    z = M1.neuer_zustand()
    z["g2"] = SG.Gedaechtnis()
    return z


_abstaende = {}


def _abstaende_fuer(y_nah, y_mitte, y_fern, x_mitte):
    """Abstand der drei Zeilen (mm vor der Hinterachse) und Querlage der Fahrzeugmitte (mm)."""
    key = (y_nah, y_mitte, y_fern, x_mitte)
    if key not in _abstaende:
        d = []
        for v in (y_nah, y_mitte, y_fern):
            p = SG.boden(v, x_mitte)
            d.append(p[1] if p else 0.0)
        p = SG.boden(Y_FAHRZEUG, x_mitte)
        _abstaende[key] = (d, p[0] if p else 0.0)
    return _abstaende[key]


def verarbeite(buf, scanner, out, start, zustand=None):
    # Einstellungen (evtl. vom Aufrufer geaendert) an 1.0 weitergeben
    g = globals()
    for k in _NAMEN:
        setattr(M1, k, g[k])
    if zustand is None:
        zustand = neuer_zustand()
    if "g2" not in zustand:
        zustand["g2"] = SG.Gedaechtnis()
    n, g1, w1, q1, kr1, fl1, st1 = M1.verarbeite(buf, scanner, out, start, zustand)
    G = zustand["g2"]
    bew = zustand.pop("bewegung", None)
    if bew:
        G.bewegen(float(bew.get("ds_mm", 0.0)), float(bew.get("dpsi_rad", 0.0)))
    roh = [(out[3 * i], out[3 * i + 1], out[3 * i + 2]) for i in range(n)]
    punkte = SG.mittelpunkte(roh, M1.KEINE, G)
    G.aktualisieren(punkte)
    (d_nah, d_mitte, d_fern), x_auto = _abstaende_fuer(g["Y_NAH"], g["Y_MITTE"], g["Y_FERN"], g["X_MITTE"])
    werte = []
    for d in (d_nah, d_mitte, d_fern):
        x, _w = G.wert_bei(d)
        if x is None:
            werte.append(None)
            continue
        # Wie 1.0: Abstand des Punkts geradeaus (Fahrzeugmitte, Abstand d) zur Spurmitte, senkrecht zur
        # Spur gemessen, in Promille der halben Spurbreite. In Kurven ist das kleiner als der seitliche
        # Versatz (Faktor cos des Spurwinkels); so bleibt der Regler des K64 mit seinem Kp passend.
        xa, _ = G.wert_bei(d - 20.0)
        xb, _ = G.wert_bei(d + 20.0)
        steig = (xb - xa) / 40.0 if (xa is not None and xb is not None) else 0.0
        senkrecht = (x - x_auto) / (1.0 + steig * steig) ** 0.5
        werte.append(int(max(-2000.0, min(2000.0, senkrecht * 1000.0 / SG.HALB))))
    # fehlende Werte wie in 1.0 von nah nach fern auffuellen
    for i in (1, 2):
        if werte[i] is None:
            werte[i] = werte[i - 1]
    for i in (1, 0):
        if werte[i] is None:
            werte[i] = werte[i + 1]
    innen, aussen = zustand.get("seiten", (0, 0))
    draussen = aussen >= M1.AUSSEN_MIN and aussen > innen
    gueltig = G.gueltig(d_nah) and werte[0] is not None and not draussen
    if not gueltig:
        werte = [0, 0, 0]
    zustand["v1"] = (g1, w1)          # Werte von 1.0 zum Vergleichen (Schattenbetrieb)
    flags = (1 if gueltig else 0) | (fl1 & 6)
    qualitaet = min(100, G.punkte_zuletzt)
    return n, gueltig, werte, qualitaet, kr1, flags, st1
