"""Kanten (3.0): die Innenkanten der Randlinien in den Suchzeilen finden.

Grundlage ist das Kantenbild (kantenbild.py, 1 = Kante). Es hat kein Vorzeichen, deshalb zaehlt eine Kante nur, wenn
die Spurseite im Graubild heller ist als die Linienseite (je 2 Pixel, Summe mindestens E.KANTE_HELLER mehr). So werden
die Aussenkanten der Linien und dunkle Flecken auf der Spur nicht genommen.
Seit 23.12. (3.0.0-beta.6) darf es ausserdem hinter der Linie (bis JENSEITS_PIXEL weiter) nicht heller sein als auf der
Spurseite (Summe von je 2 Pixeln, hoechstens E.JENSEITS_HELLER mehr). Sonst ist die "Spurseite" der Boden neben der Strecke
und die weisse Spur liegt hinter der Linie: Mit Gas 230 hielt die Kamera so die rechte Randlinie fuer die linke.

Kante = Anfang eines Laufs von Kantenpixeln, von der Spur her gesehen (das erste Kantenpixel nach der hellen Spur).

Zwei Arten zu suchen, in denselben Suchzeilen:
  start()    ohne Gedaechtnis (Start, Spur verloren): wie 1.0 von der Mitte nach aussen bis zur ersten Kante. Die Mitte
             wandert von Zeile zu Zeile mit. Unten im Bild wird um das eigene Auto herum gesucht.
  fenster()  mit Gedaechtnis: nur in einem Fenster um die Vorhersage; die passende Kante, die ihr am naechsten liegt,
             gewinnt. An einer Kreuzung bleibt die Suche so bei der eigenen Randlinie. Wo das eigene Auto im Bild ist
             (AUTO_UMRISS), wird nicht gesucht.

Die Pixelarbeit machen Viper-Funktionen (Maschinencode auf der Kamera). Beim Laden werden Viper- und Python-Fassung mit
einem kuenstlichen Bild verglichen; Viper nur, wenn beide gleich rechnen (Schalter in einstellungen.py).
"""
from array import array

import einstellungen as E
import viper as V

W = 320
KEINE = -1

_ERSTE_SRC = """
@micropython.viper
def erste_kante(karte, buf, w: int, y: int, von: int, bis: int, schritt: int, heller: int, weit: int, mehr: int) -> int:
    K = ptr8(karte)
    G = ptr8(buf)
    m = y * w
    x = von
    while x != bis:
        if int(K[m + x]) != 0:
            spur = int(G[m + x - schritt]) + int(G[m + x - 2 * schritt])
            linie = int(G[m + x + schritt]) + int(G[m + x + 2 * schritt])
            if spur - linie >= heller:
                k = x - 5 * schritt
                if k >= 0:
                    if k < w:
                        spur = int(G[m + k]) + int(G[m + k + schritt])
                spur += mehr
                k = 3
                while k < weit:
                    z = x + k * schritt
                    if z < 2:
                        k = weit
                    elif z > w - 3:
                        k = weit
                    elif int(G[m + z]) + int(G[m + z + schritt]) > spur:
                        break
                    k += 1
                if k >= weit:
                    return x
            while x != bis and int(K[m + x]) != 0:
                x += schritt
        else:
            x += schritt
    return -1
"""

