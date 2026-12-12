"""Spurgedaechtnis (Version 2.0): die Spurmitte als Kette von Punkten entlang der Spur, auf dem Boden.

Reines Python ohne numpy, damit es spaeter unveraendert auf der Kamera (MicroPython) laeuft.

Koordinaten (wie die Kalibrierung): x = quer, + rechts; y = vor der Hinterachse; alles in mm.
Bewegung pro Bild: ds_mm (gefahrene Strecke), dpsi_rad (Drehung, + = nach links).

Warum eine Kette entlang der Spur (2. Entwurf, 12.12.)? Der 1. Entwurf speicherte x fuer jeden Abstand y.
In unseren engen Kurven (R 47,5 cm) dreht die Spur nach 48 cm um 60 Grad; x(y) ist dort ungenau oder gar
nicht darstellbar, und die Werte sprangen. Eine Kette kann jede Form annehmen.

Ablauf pro Bild:
  1. bewegen(ds, dpsi)       Kette ins neue Fahrzeugsystem (Auto ds weiter, um dpsi gedreht)
  2. mittelpunkte(roh, G)    aus den Kanten der Zeilen Punkte der Spurmitte; nur Kanten, die zur Richtung
                             der Kette passen (Randlinien laufen entlang der Spur, Spur senkrecht 510 mm)
  3. aktualisieren(punkte)   jeder Punkt der Kette wird zu den Messungen in seiner Naehe gezogen, senkrecht
                             zur Spur; zu weit weg = Ausreisser, ausser mehrere Bilder sagen dasselbe.
                             Messungen hinter dem Ende verlaengern die Kette.
  4. zielpunkt(L)            Punkt der Spurmitte im Abstand L von der Hinterachse (wie Pure Pursuit);
                             reicht die Kette nicht so weit, wird sie als Kreisbogen fortgesetzt
"""
import math

try:
    from geometrie_tabelle import KEIN_WERT, RASTER, ZEILEN
except ImportError:                     # am PC aus einem anderen Ordner geladen
    ZEILEN, RASTER, KEIN_WERT = {}, 8, 32767

HALB = 255.0            # halbe Spurbreite zwischen den Innenkanten der schwarzen Linien (mm)
ABSTAND = 20.0          # Abstand der Kettenpunkte entlang der Spur (mm)
Y_HINTEN = 0.0          # Kettenpunkte hinter dieser Linie (Hinterachse) werden vergessen
LAENGE_MAX = 1400.0     # laengste Kette (mm entlang der Spur)

PAAR_MIN, PAAR_MAX = 430.0, 1020.0   # ohne Gedaechtnis: Abstand der Kanten 510 mm / cos(Winkel)
BREITE_TOL = 0.12       # mit Gedaechtnis: hoechstens 12 % neben 510 mm / cos(Spurwinkel)
WINKEL_MAX = 25.0       # Einzelkante: hoechstens so viel Grad neben der Richtung der Kette
GEWICHT_PAAR = 1.0      # Mittelpunkt aus beiden Kanten (genau, auch bei schraeger Spur)
GEWICHT_EINZEL = 0.5    # aus einer Kante + halbe Spurbreite senkrecht dazu
NACHBAR_MM = 80.0       # Kantenpunkte fuer die Richtung einer Einzelkante hoechstens so weit auseinander

