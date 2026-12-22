"""Pruefstand 3.0: das Kamera-Programm am PC nachrechnen, mit denselben Dateien wie auf der Kamera.

Zwei Teile:
  1. Aufnahmen vom Auto (Ordner auto_..., wie sie die Kamera auf die SD-Karte schreibt): jedes Bild mit
     Kamera/spur.py auswerten, mit Gas- und Servo-Puls aus dem $S-Status fuers Gedaechtnis. Ergebnis je Aufnahme:
     ungueltige Bilder mit Grund, Anteil aus dem Gedaechtnis, Not-Halte, laengste Luecke, Spruenge von
     nah/mitte/fern, dazu dieselben Zahlen der Version, die damals gefahren ist (Werte in bilder.csv).
  2. Simulation mit bekannter Wahrheit (--sim): Fahrten ueber die Acht und die Beispielstrecke mit Pendeln um
     die Mitte. Gemessen wird, wie weit die Zielpunkte neben der echten Spurmitte liegen.

Vorher/nachher vergleichen (CLAUDE.md): einmal vor der Aenderung mit --json vorher.json, danach mit
--vergleich vorher.json.

Aufruf (aus dem Repo-Ordner):
    python PC/Pruefstand/pruefe.py                       alle Aufnahmen im Ordner ..\\Fahrten neben dem Repo
    python PC/Pruefstand/pruefe.py auto_012 auto_1812_004
    python PC/Pruefstand/pruefe.py --fahrten D:\\Aufnahmen --sim --json nachher.json --vergleich vorher.json
    python PC/Pruefstand/pruefe.py --nur-sim
Braucht numpy und opencv (wie die Simulation, PC/Simulation/requirements.txt).
"""
import argparse
import csv
import glob
import json
import math
import os
import sys
import time

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
KAMERA = os.path.join(REPO, "Kamera")
SIM = os.path.join(REPO, "PC", "Simulation")
for _p in (KAMERA, SIM):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import einstellungen as E  # noqa: E402  (Kamera/einstellungen.py)

E.MELDEN = False          # keine Startmeldungen der Kamera-Dateien
import boden  # noqa: E402
import bogen  # noqa: E402
import spur  # noqa: E402

W, H = 320, 240
SPRUNG = (300, 600)        # Promille: so grosse Aenderung von einem Bild zum naechsten zaehlt als Sprung


# --------------------------------------------------------------------------------------------- Aufnahmen
def fahrten_ordner(arg):
    if arg:
        return arg
    from nxpsim.pfade import FAHRTEN
    return FAHRTEN


class Aufnahme:
    """Bilder und bilder.csv einer Aufnahme. Bilder als JPG (t000/b00000.jpg ...) oder bilder.u8 (Simulation)."""

    def __init__(self, ordner):
        import cv2
        self.cv2 = cv2
        self.ordner = ordner
        self.name = os.path.basename(os.path.normpath(ordner))
        self.dateien = sorted(glob.glob(os.path.join(ordner, "t*", "b*.jpg"))) or \
            sorted(glob.glob(os.path.join(ordner, "b*.jpg")))
        self.u8 = None
        u8 = os.path.join(ordner, "bilder.u8")
        if not self.dateien and os.path.exists(u8):
            n = os.path.getsize(u8) // (W * H)
            self.u8 = np.memmap(u8, dtype=np.uint8, mode="r", shape=(n, H, W))
        n_bilder = len(self.dateien) if self.u8 is None else len(self.u8)
        zeilen = []
        pfad = os.path.join(ordner, "bilder.csv")
        if os.path.exists(pfad):
            with open(pfad, encoding="utf-8", errors="replace") as f:
                zeilen = list(csv.DictReader(f))
        self.n = min(n_bilder, len(zeilen)) if zeilen else n_bilder
        self.t_ms = np.zeros(self.n)
        self.servo = np.zeros(self.n, int)
        self.esc = np.zeros(self.n, int)
        self.alt_gueltig = np.zeros(self.n, bool)
        self.alt_werte = np.zeros((self.n, 3), int)
        # Einstellungen der Kamera bei der Aufnahme, die das Ergebnis aendern: Lenkmitte (LV), Kurven innen fahren
        self.lv, self.innen = 0.0, (0.0, 0.0)
        meta = os.path.join(ordner, "meta.json")
        if os.path.exists(meta):
            with open(meta, encoding="utf-8", errors="replace") as f:
                m = json.load(f)
            self.lv = float((m.get("werte") or {}).get("LV", 0))
            k = m.get("kamera_werte") or {}
            self.innen = (float(k.get("INNEN_L", 0)), float(k.get("INNEN_R", 0)))
        self.mit_alt = bool(zeilen) and "nah" in zeilen[0]
        for i, r in enumerate(zeilen[:self.n]):
            self.t_ms[i] = float(r.get("t_ms") or 0)
            teile = (r.get("k64_status") or "").split("*")[0].split(",")
            if len(teile) >= 9 and teile[0] == "$S":
                try:
                    self.servo[i], self.esc[i] = int(teile[6]), int(teile[7])
                except ValueError:
                    pass
            if self.mit_alt:
                try:
                    self.alt_gueltig[i] = int(r.get("gueltig") or 0) == 1
                    self.alt_werte[i] = (int(r["nah"]), int(r["mitte"]), int(r["fern"]))
                except (ValueError, KeyError):
                    pass

    def bild(self, i):
        if self.u8 is not None:
            return np.ascontiguousarray(self.u8[i])
        return self.cv2.imread(self.dateien[i], self.cv2.IMREAD_GRAYSCALE)