_NAECHSTE_SRC = """
@micropython.viper
def naechste_kante(karte, buf, w: int, y: int, von: int, bis: int, mitte: int, s: int, heller: int, weit: int, mehr: int) -> int:
    K = ptr8(karte)
    G = ptr8(buf)
    m = y * w
    while von > 2 and int(K[m + von]) != 0 and int(K[m + von - 1]) != 0:
        von -= 1
    while bis < w - 3 and int(K[m + bis]) != 0 and int(K[m + bis + 1]) != 0:
        bis += 1
    best = -1
    bestd = 100000
    x = von
    while x <= bis:
        if int(K[m + x]) != 0:
            a = x
            while x <= bis and int(K[m + x]) != 0:
                x += 1
            st = a
            if s < 0:
                st = x - 1
            spur = int(G[m + st - s]) + int(G[m + st - 2 * s])
            linie = int(G[m + st + s]) + int(G[m + st + 2 * s])
            if spur - linie >= heller:
                d = st - mitte
                if d < 0:
                    d = 0 - d
                if d < bestd:
                    k = st - 5 * s
                    if k >= 0:
                        if k < w:
                            spur = int(G[m + k]) + int(G[m + k + s])
                    spur += mehr
                    k = 3
                    while k < weit:
                        z = st + k * s
                        if z < 2:
                            k = weit
                        elif z > w - 3:
                            k = weit
                        elif int(G[m + z]) + int(G[m + z + s]) > spur:
                            break
                        k += 1
                    if k >= weit:
                        bestd = d
                        best = st
        else:
            x += 1
    return best
"""


def _python(src, name):
    g = {"ptr8": V._zeiger, "ptr16": V._zeiger, "ptr32": V._zeiger}
    exec(src.replace("@micropython.viper\n", ""), g)
    return g[name]


def _probe(erste, naechste):
    """Kuenstliche Zeilen: helle Spur, dunkle Linien, Stoerungen. -> Ergebnisse zum Vergleichen."""
    w = 64
    buf = bytearray(w * 3)
    karte = bytearray(w * 3)
    for x in range(w):
        v = 200
        if 10 <= x < 14 or 50 <= x < 53:
            v = 40          # Randlinien
        if 30 <= x < 32:
            v = 90          # dunkler Fleck auf der Spur
        buf[w + x] = v
    for x in range(2, w - 2):
        if abs(buf[w + x + 1] - buf[w + x - 1]) >= 60:
            karte[w + x] = 1
    erg = []
    for von, bis, schritt in ((32, 1, -1), (32, w - 2, 1), (20, 1, -1), (40, w - 2, 1)):
        erg.append(erste(karte, buf, w, 1, von, bis, schritt, E.KANTE_HELLER, 30, 20))
    for von, bis, mitte, s in ((2, 30, 12, -1), (40, 61, 52, 1), (2, 61, 31, 1), (2, 61, 31, -1)):
        erg.append(naechste(karte, buf, w, 1, von, bis, mitte, s, E.KANTE_HELLER, 30, 20))
    return erg


