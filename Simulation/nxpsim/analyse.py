"""Auswertung von Fahrten: Vogelperspektive, Geschwindigkeit aus dem Kamerabild,
Ereignisse, Statistik.

Geschwindigkeit aus dem Bild: Zwei aufeinanderfolgende Bilder werden in die
Vogelperspektive (Boden von oben, in mm) umgerechnet. Dann wird gesucht, wie weit und um
welchen Winkel sich der Boden zwischen den Bildern verschoben hat (cv2.findTransformECC,
Verschiebung + Drehung). Daraus folgen Fahrgeschwindigkeit und Drehrate - ohne Hall-Sensor
und ohne Gyro. Voraussetzung: Kamera ist kalibriert und der Boden hat etwas Struktur
(Teppich, Fugen, Flecken). Auf rein weisser Strecke mit parallelen Linien laesst sich die
Bewegung in Fahrtrichtung nicht messen - dann ist die "guete" niedrig.
"""
import math
import os
import re

import cv2
import numpy as np

# Bereich fuer die Bewegungsschaetzung (Autokoordinaten, mm)
VO_X = (-600.0, 600.0)
VO_Y = (180.0, 1080.0)
VO_MM = 4.0


class BodenBewegung:
    """Schaetzt Fahrweg und Drehung zwischen zwei Kamerabildern."""

    def __init__(self, kamera):
        self.kamera = kamera
        self.mu, self.mv, self.info = kamera.vogel_maps(VO_X, VO_Y, VO_MM)
        self.maske_gueltig = ((self.mu >= 0) & (self.mu <= 319) & (self.mv >= 0) & (self.mv <= 239))
        # Hinterachse in Vogel-Pixeln (liegt unterhalb des Bildausschnitts)
        self.p_achse = np.array([(0.0 - VO_X[0]) / VO_MM, (VO_Y[1] - 0.0) / VO_MM])
        self.warp = np.eye(2, 3, dtype=np.float32)

    def vogel(self, img):
        v = cv2.remap(img, self.mu, self.mv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                      borderValue=0).astype(np.float32)
        v = cv2.GaussianBlur(v, (0, 0), 1.2)
        m = self.maske_gueltig
        if m.any():
            v[m] = (v[m] - v[m].mean()) / (v[m].std() + 1e-3)
        v[~m] = 0
        return v

    def schaetze(self, img_vorher, img_jetzt, dt_s, start=None):
        """-> dict(v_mps, gierrate_gps, guete 0..1, dx_mm, dy_mm). guete < 0.3 = unsicher."""
        a = self.vogel(img_vorher)
        b = self.vogel(img_jetzt)
        warp = (start if start is not None else self.warp).copy()
        maske = self.maske_gueltig.astype(np.uint8)
        try:
            cc, warp = cv2.findTransformECC(a, b, warp, cv2.MOTION_EUCLIDEAN,
                                            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5),
                                            maske, 5)
        except cv2.error:
            return {"v_mps": float("nan"), "gierrate_gps": float("nan"), "guete": 0.0,
                    "dx_mm": float("nan"), "dy_mm": float("nan")}
        self.warp = warp
        # Bodenpunkt an der Hinterachse: wo liegt er im neuen Bild?
        p = self.p_achse
        q = warp[:, :2] @ p + warp[:, 2]
        d_px = q - p
        dx_mm = -d_px[0] * VO_MM          # Auto nach rechts -> Boden wandert nach links
        dy_mm = d_px[1] * VO_MM           # Auto nach vorn  -> Boden wandert nach unten
        winkel = math.atan2(warp[1, 0], warp[0, 0])
        gier = math.degrees(winkel) / dt_s if dt_s > 0 else float("nan")
        v = math.copysign(math.hypot(dx_mm, dy_mm), dy_mm) / 1000.0 / dt_s if dt_s > 0 else float("nan")
        return {"v_mps": v, "gierrate_gps": gier, "guete": float(max(0.0, cc)), "dx_mm": dx_mm,
                "dy_mm": dy_mm}


def geschwindigkeit_aus_bildern(fahrt, kamera, fortschritt=None, schritt=1):
    """Fuer alle Bildpaare einer Fahrt. Rueckgabe: dict mit Arrays t_ms, v_mps, gierrate_gps, guete."""
    bb = BodenBewegung(kamera)
    n = fahrt.n
    t = np.full(n, np.nan)
    v = np.full(n, np.nan)
    g = np.full(n, np.nan)
    q = np.zeros(n)
    for i in range(schritt, n, schritt):
        dt = (fahrt.bild_t[i] - fahrt.bild_t[i - schritt]) / 1000.0
        if dt <= 0:
            continue
        r = bb.schaetze(fahrt.bilder[i - schritt], fahrt.bilder[i], dt)
        if r["guete"] < 0.3:
            bb.warp = np.eye(2, 3, dtype=np.float32)
        t[i], v[i], g[i], q[i] = fahrt.bild_t[i], r["v_mps"], r["gierrate_gps"], r["guete"]
        if fortschritt and i % 30 == 0:
            fortschritt(i / n)
    return {"t_ms": t, "v_mps": v, "gierrate_gps": g, "guete": q}


def glaetten(x, n=5):
    """Gleitender Median (robust gegen Ausreisser), NaN-tolerant."""
    x = np.asarray(x, float)
    out = np.full_like(x, np.nan)
    for i in range(len(x)):
        w = x[max(0, i - n // 2):i + n // 2 + 1]
        w = w[np.isfinite(w)]
        if len(w):
            out[i] = np.median(w)
    return out


_EREIGNIS = re.compile(r"\[\s*([0-9.]+)\]\s*(.*)")


def ereignisse_aus_log(log_zeilen):
    """K64-Log -> Liste (t_ms, text) der wichtigen Ereignisse."""
    erg = []
    for z in log_zeilen:
        m = _EREIGNIS.match(z)
        if not m:
            continue
        text = m.group(2)
        if text == "FAEHRT" or text.startswith(("STOPP", "Start", "Betriebsart", "WARNUNG",
                                                "ACHTUNG")):
            erg.append((float(m.group(1)) * 1000.0, text))
    return erg


def kamera_aus_meta(meta):
    from .kamera_modell import KameraModell
    if "kamera" in meta:
        return KameraModell.aus_dict(meta["kamera"])
    return KameraModell.standard()


def speichere_geschwindigkeit(fahrt, erg):
    pfad = os.path.join(fahrt.ordner, "geschwindigkeit_bild.csv")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write("t_ms,v_mps,gierrate_gps,guete\n")
        for i in range(len(erg["t_ms"])):
            f.write("%s,%s,%s,%s\n" % tuple("" if not np.isfinite(x) else "%.4f" % x for x in
                                             (erg["t_ms"][i], erg["v_mps"][i], erg["gierrate_gps"][i],
                                              erg["guete"][i])))
    return pfad


def lade_geschwindigkeit(fahrt):
    pfad = os.path.join(fahrt.ordner, "geschwindigkeit_bild.csv")
    if not os.path.exists(pfad):
        return None
    d = np.genfromtxt(pfad, delimiter=",", names=True)
    return {k: np.atleast_1d(d[k]) for k in d.dtype.names}
