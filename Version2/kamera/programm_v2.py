"""Kamera-Programm 2.0 am PC (Pruefstand, Simulation, Schattenbetrieb): 1.0 + Spurmodell.

Gleiche Schnittstelle wie Kamera/OpenMV/main.py (neuer_zustand, verarbeite, nachricht_L, Einstellungen ...),
damit Simulation und Pruefstand nichts merken. Die Arbeit macht v2.py (laeuft auch auf der Kamera); hier wird nur
1.0 geladen und durchgereicht.

Vor jedem Bild kann der Aufrufer die Bewegung seit dem letzten Bild eintragen:
    zustand["bewegung"] = {"ds_mm": ..., "dpsi_rad": ...}     (+dpsi = nach links)
    dazu wahlweise "sigma_ds_mm" und "sigma_dpsi_rad": wie ungenau die Angabe ist (1 Sigma).
Ohne Angabe waechst nur die Unsicherheit des Modells.
"""
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import kantensuche as KS  # noqa: E402,F401  (fuer Werkzeuge)
import spurmodell as SM  # noqa: E402
import v2  # noqa: E402
from v2 import ZIEL_MM, Y_FAHRZEUG, _abstaende_fuer, kanten_aus_zeilen, zusammenhang  # noqa: E402,F401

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
VERSION = v2.VERSION


def neuer_zustand():
    z = M1.neuer_zustand()
    z["g2"] = SM.Spurmodell()
    return z


def verarbeite(buf, scanner, out, start, zustand=None):
    # Einstellungen (evtl. vom Aufrufer geaendert) an 1.0 weitergeben
    g = globals()
    for k in _NAMEN:
        setattr(M1, k, g[k])
    if zustand is None:
        zustand = neuer_zustand()
    return v2.verarbeite(M1, buf, scanner, out, start, zustand)
