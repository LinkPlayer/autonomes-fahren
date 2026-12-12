"""Spurgedaechtnis in der Simulation ansehen: Kette, Messpunkte und wahre Spurmitte als Bilder (von oben).

Aufruf: python kette_ansehen.py --strecke acht --bilder 200-230 [--schritt 2] [--aus /tmp/kette]
Je Bild eine PNG-Datei: Auto unten in der Mitte (Hinterachse = 0,0), x quer (+ rechts), y nach vorn.
  grau      wahre Spurmitte (eigener Ast), hellgrau: andere Aeste (z. B. Kreuzung der 8)
  Punkte    Messungen dieses Bilds (blau: aus beiden Kanten, gruen: aus einer Kante)
  Linie     Kette des Gedaechtnisses, Farbe = Vertrauen (hell = wenig)
  Kreuze    Zielpunkte nah/mitte/fern (rot) und die wahren Zielpunkte (schwarz)
"""
import argparse
import copy
import math
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import schatten_sim as S  # noqa: E402
from aufnahme import lade_modul  # noqa: E402


wahrer_zielpunkt = S.wahrer_zielpunkt


def im_auto(pose, xs, ys):
    X, Y, psi = pose
    dx, dy = np.asarray(xs) - X, np.asarray(ys) - Y
    return dx * math.sin(psi) - dy * math.cos(psi), dx * math.cos(psi) + dy * math.sin(psi)


def lauf_mit_aufzeichnung(strecke, gas, bis_bild, programm=S.PROGRAMM_2):
    from nxpsim.batch import LICHT_VORLAGEN
    from nxpsim.simulation import SimEinstellungen, Simulation
    e = SimEinstellungen(strecke=strecke, gas=gas, dauer_s=bis_bild / 30.0 + 1.0, seed=1)
    e.licht = copy.deepcopy(LICHT_VORLAGEN["normal"])
    e.kamera_kalibrierung = S.KAMERA_JSON
    e.kamera_wie_auto = True
    sim = Simulation(e)
    P = lade_modul(programm, "programm_ansehen")
    SG = P.SG
    z2 = P.neuer_zustand()
    from array import array
    out2 = array("H", [0] * (3 * P.MAX_ZEILEN))
    st2 = [sim.algo.par["X_MITTE"]]
    alt_bild = sim.algo.bild
    alt_mp = SG.mittelpunkte
    rec = []
    zuletzt = {"pose": None, "punkte": []}

    def mp(roh, keine, G=None):
        p = alt_mp(roh, keine, G)
        zuletzt["punkte"] = list(p)
        return p

    SG.mittelpunkte = mp

    def bild(img, *a, **k):
        erg1 = alt_bild(img, *a, **k)
        for name, wert in sim.algo.par.items():
            setattr(P, name, int(wert))
        pose = sim.fz.pose_hinterachse()
        if zuletzt["pose"] is not None:
            x0, y0, p0 = zuletzt["pose"]
            z2["bewegung"] = {"ds_mm": math.hypot(pose[0] - x0, pose[1] - y0), "dpsi_rad": pose[2] - p0}
        zuletzt["pose"] = pose
        buf = bytearray(np.ascontiguousarray(img, dtype=np.uint8).tobytes())
        n, g, w, q, kr, fl, st = P.verarbeite(buf, P.zeilen_scan_py, out2, st2[0], z2)
        st2[0] = st
        G = z2["g2"]
        d, x_auto = P._abstaende_fuer(P.Y_NAH, P.Y_MITTE, P.Y_FERN, P.X_MITTE)
        rec.append(dict(pose=pose, kette=[list(q) for q in G.p], punkte=zuletzt["punkte"], g2=bool(g), w2=list(w),
                        w1=list(erg1["werte"]), g1=erg1["gueltig"], ziel=[G.zielpunkt(L) for L in d], L=d,
                        x_auto=x_auto, aus=G.ausreisser, blind=(G.blind_mm, G.blind_bilder)))
        if len(rec) > bis_bild:
            raise StopIteration
        return erg1

    sim.algo.bild = bild
    try:
        sim.lauf()
    except StopIteration:
        pass
    # Index der Mittellinie mitfuehren (Kreuzung der 8: zwei Aeste nah beieinander)
    idx = None
    for r in rec:
        n = sim.strecke.naechster(r["pose"][0], r["pose"][1], idx_hint=idx)
        idx = n.idx
        r["idx"] = idx
        r["wahr_ziel"] = [wahrer_zielpunkt(sim.strecke, r["pose"], idx, L) for L in r["L"]]
    return sim, rec


