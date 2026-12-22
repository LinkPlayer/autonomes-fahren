"""Wo stand das Auto? Eine Aufnahme auf den Plan der Strecke legen und daraus das Auto vermessen (22.12.2026).

Die Strecke zu Hause ist genau bekannt (Dylans Masse: Spurmitte in den Schleifen 45 cm Radius, Kreuzung 90 Grad, 51 cm
zwischen den Innenkanten). Legt man die Kanten eines Bildes auf diesen Plan, bis sie passen, kennt man die Lage des
Autos auf ein paar Millimeter genau. Fuer jedes Bild:
    s       Weg auf der Spurmitte (mm), laeuft ueber alle Runden weiter
    d       Hinterachse neben der Spurmitte (mm, + = links)
    winkel  Laengsachse (wie die Kamera schaut) gegen die Spurmitte (rad, + = links)
Daraus: Runden, echtes Tempo, Lage je Stelle der Runde, Lenkkurve (Servo-Puls -> Kruemmung), Schraege der Kamera,
Schraeglauf in Kurven und die Verzoegerung.

Vor der Kreuzung ist die Lage eindeutig, weil die Kamera ihre Ecken sieht. Mitten in einer Schleife sieht sie nur einen
gleichmaessigen Bogen: d und winkel stimmen auch dort, s kommt aus der Zeit zwischen zwei Kreuzungen.

Aufruf (aus dem Repo-Ordner, eine oder mehrere Aufnahmen auf der Acht zu Hause):
    python PC/Pruefstand/streckenplan.py ORDNER [ORDNER ...] [--tabelle] [--json DATEI]
Braucht numpy, scipy und opencv. Dauert etwa so lange wie die Fahrt selbst.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import pruefe  # noqa: E402  (stellt auch die Pfade zu Kamera/ und PC/Simulation ein)

import boden  # noqa: E402
import einstellungen as E  # noqa: E402

import cv2  # noqa: E402

RADIUS_MM = 450.0      # Spurmitte in den Schleifen der Acht zu Hause (Dylan 20.12.: aussen 73 cm, Spur 55 cm)
TEILE = 24             # Abschnitte je Runde in der Tabelle


def _winkel(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class Plan:
    """Acht mit 90-Grad-Kreuzung bei (0, 0), Masse in mm. Beginn: Kreuzungsmitte nach Osten, erst die Schleife links
    herum, dann (von Norden durch die Kreuzung) die Schleife rechts herum. Vorzeichen: Winkel und d + = links."""

    def __init__(self, r=RADIUS_MM, halb=None, raster=5.0):
        self.r, self.halb = r, E.HALB_MM if halb is None else halb
        ds = 2.0
        n, nb = int(r / ds), int(1.5 * math.pi * r / ds)
        P = [(k * ds, 0.0, 0.0) for k in range(n)]
        P += [(r + r * math.sin(h), r - r * math.cos(h), h) for h in np.linspace(0, 1.5 * math.pi, nb, endpoint=False)]
        P += [(0.0, r - k * ds, 1.5 * math.pi) for k in range(2 * n)]
        P += [(-r + r * math.cos(b), -r + r * math.sin(b), b - math.pi / 2)
              for b in np.linspace(0, -1.5 * math.pi, nb, endpoint=False)]
        P += [(-r + k * ds, 0.0, 0.0) for k in range(n)]
        self.P = np.array(P)
        d = np.hypot(*np.diff(np.vstack([self.P[:, :2], self.P[:1, :2]]), axis=0).T)
        self.s = np.r_[0, np.cumsum(d)[:-1]]
        self.laenge = float(d.sum())
        self.ende = {"L": 2 * r + 1.5 * math.pi * r, "R": self.laenge}   # Kreuzungsmitte am Ende der Schleife
        # Karte: Abstand zum Rand der weissen Spur (innen < 0) und seine Ableitungen
        self.g, self.m = raster, 2 * r + self.halb + 400
        k = int(2 * self.m / raster)
        img = np.full((k, k), 255, np.uint8)
        q = np.round((self.P[:, :2] + self.m) / raster - 0.5).astype(int)
        img[q[:, 1], q[:, 0]] = 0
        D = cv2.distanceTransform(img, cv2.DIST_L2, cv2.DIST_MASK_PRECISE) * raster - self.halb
        D = cv2.GaussianBlur(D, (0, 0), 1.0)
        Gy, Gx = np.gradient(D, raster)
        self.karten = [(D.astype(np.float32), 999.0), (Gx.astype(np.float32), 0.0), (Gy.astype(np.float32), 0.0)]

    def werte(self, X, Y):
        mx = ((X + self.m) / self.g - 0.5).astype(np.float32).reshape(1, -1)
        my = ((Y + self.m) / self.g - 0.5).astype(np.float32).reshape(1, -1)
        return [cv2.remap(K, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=v)[0]
                for K, v in self.karten]

    def index(self, s):
        return int(np.searchsorted(self.s, s % self.laenge)) % len(self.P)

    def pose(self, s, d=0.0):
        X, Y, h = self.P[self.index(s)]
        return X - d * math.sin(h), Y + d * math.cos(h), h

    def auf_spur(self, pose, s_um, breite=700.0):
        """Pose -> (s, d, winkel), gesucht nur bis breite mm um s_um (an der Kreuzung liegen zwei Spuren)."""
        ab = np.abs((self.s - s_um + self.laenge / 2) % self.laenge - self.laenge / 2)
        k = np.where(ab < breite)[0]
        dx, dy = pose[0] - self.P[k, 0], pose[1] - self.P[k, 1]
        i = k[np.argmin(dx * dx + dy * dy)]
        X, Y, h = self.P[i]
        return self.s[i], -(pose[0] - X) * math.sin(h) + (pose[1] - Y) * math.cos(h), _winkel(pose[2] - h)


_FX = _FY = None


def _bodenkarte():
    global _FX, _FY
    if _FX is None:
        fx, fy = np.full((240, 320), np.nan, np.float32), np.full((240, 320), np.nan, np.float32)
        for v in range(240):
            for u in range(320):
                p = boden.boden(u, v)
                if p:
                    fx[v, u], fy[v, u] = p
        _FX, _FY = fx, fy
    return _FX, _FY


def kanten_punkte(img, ymax=1200.0):
    """Kantenpunkte eines Graubilds auf dem Boden: (x, y, Richtung zur hellen Seite). Eigenes Auto ausgeblendet."""
    FX, FY = _bodenkarte()
    b = cv2.GaussianBlur(img, (5, 5), 1.1)
    gx, gy = cv2.Sobel(b, cv2.CV_32F, 1, 0), cv2.Sobel(b, cv2.CV_32F, 0, 1)
    mag = np.hypot(gx, gy)
    c = cv2.Canny(gx.astype(np.int16), gy.astype(np.int16), 110, 220, L2gradient=True) > 0
    c[:12] = c[-3:] = False
    c[:, :3] = c[:, -3:] = False
    c[E.AUTO_OBEN - 4:, E.AUTO_L - 5:E.AUTO_R + 6] = False
    v, u = np.nonzero(c)
    nx, ny = gx[v, u] / mag[v, u], gy[v, u] / mag[v, u]

    def daneben(k):
        return np.clip(np.round(v + k * ny).astype(int), 0, 239), np.clip(np.round(u + k * nx).astype(int), 0, 319)
    hell = b[daneben(4)]                    # die helle Seite muss wirklich weiss sein (Strecke)
    x, y = FX[v, u], FY[v, u]
    x2, y2 = FX[daneben(3)], FY[daneben(3)]
    dx, dy = x2 - x, y2 - y
    n = np.hypot(dx, dy) + 1e-6
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(x) & np.isfinite(x2) & (y < ymax) & (np.abs(x) < 1300) & (hell > 120) & (n > 0.5)
    return np.stack([x[ok], y[ok], dx[ok] / n[ok], dy[ok] / n[ok]], 1)


def anpassen(plan, Q, pose, prior=None, runden=10, grenzen=(120.0, 30.0), hoechstens=700):
    """Pose (X, Y, Winkel) so verschieben, dass die Kantenpunkte auf den Raendern der Spur liegen (Gauss-Newton, ferne
    Punkte zaehlen weniger, Ausreisser fallen raus). prior: (Pose, Gewichte in Auto-Achsen vorwaerts/rechts/Winkel).
    -> (Pose, Punkte, Restabstand mm, Guete, wie eindeutig die Lage ist)"""
    if len(Q) > hoechstens:
        Q = Q[np.linspace(0, len(Q) - 1, hoechstens).astype(int)]
    x, y, hx, hy = Q.T
    wd = 1 / (1 + (np.hypot(x, y) / 900.0) ** 2)
    X, Y, p = pose
    punkte, rest, guete, H = 0, np.nan, 0.0, np.zeros((3, 3))
    for k in range(runden):
        g = grenzen[0] + (grenzen[1] - grenzen[0]) * min(1.0, k / (runden - 3.0))
        c, s = math.cos(p), math.sin(p)
        D, Gx, Gy = plan.werte(X + y * c + x * s, Y + y * s - x * c)
        zx, zy = hy * c + hx * s, hy * s - hx * c
        innen = -(zx * Gx + zy * Gy) / (np.hypot(Gx, Gy) + 1e-6)      # hell muss zur Spurmitte zeigen
        w = np.where((np.abs(D) < g) & (innen > 0.6), (1 - (D / g) ** 2) ** 2, 0.0) * wd
        J = np.stack([Gx, Gy, Gx * (-y * s + x * c) + Gy * (y * c + x * s)], 1)
        H = (J * w[:, None]).T @ J / 64.0
        b = -(J * w[:, None]).T @ D / 64.0
        A = H
        if prior is not None:
            P0, W = prior
            R = np.array([[c, s, 0], [s, -c, 0], [0, 0, 1.0]])
            Wg = R.T @ W @ R
            A = H + Wg
            b = b + Wg @ np.array([P0[0] - X, P0[1] - Y, _winkel(P0[2] - p)])
        try:
            d = np.linalg.solve(A + np.diag([1e-9, 1e-9, 1e-3]), b)
        except np.linalg.LinAlgError:
            break
        X, Y = X + float(np.clip(d[0], -60, 60)), Y + float(np.clip(d[1], -60, 60))
        p += float(np.clip(d[2], -0.15, 0.15))
        punkte, guete = int((w > 0).sum()), float(w.sum())
        rest = float(np.sqrt((w * D * D).sum() / max(guete, 1e-9)))
    S = np.diag([1, 1, 1 / 600.0])
    eindeutig = float(np.linalg.eigvalsh(S @ H @ S)[0] / max(guete, 1e-9) * 64.0)
    return (X, Y, p), punkte, rest, guete, eindeutig


def schleifen(servo, i, j):
    """Schleifen aus dem geglaetteten Servo-Puls: Liste [Seite, erstes Bild, letztes Bild]."""
    s = np.array(servo, float)
    s[s == 0] = np.nan
    ok = np.isfinite(s)
    if not ok.any():
        return []
    s = np.interp(np.arange(len(s)), np.where(ok)[0], s[ok])
    glatt = np.convolve(s, np.ones(15) / 15, "same")
    out, z = [], None
    for m in range(i, j + 1):
        n = "R" if glatt[m] < 1270 else "L" if glatt[m] > 1440 else None
        if n and n != z:
            out.append([n, m, m])
            z = n
        elif n:
            out[-1][2] = m
    return [o for o in out if o[2] - o[1] >= 8]


class Fahrt:
    """Eine Fahrt (zusammenhaengend "faehrt" im $S) auf dem Plan. Ergebnis in self.B: je Bild
    (Zeit s, s, d, winkel, Servo, Restabstand), s zaehlt ab dem Ende der ersten Schleife."""

    def __init__(self, a, plan, i, j):
        self.plan, self.i, self.j = plan, i, j
        self.t = a.t_ms / 1000.0
        self.servo = np.where(a.servo > 0, a.servo, np.nan).astype(float)
        self.sch = schleifen(a.servo, i, j)
        self.B = None
        self.fehler = None
        if len(self.sch) < 3:
            self.fehler = "weniger als 3 Schleifen"
            return
        self.Q = {q: kanten_punkte(a.bild(q)) for q in range(i, j + 1)}
        T, S = [], []
        halb = plan.laenge / 2
        for k in range(len(self.sch) - 1):
            z = self._anfahrt(k)
            if z is not None:
                T.append(z[:, 0])
                S.append(z[:, 1] + k * halb)
        if len(T) < 2:
            self.fehler = "Kreuzung zu selten sicher erkannt"
            return
        self._weg(T, S)
        self._bilder()

    def _anfahrt(self, k):
        """Bilder kurz vor der Kreuzung nach Schleife k: Weg s (0 = Kreuzungsmitte) je Bild, eindeutig bestimmt."""
        seite, von, bis = self.sch[k]
        m = (bis + self.sch[k + 1][1]) // 2
        s_ende = self.plan.ende[seite]
        Z = []
        for q in range(max(von, m - 34), min(self.j, m + 4)):
            Q = self.Q[q]
            if len(Q) < 40:
                continue
            best = None
            for s0 in np.arange(-1000, 60, 90.0):
                for d0 in (-40.0, 40.0):
                    e = anpassen(self.plan, Q, self.plan.pose(s_ende + s0, d0), runden=7, grenzen=(100.0, 45.0),
                                 hoechstens=160)
                    if best is None or e[3] > best[3]:
                        best = e
            po, n, rest, guete, ein = anpassen(self.plan, Q, best[0], runden=8, grenzen=(50.0, 30.0), hoechstens=500)
            s, d, w = self.plan.auf_spur(po, s_ende - 400.0)
            if n > 120 and rest < 9 and ein > 0.045 and -900 < s - s_ende < 30:
                Z.append((self.t[q], s - s_ende))
        Z = np.array(Z)
        if len(Z) < 6:
            return None
        p = np.polyfit(Z[:, 0], Z[:, 1], 2)
        return Z[np.abs(Z[:, 1] - np.polyval(p, Z[:, 0])) < 60]

    def _weg(self, T, S):
        """Glatter Weg s ueber der Zeit durch alle Anfahrten (kubische Kurve, dazwischen traegt die Glattheit)."""
        from scipy.interpolate import LSQUnivariateSpline
        kn = [x for t in T for x in (t[0] + 0.15, float(np.median(t)), t[-1] - 0.1)]
        T, ix = np.unique(np.concatenate(T), return_index=True)
        S = np.concatenate(S)[ix]
        kn = [x for x in sorted(kn) if T[0] + 0.2 < x < T[-1] - 0.2]
        self.spl = LSQUnivariateSpline(T, S, kn, k=3)
        self.t0, self.t1 = float(T[0]), float(T[-1])
        self.runden = float(S[-1] - S[0]) / self.plan.laenge
        self.rundenzeit = (self.t1 - self.t0) / self.runden

    def _bilder(self):
        """Jedes Bild: s ist bekannt, d und winkel an den Kanten messen."""
        ab = self.plan.ende[self.sch[0][0]]
        W = np.diag([1 / 6.0 ** 2, 1 / 80.0 ** 2, 1 / 0.12 ** 2]) * 0.6
        d = w = 0.0
        B = []
        for q in range(self.i, self.j + 1):
            if not self.t0 <= self.t[q] <= self.t1 or len(self.Q[q]) < 40:
                continue
            s = float(self.spl(self.t[q]))
            X, Y, h = self.plan.P[self.plan.index(s + ab)]
            po = (X - d * math.sin(h), Y + d * math.cos(h), h + w)
            best = None
            for dd in (0.0, -50.0, 50.0):
                e = anpassen(self.plan, self.Q[q], (po[0] - dd * math.sin(h), po[1] + dd * math.cos(h), po[2]),
                             prior=(po, W), runden=9, grenzen=(80.0, 30.0), hoechstens=350)
                if best is None or e[3] > best[3]:
                    best = e
            p1 = best[0]
            d = -(p1[0] - X) * math.sin(h) + (p1[1] - Y) * math.cos(h)
            w = _winkel(p1[2] - h)
            B.append((self.t[q], s, d, w, self.servo[q], best[2], p1[0], p1[1], h + w))
        self.B = np.array(B)
        self.ab = ab

    # ------------------------------------------------------------------ Auswertung
    def bewegung(self):
        """Tempo (mm/s), Kruemmung der Bahn (1/m, + = rechts), Schwimmwinkel der Hinterachse (rad, + = links),
        Servo und Ort auf der Runde, alle 20 ms (geglaettet ueber ca. 0,35 s)."""
        from scipy.signal import savgol_filter
        t = self.B[:, 0]
        ta = np.arange(t[0], t[-1], 0.02)

        def auf(z):
            return np.interp(ta, t, z)

        def abl(z):
            return savgol_filter(auf(z), 17, 2, deriv=1, delta=0.02)
        psi = np.unwrap(self.B[:, 8])
        vx, vy, om = abl(self.B[:, 6]), abl(self.B[:, 7]), abl(psi)
        v = np.hypot(vx, vy)
        beta = np.arctan2(vy, vx) - savgol_filter(auf(psi), 17, 2)
        servo = np.interp(ta, self.t[np.isfinite(self.servo)], self.servo[np.isfinite(self.servo)])
        return dict(t=ta, v=v, kappa=-om / np.maximum(v, 1.0) * 1000.0, beta=(beta + math.pi) % (2 * math.pi) - math.pi,
                    servo=servo, s=(auf(self.B[:, 1]) + self.ab) % self.plan.laenge)

    def tabelle(self):
        """Mitte (Median) je Abschnitt der Runde: s, d, winkel (Grad), Servo."""
        sl = (self.B[:, 1] + self.ab) % self.plan.laenge
        out = []
        for lo in np.arange(TEILE) * self.plan.laenge / TEILE:
            m = (sl >= lo) & (sl < lo + self.plan.laenge / TEILE)
            out.append((lo, *(np.median(self.B[m, k]) if m.any() else np.nan for k in (2, 3)),
                        np.nanmedian(self.B[m, 4]) if m.any() else np.nan))
        out = np.array(out)
        out[:, 2] = np.degrees(out[:, 2])
        return out


def lenkkurve(bew, knoten=(980, 1060, 1100, 1150, 1200, 1250, 1300, 1355, 1400, 1440, 1500, 1560, 1620, 1680, 1740)):
    """Kruemmung je Servo-Puls und Verzoegerung aus der Bewegung mehrerer Fahrten. Wo keine Bilder sind, haelt die
    Tabelle der Kamera (LENK_TABELLE) fest. -> (Verzoegerung ms, [(Puls, Kruemmung, Bilder)], Rest 1/m)"""
    import spur
    kn = np.array(knoten, float)
    alt = np.array([spur.Spur.tabelle(E.LENK_TABELLE, x, weiter=False) for x in kn])
    L = np.diff(np.eye(len(kn)), 2, axis=0) * 3.0
    best = None
    for tau in np.arange(0.0, 0.2, 0.01):
        A, b = [], []
        for x in bew:
            u = np.interp(x["t"] - tau, x["t"], x["servo"])
            j = np.clip(np.searchsorted(kn, u) - 1, 0, len(kn) - 2)
            f = np.clip((u - kn[j]) / (kn[j + 1] - kn[j]), 0, 1)
            G = np.zeros((len(u), len(kn)))
            G[np.arange(len(u)), j] = 1 - f
            G[np.arange(len(u)), j + 1] = f
            A.append(G)
            b.append(x["kappa"])
        A, b = np.vstack(A), np.concatenate(b)
        c, *_ = np.linalg.lstsq(np.vstack([A, L, np.eye(len(kn)) * 1.8]),
                                np.concatenate([b, np.zeros(len(L)), alt * 1.8]), rcond=None)
        rest = float(np.sqrt(np.mean((A @ c - b) ** 2)))
        if best is None or rest < best[2]:
            best = (tau * 1000.0, [(int(k), float(v), int(n)) for k, v, n in zip(kn, c, A.sum(0))], rest)
    return best


def auto(bew):
    """Schraege der Kamera (Grad, + = das Auto faehrt geradeaus rechts neben der Kamera-Achse), Schraeglauf in Kurven
    (Drehpunkt so viele mm vor der Hinterachse) und Tempo: aus der Bewegung mehrerer Fahrten. Die Schraege ist der
    ganze Winkel, also das, was in KAMERA_SCHRAEG_GRAD gehoert, egal was dort gerade steht."""
    k, b, v = (np.concatenate([x[n] for x in bew]) for n in ("kappa", "beta", "v"))
    dk = np.concatenate([np.gradient(x["kappa"], 0.02) for x in bew])
    ruhig = (np.abs(dk) < 2.0) & (np.abs(k) < 4.0)
    c, *_ = np.linalg.lstsq(np.stack([np.ones(ruhig.sum()), k[ruhig]], 1), b[ruhig], rcond=None)
    schon = getattr(E, "KAMERA_SCHRAEG_GRAD", 0.0)       # so viel rechnet boden.py schon heraus, hier misst man den Rest
    return dict(schraege_grad=schon - math.degrees(c[0]), drehpunkt_mm=c[1] * 1000.0, tempo_mm_s=float(np.median(v)))


def auswerten(ordner, plan=None):
    """Alle Fahrten einer Aufnahme. -> Liste von Fahrt"""
    plan = plan or Plan()
    a = pruefe.Aufnahme(ordner)
    import csv
    with open(os.path.join(ordner, "bilder.csv"), encoding="utf-8", errors="replace") as f:
        zustand = [((r.get("k64_status") or "").split("*")[0].split(",") + [""] * 4)[3] for r in csv.DictReader(f)]
    zustand = zustand[:a.n]
    fahrten, i = [], 0
    while i < len(zustand):
        if zustand[i] == "3":
            j = i
            while j + 1 < len(zustand) and zustand[j + 1] == "3":
                j += 1
            if a.t_ms[j] - a.t_ms[i] > 5000:
                fahrten.append(Fahrt(a, plan, i, j))
            i = j + 1
        else:
            i += 1
    return fahrten


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordner", nargs="+")
    ap.add_argument("--tabelle", action="store_true", help="Lage je Abschnitt der Runde ausgeben")
    ap.add_argument("--json", help="Ergebnis in diese Datei schreiben")
    arg = ap.parse_args()
    plan, erg = Plan(), {}
    print("Plan: Acht, Runde %.2f m, Schleifen %.0f mm Radius (Spurmitte)" % (plan.laenge / 1000, plan.r))
    alle = []
    for o in arg.ordner:
        for n, f in enumerate(auswerten(o, plan), 1):
            name = "%s Fahrt %d" % (os.path.basename(os.path.normpath(o)), n)
            if f.fehler:
                print("%s: nicht auswertbar (%s)" % (name, f.fehler))
                continue
            b = f.bewegung()
            alle.append(b)
            d, L, R = f.B[:, 2], (b["s"] > 900) & (b["s"] < 2100), (b["s"] > 3900) & (b["s"] < 5100)
            sl = (f.B[:, 1] + f.ab) % plan.laenge
            dl, dr = np.median(d[(sl > 900) & (sl < 2100)]), np.median(d[(sl > 3900) & (sl < 5100)])
            print("%s: %.1f Runden zu %.2f s | Tempo %.2f m/s (links %.2f, rechts %.2f) | neben der Mitte: links %.0f mm "
                  "nach aussen, rechts %.0f mm nach aussen, groesste Abweichung %.0f mm, RMS %.0f mm | Plan passt auf "
                  "%.1f mm" % (name, f.runden, f.rundenzeit, np.median(b["v"]) / 1000, np.median(b["v"][L]) / 1000,
                               np.median(b["v"][R]) / 1000, -dl, dr, np.abs(d).max(), np.sqrt(np.mean(d ** 2)),
                               np.median(f.B[:, 5])))
            erg[name] = dict(runden=f.runden, rundenzeit_s=f.rundenzeit, tempo_mm_s=float(np.median(b["v"])),
                             links_aussen_mm=float(-dl), rechts_aussen_mm=float(dr), max_mm=float(np.abs(d).max()),
                             rms_mm=float(np.sqrt(np.mean(d ** 2))), tabelle=f.tabelle().tolist())
            if arg.tabelle:
                print("   s (m)   d (mm, + links)   Winkel (Grad)   Servo (us)")
                for z in f.tabelle():
                    print("   %5.2f   %8.0f        %8.1f        %6.0f" % (z[0] / 1000, z[1], z[2], z[3]))
    if alle:
        a = auto(alle)
        tau, kurve, rest = lenkkurve(alle)
        print("Auto: Schraege der Kamera %.1f Grad, Drehpunkt %.0f mm vor der Hinterachse, Drehung folgt dem gemeldeten "
              "Servo-Puls nach %.0f ms" % (a["schraege_grad"], a["drehpunkt_mm"], tau))
        print("Lenkkurve (Puls: Kruemmung in 1/m, + rechts; in Klammern Messwerte): " +
              ", ".join("%d: %.2f (%d)" % k for k in kurve) + "; Rest %.2f" % rest)
        erg["auto"] = dict(a, verzoegerung_ms=tau, lenkkurve=kurve)
    if arg.json:
        with open(arg.json, "w", encoding="utf-8") as f:
            json.dump(erg, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
