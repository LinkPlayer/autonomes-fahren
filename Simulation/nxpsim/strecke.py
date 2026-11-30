"""Strecken-Baukasten fuer die Simulation.

Eine Strecke ist eine Folge von Teilen (wie die echten Streckenteile):
    ["gerade", laenge_mm]
    ["kurve", radius_mm, winkel_grad]     (+ = links, - = rechts; Radius bis zur Mittellinie)
    ["welle", laenge_mm, amplitude_mm, wellenlaenge_mm]   (Spur schwingt seitlich hin und her)
Masse laut NXP-Cup-Regeln: 55 cm breit, weiss, 2 cm schwarze Randlinie, Kreuzungen 90/45 Grad.
Kreuzungen entstehen von selbst, wenn sich die Strecke kreuzt (z. B. bei der "8").

Koordinaten: Welt in mm, X nach rechts (Osten), Y nach oben (Norden),
Richtung psi in rad gegen den Uhrzeigersinn ab +X.
"""
import json
import math
from dataclasses import dataclass

import cv2
import numpy as np

SPURBREITE_MM = 550.0
LINIE_MM = 20.0

# Helligkeit der Materialien (0..255) bei Normallicht
HELL_WEISS = 215.0
HELL_SCHWARZ = 32.0
HELL_BODEN = 105.0
HELL_STOSS = 165.0

# Materialnummern in der Materialkarte
MAT_BODEN, MAT_WEISS, MAT_SCHWARZ = 0, 1, 2

# Streckenteile, ausgemessen im Bild der Beispielstrecke im Regelwerk 2026/27 (Massstab: Spur-
# breite 55 cm). Bitte an echten Teilen nachmessen und nur hier aendern.
KURVE_R_MM = 475.0        # Mittellinie; innen ca. 20 cm, aussen ca. 75 cm
KURVE_GRAD = 45.0         # zwei Teile = 90 Grad
GERADE_MM = 750.0
KREUZUNG_MM = 750.0       # quadratisches Kreuzungsteil
WELLE_MM = 1500.0         # "Wellen"-Stueck: Spur schwingt seitlich
WELLE_AMPL_MM = 45.0
WELLE_LAMBDA_MM = 750.0
# Start-/Ziellinie laut Bild: gestrichelte Querlinie in der Spurmitte (2 Striche, Luecke dazwischen)
STRICH_LAENGE_MM = 110.0
STRICH_DICKE_MM = 30.0
STRICH_LUECKE_MM = 50.0


def _kurven(n, radius=KURVE_R_MM, grad=KURVE_GRAD):
    return [["kurve", radius, grad]] * n