def zeichne(sim, r, nr, pfad):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    st = sim.strecke
    fig, ax = plt.subplots(figsize=(6, 7.5))
    X, Y, psi = r["pose"]
    xa, ya = im_auto(r["pose"], st.x, st.y)
    sicht = (np.abs(xa) < 900) & (ya > -300) & (ya < 1700)
    ax.plot(np.where(sicht, xa, np.nan), np.where(sicht, ya, np.nan), color="0.85", lw=6, zorder=1)
    # eigener Ast: von der naechsten Stelle 1,6 m vorwaerts
    n0 = st.naechster(X, Y, idx_hint=r["idx"])
    ss = n0.s + np.arange(-300, 1700, 10.0)
    pts = np.array([st.punkt(s)[:2] for s in ss])
    ex, ey = im_auto(r["pose"], pts[:, 0], pts[:, 1])
    ax.plot(ex, ey, color="0.55", lw=2, zorder=2)
    for sgn in (-1, 1):
        ax.plot(ex + sgn * 0, ey, color="0.55", lw=0)
    if r["punkte"]:
        p = np.array(r["punkte"])
        paar = p[:, 2] >= 0.99
        ax.scatter(p[paar, 0], p[paar, 1], s=8, color="tab:blue", zorder=4, label="Mitte aus Paar")
        ax.scatter(p[~paar, 0], p[~paar, 1], s=8, color="tab:green", zorder=4, label="Mitte aus einer Kante")
    if r["kette"]:
        k = np.array(r["kette"])
        ax.plot(k[:, 0], k[:, 1], color="tab:orange", lw=1, zorder=5)
        sc = ax.scatter(k[:, 0], k[:, 1], c=np.minimum(k[:, 2], 6), cmap="Oranges", vmin=0, vmax=6, s=14,
                        edgecolors="tab:orange", linewidths=0.5, zorder=6)
    for z in r["ziel"]:
        if z:
            ax.plot(z[0], z[1], "x", color="red", ms=10, mew=2, zorder=8)
    for z in r["wahr_ziel"]:
        if z:
            ax.plot(z[0], z[1], "+", color="black", ms=12, mew=1.5, zorder=7)
    for L in r["L"]:
        t = np.linspace(0, 2 * np.pi, 200)
        ax.plot(L * np.cos(t), L * np.sin(t), color="0.9", lw=0.5, zorder=0)
    ax.plot([0], [0], "s", color="k")
    ax.set_xlim(-900, 900)
    ax.set_ylim(-300, 1700)
    ax.set_aspect("equal")
    ax.set_title("Bild %d  2.0 %s %s | 1.0 %s %s | aus %d blind %.0f/%d" % (
        nr, "ok" if r["g2"] else "UNG", r["w2"], "ok" if r["g1"] else "UNG", r["w1"], r["aus"], r["blind"][0],
        r["blind"][1]), fontsize=7)
    ax.legend(loc="upper left", fontsize=6)
    fig.tight_layout()
    fig.savefig(pfad, dpi=90)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strecke", default="acht")
    ap.add_argument("--gas", type=float, default=0.35)
    ap.add_argument("--bilder", default="200-230")
    ap.add_argument("--schritt", type=int, default=2)
    ap.add_argument("--aus", default="/tmp/kette")
    a = ap.parse_args()
    von, bis = (int(x) for x in a.bilder.split("-"))
    sim, rec = lauf_mit_aufzeichnung(a.strecke, a.gas, bis)
    os.makedirs(a.aus, exist_ok=True)
    for i in range(von, min(bis + 1, len(rec)), a.schritt):
        zeichne(sim, rec[i], i, os.path.join(a.aus, "%s_%04d.png" % (a.strecke, i)))
    print("Bilder in", a.aus)
    import pickle
    with open(os.path.join(a.aus, "%s_rec.pkl" % a.strecke), "wb") as f:
        pickle.dump(rec, f)


if __name__ == "__main__":
    main()
