"""Hilfen fuer Version 2.0: Aufnahmen lesen und die Kamera-Auswertung 1.0 (main.py) darauf anwenden.

Eine Aufnahme ist ein Ordner wie Karte/auto_005 mit
    bilder.csv            eine Zeile pro gespeichertem Bild (idx, t_ms, Werte, K64-Status)
    b00000.jpg ...        Bilder (seit 08.12. in Unterordnern t000, t001, ... mit je 250 Bildern)
"""
import csv
import importlib.util
import os
from array import array

import cv2
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAIN_1 = os.path.join(REPO, "Kamera", "OpenMV", "main.py")
SIMULATION = os.path.join(REPO, "Simulation")


def lade_modul(pfad, name):
    """Python-Datei als Modul laden (z. B. main.py der Kamera, laeuft auch am PC)."""
    spec = importlib.util.spec_from_file_location(name, pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def lade_main_1(pfad=MAIN_1):
    return lade_modul(pfad, "kamera_main_1")


def k64_status(text):
    """'$S,seq,modus,zustand,stopp,lenkung,servo,esc,ubat[,kp,kd,glaett]*CS' -> dict oder None."""
    if not text or not text.startswith("$S,"):
        return None
    teile = text.split("*")[0].split(",")
    try:
        z = [int(t) for t in teile[1:]]
    except ValueError:
        return None
    if len(z) < 8:
        return None
    d = dict(seq=z[0], modus=z[1], zustand=z[2], stopp=z[3], lenkung=z[4], servo_us=z[5],
             esc_us=z[6], ubat_cv=z[7])
    if len(z) >= 11:
        d.update(kp_x100=z[8], kd_ms=z[9], glaett_ms=z[10])
    return d


class Aufnahme:
    def __init__(self, ordner):
        self.ordner = ordner
        self.name = os.path.basename(os.path.normpath(ordner))
        with open(os.path.join(ordner, "bilder.csv"), newline="") as f:
            self.zeilen = {int(r["idx"]): r for r in csv.DictReader(f)}
        self.indizes = sorted(self.zeilen)

    def pfad(self, idx):
        p = os.path.join(self.ordner, "b%05d.jpg" % idx)
        if not os.path.exists(p):
            p = os.path.join(self.ordner, "t%03d" % (idx // 250), "b%05d.jpg" % idx)
        return p

    def bild(self, idx):
        """Graubild 320 x 240 (uint8) oder None (z. B. nach der Fahrt geloeschte Bilder)."""
        p = self.pfad(idx)
        return cv2.imread(p, cv2.IMREAD_GRAYSCALE) if os.path.exists(p) else None

    def werte(self, idx):
        """Was die Kamera live gemeldet hat: nah, mitte, fern (Promille), gueltig, flags, qualitaet."""
        r = self.zeilen[idx]
        return dict(nah=int(r["nah"]), mitte=int(r["mitte"]), fern=int(r["fern"]),
                    gueltig=r["gueltig"] == "1", flags=int(r["flags"]), qualitaet=int(r["qualitaet"]),
                    t_ms=int(r["t_ms"]))

    def k64(self, idx):
        return k64_status(self.zeilen[idx].get("k64_status", ""))


def kanten_roh(M, img, start=None):
    """Zeilen-Scanner von 1.0 auf ein Bild: Liste (y, links, rechts) in Pixeln, M.KEINE = keine Kante.
    Die Kante liegt genau in der Mitte des Hell-Dunkel-Uebergangs."""
    buf = bytearray(np.ascontiguousarray(img).tobytes())
    out = array("H", [0] * (3 * M.MAX_ZEILEN))
    n = M.zeilen_scan_py(buf, 320, M.Y_START, M.Y_ENDE, M.SCHRITT, M.SCHWELLE, M.KONTRAST,
                         M.X_MITTE if start is None else start, out, M.maske_wert())
    return [(out[3 * i], out[3 * i + 1], out[3 * i + 2]) for i in range(n)]
