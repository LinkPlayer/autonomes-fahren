"""Spur (3.0): ein Bild auswerten. Kantenbild -> Kanten -> Mittelpunkte und Bogen -> nah / mitte / fern.

Benutzen main.py auf der Kamera und der Pruefstand am PC gleich:
    s = Spur()
    e = s.bild(buf, dt_ms, servo_us, faehrt)   # buf: Graubild 320 x 240 -> bogen.Ergebnis

Gedaechtnis (Doku/Notizen.md, 3.0):
  - Gemerkt wird der Weg der Spurmitte (Punkte in mm), bis zur Reichweite auf dem Bogen, dahinter gerade weiter.
  - Vor jedem Bild wird er um die Fahrt seit dem letzten Bild zurueckgeschoben: Weg aus dem Tempo (Gas-Puls im
    $S-Status des K64, TEMPO_TABELLE), Drehung aus dem Lenkwinkel (Servo-Puls im $S-Status).
  - Gesucht wird dann nur in Fenstern um die vorhergesagten Randlinien. Findet das nichts Brauchbares, sucht die
    Kamera wie beim Start.
  - Sieht die Kamera keinen brauchbaren Bogen, kommen die Werte aus dem Gedaechtnis, hoechstens NOTHALT_MM weit und
    hoechstens GEDAECHTNIS_MS lang. Danach: ungueltig (Not-Halt), der K64 haelt nach 300 ms an.

Rechenzeit (20.12.): Auf der Kamera kostet vor allem jede neue Kommazahl Zeit (Speicher holen, aufraeumen). Deshalb
rechnen vorhersage() und merken() Gleiches nur einmal. self.zeiten zaehlt die Zeit je Stufe (main.py zeigt sie an).
"""
import math

import boden
import bogen
import einstellungen as E
import kanten
import kantenbild

try:                                    # Kamera (MicroPython)
    from time import ticks_us as _us, ticks_diff as _diff
except ImportError:                     # PC
    from time import perf_counter as _pc

    def _us():
        return int(_pc() * 1000000)

    def _diff(a, b):
        return a - b

W, H = 320, 240
SCHRITT_MM = 50.0        # Abstand der gemerkten Punkte
FENSTER_SCHRITT_MM = 100.0
STUFEN = ("Kantenbild", "Suche+Bogen", "Gedaechtnis")   # Reihenfolge in self.zeiten


