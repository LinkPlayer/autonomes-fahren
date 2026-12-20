"""Kantenbild (3.0): Sobel-Kanten in den Suchzeilen. 1 = Kante, 0 = keine.

Gerechnet wird wie im Modul sobel.mpy eines anderen Teams (C). Den Quelltext hat uns das Team gegeben; er gehoert
ihm und liegt deshalb nicht im Repo. Wie man sobel.mpy baut: Doku/Notizen.md, Verlauf 19.12.
  g = |gx| + |gy| mit den 3x3-Sobel-Kernen; Kante, wenn g >= Schwelle (0 ... 2040). Rand = 0.
  Getrennt gerechnet (dieselben ganzen Zahlen), o/m/u = Zeile darueber, die Zeile selbst, darunter:
    gx = (o[x+1] + 2 m[x+1] + u[x+1]) - (o[x-1] + 2 m[x-1] + u[x-1])
    gy = (u[x-1] - o[x-1]) + 2 (u[x] - o[x]) + (u[x+1] - o[x+1])
  Ein Helligkeitssprung von d Graustufen quer zur Zeile gibt g = 4 d (Schwelle 200: ab 50 Graustufen).

Wege, alle Bit fuer Bit gleich (beim Start mit einer Probe geprueft, am PC mit PC/Pruefstand/test_kantenbild.py):
  "sobel.mpy"  C-Modul, nur wenn sobel.mpy auf der Kamera liegt
  "viper"      unser Nachbau in Viper (Kamera)
  "numpy"      nur am PC
  "python"     ueberall, sehr langsam (nur zum Testen)
Welcher Weg gewaehlt wurde, steht beim Start im Terminal und in ART[0].

Das Kantenbild hat kein Vorzeichen: hell -> dunkel und dunkel -> hell sehen gleich aus. Welche Seite heller ist,
prueft spaeter die Kantensuche im Graubild.
"""
import sys
from array import array

import einstellungen as E
import viper as V

try:
    import numpy as np  # nur am PC (auf der Kamera gibt es kein numpy)
except ImportError:
    np = None

G_MAX = 2040
HIST_FAECHER = 64   # Histogramm von g in Faechern zu 32 (wie sobel.mpy), fuer eine Schwelle aus dem Bild
HIST_SCHIEBEN = 5

ART = ["?"]         # gewaehlter Weg
hist = array("I", [0] * HIST_FAECHER)
_karte = [None]     # bytearray w * h, einmal angelegt
_weg = [None]       # gewaehlte Funktion (buf, karte, w, band, schwelle, mit_hist)
_sobel = [None]     # Modul sobel (sobel.mpy)
_gemeldet = [False]  # "sobel.mpy fehlt" nur einmal melden

_SOBEL_SRC = """
@micropython.viper
def sobel_zeilen(src, dst, w: int, zeilen, nz: int, thr: int, hist, mit_hist: int):
    S = ptr8(src)
    D = ptr8(dst)
    Z = ptr16(zeilen)
    Hi = ptr32(hist)
    r = 0
    while r < nz:
        y = int(Z[r])
        o = (y - 1) * w
        m = y * w
        u = m + w
        D[m] = 0
        D[m + w - 1] = 0
        sl = int(S[o]) + 2 * int(S[m]) + int(S[u])
        dl = int(S[u]) - int(S[o])
        sm = int(S[o + 1]) + 2 * int(S[m + 1]) + int(S[u + 1])
        dm = int(S[u + 1]) - int(S[o + 1])
        x = 1
        while x < w - 1:
            a = int(S[o + x + 1])
            c = int(S[u + x + 1])
            sr = a + 2 * int(S[m + x + 1]) + c
            dr = c - a
            gx = sr - sl
            if gx < 0:
                gx = 0 - gx
            gy = dl + 2 * dm + dr
            if gy < 0:
                gy = 0 - gy
            g = gx + gy
            if g >= thr:
                D[m + x] = 1
            else:
                D[m + x] = 0
            if mit_hist != 0:
                Hi[g >> 5] = int(Hi[g >> 5]) + 1
            sl = sm
            dl = dm
            sm = sr
            dm = dr
            x += 1
        r += 1
"""


