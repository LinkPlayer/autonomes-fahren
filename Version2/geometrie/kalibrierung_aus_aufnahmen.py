"""Kamera-Einbaulage und Linse aus Aufnahmen schaetzen (vorlaeufige Kalibrierung fuer Version 2.0).

Idee: Auf einem geraden Stueck sind die beiden Innenkanten der schwarzen Linien auf dem Boden zwei
parallele Geraden im Abstand KANTEN_ABSTAND_MM (55 cm Spur minus 2 x 2 cm Linie = 51 cm). Gesucht
sind die Kamerawerte, mit denen die gefundenen Kanten auf dem Boden genau so aussehen. Wo die Spur
im einzelnen Bild liegt (seitlich, Winkel, leichte Kruemmung), ist pro Bild frei; Ausreisser zaehlen
weniger.

Was die Aufnahmen bestimmen und was nicht (Ergebnis 12.12.):
- Gut bestimmt: wie breit 1 Pixel quer zur Fahrt in jeder Zeile ist (die Spur misst ueberall
  51 cm), Rollwinkel, Bildmitte quer (cx).
- NICHT bestimmt: wie weit jede Zeile vor dem Auto liegt. Hoehe, Neigung, Brennweite und Verzeichnung
  lassen sich gegeneinander tauschen, ohne dass die Spur anders aussieht (Familie von Loesungen,
  siehe --familie). Eine einzige Messung legt sie fest: die Kamerahoehe (Lineal) oder besser die
  Kalibrierung auf der Matte. Gemessen (Dylan, 15.12., Lineal): vorderer Mittelpunkt der Linse ca.
  39 cm ueber dem Boden und ca. 15 cm vor der Hinterachse -> HOEHE_MM, D_MM. Bis 14.12. war die Hoehe
  nur angenommen (360 mm, "Mast ca. 36 cm" aus der Simulation) und D 95 mm.
- Nicht aus den Bildern: Kamera seitlich (x), Gierwinkel, Abstand vor der Hinterachse (D_MM).

Aufruf:  python kalibrierung_aus_aufnahmen.py <aufnahme> [<aufnahme> ...] [--hoehe 390] [--abstand 150] [--familie]
"""
import argparse
import datetime
import json
import math
import os
import sys

import numpy as np
from scipy.optimize import least_squares

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "werkzeug"))
from aufnahme import SIMULATION, Aufnahme, kanten_roh, lade_main_1  # noqa: E402

sys.path.insert(0, SIMULATION)
from nxpsim.kamera_modell import KameraModell  # noqa: E402

KANTEN_ABSTAND_MM = 510.0
D_MM = 150.0                # gemessen 15.12. (ca. 15 cm vor der Hinterachse)
HOEHE_MM = 390.0            # gemessen 15.12. (ca. 39 cm)
FAMILIE = (320.0, 340.0, 350.0, 360.0, 370.0, 380.0, 400.0, 410.0, 420.0, 430.0)   # --familie: diese Hoehen auch
ZEILE_MIN = 60              # oberste benutzte Zeile: weiter oben sieht die Kamera oft schon die naechste Kurve
NAMEN = ("pitch_grad", "roll_grad", "hoehe_mm", "fx_px", "k1", "cx_px")
CY = 119.5


def modell(p, d_mm=None):
    pitch, roll, z, fx, k1, cx = p
    return KameraModell(fx, fx, cx, CY, [k1, 0.0, 0.0, 0.0], (320, 240), (0.0, D_MM if d_mm is None else d_mm, z),
                        None, "Fit aus Aufnahmen (vorlaeufig)", pitch, 0.0, roll)


