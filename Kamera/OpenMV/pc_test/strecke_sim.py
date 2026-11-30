"""PC-Test fuer kamera/main.py: kuenstliche Fisheye-Bilder der Strecke erzeugen und
mit GENAU dem Code aus main.py auswerten (zeilen_scan_py + auswerten).

Aufruf (im Ordner kamera/pc_test):  python strecke_sim.py
Braucht: numpy, opencv-python.  Ergebnis: Tabelle + strecke_sim.png (Bilder mit Kanten)

Kameramodell und Einbaulage wie im Kalibrier-Selbsttest (spaeter echte Werte einsetzen).
"""
import math
import os
import sys
from array import array

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import main as kam  # noqa: E402  (die echte Kamera-Logik)

W, H = kam.W, kam.H
# Linse (VGA-Werte aus dem Selbsttest, auf QVGA umgerechnet)
K = np.array([[150.0, 0.0, (322.5 + 0.5) / 2 - 0.5], [0.0, 150.0, (236.8 + 0.5) / 2 - 0.5], [0, 0, 1]])
D = np.array([-0.030, 0.002, 0.0, 0.0]).reshape(4, 1)
CAM_POS = np.array([0.0, 95.0, 365.0])  # mm: x rechts, d vorwaerts, z hoch (ab Hinterachsmitte)
PITCH = 32.0

SPUR = 550.0    # mm Gesamtbreite
LINIE = 20.0    # mm schwarze Randlinie
HELL, DUNKEL, BODEN = 215.0, 35.0, 105.0
rng = np.random.default_rng(3)


def rot_car_to_cam(pitch, yaw=0.0, roll=0.0):
    p, y, r = (math.radians(a) for a in (pitch, yaw, roll))
    f = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), -math.sin(p)])
    r0 = np.cross(f, [0.0, 0.0, 1.0])
    r0 /= np.linalg.norm(r0)
    d0 = np.cross(f, r0)
    right = r0 * math.cos(r) + d0 * math.sin(r)
    down = d0 * math.cos(r) - r0 * math.sin(r)
    return np.vstack([right, down, f])


def strahlen(ss=2):
    jj, ii = np.meshgrid(np.arange(W * ss), np.arange(H * ss))
    pts = np.stack([(jj + 0.5) / ss - 0.5, (ii + 0.5) / ss - 0.5], -1).reshape(-1, 1, 2).astype(np.float64)
    crit = (cv2.TERM_CRITERIA_COUNT + cv2.TERM_CRITERIA_EPS, 50, 1e-12)
    n = cv2.fisheye.undistortPoints(pts, K, D, criteria=crit).reshape(-1, 2)
    r = np.column_stack([n, np.ones(len(n))])
    return r / np.linalg.norm(r, axis=1, keepdims=True), ss


RAYS, SS = strahlen()


def bodenpunkte(yaw_deg=0.0, x_auto=0.0):
    """Schnittpunkte der Pixelstrahlen mit dem Boden in STRECKEN-Koordinaten.
    Auto steht bei x = x_auto (mm, + = rechts der Streckenmitte), um yaw_deg gedreht (+ = nach rechts)."""
    R = rot_car_to_cam(PITCH)
    rc = RAYS @ R  # Strahl im Autokoordinatensystem (x, d, z)
    t = np.where(rc[:, 2] < -1e-6, -CAM_POS[2] / np.minimum(rc[:, 2], -1e-6), np.nan)
    x = CAM_POS[0] + t * rc[:, 0]
    d = CAM_POS[1] + t * rc[:, 1]
    a = math.radians(yaw_deg)
    xs = x_auto + x * math.cos(a) + d * math.sin(a)
    ds = -x * math.sin(a) + d * math.cos(a)
    return xs, ds


def quer_gerade(xs, ds):
    return xs  # Abstand zur Mittellinie (mm), Strecke laeuft entlang d


def quer_kurve(radius, d0, richtung):
    """gerade bis d0, dann Kreis mit Radius (Mittellinie), richtung +1 = rechts."""
    def f(xs, ds):
        q = xs.copy()
        m = ds > d0
        cx = richtung * radius
        r = np.hypot(xs[m] - cx, ds[m] - d0)
        q[m] = richtung * (radius - r)
        return q
    return f


def textur(q, ds, kreuzung_d=None):
    half = SPUR / 2
    a = np.abs(q)
    v = np.full(q.shape, BODEN)
    weiss = a < half - LINIE
    linie = (a >= half - LINIE) & (a <= half)
    v[weiss] = HELL
    v[linie] = DUNKEL
    if kreuzung_d is not None:
        b = np.abs(ds - kreuzung_d)
        quer_weiss = b < half - LINIE
        quer_linie = (b >= half - LINIE) & (b <= half)
        v[quer_linie & ~(a < half)] = DUNKEL      # Randlinien der Querstrecke, ausserhalb unserer Spur
        v[quer_weiss] = HELL                        # Kreuzungsflaeche und Querstrecke weiss
        v[(a >= half - LINIE) & (a <= half) & quer_weiss] = HELL
    return v


