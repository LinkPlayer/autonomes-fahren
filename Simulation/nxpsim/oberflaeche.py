"""Oberflaeche (matplotlib): Live-Simulation und Auswertung von Fahrten.

Beide Fenster haben denselben Aufbau:
  oben:   Kamerabild mit Erkennung | Algorithmus-Sicht | Vogelperspektive | Karte
  Mitte:  Verlaeufe (Versatz, Lenkung, Geschwindigkeit, Abweichung) | Zustand und Log
  unten:  Bedienelemente
"""
import math
import os
import time

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.widgets import Button, CheckButtons, RadioButtons, Slider, TextBox

from . import analyse, ansicht
from .aufzeichnung import Fahrt, finde_fahrten
from .kamera_algo import KameraAlgo
from .kamera_modell import KameraModell
from .k64 import MODI, STOPGRUENDE, ZUSTAENDE
from .render import LICHT_VORLAGEN
from .simulation import SimEinstellungen, Simulation
from .strecke import VORLAGEN, Strecke

DUNKEL = "#1e1f24"
PANEL = "#26282e"
TEXT = "#e8e8ea"
GITTER = "#3a3d45"
FARBE = {"nah": "#ff9e3d", "mitte": "#4fc3f7", "fern": "#c792ea", "wahr": "#7fdbca",
         "servo": "#ffcb6b", "rad": "#f78c6c", "steer": "#82aaff", "v": "#c3e88d",
         "v_rad": "#f07178", "v_bild": "#89ddff", "gas": "#7f8c98", "e": "#ffcb6b", "q": "#82aaff"}


def _stil():
    plt.rcParams.update({
        "figure.facecolor": DUNKEL, "axes.facecolor": PANEL, "axes.edgecolor": GITTER,
        "axes.labelcolor": TEXT, "text.color": TEXT, "xtick.color": "#a0a4ae",
        "ytick.color": "#a0a4ae", "grid.color": GITTER, "axes.titlesize": 9.5,
        "axes.labelsize": 8.5, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
        "legend.fontsize": 7, "legend.facecolor": PANEL, "legend.edgecolor": GITTER,
        "font.size": 8.5, "toolbar": "None",
    })


def _knopf(fig, rect, text, aktion, farbe="#33363e"):
    ax = fig.add_axes(rect)
    b = Button(ax, text, color=farbe, hovercolor="#4a4e58")
    b.label.set_color(TEXT)
    b.label.set_fontsize(8)
    b.on_clicked(lambda _e: aktion())
    return b


def _regler(fig, rect, text, lo, hi, wert, aktion, fmt="%.2f"):
    ax = fig.add_axes(rect, facecolor=PANEL)
    s = Slider(ax, text, lo, hi, valinit=wert, valfmt=fmt, color="#4fc3f7")
    s.label.set_color(TEXT)
    s.label.set_fontsize(8)
    s.valtext.set_color(TEXT)
    s.on_changed(lambda v: aktion(v))
    return s


def _auswahl(fig, rect, titel, namen, aktiv, aktion):
    ax = fig.add_axes(rect, facecolor=PANEL)
    ax.set_title(titel, fontsize=8, loc="left", pad=2)
    r = RadioButtons(ax, namen, active=aktiv, activecolor="#4fc3f7")
    for t in r.labels:
        t.set_fontsize(7.5)
        t.set_color(TEXT)
    r.on_clicked(aktion)
    return r


class Armaturenbrett:
    """Gemeinsamer Fensteraufbau."""

    def __init__(self, titel):
        _stil()
        self.fig = plt.figure(figsize=(16.5, 9.6))
        try:
            self.fig.canvas.manager.set_window_title(titel)
        except Exception:
            pass
        f = self.fig
        self.ax_kam = f.add_axes([0.004, 0.605, 0.272, 0.365])
        self.ax_algo = f.add_axes([0.282, 0.605, 0.272, 0.365])
        self.ax_vogel = f.add_axes([0.560, 0.605, 0.17, 0.365])
        self.ax_karte = f.add_axes([0.736, 0.605, 0.26, 0.365])
        titel_bilder = ("Kamera + Erkennung", "Algorithmus-Sicht (Kanten)",
                        "Vogelperspektive (Raster 10 cm)", "Karte")
        self.bild_h = {}
        for ax, t in zip((self.ax_kam, self.ax_algo, self.ax_vogel, self.ax_karte), titel_bilder):
            ax.set_axis_off()
            ax.set_title(t, pad=3)
            self.bild_h[ax] = None
        # Verlaeufe
        h, y0, luecke = 0.088, 0.205, 0.011
        self.ax_p = []
        for i in range(4):
            ax = f.add_axes([0.045, y0 + (3 - i) * (h + luecke), 0.575, h],
                            sharex=self.ax_p[0] if self.ax_p else None)
            ax.grid(True, lw=0.5)
            if i < 3:
                ax.tick_params(labelbottom=False)
            self.ax_p.append(ax)
        self.ax_p[0].set_ylabel("Versatz\n(Promille)")
        self.ax_p[1].set_ylabel("Lenkung\n(Grad)")
        self.ax_p[2].set_ylabel("Tempo\n(m/s)")
        self.ax_p[3].set_ylabel("Abweichung\n(mm)")
        self.ax_p[3].set_xlabel("Zeit (s)")
        self.cursor = [ax.axvline(0, color="#ffffff", lw=0.8, alpha=0.6) for ax in self.ax_p]
        # Zustand
        self.ax_text = f.add_axes([0.632, 0.19, 0.364, 0.40])
        self.ax_text.set_axis_off()
        self.ax_text.add_patch(plt.Rectangle((0, 0), 1, 1, transform=self.ax_text.transAxes,
                                             facecolor=PANEL, edgecolor=GITTER))
        self.text_h = self.ax_text.text(0.012, 0.985, "", va="top", ha="left", family="monospace",
                                        fontsize=7.6, transform=self.ax_text.transAxes)

        # schnelles Neuzeichnen (blit): nur die veraenderlichen Teile werden neu gemalt
        self.dyn = [self.text_h] + self.cursor
        for a in self.dyn:
            a.set_animated(True)
        self._bg = None
        self._voll = True
        self.fig.canvas.mpl_connect("draw_event", self._nach_voll)

    def dynamisch(self, *artists):
        for a in artists:
            a.set_animated(True)
            if a not in self.dyn:
                self.dyn.append(a)

    def _nach_voll(self, _evt=None):
        c = self.fig.canvas
        if hasattr(c, "copy_from_bbox"):
            self._bg = c.copy_from_bbox(self.fig.bbox)
        self._male_dyn()

    def _male_dyn(self):
        for a in self.dyn:
            if a.get_visible() and a.figure is not None:
                (a.axes or self.fig).draw_artist(a)

    def aktualisiere(self, voll=False):
        """Bild auf den Schirm bringen: voll = alles neu (Achsen, Beschriftung ...)."""
        c = self.fig.canvas
        if voll or self._voll or self._bg is None or not getattr(c, "supports_blit", False):
            self._voll = False
            c.draw_idle()
            return
        c.restore_region(self._bg)
        self._male_dyn()
        c.blit(self.fig.bbox)

    def zeige_bild(self, ax, rgb):
        if self.bild_h[ax] is None or self.bild_h[ax].get_array().shape != rgb.shape:
            if self.bild_h[ax] is not None:
                self.bild_h[ax].remove()
                self.dyn.remove(self.bild_h[ax])
            self.bild_h[ax] = ax.imshow(rgb, interpolation="nearest")
            self.dynamisch(self.bild_h[ax])
            self._voll = True
        else:
            self.bild_h[ax].set_data(rgb)

    def setze_text(self, text):
        self.text_h.set_text(text)

    def speichern(self, pfad):
        for a in self.dyn:
            a.set_animated(False)
        try:
            self.fig.savefig(pfad, dpi=110, facecolor=DUNKEL)
        finally:
            for a in self.dyn:
                a.set_animated(True)
        self._voll = True
        return pfad


