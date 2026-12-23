"""Kamera-Programm 3.0 ohne Hardware: ein Bild auswerten, mit dem K64 reden, ins Bild malen.

main.py (auf der Kamera) holt Bilder und Zeichen von der UART und ruft diese Klasse auf. Die PC-Tests (und spaeter die
Simulation) benutzen dieselbe Klasse, so wie car_app.c beim K64.

    app = KameraApp()
    app.zeile_vom_k64(zeile)            # jede Zeile vom K64 ($S, $Q)
    e, senden = app.bild(buf, dt_ms)    # jedes Bild: Ergebnis (bogen.Ergebnis) und Zeilen an den K64 ($L, $P)
    app.zeichnen(img)                   # nur mit IDE

Gas (ab 3.0.0-beta.3): Wie viel Gas es in Kurven und kurz vor dem Halt gibt, rechnet die Kamera aus (gasabzug), aus GAS,
GASK und KRV im Profil. Der K64 bekommt als GASK das kleinste Gas (GAS_LANGSAM), als KRV 5000 und im Feld kruemmung von
$L, wie weit er zwischen GAS und GASK gehen soll (0 = GAS, 5000 = GASK).

Von selbst anhalten (HALT im Profil, nur Testfahrten): so viele Meter nach dem Start erst langsam, dann "ungueltig".

Werte fuer den K64 ($P): aus dem Profil in einstellungen.py. Geschickt wird, sobald der K64 einen $S mit dem Feld
"werte" schickt (Firmware ab 3.0), noch einmal nach einem Neustart des K64 (werte faellt auf 0), nie waehrend der
Fahrt. Antwortet der K64 mit "nicht im Stand", schickt die Kamera den Wert spaeter noch einmal. Lehnt er einen Wert ab,
meldet sie nur noch "ungueltig" (Grund 8), damit das Auto nicht mit falschen Werten losfaehrt.
"""
import bogen
import boden
import einstellungen as E
import protokoll as P
import spur

REIHENFOLGE = ("KP", "KD", "GL", "GAS", "GASK", "KRV", "WN", "WM", "WF", "P1", "P2", "MESS",
               "PP", "TEMPO", "DREH", "VOR", "LV")
NUR_PP = ("PP", "TEMPO", "DREH", "VOR", "LV")   # nur fuer Pure Pursuit; kennt der K64 erst ab Firmware 3.1 (LV: ab 3.2)
KRV_VOLL = 5000       # Feld kruemmung in $L: ab diesem Wert nimmt der K64 das kleinste Gas (hoechster erlaubter Wert)
P_JE_BILD = 2         # so viele $P-Zeilen hoechstens pro Bild (UART nicht verstopfen)
P_NOCHMAL_MS = 1000   # keine Antwort: so lange warten, dann noch einmal schicken
W, H = 320, 240


