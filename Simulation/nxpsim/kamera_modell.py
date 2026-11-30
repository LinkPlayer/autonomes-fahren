"""Fisheye-Kameramodell (Kannala-Brandt, wie cv2.fisheye und das Kalibrierwerkzeug).

Fahrzeug-Koordinaten wie in der Kalibrierung (pose.json):
    Ursprung = Mitte der Hinterachse auf dem Boden, x nach rechts, y (= "d") nach vorn,
    z nach oben, alles in mm.   X_kamera = R_car_to_cam * (X_auto - Position)
Kamera-Koordinaten wie OpenCV: x rechts, y unten, z = Blickrichtung.

Das Bild fuer den Algorithmus ist immer 320 x 240 (QVGA). Kalibrierungen fuer 640 x 480
werden automatisch umgerechnet.
"""
import json
import math
import os

import cv2
import numpy as np

W, H = 320, 240


def rotation_car_to_cam(pitch_grad, yaw_grad=0.0, roll_grad=0.0):
    """pitch = Nase nach unten, yaw = nach rechts, roll = rechte Bildseite tiefer
    (gleiche Bedeutung wie im Kalibrierwerkzeug)."""
    p, y, r = (math.radians(a) for a in (pitch_grad, yaw_grad, roll_grad))
    f = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), -math.sin(p)])
    r0 = np.cross(f, [0.0, 0.0, 1.0])
    r0 /= np.linalg.norm(r0)
    d0 = np.cross(f, r0)
    rechts = r0 * math.cos(r) + d0 * math.sin(r)
    unten = d0 * math.cos(r) - r0 * math.sin(r)
    return np.vstack([rechts, unten, f])