def spruenge(werte, gueltig):
    """Anzahl Spruenge > SPRUNG[0] / SPRUNG[1] Promille in mitte zwischen zwei gueltigen Bildern hintereinander."""
    d = np.abs(np.diff(werte[:, 1]))
    beide = gueltig[1:] & gueltig[:-1]
    return [int(((d > s) & beide).sum()) for s in SPRUNG]


def laengste_luecke(gueltig, t_ms):
    """Laengste Folge ungueltiger Bilder: (Bilder, ms)."""
    best = (0, 0.0)
    start = None
    for i, g in enumerate(list(gueltig) + [True]):
        if not g and start is None:
            start = i
        elif g and start is not None:
            n = i - start
            ms = float(t_ms[min(i, len(t_ms) - 1)] - t_ms[start]) if len(t_ms) else 0.0
            if n > best[0]:
                best = (n, ms)
            start = None
    return best


def pruefe_aufnahme(ordner, gedaechtnis=True):
    a = Aufnahme(ordner)
    s = spur.Spur(gedaechtnis=gedaechtnis)
    s.versatz_us, (s.innen_l, s.innen_r) = a.lv, a.innen
    n = a.n
    gueltig = np.zeros(n, bool)
    ged = np.zeros(n, bool)
    grund = np.zeros(n, int)
    werte = np.zeros((n, 3), int)
    t0 = time.perf_counter()
    for i in range(n):
        img = a.bild(i)
        if img is None or img.shape != (H, W):
            n = i
            break
        dt = float(a.t_ms[i] - a.t_ms[i - 1]) if i else 0.0
        e = s.bild(bytearray(img.tobytes()), dt, int(a.servo[i]), int(a.esc[i]))
        gueltig[i], ged[i], grund[i] = e.gueltig, e.gedaechtnis, e.grund
        werte[i] = e.werte
    ms = (time.perf_counter() - t0) * 1000.0 / max(1, n)
    gueltig, ged, grund, werte = gueltig[:n], ged[:n], grund[:n], werte[:n]
    erg = {
        "bilder": n,
        "ungueltig_prozent": round(100.0 * (1 - gueltig.mean()), 2) if n else 0.0,
        "gruende": {bogen.GRUENDE[k]: int((grund[~gueltig] == k).sum()) for k in sorted(set(grund[~gueltig].tolist()))},
        "gedaechtnis_prozent": round(100.0 * ged.mean(), 2) if n else 0.0,
        "not_halte": int(((grund == 5) & np.r_[True, grund[:-1] != 5]).sum()) if n else 0,
        "laengste_luecke": laengste_luecke(gueltig, a.t_ms[:n]),
        "spruenge": spruenge(werte, gueltig) if n > 1 else [0, 0],
        "ms_pro_bild_pc": round(ms, 2),
    }
    if a.mit_alt and n:
        ag, aw = a.alt_gueltig[:n], a.alt_werte[:n]
        erg["damals"] = {"ungueltig_prozent": round(100.0 * (1 - ag.mean()), 2),
                         "laengste_luecke": laengste_luecke(ag, a.t_ms[:n]),
                         "spruenge": spruenge(aw, ag)}
    return erg


# --------------------------------------------------------------------------------------------- Simulation
def _sim_teile():
    from nxpsim.kamera_modell import KameraModell
    from nxpsim.render import KameraRenderer, Licht
    from nxpsim.strecke import Strecke
    km = KameraModell.aus_kalibrierung(os.path.join(REPO, "PC", "Kalibrierung", "kamera_auto.json"))
    return km, KameraRenderer, Licht, Strecke


def kamera_pose(pose, grad=None):
    """Lage des Autos (Hinterachse, Fahrtrichtung) -> Lage fuer den Renderer. Der Renderer denkt sich die Kamera genau
    in Fahrtrichtung; am Auto schaut sie grad Grad nach links (Standard: so viel, wie das Kamera-Programm herausrechnet,
    KAMERA_SCHRAEG_GRAD). Gedreht wird um den Punkt unter der Kamera."""
    X, Y, p = pose
    g = math.radians(getattr(E, "KAMERA_SCHRAEG_GRAD", 0.0) if grad is None else grad)
    vorn = boden._CY
    return (X + vorn * (math.cos(p) - math.cos(p + g)), Y + vorn * (math.sin(p) - math.sin(p + g)), p + g)