class KameraApp:
    def __init__(self, profil=None):
        self.profil = profil or E.PROFIL
        self.werte = dict(E.PP_STANDARD)  # immer mitschicken, sonst behielte der K64 Pure Pursuit vom vorigen Profil
        self.werte["LV"] = E.LENK_VERSATZ_US
        self.werte.update(E.PROFILE[self.profil])
        self.kamera_werte = dict(E.KAMERA_STANDARD)       # was nur die Kamera braucht, geht nicht an den K64
        for name in self.kamera_werte:
            if name in self.werte:
                self.kamera_werte[name] = self.werte.pop(name)
        if "TEMPO" not in self.werte:     # Tempo bei diesem Gas, fuer das Vorausrechnen im K64
            self.werte["TEMPO"] = int(spur.Spur.tabelle(E.TEMPO_TABELLE, 1000 + self.werte["GAS"]))
        self.gas, self.gas_kurve, self.krv = self.werte["GAS"], self.werte["GASK"], max(1, self.werte["KRV"])
        self.werte["GASK"] = min(E.GAS_LANGSAM, self.gas)
        self.werte["KRV"] = KRV_VOLL
        self.halt_m = self.kamera_werte["HALT"]
        self.fahrt_m = 0.0        # Weg (m) seit dem Start dieser Fahrt
        self.halt = 0             # 0 = faehrt normal, 1 = langsam vor dem Halt, 2 = Halt (ungueltig, der K64 stoppt)
        self.spur = spur.Spur()
        self.spur.innen_l, self.spur.innen_r = float(self.kamera_werte["INNEN_L"]), float(self.kamera_werte["INNEN_R"])
        self.spur.versatz_us = float(self.werte["LV"])
        self.uhr = 0.0            # ms seit dem Start (Summe der dt)
        self.seq = 0
        self.k64 = None           # letzter $S als dict (protokoll.lies_S)
        self.k64_zeile = ""
        self.k64_uhr = -1e9
        self.k64_neu = False      # K64 versteht Version 2 (Kruemmung in $L, $P)
        self.k64_werte_max = 0
        self.antwort = {}         # name -> (wert, status) aus $Q
        self.abgelehnt = []       # Namen, die der K64 nicht annimmt: dann nur "ungueltig", das Auto startet nicht
        self.offen = []           # Namen, die noch geschickt werden muessen
        self.gesendet = {}        # name -> uhr beim Schicken
        self.meldungen = []       # Texte fuers Terminal (z. B. abgelehnte Werte), main.py holt sie ab
        self.k64_war_frisch = False   # fuer die Meldung, wenn der $S-Status ausbleibt oder wiederkommt
        self.k64_fehlte = False
        self.e = None
        self.letzte = ""          # letzte $L-Zeile
        self.qualitaet = 0
        self.zaehler = {}         # Grund -> Anzahl (seit dem letzten Abholen)
        self.n_knick = 0          # Bilder mit Knick / mit Startsuche seit dem letzten Abholen (Diagnose)
        self.n_start = 0
        self.diag = (0, 0)        # (Knick, Startsuche) in der letzten Sekunde, fuer die zweite Statuszeile
        self.n_bilder = 0

    # ------------------------------------------------------------------ K64
    def _alle_schicken(self):
        self.offen = [n for n in REIHENFOLGE if n in self.werte]
        self.abgelehnt = []
        self.antwort = {}
        self.gesendet = {}

    def zeile_vom_k64(self, zeile):
        """Eine Textzeile vom K64 verarbeiten ($S oder $Q, alles andere wird ignoriert)."""
        if zeile.startswith("$S"):
            d = P.lies_S(zeile)
            if d is None:
                return
            self.k64, self.k64_zeile, self.k64_uhr = d, zeile.strip(), self.uhr
            if d["werte"] is None:
                self.k64_neu = False          # alte Firmware: ohne $P und ohne Kruemmung
                return
            if not self.k64_neu:
                self.k64_neu = True
                self._alle_schicken()
                self.meldungen.append("K64 meldet sich (Firmware ab 3.0): schicke Profil '%s'" % self.profil)
            elif d["werte"] == 0 and self.k64_werte_max > 0:
                self._alle_schicken()
                self.k64_werte_max = 0
                self.meldungen.append("K64 neu gestartet: schicke Profil '%s' noch einmal" % self.profil)
            if d["werte"] > self.k64_werte_max:
                self.k64_werte_max = d["werte"]
        elif zeile.startswith("$Q"):
            q = P.lies_Q(zeile)
            if q is None:
                return
            name, wert, status = q
            self.antwort[name] = (wert, status)
            self.gesendet.pop(name, None)
            if status == 2 and name not in self.offen:
                self.offen.append(name)       # nach der Fahrt noch einmal
            elif status == 3 and name in NUR_PP and (not self.werte["PP"] or not self.werte[name]):
                self.antwort[name] = (0, 0)   # aeltere Firmware kennt den Wert nicht, dieses Profil braucht ihn auch nicht
            elif status in (1, 3):
                if name in self.werte and name not in self.abgelehnt:
                    self.abgelehnt.append(name)
                self.meldungen.append("K64 lehnt %s = %s ab: %s (gilt: %d). So faehrt das Auto nicht los." % (
                    name, self.werte.get(name), P.Q_STATUS.get(status, "?"), wert))

    def k64_frisch(self):
        return self.k64 is not None and self.uhr - self.k64_uhr <= E.STATUS_ALT_MS

    def _p_zeilen(self):
        """$P-Zeilen fuer dieses Bild."""
        if not self.k64_neu or not self.k64_frisch() or self.k64["zustand"] in (2, 3):
            return []
        for name, t in list(self.gesendet.items()):       # verlorene Antworten: noch einmal
            if self.uhr - t > P_NOCHMAL_MS and name not in self.offen:
                self.offen.append(name)
        out = []
        while self.offen and len(out) < P_JE_BILD:
            name = self.offen.pop(0)
            out.append(P.nachricht_P(name, self.werte[name]))
            self.gesendet[name] = self.uhr
        return out

    def werte_text(self):
        """Kurz fuer Statuszeile und Terminal: Stand der Werte im K64."""
        if self.k64 is None:
            return "kein K64"
        if not self.k64_neu:
            return "K64 alt (ohne Werte)"
        n_ok = sum(1 for n in self.werte if self.antwort.get(n, (0, -1))[1] == 0)
        schlecht = [n for n in self.werte if self.antwort.get(n, (0, -1))[1] in (1, 3)]
        if schlecht:
            return "Werte %d/%d, abgelehnt: %s" % (n_ok, len(self.werte), " ".join(schlecht))
        return "Werte %d/%d" % (n_ok, len(self.werte))

    # ------------------------------------------------------------------ Gas, Halt
    def gasabzug(self, kr):
        """Wert fuers Feld kruemmung in $L: wie viel weniger Gas als GAS (0 = keins weg, KRV_VOLL = nur GAS_LANGSAM).
        kr: Kruemmung der Spur (1/km). In Kurven GASK ab KRV, dazwischen linear, wie es bis beta.2 der K64 rechnete."""
        spanne = self.gas - self.werte["GASK"]
        if spanne <= 0:
            return 0
        if self.halt:
            return KRV_VOLL
        weg = max(0, self.gas - self.gas_kurve) * min(1.0, abs(kr) / self.krv)
        return min(KRV_VOLL, int(KRV_VOLL * weg / spanne + 0.5))

    def halt_pruefen(self, e):
        """Testfahrt (HALT im Profil): HALT Meter nach dem Start anhalten, die letzten HALT_LANGSAM_M langsam. Der Weg
        kommt aus dem Gas-Puls, stimmt also nur ungefaehr. Steht das Auto wieder, zaehlt es von vorn."""
        if not self.k64_frisch():
            return                        # Status fehlt gerade: so weitermachen
        if self.k64["modus"] != 0 or self.k64["zustand"] != P.FAEHRT:
            self.fahrt_m, self.halt = 0.0, 0
            return
        self.fahrt_m += self.spur.ds / 1000.0
        if not self.halt_m:
            return
        halt = 2 if self.fahrt_m >= self.halt_m else 1 if self.fahrt_m >= self.halt_m - E.HALT_LANGSAM_M else 0
        if halt == 2 and self.halt != 2:
            self.meldungen.append("Testfahrt zu Ende: Halt nach %.1f m (HALT im Profil)" % self.fahrt_m)
        self.halt = halt
        if halt == 2:
            e.gueltig = False
            e.grund = 7

    def werte_pruefen(self, e):
        """Nimmt der K64 einen Wert nicht an (z. B. GAS ueber 150 mit Firmware 3.1), wuerde er mit einem alten Wert
        fahren, waehrend Kamera und Regler mit dem neuen rechnen. Dann lieber gar nicht losfahren."""
        if self.abgelehnt and self.k64_neu and self.k64["zustand"] != P.FAEHRT:
            e.gueltig = False
            e.grund = 8

    # ------------------------------------------------------------------ Bild
    def bild(self, buf, dt_ms):
        """Ein Graubild (320 x 240, bytes) auswerten. -> (bogen.Ergebnis, Zeilen an den K64)."""
        self.uhr += dt_ms
        servo = esc = 0                   # 0 = unbekannt: das Gedaechtnis bewegt sich dann nicht
        frisch = self.k64_frisch()        # letzter $S hoechstens STATUS_ALT_MS alt (der K64 sendet alle 100 ms)
        if frisch:
            servo, esc = self.k64["servo_us"], self.k64["esc_us"]
        if frisch != self.k64_war_frisch and self.k64 is not None:
            if not frisch:
                self.meldungen.append("K64-Status fehlt seit %d ms: Gas und Lenkung unbekannt, Gedaechtnis steht"
                                      % E.STATUS_ALT_MS)
                self.k64_fehlte = True
            elif self.k64_fehlte:
                self.meldungen.append("K64-Status wieder da")
        self.k64_war_frisch = frisch
        e = self.spur.bild(buf, dt_ms, servo, esc)
        self.e = e
        self.halt_pruefen(e)
        self.werte_pruefen(e)
        L, R = self.spur.links, self.spur.rechts
        beide = sum(1 for i in range(len(L)) if L[i] >= 0 and R[i] >= 0)
        self.qualitaet = beide * 100 // max(1, len(L))
        flags = (P.GUELTIG if e.gueltig else 0) | (P.KREUZUNG if (e.kreuz_gerade or e.knicke) else 0)
        kr = self.gasabzug(e.kruemmung * 1000.0) if e.gueltig else 0
        self.letzte = P.nachricht_L(self.seq, flags, e.werte[0], e.werte[1], e.werte[2], self.qualitaet,
                                    kr if self.k64_neu else None)
        self.seq = (self.seq + 1) & 255
        self.n_bilder += 1
        if e.gueltig and not e.gedaechtnis:
            g = "ok"
        elif e.gueltig:
            g = "Gedaechtnis (Startsuche weicht ab)" if self.spur.start_abgelehnt else "Gedaechtnis"
        else:
            g = bogen.GRUENDE.get(e.grund, "?")
        self.zaehler[g] = self.zaehler.get(g, 0) + 1
        if e.knicke:
            self.n_knick += 1
        if self.spur.art == "start" and e.gueltig and not e.gedaechtnis:
            self.n_start += 1
        return e, [self.letzte] + self._p_zeilen()

    def zaehler_abholen(self):
        """Wie oft seit dem letzten Abholen ok / Gedaechtnis / welcher Grund. Setzt zurueck. Merkt auch, in wie vielen
        Bildern ein Knick war und die Startsuche (ohne Gedaechtnis) galt (self.diag, Terminal und zweite Statuszeile)."""
        z = self.zaehler
        self.zaehler = {}
        self.diag = (self.n_knick, self.n_start)
        self.n_knick = self.n_start = 0
        return z

    def diagnosezeile(self):
        """Zweite Zeile fuer die IDE: wie gesucht wurde, ob der K64-Status frisch ist, Knick/Startsuche je Sekunde."""
        e, s = self.e, self.spur
        if e is None:
            art = "-"
        elif e.gedaechtnis:
            art = "Start abgel." if s.start_abgelehnt else "Gedaechtnis"
        else:
            art = "Fenster" if s.art == "fenster" else "Start"
        k = "-" if self.k64 is None else ("frisch" if self.k64_frisch() else "alt")
        return "%s | K64 %s | Knick %d/s | Start %d/s" % (art, k, self.diag[0], self.diag[1])

    def statuszeile(self):
        """Eine kurze Zeile fuer die IDE: Ergebnis, K64, Werte."""
        e = self.e
        if e is None:
            t = "-"
        elif e.gueltig:
            t = ("Ged. %d mm" % int(e.weg_ohne_mm)) if e.gedaechtnis else ("ok %d Pkt" % sum(1 for b in e.benutzt if b))
            t += ", R " + bogen.radius_text(e.kruemmung)
            if e.kreuz_gerade:
                t += ", Kreuz"
        else:
            t = "UNGUELTIG: " + bogen.GRUENDE.get(e.grund, "?")
        k = "K64 -"
        if self.k64 is not None:
            k = "%s %s" % (P.MODI.get(self.k64["modus"], "?"), P.ZUSTAENDE.get(self.k64["zustand"], "?"))
        return "%s | %s | %s" % (t, k, self.werte_text())

    # ------------------------------------------------------------------ Zeichnen (nur mit IDE)
    def zeichnen(self, img):
        """Kanten, Mittelpunkte, Weg der Spurmitte und Zielpunkte ins Kamerabild malen (Firmware 5: Tupel)."""
        e, s = self.e, self.spur
        if e is None:
            return
        for i, v in enumerate(s.zeilen):              # Kanten: weisse Kreuze auf den schwarzen Linien
            for u in (s.links[i], s.rechts[i]):
                if u >= 0:
                    img.draw_cross((u, v), color=255, size=2)
        for i, a in enumerate(s.kanten.umriss):       # Umriss des eigenen Autos (AUTO_UMRISS): graue Striche
            if a is not None:
                img.draw_line((a[0], s.zeilen[i] - 2, a[0], s.zeilen[i] + 2), color=128)
                img.draw_line((a[1], s.zeilen[i] - 2, a[1], s.zeilen[i] + 2), color=128)
        for m in e.mitten[::2]:                       # Mittelpunkte (jeder zweite): schwarze Kreise
            q = boden.bild(m[0], m[1])
            if q is not None and 0 <= q[0] < W and 0 <= q[1] < H:
                img.draw_circle((int(q[0]), int(q[1]), 2), color=0)
        pts = []                                      # Weg der Spurmitte: schwarze Linie (Gedaechtnis: grau)
        if e.gueltig and not e.gedaechtnis and e.bogen is not None:
            weg = bogen.Weg(e.bogen, e.naehe, e.reichweite)
            d = 100.0
            while d <= 1500.0:
                p = weg.punkt(d)
                if p is not None:
                    pts.append(p)
                d += 100.0
        elif e.gedaechtnis and s.pfad:
            pts = s.pfad[::2]
        farbe = 128 if e.gedaechtnis else 0
        alt = None
        for p in pts:
            q = boden.bild(p[0], p[1])
            if q is None or not (-50 < q[0] < W + 50 and 0 <= q[1] < H):
                alt = None
                continue
            if alt is not None:
                img.draw_line((int(alt[0]), int(alt[1]), int(q[0]), int(q[1])), color=farbe, thickness=2)
            alt = q
        if e.gueltig:                                 # Zielpunkte: grosse schwarze Kreuze
            for p in e.ziele:
                if p is not None:
                    q = boden.bild(p[0], p[1])
                    if q is not None and 0 <= q[0] < W and 0 <= q[1] < H:
                        img.draw_cross((int(q[0]), int(q[1])), color=0, size=6, thickness=2)
        for (_seite, x, y) in e.knicke:               # Knick (Ecke der Kreuzung): Kreis
            q = boden.bild(x, y)
            if q is not None and 0 <= q[0] < W and 0 <= q[1] < H:
                img.draw_circle((int(q[0]), int(q[1]), 6), color=255, thickness=2)
        for (x, y) in e.kreuz_punkte:                 # Kreuzung: letzte Kante vor und erste hinter der Luecke, Quadrat
            q = boden.bild(x, y)
            if q is not None and 0 <= q[0] < W and 0 <= q[1] < H:
                img.draw_rectangle((int(q[0]) - 5, int(q[1]) - 5, 11, 11), color=255, thickness=2)
        img.draw_rectangle((0, 0, W, 11), color=0, fill=True)
        img.draw_string((2, 1), self.statuszeile()[:52], color=255)
        img.draw_rectangle((0, 11, W, 11), color=0, fill=True)     # zweite Zeile, noch ueber der obersten Suchzeile
        img.draw_string((2, 12), self.diagnosezeile()[:52], color=255)
