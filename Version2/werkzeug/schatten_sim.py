"""Schattenbetrieb in der Simulation: 1.0 faehrt, 2.0 rechnet auf denselben Bildern mit.

So laesst sich 2.0 Bild fuer Bild gegen die Wahrheit und gegen 1.0 pruefen, ohne dass sich die Fahrt
aendert (im geschlossenen Kreis faehrt das Auto mit 2.0 sofort anders, dann sind Fehler schwer zu finden).

Aufruf: python schatten_sim.py --strecke oval --gas 0.35 [--programm ../kamera/programm_v2.py] [--aus x.pkl]
Bewegung fuer 2.0 (--bewegung): wahr, sensor, k64 oder ohne (siehe class Bewegung).

Wahrheit: 1.0 wird mit dem wahren Versatz in seinen Bildzeilen verglichen, 2.0 mit dem wahren Punkt der Spurmitte
im Abstand nah/mitte/fern von der Hinterachse (so rechnet 2.0). Auf der Geraden ist beides gleich.
"""
import argparse
import copy
import math
import os
import pickle
import sys
from array import array

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from aufnahme import REPO, SIMULATION, lade_modul  # noqa: E402

sys.path.insert(0, SIMULATION)
KAMERA_JSON = os.path.join(REPO, "Version2", "geometrie", "kamera_auto_vorlaeufig.json")
PROGRAMM_2 = os.path.join(REPO, "Version2", "kamera", "programm_v2.py")


TEMPO_BEI_GAS = {0.25: 800.0, 0.35: 1000.0, 0.45: 1170.0}   # Simulation, gleichmaessige Fahrt (mm/s)
LENK_MAX_GRAD, RADSTAND_MM = 35.0, 210.0


class Bewegung:
    """Bewegung des Autos seit dem letzten Kamerabild fuer 2.0, aus verschiedenen Quellen:
    wahr    genau aus der Fahrzeuglage der Simulation
    sensor  Gyro der Simulation (mit Rauschen und Nullpunktfehler) + Tempo (Platzhalter fuer Hall-Sensoren)
    gyro    Gyro der Simulation fuer die Drehung, die Strecke aber nur aus dem angenommenen Tempo (Gyro am K64,
            noch keine Hall-Sensoren)
    k64     was die Kamera heute schon bekommt: Servo-Wert aus dem $S-Status (10x/s, ca. 0,1 s alt),
            Lenkwinkel wie beim echten Auto (35 Grad bei 385 us), Fahrradmodell, Tempo nur angenommen
    ohne    keine Angabe (das Modell weiss nur, dass sich etwas bewegt)"""

    def __init__(self, sim, art="wahr", tempo_mm_s=None, verzug_ms=100.0):
        self.sim, self.art, self.verzug = sim, art, verzug_ms
        self.tempo = tempo_mm_s if tempo_mm_s is not None else TEMPO_BEI_GAS.get(round(sim.e.gas, 2), 1000.0)
        self.pose = None
        self.t = None

    def naechste(self):
        sim = self.sim
        x, y, psi = sim.fz.pose_hinterachse()
        t = sim.t_ms
        alt_pose, alt_t = self.pose, self.t
        self.pose, self.t = (x, y, psi), t
        if alt_pose is None or self.art == "ohne":
            return None
        if self.art == "wahr":
            x0, y0, p0 = alt_pose
            return {"ds_mm": math.hypot(x - x0, y - y0), "dpsi_rad": psi - p0}
        takt = [w for w in sim.takt if alt_t < w["t_ms"] <= t]
        if self.art == "gyro":
            faehrt = bool(sim.takt) and sim.takt[-1]["run"] == 3
            dpsi = sum(math.radians(w["gyro_gps"]) * 0.010 for w in takt)
            ds = self.tempo * (t - alt_t) / 1000.0 if faehrt else 0.0
            return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.05 * ds + 0.5,
                    "sigma_dpsi_rad": 0.03 * abs(dpsi) + 0.002, "tempo_geschaetzt": True}
        if self.art == "sensor":
            dpsi = sum(math.radians(w["gyro_gps"]) * 0.010 for w in takt)
            ds = sum(w["v"] * 10.0 for w in takt)
            return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.03 * ds + 0.5,
                    "sigma_dpsi_rad": 0.03 * abs(dpsi) + 0.002}
        # k64: Servo-Wert, wie ihn der letzte $S-Status (alle 100 ms, verzug alt) gemeldet hat
        if sim.takt and sim.takt[-1]["run"] != 3:
            return {"ds_mm": 0.0, "dpsi_rad": 0.0}
        t_status = math.floor((t - self.verzug) / 100.0) * 100.0
        servo = 1355.0
        for w in reversed(sim.takt):
            if w["t_ms"] <= t_status:
                servo = w["servo_us"]
                break
        d = LENK_MAX_GRAD * (servo - 1355.0) / 385.0 if servo >= 1355 else -LENK_MAX_GRAD * (1355.0 - servo) / 375.0
        ds = self.tempo * (t - alt_t) / 1000.0
        dpsi = ds * math.tan(math.radians(d)) / RADSTAND_MM
        # Tempo nur angenommen: das Modell schaetzt den Faktor selbst (tempo_geschaetzt); die Unsicherheit hier ist
        # nur noch die der Lenkung (Winkel-Annahme, Spiel, Status 0,1 s alt)
        return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.05 * ds + 0.5,
                "sigma_dpsi_rad": 0.2 * abs(dpsi) + 0.005, "tempo_geschaetzt": True, "dpsi_aus_tempo": True}


