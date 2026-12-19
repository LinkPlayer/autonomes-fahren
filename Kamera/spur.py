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
"""
import math

import boden
import bogen
import einstellungen as E
import kanten
import kantenbild

W, H = 320, 240
SCHRITT_MM = 50.0        # Abstand der gemerkten Punkte
FENSTER_SCHRITT_MM = 100.0


class Spur:
    def __init__(self, gedaechtnis=True):
        self.gedaechtnis = gedaechtnis   # False: jedes Bild fuer sich (zum Vergleichen auf dem Pruefstand)
        self.zeilen = kanten.suchzeilen()
        self.band = kantenbild.Band(self.zeilen)
        self.tab = boden.Zeilen(self.zeilen)
        self.kanten = kanten.Kanten()
        kantenbild.waehlen()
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

    def kappa_aus_servo(self, servo_us):
        """Servo-Puls von vor SERVO_VERZUG_MS -> Kruemmung der Fahrt in 1/mm (+ = rechts). 0 = unbekannt."""
        jetzt = self.uhr
        self.servo_verlauf.append((jetzt, servo_us))
        while len(self.servo_verlauf) > 1 and self.servo_verlauf[1][0] <= jetzt - E.SERVO_VERZUG_MS:
            del self.servo_verlauf[0]
        s = self.servo_verlauf[0][1]
        if not s:
            return 0.0
        return self.tabelle(E.LENK_TABELLE, s, weiter=False) / 1000.0


    # ------------------------------------------------------------------ Gedaechtnis
    def merken(self, e):
        """Weg der Spurmitte aus einem gueltigen Bogen (bogen.weg_punkt: davor und dahinter gerade)."""
        if not self.gedaechtnis:
            return
        z = e.bogen
        pfad = []
        d = SCHRITT_MM
        while d <= E.VORHERSAGE_MM:
            p = bogen.weg_punkt(z, e.naehe, e.reichweite, d)
            if p is not None:
                pfad.append(p)
            elif pfad:
                break             # Ende des Bogens (nahe Abstaende fehlen, wenn das Auto neben der Mitte steht)
            d += SCHRITT_MM
        self.pfad = pfad if len(pfad) >= 3 else None
        self.kruemmung = e.kruemmung

    def ziele_aus_pfad(self, e):
        """Zielpunkte aus dem gemerkten Weg (Schnitt mit den Kreisen um die Hinterachse)."""
        P = self.pfad
        for j, L in enumerate(E.ZIEL_MM):
            e.ziele[j] = None
            for k in range(len(P) - 1):
                a, b = P[k], P[k + 1]
                ra, rb = math.sqrt(a[0] ** 2 + a[1] ** 2), math.sqrt(b[0] ** 2 + b[1] ** 2)
                if (ra - L) * (rb - L) <= 0.0 and ra != rb:
                    f = (L - ra) / (rb - ra)
                    p = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                    if p[1] > 0.0:            # nur vor dem Auto
                        e.ziele[j] = p
                        break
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
        if len(punkte) < 2:
            return vor[-1], vor[1], halb[-1], halb[1]
        for seite in (-1, 1):
            bildpunkte = []
            for k, (x, y) in enumerate(punkte):
                a = punkte[k - 1] if k > 0 else punkte[k]
                b = punkte[k + 1] if k < len(punkte) - 1 else punkte[k]
                tx, ty = b[0] - a[0], b[1] - a[1]
                lang = math.sqrt(tx * tx + ty * ty)
                if lang < 1e-6:
                    continue
                nx, ny = ty / lang, -tx / lang          # nach rechts
                q = boden.bild(x + seite * E.HALB_MM * nx, y + seite * E.HALB_MM * ny)
                if q is not None:
                    bildpunkte.append(q)
            for i, v in enumerate(self.zeilen):
                for k in range(len(bildpunkte) - 1):
                    (u0, v0), (u1, v1) = bildpunkte[k], bildpunkte[k + 1]
                    if (v0 - v) * (v1 - v) <= 0.0 and v0 != v1:
                        u = u0 + (u1 - u0) * (v - v0) / (v1 - v0)
                        if 3 <= u <= W - 4:
                            vor[seite][i] = u
                            j = int(u)
                            mmpx = abs(self.tab.x[i][j + 1] - self.tab.x[i][j]) if j + 1 < W else 0.0
                            if 0.0 < mmpx < 1e6:
                                halb[seite][i] = max(3, min(40, int(E.FENSTER_MM / mmpx + 0.5)))
                            else:
                                vor[seite][i] = None
                        break
        return vor[-1], vor[1], halb[-1], halb[1]

    # ------------------------------------------------------------------ ein Bild
    def bild(self, buf, dt_ms=0.0, servo_us=0, esc_us=0):
        """Ein Graubild auswerten. dt_ms: Zeit seit dem letzten Bild, servo_us / esc_us: Pulse aus dem $S-Status
        (0 = unbekannt). -> bogen.Ergebnis"""
        self.uhr += dt_ms
        ds = self.tempo_aus_gas(esc_us) * dt_ms / 1000.0
        self.bewegen(ds, self.kappa_aus_servo(servo_us))
        self.karte = kantenbild.rechnen(buf, W, H, self.band, E.SOBEL_SCHWELLE)
        e = None
        self.vorher_l = self.vorher_r = None
        if self.pfad is not None:
            vl, vr, hl, hr = self.vorhersage()
            self.vorher_l, self.vorher_r = vl, vr
            self.links, self.rechts = self.kanten.fenster(self.karte, buf, self.zeilen, vl, vr, hl, hr)
            e = bogen.auswerten(self.tab, self.links, self.rechts)
            self.art = "fenster"
        if e is None or not e.gueltig:
            l, r = self.kanten.start(self.karte, buf, self.zeilen)
            e2 = bogen.auswerten(self.tab, l, r)
            if e is None or e2.gueltig:
                e = e2
                self.links, self.rechts = l, r
                self.art = "start"
        if e.gueltig:
            self.merken(e)
            self.weg_ohne = 0.0
            self.zeit_ohne = 0.0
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
                return e
            self.pfad = None
            e.grund = 5
        e.weg_ohne_mm = self.weg_ohne
        return e
