"""Fahrzeugmodell: Carten M210R (1:10 M-Chassis, Allrad) mit Servo, Lenkungsspiel,
Reifenhaftung, durchdrehenden Raedern und simulierten Sensoren.

Modell: Einspurmodell ("Fahrrad-Modell") mit Reifenkraeften, die bei grossem
Schraeglaufwinkel saettigen (Rutschen), Reibungskreis (Gas kostet Seitenhaftung),
Raddrehzahl getrennt von der Fahrgeschwindigkeit (Durchdrehen beim Gasgeben).
Bei sehr kleiner Geschwindigkeit wird auf das einfache kinematische Modell umgeschaltet.

Eingaenge: Servo-Puls und ESC-Puls in us (genau das, was der K64 ausgibt).
Die "wahren" Werte des Autos (z. B. echte Servo-Mitte) stehen hier und koennen von
car_config.h abweichen - so sieht man in der Simulation, was falsche Einstellungen bewirken.
"""
import math
from dataclasses import asdict, dataclass, fields

import numpy as np

G = 9.81


@dataclass
class FahrzeugParameter:
    # Geometrie (Hersteller: Radstand 208-210 mm, Spur 166 mm, Reifen 55 mm)
    radstand_mm: float = 210.0
    spur_mm: float = 166.0
    breite_mm: float = 190.0
    laenge_mm: float = 380.0
    ueberhang_hinten_mm: float = 80.0     # Heck hinter der Hinterachse (nur fuers Zeichnen)
    reifen_d_mm: float = 55.0
    masse_kg: float = 1.4
    schwerpunkt_vorn: float = 0.5         # Anteil des Gewichts auf der Vorderachse
    # Lenkung
    lenk_max_grad: float = 35.0           # maximaler Radeinschlag (Dylan 30.11.: ca. 35 Grad je Seite, Geodreieck)
    # Servo (Dylan 03.12., SERVO-KAL): Anschlaege 1780 us links / 930 us rechts
    servo_mitte_us: float = 1355.0        # WAHRE Mitte (kann von car_config.h abweichen) = Mitte der Anschlaege
    servo_us_pro_grad: float = 850.0 / 70.0  # 1780-930 us fuer 2 x 35 Grad (Annahme: Anschlag = lenk_max_grad)
    servo_richtung: int = -1              # -1: groessere Pulse lenken nach LINKS (so ist es bei Otto)
    servo_grad_pro_s: float = 450.0       # Stellgeschwindigkeit (am Rad)
    lenkungsspiel_grad: float = 6.0       # Spiel am Rad gesamt (3 mm am Reifenrand ~ 6 Grad)
    spiel_art: str = "nachgeben"          # "nachgeben": Seitenkraft drueckt das Rad im Spiel
                                          #   Richtung geradeaus, auf Geraden wandert es leicht
                                          # "totzone": klassisches Umkehrspiel im Servo-Gestaenge
    # Reifen
    grip: float = 1.0                     # Reibwert mu (Haftung), 0.6 = rutschig, 1.2 = sehr griffig
    schraeglauf_steif: float = 60.0       # Seitensteifigkeit je Achse (N/rad)
    hinten_steif_faktor: float = 1.3      # Hinterachse steifer/griffiger -> Auto untersteuert
    hinten_grip_faktor: float = 1.1       #   (typische Abstimmung bei RC-Tourenwagen)
    laengs_steif: float = 8.0             # Laengssteifigkeit (Kraft/Gewicht pro Schlupf)
    # Antrieb (ESC + Motor)
    esc_neutral_us: float = 1000.0        # WAHRE Nullstellung: Pulsar B-30 ist ein Flugregler (1000 = aus)
    esc_mit_bremse: bool = False          # Flugregler: kuerzere Pulse = aus (keine Bremse, kein Rueckwaerts)
    esc_richtung: int = 1                 # +1: vorwaerts = laengere Pulse
    esc_totzone_us: float = 30.0          # Totzone des Reglers um Neutral
    esc_voll_us: float = 500.0            # Abstand zu Neutral fuer Vollgas
    v_max_mps: float = 10.0               # Leerlauf-Hoechstgeschwindigkeit bei Vollgas
    zugkraft_n: float = 30.0              # Motorkraft am Rad bei Stillstand und Vollgas
    bremskraft_n: float = 12.0            # Bremse (Puls in Rueckwaerts-Richtung)
    rollwiderstand_n: float = 0.8
    luft_n_pro_mps2: float = 0.03
    rad_traegheit_kg: float = 0.12        # Drehmasse von Raedern/Antrieb (als Masse)
    # Sensoren
    gyro_rauschen_gps: float = 0.15       # Grad/s (Effektivwert je Messung)
    gyro_offset_gps: float = 0.4          # Nullpunktfehler
    hall_pulse_pro_umdrehung: int = 4
    seed: int = 3

    def als_dict(self):
        return asdict(self)

    @classmethod
    def aus_dict(cls, d):
        namen = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in namen})


