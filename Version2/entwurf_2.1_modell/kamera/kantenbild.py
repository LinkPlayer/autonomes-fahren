"""Kantenbild fuer Version 2.1: Sobel-Kanten (1 = Kante, 0 = keine) in den Bildzeilen, in denen gesucht wird.

Gerechnet wird wie im Modul sobel.mpy, das uns ein anderes Team gegeben hat (C, wenige ms pro Bild). Der Quelltext
gehoert diesem Team und liegt deshalb nicht in diesem Repo; wie man sobel.mpy baut, steht in Version2/README.md.
  g = |gx| + |gy| mit den 3x3-Sobel-Kernen; Kante, wenn g >= Schwelle (0 ... 2040). Rand = 0.
Getrennt gerechnet (dieselben ganzen Zahlen wie die 3x3-Kerne), o/m/u = Zeile darueber, die Zeile selbst, darunter:
  gx = (o[x+1] + 2 m[x+1] + u[x+1]) - (o[x-1] + 2 m[x-1] + u[x-1])
  gy = (u[x-1] - o[x-1]) + 2 (u[x] - o[x]) + (u[x+1] - o[x+1])
Ein Helligkeitssprung von d Graustufen quer zur Zeile gibt g = 4 d (Schwelle 200: Sprung ab 50 Graustufen).

Fehlt sobel.mpy auf der Kamera (oder rechnet es anders als erwartet), rechnet dieses Modul dasselbe selbst: auf der
Kamera mit Viper (langsamer), am PC mit numpy, sonst in Python (nur zum Testen, sehr langsam). Welcher Weg, steht
beim Start im Terminal. Alle Wege liefern Bit fuer Bit dasselbe (beim Laden geprueft, und test_kantenbild.py).

Das Kantenbild hat kein Vorzeichen: hell -> dunkel und dunkel -> hell sehen gleich aus. Welche Seite heller ist,
prueft die Kantensuche im Graubild (kantensuche.py).
"""
import sys
from array import array

import spurmodell as SM

HIST_FAECHER = 64        # Histogramm von g in Faechern zu 32 (wie sobel.mpy): fuer die Schwelle aus dem Bild
HIST_SCHIEBEN = 5
G_MAX = 2040

ART = ["?"]              # wie gerechnet wird: "sobel.mpy (C)", "numpy", "Viper", "Python"
hist = array("I", [0] * HIST_FAECHER)
_karte = [None]          # bytearray w * h, einmal angelegt
_weg = [None]            # gewaehlte Funktion (buf, karte, w, A, schwelle, mit_hist)
_sobel = [None]          # Modul sobel (sobel.mpy)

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
    """Zeilen, fuer die das Kantenbild gebraucht wird: zeilen (array H, absteigend), das Band y0 ... y1 drumherum
    (y0 = oberste Zeile - 1, y1 = unterste + 1: dort rechnet sobel.mpy nicht, Rand) und alle Zeilen dazwischen
    (fuer das Histogramm)."""

    def __init__(self, zeilen):
        self.zeilen = array("H", sorted(zeilen, reverse=True))
        self.y0 = min(zeilen) - 1
        self.y1 = max(zeilen) + 1
        self.alle = array("H", list(range(self.y1 - 1, self.y0, -1)))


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


def _mit_sobel_mpy(buf, dst, w, A, thr, mit_hist):
    a, b = A.y0 * w, (A.y1 + 1) * w
    s = _sobel[0]
    if mit_hist:
        s.sobel_into_hist(memoryview(buf)[a:b], memoryview(dst)[a:b], w, A.y1 - A.y0 + 1, thr, hist)
    else:
        s.sobel_into(memoryview(buf)[a:b], memoryview(dst)[a:b], w, A.y1 - A.y0 + 1, thr)


def _mit_numpy(buf, dst, w, A, thr, mit_hist):
    np = SM.np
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


def rechnen(buf, w, h, A, schwelle, mit_hist=False):
    """Kantenbild des Graubilds buf (w x h) fuer die Zeilen von A (Band). -> bytearray w * h; gueltig sind die
    Zeilen A.zeilen (mit Histogramm: alle Zeilen des Bands). mit_hist: hist = Histogramm von g in diesen Zeilen."""
    k = karte(w, h)
    if _weg[0] is None:
        waehlen()
    _weg[0](buf, k, w, A, int(schwelle), mit_hist)
    return k


def level(h, promille):
    """Wie sobel.level: der Betrag g, den die staerksten 'promille' Promille der Pixel erreichen (untere Grenze des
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


def _probe(rechnen_f):
    """Kuenstliches Bild (8 Zeilen, Streifen und Rauschen) mit Schwelle 200 und Histogramm -> (Karte, Histogramm)."""
    w = 320
    z = SM.Zufall(7)
    buf = bytearray(w * 8)
    for i in range(len(buf)):
        x = i % w
        v = 230 - z(40) if (x // 9) % 3 else 25 + z(40)
        buf[i] = v if z(6) else z(256)
    A = Band([6, 5, 4, 3, 2, 1])
    dst = bytearray(w * 8)
    rechnen_f(buf, dst, w, A, 200, True)
    ohne = bytearray(w * 8)
    rechnen_f(buf, ohne, w, A, 120, False)
    return list(dst[w:7 * w]), list(hist), list(ohne[w:7 * w])


def waehlen():
    """Weg fuers Kantenbild waehlen: sobel.mpy, wenn es da ist und bei der Probe genauso rechnet wie die Python-Fassung;
    sonst am PC numpy, auf der Kamera Viper (Schalter VIPER/VIPER_AUS in spurmodell.py, Name "sobel"), sonst Python."""
    py = _mit_funktion(SM.uebersetzen(_SOBEL_SRC, "sobel_zeilen", False)[0])
    soll = None
    try:
        import sobel
        _sobel[0] = sobel
        soll = _probe(py)
        if _probe(_mit_sobel_mpy) == soll:
            _weg[0] = _mit_sobel_mpy
            ART[0] = "sobel.mpy (C)"
            SM.meldung("Kantenbild mit sobel.mpy (C)")
            return
        print("WARNUNG: 2.1, sobel.mpy rechnet anders als erwartet -> eigener Ersatz (langsamer)")
    except ImportError:
        if sys.implementation.name == "micropython":
            print("2.1: sobel.mpy fehlt -> Kantenbild mit eigenem Ersatz (langsamer, siehe LIESMICH.txt)")
    except Exception as e:
        print("WARNUNG: 2.1, sobel.mpy geht nicht (%r) -> eigener Ersatz (langsamer)" % (e,))
    if sys.implementation.name != "micropython" and SM.np is not None:
        _weg[0] = _mit_numpy
        ART[0] = "numpy"
        return
    if soll is None:
        soll = _probe(py)
    f, viper = SM.uebersetzen(_SOBEL_SRC, "sobel_zeilen", "sobel" not in SM.VIPER_AUS)
    SM.VIPER_STAND["sobel"] = False
    if viper:
        try:
            SM.meldung("Viper sobel: Probe ...")
            if _probe(_mit_funktion(f)) == soll:
                SM.VIPER_STAND["sobel"] = True
                _weg[0] = _mit_funktion(f)
                ART[0] = "Viper"
                SM.meldung("Viper sobel: ok")
                return
            print("WARNUNG: 2.1, Viper-Fassung von sobel rechnet anders -> Python (sehr langsam)")
        except Exception as e:
            print("WARNUNG: 2.1, Viper-Fassung von sobel geht nicht (%s) -> Python (sehr langsam)" % e)
    _weg[0] = py
    ART[0] = "Python"
