"""PC-Test fuer Version2/kamera/hoehe_pruefen.py (Kamerahoehe mit zwei Klebebaendern bestimmen).

Erzeugt kuenstliche Kamerabilder eines hellen Bodens mit zwei dunklen Baendern quer vor dem Auto, fuer Kameras mit
bekannter Hoehe und bekanntem Abstand zur Hinterachse, und prueft, ob das Skript beides wiederfindet. Die Kameras
sind Loesungen der Kalibrierung aus den Aufnahmen (dieselbe Familie wie in der Tabelle des Skripts); 370 und 410 mm
liegen zwischen den Tabellenhoehen.

Aufruf: python test_hoehe_pruefen.py
"""
import json
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "Version2", "werkzeug"))
from aufnahme import SIMULATION  # noqa: E402

sys.path.insert(0, SIMULATION)
from nxpsim.kamera_modell import KameraModell  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "Version2", "kamera"))
import hoehe_pruefen as HP  # noqa: E402

KAL = os.path.join(REPO, "Version2", "geometrie", "kamera_auto.json")
# Loesungen der Kalibrierung fuer 370 und 410 mm (kalibrierung_aus_aufnahmen.py --hoehe 370/410, 15.12.)
ZWISCHEN = {370.0: dict(pitch_deg=44.988, roll_deg=-0.285, fx=163.937, k1=-0.0790, cx=139.416),
            410.0: dict(pitch_deg=40.604, roll_deg=-0.797, fx=194.527, k1=-0.1659, cx=140.870)}
GRENZE_HOEHE_MM = 6.0
BILDER = 12                 # Bilder je Fall (das Skript nimmt 30)
GRENZE_ABSTAND_MM = 15.0


def kamera(kal, hoehe, d):
    f = None
    for g in kal["familie"]:
        if g["hoehe_mm"] == hoehe:
            f = g
    if f is None:
        f = dict(ZWISCHEN[hoehe], hoehe_mm=hoehe)
    lens = kal["lens"]
    return KameraModell(f["fx"], f["fx"], f["cx"], lens["cy"], [f["k1"], 0.0, 0.0, 0.0], (320, 240), (0.0, d, hoehe),
                        None, "Test", f["pitch_deg"], 0.0, f["roll_deg"])


_flaeche = {}


def bild(km, baender, breite=40.0, rauschen=4.0, seed=1, unter=4, name=None):
    """Graubild 320 x 240. Jedes Pixel ist der Mittelwert aus unter x unter Punkten (sonst laege jede Kante genau auf
    einer Pixelgrenze, egal wo sie wirklich ist)."""
    key = (name, tuple(baender), breite, unter)
    if name is None or key not in _flaeche:
        o = (np.arange(unter) + 0.5) / unter - 0.5
        uu, vv = np.meshgrid(np.arange(320 * unter) / unter + o[0], np.arange(240 * unter) / unter + o[0])
        x, y = km.bild_zu_boden(uu.ravel(), vv.ravel())
        x, y = x.reshape(240 * unter, 320 * unter), y.reshape(240 * unter, 320 * unter)
        fein = np.full(x.shape, 190.0)
        for b in baender:
            fein[(y >= b) & (y <= b + breite) & (np.abs(x) < 200)] = 35.0
        _flaeche[key] = fein.reshape(240, unter, 320, unter).mean(axis=(1, 3))
    img = _flaeche[key].copy()
    img[165:, 95:213] = 60.0                    # das eigene Auto unten in der Mitte
    # Unschaerfe wie bei einer echten Linse (ca. 1 Pixel), sonst sind die Kanten unrealistisch hart
    k = np.array([0.25, 0.5, 0.25])
    img = np.apply_along_axis(lambda r: np.convolve(r, k, mode="same"), 0, img)
    img = np.apply_along_axis(lambda r: np.convolve(r, k, mode="same"), 1, img)
    img += np.random.default_rng(seed).normal(0, rauschen, img.shape)
    return bytearray(np.clip(img, 0, 255).astype(np.uint8).tobytes())


def main():
    kal = json.load(open(KAL, encoding="utf-8"))
    fehler = 0
    for hoehe in (370.0, 380.0, 390.0, 400.0, 410.0):
        for d in (130.0, 150.0, 170.0):
            # wie das Skript: Kanten ueber mehrere Bilder (anderes Rauschen) mitteln, Median
            z1, z2 = [], []
            km = kamera(kal, hoehe, d)
            for seed in range(BILDER):
                k = HP.kanten(HP.profil(bild(km, HP.BAND_MM, seed=seed, name=(hoehe, d)), 320))
                if len(k) >= 2:
                    z1.append(k[0])
                    z2.append(k[1])
            e = HP.schaetzen(HP.median(z1), HP.median(z2)) if len(z1) > BILDER // 2 else None
            ok = e is not None and abs(e[0] - hoehe) <= GRENZE_HOEHE_MM and abs(e[1] - d) <= GRENZE_ABSTAND_MM
            fehler += 0 if ok else 1
            print("wahr %3.0f mm hoch, %3.0f mm vor der Hinterachse -> %s %s" % (
                hoehe, d, ("geschaetzt %3.0f / %3.0f mm" % e) if e else "keine Schaetzung", "" if ok else "  FALSCH"))
    print("Beispiel-Ausgabe:", HP.auswerten(*HP.kanten(HP.profil(bild(kamera(kal, 400.0, 140.0), HP.BAND_MM), 320))[:2]))
    print("BESTANDEN" if fehler == 0 else "%d FALSCH" % fehler)
    return fehler


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