class Band:
    """Suchzeilen, fuer die das Kantenbild gebraucht wird.

    zeilen: array H, absteigend (unten im Bild zuerst). y0 ... y1: das Band drumherum (eine Zeile mehr oben und unten,
    dort rechnet Sobel nicht, Rand). alle: alle Zeilen dazwischen (fuer das Histogramm). einzeln: Die Suchzeilen liegen
    mindestens 2 Zeilen auseinander, sobel.mpy darf sie also einzeln rechnen (je ein Fenster aus 3 Zeilen), ohne dass
    ein Fenster das Ergebnis einer anderen Suchzeile loescht."""

    def __init__(self, zeilen):
        self.zeilen = array("H", sorted(zeilen, reverse=True))
        self.y0 = min(zeilen) - 1
        self.y1 = max(zeilen) + 1
        self.alle = array("H", list(range(self.y1 - 1, self.y0, -1)))
        z = self.zeilen
        self.einzeln = all(z[i] - z[i + 1] >= 2 for i in range(len(z) - 1))


def karte(w, h):
    if _karte[0] is None or len(_karte[0]) != w * h:
        _karte[0] = bytearray(w * h)
    return _karte[0]


def _mit_funktion(f):
    def rechnen(buf, dst, w, A, thr, mit_hist):
        if mit_hist:
            for i in range(HIST_FAECHER):
                hist[i] = 0
            f(buf, dst, w, A.alle, len(A.alle), thr, hist, 1)
        else:
            f(buf, dst, w, A.zeilen, len(A.zeilen), thr, hist, 0)
    return rechnen


def _mit_sobel_mpy(buf, dst, w, A, thr, mit_hist, am_stueck=False):
    """sobel.mpy: Zeile fuer Zeile (je 3 Zeilen), wenn das geht; mit Histogramm oder am_stueck das ganze Band."""
    s = _sobel[0]
    mb = memoryview(buf)
    md = memoryview(dst)
    if mit_hist or am_stueck or not A.einzeln:
        a, b = A.y0 * w, (A.y1 + 1) * w
        if mit_hist:
            s.sobel_into_hist(mb[a:b], md[a:b], w, A.y1 - A.y0 + 1, thr, hist)
        else:
            s.sobel_into(mb[a:b], md[a:b], w, A.y1 - A.y0 + 1, thr)
    else:
        n3 = 3 * w
        for y in A.zeilen:
            a = (y - 1) * w
            s.sobel_into(mb[a:a + n3], md[a:a + n3], w, 3, thr)


def _mit_sobel_mpy_band(buf, dst, w, A, thr, mit_hist):
    _mit_sobel_mpy(buf, dst, w, A, thr, mit_hist, True)


def _mit_numpy(buf, dst, w, A, thr, mit_hist):
    y0, y1 = A.y0, A.y1
    B = np.frombuffer(buf, dtype=np.uint8, count=(y1 + 1) * w)[y0 * w:].reshape(y1 - y0 + 1, w).astype(np.int32)
    s = B[:-2] + 2 * B[1:-1] + B[2:]
    d = B[2:] - B[:-2]
    g = np.abs(s[:, 2:] - s[:, :-2]) + np.abs(d[:, :-2] + 2 * d[:, 1:-1] + d[:, 2:])
    K = np.frombuffer(dst, dtype=np.uint8).reshape(-1, w)
    K[y0, :] = 0
    K[y1, :] = 0
    K[y0 + 1:y1, 0] = 0
    K[y0 + 1:y1, w - 1] = 0
    K[y0 + 1:y1, 1:w - 1] = g >= thr
    if mit_hist:
        z = np.bincount((g >> HIST_SCHIEBEN).ravel(), minlength=HIST_FAECHER)
        for i in range(HIST_FAECHER):
            hist[i] = int(z[i])


def rechnen(buf, w, h, A, schwelle=None, mit_hist=False):
    """Kantenbild des Graubilds buf (w x h) fuer die Zeilen des Bands A. -> bytearray w * h.

    Gueltig sind die Zeilen A.zeilen (mit Histogramm: alle Zeilen des Bands). mit_hist: hist = Histogramm von g."""
    k = karte(w, h)
    if _weg[0] is None:
        waehlen()
    _weg[0](buf, k, w, A, int(E.SOBEL_SCHWELLE if schwelle is None else schwelle), mit_hist)
    return k