class Kanten:
    def __init__(self, zeilen=()):
        py_e = _python(_ERSTE_SRC, "erste_kante")
        py_n = _python(_NAECHSTE_SRC, "naechste_kante")
        soll = _probe(py_e, py_n)
        self.erste, self.naechste = py_e, py_n
        e, ve = V.uebersetzen(_ERSTE_SRC, "erste_kante")
        n, vn = V.uebersetzen(_NAECHSTE_SRC, "naechste_kante")
        if ve and vn:
            V.meldung("Viper erste_kante, naechste_kante: Probe ...")
            try:
                if _probe(e, n) == soll:
                    self.erste, self.naechste = e, n
                    V.meldung("Viper Kanten: ok")
                else:
                    print("WARNUNG 3.0: Viper-Kanten rechnen anders -> Python (langsam)")
            except Exception as ex:
                print("WARNUNG 3.0: Viper-Kanten gehen nicht (%r) -> Python (langsam)" % (ex,))
        self.probe = soll
        self.jenseits = E.JENSEITS_HELLER   # spur.Spur.heller_boden() schaltet die Regel ab, wenn der Boden heller ist
        self.verdeckt = [0, 0]       # links, rechts: auto_bis, wenn die Randlinie unter dem Auto durchgeht, sonst 0
        self.auto_merken(zeilen)

    def auto_merken(self, zeilen):
        """Wo in den Suchzeilen das eigene Auto im Bild ist (AUTO_UMRISS)."""
        self.umriss = umriss(zeilen)        # je Suchzeile (von, bis) in Spalten oder None
        self.auto_bis = max([i for i, a in enumerate(self.umriss) if a is not None] or [0])   # oberste Zeile (Index)

    def start(self, karte, buf, zeilen):
        """Ohne Gedaechtnis, wie 1.0. zeilen: Bildzeilen, unten zuerst. -> (links, rechts): Spalte je Zeile oder KEINE."""
        links = [KEINE] * len(zeilen)
        rechts = [KEINE] * len(zeilen)
        mitte = E.X_AUTO
        breite = 0
        h, weit, mehr = E.KANTE_HELLER, E.JENSEITS_PIXEL, self.jenseits
        for i, v in enumerate(zeilen):
            xl = xr = mitte
            if v >= E.AUTO_OBEN:
                xl = min(xl, E.AUTO_L)
                xr = max(xr, E.AUTO_R)
            xl = max(2, min(W - 3, xl))
            xr = max(2, min(W - 3, xr))
            a = self.erste(karte, buf, W, v, xl, 1, -1, h, weit, mehr)
            b = self.erste(karte, buf, W, v, xr, W - 2, 1, h, weit, mehr)
            links[i], rechts[i] = a, b
            if a != KEINE and b != KEINE:
                breite = b - a
                mitte = (a + b) >> 1
            elif a != KEINE and breite > 0:
                mitte = a + (breite >> 1)
            elif b != KEINE and breite > 0:
                mitte = b - (breite >> 1)
            mitte = max(2, min(W - 3, mitte))
        return links, rechts

    def fenster(self, karte, buf, zeilen, vorher_l, vorher_r, halb_l, halb_r):
        """Mit Gedaechtnis. vorher_*: vorhergesagte Spalte je Zeile (oder None), halb_*: halbe Fensterbreite in Pixeln.
        -> (links, rechts) wie start(). Wo die Randlinie unter dem eigenen Auto liegen muss, wird nicht gesucht (der
        Rand des Autos sieht aus wie eine Linie); self.verdeckt sagt es bogen.auswerten()."""
        links = [KEINE] * len(zeilen)
        rechts = [KEINE] * len(zeilen)
        if len(self.umriss) != len(zeilen):
            self.auto_merken(zeilen)
        verdeckt = self.verdeckt
        verdeckt[0] = verdeckt[1] = 0
        h, weit, mehr = E.KANTE_HELLER, E.JENSEITS_PIXEL, self.jenseits
        for i, v in enumerate(zeilen):
            for vorher, halb, s, erg in ((vorher_l, halb_l, -1, links), (vorher_r, halb_r, 1, rechts)):
                p = vorher[i]
                if p is None:
                    continue
                m = int(p + 0.5)
                von = max(3, m - halb[i])
                bis = min(W - 4, m + halb[i])
                a = self.umriss[i]
                if a is not None and bis >= a[0] and von <= a[1]:   # Fenster reicht ins eigene Auto
                    if m < a[0]:
                        bis = a[0] - 1
                    elif m > a[1]:
                        von = a[1] + 1
                    else:
                        verdeckt[s > 0] = self.auto_bis
                        continue
                if von <= bis:
                    erg[i] = self.naechste(karte, buf, W, v, von, bis, m, s, h, weit, mehr)
        return links, rechts


def umriss(zeilen):
    """Eigenes Auto im Bild (AUTO_UMRISS) je Suchzeile: (von, bis) oder None."""
    u = []
    for v in zeilen:
        a = None
        for ab, von, bis in E.AUTO_UMRISS:
            if v >= ab:
                a = (von, bis)
        u.append(a)
    return u


def suchzeilen():
    """Suchzeilen nach einstellungen.py: gleichmaessig von Y_UNTEN bis Y_OBEN, unten zuerst, ohne doppelte."""
    n = max(2, E.ZEILEN_ANZAHL)
    z = []
    for i in range(n):
        y = E.Y_UNTEN - (i * (E.Y_UNTEN - E.Y_OBEN) + (n - 1) // 2) // (n - 1)
        if y not in z:
            z.append(y)
    return z