class Spur:
    def __init__(self, gedaechtnis=True):
        self.gedaechtnis = gedaechtnis   # False: jedes Bild fuer sich (zum Vergleichen auf dem Pruefstand)
        kantenbild.karte(W, H)           # grosses Feld (75 KB) zuerst holen, solange der Speicher noch am Stueck frei ist
        self.zeilen = kanten.suchzeilen()
        self.band = kantenbild.Band(self.zeilen)
        self.tab = boden.Zeilen(self.zeilen)
        self.kanten = kanten.Kanten(self.zeilen)
        kantenbild.waehlen()
        import viper
        viper.meldung(bogen.ulab_probe())   # prueft ulab einmal gegen Python, sonst Python
        # Abstaende der gemerkten Punkte: SCHRITT_MM, 2 * SCHRITT_MM, ... bis VORHERSAGE_MM
        self.abstaende = [SCHRITT_MM * k for k in range(1, int(E.VORHERSAGE_MM / SCHRITT_MM) + 1)]
        # Halbe Fensterbreite (Pixel) je Suchzeile und Spalte, einmal beim Start: FENSTER_MM geteilt durch mm je Pixel
        # an dieser Stelle (3 ... 40), 0 = dort kein Boden. Spart in vorhersage() das Rechnen in jedem Bild.
        self.halb_tab = [bytearray(W) for _ in self.tab.x]   # erst alle Felder am Stueck, dann fuellen
        for xi, t in zip(self.tab.x, self.halb_tab):
            for j in range(W - 1):
                mmpx = abs(xi[j + 1] - xi[j])
                if 0.0 < mmpx < 1e6:
                    t[j] = max(3, min(40, int(E.FENSTER_MM / mmpx + 0.5)))
        self.zeiten = [0, 0, 0]   # Mikrosekunden je Stufe (STUFEN), aufsummiert; main.py setzt zurueck
        self.karte = None
        self.links = self.rechts = None
        self.pfad = None          # gemerkter Weg der Spurmitte [(x, y)], aktuelles Auto, mm
        self.kruemmung = 0.0
        self.weg_ohne = 0.0       # mm seit dem letzten gesehenen Bogen
        self.zeit_ohne = 0.0      # ms seit dem letzten gesehenen Bogen
        self.uhr = 0.0            # ms seit dem Start (Summe der dt)
        self.servo_verlauf = []   # (uhr, servo_us) der letzten SERVO_VERZUG_MS
        self.vorher_l = self.vorher_r = None
        self.art = "start"        # wie in diesem Bild gesucht wurde: "start" oder "fenster"
        self.kreuzung_bis = -1.0  # bis zu dieser Uhrzeit (ms) gilt die zuletzt gesehene Kreuzung
        self.knicke_vorher = []   # Knicke des letzten Bildes (Hysterese in bogen.knick)
        self.start_zweifel = 0    # so viele Bilder hintereinander wich die Startsuche vom Gedaechtnis ab
        self.start_abgelehnt = False   # in diesem Bild: Startsuche wich ab, Werte aus dem Gedaechtnis
        self.fenster_zweifel = 0  # so viele Bilder hintereinander passte die Fenstersuche nicht zum Gedaechtnis
        self.hell_bilder = 0      # so viele Bilder hintereinander war die Spur nur ohne die Regel JENSEITS_HELLER zu sehen
        self.kurven_werte(E.KAMERA_STANDARD)    # Kurven innen fahren, danach auf der Seite bleiben (Profil, kamera_app)
        self.seite_neu()
        self.ds = 0.0             # Weg (mm) seit dem letzten Bild, aus dem Gas-Puls
        self.versatz_us = 0.0     # Lenkmitte verschoben: LENK_TABELLE liegt so viele us hoeher (kamera_app, LV)

    # ------------------------------------------------------------------ Bewegung
    def bewegen(self, ds, kappa):
        """Gemerkten Weg um die Fahrt ds (mm) mit Kruemmung kappa (1/mm, + = rechts) ins neue Auto umrechnen."""
        if self.pfad is None or ds <= 0.0:
            return
        dth = kappa * ds
        if abs(kappa) < 1e-9:
            px, py = 0.0, ds
        else:
            px, py = (1.0 - math.cos(dth)) / kappa, math.sin(dth) / kappa
        c, s = math.cos(dth), math.sin(dth)
        neu = []
        for x, y in self.pfad:
            dx, dy = x - px, y - py
            neu.append((dx * c - dy * s, dx * s + dy * c))
        k = 0                     # was hinter dem Auto liegt, braucht es nicht mehr (einen Punkt fuer die Richtung behalten)
        while k + 1 < len(neu) and neu[k + 1][1] <= 0.0:
            k += 1
        self.pfad = neu[k:] if len(neu) - k >= 2 else None

    @staticmethod
    def tabelle(T, x, weiter=True):
        """Lineare Tabelle ((x, y), ...), x aufsteigend. Ausserhalb: mit der letzten Steigung weiter (weiter=True)
        oder der Randwert."""
        if x <= T[0][0]:
            return T[0][1]
        for k in range(1, len(T)):
            if x <= T[k][0]:
                (a, va), (b, vb) = T[k - 1], T[k]
                return va + (vb - va) * (x - a) / (b - a)
        if not weiter:
            return T[-1][1]
        (a, va), (b, vb) = T[-2], T[-1]
        return vb + (vb - va) * (x - b) / (b - a)

    def tempo_aus_gas(self, esc_us):
        """Gas-Puls (us) -> Tempo in mm/s (TEMPO_TABELLE; 0 = unbekannt oder Motor aus)."""
        return self.tabelle(E.TEMPO_TABELLE, esc_us) if esc_us > E.TEMPO_TABELLE[0][0] else 0.0

    def kappa_aus_servo(self, servo_us, tempo=0.0):
        """Servo-Puls von vor SERVO_VERZUG_MS -> Kruemmung der Fahrt in 1/mm (+ = rechts). 0 = unbekannt.
        tempo (mm/s): Mehr als HAFT_QUER halten die Reifen nicht, dann wird die Kurve weiter."""
        jetzt = self.uhr
        self.servo_verlauf.append((jetzt, servo_us))
        while len(self.servo_verlauf) > 1 and self.servo_verlauf[1][0] <= jetzt - E.SERVO_VERZUG_MS:
            del self.servo_verlauf[0]
        s = self.servo_verlauf[0][1]
        if not s:
            return 0.0
        k = self.tabelle(E.LENK_TABELLE, s - self.versatz_us, weiter=False) / 1000.0
        if tempo > 0.0:
            g = E.HAFT_QUER * 1000.0 / (tempo * tempo)
            if k > g:
                k = g
            elif k < -g:
                k = -g
        return k


    def start_weicht_ab(self, e2):
        """Die Fenstersuche fand nichts, die Startsuche (ohne Gedaechtnis) aber einen Bogen. Liegt dessen naher
        Zielpunkt mehr als START_ABWEICHUNG_MM neben dem aus dem Gedaechtnis (oder der mittlere mehr als
        START_ABWEICHUNG_MITTE_MM), kann es ein Seitenarm oder eine Stoerung sein. Dann zaehlt er erst, wenn das
        START_BESTAETIGEN Bilder hintereinander so ist; bis dahin faehrt das Auto nach dem Gedaechtnis.
        -> True: (noch) nicht nehmen."""
        nah, mitte = self.pfad_punkt(E.ZIEL_MM[0]), self.pfad_punkt(E.ZIEL_MM[1])
        if nah is None or (abs(e2.ziele[0][0] - nah[0]) <= E.START_ABWEICHUNG_MM and
                           (mitte is None or abs(e2.ziele[1][0] - mitte[0]) <= E.START_ABWEICHUNG_MITTE_MM)):
            self.start_zweifel = 0
            return False
        self.start_zweifel += 1
        if self.start_zweifel >= E.START_BESTAETIGEN:
            self.start_zweifel = 0
            return False
        return True

    def heller_boden(self, buf):
        """Das Auto steht, und die Startsuche findet nichts: Ist der Boden heller als die Spur (Halle mit weissem Boden)? Dann
        verwirft die Regel JENSEITS_HELLER jede Randlinie. Sieht die Suche ohne die Regel HELL_BILDER Bilder hintereinander
        beide Randlinien sauber im richtigen Abstand, bleibt die Regel bis zum Ausschalten aus (Meldung im Terminal)."""
        k = self.kanten
        an = k.jenseits
        k.jenseits = 1000
        l, r = k.start(self.karte, buf, self.zeilen)
        e = bogen.auswerten(self.tab, l, r)
        if (e.gueltig and len(e.links) >= 4 and len(e.rechts) >= 4 and sum(1 for u in e.benutzt if u) >= 14 and
                e.rest_mm < 10.0):
            self.hell_bilder += 1
        else:
            self.hell_bilder = 0
        if self.hell_bilder < E.HELL_BILDER:
            k.jenseits = an
        else:
            import viper
            viper.meldung("Boden ist heller als die Spur: Regel JENSEITS_HELLER aus")

    def springt(self, e):
        """Liegt der mittlere Zielpunkt der Fenstersuche mehr als SPRUNG_ZIEL_MM neben dem aus dem Gedaechtnis? In 17 431
        Bildern vom 22. und 23.12. waren es hoechstens 84 mm. Nach START_BESTAETIGEN Bildern hintereinander zaehlt er
        trotzdem (dann ist wohl das Gedaechtnis falsch). -> True: (noch) nicht nehmen."""
        p = self.pfad_punkt(E.ZIEL_MM[1])
        if p is not None:
            dx, dy = e.ziele[1][0] - p[0], e.ziele[1][1] - p[1]
            g = E.SPRUNG_ZIEL_MM + E.FENSTER_WACHS * self.weg_ohne
            if dx * dx + dy * dy > g * g:
                self.fenster_zweifel += 1
                if self.fenster_zweifel < E.START_BESTAETIGEN:
                    return True
        self.fenster_zweifel = 0
        return False

    # ------------------------------------------------------------------ Gedaechtnis
    def merken(self, e):
        """Weg der Spurmitte aus einem gueltigen Bogen (bogen.weg_punkt: davor und dahinter gerade)."""
        if not self.gedaechtnis:
            return
        pfad = []
        weg = bogen.Weg(e.bogen, e.naehe, e.reichweite)   # wie bogen.weg_punkt, Gemeinsames nur einmal
        for d in self.abstaende:
            p = weg.punkt(d)
            if p is not None:
                pfad.append(p)
            elif pfad:
                break             # Ende des Bogens (nahe Abstaende fehlen, wenn das Auto neben der Mitte steht)
        self.pfad = pfad if len(pfad) >= 3 else None
        self.kruemmung = e.kruemmung

    def kurven_werte(self, w):
        """Werte fuer innen() uebernehmen. w: E.KAMERA_STANDARD, ergaenzt um das Profil."""
        self.innen_l, self.innen_r = float(w["INNEN_L"]), float(w["INNEN_R"])     # mm neben der Spurmitte
        self.innen_je_m, self.seite = float(w["INNEN_JE_M"]), float(w["SEITE"])

    def seite_neu(self):
        """Wieder auf die Spurmitte zielen (Auto steht)."""
        self.innen_mm = 0.0       # gerade so weit neben der Spurmitte zielen (+ = rechts)
        self.nach_kurve = 1e6     # so weit (mm) liegt die letzte Kurve zurueck

    def innen(self, e, ds):
        """Kurven innen fahren (ab 3.0.0-beta.3, INNEN_L / INNEN_R im Profil): In Kurven zielt das Auto neben die
        Spurmitte, zur Innenseite. Voll ab der Kruemmung INNEN_KR (1/m), davor anteilig, und nie schneller hinueber als
        INNEN_JE_M mm je Meter Fahrt, damit die Lenkung nicht zuckt. Das Gedaechtnis behaelt die Spurmitte.
        SEITE (ab 3.0.0-beta.8): Nach der Kurve bleibt es so viele mm auf dieser Seite, statt gleich zur Mitte zu lenken.
        Dreht die naechste Kurve andersherum (Acht), faehrt es sie dadurch von aussen an."""
        if not (self.innen_l or self.innen_r):
            return
        k = max(-1.0, min(1.0, e.kruemmung / E.INNEN_KR))
        ziel = k * (self.innen_r if k > 0.0 else self.innen_l)
        if abs(e.kruemmung) >= E.KURVE_KR:
            self.nach_kurve = 0.0
        elif self.nach_kurve < self.seite:
            self.nach_kurve += ds
            ziel = self.innen_mm
        g = self.innen_je_m * ds / 1000.0
        self.innen_mm += max(-g, min(g, ziel - self.innen_mm))
        if self.innen_mm:
            bogen.ziele_schieben(e, self.innen_mm)

    def pfad_punkt(self, L):
        """Punkt des gemerkten Wegs im Abstand L (mm) von der Hinterachse, vor dem Auto, oder None."""
        P = self.pfad
        a = P[0]
        ra = math.sqrt(a[0] * a[0] + a[1] * a[1])
        for k in range(1, len(P)):
            b = P[k]
            rb = math.sqrt(b[0] * b[0] + b[1] * b[1])
            if (ra - L) * (rb - L) <= 0.0 and ra != rb:
                f = (L - ra) / (rb - ra)
                y = a[1] + (b[1] - a[1]) * f
                if y > 0.0:                   # nur vor dem Auto
                    return (a[0] + (b[0] - a[0]) * f, y)
            a, ra = b, rb
        return None

    def ziele_aus_pfad(self, e):
        """Zielpunkte aus dem gemerkten Weg (Schnitt mit den Kreisen um die Hinterachse)."""
        for j, L in enumerate(E.ZIEL_MM):
            e.ziele[j] = self.pfad_punkt(L)
        if e.ziele[0] is None:
            return False
        for j in (1, 2):
            if e.ziele[j] is None:
                e.ziele[j] = e.ziele[j - 1]
        e.werte = [max(-2000, min(2000, int(round(p[0] / E.HALB_MM * 1000.0)))) for p in e.ziele]
        return True

    def vorhersage(self):
        """Vorhergesagte Spalten der Innenkanten beider Randlinien je Suchzeile, dazu halbe Fensterbreiten (Pixel)."""
        n = len(self.zeilen)
        vor = {-1: [None] * n, 1: [None] * n}
        halb = {-1: [0] * n, 1: [0] * n}
        P = self.pfad
        schritt = max(1, int(FENSTER_SCHRITT_MM / SCHRITT_MM))
        punkte = P[::schritt]
        m = len(punkte)
        if m < 2:
            return vor[-1], vor[1], halb[-1], halb[1]
        bildpunkte = self._randlinien_im_bild(punkte) # je Seite (us, vs): Bildpunkte der Randlinie
        zeilen, halb_tab = self.zeilen, self.halb_tab
        mehr = 1.0 + E.FENSTER_WACHS * self.weg_ohne / E.FENSTER_MM   # nichts gesehen: Vorhersage wird ungenauer
        for seite in (-1, 1):
            us, vs = bildpunkte[seite]
            nb = len(vs) - 1                            # Strecken zwischen den Bildpunkten
            # je Strecke die kleinere und groessere Zeile: Vergleiche statt Rechnen (kostet keinen Speicher)
            lo = [vs[k] if vs[k] < vs[k + 1] else vs[k + 1] for k in range(nb)]
            hi = [vs[k + 1] if vs[k] < vs[k + 1] else vs[k] for k in range(nb)]
            vor_s, halb_s = vor[seite], halb[seite]
            for i in range(n):
                v = zeilen[i]
                for k in range(nb):                     # erste Strecke, die die Zeile v schneidet
                    if lo[k] <= v <= hi[k] and vs[k] != vs[k + 1]:
                        u0, v0 = us[k], vs[k]
                        u = u0 + (us[k + 1] - u0) * (v - v0) / (vs[k + 1] - v0)
                        if 3 <= u <= W - 4:
                            hb = halb_tab[i][int(u)]
                            if hb:
                                vor_s[i] = u
                                halb_s[i] = hb if mehr == 1.0 else int(hb * mehr)
                        break
        return vor[-1], vor[1], halb[-1], halb[1]

    def _randlinien_im_bild(self, punkte):
        """Gemerkte Punkte der Spurmitte -> Randlinien links (-1) und rechts (1) im Bild: {seite: (us, vs)}.
        Je Punkt die Normale aus den Nachbarn (fuer beide Seiten nur einmal), HALB_MM zur Seite, dann ins Bild."""
        m = len(punkte)
        normalen = []                                   # Normale nach rechts je Punkt, gilt fuer beide Seiten
        for k in range(m):
            a = punkte[k - 1] if k > 0 else punkte[k]
            b = punkte[k + 1] if k < m - 1 else punkte[k]
            tx, ty = b[0] - a[0], b[1] - a[1]
            lang = math.sqrt(tx * tx + ty * ty)
            normalen.append((ty / lang, -tx / lang) if lang >= 1e-6 else None)
        erg = {}
        for seite in (-1, 1):
            h = seite * E.HALB_MM
            us, vs = [], []
            for k in range(m):
                nrm = normalen[k]
                if nrm is None:
                    continue
                q = boden.bild(punkte[k][0] + h * nrm[0], punkte[k][1] + h * nrm[1])
                if q is not None:
                    us.append(q[0])
                    vs.append(q[1])
            erg[seite] = (us, vs)
        return erg

    # ------------------------------------------------------------------ ein Bild
    def bild(self, buf, dt_ms=0.0, servo_us=0, esc_us=0):
        """Ein Graubild auswerten. dt_ms: Zeit seit dem letzten Bild, servo_us / esc_us: Pulse aus dem $S-Status
        (0 = unbekannt). -> bogen.Ergebnis"""
        z = self.zeiten
        t0 = _us()
        self.uhr += dt_ms
        tempo = self.tempo_aus_gas(esc_us)
        ds = self.ds = tempo * dt_ms / 1000.0
        self.bewegen(ds, self.kappa_aus_servo(servo_us, tempo))
        t1 = _us()
        self.karte = kantenbild.rechnen(buf, W, H, self.band, E.SOBEL_SCHWELLE)
        t2 = _us()
        z[0] += _diff(t2, t1)
        e = None
        self.vorher_l = self.vorher_r = None
        self.start_abgelehnt = False
        kreuz = self.uhr <= self.kreuzung_bis    # Kreuzung vor kurzem gesehen: mitten drin weiter gerade
        if self.pfad is not None:
            vl, vr, hl, hr = self.vorhersage()
            self.vorher_l, self.vorher_r = vl, vr
            t3 = _us()
            z[2] += _diff(t3, t2)
            t2 = t3
            self.links, self.rechts = self.kanten.fenster(self.karte, buf, self.zeilen, vl, vr, hl, hr)
            e = bogen.auswerten(self.tab, self.links, self.rechts, kreuz, self.knicke_vorher, self.kanten.verdeckt)
            self.art = "fenster"
            if e.gueltig and self.springt(e):
                e.gueltig = False         # passt nicht zum letzten Bild (z. B. Rand der Querspur mitten in der Kreuzung):
                e.grund = 9               # nicht glauben, neu suchen
        if e is None or not e.gueltig:
            l, r = self.kanten.start(self.karte, buf, self.zeilen)
            e2 = bogen.auswerten(self.tab, l, r, kreuz, self.knicke_vorher)
            if e is not None and e2.gueltig and E.START_PRUEFEN and self.start_weicht_ab(e2):
                e2.gueltig = False            # vielleicht Seitenarm oder Stoerung: noch nicht glauben (Briefing 22.12.),
                e.grund = 6                   # erst das Gedaechtnis; der Grund steht dann auch in bilder.csv (ged 1)
                self.start_abgelehnt = True
            if e is None or e2.gueltig:
                e = e2
                self.links, self.rechts = l, r
                self.art = "start"
            if not e.gueltig and self.pfad is None and esc_us <= 1000 and self.kanten.jenseits < 1000:
                self.heller_boden(buf)
        t3 = _us()
        z[1] += _diff(t3, t2)
        z[2] += _diff(t1, t0)
        self.knicke_vorher = e.knick_kandidaten
        if e.kreuzung:                    # Kreuzung gesehen: gilt noch KREUZUNG_HALTEN_MS ...
            self.kreuzung_bis = self.uhr + E.KREUZUNG_HALTEN_MS
        elif e.nah_frei:                  # ... oder bis vorne wieder beide Raender ohne Luecke zu sehen sind
            self.kreuzung_bis = -1.0
        if e.gueltig:
            self.merken(e)
            self.weg_ohne = 0.0
            self.zeit_ohne = 0.0
            self.innen(e, ds)
            z[2] += _diff(_us(), t3)
            return e
        # nichts Brauchbares gesehen: aus dem Gedaechtnis, bis NOTHALT_MM bzw. GEDAECHTNIS_MS
        if self.pfad is not None:
            self.weg_ohne += ds
            self.zeit_ohne += dt_ms
            if self.weg_ohne <= E.NOTHALT_MM and self.zeit_ohne <= E.GEDAECHTNIS_MS and self.ziele_aus_pfad(e):
                e.gueltig = True
                e.gedaechtnis = True
                e.weg_ohne_mm = self.weg_ohne
                e.kruemmung = self.kruemmung
                self.innen(e, 0.0)
                z[2] += _diff(_us(), t3)
                return e
            self.pfad = None
            e.grund = 5
        e.weg_ohne_mm = self.weg_ohne
        z[2] += _diff(_us(), t3)
        return e