ALTERUNG_MM = 300.0     # Vertrauen faellt auf 1/e je so viel gefahrener Strecke
ALTERUNG_BILD = 0.9     # ohne Bewegungsangabe: pro Bild
W_MAX = 6.0             # hoechstes Vertrauen eines Punkts
W_SICHER = 1.5          # ab diesem Vertrauen wird mit dem Gedaechtnis verglichen
ABWEICHUNG_MM = 40.0    # Messung senkrecht weiter weg -> Ausreisser
GEGEN_MAX = 12          # so viele Bilder hintereinander nur Ausreisser -> Messung gewinnt
EINZUG_MM = 30.0        # Messungen bis so weit entlang der Spur zaehlen fuer einen Kettenpunkt
ANSCHLUSS_MM = 70.0     # neue Punkte haengen an die Kette, wenn sie hoechstens so weit weg liegen ...
ANSCHLUSS_GRAD = 35.0   # ... und hoechstens so viel Grad neben der Richtung am Ende der Kette (Spur laeuft glatt weiter)
BLIND_MAX_MM = 450.0    # so weit darf das Auto ohne Messung nur nach dem Gedaechtnis fahren
BLIND_MAX_BILDER = 36   # ohne Bewegungsangabe: so viele Bilder
PUNKTE_MIN = 6          # weniger angenommene Punkte gelten als "keine Messung"
KRUEMMUNG_MAX = 1.0 / 350.0   # Fortsetzung als Kreisbogen hoechstens so stark gekruemmt (Kurven R 475 mm)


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
    """Richtung der Kante am Punkt j aus den Nachbarpunkten derselben Seite (Einheitsvektor, dy > 0)."""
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
    """roh: Zeilen (v, links, rechts) des Scanners. Gibt Liste (x, y, gewicht) der Spurmitte."""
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
            m = ((pl[0] + pr[0]) * 0.5, (pl[1] + pr[1]) * 0.5)
            t = G.richtung_bei(m) if G is not None else None
            if t is not None and abs(t[1]) > 0.2:
                soll = 2.0 * HALB / abs(t[1])
                ok = abs(b - soll) <= BREITE_TOL * soll
            else:
                ok = PAAR_MIN <= b <= PAAR_MAX
            if ok:
                paare[v] = m
    punkte = []
    for v in paare:
        x, y = paare[v]
        punkte.append((x, y, GEWICHT_PAAR))
    cos_max = math.cos(math.radians(WINKEL_MAX))
    for seite, kanten in ((1.0, links), (-1.0, rechts)):
        for j in range(len(kanten)):
            v, p = kanten[j]
            if v in paare:
                continue
            d = _richtung(kanten, j)
            if d is None:
                continue
            m = (p[0] + seite * HALB * d[1], p[1] - seite * HALB * d[0])
            t = G.richtung_bei(m) if G is not None else None
            if t is not None and abs(d[0] * t[0] + d[1] * t[1]) < cos_max:
                continue
            punkte.append((m[0], m[1], GEWICHT_EINZEL))
    return punkte