# ------------------------------------------------------------------ Bilder auswaehlen
def gerade_bilder(A, M, max_bilder, abstand=4):
    """Bilder, in denen 1.0 eine gerade Spur mit fast nur guten Zeilen gesehen hat."""
    kand = []
    for i in A.indizes:
        w = A.werte(i)
        if not w["gueltig"] or (w["flags"] & 2) or w["qualitaet"] < 75:
            continue
        if max(abs(w["nah"]), abs(w["mitte"])) > 350 or abs(w["mitte"] - w["nah"]) > 200:
            continue
        kand.append(i)
    kand = kand[::abstand]
    if len(kand) > max_bilder:
        kand = [kand[int(j * len(kand) / max_bilder)] for j in range(max_bilder)]
    daten = []
    for i in kand:
        img = A.bild(i)
        if img is None:
            continue
        pts = [(y, l, r) for (y, l, r) in kanten_roh(M, img)
               if l != M.KEINE and r != M.KEINE and 2 < l < r < 317 and y >= ZEILE_MIN]
        if len(pts) >= 40:
            daten.append((A.name, i, np.array(pts, float)))
    return daten


# ------------------------------------------------------------------ Fit
class Fit:
    def __init__(self, daten):
        self.daten = daten
        u, v, seite, bild = [], [], [], []
        for k, (_n, _i, pts) in enumerate(daten):
            for s, spalte in ((0, 1), (1, 2)):
                u.append(pts[:, spalte])
                v.append(pts[:, 0])
                seite.append(np.full(len(pts), s))
                bild.append(np.full(len(pts), k))
        self.u = np.concatenate(u)
        self.v = np.concatenate(v)
        self.seite = np.concatenate(seite)
        self.bild = np.concatenate(bild)
        self.grenzen = np.searchsorted(self.bild, np.arange(len(daten) + 1))

    def boden(self, p):
        km = modell(p)
        x, y = km.bild_zu_boden(self.u, self.v)
        x1, _ = km.bild_zu_boden(self.u + 1.0, self.v)
        mm_pro_px = np.abs(x1 - x)
        return x, y, mm_pro_px

    def spur_pro_bild(self, x, y, g, kruemmung=True):
        """Pro Bild Spurmitte x = c + t*y + k/2*y^2, Kanten senkrecht dazu im Abstand B/2.
        Robust: Punkte, die mehr als 2 px daneben liegen, zaehlen weniger (Huber).
        Gibt Parameter je Bild (c, t, k) und Reste (mm)."""
        n = len(self.daten)
        par = np.zeros((n, 3))
        rest = np.zeros_like(x)
        b2 = KANTEN_ABSTAND_MM / 2.0
        for j in range(n):
            a, e = self.grenzen[j], self.grenzen[j + 1]
            xs, ys, gs, ss = x[a:e], y[a:e], g[a:e], self.seite[a:e]
            vz = np.where(ss == 0, -1.0, 1.0)
            yy = ys / 1000.0                       # in m, damit die Zahlen handlich bleiben
            spalten = [np.ones_like(yy), yy] + ([0.5 * yy * yy] if kruemmung else [])
            A0 = np.column_stack(spalten)
            w = gs.copy()
            q = np.zeros(A0.shape[1])
            for _ in range(4):
                steig = q[1] + (q[2] * yy if kruemmung else 0.0)
                s = np.sqrt(1.0 + (steig / 1000.0) ** 2)
                ziel = xs - vz * s * b2
                q = np.linalg.lstsq(A0 * w[:, None], ziel * w, rcond=None)[0]
                r = (xs - (A0 @ q + vz * s * b2)) * gs     # in px
                w = gs * np.minimum(1.0, 2.0 / np.maximum(np.abs(r), 1e-9))
            steig = q[1] + (q[2] * yy if kruemmung else 0.0)
            s = np.sqrt(1.0 + (steig / 1000.0) ** 2)
            rest[a:e] = xs - (A0 @ q + vz * s * b2)
            par[j, :len(q)] = q
        return par, rest

    def reste(self, p):
        x, y, mmpx = self.boden(p)
        ok = np.isfinite(x) & np.isfinite(y) & (mmpx > 0)
        g = np.where(ok, 1.0 / np.where(ok, mmpx, 1.0), 0.0)
        x = np.where(ok, x, 0.0)
        y = np.where(ok, y, 0.0)
        _par, rest = self.spur_pro_bild(x, y, g)
        r = rest * g                     # Rest in Pixeln
        return np.where(ok, r, 50.0)


