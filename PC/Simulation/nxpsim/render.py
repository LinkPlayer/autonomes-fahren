"""Kamerabild rendern: Strecke von oben (Welt) -> Fisheye-Bild 320 x 240, mit Licht & Stoerungen.

Alles, was am echten Auto das Bild verschlechtern kann, ist hier einstellbar:
Helligkeit, Verlauf (Fenster), Schatten, Glanzflecken, Lampenflackern, Bewegungsunschaerfe,
Rauschen, Vignette, Unschaerfe, automatische Belichtung. Boden-Textur, Stoesse und Schmutz
stecken in der Welt (strecke.Welt).
"""
import math
from dataclasses import asdict, dataclass, fields

import cv2
import numpy as np

from .kamera_modell import H, W
from .strecke import HELL_BODEN, MAT_BODEN


@dataclass
class Licht:
    """Licht & Stoerungen (0 bzw. False = aus)."""
    helligkeit: float = 1.0           # Grundhelligkeit des Raums (0.3 = dunkel, 1.5 = sehr hell)
    verlauf: float = 0.0              # Helligkeitsverlauf ueber die Strecke (Fenster), 0..1
    verlauf_richtung_grad: float = 30.0
    schatten: int = 0                 # Anzahl weicher Schatten (Personen, Tische)
    schatten_staerke: float = 0.5     # 0..1
    schatten_groesse_mm: float = 600.0
    glanz: float = 0.0                # Glanzflecken (Spiegelung von Lampen) auf der Strecke, 0..1
    glanz_anzahl: int = 2
    flackern: float = 0.0             # Lampenflackern, Anteil (0.2 = +-20 %)
    flackern_hz: float = 100.0
    belichtung_ms: float = 8.0        # Belichtungszeit (wirkt auf Flackern und Unschaerfe)
    bewegungsunschaerfe: bool = False
    rauschen: float = 2.0             # Bildrauschen (Grauwerte)
    vignette: float = 0.3             # Randabdunklung des Objektivs
    unschaerfe: float = 0.7           # Optik-Unschaerfe (Pixel)
    auto_belichtung: bool = True      # Kamera regelt Helligkeit nach (wie OpenMV-Standard)
    ziel_helligkeit: float = 110.0
    ae_tempo: float = 0.3             # Nachregeln pro Bild (0..1)
    verstaerkung: float = 1.0         # feste Verstaerkung, wenn auto_belichtung aus
    seed: int = 7
    # wirken auf die Welt (Strecke wird dafuer neu gezeichnet)
    boden_textur: float = 1.0
    stoesse: float = 1.0
    schmutz: float = 0.0

    def als_dict(self):
        return asdict(self)

    @classmethod
    def aus_dict(cls, d):
        namen = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in namen})


LICHT_VORLAGEN = {
    "normal": Licht(),
    "dunkle Halle": Licht(helligkeit=0.35, rauschen=3.0),
    "Sonne durchs Fenster": Licht(helligkeit=1.3, verlauf=0.8, schatten=4, schatten_staerke=0.6),
    "Neonlicht flackert": Licht(flackern=0.25, belichtung_ms=4.0),
    "Glanz auf der Strecke": Licht(glanz=0.8, glanz_anzahl=3),
    "verrauscht": Licht(rauschen=9.0),
    "schnell + unscharf": Licht(bewegungsunschaerfe=True, belichtung_ms=12.0),
    "Schmutz + Stoesse": Licht(schmutz=1.0, stoesse=2.0),
    "alles zusammen": Licht(helligkeit=0.6, verlauf=0.6, schatten=4, glanz=0.5, flackern=0.15,
                            rauschen=5.0, bewegungsunschaerfe=True, schmutz=0.5),
}


