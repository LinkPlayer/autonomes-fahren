"""Bilder fuer die Oberflaeche: Kamerabild mit Erkennung, Algorithmus-Sicht,
Vogelperspektive, Karte. Alles als numpy-Bild (RGB, uint8), damit es ueberall
angezeigt oder gespeichert werden kann.

Farben: rot = linke/rechte Kante, gruen = berechnete Mitte, orange = die drei Zeilen
nah/mitte/fern, tuerkis = wahre Streckenmitte (nur Simulation), grau = Fahrzeugachse.
"""
import math

import cv2
import numpy as np

KEINE = 0xFFFF
ROT = (230, 40, 40)
GRUEN = (40, 220, 40)
ORANGE = (255, 150, 0)
TUERKIS = (0, 230, 230)
GRAU = (150, 150, 150)
BLAU = (60, 120, 255)
GELB = (240, 220, 0)


def _rgb(img, f=2):
    c = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    return cv2.resize(c, (img.shape[1] * f, img.shape[0] * f), interpolation=cv2.INTER_NEAREST) if f != 1 else c


def kamera_overlay(img, zeilen, par, erg=None, wahr=None, f=2):
    """Kamerabild (320x240) mit Kanten, Mittelpunkten und den drei Messzeilen, f-fach vergroessert."""
    c = _rgb(img, f)
    x_m = par["X_MITTE"]
    cv2.line(c, (x_m * f, par["Y_START"] * f), (x_m * f, par["Y_ENDE"] * f), GRAU, 1)
    for y0 in (par["Y_START"], par["Y_ENDE"]):
        cv2.line(c, (0, y0 * f), (c.shape[1] - 1, y0 * f), (90, 90, 90), 1)
    breite = {}
    if zeilen is not None:
        for y, l, r in zeilen:
            if l != KEINE:
                cv2.circle(c, (int(l * f), int(y * f)), max(1, f), ROT, -1)
            if r != KEINE:
                cv2.circle(c, (int(r * f), int(y * f)), max(1, f), ROT, -1)
            if l != KEINE and r != KEINE:
                cv2.circle(c, (int((l + r) * f / 2), int(y * f)), max(1, f - 1), GRUEN, -1)
                breite[int(y)] = (r - l)
    if erg is not None:
        for k, y in enumerate((par["Y_NAH"], par["Y_MITTE"], par["Y_FERN"])):
            cv2.line(c, (0, y * f), (c.shape[1] - 1, y * f), ORANGE, 1)
            b = _breite_bei(breite, y)
            if b and erg.get("gueltig"):
                xm = x_m + erg["werte"][k] / 2000.0 * b
                cv2.line(c, (x_m * f, y * f), (int(xm * f), y * f), ORANGE, 3)
                cv2.circle(c, (int(xm * f), y * f), 4 + f, ORANGE, 2)
            if wahr is not None and b and wahr[k] == wahr[k]:
                xw = x_m + wahr[k] / 2000.0 * b
                cv2.drawMarker(c, (int(xw * f), y * f), TUERKIS, cv2.MARKER_DIAMOND, 10 + 2 * f, 2)
    if erg is not None:
        text = "Linie OK" if erg.get("gueltig") else "KEINE LINIE"
        farbe = GRUEN if erg.get("gueltig") else ROT
        cv2.putText(c, text, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, farbe, 2, cv2.LINE_AA)
        cv2.putText(c, "Q %d%%" % erg.get("qualitaet", 0), (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (255, 255, 255), 1, cv2.LINE_AA)
        if erg.get("kreuzung"):
            cv2.putText(c, "KREUZUNG", (c.shape[1] - 120, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, GELB, 2,
                        cv2.LINE_AA)
    return c


def _breite_bei(breite, y):
    for d in range(0, 14):
        for yy in (y - d, y + d):
            if yy in breite:
                return breite[yy]
    return None


def algorithmus_sicht(img, par, zeilen=None, f=2):
    """Was die Kantensuche sieht: rot = Kante nach links, blau = Kante nach rechts,
    gelb = nur Helligkeitssprung, aber vom Kontrast-Test verworfen."""
    a = img.astype(np.int32)
    thr, kon = par["SCHWELLE"], par.get("KONTRAST", 100)
    hell, dunkel = a[:, 2:], a[:, :-2]
    sprung_l = (hell - dunkel) > thr                 # an Spalte x: a[x] - a[x-2]
    ok_l = sprung_l & (dunkel * 100 < hell * kon)
    sprung_r = (a[:, :-2] - a[:, 2:]) > thr          # an Spalte x: a[x] - a[x+2]
    ok_r = sprung_r & (a[:, 2:] * 100 < a[:, :-2] * kon)
    c = (np.stack([img, img, img], -1).astype(np.float32) * 0.3).astype(np.uint8)
    verworfen = np.zeros(img.shape, bool)
    verworfen[:, 2:] |= sprung_l & ~ok_l
    verworfen[:, :-2] |= sprung_r & ~ok_r
    c[verworfen] = (110, 100, 0)
    m = np.zeros(img.shape, bool)
    m[:, 2:] = ok_l
    c[m] = ROT
    m = np.zeros(img.shape, bool)
    m[:, :-2] = ok_r
    c[m] = BLAU
    for y in range(par["Y_ENDE"] + 1, par["Y_START"] + 1):
        if (par["Y_START"] - y) % par["SCHRITT"] == 0:
            c[y, :, 1] = np.maximum(c[y, :, 1], 28)
    c = cv2.resize(c, (img.shape[1] * f, img.shape[0] * f), interpolation=cv2.INTER_NEAREST)
    if zeilen is not None:
        for y, l, r in zeilen:
            for x in (l, r):
                if x != KEINE:
                    cv2.circle(c, (int(x * f), int(y * f)), f + 1, (255, 255, 255), -1)
    return c


class VogelZeichner:
    """Vogelperspektive (Boden von oben, Fahrzeug unten in der Mitte)."""

    def __init__(self, kamera, x_bereich=(-700.0, 700.0), y_bereich=(-60.0, 1640.0), mm_px=5.0):
        self.kamera = kamera
        self.xb, self.yb, self.mm = x_bereich, y_bereich, mm_px
        self.mu, self.mv, self.info = kamera.vogel_maps(x_bereich, y_bereich, mm_px)

    def px(self, x, y):
        return ((np.asarray(x) - self.xb[0]) / self.mm, (self.yb[1] - np.asarray(y)) / self.mm)

    def zeichne(self, img, zeilen=None, par=None, zeilen_mm=None, strecke=None, pose=None,
                fahrzeug=None):
        v = cv2.remap(img, self.mu, self.mv, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                      borderValue=25)
        c = cv2.cvtColor(v, cv2.COLOR_GRAY2RGB)
        h, b = c.shape[:2]
        # Raster alle 10 cm
        for x in range(-600, 601, 100):
            u, _ = self.px(x, 0)
            cv2.line(c, (int(u), 0), (int(u), h - 1), (70, 70, 90) if x else (110, 110, 130), 1)
        for y in range(0, 1601, 100):
            _, w = self.px(0, y)
            cv2.line(c, (0, int(w)), (b - 1, int(w)), (70, 70, 90), 1)
            if y % 500 == 0:
                cv2.putText(c, "%.1fm" % (y / 1000.0), (3, int(w) - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.35,
                            (160, 160, 190), 1, cv2.LINE_AA)
        # wahre Mittellinie (Simulation)
        if strecke is not None and pose is not None:
            x0, y0, psi = pose
            dx, dy = strecke.x - x0, strecke.y - y0
            vor = dx * math.cos(psi) + dy * math.sin(psi)
            re = dx * math.sin(psi) - dy * math.cos(psi)
            sel = (vor > self.yb[0]) & (vor < self.yb[1]) & (np.abs(re) < 800)
            if np.any(sel):
                u, w = self.px(re[sel], vor[sel])
                pts = np.stack([u, w], -1).astype(np.int32)
                for p in pts[::3]:
                    cv2.circle(c, tuple(p), 1, TUERKIS, -1)
        # erkannte Kanten und Mitte, auf den Boden umgerechnet
        if zeilen is not None and len(zeilen):
            ys = zeilen[:, 0].astype(float)
            for spalte, farbe in ((1, ROT), (2, ROT)):
                ok = zeilen[:, spalte] != KEINE
                if np.any(ok):
                    gx, gy = self.kamera.bild_zu_boden(zeilen[ok, spalte].astype(float), ys[ok])
                    u, w = self.px(gx, gy)
                    for uu, ww in zip(u, w):
                        if np.isfinite(uu):
                            cv2.circle(c, (int(uu), int(ww)), 2, farbe, -1)
            ok = (zeilen[:, 1] != KEINE) & (zeilen[:, 2] != KEINE)
            if np.any(ok):
                gx, gy = self.kamera.bild_zu_boden((zeilen[ok, 1] + zeilen[ok, 2]) / 2.0, ys[ok])
                u, w = self.px(gx, gy)
                pts = [(int(a), int(bb)) for a, bb in zip(u, w) if np.isfinite(a)]
                for a, bb in zip(pts[:-1], pts[1:]):
                    cv2.line(c, a, bb, GRUEN, 2)
        # Messzeilen
        if zeilen_mm is not None:
            for d in zeilen_mm:
                _, w = self.px(0, d)
                cv2.line(c, (0, int(w)), (b - 1, int(w)), ORANGE, 1)
        # Fahrzeug
        fz = fahrzeug or {"radstand_mm": 210.0, "breite_mm": 190.0, "laenge_mm": 380.0,
                          "ueberhang_hinten_mm": 80.0, "spur_mm": 166.0}
        vorn = fz["laenge_mm"] - fz["ueberhang_hinten_mm"]
        hb = fz["breite_mm"] / 2.0
        u0, w0 = self.px(-hb, vorn)
        u1, w1 = self.px(hb, -fz["ueberhang_hinten_mm"])
        cv2.rectangle(c, (int(u0), int(w0)), (int(u1), int(w1)), (230, 230, 230), 2)
        ua, wa = self.px(-fz["spur_mm"] / 2, fz["radstand_mm"])
        ub, _ = self.px(fz["spur_mm"] / 2, fz["radstand_mm"])
        cv2.line(c, (int(ua), int(wa)), (int(ub), int(wa)), (230, 230, 230), 1)
        return c


class KartenZeichner:
    """Strecke von oben mit Fahrzeug, Spur und Sichtbereich."""

    def __init__(self, welt, max_px=700):
        self.welt = welt
        k, self.f = welt.karte(max_px)        # f = Pixel pro mm
        self.basis = cv2.cvtColor(k, cv2.COLOR_GRAY2RGB)

    def px(self, x, y):
        w = self.welt
        return ((np.asarray(x) - w.xmin) * self.f, (w.ymax - np.asarray(y)) * self.f)

    def zeichne(self, pose=None, spur=None, spur_farbe=None, fahrzeug=None, sicht=None):
        c = self.basis.copy()
        if spur is not None and len(spur) > 1:
            u, v = self.px(spur[:, 0], spur[:, 1])
            pts = np.stack([u, v], -1).astype(np.int32)
            if spur_farbe is None:
                cv2.polylines(c, [pts], False, GELB, 2, cv2.LINE_AA)
            else:
                schritt = max(1, len(pts) // 400)
                for i in range(0, len(pts) - 1, schritt):
                    j = min(len(pts) - 1, i + schritt)
                    cv2.line(c, tuple(int(x) for x in pts[i]), tuple(int(x) for x in pts[j]),
                             tuple(int(x) for x in spur_farbe[i]), 2)
        if sicht is not None and pose is not None:
            x0, y0, psi = pose
            gx, gy = sicht
            X = x0 + gy * math.cos(psi) + gx * math.sin(psi)
            Y = y0 + gy * math.sin(psi) - gx * math.cos(psi)
            u, v = self.px(X, Y)
            pts = np.stack([u, v], -1).astype(np.int32)
            cv2.polylines(c, [pts], True, (120, 200, 255), 1, cv2.LINE_AA)
        if pose is not None:
            fz = fahrzeug or {"breite_mm": 190.0, "laenge_mm": 380.0, "ueberhang_hinten_mm": 80.0}
            x0, y0, psi = pose
            hb, vorn, hinten = fz["breite_mm"] / 2, fz["laenge_mm"] - fz["ueberhang_hinten_mm"], -fz["ueberhang_hinten_mm"]
            ecken = [(-hb, hinten), (hb, hinten), (hb, vorn), (-hb, vorn)]
            X = [x0 + yy * math.cos(psi) + xx * math.sin(psi) for xx, yy in ecken]
            Y = [y0 + yy * math.sin(psi) - xx * math.cos(psi) for xx, yy in ecken]
            u, v = self.px(np.array(X), np.array(Y))
            pts = np.stack([u, v], -1).astype(np.int32)
            cv2.fillPoly(c, [pts], (220, 60, 60))
            cv2.polylines(c, [pts], True, (255, 255, 255), 1, cv2.LINE_AA)
            nx, ny = self.px(x0 + vorn * math.cos(psi), y0 + vorn * math.sin(psi))
            cv2.circle(c, (int(nx), int(ny)), 3, (255, 255, 0), -1)
        return c


def sichtbereich(kamera, par=None, max_x_mm=700.0, max_y_mm=1800.0):
    """Umriss des Bodenbereichs, den die Kamera auswertet (Zeilen Y_ENDE..Y_START), auf
    +-max_x_mm seitlich und max_y_mm nach vorn begrenzt (das Fischauge sieht fast 180 Grad,
    ausgewertet wird aber nur die Spur). Autokoordinaten (mm)."""
    import cv2
    y0 = par["Y_START"] if par else 239
    y1 = par["Y_ENDE"] if par else 60
    uu, vv = np.meshgrid(np.arange(0, 320, 6.0), np.arange(y1, y0 + 1, 6.0))
    gx, gy = kamera.bild_zu_boden(uu.ravel(), vv.ravel())
    ok = np.isfinite(gx) & (np.abs(gx) <= max_x_mm) & (gy <= max_y_mm) & (gy > 0)
    if ok.sum() < 3:
        return np.zeros(0), np.zeros(0)
    pts = np.stack([gx[ok], gy[ok]], -1).astype(np.float32)
    h = cv2.convexHull(pts).reshape(-1, 2)
    return h[:, 0].astype(float), h[:, 1].astype(float)


def farbe_fuer(werte, lo, hi):
    """Werte -> Farben (blau = lo ... rot = hi) fuer die Spur auf der Karte."""
    t = np.clip((np.asarray(werte, float) - lo) / max(1e-6, hi - lo), 0, 1)
    k = cv2.applyColorMap((t * 255).astype(np.uint8).reshape(-1, 1), cv2.COLORMAP_TURBO).reshape(-1, 3)
    return k[:, ::-1]
