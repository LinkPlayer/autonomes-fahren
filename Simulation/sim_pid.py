"""Kleine Vergleichssimulation P / PD / PID fuer die Lenkung (Draufsicht, kinematisches Einspurmodell).

Annahmen (grob, an eure Teileliste angelehnt):
- Radstand L = 0.21 m (Carten M210R), v = 1.5 m/s
- Servo: max +-25 Grad, Stellrate ~60 Grad / 0.065 s
- Kamera: 30 Bilder/s, 1 Bild Latenz, Vorausschau d = 0.35 m
- Stoergroessen: Servo-Mitte 2 Grad verstellt; Kurve R = 0.8 m ueber 180 Grad
"""
import numpy as np

L, V = 0.21, 1.5
D_LOOK = 0.35
DT = 0.001
CAM_DT = 1 / 30
LAT_STEPS = 1  # Bilder Latenz
DELTA_MAX = np.radians(25)
RATE_MAX = np.radians(60) / 0.065
TRIM = np.radians(2.0)


def build_track():
    pts = []
    # Gerade 3 m
    for s in np.arange(0, 3.0, 0.005):
        pts.append((s, 0.0))
    # Linkskurve R = 0.8 m, 180 Grad, Mittelpunkt (3, 0.8)
    R = 0.8
    for a in np.arange(0, np.pi, 0.005 / R):
        pts.append((3.0 + R * np.sin(a), R - R * np.cos(a)))
    # Gerade zurueck 4 m
    for s in np.arange(0, 4.0, 0.005):
        pts.append((3.0 - s, 2 * R))
    return np.array(pts)


TRACK = build_track()
# Bogenlaenge entlang der Strecke
SEG = np.r_[0, np.cumsum(np.hypot(*np.diff(TRACK, axis=0).T))]


def nearest(x, y):
    d = np.hypot(TRACK[:, 0] - x, TRACK[:, 1] - y)
    i = int(np.argmin(d))
    return i, d[i]


def lateral_error_true(x, y):
    i, dist = nearest(x, y)
    j = min(i + 1, len(TRACK) - 1)
    tx, ty = TRACK[j] - TRACK[max(i - 1, 0)]
    # Vorzeichen: links der Strecke positiv
    cross = tx * (y - TRACK[i, 1]) - ty * (x - TRACK[i, 0])
    return np.sign(cross) * dist, SEG[i]


def camera_measure(x, y, th):
    """Querversatz der Streckenmitte im Fahrzeugkoordinatensystem, D_LOOK voraus."""
    i, _ = nearest(x, y)
    win = TRACK[i:i + 400]
    dx, dy = win[:, 0] - x, win[:, 1] - y
    xc = np.cos(th) * dx + np.sin(th) * dy
    yc = -np.sin(th) * dx + np.cos(th) * dy
    k = int(np.argmin(np.abs(xc - D_LOOK)))
    return yc[k]


def run(kp, kd, ki, i_limit=np.radians(10), cond=False):
    x, y, th = 0.0, 0.05, 0.0  # 5 cm seitlich versetzt starten
    delta = 0.0
    cmd = 0.0
    integ = 0.0
    e_prev = None
    buf = []
    t_cam = 0.0
    out_s, out_e = [], []
    s_done = 0.0
    while s_done < SEG[-1] - 0.5:
        # Kamera + Regler mit Bildrate
        if t_cam <= 0:
            t_cam += CAM_DT
            buf.append(camera_measure(x, y, th))
            if len(buf) > LAT_STEPS:
                e = buf.pop(0)
                de = 0.0 if e_prev is None else (e - e_prev) / CAM_DT
                e_prev = e
                if not cond or abs(cmd) < np.radians(6):  # bedingte Integration: nur bei kleinem Lenkwinkel
                    integ = np.clip(integ + ki * e * CAM_DT, -i_limit, i_limit)  # Anti-Windup
                cmd = np.clip(kp * e + kd * de + integ, -DELTA_MAX, DELTA_MAX)
        t_cam -= DT
        # Servo mit Stellrate, plus verstellte Mitte
        delta += np.clip(cmd - delta, -RATE_MAX * DT, RATE_MAX * DT)
        d_eff = delta + TRIM
        # Kinematisches Einspurmodell
        x += V * np.cos(th) * DT
        y += V * np.sin(th) * DT
        th += V / L * np.tan(d_eff) * DT
        e_true, s_done = lateral_error_true(x, y)
        out_s.append(s_done)
        out_e.append(e_true)
    return np.array(out_s), np.array(out_e)


if __name__ == "__main__":
    import json
    import sys

    cfgs = {
        "PD": dict(kp=3.4, kd=0.15, ki=0.0),
        "PID": dict(kp=3.4, kd=0.15, ki=4.0),
        "PID_bedingt": dict(kp=3.4, kd=0.15, ki=4.0, cond=True),
    }
    res = {}
    for name, c in cfgs.items():
        s, e = run(**c)
        res[name] = (s, e)
        straight1 = e[(s > 2.0) & (s < 3.0)]
        curve = e[(s > 3.5) & (s < 3.0 + np.pi * 0.8 - 0.2)]
        after = e[(s > 3.0 + np.pi * 0.8) & (s < 3.0 + np.pi * 0.8 + 1.5)]
        end = e[(s > SEG[-1] - 1.5)]
        print(f"{name}: Gerade1 Mittel {100*straight1.mean():+.1f} cm | Kurve Mittel {100*curve.mean():+.1f} cm "
              f"| nach Kurve max |e| {100*np.abs(after).max():.1f} cm | Ende Mittel {100*end.mean():+.1f} cm "
              f"| gesamt max |e| {100*np.abs(e).max():.1f} cm")

    # Fuer Diagramm: auf 0.1-m-Raster
    grid = np.arange(0.0, 9.0, 0.1)
    data = {"s": [round(g, 1) for g in grid]}
    for name, (s, e) in res.items():
        data[name] = [round(float(100 * np.interp(g, s, e)), 2) for g in grid]
    json.dump(data, open(sys.argv[1] if len(sys.argv) > 1 else "pid_vergleich.json", "w"))
