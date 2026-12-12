"""Spurgedaechtnis (Version 2.0): die Spurmitte der letzten ca. 1 m auf dem Boden, Bild fuer Bild
mit der Bewegung des Autos verschoben und mit der neuen Messung verglichen.

Reines Python ohne numpy, damit es spaeter unveraendert auf der Kamera (MicroPython) laeuft.

Koordinaten (wie die Kalibrierung): x = quer, + rechts; y = vor der Hinterachse; alles in mm.
Bewegung pro Bild: ds_mm (gefahrene Strecke), dpsi_rad (Drehung, + = nach links).

Ablauf pro Bild:
  1. bewegen(ds, dpsi)     Gedaechtnis ins neue Fahrzeugsystem (das Auto ist ds weiter, um dpsi gedreht)
  2. mittelpunkte(roh)     aus den Kanten der Zeilen Punkte der Spurmitte auf dem Boden
  3. aktualisieren(punkte) jede Stelle mit der Messung vergleichen (Dylans Vergleich: was vorher weiter
                           vorn gemessen wurde, muss jetzt hier liegen); passt es nicht, zaehlt die
                           Messung als Ausreisser, bis mehrere Bilder hintereinander dasselbe sagen
  4. wert_bei(y)           Spurmitte in Abstand y (mm); wo nichts bekannt ist, wird die bekannte Kurve
                           fortgesetzt
"""
import math

try:
    from geometrie_tabelle import KEIN_WERT, RASTER, ZEILEN
except ImportError:                     # am PC aus einem anderen Ordner geladen
    ZEILEN, RASTER, KEIN_WERT = {}, 8, 32767

HALB = 255.0            # halbe Spurbreite zwischen den Innenkanten der schwarzen Linien (mm)
Y_MIN = 100             # erste Stelle des Gedaechtnisses vor der Hinterachse (mm)
Y_MAX = 1100            # letzte Stelle
Y_SCHRITT = 20          # Abstand der Stellen (mm)
N = (Y_MAX - Y_MIN) // Y_SCHRITT + 1

PAAR_MIN, PAAR_MAX = 430.0, 1020.0   # Abstand der beiden Kanten einer Zeile: 510 mm / cos(Winkel)
GEWICHT_PAAR = 1.0      # Mittelpunkt aus beiden Kanten (genau, auch bei schraeger Spur)
GEWICHT_EINZEL = 0.5    # aus einer Kante + halbe Spurbreite senkrecht dazu
NACHBAR_MM = 80.0       # Kantenpunkte fuer die Richtung einer Einzelkante hoechstens so weit auseinander
ALTERUNG_MM = 300.0     # Vertrauen ins Gedaechtnis faellt auf 1/e je so viel gefahrener Strecke
                        # (Fehler von Weg und Drehung wachsen mit der Strecke)
ALTERUNG_BILD = 0.9     # ohne Bewegungsangabe: pro Bild
BLIND_MAX_BILDER = 12   # ohne Bewegungsangabe: so viele Bilder ohne Messung (ca. 0,3 s)
W_MAX = 6.0             # hoechstes Vertrauen einer Stelle
W_SICHER = 1.5          # ab diesem Vertrauen wird verglichen
ABWEICHUNG_MM = 40.0    # Messung weiter weg als das -> Ausreisser
GEGEN_MAX = 12          # so viele Bilder hintereinander dagegen -> Messung gewinnt (Gedaechtnis lag falsch)
BREITE_TOL = 0.12       # Paar: Abstand der Kanten hoechstens 12 % neben 510 mm * sqrt(1 + Steigung^2)
WINKEL_MAX = 25.0       # Einzelkante: hoechstens so viel Grad neben der Richtung der Spur im Gedaechtnis
KERN_MM = 100.0         # Abfrage: gewichtete Gerade durch die Stellen im Umkreis von so viel mm
BLIND_MAX_MM = 450.0    # so weit darf das Auto ohne Messung nur nach dem Gedaechtnis fahren
PUNKTE_MIN = 6          # weniger Punkte gelten als "keine Messung"