def vorlage(name):
    """Fertige Strecken. Rueckgabe: dict fuer Strecke.aus_dict()."""
    R = KURVE_R_MM
    if name == "oval":      # Meilenstein "0": 2 Geraden + 8 Kurven a 45 Grad (Paket "Size S")
        teile = [["gerade", GERADE_MM]] + _kurven(4) + [["gerade", GERADE_MM]] + _kurven(4)
        return {"name": "oval", "titel": "Oval (Meilenstein 0)", "teile": teile,
                "start": [0.0, 0.0, 0.0]}
    if name == "acht":      # Meilenstein "8": 90-Grad-Kreuzung, 12 Kurven a 45 Grad (Paket "Size M")
        # Mittelpunkt der Kreuzung bei (0,0); jede Schleife: Gerade R, 270 Grad, Gerade R
        teile = ([["gerade", R]] + _kurven(6) + [["gerade", 2 * R]] +
                 [["kurve", R, -KURVE_GRAD]] * 6 + [["gerade", R]])
        return {"name": "acht", "titel": "Acht mit 90-Grad-Kreuzung (Meilenstein 8)",
                "teile": teile, "start": [0.0, 0.0, math.radians(45.0)], "start_s_mm": 300.0}
    if name == "kurs":      # gemischter Kurs: Spurwechsel (S-Kurve), Kehren, lange Gerade
        L, Rk = _kurven, [["kurve", R, -KURVE_GRAD]]
        teile = ([["gerade", 1500.0]] + L(2) + [["gerade", 400.0]] + Rk * 2 +   # S nach links
                 [["gerade", 600.0]] + L(4) +                                     # Kehre 180
                 [["gerade", 800.0]] + L(2) + [["gerade", 400.0]] + Rk * 2 +      # S
                 [["gerade", 800.0]] + L(4))                                      # Kehre 180
        return {"name": "kurs", "titel": "Gemischter Kurs (S-Kurven, Kehren)", "teile": teile,
                "start": [0.0, 0.0, 0.0], "schliessen": True}
    if name == "beispiel":  # Beispielstrecke aus dem Regelwerk 2026/27 (Bild auf Seite 10)
        G = lambda n=1: [["gerade", GERADE_MM]] * n        # einzelne Teile wie in echt
        KL = _kurven(2)                                    # 90 Grad links
        KR = [["kurve", R, -KURVE_GRAD]] * 2               # 90 Grad rechts
        X = [["gerade", KREUZUNG_MM]]
        W = [["welle", WELLE_MM, WELLE_AMPL_MM, WELLE_LAMBDA_MM]]
        # Start: obere Gerade (Fahrtrichtung nach links), dann gegen den Uhrzeigersinn um die
        # linke Schleife, S-Kurve, ueber die Kreuzung, rechte Schleife im Uhrzeigersinn mit
        # S-Kurven und Welle, senkrecht ueber die Kreuzung zurueck.
        teile = (G(3) + KL + G(2) + KL + G(1) + KL + KR + G(1) + X + KL + KR + G(2) + KR + G(2) +
                 KR + KL + KR + W + KR + G(2) + X + G(1) + KL)
        return {"name": "beispiel", "titel": "Beispielstrecke Regelwerk 2026/27 (ca. 7 x 4 m)",
                "teile": teile, "start": [0.0, 0.0, math.pi], "start_s_mm": 300.0,
                "startlinie_s_mm": 950.0}
    if name == "gerade":    # Testgerade
        return {"name": "gerade", "titel": "Testgerade 8 m", "teile": [["gerade", 8000.0]],
                "start": [0.0, 0.0, 0.0], "geschlossen": False}
    if name == "kreis":     # konstante Kurve
        return {"name": "kreis", "titel": "Kreis R 0,6 m", "teile": _kurven(8),
                "start": [0.0, 0.0, 0.0]}
    raise ValueError("unbekannte Strecke: %s (bekannt: %s)" % (name, ", ".join(VORLAGEN)))


VORLAGEN = ["oval", "acht", "kurs", "beispiel", "kreis", "gerade"]


@dataclass
class Naechster:
    s: float          # Bogenlaenge auf der Mittellinie (mm)
    e: float          # seitlicher Abstand, + = links der Mittellinie (mm)
    idx: int
    psi: float        # Richtung der Mittellinie (rad)
    kappa: float      # Kruemmung (1/mm, + = links)