FREI = (0, 1, 3, 4, 5)      # Hoehe (2) ist fest
UNTEN = (15.0, -15.0, 150.0, 60.0, -0.5, 110.0)
OBEN = (85.0, 15.0, 700.0, 400.0, 0.5, 210.0)
SKALA = (1.0, 1.0, 10.0, 5.0, 0.02, 2.0)


def fitte(f, start):
    """Least-Squares mit fester Hoehe start[2]; Rest robust (Ausreisser > 1 px zaehlen weniger)."""
    def setze(q):
        v = list(start)
        for j, i in enumerate(FREI):
            v[i] = q[j]
        return v
    erg = least_squares(lambda q: f.reste(setze(q)), [start[i] for i in FREI],
                        bounds=([UNTEN[i] for i in FREI], [OBEN[i] for i in FREI]), loss="soft_l1",
                        f_scale=1.0, x_scale=[SKALA[i] for i in FREI], diff_step=1e-4)
    return setze(erg.x)


def grobsuche(f, hoehe):
    """Startwert: Neigung und Brennweite grob durchprobieren (Bildmitte quer 145 px)."""
    beste = None
    for pitch in range(30, 75, 5):
        for fx in (110.0, 130.0, 155.0, 180.0, 210.0):
            p = [float(pitch), 0.0, hoehe, fx, 0.0, 145.0]
            r = f.reste(p)
            kosten = float(np.mean(np.minimum(np.abs(r), 5.0)))
            if beste is None or kosten < beste[0]:
                beste = (kosten, p)
    return beste[1]