def level(h, promille):
    """Wie sobel.level: der Betrag g, den die staerksten `promille` Promille der Pixel erreichen (untere Grenze des
    Fachs). 0 bei leerem Histogramm."""
    total = 0
    for i in range(HIST_FAECHER):
        total += h[i]
    if total == 0:
        return 0
    ziel = (total // 1000) * promille + ((total % 1000) * promille + 999) // 1000
    summe = 0
    i = HIST_FAECHER - 1
    while i >= 0:
        summe += h[i]
        if summe >= ziel:
            return i << HIST_SCHIEBEN
        i -= 1
    return 0


def _zufall(saat):
    """Kleiner Zufallsgenerator (bleibt unter 2^17, auf der Kamera also ohne grosse Zahlen)."""
    s = [saat]

    def z(n):
        s[0] = (s[0] * 75 + 74) % 65537
        return s[0] % n
    return z


def _probe(f):
    """Kuenstliches Bild (48 x 8, Streifen und Rauschen): Schwelle 200 mit Histogramm, 120 ohne, und einzelne
    Zeilen mit Abstand 2. -> Ergebnis zum Vergleichen. Klein, damit die Probe auch in Python schnell geht."""
    w = 48
    z = _zufall(7)
    buf = bytearray(w * 8)
    for i in range(len(buf)):
        x = i % w
        v = 230 - z(40) if (x // 9) % 3 else 25 + z(40)
        buf[i] = v if z(6) else z(256)
    A = Band([6, 5, 4, 3, 2, 1])
    dst = bytearray(w * 8)
    f(buf, dst, w, A, 200, True)
    ohne = bytearray(w * 8)
    f(buf, ohne, w, A, 120, False)
    B = Band([6, 4, 2])
    einz = bytearray(w * 8)
    f(buf, einz, w, B, 160, False)
    return (bytes(dst[w:7 * w]), list(hist), bytes(ohne[w:7 * w]),
            bytes(einz[6 * w:7 * w]) + bytes(einz[4 * w:5 * w]) + bytes(einz[2 * w:3 * w]))


def waehlen(weg=None):
    """Weg fuers Kantenbild waehlen und mit einer Probe pruefen. -> Name des Wegs (steht auch in ART[0]).

    weg: None = E.SOBEL_WEG, und wenn der auch None ist: automatisch (sobel.mpy, wenn es da ist, sonst numpy am PC
    bzw. Viper auf der Kamera, sonst Python). Fest: "sobel.mpy", "sobel.mpy band", "viper", "numpy", "python".
    Gibt es einen fest gewuenschten Weg hier nicht oder besteht er die Probe nicht, wird automatisch gewaehlt."""
    if weg is None:
        weg = E.SOBEL_WEG
    py = _mit_funktion(_python_funktion())
    soll = _probe(py)
    automatisch = ["sobel.mpy", "numpy", "viper"]
    kandidaten = automatisch if weg is None else [weg] + [k for k in automatisch if k != weg]
    for k in kandidaten:
        f = _bereitstellen(k)
        if f is None:
            if k == weg:
                V.meldung("Kantenbild: %s gibt es hier nicht -> automatisch" % k)
            continue
        try:
            if _probe(f) == soll:
                _weg[0] = f
                ART[0] = k
                V.meldung("Kantenbild mit %s" % k)
                return k
            print("WARNUNG 3.0: Kantenbild %s rechnet anders als erwartet -> naechster Weg" % k)
        except Exception as e:
            print("WARNUNG 3.0: Kantenbild %s geht nicht (%r) -> naechster Weg" % (k, e))
    _weg[0] = py
    ART[0] = "python"
    V.meldung("Kantenbild mit python (sehr langsam)")
    return "python"


def _python_funktion():
    g = {"ptr8": V._zeiger, "ptr16": V._zeiger, "ptr32": V._zeiger}
    exec(_SOBEL_SRC.replace("@micropython.viper\n", ""), g)
    return g["sobel_zeilen"]


def _bereitstellen(k):
    """Funktion fuer den Weg k oder None, wenn es den Weg hier nicht gibt."""
    if k in ("sobel.mpy", "sobel.mpy band"):
        try:
            import sobel
            _sobel[0] = sobel
        except ImportError:
            if sys.implementation.name == "micropython" and k == "sobel.mpy" and not _gemeldet[0]:
                V.meldung("sobel.mpy fehlt -> eigener Nachbau")
                _gemeldet[0] = True
            return None
        return _mit_sobel_mpy if k == "sobel.mpy" else _mit_sobel_mpy_band
    if k == "numpy":
        if np is None or sys.implementation.name == "micropython":
            return None
        return _mit_numpy
    if k == "viper":
        V.meldung("Viper sobel: Probe ...")
        f, ist_viper = V.uebersetzen(_SOBEL_SRC, "sobel_zeilen")
        if not ist_viper:
            return None
        return _mit_funktion(f)
    if k == "python":
        return _mit_funktion(_python_funktion())
    raise ValueError("unbekannter Weg %r" % (k,))