class Strecke:
    def __init__(self, name="strecke", teile=None, start=(0.0, 0.0, 0.0), geschlossen=True,
                 titel=None, ds=5.0, stoesse=True, startlinie=False, schliessen=False,
                 start_s_mm=0.0, startlinie_s_mm=None, **_rest):
        self.name = name
        self.titel = titel or name
        self.teile = [list(t) for t in (teile or [])]
        self.start = tuple(start)
        self.geschlossen = geschlossen
        self.stoesse = stoesse
        self.startlinie = startlinie
        self.start_s_mm = float(start_s_mm)
        # Start-/Ziellinie: Position auf der Mittellinie (None = keine Linie)
        if startlinie_s_mm is None and startlinie:
            startlinie_s_mm = self.start_s_mm + 400.0
        self.startlinie_s_mm = None if startlinie_s_mm is None else float(startlinie_s_mm)
        if schliessen:
            self._schliessen()
        self._mittellinie(ds)

    # -------------------------------------------------------------- Aufbau
    @classmethod
    def aus_dict(cls, d):
        return cls(**d)

    @classmethod
    def vorlage(cls, name):
        return cls.aus_dict(vorlage(name))

    @classmethod
    def laden(cls, pfad):
        with open(pfad, encoding="utf-8") as f:
            return cls.aus_dict(json.load(f))

    def als_dict(self):
        return {"name": self.name, "titel": self.titel, "teile": self.teile,
                "start": list(self.start), "geschlossen": self.geschlossen,
                "stoesse": self.stoesse, "startlinie": self.startlinie,
                "start_s_mm": self.start_s_mm, "startlinie_s_mm": self.startlinie_s_mm}

    def _endpose(self, teile):
        x, y, p = self.start
        for t in teile:
            if t[0] in ("gerade", "welle"):
                x += t[1] * math.cos(p)
                y += t[1] * math.sin(p)
            else:
                r, w = t[1], math.radians(t[2])
                sgn = 1.0 if w > 0 else -1.0
                cx, cy = x - sgn * r * math.sin(p), y + sgn * r * math.cos(p)
                p += w
                x, y = cx + sgn * r * math.sin(p), cy - sgn * r * math.cos(p)
        return x, y, p

    def _schliessen(self):
        """Passt die Geraden so an, dass die Strecke genau schliesst (nur Laengen)."""
        idx = [i for i, t in enumerate(self.teile) if t[0] == "gerade"]
        for _ in range(50):
            x, y, _p = self._endpose(self.teile)
            ex, ey = x - self.start[0], y - self.start[1]
            if math.hypot(ex, ey) < 0.01:
                break
            # numerische Jacobi-Matrix der Endposition nach den Geradenlaengen
            J = []
            for i in idx:
                t2 = [list(t) for t in self.teile]
                t2[i][1] += 1.0
                x2, y2, _ = self._endpose(t2)
                J.append([x2 - x, y2 - y])
            J = np.array(J).T
            d = -np.linalg.lstsq(J, np.array([ex, ey]), rcond=None)[0]
            for k, i in enumerate(idx):
                self.teile[i][1] = max(100.0, self.teile[i][1] + d[k])

    def _mittellinie(self, ds):
        xs, ys, ps, ks, seg = [], [], [], [], []
        x, y, p = self.start
        self.teil_grenzen = [0.0]          # s am Anfang jedes Teils
        s_ges = 0.0
        for i, t in enumerate(self.teile):
            if t[0] == "welle":
                # gerade Grundlinie + seitliche Sinus-Auslenkung (endet wieder bei 0)
                L, A, lam = float(t[1]), float(t[2]), float(t[3])
                n = max(1, int(math.ceil(L / ds)))
                h = L / n
                c, sn = math.cos(p), math.sin(p)
                for k in range(n):
                    u = k * h
                    o = -A * math.sin(2 * math.pi * u / lam)
                    do = -A * 2 * math.pi / lam * math.cos(2 * math.pi * u / lam)
                    dd = -A * (2 * math.pi / lam) ** 2 * math.sin(2 * math.pi * u / lam)
                    xs.append(x + u * c - o * sn)
                    ys.append(y + u * sn + o * c)
                    ps.append(p + math.atan(do))
                    ks.append(dd / (1 + do * do) ** 1.5)
                    seg.append(i)
                x += L * c
                y += L * sn
                s_ges += L
                self.teil_grenzen.append(s_ges)
                continue
            if t[0] == "gerade":
                L, kappa = float(t[1]), 0.0
            elif t[0] == "kurve":
                L = abs(math.radians(t[2])) * t[1]
                kappa = (1.0 if t[2] > 0 else -1.0) / t[1]
            else:
                raise ValueError("unbekanntes Streckenteil: %r" % (t,))
            n = max(1, int(math.ceil(L / ds)))
            h = L / n
            for _ in range(n):
                xs.append(x)
                ys.append(y)
                ps.append(p)
                ks.append(kappa)
                seg.append(i)
                if kappa == 0.0:
                    x += h * math.cos(p)
                    y += h * math.sin(p)
                else:   # exakter Kreisbogen
                    dp = h * kappa
                    x += (math.sin(p + dp) - math.sin(p)) / kappa
                    y += (-math.cos(p + dp) + math.cos(p)) / kappa
                    p += dp
            s_ges += L
            self.teil_grenzen.append(s_ges)
        if not self.geschlossen:
            xs.append(x)
            ys.append(y)
            ps.append(p)
            ks.append(0.0)
            seg.append(len(self.teile) - 1)
        self.x = np.array(xs)
        self.y = np.array(ys)
        self.psi = np.array(ps)
        self.kappa = np.array(ks)
        self.seg = np.array(seg)
        d = np.hypot(np.diff(self.x), np.diff(self.y))
        self.s = np.concatenate([[0.0], np.cumsum(d)])
        self.laenge = float(s_ges)
        self.schliessfehler_mm = float(math.hypot(x - self.start[0], y - self.start[1])) \
            if self.geschlossen else 0.0

    # -------------------------------------------------------------- Abfragen
    def punkt(self, s):
        """(x, y, psi) auf der Mittellinie bei Bogenlaenge s (mm)."""
        if self.geschlossen:
            s = s % self.laenge
        else:
            s = min(max(s, 0.0), self.s[-1])
        i = int(np.searchsorted(self.s, s, side="right") - 1)
        i = min(max(i, 0), len(self.s) - 1)
        rest = s - self.s[i]
        p, k = self.psi[i], self.kappa[i]
        if k == 0.0:
            return self.x[i] + rest * math.cos(p), self.y[i] + rest * math.sin(p), p
        dp = rest * k
        return (self.x[i] + (math.sin(p + dp) - math.sin(p)) / k,
                self.y[i] + (-math.cos(p + dp) + math.cos(p)) / k, p + dp)

    def naechster(self, x, y, idx_hint=None, fenster=300):
        """Naechster Punkt der Mittellinie. Mit idx_hint wird nur in der Naehe gesucht
        (wichtig an der Kreuzung der 8, wo zwei Aeste nah beieinander liegen)."""
        n = len(self.x)
        if idx_hint is None:
            idx = np.arange(n)
        else:
            idx = (np.arange(idx_hint - fenster, idx_hint + fenster + 1))
            idx = idx % n if self.geschlossen else idx[(idx >= 0) & (idx < n)]
        d2 = (self.x[idx] - x) ** 2 + (self.y[idx] - y) ** 2
        i = int(idx[int(np.argmin(d2))])
        p = self.psi[i]
        # Projektion auf die Tangente fuer genaueres s und e
        dx, dy = x - self.x[i], y - self.y[i]
        laengs = dx * math.cos(p) + dy * math.sin(p)
        e = -dx * math.sin(p) + dy * math.cos(p)
        s = self.s[i] + laengs
        if self.geschlossen:
            s %= self.laenge
        return Naechster(s=s, e=e, idx=i, psi=p, kappa=self.kappa[i])

    def grenzen(self, rand=1500.0):
        return (float(self.x.min() - rand), float(self.y.min() - rand),
                float(self.x.max() + rand), float(self.y.max() + rand))

    # -------------------------------------------------------------- Bild der Welt
    def welt(self, mm_pro_px=None, rand=1600.0, seed=1, boden_textur=1.0, stoss_staerke=1.0,
             schmutz=0.0):
        """Zeichnet die Welt von oben: Helligkeit (float32) + Materialkarte (uint8)."""
        xmin, ymin, xmax, ymax = self.grenzen(rand)
        if mm_pro_px is None:   # grosse Strecken etwas groeber, damit der Speicher reicht
            flaeche = (xmax - xmin) * (ymax - ymin)
            mm_pro_px = 2.0 if flaeche / 4.0 < 3.5e7 else 3.0
        return Welt(self, xmin, ymin, xmax, ymax, mm_pro_px, seed, boden_textur, stoss_staerke,
                    schmutz)