def boden(v, u):
    """Bildpunkt (Spalte u, Zeile v) -> (x, y) in mm oder None."""
    t = ZEILEN.get(v)
    if t is None:
        return None
    xs, ys = t
    i = int(u) // RASTER
    if i >= len(xs) - 1:
        i = len(xs) - 2
    u0 = i * RASTER
    u1 = 319 if i + 1 == len(xs) - 1 else (i + 1) * RASTER
    x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
    if x0 == KEIN_WERT or x1 == KEIN_WERT:
        return None
    w = (u - u0) / (u1 - u0)
    return (x0 + (x1 - x0) * w, y0 + (y1 - y0) * w)


def _richtung(kanten, j):
    """Richtung (dx, dy) der Kante am Punkt j aus den Nachbarpunkten derselben Seite (Einheitsvektor, dy > 0)."""
    p = kanten[j][1]
    vor = nach = None
    for k in range(j - 1, max(-1, j - 4), -1):
        q = kanten[k][1]
        if math.hypot(q[0] - p[0], q[1] - p[1]) <= NACHBAR_MM:
            vor = q
    for k in range(j + 1, min(len(kanten), j + 4)):
        q = kanten[k][1]
        if math.hypot(q[0] - p[0], q[1] - p[1]) <= NACHBAR_MM:
            nach = q
    a = vor if vor is not None else p
    b = nach if nach is not None else p
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    if n < 5.0:
        return None
    if dy < 0:
        dx, dy = -dx, -dy
    return (dx / n, dy / n)


def mittelpunkte(roh, keine, G=None):
    """roh: Zeilen (v, links, rechts) des Scanners. Gibt Liste (x, y, gewicht) der Spurmitte.
    Mit Gedaechtnis G: nur Kanten, die zur bekannten Richtung der Spur passen (Physik: eine Randlinie
    laeuft in Richtung der Spur, und die Spur ist senkrecht dazu 510 mm breit). So fallen Seitenarme an
    Kreuzungen, Teppichkanten und Querlinien heraus, egal unter welchem Winkel."""
    links, rechts, paare = [], [], {}
    for (v, l, r) in roh:
        pl = boden(v, l) if l != keine else None
        pr = boden(v, r) if r != keine else None
        if pl is not None:
            links.append((v, pl))
        if pr is not None:
            rechts.append((v, pr))
        if pl is not None and pr is not None:
            b = math.hypot(pr[0] - pl[0], pr[1] - pl[1])
            ym = 0.5 * (pl[1] + pr[1])
            steig = G.steigung(ym) if G is not None else None
            if steig is not None:
                soll = 2.0 * HALB * math.sqrt(1.0 + steig * steig)
                ok = abs(b - soll) <= BREITE_TOL * soll
            else:
                ok = PAAR_MIN <= b <= PAAR_MAX
            if ok:
                paare[v] = ((pl[0] + pr[0]) * 0.5, (pl[1] + pr[1]) * 0.5)
    punkte = []
    for v in paare:
        x, y = paare[v]
        punkte.append((x, y, GEWICHT_PAAR))
    cos_max = math.cos(math.radians(WINKEL_MAX))
    # Zeilen ohne gueltiges Paar: jede Kante einzeln
    for seite, kanten in ((1.0, links), (-1.0, rechts)):
        for j in range(len(kanten)):
            v, p = kanten[j]
            if v in paare:
                continue
            d = _richtung(kanten, j)
            if d is None:
                continue
            steig = G.steigung(p[1]) if G is not None else None
            if steig is not None:
                n = math.sqrt(1.0 + steig * steig)
                if abs(d[0] * steig / n + d[1] / n) < cos_max:
                    continue
            # Normale nach rechts zur Fahrtrichtung: (dy, -dx); linke Kante -> Mitte rechts davon
            punkte.append((p[0] + seite * HALB * d[1], p[1] - seite * HALB * d[0], GEWICHT_EINZEL))
    return punkte