def lauf(strecke, gas, dauer=30.0, programm=PROGRAMM_2, bewegung="wahr", kamera=KAMERA_JSON, seed=1,
         tempo_mm_s=None):
    from nxpsim.batch import LICHT_VORLAGEN
    from nxpsim.simulation import SimEinstellungen, Simulation
    e = SimEinstellungen(strecke=strecke, gas=gas, dauer_s=dauer, seed=seed)
    e.licht = copy.deepcopy(LICHT_VORLAGEN["normal"])
    e.kamera_kalibrierung = kamera
    e.kamera_wie_auto = True
    sim = Simulation(e)
    P = lade_modul(programm, "programm_schatten")
    z2 = P.neuer_zustand()
    out2 = array("H", [0] * (3 * P.MAX_ZEILEN))
    st2 = [sim.algo.par["X_MITTE"]]
    quelle = Bewegung(sim, bewegung, tempo_mm_s)
    reihe = []
    alt_bild = sim.algo.bild

    def bild(img, *a, **k):
        erg1 = alt_bild(img, *a, **k)
        for name, wert in sim.algo.par.items():
            setattr(P, name, int(wert))
        x, y, psi = sim.fz.pose_hinterachse()
        bew = quelle.naechste()
        if bew is not None:
            z2["bewegung"] = bew
        buf = bytearray(np.ascontiguousarray(img, dtype=np.uint8).tobytes())
        n, g, w, q, kr, fl, st = P.verarbeite(buf, P.zeilen_scan_py, out2, st2[0], z2)
        st2[0] = st
        G = z2["g2"]
        reihe.append(dict(g2=bool(g), w2=list(w), q2=q, aus2=getattr(G, "ausreisser", 0),
                          pkt2=getattr(G, "punkte_zuletzt", 0), g1=erg1["gueltig"], w1=list(erg1["werte"]),
                          pose=(x, y, psi)))
        return erg1

    sim.algo.bild = bild
    zus = sim.lauf()
    info = sim.bilder_info
    for r, b in zip(reihe, info):
        r.update(t_ms=b["t_ms"], wahr=[b["wahr_nah"], b["wahr_mitte"], b["wahr_fern"]], kreuzung=b["kreuzung"])
    # Wahrheit fuer 2.0: Punkt der wahren Spurmitte im Abstand L von der Hinterachse (wie 2.0 ihn ausgibt)
    if hasattr(P, "_abstaende_fuer"):
        d, x_auto = P._abstaende_fuer(P.Y_NAH, P.Y_MITTE, P.Y_FERN, P.X_MITTE)
        idx = None
        for r in reihe:
            idx = sim.strecke.naechster(r["pose"][0], r["pose"][1], idx_hint=idx).idx
            w = []
            for L in d:
                z = wahrer_zielpunkt(sim.strecke, r["pose"], idx, L)
                w.append(np.nan if z is None else max(-2000.0, min(2000.0, (z[0] - x_auto) * 1000.0 / 255.0)))
            r["wahr_L"] = w
    return reihe, zus