class Welt:
    """Bild der Strecke von oben (fuer das Kamera-Rendering und die Karte)."""

    def __init__(self, strecke, xmin, ymin, xmax, ymax, mm_pro_px, seed, boden_textur,
                 stoss_staerke, schmutz):
        self.strecke = strecke
        self.xmin, self.ymax = xmin, ymax
        self.mm_pro_px = mm_pro_px
        self.b = int(math.ceil((xmax - xmin) / mm_pro_px))
        self.h = int(math.ceil((ymax - ymin) / mm_pro_px))
        rng = np.random.default_rng(seed)

        # Boden: Grundhelligkeit + grobe Flecken + feines Korn (fest in der Welt verankert,
        # damit die Geschwindigkeitsschaetzung aus dem Bild in der Simulation funktioniert)
        hell = np.full((self.h, self.b), HELL_BODEN, np.float32)
        for skala, amp in ((400.0, 10.0), (60.0, 7.0), (12.0, 6.0)):
            kb = max(2, int(self.b * mm_pro_px / skala))
            kh = max(2, int(self.h * mm_pro_px / skala))
            r = rng.normal(0.0, 1.0, (kh, kb)).astype(np.float32)
            hell += boden_textur * amp * cv2.resize(r, (self.b, self.h), interpolation=cv2.INTER_CUBIC)
        mat = np.zeros((self.h, self.b), np.uint8)

        st = strecke
        pts = self._px(st.x, st.y)
        geschl = st.geschlossen
        SH = 4  # Unterpixel-Genauigkeit fuer cv2
        p_int = np.round(pts * (1 << SH)).astype(np.int32).reshape(-1, 1, 2)
        breit = int(round(SPURBREITE_MM / mm_pro_px))
        innen = int(round((SPURBREITE_MM - 2 * LINIE_MM) / mm_pro_px))
        maske_s = np.zeros((self.h, self.b), np.uint8)
        maske_w = np.zeros((self.h, self.b), np.uint8)
        cv2.polylines(maske_s, [p_int], geschl, 255, breit, cv2.LINE_AA, SH)
        cv2.polylines(maske_w, [p_int], geschl, 255, innen, cv2.LINE_AA, SH)
        a_s = maske_s.astype(np.float32) / 255.0
        a_w = maske_w.astype(np.float32) / 255.0
        hell = hell * (1 - a_s) + HELL_SCHWARZ * a_s
        hell = hell * (1 - a_w) + HELL_WEISS * a_w
        mat[maske_s > 127] = MAT_SCHWARZ
        mat[maske_w > 127] = MAT_WEISS

        # Stoesse zwischen den Streckenteilen (duenne graue Linie quer ueber die Spur)
        if st.stoesse and stoss_staerke > 0:
            st_bild = np.zeros((self.h, self.b), np.uint8)
            for s0 in st.teil_grenzen[1:-1] + ([0.0] if geschl else []):
                x, y, p = st.punkt(s0)
                hb = (SPURBREITE_MM / 2 - LINIE_MM)
                a = self._px(np.array([x - hb * math.sin(p), x + hb * math.sin(p)]),
                             np.array([y + hb * math.cos(p), y - hb * math.cos(p)]))
                a = np.round(a * (1 << SH)).astype(np.int32)
                cv2.line(st_bild, tuple(a[0]), tuple(a[1]), 255, max(1, int(round(2.0 / mm_pro_px))),
                         cv2.LINE_AA, SH)
            alpha = st_bild.astype(np.float32) / 255.0 * min(1.0, stoss_staerke)
            hell = hell * (1 - alpha) + HELL_STOSS * alpha

        # Start-/Ziellinie: gestrichelte Querlinie in der Spurmitte (wie im Bild im Regelwerk)
        if st.startlinie_s_mm is not None:
            x, y, p = st.punkt(st.startlinie_s_mm)
            nx, ny = -math.sin(p), math.cos(p)            # nach links
            sl = np.zeros((self.h, self.b), np.uint8)
            d = max(1, int(round(STRICH_DICKE_MM / mm_pro_px)))
            for vz in (-1.0, 1.0):
                o0 = vz * STRICH_LUECKE_MM / 2
                o1 = vz * (STRICH_LUECKE_MM / 2 + STRICH_LAENGE_MM)
                a = self._px(np.array([x + o0 * nx, x + o1 * nx]), np.array([y + o0 * ny, y + o1 * ny]))
                a = np.round(a * (1 << SH)).astype(np.int32)
                cv2.line(sl, tuple(a[0]), tuple(a[1]), 255, d, cv2.LINE_AA, SH)
            al = sl.astype(np.float32) / 255.0
            hell = hell * (1 - al) + HELL_SCHWARZ * al
            mat[sl > 127] = MAT_SCHWARZ

        # Schmutz/Abrieb auf der weissen Flaeche
        if schmutz > 0:
            n = int(schmutz * self.b * self.h * mm_pro_px ** 2 / 4e5)
            fl = np.zeros((self.h, self.b), np.float32)
            xs = rng.integers(0, self.b, n)
            ys = rng.integers(0, self.h, n)
            for x0, y0 in zip(xs, ys):
                r = int(rng.uniform(3, 25) / mm_pro_px) + 1
                cv2.circle(fl, (int(x0), int(y0)), r, float(rng.uniform(15, 50)), -1, cv2.LINE_AA)
            fl = cv2.GaussianBlur(fl, (0, 0), 1.5)
            hell = hell - fl * (mat == MAT_WEISS)

        self.hell = np.clip(hell, 0, 255).astype(np.float32)
        self.mat = mat

    def _px(self, x, y):
        """Welt (mm) -> Pixel im Weltbild (Spalte, Zeile) als float."""
        return np.stack([(np.asarray(x) - self.xmin) / self.mm_pro_px,
                         (self.ymax - np.asarray(y)) / self.mm_pro_px], axis=-1)

    def px(self, x, y):
        return self._px(x, y)

    def karte(self, max_px=900):
        """Verkleinertes Bild (uint8) fuer die Kartenansicht + Massstab (px pro mm)."""
        f = min(1.0, max_px / max(self.b, self.h))
        k = cv2.resize(self.hell, (int(self.b * f), int(self.h * f)), interpolation=cv2.INTER_AREA)
        return np.clip(k, 0, 255).astype(np.uint8), f / self.mm_pro_px
