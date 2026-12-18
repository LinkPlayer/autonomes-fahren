"""Kamera-Programm 2.1 am PC (Pruefstand, Simulation, Werkzeuge).

Gleiche Schnittstelle wie Kamera/OpenMV/main.py (neuer_zustand, verarbeite, nachricht_L, Einstellungen ...), damit
Simulation und Pruefstand nichts merken. Die Arbeit macht v2.py (laeuft auch auf der Kamera); hier werden nur die
Einstellungen durchgereicht: Aendert ein Aufrufer z. B. programm_v2.X_MITTE, gilt das ab dem naechsten Bild in v2.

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

import kantenbild as KB  # noqa: E402,F401  (fuer Werkzeuge)
import kantensuche as KS  # noqa: E402,F401
import spurmodell as SM  # noqa: E402,F401
import v2  # noqa: E402
from v2 import ZIEL_MM, Y_FAHRZEUG, _abstaende_fuer, nachricht_L, zusammenhang  # noqa: E402,F401

# Alle Einstellungen von v2 auch hier, damit Aufrufer sie lesen und aendern koennen (Simulation)
_NAMEN = [k for k in dir(v2) if k.isupper() and not k.startswith("_")]
for _k in _NAMEN:
    globals()[_k] = getattr(v2, _k)
VERSION = v2.VERSION


def zeilen_scan_py(*_a, **_k):
    """Nur fuer die Schnittstelle von 1.0 (die Simulation reicht den Scanner an verarbeite weiter): 2.1 sucht die
    Kanten selbst im Kantenbild."""
    return 0


def neuer_zustand():
    return v2.neuer_zustand()


def verarbeite(buf, scanner, out, start, zustand=None):
    # Einstellungen (evtl. vom Aufrufer geaendert) an v2 weitergeben
    g = globals()
    for k in _NAMEN:
        setattr(v2, k, g[k])
    if zustand is None:
        zustand = neuer_zustand()
    return v2.verarbeite(buf, scanner, out, start, zustand)