def render(quer, yaw=0.0, x_auto=0.0, kreuzung_d=None):
    xs, ds = bodenpunkte(yaw, x_auto)
    q = quer(xs, ds)
    v = textur(q, ds, kreuzung_d)
    v = np.where(np.isnan(xs), 80.0, v)
    # etwas Bodentextur
    v = v + rng.normal(0, 6, v.shape) * (np.abs(q) > SPUR / 2)
    img = v.reshape(H * SS, W * SS).astype(np.float32)
    img = cv2.GaussianBlur(img, (0, 0), 0.7 * SS)
    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:H, 0:W]
    rr = np.hypot(xx - K[0, 2], yy - K[1, 2]) / 200.0
    img = img * (1.0 - 0.30 * rr ** 2) + rng.normal(0, 2.0, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def erwartung(quer, yaw, x_auto, y_bild):
    """Erwarteter Versatz (Promille der halben Spurbreite) in Bildzeile y_bild, Mitte X_MITTE:
    Streckenmitte relativ zum Auto in der Entfernung, die diese Zeile in Bildmitte zeigt."""
    xs, ds = bodenpunkte(yaw, x_auto)
    idx = (y_bild * SS + SS // 2) * W * SS + kam.X_MITTE * SS + SS // 2
    # Punkt vor dem Auto in dieser Zeile, dann die Mittellinie auf derselben "Hoehe" suchen:
    # einfache Naeherung: seitlicher Abstand (q) dieses Punktes zur Mittellinie
    q = quer(np.array([xs[idx]]), np.array([ds[idx]]))[0]
    return -q / (SPUR / 2) * 1000.0


def zum_test(img):
    buf = bytearray(img.tobytes())
    out = array("H", [0] * (3 * kam.MAX_ZEILEN))
    n = kam.zeilen_scan_py(buf, W, kam.Y_START, kam.Y_ENDE, kam.SCHRITT, kam.SCHWELLE, kam.KONTRAST, kam.X_MITTE, out)
    return out, n, kam.auswerten(out, n, None)


def zeichne(img, out, n, werte, titel):
    c = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    for i in range(n):
        y, l, r = out[3 * i], out[3 * i + 1], out[3 * i + 2]
        if l != kam.KEINE:
            c[y, l] = (0, 0, 255)
        if r != kam.KEINE:
            c[y, r] = (0, 0, 255)
        if l != kam.KEINE and r != kam.KEINE:
            c[y, (l + r) >> 1] = (0, 200, 0)
    for y, v in zip((kam.Y_NAH, kam.Y_MITTE, kam.Y_FERN), werte):
        cv2.line(c, (kam.X_MITTE, y), (int(kam.X_MITTE + v * 40 / 1000), y), (255, 128, 0), 2)
    cv2.line(c, (kam.X_MITTE, kam.Y_START), (kam.X_MITTE, kam.Y_ENDE), (128, 128, 128), 1)
    c = cv2.resize(c, (W * 2, H * 2), interpolation=cv2.INTER_NEAREST)
    cv2.putText(c, titel, (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    return c


FAELLE = [
    ("gerade, mittig", quer_gerade, 0.0, 0.0, None),
    ("gerade, Auto 10 cm links", quer_gerade, 0.0, -100.0, None),
    ("gerade, Auto 10 cm rechts", quer_gerade, 0.0, 100.0, None),
    ("gerade, 10 Grad nach links gedreht", quer_gerade, -10.0, 0.0, None),
    ("Rechtskurve R=0.8 m ab 0.4 m", quer_kurve(800.0, 400.0, +1), 0.0, 0.0, None),
    ("Linkskurve R=0.8 m ab 0.3 m", quer_kurve(800.0, 300.0, -1), 0.0, 0.0, None),
    ("Kreuzung 0.6 m voraus", quer_gerade, 0.0, 0.0, 600.0),
    ("Kreuzung 0.35 m voraus", quer_gerade, 0.0, 0.0, 350.0),
]


def main():
    print("Zeilen: nah=%d mitte=%d fern=%d | Schwelle %d | Mindestbreite %d px" % (
        kam.Y_NAH, kam.Y_MITTE, kam.Y_FERN, kam.SCHWELLE, kam.MIN_BREITE))
    # Entfernungen der drei Zeilen (Bildmitte)
    xs, ds = bodenpunkte()
    for name, y in (("nah", kam.Y_NAH), ("mitte", kam.Y_MITTE), ("fern", kam.Y_FERN), ("Y_ENDE", kam.Y_ENDE)):
        idx = (y * SS + 1) * W * SS + kam.X_MITTE * SS + 1
        print("  Zeile %-6s y=%3d  -> %4.0f mm vor der Hinterachse" % (name, y, ds[idx]))
    bilder = []
    fehler = 0
    print("\n%-36s %6s %18s %18s %5s %4s" % ("Fall", "gueltig", "Versatz n/m/f", "erwartet n/m/f", "Qual", "Kreuz"))
    for name, quer, yaw, x_auto, kd in FAELLE:
        img = render(quer, yaw, x_auto, kd)
        out, n, (ok, werte, q, kreuz, start) = zum_test(img)
        erw = [erwartung(quer, yaw, x_auto, y) for y in (kam.Y_NAH, kam.Y_MITTE, kam.Y_FERN)]
        print("%-36s %6s %18s %18s %5d %4s" % (
            name, ok, "%d/%d/%d" % tuple(werte), "%d/%d/%d" % tuple(int(e) for e in erw), q, "ja" if kreuz else "-"))
        if kd is None:
            if not ok:
                fehler += 1
            else:
                for v, e in zip(werte, erw):
                    if abs(v - e) > 150 and abs(e) < 1500:
                        fehler += 1
        bilder.append(zeichne(img, out, n, werte, name))
    # Kontaktbogen
    zeilen = [np.hstack(bilder[i:i + 2]) for i in range(0, len(bilder), 2)]
    cv2.imwrite(os.path.join(os.path.dirname(os.path.abspath(__file__)), "strecke_sim.png"), np.vstack(zeilen))
    print("\n%s (%d Abweichungen > 150 Promille)" % ("OK" if fehler == 0 else "PRUEFEN", fehler))
    return fehler


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