class Gedaechtnis:
    def __init__(self):
        self.p = []                 # Kette: [x, y, w, gegen] von nah nach fern, Abstand ca. ABSTAND
        self.blind_mm = 0.0
        self.blind_bilder = 0
        self.punkte_zuletzt = 0
        self.ausreisser = 0
        self.bewegt = False

    # -------------------------------------------------------------- Hilfen
    def _naechster(self, x, y):
        """Lot auf die Kette: (index i, Anteil f auf Strecke i..i+1, Abstand senkrecht mit Vorzeichen
        (+ = rechts der Richtung der Kette), Laenge entlang der Kette)."""
        p = self.p
        if len(p) < 2:
            return None
        best = None
        s_acc = 0.0
        for i in range(len(p) - 1):
            ax, ay = p[i][0], p[i][1]
            bx, by = p[i + 1][0], p[i + 1][1]
            dx, dy = bx - ax, by - ay
            ll = dx * dx + dy * dy
            if ll <= 1e-9:
                continue
            l = math.sqrt(ll)
            f = ((x - ax) * dx + (y - ay) * dy) / ll
            fc = 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)
            qx, qy = ax + fc * dx, ay + fc * dy
            d2 = (x - qx) ** 2 + (y - qy) ** 2
            if best is None or d2 < best[0]:
                seit = (dy * (x - ax) - dx * (y - ay)) / l       # + = rechts der Richtung a->b
                best = (d2, i, f, seit, s_acc + f * l)
            s_acc += l
        if best is None:
            return None
        return best[1], best[2], best[3], best[4]

    def richtung_bei(self, punkt):
        """Richtung der Kette (Einheitsvektor) am naechsten Punkt, nur wo das Gedaechtnis sicher ist."""
        if len(self.p) < 3:
            return None
        r = self._naechster(punkt[0], punkt[1])
        if r is None:
            return None
        i, f, _seit, _s = r
        if f < -1.0 or f > 2.0:
            return None
        if min(self.p[i][2], self.p[i + 1][2]) < W_SICHER:
            return None
        a = self.p[max(0, i - 1)]
        b = self.p[min(len(self.p) - 1, i + 2)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        return (dx / n, dy / n) if n > 1e-6 else None

    # -------------------------------------------------------------- 1. Bewegung
    def bewegen(self, ds, dpsi):
        self.bewegt = True
        if ds == 0.0 and dpsi == 0.0:
            return
        alter = math.exp(-abs(ds) / ALTERUNG_MM)
        tx = -ds * math.sin(0.5 * dpsi)       # Kreisbogen: nach links drehen = nach links versetzt
        ty = ds * math.cos(0.5 * dpsi)
        c, s = math.cos(dpsi), math.sin(dpsi)
        for q in self.p:
            px, py = q[0] - tx, q[1] - ty
            q[0] = c * px + s * py
            q[1] = -s * px + c * py
            q[2] *= alter
        if self.punkte_zuletzt < PUNKTE_MIN:
            self.blind_mm += abs(ds)

    # -------------------------------------------------------------- 3. Vergleich und Aktualisierung
    def aktualisieren(self, punkte):
        if not self.bewegt:
            for q in self.p:
                q[2] *= ALTERUNG_BILD
        self.bewegt = False
        # Punkte, die hinter dem Auto liegen, vergessen (vom Anfang der Kette her)
        while len(self.p) >= 2 and self.p[1][1] < Y_HINTEN:
            self.p.pop(0)
        if len(self.p) < 3:
            self.p = []
        ziehen = [[0.0, 0.0, 0] for _ in self.p]      # Summe Seitenabstand*Gewicht, Gewicht, Ausreisser
        anbau = []
        angenommen = 0
        for (x, y, g) in punkte:
            g = g * (300.0 / max(y, 300.0)) ** 2      # weiter weg = ungenauer
            r = self._naechster(x, y)
            if r is None:
                anbau.append((x, y, g))
                continue
            i, f, seit, s = r
            if (f > 1.0 and i == len(self.p) - 2) or (f < 0.0 and i == 0):
                anbau.append((x, y, g))               # hinter dem Ende oder vor dem Anfang der Kette
                continue
            aus = self.p[i][2] >= W_SICHER and abs(seit) > ABWEICHUNG_MM
            for j in (i - 1, i, i + 1, i + 2):
                if 0 <= j < len(self.p):
                    a = 1.0 - abs((j - i - f) * ABSTAND) / EINZUG_MM
                    if a <= 0.0:
                        continue
                    if aus:
                        ziehen[j][2] += 1
                    else:
                        ziehen[j][0] += seit * g * a
                        ziehen[j][1] += g * a
            if not aus:
                angenommen += 1
        # Punkte senkrecht zur Kette verschieben
        n = len(self.p)
        for j in range(n):
            q = self.p[j]
            a = self.p[max(0, j - 1)]
            b = self.p[min(n - 1, j + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 1e-6:
                continue
            nx, ny = dy / ln, -dx / ln                     # Normale nach rechts
            sw, gw, aus = ziehen[j]
            if gw > 0.0:
                verschieb = (sw / gw) * gw / (q[2] + gw)
                q[0] += nx * verschieb
                q[1] += ny * verschieb
                q[2] = min(q[2] + gw, W_MAX)
                q[3] = 0
            elif aus > 0:
                q[3] += 1
                self.ausreisser += 1
                if q[3] >= GEGEN_MAX:
                    q[2] = 0.3                             # Gedaechtnis lag falsch: Vertrauen weg,
                    q[3] = 0                               # die naechsten Messungen ziehen den Punkt
        self._anbauen(anbau)
        self._glaetten()
        angenommen += len(anbau)
        self.punkte_zuletzt = angenommen
        if angenommen >= PUNKTE_MIN:
            self.blind_mm = 0.0
            self.blind_bilder = 0
        else:
            self.blind_bilder += 1

    def _anbauen(self, anbau):
        """Messpunkte vor und hinter der Kette anhaengen (aneinanderreihen, Luecken nicht ueberbruecken)."""
        if not anbau:
            return
        if not self.p:
            # neue Kette: beim Punkt nahe am Auto anfangen, dann immer den naechsten Nachbarn nehmen
            rest = sorted(anbau, key=lambda q: q[1])
            kette = [rest.pop(0)]
            while rest:
                lx, ly = kette[-1][0], kette[-1][1]
                j = min(range(len(rest)), key=lambda k: (rest[k][0] - lx) ** 2 + (rest[k][1] - ly) ** 2)
                if math.hypot(rest[j][0] - lx, rest[j][1] - ly) > ANSCHLUSS_MM:
                    break
                kette.append(rest.pop(j))
            if len(kette) >= 3:
                self.p = _neu_teilen([[q[0], q[1], q[2], 0] for q in kette])
            return
        cos_anschluss = math.cos(math.radians(ANSCHLUSS_GRAD))
        for richtung in (1, -1):
            if richtung == 1:
                ende, vor_ende = self.p[-1], self.p[max(0, len(self.p) - 4)]
            else:
                ende, vor_ende = self.p[0], self.p[min(len(self.p) - 1, 3)]
            tx, ty = ende[0] - vor_ende[0], ende[1] - vor_ende[1]
            tn = math.hypot(tx, ty)
            if tn < 1e-6:
                continue
            tx, ty = tx / tn, ty / tn
            neu = []
            rest = list(anbau)
            while rest:
                lx, ly = (neu[-1][0], neu[-1][1]) if neu else (ende[0], ende[1])
                j = min(range(len(rest)), key=lambda k: (rest[k][0] - lx) ** 2 + (rest[k][1] - ly) ** 2)
                d = math.hypot(rest[j][0] - lx, rest[j][1] - ly)
                if d > ANSCHLUSS_MM:
                    break
                q = rest.pop(j)
                if d > 5.0 and ((q[0] - lx) * tx + (q[1] - ly) * ty) / d < cos_anschluss:
                    continue                               # knickt ab (z. B. Seitenarm einer Kreuzung)
                rr = self._naechster(q[0], q[1])          # nur Punkte, die die Kette wirklich verlaengern
                if rr is not None:
                    i, f, _s, _l = rr
                    if richtung == 1 and not (i == len(self.p) - 2 and f > 1.0):
                        continue
                    if richtung == -1 and not (i == 0 and f < 0.0):
                        continue
                neu.append([q[0], q[1], q[2], 0])
            if neu:
                self.p = _neu_teilen(self.p + neu) if richtung == 1 else _neu_teilen(list(reversed(neu)) + self.p)
        s = 0.0
        for i in range(1, len(self.p)):
            s += math.hypot(self.p[i][0] - self.p[i - 1][0], self.p[i][1] - self.p[i - 1][1])
            if s > LAENGE_MAX:
                self.p = self.p[:i]
                break

    def _glaetten(self):
        """Die Spur ist glatt: Punkte leicht mit den Nachbarn mitteln, dann gleichmaessig neu verteilen."""
        n = len(self.p)
        if n < 3:
            return
        neu = [list(self.p[0])]
        for j in range(1, n - 1):
            a, q, b = self.p[j - 1], self.p[j], self.p[j + 1]
            neu.append([0.25 * a[0] + 0.5 * q[0] + 0.25 * b[0], 0.25 * a[1] + 0.5 * q[1] + 0.25 * b[1], q[2], q[3]])
        neu.append(list(self.p[-1]))
        self.p = _neu_teilen(neu)

    # -------------------------------------------------------------- 4. Abfrage
    def zielpunkt(self, L, w_min=0.2):
        """Punkt der Spurmitte im Abstand L (mm) von der Hinterachse: (x, y, vertrauen) oder None.
        Laeuft die Kette vorher aus, wird sie mit der Kruemmung ihres letzten Stuecks fortgesetzt."""
        p = [q for q in self.p if q[2] >= w_min]
        if len(p) < 3:
            return None
        d0 = math.hypot(p[0][0], p[0][1])
        if d0 > L:
            # Kette faengt erst hinter L an (z. B. mitten auf einer Kreuzung): entlang ihrer Richtung
            # zum Auto hin verlaengern; das Vertrauen sinkt mit der Laenge der Verlaengerung
            b = p[min(len(p) - 1, 3)]
            tx, ty = p[0][0] - b[0], p[0][1] - b[1]
            tn = math.hypot(tx, ty)
            if tn < 1e-6:
                return None
            tx, ty = tx / tn, ty / tn
            x, y = p[0][0], p[0][1]
            for schritt in range(1, 100):
                x += 10.0 * tx
                y += 10.0 * ty
                if math.hypot(x, y) <= L:
                    return (x, y, p[0][2] * math.exp(-schritt * 10.0 / ALTERUNG_MM))
            return None
        for i in range(len(p) - 1):
            d1 = math.hypot(p[i + 1][0], p[i + 1][1])
            if d0 <= L < d1:
                f = (L - d0) / (d1 - d0)
                return (p[i][0] + f * (p[i + 1][0] - p[i][0]), p[i][1] + f * (p[i + 1][1] - p[i][1]),
                        min(p[i][2], p[i + 1][2]))
            d0 = d1
        # Fortsetzung als Kreisbogen: Richtung und Kruemmung als Ausgleichsgerade h(s) der letzten 300 mm
        k0 = max(0, len(p) - 1 - int(300.0 / ABSTAND))
        ss = sw = sh = sss = ssh = 0.0
        s_lauf = 0.0
        h_alt = None
        for i in range(k0, len(p) - 1):
            dx, dy = p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]
            l = math.hypot(dx, dy)
            if l < 1e-6:
                continue
            h = math.atan2(dx, dy)
            if h_alt is not None:
                h = h_alt + (h - h_alt + math.pi) % (2 * math.pi) - math.pi
            h_alt = h
            g = min(p[i][2], p[i + 1][2])
            sm = s_lauf + 0.5 * l
            sw += g
            ss += g * sm
            sh += g * h
            sss += g * sm * sm
            ssh += g * sm * h
            s_lauf += l
        if sw <= 0.0 or h_alt is None:
            return None
        var = sss / sw - (ss / sw) ** 2
        kr = (ssh / sw - (ss / sw) * (sh / sw)) / var if var > 100.0 else 0.0
        kr = max(-KRUEMMUNG_MAX, min(KRUEMMUNG_MAX, kr))
        h_ende = sh / sw + kr * (s_lauf - ss / sw)
        b = p[-1]
        x, y, h = b[0], b[1], h_ende
        for _ in range(150):
            x += 10.0 * math.sin(h)
            y += 10.0 * math.cos(h)
            h += kr * 10.0
            if math.hypot(x, y) >= L:
                return (x, y, 0.0)
        return None

    def gueltig(self, L_nah):
        z = self.zielpunkt(L_nah)
        return (z is not None and z[2] >= W_SICHER * 0.5 and self.blind_mm <= BLIND_MAX_MM
                and self.blind_bilder <= BLIND_MAX_BILDER)


def _neu_teilen(p):
    """Kette in gleichen Abstaenden ABSTAND neu verteilen (Vertrauen und Zaehler mitnehmen)."""
    if len(p) < 2:
        return p
    neu = [list(p[0])]
    rest = ABSTAND
    for i in range(len(p) - 1):
        a, b = p[i], p[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(dx, dy)
        if l <= 1e-9:
            continue
        pos = 0.0
        while l - pos >= rest:
            pos += rest
            f = pos / l
            neu.append([a[0] + f * dx, a[1] + f * dy, a[2] + f * (b[2] - a[2]), max(a[3], b[3])])
            rest = ABSTAND
        rest -= (l - pos)
    if math.hypot(p[-1][0] - neu[-1][0], p[-1][1] - neu[-1][1]) > 0.3 * ABSTAND:
        neu.append(list(p[-1]))
    return neu
