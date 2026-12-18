"""Strecken-Baukasten: eine Strecke aus Teilen zusammenklicken, pruefen und speichern.

Die Teile entsprechen den echten Streckenteilen (Masse in strecke.py: KURVE_R_MM,
KURVE_GRAD, GERADE_MM - bitte nachmessen und dort eintragen). Kreuzungen entstehen von
selbst, wenn sich die Strecke kreuzt.
"""
import glob
import json
import math
import os

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon
from matplotlib.widgets import Button, TextBox

from .pfade import SIM
from .strecke import (GERADE_MM, KREUZUNG_MM, KURVE_GRAD, KURVE_R_MM, LINIE_MM, SPURBREITE_MM, VORLAGEN,
                      WELLE_AMPL_MM, WELLE_LAMBDA_MM, WELLE_MM, Strecke, vorlage)

STRECKEN_ORDNER = os.path.join(SIM, "strecken")

TEILE = [
    ("Gerade %.2f m" % (GERADE_MM / 1000), ["gerade", GERADE_MM]),
    ("Kreuzungsteil %.2f m" % (KREUZUNG_MM / 1000), ["gerade", KREUZUNG_MM]),
    ("Kurve links %d°" % KURVE_GRAD, ["kurve", KURVE_R_MM, KURVE_GRAD]),
    ("Kurve rechts %d°" % KURVE_GRAD, ["kurve", KURVE_R_MM, -KURVE_GRAD]),
    ("Welle %.1f m" % (WELLE_MM / 1000), ["welle", WELLE_MM, WELLE_AMPL_MM, WELLE_LAMBDA_MM]),
    ("halbe Gerade %.2f m" % (GERADE_MM / 2000), ["gerade", GERADE_MM / 2]),
]

DUNKEL = "#1e1f24"
TEXT = "#e8e8ea"


def eigene_strecken():
    """Gespeicherte Strecken -> dict Name -> Pfad."""
    return {os.path.splitext(os.path.basename(p))[0]: p
            for p in sorted(glob.glob(os.path.join(STRECKEN_ORDNER, "*.json")))}


def strecke_aus_name(name):
    """Vorlage, gespeicherte Strecke (Name) oder Pfad zu einer JSON-Datei."""
    if name in VORLAGEN:
        return Strecke.vorlage(name)
    eigen = eigene_strecken()
    if name in eigen:
        return Strecke.laden(eigen[name])
    return Strecke.laden(name)