def wahrer_zielpunkt(strecke, pose, idx, L, faktor=1.2):
    """Punkt der Mittellinie (eigener Ast, ab der naechsten Stelle vorwaerts) im Abstand L von der Hinterachse,
    im Fahrzeugsystem (x rechts, y vor). Wie im Spurmodell: gesucht wird bis zur Bogenlaenge faktor * L, in
    engen Kurven ist es sonst der Punkt dort (sonst laege "fern" auf der anderen Seite des Ovals)."""
    X, Y, psi = pose
    s = strecke.naechster(X, Y, idx_hint=idx).s
    for k in range(0, 800):
        px, py, _ = strecke.punkt(s + 5.0 * k)
        if math.hypot(px - X, py - Y) >= L or 5.0 * k >= faktor * L:
            dx, dy = px - X, py - Y
            return (dx * math.sin(psi) - dy * math.cos(psi), dx * math.cos(psi) + dy * math.sin(psi))
    return None


def auswertung(reihe):
    """Fehler gegen die Wahrheit (mm), Spruenge (mm) und Verzug (Bilder) fuer 1.0 und 2.0."""
    erg = {}
    for v in ("1", "2"):
        for i, name in enumerate(("nah", "mitte", "fern")):
            f = []
            werte = []
            for r in reihe:
                wa = r["wahr_L"][i] if (v == "2" and "wahr_L" in r) else r["wahr"][i]
                g = r["g" + v]
                x = r["w" + v][i] if g else np.nan
                werte.append(x)
                if g and np.isfinite(wa):
                    f.append(abs(x - wa) * 0.255)
            werte = np.array(werte, float)
            wahr = np.array([r["wahr_L"][i] if (v == "2" and "wahr_L" in r) else r["wahr"][i] for r in reihe], float)
            # Spruenge des FEHLERS von Bild zu Bild (die Wahrheit selbst aendert sich in Kurven schnell)
            d = np.abs(np.diff(werte - wahr)) * 0.255
            d = d[np.isfinite(d)]
            beste = (0, -2.0)
            for lag in range(0, 10):
                a1, a2 = werte[lag:], wahr[:len(wahr) - lag]
                ok = np.isfinite(a1) & np.isfinite(a2)
                if np.sum(ok) > 50:
                    rr = np.corrcoef(a1[ok], a2[ok])[0, 1]
                    if rr > beste[1]:
                        beste = (lag, rr)
            erg["%s_%s" % (v, name)] = dict(fehler_median=float(np.median(f)) if f else float("nan"),
                                            fehler_p95=float(np.percentile(f, 95)) if f else float("nan"),
                                            spruenge_25=int(np.sum(d > 25)), verzug_bilder=beste[0],
                                            ungueltig=int(sum(1 for r in reihe if not r["g" + v])))
    return erg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strecke", default="oval")
    ap.add_argument("--gas", type=float, default=0.35)
    ap.add_argument("--dauer", type=float, default=30.0)
    ap.add_argument("--programm", default=PROGRAMM_2)
    ap.add_argument("--bewegung", default="wahr", choices=("wahr", "sensor", "gyro", "k64", "ohne"))
    ap.add_argument("--tempo", type=float, default=None, help="k64: angenommenes Tempo (mm/s)")
    ap.add_argument("--aus", default="")
    a = ap.parse_args()
    reihe, zus = lauf(a.strecke, a.gas, a.dauer, os.path.abspath(a.programm), a.bewegung, tempo_mm_s=a.tempo)
    erg = auswertung(reihe)
    print("%s gas %.2f, %d Bilder (1.0 faehrt, e_mit %.0f mm)" % (a.strecke, a.gas, len(reihe), zus["abweichung_mittel_mm"]))
    print("%-9s %14s %14s %10s %8s %9s" % ("", "Fehler Median", "Fehler 95 %", "Spr.>25mm", "Verzug", "ungueltig"))
    print("(Spruenge: Fehler aendert sich von Bild zu Bild um mehr als 25 mm)")
    for k, d in erg.items():
        print("%-9s %12.1f mm %12.1f mm %10d %6d B %9d" % (k, d["fehler_median"], d["fehler_p95"],
                                                          d["spruenge_25"], d["verzug_bilder"], d["ungueltig"]))
    if a.aus:
        with open(a.aus, "wb") as f:
            pickle.dump(reihe, f)


if __name__ == "__main__":
    main()