def _ins_auto(pose, X, Y):
    x0, y0, p = pose
    dx, dy = X - x0, Y - y0
    return dx * math.sin(p) - dy * math.cos(p), dx * math.cos(p) + dy * math.sin(p)


def wahre_ziele(st, s0, pose, Ls):
    """Punkte der echten Mittellinie im Abstand L von der Hinterachse (erster Schnitt vor dem Auto)."""
    ziele = {}
    s = s0 - 300.0
    prev = None
    while s < s0 + 2500.0 and len(ziele) < len(Ls):
        X, Y, _ = st.punkt(s)
        x, y = _ins_auto(pose, X, Y)
        r = math.hypot(x, y)
        if prev is not None and y > 0:
            for L in Ls:
                if L not in ziele and prev[2] < L <= r:
                    f = (L - prev[2]) / (r - prev[2])
                    ziele[L] = (prev[0] + f * (x - prev[0]), prev[1] + f * (y - prev[1]))
        prev = (x, y, r)
        s += 5.0
    return [ziele.get(L) for L in Ls]


def _servo_fuer(kappa):
    """Umkehrung von LENK_TABELLE: Kruemmung (1/m, + rechts) -> Servo-Puls."""
    T = E.LENK_TABELLE
    if kappa >= T[0][1]:
        return T[0][0]
    for k in range(1, len(T)):
        (a, ka), (b, kb) = T[k - 1], T[k]
        if kb <= kappa <= ka:
            return a if ka == kb else a + (b - a) * (ka - kappa) / (ka - kb)
    return T[-1][0]


def _gas_fuer(v):
    """Umkehrung von TEMPO_TABELLE: Tempo (mm/s) -> Gas-Puls."""
    T = E.TEMPO_TABELLE
    for k in range(1, len(T)):
        (a, va), (b, vb) = T[k - 1], T[k]
        if va <= v <= vb and vb > va:
            return a + (b - a) * (v - va) / (vb - va)
    (a, va), (b, vb) = T[-2], T[-1]
    return b + (v - vb) * (b - a) / (vb - va)


def sim_fahrt(name, v=400.0, dt=21.3, amp=60.0, wl=2500.0, seed=3):
    """Faehrt die Mittellinie mit seitlichem Pendeln (amp mm, Wellenlaenge wl) ab, 47 Bilder/s."""
    km, KameraRenderer, Licht, Strecke = _sim_teile()
    st = Strecke.vorlage(name)
    rd = KameraRenderer(km, st.welt(seed=seed), Licht())
    s_ = spur.Spur(gedaechtnis=True)
    s0 = getattr(st, "start_s_mm", 0.0) or 0.0
    schritt = v * dt / 1000.0
    n = int(st.laenge / schritt)

    def pose(i):
        s = s0 + i * schritt
        X, Y, p = st.punkt(s)
        e = amp * math.sin(2 * math.pi * s / wl)
        de = amp * 2 * math.pi / wl * math.cos(2 * math.pi * s / wl)
        return (X + e * math.sin(p), Y - e * math.cos(p), p - math.atan(de)), s

    fehler = [[], [], []]
    ung, ged = 0, 0
    gruende = {}
    p_alt, _ = pose(0)
    for i in range(1, n + 1):
        p_neu, s = pose(i)
        weg = math.hypot(p_neu[0] - p_alt[0], p_neu[1] - p_alt[1])
        dp = (p_neu[2] - p_alt[2] + math.pi) % (2 * math.pi) - math.pi
        kappa = -dp / weg * 1000.0 if weg > 0 else 0.0
        img = rd.render(kamera_pose(p_neu))
        e = s_.bild(bytearray(img.tobytes()), dt, int(round(_servo_fuer(kappa))), int(round(_gas_fuer(v))))
        p_alt = p_neu
        if not e.gueltig:
            ung += 1
            g = bogen.GRUENDE[e.grund]
            gruende[g] = gruende.get(g, 0) + 1
            continue
        ged += e.gedaechtnis
        wahr = wahre_ziele(st, s, p_neu, E.ZIEL_MM)
        for j in range(3):
            if wahr[j] is not None and e.ziele[j] is not None:
                fehler[j].append(abs(e.ziele[j][0] - wahr[j][0]))
    erg = {"bilder": n, "ungueltig_prozent": round(100.0 * ung / n, 2), "gruende": gruende,
           "gedaechtnis_prozent": round(100.0 * ged / n, 2), "fehler_mm": {}}
    for j, L in enumerate(E.ZIEL_MM):
        f = np.array(fehler[j])
        if len(f):
            erg["fehler_mm"]["%d" % L] = [round(float(np.median(f)), 1), round(float(np.percentile(f, 90)), 1),
                                          round(float(f.max()), 1)]
    return erg