class Gedaechtnis:
    def __init__(self):
        self.x = [0.0] * N
        self.w = [0.0] * N
        self.gegen = [0] * N
        self.blind_mm = 0.0
        self.punkte_zuletzt = 0
        self.ausreisser = 0          # Zaehler fuer die Auswertung
        self.bewegt = False
        self.blind_bilder = 0

    @staticmethod
    def y_von(k):
        return Y_MIN + k * Y_SCHRITT

    # -------------------------------------------------------------- 1. Bewegung
    def bewegen(self, ds, dpsi):
        """Auto ist ds mm gefahren und hat sich um dpsi (rad, + links) gedreht."""
        self.bewegt = True
        if ds == 0.0 and dpsi == 0.0:
            return
        alter = math.exp(-abs(ds) / ALTERUNG_MM)
        for k in range(N):
            self.w[k] *= alter
        tx = -ds * math.sin(0.5 * dpsi)       # Kreisbogen: nach links drehen = nach links versetzt
        ty = ds * math.cos(0.5 * dpsi)
        c, s = math.cos(dpsi), math.sin(dpsi)
        alt = []
        for k in range(N):
            if self.w[k] <= 0.0:
                continue
            px = self.x[k] - tx
            py = self.y_von(k) - ty
            alt.append((-s * px + c * py, c * px + s * py, self.w[k], self.gegen[k]))
        alt.sort()
        nx = [0.0] * N
        nw = [0.0] * N
        ng = [0] * N
        j = 0
        for k in range(N):
            y = self.y_von(k)
            while j + 1 < len(alt) and alt[j + 1][0] < y:
                j += 1
            if j + 1 >= len(alt) or alt[j][0] > y:
                continue
            a, b = alt[j], alt[j + 1]
            if b[0] - a[0] > 2.5 * Y_SCHRITT:       # Luecke im Gedaechtnis: nicht ueberbruecken
                continue
            f = (y - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
            nx[k] = a[1] + (b[1] - a[1]) * f
            nw[k] = min(a[2], b[2])
            ng[k] = max(a[3], b[3])
        self.x, self.w, self.gegen = nx, nw, ng
        if self.punkte_zuletzt < PUNKTE_MIN:
            self.blind_mm += abs(ds)

    # -------------------------------------------------------------- 3. Vergleich und Aktualisierung
    def aktualisieren(self, punkte):
        if not self.bewegt:
            for k in range(N):
                self.w[k] *= ALTERUNG_BILD
        # Messung je Stelle: Punkte verteilt auf die beiden naechsten Stellen
        mx = [0.0] * N
        mw = [0.0] * N
        for (x, y, g) in punkte:
            if y < Y_MIN or y > Y_MAX:
                continue
            # weiter weg = ungenauer (1 Pixel deckt mehr mm ab)
            g = g * (300.0 / max(y, 300.0)) ** 2
            kf = (y - Y_MIN) / Y_SCHRITT
            k0 = int(kf)
            f = kf - k0
            for k, a in ((k0, 1.0 - f), (k0 + 1, f)):
                if 0 <= k < N and a > 0.0:
                    # Ausreisser gegen das Gedaechtnis gar nicht erst mitteln
                    if self.w[k] >= W_SICHER and abs(x - self.x[k]) > ABWEICHUNG_MM:
                        continue
                    mx[k] += x * g * a
                    mw[k] += g * a
        # Stellen, an denen nur Ausreisser lagen: zaehlen, wie lange schon
        benutzt = 0
        for (x, y, g) in punkte:
            if Y_MIN <= y <= Y_MAX:
                benutzt += 1
        for k in range(N):
            if mw[k] > 0.0:
                m = mx[k] / mw[k]
                if self.w[k] > 0.0:
                    self.x[k] = (self.w[k] * self.x[k] + mw[k] * m) / (self.w[k] + mw[k])
                    self.w[k] = min(self.w[k] + mw[k], W_MAX)
                else:
                    self.x[k] = m
                    self.w[k] = mw[k]
                self.gegen[k] = 0
        # Stellen mit sicherem Gedaechtnis, an denen alle Punkte abwichen
        for (x, y, g) in punkte:
            if y < Y_MIN or y > Y_MAX:
                continue
            k = int(round((y - Y_MIN) / Y_SCHRITT))
            if 0 <= k < N and mw[k] == 0.0 and self.w[k] >= W_SICHER and abs(x - self.x[k]) > ABWEICHUNG_MM:
                self.gegen[k] += 1
                self.ausreisser += 1
                if self.gegen[k] >= GEGEN_MAX:
                    # mehrere Bilder hintereinander dasselbe: das Gedaechtnis lag falsch
                    self.x[k] = x
                    self.w[k] = 0.5
                    self.gegen[k] = 0
        self._glaetten()
        self.punkte_zuletzt = benutzt
        if benutzt >= PUNKTE_MIN:
            self.blind_mm = 0.0
            self.blind_bilder = 0
        else:
            self.blind_bilder += 1
        self.bewegt = False

    def _glaetten(self):
        """Die Spur ist glatt: leicht entlang y mitteln (Gewichte 1-2-3-2-1, nur bekannte Stellen)."""
        k_glatt = (1.0, 2.0, 3.0, 2.0, 1.0)
        neu = list(self.x)
        for k in range(N):
            if self.w[k] <= 0.0:
                continue
            s = sw = 0.0
            for j in range(-2, 3):
                i = k + j
                if 0 <= i < N and self.w[i] > 0.0:
                    g = k_glatt[j + 2] * self.w[i]
                    s += g * self.x[i]
                    sw += g
            neu[k] = s / sw
        self.x = neu

    # -------------------------------------------------------------- 4. Abfrage
    def wert_bei(self, y, w_min=0.2):
        """Spurmitte (x in mm) im Abstand y und Vertrauen dort.
        Gewichtete Gerade durch die bekannten Stellen im Umkreis KERN_MM (Gewicht = Vertrauen x Naehe).
        Liegt y ausserhalb des Bekannten, wird die Gerade der naechsten bekannten 200 mm verlaengert.
        Keine harten Umschaltungen -> keine Spruenge, wenn eine Stelle dazukommt oder wegfaellt."""
        bekannt = [k for k in range(N) if self.w[k] >= w_min]
        if len(bekannt) < 3:
            return None, 0.0
        y_lo, y_hi = self.y_von(bekannt[0]), self.y_von(bekannt[-1])
        if y < y_lo:
            mitte, h = y_lo, 200.0
        elif y > y_hi:
            mitte, h = y_hi, 200.0
        else:
            mitte, h = y, KERN_MM
        for _ in range(3):
            sw = swy = swx = swyy = swxy = 0.0
            wsum_nah = 0.0
            for k in bekannt:
                yk = self.y_von(k)
                u = abs(yk - mitte) / h
                if u >= 1.0:
                    continue
                kern = (1.0 - u * u * u) ** 3
                g = self.w[k] * kern
                sw += g
                swy += g * yk
                swx += g * self.x[k]
                swyy += g * yk * yk
                swxy += g * yk * self.x[k]
                wsum_nah += kern * self.w[k]
            if sw > 0.5:
                break
            h *= 2.0
        if sw <= 0.0:
            return None, 0.0
        ym = swy / sw
        xm = swx / sw
        var = swyy / sw - ym * ym
        b = (swxy / sw - ym * xm) / var if var > 1.0 else 0.0
        vertrauen = 0.0 if (y < y_lo or y > y_hi) else wsum_nah / max(1e-9, sum(
            (1.0 - (abs(self.y_von(k) - y) / h) ** 3) ** 3 for k in bekannt if abs(self.y_von(k) - y) < h))
        return xm + b * (y - ym), vertrauen

    def steigung(self, y):
        """Richtung der Spur (dx/dy) bei y, nur wenn das Gedaechtnis dort sicher ist, sonst None."""
        xa, wa = self.wert_bei(y - 40.0)
        xb, wb = self.wert_bei(y + 40.0)
        if xa is None or xb is None or min(wa, wb) < W_SICHER:
            return None
        return (xb - xa) / 80.0

    def gueltig(self, y_nah):
        _x, w = self.wert_bei(y_nah)
        return w >= W_SICHER * 0.5 and self.blind_mm <= BLIND_MAX_MM and self.blind_bilder <= BLIND_MAX_BILDER * 3


def _loese3(a, b):
    """3x3-Gleichungssystem (Gauss), None wenn singulaer."""
    m = [list(a[i]) + [b[i]] for i in range(3)]
    for c in range(3):
        p = max(range(c, 3), key=lambda i: abs(m[i][c]))
        if abs(m[p][c]) < 1e-9:
            return None
        m[c], m[p] = m[p], m[c]
        for i in range(3):
            if i != c:
                f = m[i][c] / m[c][c]
                for j in range(c, 4):
                    m[i][j] -= f * m[c][j]
    return [m[i][3] / m[i][i] for i in range(3)]