class Fahrzeug:
    """Zustand im Schwerpunkt; pose_hinterachse() liefert die Pose fuer die Kamera."""

    def __init__(self, p=None, x=0.0, y=0.0, psi=0.0):
        self.p = p or FahrzeugParameter()
        self.rng = np.random.default_rng(self.p.seed)
        self.reset(x, y, psi)

    def reset(self, x_hinterachse=0.0, y_hinterachse=0.0, psi=0.0):
        P = self.p
        self.b = P.radstand_mm / 1000.0 * P.schwerpunkt_vorn          # Schwerpunkt -> Hinterachse
        self.a = P.radstand_mm / 1000.0 - self.b                      # Schwerpunkt -> Vorderachse
        self.psi = psi
        self.X = x_hinterachse / 1000.0 + self.b * math.cos(psi)       # m
        self.Y = y_hinterachse / 1000.0 + self.b * math.sin(psi)
        self.vx = 0.0          # m/s (Fahrzeug-Laengsrichtung)
        self.vy = 0.0          # m/s (quer, + = links)
        self.r = 0.0           # Gierrate rad/s (+ = links)
        self.v_rad = 0.0       # Umfangsgeschwindigkeit der Raeder (m/s)
        self.servo_grad = 0.0  # Stellung des Servos (am Rad gemessen, + = rechts)
        self.rad_grad = 0.0    # wahrer Radeinschlag (+ = rechts)
        self.servo_us = P.servo_mitte_us
        self.esc_us = P.esc_neutral_us
        self.weg_m = 0.0
        self.hall_zaehler = 0
        self._hall_rest = 0.0
        self.ax = 0.0
        self.ay = 0.0
        self.schlupf = 0.0
        self.rutscht = False
        self.gas = 0.0
        self._fyf = 0.0        # Seitenkraft vorn (N, + = links) aus dem letzten Schritt
        self._wandern = 0.0    # langsames Wandern des Rades im Spiel (-1..1)

    # ------------------------------------------------------------ Hilfen
    def pose_hinterachse(self):
        """(x_mm, y_mm, psi) der Hinterachsmitte - Bezugspunkt der Kamera."""
        return ((self.X - self.b * math.cos(self.psi)) * 1000.0,
                (self.Y - self.b * math.sin(self.psi)) * 1000.0, self.psi)

    def geschwindigkeit(self):
        return math.hypot(self.vx, self.vy)

    def _servo_soll_grad(self):
        P = self.p
        g = (self.servo_us - P.servo_mitte_us) / P.servo_us_pro_grad * P.servo_richtung
        return max(-P.lenk_max_grad, min(P.lenk_max_grad, g))

    def _gas(self):
        """ESC-Puls -> Gas 0..1 (vorwaerts) bzw. -1..0 (Bremse)."""
        P = self.p
        d = (self.esc_us - P.esc_neutral_us) * P.esc_richtung
        if abs(d) <= P.esc_totzone_us or (d < 0 and not P.esc_mit_bremse):
            return 0.0
        g = (abs(d) - P.esc_totzone_us) / max(1.0, P.esc_voll_us - P.esc_totzone_us)
        return math.copysign(min(1.0, g), d)

    # ------------------------------------------------------------ Simulation
    def schritt(self, dt):
        """Ein Zeitschritt (s). Servo-/ESC-Puls vorher in servo_us/esc_us setzen."""
        P = self.p
        # --- Servo: faehrt mit begrenzter Geschwindigkeit auf die Sollstellung
        soll = self._servo_soll_grad()
        d = soll - self.servo_grad
        maxd = P.servo_grad_pro_s * dt
        self.servo_grad += max(-maxd, min(maxd, d))
        # --- Lenkungsspiel
        halb = P.lenkungsspiel_grad / 2.0
        if halb <= 0:
            self.rad_grad = self.servo_grad
        elif P.spiel_art == "totzone":
            # Umkehrspiel: Rad bleibt im Spielband, Rueckstellkraft zieht Richtung gerade
            lo, hi = self.servo_grad - halb, self.servo_grad + halb
            w = min(max(self.rad_grad, lo), hi)
            if self.vx > 0.3:
                w += (min(max(0.0, lo), hi) - w) * min(1.0, dt / 0.08)
                w += self.rng.normal(0.0, 0.15) * halb * math.sqrt(dt / 0.01)
            self.rad_grad = min(max(w, lo), hi)
        else:
            # Nachgeben unter Last: Servo nimmt das Rad direkt mit, aber die Seitenkraft des
            # Reifens (Rueckstellmoment) drueckt es im Spiel Richtung geradeaus; dazu ein
            # langsames Wandern (Zeitkonstante 0,3 s) durch Unebenheiten.
            f_ref = 0.5 * P.grip * P.masse_kg * G * P.schwerpunkt_vorn
            nachgeben = halb * math.tanh(self._fyf / max(0.1, f_ref))
            if self.vx > 0.3:
                k = dt / 0.3
                self._wandern += -self._wandern * k + self.rng.normal(0.0, 1.0) * math.sqrt(2 * k) * 0.35
            w = self.servo_grad + nachgeben + halb * 0.6 * self._wandern
            self.rad_grad = min(max(w, self.servo_grad - halb), self.servo_grad + halb)
        delta = -math.radians(self.rad_grad)    # Modell: + = links

        # --- Antrieb
        gas = self._gas()
        self.gas = gas
        m = P.masse_kg
        N = m * G
        mu = P.grip
        if gas > 0:
            f_motor = P.zugkraft_n * (gas - self.v_rad / P.v_max_mps)
            f_motor = max(0.0, f_motor)                      # Teilgas: Freilauf, keine Bremse
        elif gas < 0 and self.v_rad > 0.05:
            f_motor = -P.bremskraft_n * (-gas)
        else:
            f_motor = 0.0

        vx = self.vx
        if vx < 0.3:
            # ---------- langsam: kinematisches Modell, kein Rutschen
            f_x = f_motor - P.rollwiderstand_n * (1 if vx > 0.01 else 0)
            f_x = max(-mu * N, min(mu * N, f_x))
            acc = f_x / (m + P.rad_traegheit_kg)
            if self.vx <= 0.0 and acc < 0:
                acc = 0.0
            self.vx = max(0.0, self.vx + acc * dt)
            self.v_rad = self.vx
            L = self.a + self.b
            self.r = self.vx * math.tan(delta) / L
            self.vy = self.b * self.r
            self.ax, self.ay = acc, self.vx * self.r
            self.schlupf = 0.0
            self.rutscht = False
            self._fyf = 0.0
        else:
            # ---------- dynamisches Einspurmodell
            Nf = N * P.schwerpunkt_vorn
            Nr = N - Nf
            # Laengsschlupf (Allrad: alle Raeder gleich)
            s = (self.v_rad - vx) / max(vx, 0.5)
            self.schlupf = s
            f_x = mu * N * math.tanh(P.laengs_steif * s / max(mu, 0.05))
            # Raddrehzahl
            f_roll = P.rollwiderstand_n + P.luft_n_pro_mps2 * vx * vx
            dvr = (f_motor - f_x) / P.rad_traegheit_kg
            self.v_rad = max(0.0, self.v_rad + dvr * dt)
            # Reibungskreis: Laengskraft kostet Seitenhaftung
            fxf, fxr = 0.5 * f_x, 0.5 * f_x
            mu_r = mu * P.hinten_grip_faktor
            ymax_f = math.sqrt(max(1e-6, (mu * Nf) ** 2 - fxf ** 2))
            ymax_r = math.sqrt(max(1e-6, (mu_r * Nr) ** 2 - fxr ** 2))
            af = delta - math.atan2(self.vy + self.a * self.r, vx)
            ar = -math.atan2(self.vy - self.b * self.r, vx)
            C = P.schraeglauf_steif
            fyf = ymax_f * math.tanh(C * af / ymax_f)
            self._fyf = fyf
            Cr = C * P.hinten_steif_faktor
            fyr = ymax_r * math.tanh(Cr * ar / ymax_r)
            self.rutscht = (abs(C * af) > 0.9 * ymax_f) or (abs(Cr * ar) > 0.9 * ymax_r) or abs(s) > 0.15
            cd, sd = math.cos(delta), math.sin(delta)
            Fx = fxf * cd - fyf * sd + fxr - f_roll
            Fy = fxf * sd + fyf * cd + fyr
            Mz = self.a * (fxf * sd + fyf * cd) - self.b * fyr
            Iz = m * ((P.laenge_mm / 1000.0) ** 2 + (P.breite_mm / 1000.0) ** 2) / 12.0
            ax = Fx / m + self.vy * self.r
            ay = Fy / m - self.vx * self.r
            self.vx += ax * dt
            self.vy += ay * dt
            self.r += Mz / Iz * dt
            self.ax, self.ay = Fx / m, Fy / m
            if self.vx < 0.0:
                self.vx = 0.0

        # --- Position (Schwerpunkt)
        c, s_ = math.cos(self.psi), math.sin(self.psi)
        self.X += (self.vx * c - self.vy * s_) * dt
        self.Y += (self.vx * s_ + self.vy * c) * dt
        self.psi += self.r * dt
        self.weg_m += self.vx * dt
        # --- Hall-Sensor: Pulse aus dem Radweg
        umfang = math.pi * P.reifen_d_mm / 1000.0
        self._hall_rest += self.v_rad * dt / umfang * P.hall_pulse_pro_umdrehung
        n = int(self._hall_rest)
        self.hall_zaehler += n
        self._hall_rest -= n

    def sensoren(self):
        """Was ein Gyro und die Hall-Sensoren messen wuerden (fuer spaetere Firmware)."""
        P = self.p
        return {
            "gyro_gps": math.degrees(self.r) + P.gyro_offset_gps + self.rng.normal(0, P.gyro_rauschen_gps),
            "hall_pulse": self.hall_zaehler,
            "beschl_x": self.ax + self.rng.normal(0, 0.05),
            "beschl_y": self.ay + self.rng.normal(0, 0.05),
        }

    def zustand(self):
        xh, yh, psi = self.pose_hinterachse()
        return {"x_mm": xh, "y_mm": yh, "psi": psi, "v": self.geschwindigkeit(), "vx": self.vx,
                "vy": self.vy, "gierrate_gps": math.degrees(self.r), "v_rad": self.v_rad,
                "servo_grad": self.servo_grad, "rad_grad": self.rad_grad, "gas": self.gas,
                "schlupf": self.schlupf, "rutscht": self.rutscht, "weg_m": self.weg_m,
                "quer_g": self.ay / G}
