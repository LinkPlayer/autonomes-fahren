"""Software-in-the-Loop: Strecke + Kamera-Rendering + ECHTER Kamera-Code (main.py)
+ ECHTE K64-Logik (C) + Fahrzeugmodell, in 1-ms-Schritten.

Zeitablauf wie am Auto:
  - Kamera: Bild alle 1000/fps ms (faellt aus, wenn die Rechenzeit laenger ist), Auswertung
    mit main.py, Nachricht kommt nach "kamera_latenz_ms" + Uebertragungszeit beim K64 an
  - K64: Zeichen sofort verarbeiten, alle 10 ms car_app_tick (Regler, Start/Stopp, ...)
  - Servo/Fahrtregler sehen einen neuen Puls nur am Anfang jeder PWM-Periode (20 ms)
  - Fahrzeug: 2 x 0,5 ms pro Millisekunde
"""
import math
import random
from collections import deque
from dataclasses import asdict, dataclass, field, fields

import numpy as np

from . import aufzeichnung
from .fahrzeug import Fahrzeug, FahrzeugParameter
from .k64 import INFO as K64_INFO
from .k64 import MODI, STOPGRUENDE, ZUSTAENDE, Bedienung, K64, firmware_config
from .kamera_algo import KameraAlgo, sim_parameter
from .kamera_modell import KameraModell
from .render import KameraRenderer, Licht
from .strecke import SPURBREITE_MM, VORLAGEN, Strecke
from .wahrheit import breite_gerade, wahre_mitte


@dataclass
class Stoerungen:
    uart_fehlerrate: float = 0.0      # Anteil Nachrichten mit einem verfaelschten Zeichen (0..1)
    uart_verlust: float = 0.0         # Anteil Nachrichten, die ganz fehlen (0..1)
    kamera_aussetzer: list = field(default_factory=list)   # [[start_s, dauer_s], ...]


@dataclass
class SimEinstellungen:
    strecke: str = "oval"                   # Vorlage oder Pfad zu einer Strecken-JSON
    licht: Licht = field(default_factory=Licht)
    fahrzeug: FahrzeugParameter = field(default_factory=FahrzeugParameter)
    stoerungen: Stoerungen = field(default_factory=Stoerungen)
    kamera_kalibrierung: str = ""           # Pfad zu pose.json (leer = Standardkamera)
    montage_yaw_grad: float = 0.0           # zusaetzliche Verdrehung der Kamera (Fehler)
    montage_pitch_grad: float = 0.0
    montage_roll_grad: float = 0.0
    montage_x_mm: float = 0.0
    kamera_fps: float = 30.0
    kamera_latenz_ms: float = 35.0          # Belichtung -> Nachricht komplett beim K64
    kamera_rechenzeit_ms: float = 12.0      # Viper ca. 5-15 ms, Python ca. 40-80 ms
    kamera_parameter: dict = field(default_factory=dict)   # z. B. {"SCHWELLE": 40}
    # True: main.py mit den Einstellungen des echten Autos (Zeilen, Kette, Auto-Ausschnitt) statt der
    # alten Simulationswerte. Nur sinnvoll zusammen mit kamera_kalibrierung der echten Kamera (2.0, 12.12.).
    kamera_wie_auto: bool = False
    gas: float = 0.3                        # Poti 1
    pot2: float = 0.5                       # Poti 2 (Mitte = Faktor 1)
    dip: list = field(default_factory=lambda: [True, False, False, False])
    auto_start: bool = True                 # SW1 nach der Startphase automatisch druecken
    start_s_mm: float = -1.0                # Startpunkt auf der Mittellinie (-1 = Streckenstart)
    start_versatz_mm: float = 0.0           # + = links der Mitte
    start_winkel_grad: float = 0.0          # + = nach links gedreht
    dauer_s: float = 30.0
    kp: float = -1.0                        # >= 0: Kp fest vorgeben (sonst Firmware + Poti 2)
    kd: float = -1.0
    glaett_s: float = -1.0                  # >= 0: Lenk-Glaettung fest (s gerade -> voll, 0 = aus)
    abbruch_bei_spurverlust: bool = False
    seed: int = 1

    def als_dict(self):
        return asdict(self)

    @classmethod
    def aus_dict(cls, d):
        d = dict(d)
        if isinstance(d.get("licht"), dict):
            d["licht"] = Licht.aus_dict(d["licht"])
        if isinstance(d.get("fahrzeug"), dict):
            d["fahrzeug"] = FahrzeugParameter.aus_dict(d["fahrzeug"])
        if isinstance(d.get("stoerungen"), dict):
            d["stoerungen"] = Stoerungen(**d["stoerungen"])
        namen = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in namen})


