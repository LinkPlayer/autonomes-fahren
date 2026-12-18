"""NXP Cup Simulator: das Auto faehrt auf einer Strecke - mit der echten K64-Logik
(als Bibliothek aus den Firmware-Quellen) und dem echten Kamera-Code (Standard bis zum Umbau: 1.0,
siehe ANLEITUNG_SIMULATION.md Abschnitt 0).

Starten (im Ordner Simulation):
    python simulator.py
    python simulator.py --strecke acht --gas 0.4 --licht "alles zusammen"

Aufnahmen landen in ..\\..\\Fahrten (neben dem Repo), anschauen mit auswertung.py.
"""
import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nxpsim.pfade import FAHRTEN  # noqa: E402


def main():
    from nxpsim.render import LICHT_VORLAGEN
    from nxpsim.simulation import SimEinstellungen
    from nxpsim.strecke import VORLAGEN
    ap = argparse.ArgumentParser(description="NXP Cup Simulator")
    ap.add_argument("--strecke", default="oval", help="Vorlage (%s) oder Strecken-JSON" % ", ".join(VORLAGEN))
    ap.add_argument("--gas", type=float, default=0.3, help="Poti 1 (0..1)")
    ap.add_argument("--licht", default="normal", choices=list(LICHT_VORLAGEN))
    ap.add_argument("--kalibrierung", default="", help="pose.json der Kamera (sonst Standardkamera)")
    ap.add_argument("--aufnahmen", default=FAHRTEN, help="Ordner fuer Aufnahmen (Standard: %(default)s)")
    a = ap.parse_args()
    e = SimEinstellungen(strecke=a.strecke, gas=a.gas, kamera_kalibrierung=a.kalibrierung)
    e.licht = copy.deepcopy(LICHT_VORLAGEN[a.licht])
    from nxpsim.oberflaeche import starte_live
    starte_live(a.aufnahmen, e)


if __name__ == "__main__":
    main()
