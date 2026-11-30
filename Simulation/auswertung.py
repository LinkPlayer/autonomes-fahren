"""Fahrten anschauen und auswerten (aus der Simulation oder vom echten Auto).

    python auswertung.py                      neueste Fahrt aus ..\\..\\Fahrten
    python auswertung.py <Fahrt-Ordner>       bestimmte Fahrt
    python auswertung.py --import video.mp4   Video oder Bilderordner (jpg/png, optional mit
                                              log.csv der Kamera) uebernehmen und anzeigen
    python auswertung.py --liste              vorhandene Fahrten auflisten
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nxpsim.pfade import FAHRTEN  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="NXP Cup Auswertung")
    ap.add_argument("ordner", nargs="?", help="Fahrt-Ordner")
    ap.add_argument("--import", dest="imp", help="Video-Datei oder Bilderordner importieren")
    ap.add_argument("--fahrten", default=FAHRTEN, help="Ordner mit Fahrten (Standard: %(default)s)")
    ap.add_argument("--liste", action="store_true")
    a = ap.parse_args()
    from nxpsim.aufzeichnung import finde_fahrten, importiere_video
    if a.liste:
        for o in finde_fahrten(a.fahrten):
            print(o)
        return
    ordner = a.ordner
    if a.imp:
        os.makedirs(a.fahrten, exist_ok=True)
        print("Importiere", a.imp, "...")
        ordner = importiere_video(a.imp, a.fahrten)
        print("->", ordner)
    from nxpsim.oberflaeche import starte_betrachter
    starte_betrachter(ordner, a.fahrten)


if __name__ == "__main__":
    main()