BILD_SPALTEN = ["idx", "t_ms", "ankunft_ms", "gesendet", "verfaelscht", "gueltig", "flags", "nah",
                "mitte", "fern", "qualitaet", "kreuzung", "start", "n_zeilen", "nachricht",
                "wahr_nah", "wahr_mitte", "wahr_fern", "x_mm", "y_mm", "psi", "v"]
TAKT_SPALTEN = ["t_ms", "x_mm", "y_mm", "psi", "v", "vx", "vy", "gierrate_gps", "v_rad",
                "servo_grad", "rad_grad", "gas", "schlupf", "rutscht", "quer_g", "s_mm", "e_mm",
                "richtung_grad", "runde", "auf_spur", "servo_us", "esc_us", "steer", "err", "thr",
                "mode", "run", "stop", "cam_fresh", "line_ok", "kp", "kd", "p_term", "d_term",
                "leds", "n_ok", "n_bad_cs", "seq_gaps", "gyro_gps", "hall_pulse"]


def lade_strecke(name):
    """Vorlage (oval, acht, ...), Name einer gespeicherten Strecke (PC/Simulation/strecken) oder Pfad."""
    from .streckeneditor import strecke_aus_name
    return strecke_aus_name(name)


class Simulation:
    def __init__(self, e=None, aufnahme_basis=None, aufnahme_name=None, verlauf_max=None):
        self.e = e = e or SimEinstellungen()
        self.rng = random.Random(e.seed)
        self.strecke = lade_strecke(e.strecke)
        L = e.licht
        self.welt = self.strecke.welt(boden_textur=L.boden_textur, stoss_staerke=L.stoesse,
                                      schmutz=L.schmutz, seed=e.seed)
        km = KameraModell.aus_kalibrierung(e.kamera_kalibrierung) if e.kamera_kalibrierung \
            else KameraModell.standard()
        if any((e.montage_yaw_grad, e.montage_pitch_grad, e.montage_roll_grad, e.montage_x_mm)):
            km = km.mit_montagefehler(e.montage_yaw_grad, e.montage_pitch_grad,
                                      e.montage_roll_grad, e.montage_x_mm)
        self.kamera = km
        self.renderer = KameraRenderer(km, self.welt, L)
        if e.kamera_wie_auto:
            # Spalte, in der die Fahrzeugmitte in Hoehe der Zeile "nah" im Bild liegt (Kamera der Simulation)
            from .kamera_algo import standard_parameter
            y_nah = standard_parameter()["Y_NAH"]
            u = float(km.K[0, 2])
            for _ in range(3):
                _x, d = km.bild_zu_boden(np.array([u]), np.array([float(y_nah)]))
                u = float(km.boden_zu_bild(np.array([0.0]), np.array([d[0]]))[0][0])
            par = {"X_MITTE": int(round(u))}
            par.update(e.kamera_parameter)
            self.algo = KameraAlgo(par)
        else:
            self.algo = KameraAlgo(sim_parameter(e.kamera_parameter))
        self.cfg = firmware_config()
        self.k64 = K64(0)
        if e.kp >= 0 or e.kd >= 0:
            self.k64.set_override(e.kp, e.kd)
        if e.glaett_s >= 0:
            self.k64.set_glaett(e.glaett_s)
        self.fz = Fahrzeug(e.fahrzeug)
        self.bed = Bedienung(dip=list(e.dip), pot1=e.gas, pot2=e.pot2)
        # Zeilen -> Entfernungen fuer die Sollwerte
        p = self.algo.par
        self.ziel_zeilen = [p["Y_NAH"], p["Y_MITTE"], p["Y_FERN"]]
        self.x_mitte = p["X_MITTE"]
        self.zeilen_mm = self.kamera.zeilen_entfernung(self.ziel_zeilen, spalte=p["X_MITTE"])
        self.w0 = breite_gerade(self.kamera, self.ziel_zeilen)
        self.verlauf_max = verlauf_max      # live: nur die letzten N Eintraege behalten
        self.schreiber = None
        self.reset()
        if aufnahme_basis:
            self.aufnahme_starten(aufnahme_basis, aufnahme_name)

    def aufnahme_starten(self, basis, name=None):
        """Ab jetzt alles in einen neuen Fahrt-Ordner schreiben."""
        self.aufnahme_beenden()
        ordner = aufzeichnung.neuer_ordner(basis, name or ("sim_" + self.strecke.name))
        self.schreiber = aufzeichnung.Schreiber(ordner, self._meta(), BILD_SPALTEN, TAKT_SPALTEN)
        if self.k64_log:
            self.schreiber.log(list(self.k64_log)[-50:])
        return ordner

    def aufnahme_beenden(self):
        return self.schliessen()

    # ------------------------------------------------------------ Verwaltung
    def _meta(self):
        return {"quelle": "simulation", "fps": self.e.kamera_fps, "strecke": self.strecke.als_dict(),
                "kamera": self.kamera.als_dict(), "einstellungen": self.e.als_dict(),
                "firmware": {"config": self.cfg, "hash": K64_INFO.get("hash_ist"),
                             "warnung": K64_INFO.get("warnung")},
                "kamera_parameter": self.algo.par, "zeilen_mm": list(map(float, self.zeilen_mm))}

    def reset(self):
        e = self.e
        s0 = e.start_s_mm if e.start_s_mm >= 0 else self.strecke.start_s_mm
        x, y, psi = self.strecke.punkt(s0)
        x -= e.start_versatz_mm * math.sin(psi)
        y += e.start_versatz_mm * math.cos(psi)
        psi += math.radians(e.start_winkel_grad)
        self.fz.reset(x, y, psi)
        self.k64.reset(0)
        if e.kp >= 0 or e.kd >= 0:
            self.k64.set_override(e.kp, e.kd)
        if e.glaett_s >= 0:
            self.k64.set_glaett(e.glaett_s)
        self.algo.reset()
        self.renderer.gain = e.licht.verstaerkung
        self.t_ms = 0
        self.t_bild = 0.0
        self.bild_nr = 0
        self.warteschlange = deque()
        self.aus = {"servo_us": self.cfg["servo_center"], "esc_us": self.cfg["esc_neutral"],
                    "leds": 0, "mode": 255, "run": 0, "stop": 0, "steer": 0.0, "err": 0.0,
                    "thr": 0.0, "cam_fresh": 0, "line_ok": 0, "kp": self.cfg["kp"],
                    "kd": self.cfg["kd"], "p_term": 0.0, "d_term": 0.0, "n_ok": 0, "n_bad_cs": 0,
                    "seq_gaps": 0, "cam_rate_hz": 0, "refused": 0}
        self.fz.servo_us = self.aus["servo_us"]
        self.fz.esc_us = self.aus["esc_us"]
        self.letztes_bild = None
        self.letzte_erkennung = None
        self.letzter_status = ""
        vm = self.verlauf_max
        self.k64_log = deque(maxlen=2000) if vm else []
        self.ereignisse = deque(maxlen=500) if vm else []
        self.takt = deque(maxlen=vm) if vm else []
        self.bilder_info = deque(maxlen=vm // 3 + 1) if vm else []
        self.posen = deque(maxlen=64)
        self.sw1_bis = (self.cfg["esc_arm_ms"] + 300 + 60) if e.auto_start else -1
        self.sw1_ab = (self.cfg["esc_arm_ms"] + 300) if e.auto_start else -1
        self.sw2_bis = -1
        self.aussetzer_bis = -1
        n = self.strecke.naechster(*self._mitte_fahrzeug())
        self.idx_hint = n.idx
        self.s_vorher = n.s
        self.s_gesamt = 0.0
        self.runde = 0
        self.t_runde = None
        self.rundenzeiten = []
        self.auf_spur = 2
        self.spur_verlassen = 0
        self.beendet = False
        self.e_mm = n.e
        self.richtung_grad = 0.0
        self.s_mm = n.s
        self.linie_rel = None           # Abstand Fahrzeugfront -> Start-/Ziellinie (mm)
        self.linie_wahr = 0             # so oft wirklich ueberfahren

    def _mitte_fahrzeug(self):
        x, y, psi = self.fz.pose_hinterachse()
        h = self.fz.p.radstand_mm / 2.0
        return x + h * math.cos(psi), y + h * math.sin(psi)

    # ------------------------------------------------------------ Bedienung (live)
    def druecke_sw1(self, dauer_ms=80):
        self.sw1_ab, self.sw1_bis = self.t_ms, self.t_ms + dauer_ms

    def druecke_sw2(self, dauer_ms=80):
        self.sw2_bis = self.t_ms + dauer_ms

    def kamera_aussetzer(self, dauer_s=1.0):
        self.aussetzer_bis = self.t_ms + int(dauer_s * 1000)
        self._ereignis("Stoerung", "Kamera-Aussetzer %.1f s ausgeloest" % dauer_s)

    def _ereignis(self, art, text):
        self.ereignisse.append((self.t_ms, art, text))

    # ------------------------------------------------------------ Ablauf
    def schritt_ms(self):
        e = self.e
        t = self.t_ms + 1
        self.t_ms = t
        # 1) Zeichen von der Kamera kommen an
        while self.warteschlange and self.warteschlange[0][0] <= t:
            _, daten = self.warteschlange.popleft()
            self.k64.rx(daten, t)
        # 2) K64-Takt (10 ms)
        if t % self.cfg["loop_period_ms"] == 0:
            self.bed.sw1 = self.sw1_ab <= t < self.sw1_bis
            self.bed.sw2 = t < self.sw2_bis
            self.aus = self.k64.tick(t, self.bed)
            tx = self.k64.take_tx()
            if tx:
                zeilen = tx.decode("latin-1").strip().splitlines()
                if zeilen:
                    self.letzter_status = zeilen[-1]
            neu = self.k64.take_log()
            if neu:
                self.k64_log.extend(neu)
                if self.schreiber:
                    self.schreiber.log(neu)
                for z in neu:
                    text = z.split("] ", 1)[-1]
                    if text == "FAEHRT" or text.startswith(("STOPP", "Start", "Betriebsart",
                                                            "WARNUNG", "ACHTUNG", "Servo =")):
                        # "Start-/Ziellinie Nr. ..." beginnt auch mit "Start"
                        self._ereignis("K64", text)
            self._streckenbezug(t)
            self._takt_speichern(t)
        # 3) neuer PWM-Puls zu Beginn jeder Periode
        periode = max(1, int(round(1000.0 / self.cfg["pwm_freq_hz"])))
        if t % periode == 0:
            self.fz.servo_us = self.aus["servo_us"]
            self.fz.esc_us = self.aus["esc_us"]
        # 4) Kamera
        if t >= self.t_bild:
            self._kamerabild(t)
            abstand = 1000.0 / e.kamera_fps
            if e.kamera_rechenzeit_ms > abstand:   # Bilder fallen aus
                abstand *= math.ceil(e.kamera_rechenzeit_ms / abstand)
            self.t_bild += abstand
        # 5) Fahrzeug
        self.fz.schritt(0.0005)
        self.fz.schritt(0.0005)
        self.posen.append(self.fz.pose_hinterachse())

    def _kamerabild(self, t):
        e = self.e
        pose = self.fz.pose_hinterachse()
        n_zurueck = int(min(len(self.posen) - 1, max(0, e.licht.belichtung_ms)))
        pose_vorher = self.posen[-1 - n_zurueck] if self.posen else pose
        img = self.renderer.render(pose, t_ms=t, pose_vorher=pose_vorher)
        erk = self.algo.bild(img)
        daten = erk["nachricht"].encode("ascii")
        aussetzer = t < self.aussetzer_bis or any(
            a * 1000 <= t < (a + d) * 1000 for a, d in e.stoerungen.kamera_aussetzer)
        gesendet = (not aussetzer) and self.rng.random() >= e.stoerungen.uart_verlust
        verfaelscht = False
        ankunft = float("nan")
        if gesendet:
            if self.rng.random() < e.stoerungen.uart_fehlerrate:
                b = bytearray(daten)
                i = self.rng.randrange(1, len(b) - 1)
                b[i] = (b[i] ^ (1 << self.rng.randrange(0, 7))) or 0x3F
                daten = bytes(b)
                verfaelscht = True
            uebertragung = len(daten) * 10.0 * 1000.0 / self.cfg["cam_baud"]
            ankunft = t + e.kamera_latenz_ms + uebertragung
            self.warteschlange.append((int(math.ceil(ankunft)), daten))
        wahr = self._wahre_versaetze(pose)
        info = {"idx": self.bild_nr, "t_ms": t, "ankunft_ms": ankunft, "gesendet": gesendet,
                "verfaelscht": verfaelscht, "gueltig": erk["gueltig"], "flags": erk["flags"],
                "nah": erk["werte"][0], "mitte": erk["werte"][1], "fern": erk["werte"][2],
                "qualitaet": erk["qualitaet"], "kreuzung": erk["kreuzung"], "start": erk["start"],
                "n_zeilen": erk["n"], "nachricht": erk["nachricht"].strip(),
                "wahr_nah": wahr[0], "wahr_mitte": wahr[1], "wahr_fern": wahr[2],
                "x_mm": pose[0], "y_mm": pose[1], "psi": pose[2], "v": self.fz.geschwindigkeit()}
        self.bilder_info.append(info)
        if self.schreiber:
            self.schreiber.bild(img, info)
        self.letztes_bild = img
        self.letzte_erkennung = erk
        self.bild_nr += 1

    def _wahre_versaetze(self, pose):
        """Wahrer Versatz in den drei Zeilen (Promille, + = rechts), so wie ihn eine perfekte
        Kamera melden muesste: Bildspalte, an der die Streckenmitte die Zeile kreuzt, bezogen
        auf die Spurbreite, die diese Zeile auf einer geraden Strecke haette."""
        uc = wahre_mitte(self.kamera, self.strecke, pose, self.idx_hint, self.ziel_zeilen)
        return list((uc - self.x_mitte) * 2000.0 / self.w0)

    def _streckenbezug(self, t):
        st = self.strecke
        xm, ym = self._mitte_fahrzeug()
        n = st.naechster(xm, ym, self.idx_hint, fenster=150)
        self.idx_hint = n.idx
        ds = n.s - self.s_vorher
        if st.geschlossen:
            if ds < -st.laenge / 2:
                ds += st.laenge
            elif ds > st.laenge / 2:
                ds -= st.laenge
        self.s_vorher = n.s
        self.s_gesamt += ds
        self.s_mm = n.s
        self.e_mm = n.e
        d = math.degrees(self.fz.psi - n.psi)
        self.richtung_grad = (d + 180.0) % 360.0 - 180.0
        # Start-/Ziellinie wirklich ueberfahren? (Fahrzeugfront, wie bei der Zeitmessung)
        if st.startlinie_s_mm is not None:
            vorn = self.fz.p.laenge_mm - self.fz.p.ueberhang_hinten_mm - self.fz.p.radstand_mm / 2.0
            rel = n.s + vorn - st.startlinie_s_mm
            if st.geschlossen:
                rel = (rel + st.laenge / 2) % st.laenge - st.laenge / 2
            if self.linie_rel is not None and self.linie_rel < 0 <= rel and rel - self.linie_rel < 500:
                self.linie_wahr += 1
                self._ereignis("Linie", "Start-/Ziellinie ueberfahren (wahr) Nr. %d" % self.linie_wahr)
            self.linie_rel = rel
        # Runden
        if st.geschlossen and self.aus["run"] == 3:
            if self.t_runde is None:
                self.t_runde = t
                self.s_runde = self.s_gesamt
            elif self.s_gesamt - self.s_runde >= st.laenge:
                self.rundenzeiten.append((t - self.t_runde) / 1000.0)
                self.runde += 1
                self._ereignis("Runde", "Runde %d in %.2f s" % (self.runde, self.rundenzeiten[-1]))
                self.t_runde = t
                self.s_runde += st.laenge
        # Auf der Spur?  2 = ganz drin, 1 = Rad auf der Linie, 0 = verlassen
        halb = SPURBREITE_MM / 2.0
        rand = abs(n.e) + self.fz.p.breite_mm / 2.0
        neu = 2 if rand <= halb - 20.0 else (1 if abs(n.e) <= halb else 0)
        if neu == 0 and self.auf_spur != 0:
            self.spur_verlassen += 1
            self._ereignis("Spur", "SPUR VERLASSEN (Abstand zur Mitte %.0f mm)" % n.e)
            if self.e.abbruch_bei_spurverlust:
                self.beendet = True
        elif neu > 0 and self.auf_spur == 0:
            self._ereignis("Spur", "wieder auf der Spur")
        self.auf_spur = neu

    def _takt_speichern(self, t):
        z = self.fz.zustand()
        sen = self.fz.sensoren()
        a = self.aus
        w = {"t_ms": t, "x_mm": z["x_mm"], "y_mm": z["y_mm"], "psi": z["psi"], "v": z["v"],
             "vx": z["vx"], "vy": z["vy"], "gierrate_gps": z["gierrate_gps"], "v_rad": z["v_rad"],
             "servo_grad": z["servo_grad"], "rad_grad": z["rad_grad"], "gas": z["gas"],
             "schlupf": z["schlupf"], "rutscht": z["rutscht"], "quer_g": z["quer_g"],
             "s_mm": self.s_mm, "e_mm": self.e_mm, "richtung_grad": self.richtung_grad,
             "runde": self.runde, "auf_spur": self.auf_spur, "servo_us": a["servo_us"],
             "esc_us": a["esc_us"], "steer": a["steer"], "err": a["err"], "thr": a["thr"],
             "mode": a["mode"], "run": a["run"], "stop": a["stop"], "cam_fresh": a["cam_fresh"],
             "line_ok": a["line_ok"], "kp": a["kp"], "kd": a["kd"], "p_term": a["p_term"],
             "d_term": a["d_term"], "leds": a["leds"], "n_ok": a["n_ok"], "n_bad_cs": a["n_bad_cs"],
             "seq_gaps": a["seq_gaps"], "gyro_gps": sen["gyro_gps"], "hall_pulse": sen["hall_pulse"]}
        self.takt.append(w)
        if self.schreiber:
            self.schreiber.takt(w)

    def lauf(self, dauer_s=None, fortschritt=None):
        """Simuliert bis dauer_s (Standard: Einstellung). Gibt die Zusammenfassung zurueck."""
        ende = int((dauer_s if dauer_s is not None else self.e.dauer_s) * 1000)
        while self.t_ms < ende and not self.beendet:
            self.schritt_ms()
            if fortschritt and self.t_ms % 1000 == 0:
                fortschritt(self.t_ms / 1000.0)
        return self.zusammenfassung()

    def zusammenfassung(self):
        fahrend = [w for w in self.takt if w["run"] == 3]
        e_abs = np.array([abs(w["e_mm"]) for w in fahrend]) if fahrend else np.array([0.0])
        v = np.array([w["v"] for w in fahrend]) if fahrend else np.array([0.0])
        gueltig = np.array([b["gueltig"] for b in self.bilder_info]) if self.bilder_info else np.array([0])
        fehler = np.array([abs(b["mitte"] - b["wahr_mitte"]) for b in self.bilder_info
                           if b["gueltig"] and np.isfinite(b["wahr_mitte"])])
        return {
            "strecke": self.strecke.name, "dauer_s": self.t_ms / 1000.0,
            "runden": self.runde, "rundenzeiten_s": self.rundenzeiten,
            "fahrzeit_s": len(fahrend) * self.cfg["loop_period_ms"] / 1000.0,
            "abweichung_mittel_mm": float(np.mean(e_abs)), "abweichung_max_mm": float(np.max(e_abs)),
            "spur_verlassen": self.spur_verlassen,
            "geschwindigkeit_mittel": float(np.mean(v)), "geschwindigkeit_max": float(np.max(v)),
            "bilder": self.bild_nr, "bilder_gueltig_anteil": float(np.mean(gueltig)),
            "kamera_fehler_mitte_promille": float(np.median(fehler)) if len(fehler) else None,
            "stopps": [e for e in self.ereignisse if e[2].startswith("STOPP")],
            "ereignisse": list(self.ereignisse)[-200:],
            "firmware_warnung": K64_INFO.get("warnung"),
        }

    def schliessen(self):
        if self.schreiber:
            erg = self.zusammenfassung()
            self.schreiber.schliessen(erg)
            ordner = self.schreiber.ordner
            self.schreiber = None
            return ordner
        return None


def status_text(aus):
    return "%s %s%s" % (MODI.get(aus["mode"], "?"), ZUSTAENDE.get(aus["run"], "?"),
                        (" (Stopp: %s)" % STOPGRUENDE.get(aus["stop"], "?")) if aus["stop"] else "")