# ------------------------------------------------------------------ Gegenprobe
def breiten_probe(f, p):
    """Abstand der beiden Kanten senkrecht zur Spur, je Bildzeile (sollte ueberall 510 mm sein).
    Rechnet pro Bild die Spurmitte nur aus der linken Kante und misst, wie weit die rechte davon liegt."""
    x, y, mmpx = f.boden(p)
    ok = np.isfinite(x) & np.isfinite(mmpx) & (mmpx > 0)
    g = np.where(ok, 1.0 / np.where(ok, mmpx, 1.0), 0.0)
    par, _r = f.spur_pro_bild(np.where(ok, x, 0.0), np.where(ok, y, 0.0), g)
    zeilen = {}
    for k in range(len(f.daten)):
        a, e = f.grenzen[k], f.grenzen[k + 1]
        n = (e - a) // 2
        c, t, kk = par[k]
        for j in range(n):
            if not (ok[a + j] and ok[a + n + j]):
                continue
            # Mitte der beiden Kantenpunkte, Steigung der Spur dort, Abstand senkrecht
            ym = 0.5 * (y[a + j] + y[a + n + j]) / 1000.0
            steig = (t + kk * ym) / 1000.0
            dx = x[a + n + j] - x[a + j]
            dy = y[a + n + j] - y[a + j]
            # Normale zur Spur: (1, -steig)/sqrt(1+steig^2)
            breite = (dx - steig * dy) / math.sqrt(1.0 + steig * steig)
            zeilen.setdefault(int(f.v[a + j]), []).append(breite)
    return {z: (float(np.median(w)), len(w)) for z, w in sorted(zeilen.items())}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("aufnahmen", nargs="+")
    ap.add_argument("--max-bilder", type=int, default=60, help="gerade Bilder je Aufnahme")
    ap.add_argument("--hoehe", type=float, default=HOEHE_MM, help="Kamerahoehe in mm (gemessen oder angenommen)")
    ap.add_argument("--abstand", type=float, default=D_MM, help="Linse vor der Hinterachse in mm (gemessen)")
    ap.add_argument("--familie", action="store_true", help="Loesungen fuer verschiedene Hoehen auflisten")
    ap.add_argument("--aus", default=os.path.join(HIER, "kamera_auto.json"))
    a = ap.parse_args()

    M = lade_main_1()
    daten = []
    for ordner in a.aufnahmen:
        A = Aufnahme(ordner)
        g = gerade_bilder(A, M, a.max_bilder)
        print("%-10s %3d gerade Bilder" % (A.name, len(g)))
        daten += g
    if len(daten) < 10:
        sys.exit("zu wenige gerade Bilder")
    f = Fit(daten)

    hoehen = [a.hoehe] + ([h for h in FAMILIE if h != a.hoehe] if a.familie else [])
    familie = []
    for h in hoehen:
        p = fitte(f, grobsuche(f, h))
        km = modell(p, a.abstand)
        r = f.reste(p)
        ent = km.zeilen_entfernung([M.Y_NAH, M.Y_MITTE, M.Y_FERN, M.Y_START, M.Y_ENDE], spalte=M.X_MITTE)
        familie.append((h, p, r, ent))
        print("Hoehe %3.0f mm: Neigung %5.1f Grad, Roll %5.1f, fx %5.1f px, k1 %6.3f, cx %5.1f | Rest Median %.2f px, "
              "90 %% %.2f px | Zeilen nah/mitte/fern %3.0f/%3.0f/%4.0f mm vor der Hinterachse" % (
                  h, p[0], p[1], p[3], p[4], p[5], np.median(np.abs(r)), np.percentile(np.abs(r), 90), *ent[:3]))
    h, p, r, ent = familie[0]
    km = modell(p, a.abstand)
    br = breiten_probe(f, p)
    print("Spurbreite (Soll 510 mm) je Zeile:", " ".join("y%d:%.0f" % (z, br[z][0]) for z in sorted(br)[::8]))
    print("Breite eines Pixels quer zur Fahrt (mm/px) in Zeile nah/mitte/fern: %s" % " / ".join(
        "%.2f" % abs(km.bild_zu_boden(np.array([M.X_MITTE + 1.0]), np.array([float(z)]))[0][0]
                     - km.bild_zu_boden(np.array([float(M.X_MITTE)]), np.array([float(z)]))[0][0])
        for z in (M.Y_NAH, M.Y_MITTE, M.Y_FERN)))

    aus = {
        "quelle": "Version2/geometrie/kalibrierung_aus_aufnahmen.py",
        "erstellt": datetime.date.today().isoformat(),
        "hinweis": ("Aus Aufnahmen geschaetzt, Hoehe (%.0f mm) und Abstand vor der Hinterachse (d %.0f mm) mit dem "
                    "Lineal gemessen (Dylan 15.12., je ca.). Quer zur Fahrt gut bestimmt; die Abstaende der Zeilen "
                    "haengen an der Hoehe. x und Gierwinkel angenommen (0)." % (h, a.abstand)),
        "aufnahmen": [os.path.basename(os.path.normpath(o)) for o in a.aufnahmen],
        "position_mm": {"x": 0.0, "d": a.abstand, "z": float(p[2])},
        "rotation_car_to_cam": km.R.tolist(),
        "pitch_deg": float(p[0]), "yaw_deg": 0.0, "roll_deg": float(p[1]),
        "lens": {"fx": float(p[3]), "fy": float(p[3]), "cx": float(p[5]), "cy": CY,
                 "distortion_k1_k4": [float(p[4]), 0.0, 0.0, 0.0], "resolution_px": [320, 240]},
        "guete": {"rest_median_px": float(np.median(np.abs(r))), "rest_p90_px": float(np.percentile(np.abs(r), 90)),
                  "gerade_bilder": len(daten)},
        "zeilen_abstand_mm": {"Y_NAH": float(ent[0]), "Y_MITTE": float(ent[1]), "Y_FERN": float(ent[2])},
        "familie": [{"hoehe_mm": hh, "pitch_deg": float(pp[0]), "roll_deg": float(pp[1]), "fx": float(pp[3]),
                     "k1": float(pp[4]), "cx": float(pp[5]), "nah_mm": float(ee[0]), "mitte_mm": float(ee[1]),
                     "fern_mm": float(ee[2])} for (hh, pp, _rr, ee) in sorted(familie)],
    }
    with open(a.aus, "w", encoding="utf-8") as fo:
        json.dump(aus, fo, indent=2, ensure_ascii=False)
    print("gespeichert:", a.aus)


if __name__ == "__main__":
    main()