def _leds(bits):
    return " ".join(("●" if bits & (1 << i) else "○") for i in range(4))


def _wahr_im_bild(kamera, strecke, pose, idx, f=2):
    """Wahre Mittellinie und Kanten als Punktlisten im (f-fach vergroesserten) Kamerabild."""
    p = strecke_im_bild_cache(kamera, strecke, pose, idx)
    erg = {}
    for name, (u, v, _k) in p.items():
        ok = np.isfinite(u) & (u >= -5) & (u <= 325) & (v >= 0) & (v <= 239)
        erg[name] = np.stack([u[ok] * f, v[ok] * f], -1).astype(np.int32)
    return erg


def strecke_im_bild_cache(kamera, strecke, pose, idx):
    from .wahrheit import strecke_im_bild
    return strecke_im_bild(kamera, strecke, pose, idx, vor_mm=2500.0, zurueck_mm=0.0)


def kamera_bild_mit_wahrheit(img, zeilen, par, erg, wahr, kamera=None, strecke=None, pose=None, idx=0):
    import cv2
    c = ansicht.kamera_overlay(img, zeilen, par, erg, wahr)
    if strecke is not None and pose is not None and kamera is not None:
        for name, pts in _wahr_im_bild(kamera, strecke, pose, idx).items():
            farbe = ansicht.TUERKIS if name == "mitte" else (0, 140, 140)
            for p in pts[::4]:
                cv2.circle(c, (int(p[0]), int(p[1])), 1, farbe, -1)
    return c