class KameraRenderer:
    def __init__(self, modell, welt, licht=None, ss=2):
        self.modell = modell
        self.welt = welt
        self.licht = licht or Licht()
        self.ss = ss
        bx, by = modell.bodenpunkte(ss)
        self.himmel = ~np.isfinite(bx)
        self.bx = np.nan_to_num(bx, nan=0.0).astype(np.float32)
        self.by = np.nan_to_num(by, nan=0.0).astype(np.float32)
        self.gain = self.licht.verstaerkung
        self.rng = np.random.default_rng(self.licht.seed + 1000)
        self._lichtkarte()
        self._bildfeste_effekte()

    # ------------------------------------------------------------ Vorbereitung
    def _lichtkarte(self):
        """Beleuchtung der Welt (grob, 20 mm/px): Helligkeit, Verlauf, Schatten."""
        L = self.licht
        w = self.welt
        self.lk_mm = 20.0
        b = int(math.ceil(w.b * w.mm_pro_px / self.lk_mm)) + 1
        h = int(math.ceil(w.h * w.mm_pro_px / self.lk_mm)) + 1
        karte = np.full((h, b), L.helligkeit, np.float32)
        if L.verlauf > 0:
            a = math.radians(L.verlauf_richtung_grad)
            jj, ii = np.meshgrid(np.arange(b, dtype=np.float32), np.arange(h, dtype=np.float32))
            t = jj * math.cos(a) - ii * math.sin(a)
            t = (t - t.min()) / max(1e-6, t.max() - t.min())
            karte *= 1.0 + L.verlauf * (t - 0.5)
        if L.schatten > 0:
            rng = np.random.default_rng(L.seed)
            st = w.strecke
            sch = np.zeros((h, b), np.float32)
            for _ in range(int(L.schatten)):
                i = rng.integers(0, len(st.x))
                x0 = st.x[i] + rng.normal(0, 250)
                y0 = st.y[i] + rng.normal(0, 250)
                cx = (x0 - w.xmin) / self.lk_mm
                cy = (w.ymax - y0) / self.lk_mm
                ax = L.schatten_groesse_mm / self.lk_mm * rng.uniform(0.5, 1.0)
                ay = ax * rng.uniform(0.3, 0.8)
                cv2.ellipse(sch, (int(cx), int(cy)), (int(ax), int(ay)), float(rng.uniform(0, 180)),
                            0, 360, 1.0, -1)
            sch = cv2.GaussianBlur(sch, (0, 0), max(1.0, L.schatten_groesse_mm / self.lk_mm / 6))
            karte *= 1.0 - L.schatten_staerke * np.clip(sch, 0, 1)
        self.lichtkarte = karte

    def _bildfeste_effekte(self):
        L = self.licht
        ss = self.ss
        hs, bs = H * ss, W * ss
        # Raum oberhalb des Horizonts: Wand mit leichtem Verlauf
        ii = np.arange(hs, dtype=np.float32)[:, None] / hs
        self.wand = (70.0 + 50.0 * ii) * np.ones((1, bs), np.float32)
        # Glanzflecken: fest im Bild (Spiegelung der Deckenlampen wandert mit der Kamera)
        self.glanz = np.zeros((hs, bs), np.float32)
        if L.glanz > 0:
            rng = np.random.default_rng(L.seed + 1)
            for _ in range(int(L.glanz_anzahl)):
                u = rng.uniform(0.2, 0.8) * bs
                v = rng.uniform(0.45, 0.85) * hs
                g = np.zeros((hs, bs), np.float32)
                cv2.ellipse(g, (int(u), int(v)), (int(rng.uniform(12, 30) * ss),
                                                  int(rng.uniform(5, 12) * ss)),
                            float(rng.uniform(-20, 20)), 0, 360, 1.0, -1)
                self.glanz += cv2.GaussianBlur(g, (0, 0), 6.0 * ss)
            self.glanz = np.clip(self.glanz, 0, 1) * L.glanz
        # Vignette auf der Ausgabegroesse
        jj, ii = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        r2 = ((jj - W / 2) / (W / 2)) ** 2 + ((ii - H / 2) / (W / 2)) ** 2
        self.vignette = 1.0 - L.vignette * np.clip(r2, 0, 1.6) / 1.6

    # ------------------------------------------------------------ Rendern
    def _radianz(self, pose):
        """Helligkeit der Szene (ohne Kameraeffekte) fuer eine Fahrzeugpose (x, y, psi)."""
        x0, y0, psi = pose
        c, s = math.cos(psi), math.sin(psi)
        X = x0 + self.by * c + self.bx * s
        Y = y0 + self.by * s - self.bx * c
        w = self.welt
        mx = ((X - w.xmin) / w.mm_pro_px).astype(np.float32)
        my = ((w.ymax - Y) / w.mm_pro_px).astype(np.float32)
        mx[self.himmel] = -1e5
        hell = cv2.remap(w.hell, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                         borderValue=HELL_BODEN)
        f = w.mm_pro_px / self.lk_mm
        licht = cv2.remap(self.lichtkarte, mx * f, my * f, cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)
        Lr = hell * licht
        if self.licht.glanz > 0:
            mat = cv2.remap(w.mat, mx, my, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT,
                            borderValue=MAT_BODEN)
            Lr = Lr + 230.0 * self.glanz * (mat != MAT_BODEN)
        Lr[self.himmel] = self.wand[self.himmel] * self.licht.helligkeit
        return Lr

    def render(self, pose, t_ms=0.0, pose_vorher=None):
        """Ein Kamerabild (uint8, 240 x 320). pose_vorher = Pose am Beginn der Belichtung
        (fuer Bewegungsunschaerfe)."""
        L = self.licht
        if L.bewegungsunschaerfe and pose_vorher is not None:
            acc = None
            for k in range(3):
                a = k / 2.0
                p = tuple(pv + a * (pn - pv) for pv, pn in zip(pose_vorher, pose))
                r = self._radianz(p)
                acc = r if acc is None else acc + r
            Lr = acc / 3.0
        else:
            Lr = self._radianz(pose)

        # Flackern: Mittelwert von 1 + a*sin(2 pi f t) ueber die Belichtungszeit
        if L.flackern > 0:
            f = L.flackern_hz
            e = max(0.1, L.belichtung_ms) / 1000.0
            t = t_ms / 1000.0
            m = (math.cos(2 * math.pi * f * (t - e)) - math.cos(2 * math.pi * f * t)) / (2 * math.pi * f * e)
            Lr = Lr * (1.0 + L.flackern * m)

        img = cv2.resize(Lr, (W, H), interpolation=cv2.INTER_AREA) if self.ss > 1 else Lr
        if L.unschaerfe > 0:
            img = cv2.GaussianBlur(img, (0, 0), L.unschaerfe)
        img = img * self.vignette

        gain = self.gain if L.auto_belichtung else L.verstaerkung
        img = img * gain
        if L.rauschen > 0:
            sigma = np.sqrt(L.rauschen ** 2 * max(gain, 0.3) + 0.04 * max(gain, 0.3) * np.clip(img, 0, 255))
            img = img + self.rng.normal(0.0, 1.0, img.shape).astype(np.float32) * sigma
        out = np.clip(img, 0, 255).astype(np.uint8)

        if L.auto_belichtung:   # fuers naechste Bild nachregeln (Boden-Bereich zaehlt)
            mittel = float(out[H // 3:, :].mean()) + 1.0
            self.gain *= (L.ziel_helligkeit / mittel) ** L.ae_tempo
            self.gain = min(max(self.gain, 0.2), 8.0)
        return out