class StreckenEditor:
    def __init__(self, pfad=None):
        plt.rcParams.update({"figure.facecolor": DUNKEL, "text.color": TEXT, "toolbar": "None"})
        self.fig = plt.figure(figsize=(13, 8.4))
        try:
            self.fig.canvas.manager.set_window_title("Strecken-Baukasten")
        except Exception:
            pass
        self.ax = self.fig.add_axes([0.03, 0.05, 0.64, 0.9])
        self.teile = []
        self.start_pose = (0.0, 0.0, 0.0)
        self.startlinie_s = None
        self.name = "meine_strecke"
        self.titel = ""
        self.start_s = 300.0
        self.knoepfe = []
        x, y, b, h = 0.70, 0.9, 0.135, 0.045
        for i, (text, teil) in enumerate(TEILE):
            self._knopf([x + (i % 2) * (b + 0.01), y - (i // 2) * (h + 0.008), b, h], text,
                        lambda t=teil: self.dazu(t), "#2e4a5a")
        y -= 3 * (h + 0.008) + 0.015
        for i, (text, aktion) in enumerate((("Rückgängig", self.zurueck), ("Alles löschen", self.leeren),
                                            ("Schließen (Geraden anpassen)", self.schliessen),
                                            ("Vorlage: Beispiel 2027", lambda: self.vorlage("beispiel")),
                                            ("Vorlage: Oval", lambda: self.vorlage("oval")),
                                            ("Vorlage: Acht", lambda: self.vorlage("acht")))):
            self._knopf([x + (i % 2) * (b + 0.01), y - (i // 2) * (h + 0.008), b, h], text, aktion)
        y -= 3 * (h + 0.008) + 0.025
        self.fig.text(x, y + 0.012, "Name:", fontsize=9)
        self.t_name = TextBox(self.fig.add_axes([x + 0.05, y, 2 * b - 0.04, 0.04]), "", initial=self.name,
                              color="#30333a", hovercolor="#3a3d45")
        self.t_name.text_disp.set_color(TEXT)
        self.t_name.on_submit(self._name)
        y -= h + 0.01
        self._knopf([x, y, b, h], "Speichern", self.speichern, "#2e5a3a")
        self._knopf([x + b + 0.01, y, b, h], "Im Simulator fahren", self.fahren, "#5a4a2e")
        y -= h + 0.01
        self._knopf([x, y, 2 * b + 0.01, h], "Gespeicherte laden (nächste)", self.naechste_laden)
        self.info = self.fig.text(x, y - 0.03, "", fontsize=8.5, va="top", family="monospace")
        if pfad:
            self.laden(pfad)
        self.zeichne()

    def _knopf(self, rect, text, aktion, farbe="#33363e"):
        b = Button(self.fig.add_axes(rect), text, color=farbe, hovercolor="#4a4e58")
        b.label.set_color(TEXT)
        b.label.set_fontsize(8.5)
        b.on_clicked(lambda _e: aktion())
        self.knoepfe.append(b)

    # ---------------------------------------------------------------- Bearbeiten
    def dazu(self, teil):
        self.teile.append(list(teil))
        self.zeichne()

    def zurueck(self):
        if self.teile:
            self.teile.pop()
        self.zeichne()

    def leeren(self):
        self.teile = []
        self.zeichne()

    def vorlage(self, name):
        d = vorlage(name)
        st = Strecke.aus_dict(d)        # schliesst bei Bedarf (z. B. "kurs")
        self.start_pose = tuple(st.start)
        self.teile = [list(t) for t in st.teile]
        self.name = name + "_kopie"
        self.t_name.set_val(self.name)
        self.start_s = st.start_s_mm
        self.startlinie_s = st.startlinie_s_mm
        self.meldung = "Vorlage %s geladen" % name
        self.zeichne()

    def winkel_summe(self):
        return sum(t[2] for t in self.teile if t[0] == "kurve")

    def schliessen(self):
        if sum(1 for t in self.teile if t[0] == "gerade") < 2:
            self.meldung = "Zum Schließen braucht es mindestens zwei Geraden."
            self.zeichne()
            return
        w = self.winkel_summe()
        if abs((w + 180.0) % 360.0 - 180.0) > 0.5:
            self.meldung = ("Die Kurven ergeben zusammen %+.0f°. Für eine Runde müssen es\n"
                            "+360° oder -360° sein (bei einer Acht 0°). Erst Kurven ändern." % w)
            self.zeichne()
            return
        vorher = [t[1] for t in self.teile if t[0] == "gerade"]
        st = Strecke(teile=self.teile, start=self.start_pose, schliessen=True)
        nachher = [t[1] for t in st.teile if t[0] == "gerade"]
        self.teile = [list(t) for t in st.teile]
        diff = max(abs(a - b) for a, b in zip(vorher, nachher))
        self.meldung = "Geraden angepasst (größte Änderung %.0f mm)%s" % (
            diff, "" if diff < 30 else "\nACHTUNG: Mit echten Teilen geht das evtl. nicht genau so.")
        self.zeichne()

    def _name(self, text):
        self.name = "".join(c if c.isalnum() or c in "-_" else "_" for c in text.strip()) or "strecke"

    # ---------------------------------------------------------------- Pruefen
    def zustand(self):
        """-> (Strecke offen, Luecke mm, Winkelfehler Grad, geschlossen?)"""
        st = Strecke(teile=self.teile, start=self.start_pose, geschlossen=False) if self.teile else None
        if st is None:
            return None, 0.0, 0.0, False
        x, y, p = st.x[-1], st.y[-1], st.psi[-1]
        luecke = math.hypot(x - st.start[0], y - st.start[1])
        w = (math.degrees(p - st.start[2]) + 180.0) % 360.0 - 180.0
        return st, luecke, w, (luecke < 5.0 and abs(w) < 0.5)

    # ---------------------------------------------------------------- Speichern
    def als_dict(self, geschlossen):
        d = {"name": self.name, "titel": self.titel or self.name, "teile": self.teile,
             "start": list(self.start_pose), "geschlossen": bool(geschlossen),
             "start_s_mm": float(self.start_s)}
        if getattr(self, "startlinie_s", None) is not None:
            d["startlinie_s_mm"] = float(self.startlinie_s)
        return d

    def speichern(self):
        self._name(self.t_name.text)          # auch ohne Enter im Namensfeld
        st, luecke, w, zu = self.zustand()
        if st is None:
            self.meldung = "Leere Strecke - nichts gespeichert."
            self.zeichne()
            return None
        os.makedirs(STRECKEN_ORDNER, exist_ok=True)
        pfad = os.path.join(STRECKEN_ORDNER, self.name + ".json")
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(self.als_dict(zu), f, indent=1, ensure_ascii=False)
        self.meldung = "gespeichert: strecken/%s.json%s" % (
            self.name, "" if zu else "\n(nicht geschlossen -> wird als offene Strecke gefahren)")
        self.zeichne()
        return pfad

    def laden(self, pfad):
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        self.teile = [list(t) for t in d.get("teile", [])]
        self.name = d.get("name") or os.path.splitext(os.path.basename(pfad))[0]
        self.titel = d.get("titel", "")
        self.start_s = float(d.get("start_s_mm", 300.0))
        self.start_pose = tuple(d.get("start", (0.0, 0.0, 0.0)))
        self.startlinie_s = d.get("startlinie_s_mm")
        if hasattr(self, "t_name"):
            self.t_name.set_val(self.name)
        self.meldung = "geladen: %s" % os.path.basename(pfad)

    def naechste_laden(self):
        liste = list(eigene_strecken().values())
        if not liste:
            self.meldung = "Noch keine gespeicherten Strecken in PC/Simulation/strecken."
            self.zeichne()
            return
        self._lade_i = (getattr(self, "_lade_i", -1) + 1) % len(liste)
        self.laden(liste[self._lade_i])
        self.zeichne()

    def fahren(self):
        pfad = self.speichern()
        if not pfad:
            return
        from .oberflaeche import LiveSim
        from .simulation import SimEinstellungen
        from .pfade import FAHRTEN
        LiveSim(FAHRTEN, SimEinstellungen(strecke=pfad))
        plt.show(block=False)

    # ---------------------------------------------------------------- Zeichnen
    def zeichne(self):
        ax = self.ax
        ax.clear()
        ax.set_facecolor("#5b5e66")
        ax.set_aspect("equal")
        ax.tick_params(colors="#a0a4ae", labelsize=8)
        st, luecke, w, zu = self.zustand()
        if st is not None:
            halb = SPURBREITE_MM / 2.0
            nx, ny = -np.sin(st.psi), np.cos(st.psi)
            for o, farbe in ((halb, "#111111"), (halb - LINIE_MM, "#f2f2f2")):
                lx, ly = st.x + o * nx, st.y + o * ny
                rx, ry = st.x - o * nx, st.y - o * ny
                # stueckweise fuellen, damit Kreuzungen sauber aussehen
                for i0 in range(0, len(st.x) - 1, 40):
                    i1 = min(len(st.x), i0 + 41)
                    poly = np.concatenate([np.stack([lx[i0:i1], ly[i0:i1]], -1),
                                           np.stack([rx[i0:i1], ry[i0:i1]], -1)[::-1]])
                    ax.add_patch(Polygon(poly / 1000.0, closed=True, facecolor=farbe, edgecolor=farbe,
                                         lw=0.6))
            ax.plot(st.x / 1000.0, st.y / 1000.0, color="#4fc3f7", lw=0.6, ls="--")
            # Teilgrenzen und Nummern
            for i, s0 in enumerate(st.teil_grenzen[:-1]):
                j = int(np.searchsorted(st.s, s0))
                j = min(j, len(st.x) - 1)
                px, py, pp = st.x[j], st.y[j], st.psi[j]
                ax.plot([(px + halb * -math.sin(pp)) / 1000, (px - halb * -math.sin(pp)) / 1000],
                        [(py + halb * math.cos(pp)) / 1000, (py - halb * math.cos(pp)) / 1000],
                        color="#ff9e3d", lw=0.8)
                sm = (st.teil_grenzen[i] + st.teil_grenzen[i + 1]) / 2
                k = min(int(np.searchsorted(st.s, sm)), len(st.x) - 1)
                ax.text(st.x[k] / 1000, st.y[k] / 1000, str(i + 1), color="#333", fontsize=7,
                        ha="center", va="center")
            # Start (gruen) und Ende (rot)
            sx0, sy0, sp0 = st.start[0] / 1000, st.start[1] / 1000, st.start[2]
            ax.annotate("", xy=(sx0 + 0.35 * math.cos(sp0), sy0 + 0.35 * math.sin(sp0)), xytext=(sx0, sy0),
                        arrowprops=dict(color="#3ddc84", width=3, headwidth=10))
            if self.startlinie_s is not None:
                lx, ly, lp = st.punkt(min(self.startlinie_s, st.laenge))
                ax.plot([(lx - 140 * math.sin(lp)) / 1000, (lx + 140 * math.sin(lp)) / 1000],
                        [(ly + 140 * math.cos(lp)) / 1000, (ly - 140 * math.cos(lp)) / 1000],
                        color="#111", lw=3, ls=(0, (2, 1)))
            ex, ey, ep = st.x[-1] / 1000, st.y[-1] / 1000, st.psi[-1]
            ax.annotate("", xy=(ex + 0.3 * math.cos(ep), ey + 0.3 * math.sin(ep)), xytext=(ex, ey),
                        arrowprops=dict(color="#ff5370", width=3, headwidth=10))
            # Auto am Startpunkt
            sx, sy, sp = st.punkt(min(self.start_s, st.laenge))
            ax.plot(sx / 1000, sy / 1000, "o", color="#ffcb6b", ms=6)
            ax.update_datalim(np.stack([st.x / 1000, st.y / 1000], -1))
            ax.autoscale_view()
            x0, x1 = ax.get_xlim()
            y0, y1 = ax.get_ylim()
            ax.set_xlim(x0 - 0.5, x1 + 0.5)
            ax.set_ylim(y0 - 0.5, y1 + 0.5)
        else:
            ax.set_xlim(-1, 3)
            ax.set_ylim(-1.5, 1.5)
        ax.grid(True, color="#777a82", lw=0.4)
        ax.set_xlabel("m", color="#a0a4ae")
        n_g = sum(1 for t in self.teile if t[0] == "gerade")
        n_k = sum(1 for t in self.teile if t[0] == "kurve")
        laenge = st.laenge if st is not None else 0.0
        z = ["Teile: %d (%d Geraden, %d Kurven)" % (len(self.teile), n_g, n_k),
             "Länge: %.2f m" % (laenge / 1000.0)]
        if st is not None:
            z.append("Kurven zusammen: %+.0f°" % self.winkel_summe())
            z.append("Lücke zum Start: %.0f mm, Winkel %+.1f°" % (luecke, w))
            z.append("GESCHLOSSEN" if zu else "noch offen")
        z += ["", "Teile: Kurve R %.0f mm (Mitte), %d°; Gerade %.0f mm" % (KURVE_R_MM, KURVE_GRAD, GERADE_MM),
              "(aus dem Bild im Regelwerk; echte Teile nachmessen", " und in nxpsim/strecke.py eintragen)", "",
              getattr(self, "meldung", "")]
        self.info.set_text("\n".join(z))
        ax.set_title("%s  (grün = Start, rot = Ende, gelb = Auto, Zahlen = Teil-Nr.)" % self.name,
                     color=TEXT, fontsize=10)
        self.fig.canvas.draw_idle()

    def speichere_bild(self, pfad):
        self.fig.savefig(pfad, dpi=90, facecolor=DUNKEL)