# =====================================================================================
class LiveSim(Armaturenbrett):
    """Simulation zum Zuschauen und Eingreifen: virtuelles Board (DIP, Taster, Potis)."""

    FENSTER_S = 12.0

    def __init__(self, aufnahme_basis=None, einstellungen=None):
        super().__init__("NXP Cup Simulator")
        self.aufnahme_basis = aufnahme_basis or os.path.join(os.getcwd(), "Fahrten")
        self.e = einstellungen or SimEinstellungen(dauer_s=1e9)
        self.e.dauer_s = 1e9
        self.laeuft = True
        self.tempo = 1.0
        self.sim = None
        self.karte = None
        self.letzte_ordner = None
        self._baue_sim()
        self._bedienung()
        self.timer = self.fig.canvas.new_timer(interval=50)
        self.timer.add_callback(self._tick)
        self.timer.start()
        self._t_wand = time.perf_counter()
        self._zeichne()

    # ---------------------------------------------------------------- Aufbau
    def _baue_sim(self):
        if self.sim is not None:
            self.sim.aufnahme_beenden()
        self.sim = Simulation(self.e, verlauf_max=int(self.FENSTER_S * 100) + 400)
        self.vogel = ansicht.VogelZeichner(self.sim.kamera)
        self.karte = ansicht.KartenZeichner(self.sim.welt, max_px=620)
        self.sicht = ansicht.sichtbereich(self.sim.kamera, self.sim.algo.par)
        for ax in self.ax_p:
            for l in list(ax.lines):
                if l not in self.cursor:
                    if l in self.dyn:
                        self.dyn.remove(l)
                    l.remove()
        self._linien()
        self._seite = -1
        self._voll = True

    def _linien(self):
        a = self.ax_p
        self.l = {
            "nah": a[0].plot([], [], color=FARBE["nah"], lw=1, label="nah")[0],
            "mitte": a[0].plot([], [], color=FARBE["mitte"], lw=1, label="mitte")[0],
            "fern": a[0].plot([], [], color=FARBE["fern"], lw=1, label="fern")[0],
            "wahr_mitte": a[0].plot([], [], color=FARBE["wahr"], lw=1, ls="--", label="mitte wahr")[0],
            "servo": a[1].plot([], [], color=FARBE["servo"], lw=1, label="Servo")[0],
            "rad": a[1].plot([], [], color=FARBE["rad"], lw=1, label="Rad (mit Spiel)")[0],
            "v": a[2].plot([], [], color=FARBE["v"], lw=1.2, label="Fahrzeug")[0],
            "v_rad": a[2].plot([], [], color=FARBE["v_rad"], lw=0.9, label="Raeder")[0],
            "gas": a[2].plot([], [], color=FARBE["gas"], lw=0.9, label="Gas x2")[0],
            "e": a[3].plot([], [], color=FARBE["e"], lw=1, label="Abstand zur Mitte")[0],
        }
        self.dynamisch(*self.l.values())
        for ax in a:
            ax.legend(loc="upper left", ncol=4, framealpha=0.6)
        a[0].set_ylim(-1500, 1500)
        a[1].set_ylim(-30, 30)
        a[2].set_ylim(0, 2.5)
        a[3].set_ylim(-300, 300)
        for y in (-275, 275):
            a[3].axhline(y, color="#ff5370", lw=0.6, ls=":")

    def _bedienung(self):
        f = self.fig
        from .streckeneditor import eigene_strecken
        namen = list(VORLAGEN) + list(eigene_strecken())[:6]
        aktuell = os.path.splitext(os.path.basename(self.e.strecke))[0]
        if aktuell not in namen:
            namen.append(aktuell)
        self.r_strecke = _auswahl(f, [0.004, 0.005, 0.075, 0.15], "Strecke", namen,
                                  namen.index(aktuell), self._strecke)
        self._strecken_pfad = {aktuell: self.e.strecke}
        lichter = list(LICHT_VORLAGEN)
        self.r_licht = _auswahl(f, [0.083, 0.005, 0.13, 0.15], "Licht / Stoerungen", lichter, 0,
                                self._licht)
        x = 0.27
        self.s_gas = _regler(f, [x, 0.125, 0.15, 0.022], "Poti 1 (Gas)", 0.0, 1.0, self.e.gas,
                             self._gas)
        self.s_pot2 = _regler(f, [x, 0.095, 0.15, 0.022], "Poti 2 (Kp x)", 0.0, 1.0, self.e.pot2,
                              self._pot2)
        self.s_spiel = _regler(f, [x, 0.065, 0.15, 0.022], "Lenkspiel (Grad)", 0.0, 12.0,
                               self.e.fahrzeug.lenkungsspiel_grad, self._spiel, "%.1f")
        self.s_grip = _regler(f, [x, 0.035, 0.15, 0.022], "Grip", 0.3, 1.5, self.e.fahrzeug.grip,
                              self._grip)
        self.s_lat = _regler(f, [x, 0.005, 0.15, 0.022], "Kamera-Latenz ms", 10, 120,
                             self.e.kamera_latenz_ms, self._latenz, "%.0f")
        ax = f.add_axes([0.47, 0.035, 0.06, 0.12], facecolor=PANEL)
        ax.set_title("DIP", fontsize=8, loc="left", pad=2)
        self.c_dip = CheckButtons(ax, ["1", "2", "3", "4"], list(self.e.dip))
        for t in self.c_dip.labels:
            t.set_color(TEXT)
        self.c_dip.on_clicked(self._dip)
        bx, by, bw, bh = 0.54, 0.105, 0.072, 0.042
        self.knoepfe = [
            _knopf(f, [bx, by, bw, bh], "SW1 (Start)", lambda: self.sim.druecke_sw1(), "#2e5a3a"),
            _knopf(f, [bx + bw + 0.005, by, bw, bh], "SW2", lambda: self.sim.druecke_sw2()),
            _knopf(f, [bx, by - 0.05, bw, bh], "Pause / weiter", self._pause),
            _knopf(f, [bx + bw + 0.005, by - 0.05, bw, bh], "Neustart", self._neustart),
            _knopf(f, [bx, by - 0.1, bw, bh], "Kamera aus 1 s", lambda: self.sim.kamera_aussetzer(1.0)),
            _knopf(f, [bx + bw + 0.005, by - 0.1, bw, bh], "Tempo x1 / x4", self._tempo),
        ]
        self.b_auf = _knopf(f, [0.70, 0.105, 0.09, bh], "Aufnahme START", self._aufnahme, "#5a2e2e")
        self.knoepfe.append(_knopf(f, [0.70, 0.055, 0.09, bh], "Bild speichern", self._bild_speichern))
        self.knoepfe.append(_knopf(f, [0.70, 0.005, 0.09, bh], "Zur Auswertung",
                                   self._zur_auswertung))
        self.info = f.text(0.80, 0.14, "", fontsize=7.5, va="top", family="monospace")
        self.dynamisch(self.info)

    # ---------------------------------------------------------------- Bedienung
    def _strecke(self, name):
        self.e.strecke = self._strecken_pfad.get(name, name)
        self._baue_sim()
        self._zeichne()

    def _licht(self, name):
        import copy
        alt = self.e.licht
        self.e.licht = copy.deepcopy(LICHT_VORLAGEN[name])
        welt_neu = any(getattr(alt, k) != getattr(self.e.licht, k)
                       for k in ("boden_textur", "stoesse", "schmutz"))
        if welt_neu:
            self._baue_sim()
        else:
            self.sim.renderer.licht = self.e.licht
        self._zeichne()

    def _gas(self, v):
        self.e.gas = v
        self.sim.bed.pot1 = v

    def _pot2(self, v):
        self.e.pot2 = v
        self.sim.bed.pot2 = v

    def _spiel(self, v):
        self.e.fahrzeug.lenkungsspiel_grad = v
        self.sim.fz.p.lenkungsspiel_grad = v

    def _grip(self, v):
        self.e.fahrzeug.grip = v
        self.sim.fz.p.grip = v

    def _latenz(self, v):
        self.e.kamera_latenz_ms = v

    def _dip(self, _label):
        self.e.dip = list(self.c_dip.get_status())
        self.sim.bed.dip = list(self.e.dip)

    def _pause(self):
        self.laeuft = not self.laeuft

    def _tempo(self):
        self.tempo = {1.0: 4.0, 4.0: 0.25, 0.25: 1.0}[self.tempo]

    def _neustart(self):
        self._baue_sim()
        self._zeichne()

    def _aufnahme(self):
        if self.sim.schreiber is None:
            os.makedirs(self.aufnahme_basis, exist_ok=True)
            self.letzte_ordner = self.sim.aufnahme_starten(self.aufnahme_basis)
            self.b_auf.label.set_text("Aufnahme STOPP")
            self.b_auf.color = "#a33"
        else:
            self.letzte_ordner = self.sim.aufnahme_beenden()
            self.b_auf.label.set_text("Aufnahme START")
            self.b_auf.color = "#5a2e2e"
        self._voll = True

    def _bild_speichern(self):
        os.makedirs(self.aufnahme_basis, exist_ok=True)
        p = os.path.join(self.aufnahme_basis, "simulator_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
        self.speichern(p)
        self.meldung = "gespeichert: " + p

    def _zur_auswertung(self):
        if self.sim.schreiber is not None:
            self._aufnahme()
        if self.letzte_ordner:
            Betrachter(self.letzte_ordner)
            plt.show(block=False)

    # ---------------------------------------------------------------- Ablauf
    def _tick(self):
        if self.laeuft:
            jetzt = time.perf_counter()
            dt = min(0.25, jetzt - self._t_wand) * self.tempo
            self._t_wand = jetzt
            schritte = max(1, int(dt * 1000))
            t0 = time.perf_counter()
            for _ in range(schritte):
                self.sim.schritt_ms()
                if time.perf_counter() - t0 > 0.2:
                    break
        else:
            self._t_wand = time.perf_counter()
        self._zeichne()

    def _zeichne(self):
        sim = self.sim
        par = sim.algo.par
        pose = sim.fz.pose_hinterachse()
        img = sim.letztes_bild
        if img is None:
            img = sim.renderer.render(pose, t_ms=0)
            erk = sim.algo.bild(img, seq_erhoehen=False)
        else:
            erk = sim.letzte_erkennung
        bi = sim.bilder_info[-1] if sim.bilder_info else None
        wahr = [bi["wahr_nah"], bi["wahr_mitte"], bi["wahr_fern"]] if bi else None
        pose_b = (bi["x_mm"], bi["y_mm"], bi["psi"]) if bi else pose
        self.zeige_bild(self.ax_kam, kamera_bild_mit_wahrheit(img, erk["zeilen"], par, erk, wahr,
                                                              sim.kamera, sim.strecke, pose_b,
                                                              sim.idx_hint))
        self.zeige_bild(self.ax_algo, ansicht.algorithmus_sicht(img, par, erk["zeilen"]))
        self.zeige_bild(self.ax_vogel, self.vogel.zeichne(img, erk["zeilen"], par, sim.zeilen_mm,
                                                          sim.strecke, pose_b))
        takt = list(sim.takt)
        if takt:
            spur = np.array([[w["x_mm"], w["y_mm"]] for w in takt])
            v = np.array([w["v"] for w in takt])
            farben = ansicht.farbe_fuer(v, 0.0, 2.0)
        else:
            spur, farben = None, None
        self.zeige_bild(self.ax_karte, self.karte.zeichne(pose, spur, farben, sicht=self.sicht))
        # Verlaeufe
        if takt:
            t = np.array([w["t_ms"] for w in takt]) / 1000.0
            self.l["servo"].set_data(t, [w["servo_grad"] for w in takt])
            self.l["rad"].set_data(t, [w["rad_grad"] for w in takt])
            self.l["v"].set_data(t, [w["v"] for w in takt])
            self.l["v_rad"].set_data(t, [w["v_rad"] for w in takt])
            self.l["gas"].set_data(t, [2 * w["gas"] for w in takt])
            self.l["e"].set_data(t, [w["e_mm"] for w in takt])
            bl = list(sim.bilder_info)
            tb = np.array([b["t_ms"] for b in bl]) / 1000.0
            for k in ("nah", "mitte", "fern"):
                self.l[k].set_data(tb, [b[k] if b["gueltig"] else np.nan for b in bl])
            self.l["wahr_mitte"].set_data(tb, [b["wahr_mitte"] for b in bl])
            t1 = t[-1]
            seite = int(t1 // (self.FENSTER_S * 0.75))
            if seite != self._seite:      # Zeitachse springt weiter (dann einmal alles neu zeichnen)
                self._seite = seite
                x0 = max(0.0, seite * self.FENSTER_S * 0.75 - self.FENSTER_S * 0.25)
                self.ax_p[0].set_xlim(x0, x0 + self.FENSTER_S)
                self._voll = True
            for c in self.cursor:
                c.set_xdata([t1, t1])
        self.setze_text(self._status_text())
        auf = ("AUFNAHME laeuft:\n  " + os.path.basename(sim.schreiber.ordner)) if sim.schreiber else \
            ("letzte Aufnahme:\n  " + os.path.basename(self.letzte_ordner) if self.letzte_ordner else "")
        self.info.set_text("Tempo x%g %s\n%s\n%s" % (self.tempo, "" if self.laeuft else "(PAUSE)", auf,
                                                    getattr(self, "meldung", "")))
        self.aktualisiere()

    def _status_text(self):
        sim = self.sim
        a = sim.aus
        z = sim.fz.zustand()
        bi = sim.bilder_info[-1] if sim.bilder_info else {}
        rz = sim.rundenzeiten
        zeilen = [
            "Zeit %6.1f s   Strecke: %s   Runden: %d%s" % (
                sim.t_ms / 1000.0, sim.strecke.name, sim.runde,
                ("   letzte %.2f s" % rz[-1]) if rz else ""),
            "",
            "K64      %-8s %-10s %s" % (MODI.get(a["mode"], "?"), ZUSTAENDE.get(a["run"], "?"),
                                         ("Stopp: " + STOPGRUENDE.get(a["stop"], "?")) if a["stop"] else ""),
            "         Servo %4d us   Fahrtregler %4d us   LEDs %s" % (a["servo_us"], a["esc_us"],
                                                                        _leds(a["leds"])),
            "         Fehler e=%+.3f  Lenkung u=%+.3f  Kp=%.2f Kd=%.3f" % (a["err"], a["steer"],
                                                                        a["kp"], a["kd"]),
            "         Kamera %2d Hz  Nachrichten ok %d  Pruefsumme falsch %d" % (
                a.get("cam_rate_hz", 0), a.get("n_ok", 0), a.get("n_bad_cs", 0)),
            "",
            "Kamera   %s" % (bi.get("nachricht", "") if bi else ""),
            "         Qualitaet %s %%  %s" % (bi.get("qualitaet", "-"),
                                             "KREUZUNG" if bi.get("kreuzung") else ""),
            "         wahr (perfekte Kamera): %s" % (
                " / ".join("%.0f" % bi[k] if np.isfinite(bi[k]) else "-"
                           for k in ("wahr_nah", "wahr_mitte", "wahr_fern")) if bi else "-"),
            "",
            "Auto     v %.2f m/s  Raeder %.2f m/s  Schlupf %3.0f %%  quer %.2f g%s" % (
                z["v"], z["v_rad"], 100 * z["schlupf"], z["quer_g"], "  RUTSCHT" if z["rutscht"] else ""),
            "         Servo %+5.1f Grad  Rad %+5.1f Grad  Drehrate %+6.1f Grad/s" % (
                z["servo_grad"], z["rad_grad"], z["gierrate_gps"]),
            "         Abstand zur Mitte %+4.0f mm  Winkel zur Strecke %+5.1f Grad  %s" % (
                sim.e_mm, sim.richtung_grad,
                {2: "", 1: "RAD AUF DER LINIE", 0: "AUSSERHALB"}[sim.auf_spur]),
            "",
            "Ereignisse",
        ]
        for t, art, text in list(sim.ereignisse)[-5:]:
            zeilen.append("  %6.1f s  %s" % (t / 1000.0, text[:62]))
        zeilen.append("")
        zeilen.append("K64-Log")
        for z_ in list(sim.k64_log)[-4:]:
            zeilen.append("  " + z_[:72])
        return "\n".join(zeilen)


# =====================================================================================
class Betrachter(Armaturenbrett):
    """Aufgezeichnete Fahrten anschauen und auswerten (Simulation oder echtes Auto)."""

    def __init__(self, ordner=None, basis=None):
        super().__init__("NXP Cup Auswertung")
        self.basis = basis
        self.i = 0
        self.spielt = False
        self.neu = None
        self.v_bild = None
        self._bedienung()
        self.timer = self.fig.canvas.new_timer(interval=33)
        self.timer.add_callback(self._abspielen)
        if ordner is None and basis:
            liste = finde_fahrten(basis)
            ordner = liste[0] if liste else None
        if ordner:
            self.laden(ordner)
        else:
            self.setze_text("Keine Fahrt gefunden.\n\nOrdner mit 'Fahrt oeffnen' waehlen oder in der "
                            "Simulation eine Aufnahme machen.")

    # ---------------------------------------------------------------- Laden
    def laden(self, ordner):
        self.f = f = Fahrt(ordner)
        self.ordner = ordner
        self.kamera = analyse.kamera_aus_meta(f.meta)
        self.algo = KameraAlgo(f.meta.get("kamera_parameter"))
        self.strecke = Strecke.aus_dict(f.meta["strecke"]) if "strecke" in f.meta else None
        self.vogel = ansicht.VogelZeichner(self.kamera)
        if self.strecke is not None:
            self.karte = ansicht.KartenZeichner(self.strecke.welt(), max_px=620)
        else:
            self.karte = None
        self.sicht = ansicht.sichtbereich(self.kamera, self.algo.par)
        self.neu = None
        self.v_bild = analyse.lade_geschwindigkeit(f)
        self.ereignisse = self._ereignisse()
        self.s_bild.valmax = max(1, f.n - 1)
        self.s_bild.ax.set_xlim(0, max(1, f.n - 1))
        self.fig.suptitle("")
        self.ax_karte.set_title("Karte" if self.strecke is not None else "Weg aus dem Kamerabild")
        self._plots()
        self.i = 0
        self.s_bild.set_val(0)
        self.zeige(0)

    def _ereignisse(self):
        f = self.f
        ev = []
        for e in f.ergebnis.get("ereignisse", []) or []:
            ev.append((float(e[0]), str(e[2])))
        if not ev:
            ev = analyse.ereignisse_aus_log(f.log)
        if "kreuzung" in f.b:
            k = np.asarray(f.b["kreuzung"], float)
            for j in np.where((k[1:] > 0) & (k[:-1] == 0))[0]:
                ev.append((float(f.bild_t[j + 1]), "Kamera: Kreuzung erkannt"))
        if "gueltig" in f.b:
            g = np.asarray(f.b["gueltig"], float)
            for j in np.where((g[1:] == 0) & (g[:-1] > 0))[0]:
                ev.append((float(f.bild_t[j + 1]), "Kamera: Linie verloren"))
        return sorted(ev)

    def _plots(self):
        f = self.f
        for ax in self.ax_p:
            for l in list(ax.lines):
                if l not in self.cursor:
                    l.remove()
            for c in list(ax.collections):
                c.remove()
        tb = f.bild_t / 1000.0
        a = self.ax_p

        def bild(name, ax, farbe, label, **kw):
            if name in f.b:
                y = np.asarray(f.b[name], float)[:f.n]
                if "gueltig" in f.b and name in ("nah", "mitte", "fern"):
                    y = np.where(np.asarray(f.b["gueltig"], float)[:f.n] > 0, y, np.nan)
                ax.plot(tb[:len(y)], y, color=farbe, label=label, **kw)
        for k in ("nah", "mitte", "fern"):
            bild(k, a[0], FARBE[k], k, lw=0.9)
        if "wahr_mitte" in f.b:
            bild("wahr_mitte", a[0], FARBE["wahr"], "mitte wahr", lw=0.9, ls="--")
        tt = np.asarray(f.t.get("t_ms", []), float) / 1000.0

        def takt(name, ax, farbe, label, faktor=1.0, **kw):
            if name in f.t and len(tt):
                ax.plot(tt, np.asarray(f.t[name], float) * faktor, color=farbe, label=label, **kw)
        takt("servo_grad", a[1], FARBE["servo"], "Servo", lw=0.9)
        takt("rad_grad", a[1], FARBE["rad"], "Rad (mit Spiel)", lw=0.9)
        if "steer" in f.t and "servo_grad" not in f.t:
            takt("steer", a[1], FARBE["steer"], "Lenkbefehl x25", 25.0, lw=0.9)
        takt("v", a[2], FARBE["v"], "Fahrzeug (wahr)", lw=1.1)
        takt("v_rad", a[2], FARBE["v_rad"], "Raeder", lw=0.8)
        takt("gas", a[2], FARBE["gas"], "Gas x2", 2.0, lw=0.8)
        if self.v_bild is not None:
            vb = analyse.glaetten(self.v_bild["v_mps"], 5)
            a[2].plot(self.v_bild["t_ms"] / 1000.0, vb, color=FARBE["v_bild"], lw=1.1,
                      label="aus Kamerabild")
        if "e_mm" in f.t:
            takt("e_mm", a[3], FARBE["e"], "Abstand zur Mitte (wahr)", lw=0.9)
            a[3].set_ylabel("Abweichung\n(mm)")
            a[3].set_ylim(-320, 320)
            for y in (-275, 275):
                a[3].axhline(y, color="#ff5370", lw=0.6, ls=":")
        elif "qualitaet" in f.b:
            # echtes Auto: keine Wahrheit -> Qualitaet der Erkennung zeigen
            bild("qualitaet", a[3], FARBE["q"], "Qualitaet der Erkennung", lw=0.9)
            a[3].set_ylabel("Qualitaet\n(%)")
            a[3].set_ylim(0, 105)
        if self.neu is not None:
            for k, j in (("nah", 0), ("mitte", 1), ("fern", 2)):
                a[0].plot(tb, self.neu["werte"][:, j], color=FARBE[k], lw=0.8, ls=":",
                          label="%s neu" % k)
        for ax in a:
            if ax.lines[1:]:
                ax.legend(loc="upper left", ncol=5, framealpha=0.6)
        for t, _txt in self.ereignisse:
            for ax in a:
                ax.axvline(t / 1000.0, color="#ff5370", lw=0.5, alpha=0.35)
        ende = max(tb[-1] if len(tb) else 1.0, tt[-1] if len(tt) else 0.0)
        anfang = tb[0] if len(tb) else 0.0
        a[0].set_xlim(anfang, max(anfang + 1.0, ende))
        a[0].relim()
        a[0].autoscale_view(scalex=False)
        a[0].set_ylim(-1600, 1600)
        self._voll = True

    def _bedienung(self):
        f = self.fig
        self.s_bild = _regler(f, [0.06, 0.12, 0.53, 0.025], "Bild", 0, 1, 0, self._regler_bild, "%.0f")
        self.s_bild.drawon = False
        self.dynamisch(*[a for a in (self.s_bild.poly, self.s_bild.valtext,
                                     getattr(self.s_bild, "_handle", None)) if a is not None])
        bw, bh, y = 0.05, 0.04, 0.065
        x = 0.06
        self.knoepfe = []
        for text, aktion in (("|<", lambda: self.gehe(0)), ("< 1", lambda: self.gehe(self.i - 1)),
                             ("Abspielen", self._play), ("1 >", lambda: self.gehe(self.i + 1)),
                             (">|", lambda: self.gehe(self.f.n - 1)),
                             ("< Ereignis", lambda: self._ereignis(-1)),
                             ("Ereignis >", lambda: self._ereignis(+1))):
            self.knoepfe.append(_knopf(f, [x, y, bw if len(text) > 3 else 0.035, bh], text, aktion))
            x += (bw if len(text) > 3 else 0.035) + 0.005
        self.knoepfe.append(_knopf(f, [0.06, 0.015, 0.11, bh], "Fahrt oeffnen ...", self._oeffnen))
        self.knoepfe.append(_knopf(f, [0.175, 0.015, 0.13, bh], "Tempo aus Kamerabild",
                                   self._geschwindigkeit, "#2e4a5a"))
        self.knoepfe.append(_knopf(f, [0.31, 0.015, 0.1, bh], "Streckenkarte", self._streckenkarte, "#2e4a5a"))
        self.knoepfe.append(_knopf(f, [0.415, 0.015, 0.09, bh], "Bild speichern", self._bild_speichern))
        ax = f.add_axes([0.632, 0.105, 0.30, 0.035], facecolor=PANEL)
        self.t_par = TextBox(ax, "", initial="SCHWELLE=30 KONTRAST=70", color=PANEL, hovercolor="#30333a")
        self.t_par.text_disp.set_color(TEXT)
        f.text(0.632, 0.148, "Kamera-Parameter zum Testen (leer = wie aufgenommen):", fontsize=7.5)
        self.knoepfe.append(_knopf(f, [0.935, 0.105, 0.06, 0.035], "Neu auswerten", self._neu_auswerten,
                                   "#2e5a3a"))
        self.info = f.text(0.632, 0.09, "", fontsize=7.5, va="top", family="monospace")
        self.dynamisch(self.info)

    # ---------------------------------------------------------------- Bedienung
    def _regler_bild(self, v):
        i = int(round(v))
        if i != self.i:
            self.i = i
            self.zeige(i)

    def gehe(self, i):
        if not hasattr(self, "f"):
            return
        i = int(np.clip(i, 0, self.f.n - 1))
        self.s_bild.set_val(i)       # ruft zeige() ueber _regler_bild

    def _play(self):
        self.spielt = not self.spielt
        if self.spielt:
            self._t_play = time.perf_counter()
            self._t0_play = self.f.bild_t[self.i]
            self.timer.start()
        else:
            self.timer.stop()

    def _abspielen(self):
        if not self.spielt:
            return
        t = self._t0_play + (time.perf_counter() - self._t_play) * 1000.0
        i = self.f.index_bei(t)
        if i >= self.f.n - 1:
            self.spielt = False
            self.timer.stop()
        self.gehe(i)

    def _ereignis(self, richtung):
        t = self.f.bild_t[self.i]
        if richtung > 0:
            kand = [e for e in self.ereignisse if e[0] > t + 1]
            if kand:
                self.gehe(self.f.index_bei(kand[0][0]))
        else:
            kand = [e for e in self.ereignisse if e[0] < t - 1]
            if kand:
                self.gehe(self.f.index_bei(kand[-1][0]))

    def _oeffnen(self):
        try:
            import tkinter
            from tkinter import filedialog
            wurzel = tkinter.Tk()
            wurzel.withdraw()
            ordner = filedialog.askdirectory(title="Fahrt-Ordner waehlen", initialdir=self.basis or ".")
            wurzel.destroy()
        except Exception as ex:
            self.info.set_text("Dialog geht nicht (%s).\nOrdner beim Start angeben." % ex)
            return
        if ordner:
            self.laden(ordner)

    def _geschwindigkeit(self):
        self.info.set_text("Berechne Geschwindigkeit aus %d Bildern ..." % self.f.n)
        self.aktualisiere(voll=True)
        self.fig.canvas.flush_events()
        erg = analyse.geschwindigkeit_aus_bildern(self.f, self.kamera)
        analyse.speichere_geschwindigkeit(self.f, erg)
        self.v_bild = erg
        self._plots()
        self.info.set_text("Fertig: Geschwindigkeit aus dem Bild (hellblau) gespeichert.")
        self.zeige(self.i)

    def _streckenkarte(self):
        """Karte der Strecke aus den Kamerabildern (Vogelperspektive entlang des Wegs)."""
        if self.v_bild is None:
            self._geschwindigkeit()
        self.info.set_text("Setze die Streckenkarte zusammen ...")
        self.aktualisiere(voll=True)
        self.fig.canvas.flush_events()
        k = analyse.streckenkarte(self.f, self.kamera, self.v_bild)
        import cv2
        pfad = os.path.join(self.ordner, "streckenkarte.png")
        cv2.imwrite(pfad, k["bild"])
        fig = plt.figure(figsize=(10, 7))
        try:
            fig.canvas.manager.set_window_title("Streckenkarte aus dem Kamerabild")
        except Exception:
            pass
        ax = fig.add_axes([0.05, 0.06, 0.92, 0.88])
        h, b = k["bild"].shape
        mm = k["mm_px"]
        ausdehnung = (k["x0"] / 1000, (k["x0"] + b * mm) / 1000, (k["y1"] - h * mm) / 1000, k["y1"] / 1000)
        ax.imshow(k["bild"], cmap="gray", extent=ausdehnung, vmin=0, vmax=255)
        x, y = k["weg"]
        ax.plot(x / 1000, y / 1000, color="#4fc3f7", lw=0.8, label="Weg (aus dem Bild)")
        ax.plot(x[0] / 1000, y[0] / 1000, "o", color="#3ddc84", label="Start")
        ax.set_xlabel("m")
        ax.set_ylabel("m")
        ax.grid(True, lw=0.4, alpha=0.5)
        ax.legend(loc="upper right")
        ax.set_title("Streckenkarte (ohne Schleifenschluss: Fehler summieren sich)")
        plt.show(block=False)
        self.info.set_text("Streckenkarte gespeichert: " + pfad)
        self.aktualisiere()

    def _neu_auswerten(self):
        par = {}
        for teil in self.t_par.text.replace(",", " ").split():
            if "=" in teil:
                k, v = teil.split("=", 1)
                try:
                    par[k.strip().upper()] = int(float(v))
                except ValueError:
                    pass
        basis = dict(self.f.meta.get("kamera_parameter") or {})
        basis.update(par)
        algo = KameraAlgo(basis)
        n = self.f.n
        werte = np.full((n, 3), np.nan)
        gueltig = np.zeros(n, bool)
        self.info.set_text("Werte %d Bilder neu aus ..." % n)
        self.aktualisiere(voll=True)
        self.fig.canvas.flush_events()
        for i in range(n):
            e = algo.bild(np.asarray(self.f.bilder[i]))
            gueltig[i] = e["gueltig"]
            if e["gueltig"]:
                werte[i] = e["werte"]
        self.neu = {"werte": werte, "gueltig": gueltig, "par": basis}
        self.algo = KameraAlgo(basis)
        txt = "Neu ausgewertet mit %s\n" % (" ".join("%s=%s" % kv for kv in par.items()) or "Standard")
        if "mitte" in self.f.b:
            alt = np.asarray(self.f.b["mitte"], float)[:n]
            d = np.abs(werte[:, 1] - alt)
            txt += "  ungueltig vorher %d, jetzt %d; mitte weicht >50 Promille ab: %d Bilder" % (
                int(np.sum(np.asarray(self.f.b.get("gueltig", np.ones(n)))[:n] == 0)),
                int(np.sum(~gueltig)), int(np.nansum(d > 50)))
        if "wahr_mitte" in self.f.b:
            w = np.asarray(self.f.b["wahr_mitte"], float)[:n]
            ok = np.isfinite(w) & gueltig
            alt = np.asarray(self.f.b["mitte"], float)[:n]
            ok_alt = ok & (np.asarray(self.f.b["gueltig"], float)[:n] > 0)
            txt += "\n  Fehler mitte gegen Wahrheit (Median): vorher %.0f, jetzt %.0f Promille" % (
                np.median(np.abs(alt[ok_alt] - w[ok_alt])) if ok_alt.any() else np.nan,
                np.median(np.abs(werte[ok, 1] - w[ok])) if ok.any() else np.nan)
        self.info.set_text(txt)
        self._plots()
        self.zeige(self.i)

    def _bild_speichern(self):
        p = os.path.join(self.ordner, "ansicht_%05d.png" % self.i)
        self.speichern(p)
        self.info.set_text("gespeichert: " + p)
        self.aktualisiere()

    # ---------------------------------------------------------------- Anzeige
    def zeige(self, i):
        f = self.f
        if f.n == 0:
            return
        img = np.asarray(f.bilder[i])
        st = int(f.wert("b", "start", i, self.algo.par["X_MITTE"]))
        if not np.isfinite(st) or st <= 0:
            st = self.algo.par["X_MITTE"]
        erk = self.algo.bild(img, start=st, seq_erhoehen=False, lernen=False)
        werte_auf = [f.wert("b", k, i) for k in ("nah", "mitte", "fern")]
        anzeige = dict(erk)
        if self.neu is not None:
            anzeige["gueltig"] = bool(self.neu["gueltig"][i])
            if anzeige["gueltig"]:
                anzeige["werte"] = [int(v) for v in self.neu["werte"][i]]
        elif np.all(np.isfinite(werte_auf)):
            anzeige["werte"] = [int(v) for v in werte_auf]
            anzeige["gueltig"] = bool(f.wert("b", "gueltig", i, 1))
        wahr = None
        pose = None
        if "wahr_mitte" in f.b:
            wahr = [f.wert("b", "wahr_" + k, i) for k in ("nah", "mitte", "fern")]
            pose = (f.wert("b", "x_mm", i), f.wert("b", "y_mm", i), f.wert("b", "psi", i))
        idx = self.strecke.naechster(pose[0], pose[1]).idx if (pose and self.strecke) else 0
        self.anzeige = anzeige
        self.zeige_bild(self.ax_kam, kamera_bild_mit_wahrheit(img, erk["zeilen"], self.algo.par, anzeige,
                                                              wahr, self.kamera, self.strecke, pose, idx))
        self.zeige_bild(self.ax_algo, ansicht.algorithmus_sicht(img, self.algo.par, erk["zeilen"]))
        zm = f.meta.get("zeilen_mm")
        self.zeige_bild(self.ax_vogel, self.vogel.zeichne(img, erk["zeilen"], self.algo.par, zm,
                                                          self.strecke, pose))
        self.zeige_bild(self.ax_karte, self._karte(i, pose))
        t = f.bild_t[i] / 1000.0
        for c in self.cursor:
            c.set_xdata([t, t])
        self.setze_text(self._status_text(i, anzeige))
        self.aktualisiere()

    def _karte(self, i, pose):
        f = self.f
        if self.karte is not None and "x_mm" in f.t:
            ti = f.takt_index_bei(f.bild_t[i]) or 0
            spur = np.stack([f.t["x_mm"], f.t["y_mm"]], -1)
            farben = ansicht.farbe_fuer(f.t["v"], 0.0, 2.0)
            c = self.karte.zeichne(pose, spur[:ti + 1], farben[:ti + 1], sicht=self.sicht)
            return c
        # echtes Auto: Weg aus der Kamerabewegung
        import cv2
        c = np.full((420, 520, 3), 38, np.uint8)
        if self.v_bild is None:
            cv2.putText(c, "Weg unbekannt:", (20, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (220, 220, 220), 1,
                        cv2.LINE_AA)
            cv2.putText(c, "erst 'Tempo aus Kamerabild' druecken", (20, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                        (220, 220, 220), 1, cv2.LINE_AA)
            return c
        x, y = analyse.weg_aus_bewegung(self.v_bild)
        if len(x) < 2:
            return c
        lo = np.array([np.nanmin(x), np.nanmin(y)]) - 300
        hi = np.array([np.nanmax(x), np.nanmax(y)]) + 300
        s = min(500 / max(1, hi[0] - lo[0]), 400 / max(1, hi[1] - lo[1]))
        px = ((x - lo[0]) * s + 10).astype(int)
        py = (410 - (y - lo[1]) * s).astype(int)
        pts = np.stack([px, py], -1)
        ok = np.isfinite(x) & np.isfinite(y)
        pts = pts[ok]
        cv2.polylines(c, [pts], False, (130, 200, 255), 1, cv2.LINE_AA)
        j = min(i, len(px) - 1)
        if ok[j]:
            cv2.circle(c, (int(px[j]), int(py[j])), 5, (255, 80, 80), -1)
        cv2.putText(c, "1 m", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
        cv2.line(c, (20, 40), (20 + int(1000 * s), 40), (200, 200, 200), 2)
        return c

    def _status_text(self, i, erk):
        f = self.f
        t = f.bild_t[i]
        z = ["%s" % os.path.basename(self.ordner),
             "Quelle: %s   Bild %d von %d   Zeit %.2f s" % (
                 {"simulation": "Simulation", "video": "Video", "auto": "Auto (Kamera-Log)"}.get(
                     f.meta.get("quelle"), f.meta.get("quelle", "?")), i + 1, f.n, t / 1000.0), ""]
        msg = f.wert("b", "nachricht", i, "") if isinstance(f.b.get("nachricht"), list) else ""
        if isinstance(f.b.get("nachricht"), list) and i < len(f.b["nachricht"]):
            msg = f.b["nachricht"][i]
        z.append("Kamera   %s" % (msg or "(keine Nachricht aufgezeichnet)"))
        z.append("         %s %s  Qualitaet %d %%%s" % (
            "neu ausgewertet:" if self.neu is not None else "Werte:          ",
            "/".join("%d" % v for v in erk["werte"]) if erk["gueltig"] else "KEINE LINIE",
            erk["qualitaet"], "  KREUZUNG" if erk["kreuzung"] else ""))
        if "wahr_mitte" in f.b:
            w = [f.wert("b", "wahr_" + k, i) for k in ("nah", "mitte", "fern")]
            z.append("         wahr:            %s" % "/".join(("%.0f" % v) if np.isfinite(v) else "-"
                                                             for v in w))
        ti = f.takt_index_bei(t)
        if ti is not None and "run" in f.t:
            g = lambda k, d=np.nan: f.wert("t", k, ti, d)
            z += ["", "K64      %s %s %s" % (MODI.get(int(g("mode", 255)), "?"),
                                              ZUSTAENDE.get(int(g("run", 0)), "?"),
                                              ("Stopp: " + STOPGRUENDE.get(int(g("stop", 0)), "?"))
                                              if g("stop", 0) else ""),
                  "         Servo %4.0f us   Fahrtregler %4.0f us   LEDs %s" % (
                      g("servo_us"), g("esc_us"), _leds(int(g("leds", 0)))),
                  "         e=%+.3f  u=%+.3f" % (g("err"), g("steer")) +
                  ("  Kp=%.2f Kd=%.3f" % (g("kp"), g("kd")) if np.isfinite(g("kp")) else "")]
            if "v" in f.t:
                z += ["", "Auto     v %.2f m/s  Raeder %.2f m/s  Schlupf %3.0f %%  quer %.2f g" % (
                    g("v"), g("v_rad"), 100 * g("schlupf"), g("quer_g")),
                      "         Servo %+5.1f  Rad %+5.1f Grad  Drehrate %+6.1f Grad/s" % (
                          g("servo_grad"), g("rad_grad"), g("gierrate_gps")),
                      "         Abstand zur Mitte %+4.0f mm  Winkel %+5.1f Grad  Runde %d" % (
                          g("e_mm"), g("richtung_grad"), int(g("runde", 0)))]
        if self.v_bild is not None:
            j = min(i, len(self.v_bild["t_ms"]) - 1)
            vb = analyse.glaetten(self.v_bild["v_mps"][max(0, j - 4):j + 1], 5)[-1]
            z.append("         aus Kamerabild: v %.2f m/s  Drehrate %+.0f Grad/s  (Guete %.2f)" % (
                vb, self.v_bild["gierrate_gps"][j], self.v_bild["guete"][j]))
        z += ["", "Ereignisse in der Naehe"]
        for te, txt in self.ereignisse:
            if abs(te - t) < 3000:
                z.append("  %s %6.2f s  %s" % (">" if te <= t else " ", te / 1000.0, txt[:60]))
        if f.log:
            z += ["", "K64-Log"]
            zeilen = [(analyse.log_zeit(l), l) for l in f.log]
            vorher = [l for tl, l in zeilen if tl is not None and tl <= t][-4:]
            z += ["  " + l[:72] for l in vorher]
        return "\n".join(z)


def starte_live(aufnahme_basis=None, einstellungen=None):
    app = LiveSim(aufnahme_basis, einstellungen)
    plt.show()
    return app


def starte_betrachter(ordner=None, basis=None):
    app = Betrachter(ordner, basis)
    plt.show()
    return app