class KameraModell:
    def __init__(self, fx, fy, cx, cy, D, aufloesung=(W, H), position_mm=(0.0, 95.0, 365.0),
                 R=None, name="Kamera", pitch_grad=32.0, yaw_grad=0.0, roll_grad=0.0):
        s = W / float(aufloesung[0])
        self.K = np.array([[fx * s, 0.0, (cx + 0.5) * s - 0.5],
                           [0.0, fy * s, (cy + 0.5) * s - 0.5],
                           [0.0, 0.0, 1.0]])
        self.D = np.array(D, dtype=np.float64).reshape(4, 1)
        self.C = np.array(position_mm, dtype=np.float64)
        self.R = np.array(R, dtype=np.float64) if R is not None else \
            rotation_car_to_cam(pitch_grad, yaw_grad, roll_grad)
        self.name = name
        self.pitch_grad, self.yaw_grad, self.roll_grad = pitch_grad, yaw_grad, roll_grad
        self._cache = {}

    # ------------------------------------------------------------- Erzeugen
    @classmethod
    def standard(cls, pitch_grad=32.0, yaw_grad=0.0, roll_grad=0.0, x_mm=0.0, y_mm=95.0,
                 z_mm=365.0):
        """Werte wie im Kalibrier-Selbsttest (Ultraweitwinkel, Mast ca. 36 cm)."""
        return cls(300.0, 300.0, 322.5, 236.8, [-0.03, 0.002, 0.0, 0.0], (640, 480),
                   (x_mm, y_mm, z_mm), None, "Standard (Selbsttest-Werte)",
                   pitch_grad, yaw_grad, roll_grad)

    @classmethod
    def aus_kalibrierung(cls, pose_json, lens_json=None):
        """Liest pose.json (und lens.json) aus dem Kalibrierwerkzeug."""
        with open(pose_json, encoding="utf-8") as f:
            pose = json.load(f)
        lens = pose.get("lens")
        if lens is None:
            if lens_json is None:
                lens_json = os.path.join(os.path.dirname(pose_json), pose.get("lens_file", "lens.json"))
            with open(lens_json, encoding="utf-8") as f:
                lens = json.load(f)
        p = pose["position_mm"]
        return cls(lens["fx"], lens["fy"], lens["cx"], lens["cy"], lens["distortion_k1_k4"],
                   lens["resolution_px"], (p["x"], p["d"], p["z"]), pose["rotation_car_to_cam"],
                   "Kalibrierung " + os.path.basename(os.path.dirname(os.path.abspath(pose_json))),
                   pose.get("pitch_deg", 0.0), pose.get("yaw_deg", 0.0), pose.get("roll_deg", 0.0))

    def mit_montagefehler(self, yaw_grad=0.0, pitch_grad=0.0, roll_grad=0.0, x_mm=0.0):
        """Kopie mit zusaetzlich verdrehter/verschobener Kamera (zum Testen)."""
        m = KameraModell.__new__(KameraModell)
        m.__dict__.update({k: v for k, v in self.__dict__.items() if k != "_cache"})
        m._cache = {}
        m.yaw_grad = self.yaw_grad + yaw_grad
        m.pitch_grad = self.pitch_grad + pitch_grad
        m.roll_grad = self.roll_grad + roll_grad
        m.R = rotation_car_to_cam(m.pitch_grad, m.yaw_grad, m.roll_grad)
        m.C = self.C + np.array([x_mm, 0.0, 0.0])
        m.name = self.name + " + Montagefehler"
        return m

    def als_dict(self):
        return {"K": self.K.tolist(), "D": self.D.ravel().tolist(), "position_mm": self.C.tolist(),
                "R_car_to_cam": self.R.tolist(), "name": self.name, "groesse": [W, H],
                "pitch_grad": self.pitch_grad, "yaw_grad": self.yaw_grad,
                "roll_grad": self.roll_grad}

    @classmethod
    def aus_dict(cls, d):
        m = cls.__new__(cls)
        m.K = np.array(d["K"])
        m.D = np.array(d["D"]).reshape(4, 1)
        m.C = np.array(d["position_mm"])
        m.R = np.array(d["R_car_to_cam"])
        m.name = d.get("name", "Kamera")
        m.pitch_grad = d.get("pitch_grad", 0.0)
        m.yaw_grad = d.get("yaw_grad", 0.0)
        m.roll_grad = d.get("roll_grad", 0.0)
        m._cache = {}
        return m

    # ------------------------------------------------------------- Geometrie
    def strahlen(self, ss=1):
        """Blickrichtungen (Autokoordinaten) aller Pixel bei ss-facher Aufloesung."""
        key = ("strahlen", ss)
        if key not in self._cache:
            jj, ii = np.meshgrid(np.arange(W * ss), np.arange(H * ss))
            pts = np.stack([(jj + 0.5) / ss - 0.5, (ii + 0.5) / ss - 0.5], -1)
            self._cache[key] = self._pixel_zu_strahl(pts.reshape(-1, 2)).reshape(H * ss, W * ss, 3)
        return self._cache[key]

    def _pixel_zu_strahl(self, uv):
        crit = (cv2.TERM_CRITERIA_COUNT + cv2.TERM_CRITERIA_EPS, 40, 1e-10)
        n = cv2.fisheye.undistortPoints(np.asarray(uv, np.float64).reshape(-1, 1, 2), self.K,
                                        self.D, criteria=crit).reshape(-1, 2)
        r_cam = np.column_stack([n, np.ones(len(n))])
        r_car = r_cam @ self.R          # = (R^T r_cam)^T
        return r_car / np.linalg.norm(r_car, axis=1, keepdims=True)

    def bodenpunkte(self, ss=1, max_mm=8000.0):
        """(x, y) in mm auf dem Boden fuer jedes Pixel; NaN = Pixel sieht keinen Boden."""
        key = ("boden", ss, max_mm)
        if key not in self._cache:
            r = self.strahlen(ss)
            rz = r[..., 2]
            with np.errstate(divide="ignore", invalid="ignore"):
                t = np.where(rz < -1e-6, -self.C[2] / rz, np.nan)
            x = self.C[0] + t * r[..., 0]
            y = self.C[1] + t * r[..., 1]
            weit = np.hypot(x - self.C[0], y - self.C[1]) > max_mm
            x[weit] = np.nan
            y[weit] = np.nan
            self._cache[key] = (x.astype(np.float32), y.astype(np.float32))
        return self._cache[key]

    def bild_zu_boden(self, u, v):
        """Bildpunkte (QVGA) -> Bodenpunkte (mm, Autokoordinaten). NaN ueber dem Horizont."""
        uv = np.stack([np.atleast_1d(u), np.atleast_1d(v)], -1).astype(np.float64)
        r = self._pixel_zu_strahl(uv)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.where(r[:, 2] < -1e-6, -self.C[2] / r[:, 2], np.nan)
        return self.C[0] + t * r[:, 0], self.C[1] + t * r[:, 1]

    def boden_zu_bild(self, x, y, z=None):
        """Punkte in Autokoordinaten (mm) -> Bildpunkte (QVGA). NaN = hinter der Kamera."""
        x = np.atleast_1d(np.asarray(x, np.float64))
        y = np.atleast_1d(np.asarray(y, np.float64))
        z = np.zeros_like(x) if z is None else np.atleast_1d(np.asarray(z, np.float64))
        P = np.stack([x, y, z], -1) - self.C
        Pc = P @ self.R.T
        vorn = Pc[:, 2] > 1.0
        uv = np.full((len(x), 2), np.nan)
        if np.any(vorn):
            img, _ = cv2.fisheye.projectPoints(Pc[vorn].reshape(-1, 1, 3), np.zeros(3), np.zeros(3),
                                               self.K, self.D)
            uv[vorn] = img.reshape(-1, 2)
        return uv[:, 0], uv[:, 1]

    def vogel_maps(self, x_bereich=(-700.0, 700.0), y_bereich=(120.0, 1620.0), mm_pro_px=5.0):
        """remap-Tabellen: Kamerabild -> Vogelperspektive (oben = vorn, Mitte = Fahrzeugachse)."""
        key = ("vogel", x_bereich, y_bereich, mm_pro_px)
        if key not in self._cache:
            nb = int(round((x_bereich[1] - x_bereich[0]) / mm_pro_px))
            nh = int(round((y_bereich[1] - y_bereich[0]) / mm_pro_px))
            xs = x_bereich[0] + (np.arange(nb) + 0.5) * mm_pro_px
            ys = y_bereich[1] - (np.arange(nh) + 0.5) * mm_pro_px
            gx, gy = np.meshgrid(xs, ys)
            u, v = self.boden_zu_bild(gx.ravel(), gy.ravel())
            mu = np.nan_to_num(u.reshape(nh, nb), nan=-10.0).astype(np.float32)
            mv = np.nan_to_num(v.reshape(nh, nb), nan=-10.0).astype(np.float32)
            self._cache[key] = (mu, mv, dict(x_bereich=x_bereich, y_bereich=y_bereich,
                                             mm_pro_px=mm_pro_px, b=nb, h=nh))
        return self._cache[key]

    def zeilen_entfernung(self, zeilen, spalte=None):
        """Wie weit vor der Hinterachse liegt die Bildmitte der jeweiligen Zeile (mm)?"""
        spalte = (W - 1) / 2.0 if spalte is None else spalte
        _x, y = self.bild_zu_boden(np.full(len(zeilen), spalte), np.asarray(zeilen, float))
        return y
