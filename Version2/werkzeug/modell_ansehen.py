"""Spurmodell in der Simulation ansehen: Modellkurve, Kanten (angenommen / abgelehnt) und wahre Spur, von oben.

Aufruf: python modell_ansehen.py --strecke acht --bilder 200-230 [--schritt 3] [--aus /tmp/modell]
Je Bild eine PNG-Datei: Hinterachse = (0, 0), x quer (+ rechts), y nach vorn, mm.
  grau dick   Strecke (alle Aeste), grau duenn: eigener Ast (Mittellinie)
  orange      Spurmitte laut Modell, gestrichelt: +-255 mm (wo die Kanten liegen sollten)
  Punkte      Kanten: blau = links angenommen, gruen = rechts angenommen, rot = abgelehnt, grau = ausserhalb,
              lila Kreis = ohne Verbindung zum Auto (hinter einer Luecke)
  Kreuze      Zielpunkte nah/mitte/fern: rot = Modell, schwarz = Wahrheit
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
import schatten_sim as S  # noqa: E402
from aufnahme import lade_modul  # noqa: E402


def im_auto(pose, xs, ys):
    X, Y, psi = pose
    dx, dy = np.asarray(xs) - X, np.asarray(ys) - Y
    return dx * math.sin(psi) - dy * math.cos(psi), dx * math.cos(psi) + dy * math.sin(psi)


def aufzeichnen(strecke, gas, bis_bild, programm=S.PROGRAMM_2):
    from nxpsim.batch import LICHT_VORLAGEN
    from nxpsim.simulation import SimEinstellungen, Simulation
    e = SimEinstellungen(strecke=strecke, gas=gas, dauer_s=bis_bild / 30.0 + 1.0, seed=1)
    e.licht = copy.deepcopy(LICHT_VORLAGEN["normal"])
    e.kamera_kalibrierung = S.KAMERA_JSON
    e.kamera_wie_auto = True
    sim = Simulation(e)
    P = lade_modul(programm, "programm_ansehen")
    z2 = P.neuer_zustand()
    z2["g2"].merken = True
    out2 = array("H", [0] * (3 * P.MAX_ZEILEN))
    st2 = [sim.algo.par["X_MITTE"]]
    alt_bild = sim.algo.bild
    rec = []
    zuletzt = {"pose": None}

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
        kurve = (list(G.kurve[0]), list(G.kurve[1])) if G.kurve else None
        roh = z2.get("kanten_zuletzt", [])
        if hasattr(roh, "liste"):            # Arrays (SM.Kanten) -> Tupel
            roh = roh.liste()
        rec.append(dict(pose=pose, kurve=kurve, kanten=list(G.letzte_kanten), roh=roh, gezielt=z2.get("gezielt"), g2=bool(g), w2=list(w),
                        w1=list(erg1["werte"]), g1=erg1["gueltig"], ziel=[G.zielpunkt(L) for L in d], L=d,
                        groessen=G.groessen(), kreuzung=erg1.get("kreuzung"),
                        knoten=list(G.q[2:2 + P.SM.N_KNOTEN]) if G.q else None, u=G.u))
        if len(rec) > bis_bild:
            raise StopIteration
        return erg1

    sim.algo.bild = bild
    try:
        sim.lauf()
    except StopIteration:
        pass
    idx = None
    for r in rec:
        idx = sim.strecke.naechster(r["pose"][0], r["pose"][1], idx_hint=idx).idx
        r["idx"] = idx
        r["wahr_ziel"] = [S.wahrer_zielpunkt(sim.strecke, r["pose"], idx, L) for L in r["L"]]
    return sim, rec


def zeichne(sim, r, nr, pfad):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    st = sim.strecke
    fig, ax = plt.subplots(figsize=(6, 7.5))
    X, Y, psi = r["pose"]
    xa, ya = im_auto(r["pose"], st.x, st.y)
    sicht = (np.abs(xa) < 1000) & (ya > -400) & (ya < 1800)
    ax.plot(np.where(sicht, xa, np.nan), np.where(sicht, ya, np.nan), color="0.85", lw=8, zorder=1)
    n0 = st.naechster(X, Y, idx_hint=r["idx"])
    ss = n0.s + np.arange(-300, 1800, 10.0)
    pts = np.array([st.punkt(s)[:2] for s in ss])
    ex, ey = im_auto(r["pose"], pts[:, 0], pts[:, 1])
    ax.plot(ex, ey, color="0.5", lw=1.2, zorder=2)
    if r["kurve"]:
        kx, ky = np.array(r["kurve"][0]), np.array(r["kurve"][1])
        ax.plot(kx, ky, color="tab:orange", lw=1.8, zorder=5)
        tx, ty = np.gradient(kx), np.gradient(ky)
        nn = np.hypot(tx, ty)
        nx, ny = ty / nn, -tx / nn
        for sg in (-1, 1):
            ax.plot(kx + sg * 255 * nx, ky + sg * 255 * ny, color="tab:orange", lw=0.8, ls="--", zorder=5)
    farben = {9: "red", 0: "0.6", -1: "tab:blue", 1: "tab:green"}
    for (x, y, e, rr) in r["kanten"]:
        ax.plot(x, y, ".", color=farben.get(e, "k"), ms=4, zorder=6)
    for (x, y, sd, vb, *_rest) in r.get("roh", []):
        if not vb:
            ax.plot(x, y, "o", mfc="none", mec="purple", ms=5, mew=0.6, zorder=7)
    for z in r["ziel"]:
        if z:
            ax.plot(z[0], z[1], "x", color="red", ms=10, mew=2, zorder=8)
    for z in r["wahr_ziel"]:
        if z:
            ax.plot(z[0], z[1], "+", color="black", ms=12, mew=1.5, zorder=7)
    for L in r["L"]:
        t = np.linspace(0, np.pi, 100)
        ax.plot(L * np.cos(t), L * np.sin(t), color="0.9", lw=0.5, zorder=0)
    ax.plot([0], [0], "s", color="k")
    ax.set_xlim(-1000, 1000)
    ax.set_ylim(-400, 1800)
    ax.set_aspect("equal")
    gr = r["groessen"] or {}
    ax.set_title(("Bild %d  2.0 %s %s | 1.0 %s %s\n" + ("gezielt " if r.get("gezielt") else "Scanner ") + "d %.0f mm, th %.1f Grad, R %.0f mm, ok %s aus %s, rms %.1f") % (
        nr, "ok" if r["g2"] else "UNG", r["w2"], "ok" if r["g1"] else "UNG", r["w1"], gr.get("d_mm", 0),
        gr.get("th_grad", 0), gr.get("radius_mm", 0), gr.get("angenommen"), gr.get("abgelehnt"), gr.get("rms_mm", 0)),
        fontsize=7)
    fig.tight_layout()
    fig.savefig(pfad, dpi=80)
    plt.close(fig)


def collage(pfade, ziel, spalten=3):
    import cv2
    ims = [cv2.imread(p) for p in pfade]
    h = min(i.shape[0] for i in ims)
    w = min(i.shape[1] for i in ims)
    ims = [i[:h, :w] for i in ims]
    while len(ims) % spalten:
        ims.append(np.full_like(ims[0], 255))
    reihen = [np.hstack(ims[i:i + spalten]) for i in range(0, len(ims), spalten)]
    cv2.imwrite(ziel, np.vstack(reihen))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strecke", default="acht")
    ap.add_argument("--gas", type=float, default=0.35)
    ap.add_argument("--bilder", default="200-230")
    ap.add_argument("--schritt", type=int, default=3)
    ap.add_argument("--aus", default="/tmp/modell")
    a = ap.parse_args()
    von, bis = (int(x) for x in a.bilder.split("-"))
    sim, rec = aufzeichnen(a.strecke, a.gas, bis)
    os.makedirs(a.aus, exist_ok=True)
    pfade = []
    for i in range(von, min(bis + 1, len(rec)), a.schritt):
        p = os.path.join(a.aus, "%s_%04d.png" % (a.strecke, i))
        zeichne(sim, rec[i], i, p)
        pfade.append(p)
    collage(pfade[:6], os.path.join(a.aus, "%s_collage_%d.png" % (a.strecke, von)))
    with open(os.path.join(a.aus, "%s_rec.pkl" % a.strecke), "wb") as f:
        pickle.dump(rec, f)
    print("Bilder in", a.aus)


if __name__ == "__main__":
    main()