# --------------------------------------------------------------------------------------------- Ausgabe
def zeile_aufnahme(name, r, alt=None):
    t = "%-15s %5d Bilder | ungueltig %5.1f %% | Ged. %4.1f %% | Not-Halt %2d | Luecke %3d B. | Spruenge %3d/%2d" % (
        name, r["bilder"], r["ungueltig_prozent"], r["gedaechtnis_prozent"], r["not_halte"],
        r["laengste_luecke"][0], r["spruenge"][0], r["spruenge"][1])
    if "damals" in r:
        d = r["damals"]
        t += " || damals: ungueltig %5.1f %%, Spruenge %3d/%2d" % (d["ungueltig_prozent"], d["spruenge"][0],
                                                                  d["spruenge"][1])
    if alt is not None:
        t += " || vorher: ungueltig %5.1f %%, Spruenge %3d/%2d" % (alt["ungueltig_prozent"], alt["spruenge"][0],
                                                                  alt["spruenge"][1])
    return t


def zeile_sim(name, r, alt=None):
    t = "%-10s %5d Bilder | ungueltig %5.1f %% | Ged. %4.1f %% | Fehler mm (Median/90 %%/max):" % (
        name, r["bilder"], r["ungueltig_prozent"], r["gedaechtnis_prozent"])
    for L, f in r["fehler_mm"].items():
        t += " %s: %.0f/%.0f/%.0f" % (L, f[0], f[1], f[2])
    if alt is not None:
        t += " || vorher: ungueltig %5.1f %%" % alt["ungueltig_prozent"]
        for L, f in alt.get("fehler_mm", {}).items():
            t += " %s: %.0f/%.0f/%.0f" % (L, f[0], f[1], f[2])
    return t


def main():
    ap = argparse.ArgumentParser(description="Pruefstand 3.0: Kamera-Programm am PC nachrechnen")
    ap.add_argument("namen", nargs="*", help="nur diese Aufnahmen (Ordnernamen)")
    ap.add_argument("--fahrten", help="Ordner mit den Aufnahmen (Standard: ..\\Fahrten neben dem Repo)")
    ap.add_argument("--sim", action="store_true", help="dazu Simulationsfahrten mit Wahrheit")
    ap.add_argument("--nur-sim", action="store_true", help="nur die Simulationsfahrten")
    ap.add_argument("--ohne-gedaechtnis", action="store_true", help="jedes Bild fuer sich (zum Vergleich)")
    ap.add_argument("--json", help="Ergebnis in diese Datei schreiben")
    ap.add_argument("--vergleich", help="frueheres Ergebnis (--json) daneben zeigen")
    a = ap.parse_args()
    alt = None
    if a.vergleich:
        with open(a.vergleich, encoding="utf-8") as f:
            alt = json.load(f)
    erg = {"aufnahmen": {}, "simulation": {}, "einstellungen": {
        k: getattr(E, k) for k in dir(E) if k.isupper() and isinstance(getattr(E, k), (int, float, str, tuple))}}
    t0 = time.time()
    if not a.nur_sim:
        basis = fahrten_ordner(a.fahrten)
        namen = a.namen or sorted(n for n in os.listdir(basis) if n.startswith("auto_") and
                                  os.path.isdir(os.path.join(basis, n)))
        print("Aufnahmen in %s (%s Gedaechtnis):" % (basis, "ohne" if a.ohne_gedaechtnis else "mit"))
        for name in namen:
            r = pruefe_aufnahme(os.path.join(basis, name), gedaechtnis=not a.ohne_gedaechtnis)
            erg["aufnahmen"][name] = r
            print(zeile_aufnahme(name, r, (alt or {}).get("aufnahmen", {}).get(name)), flush=True)
            if r["gruende"]:
                print("%17s Gruende: %s" % ("", ", ".join("%s %d" % kv for kv in r["gruende"].items())))
    if a.sim or a.nur_sim:
        print("Simulation (Wahrheit bekannt, 0,4 m/s, 47 Bilder/s, Pendeln +-60 mm):")
        for name in ("acht", "beispiel"):
            r = sim_fahrt(name)
            erg["simulation"][name] = r
            print(zeile_sim(name, r, (alt or {}).get("simulation", {}).get(name)), flush=True)
            if r["gruende"]:
                print("%12s Gruende: %s" % ("", ", ".join("%s %d" % kv for kv in r["gruende"].items())))
    print("Zeit: %.0f s" % (time.time() - t0))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(erg, f, indent=1, ensure_ascii=False)
        print("Ergebnis:", a.json)


if __name__ == "__main__":
    main()
