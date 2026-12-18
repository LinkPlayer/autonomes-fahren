"""Spurmodell (Version 2.1, aus 2.0 Entwurf 3): die Spurmitte als glatte Kurve mit Kruemmungsverlauf, geschaetzt
mit einem Kalman-Filter aus den Kantenpunkten aller Zeilen und der Bewegung des Autos.

Reines Python ohne numpy, damit es spaeter auf der Kamera (MicroPython) laufen kann.

Was das Modell weiss (Zustand q), alles physikalische Groessen:
  q[0] = d        seitliche Lage der Hinterachse zur Spurmitte, mm, + = Auto rechts der Mitte
  q[1] = th       Richtung der Spur gegen die Laengsachse des Autos, rad, + = Spur laeuft nach rechts
  q[2+k] = kap_k  Kruemmung der Spur an Stuetzstellen alle KNOTEN_MM entlang der Spur, 1/mm, + = Rechtskurve,
                  Radius = 1 / kap. Die Stuetzstellen liegen fest am Boden (wie Markierungen auf der Strecke):
                  Stuetzstelle k liegt k * KNOTEN_MM - u vor dem Fusspunkt (u = 0 ... KNOTEN_MM). Faehrt das Auto
                  an einer vorbei, faellt sie weg und am fernen Ende kommt eine neue dazu. Zwischen den
                  Stuetzstellen linear, dahinter konstant.
  q[N-1] = f     Tempo-Faktor: wahres Tempo / angenommenes Tempo (nur wenn das Tempo nur angenommen ist, siehe
                  vorhersagen). Das Modell schaetzt ihn selbst: Dreht sich die Spur im Bild anders, als es Lenkung und
                  angenommenes Tempo vorhersagen, stimmt das Tempo nicht.
und wie sicher es sich ist (Kovarianz P).

Koordinaten wie die Kalibrierung: Hinterachse = (0, 0), x quer (+ rechts), y nach vorn, mm.
Kurve: Fusspunkt P(0) = -d * N(0) (der Punkt der Spurmitte, der der Hinterachse am naechsten liegt),
Richtung T(s) = (sin th(s), cos th(s)), Normale nach rechts N(s) = (cos th(s), -sin th(s)),
th(s) = th + Integral der Kruemmung von 0 bis s.

Ablauf pro Bild (Kalman-Filter):
  1. vorhersagen(ds, dpsi)  Das Auto ist ds weiter gefahren und hat sich um dpsi gedreht (+ = links). Die Spur
                            bleibt am Boden liegen: im Auto gesehen rutscht sie zurueck und dreht sich, der
                            Kruemmungsverlauf wandert um ds nach hinten (was eben fern war, ist jetzt mitte;
                            die Kruemmung jeder Stuetzstelle bleibt dabei, wie sie ist).
                            Die Unsicherheit waechst: Odometrie ist ungenau, am fernen Ende kommt neue Spur dazu.
  2. messen(kanten)         Jede Kante soll 255 mm links oder rechts der Spurmitte liegen. Die Abweichung ist die
                            Innovation (gemessen - vorhergesagt). Ist sie groesser, als Modell und Messung
                            zusammen erklaeren koennen (3 Sigma), ist es ein Ausreisser (z. B. Kante der kreuzenden
                            Spur) und zaehlt nicht. Die anderen verschieben das Modell (iteriertes Kalman-Update).
  3. Ausgabe                Zielpunkte im Abstand nah/mitte/fern von der Hinterachse (wie 1.0), dazu d, th und
                            der Kurvenradius.

Zahlen intern skaliert (SKALA), damit die Rechnung auch mit 32-Bit-Gleitkomma (Kamera) gut bleibt.
"""
import math

try:
    from ulab import numpy as np     # Kamera (OpenMV): numpy-Ersatz in C, in der Firmware enthalten
except ImportError:
    try:
        import numpy as np           # PC
    except ImportError:
        np = None
# VEKTOR: die schwere Rechnung (Kurve abtasten, Kalman-Update, Randlinien) fuer alle Kanten auf einmal mit
# numpy/ulab statt Kante fuer Kante in Python. Auf der Kamera viel schneller (17.12.: Python allein ca. 200 ms
# pro Bild, Ziel unter 30 ms). False = alte Rechnung in reinem Python (zum Vergleich, oder wenn ulab fehlt).
VEKTOR = np is not None
try:
    _LINALG = VEKTOR and np.linalg.inv is not None
except AttributeError:
    _LINALG = False

GRAD = 0.017453292519943295      # pi / 180 (math.radians fehlt in manchen MicroPython-Versionen)

try:
    from time import ticks_diff as _ticks_diff
    from time import ticks_us as _ticks_us
except ImportError:                     # PC
    import time as _time

    def _ticks_us():
        return int(_time.perf_counter() * 1000000)

    def _ticks_diff(a, b):
        return a - b

TEILE = {}      # Rechenzeit je Teil von 2.1 (us, aufsummiert); main_v2.py gibt sie alle 50 Bilder aus und leert sie


def _teil(name, t0):
    t = _ticks_us()
    TEILE[name] = TEILE.get(name, 0) + _ticks_diff(t, t0)
    return t


# ---------------------------------------------------------------------- Viper (Kamera): schnelle Schleifen
# Viper uebersetzt eine Python-Funktion beim Laden in Maschinencode (nur ganze Zahlen und Zeiger, sehr schnell).
# Jede Viper-Funktion steht als Text im Programm; am PC (oder wenn Viper fehlt) laeuft derselbe Text als normales
# Python. Wer sie benutzt, vergleicht beim ersten Mal beide Fassungen und nimmt Viper nur, wenn beide gleich rechnen.

# Schalter, falls die Kamera mit Viper haengt (18.12.: alpha.10 hing auf der Kamera, am PC nicht):
VIPER = True             # False: keine der neuen Viper-Funktionen (dann Python/ulab: gleiches Ergebnis, langsamer)
VIPER_AUS = ()           # einzelne abschalten, z. B. ("fenster", "zus"). Namen: sammeln, naechster, fenster, zus,
                         # sobel (Ersatz fuer sobel.mpy), suche, start, seiten
MELDEN = True            # beim Start und in den ersten Bildern ins Terminal schreiben, wie weit 2.1 kommt
SPUR = [3]               # so viele Bilder lang jeden Schritt melden (v2.verarbeite zaehlt herunter)
VIPER_STAND = {}         # Name -> True (Viper) / False (Python), zum Ansehen


def meldung(text):
    if MELDEN:
        print("2.1: " + text)


def spur(text):
    """In den ersten Bildern jeden Schritt melden: haengt die Kamera, steht im Terminal, wo."""
    if MELDEN and SPUR[0] > 0:
        print("2.1 Schritt: " + text)


def _ptr(x):
    return x


def uebersetzen(src, name, viper=True):
    """Viper-Funktion aus dem Text src -> (funktion, True); geht das nicht (oder viper=False, VIPER aus), dieselbe
    als Python -> (funktion, False)."""
    if viper and VIPER and name not in VIPER_AUS:
        try:
            import micropython
            g = {"micropython": micropython}
            exec(src, g)
            return g[name], True
        except (ImportError, AttributeError):
            pass                 # kein Viper hier (PC)
        except Exception as e:
            meldung("Viper %s nicht uebersetzbar (%r) -> Python" % (name, e))
    g = {"ptr8": _ptr, "ptr16": _ptr, "ptr32": _ptr}
    exec(src.replace("@micropython.viper\n", ""), g)
    return g[name], False


def viper_waehlen(src, name, probe):
    """Viper-Fassung von src, wenn sie bei der Probe dasselbe liefert wie die Python-Fassung -> (funktion, True),
    sonst die Python-Fassung -> (funktion, False). probe(f, viper) rechnet mit kuenstlichen Daten (beim Laden, damit
    das erste echte Bild nicht stockt) und gibt etwas Vergleichbares zurueck. Erst Python, dann Viper (wie 1.0)."""
    fp = uebersetzen(src, name, False)[0]
    fv, viper = uebersetzen(src, name)
    VIPER_STAND[name] = False
    if not viper:
        return fp, False
    try:
        soll = probe(fp, False)
        meldung("Viper %s: Probe ..." % name)
        ist = probe(fv, True)
        if ist == soll:
            meldung("Viper %s: ok" % name)
            VIPER_STAND[name] = True
            return fv, True
        print("WARNUNG: 2.1, Viper-Fassung von %s rechnet anders -> Python (langsam)" % name)
    except Exception as e:
        print("WARNUNG: 2.1, Viper-Fassung von %s geht nicht (%s) -> Python (langsam)" % (name, e))
    return fp, False


class Zufall:
    """Einfacher Zufall (lineare Kongruenz) fuer die Proben: auf Kamera und PC dieselbe Folge."""

    def __init__(self, s=12345):
        self.s = s

    def __call__(self, n):
        """ganze Zahl 0 ... n-1"""
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.s >> 8) % n


# Werte aus einem Array holen (wie np.take): ulab braucht dafuer auf der Kamera viel Zeit, Viper kopiert die 32-Bit-
# Woerter direkt. Nur fuer float-Arrays aus Rechnungen (zusammenhaengend im Speicher, keine Ausschnitte mit Schritt).
_SAMMELN_SRC = """
@micropython.viper
def sammeln(src, idx, n: int, k: int, plus: int, dst, ns: int):
    s = ptr32(src)
    ix = ptr16(idx)
    d = ptr32(dst)
    e = 0
    while e < n:
        a = (int(ix[e]) + plus) * k
        b = e * k
        if a + k > ns:
            a = 0
        j = 0
        while j < k:
            d[b + j] = s[a + j]
            j += 1
        e += 1
"""
_sammeln = [None]        # Viper-Funktion, wenn sie auf dieser Kamera richtig rechnet (_sammeln_pruefen), sonst np.take


def nimm(a, idx, plus=0):
    """a[idx + plus] (1D float-Array a, ganze Zahlen idx >= 0 als Array)."""
    f = _sammeln[0]
    if f is None or idx.itemsize != 2 or a.itemsize != 4:
        return np.take(a, idx + plus) if plus else np.take(a, idx)
    n = len(idx)
    d = np.zeros(n)
    f(a, idx, n, 1, plus, d, len(a))
    return d


def nimm_zeilen(A, idx, plus=0):
    """Zeilen A[idx + plus, :] eines 2D float-Arrays."""
    f = _sammeln[0]
    if f is None or idx.itemsize != 2 or A.itemsize != 4:
        return np.take(A, idx + plus if plus else idx, axis=0)
    n = len(idx)
    k = A.shape[1]
    d = np.zeros((n, k))
    f(A, idx, n, k, plus, d, A.shape[0] * k)
    return d


def _sammeln_pruefen():
    """Viper fuer nimm() nur, wenn es hier dasselbe liefert wie np.take (z. B. nicht bei 64-Bit-float in ulab)."""
    VIPER_STAND["sammeln"] = False
    if np is None:
        return
    try:
        f, viper = uebersetzen(_SAMMELN_SRC, "sammeln")
        if not viper:
            return
        a = np.array([0.5 * i - 3.0 for i in range(12)])
        A = np.array([[0.25 * i + j for j in range(3)] for i in range(4)])
        idx = np.array([2, 0, 1, 1, 2], dtype=np.uint16)
        soll1 = np.take(a, idx + 1).tolist()
        soll2 = [A[3].tolist(), A[1].tolist(), A[2].tolist()]
        meldung("Viper sammeln: Probe ...")
        d = np.zeros(5)
        f(a, idx, 5, 1, 1, d, 12)
        D = np.zeros((3, 3))
        f(A, idx, 3, 3, 1, D, 12)
        if d.tolist() == soll1 and D.tolist() == soll2:
            _sammeln[0] = f
            VIPER_STAND["sammeln"] = True
            meldung("Viper sammeln: ok")
        else:
            print("WARNUNG: 2.1, Viper-Fassung von sammeln rechnet anders -> ulab")
    except Exception as e:
        print("WARNUNG: 2.1, Viper-Fassung von sammeln geht nicht (%s) -> ulab" % e)


_sammeln_pruefen()


class Kanten:
    """Kanten eines Bilds als Arrays (numpy/ulab) statt als Liste von Tupeln (Rechenzeit auf der Kamera).
    x, y: Bodenpunkt in mm; seite: -1.0 links, +1.0 rechts (wie die Suche sie fand); v: Bildzeile (uint16).
    Reihenfolge: erst die n_links linken, dann die rechten Kanten, je Seite von nah nach fern (v absteigend).
    Nach v2.zusammenhang auch: verb (1.0 = verbunden), rx, ry (Richtung der Linie, Einheitsvektor), hat_r
    (1.0 = Richtung bekannt)."""

    def __init__(self, x, y, seite, v, n_links):
        self.x = x
        self.y = y
        self.seite = seite
        self.v = v
        self.n_links = n_links
        self.verb = self.rx = self.ry = self.hat_r = None

    def __len__(self):
        return len(self.x)

    def auswahl(self, idx):
        """Nur die Kanten idx (aufsteigende Liste von Indizes); ohne v."""
        ix = np.array(idx, dtype=np.uint16)
        k = Kanten(nimm(self.x, ix), nimm(self.y, ix), nimm(self.seite, ix), None,
                   sum(1 for i in idx if i < self.n_links))
        if self.verb is not None:
            k.verb, k.rx, k.ry, k.hat_r = nimm(self.verb, ix), nimm(self.rx, ix), nimm(self.ry, ix), nimm(self.hat_r, ix)
        return k

    def liste(self):
        """Wie frueher als Liste von Tupeln: (x, y, seite) bzw. nach zusammenhang (x, y, seite, verbunden, richtung)."""
        n = len(self)
        xs, ys, ss = self.x.tolist(), self.y.tolist(), self.seite.tolist()
        if self.verb is None:
            return [(xs[i], ys[i], -1 if ss[i] < 0 else 1) for i in range(n)]
        vb, rx, ry, hr = self.verb.tolist(), self.rx.tolist(), self.ry.tolist(), self.hat_r.tolist()
        return [(xs[i], ys[i], -1 if ss[i] < 0 else 1, vb[i] > 0.5, (rx[i], ry[i]) if hr[i] > 0.5 else None)
                for i in range(n)]

try:
    from boden import boden  # noqa: F401  (fuer Aufrufer)
except ImportError:
    boden = None

HALB = 255.0                 # halbe Spurbreite zwischen den Innenkanten, mm
KNOTEN_MM = 250.0            # Abstand der Kruemmungs-Stuetzstellen entlang der Spur
N_KNOTEN = 8                 # Kruemmung bei s = 0, 250, ..., 1750 mm
N = 2 + N_KNOTEN + 1          # d, th, Kruemmungen, Tempo-Faktor
I_TEMPO = N - 1
SCHRITT = 50.0               # Abtastung der Kurve entlang der Spur, mm (Sehnenfehler in R 475: 0,7 mm)
M = 40                       # Abschnitte: Kurve bis 2000 mm
KANTEN_MAX = 30              # hoechstens so viele Kanten pro Bild verrechnen (gleichmaessig ausgewaehlt): mehr bringt
                             # wegen N_EFF kaum Information, kostet auf der Kamera aber Rechenzeit (18.12.: 30 statt 60
                             # gibt in Simulation und Aufnahmen dasselbe Ergebnis, Messen 12 % schneller)
SKALA = [100.0, 0.1] + [0.001] * N_KNOTEN + [0.1]    # interne Einheiten: 100 mm, 0,1 rad, 1/m, 10 %

# Anfangsunsicherheit (1 Sigma)
SIGMA_D0 = 150.0
SIGMA_TH0 = 0.35
SIGMA_KAP0 = 1.0 / 400.0
SIGMA_TEMPO0 = 0.3           # angenommenes Tempo bis ca. 30 % daneben
TEMPO_RAUSCHEN = 0.01        # so viel darf sich der Tempo-Faktor pro Bild aendern (Akku, Kurven)
TEMPO_GRENZEN = (0.5, 1.8)
# Unsicherheit, die pro Bild dazukommt
ODO_QUER = 0.03              # seitlicher Fehler je mm Weg
ODO_DREH = 0.05              # Fehler des gemessenen Drehwinkels (Anteil)
DREH_RAUSCHEN = 0.002        # rad pro Bild (Gyro-Rauschen, Spiel)
KAP_RAUSCHEN = 0.5 / 1000.0  # Modellfehler der Kruemmung, je Knotenabstand Fahrt: Die Strecke springt von gerade auf
                             # Kurve, das kann die lineare Kruemmung zwischen zwei Stuetzstellen nur ungefaehr
OHNE_BEWEGUNG_D = 6.0        # ohne Bewegungsangabe: seitlich mm pro Bild
OHNE_BEWEGUNG_TH = 0.03      # ohne Bewegungsangabe: rad pro Bild
# Messung
GATE = 3.0                   # Ausreisser ab 3 Sigma (Innovation gegen Modell + Messung) ...
R_MAX = 150.0                # ... oder ab 150 mm (sonst ist unklar, ob die Kante links oder rechts liegt)
RICHTUNG_GRAD = 30.0         # Die Linie einer Kante (aus den Nachbarkanten) laeuft hoechstens so viel Grad neben der
                             # Richtung der Spur. Sonst: Rand der Kreuzung, Seitenarm, andere Seite des Ovals.
                             # Kanten ohne Verbindung zum Auto (hinter Luecke, Sprung oder Knick) brauchen diese
                             # Richtung, bei verbundenen genuegt es, wenn sie nicht dagegen spricht ...
GETRENNT_SIGMA = 100.0       # ... und das Modell dort nicht voellig unsicher ist (Vorhersage auf 100 mm; R_MAX
                             # begrenzt die Abweichung ohnehin). 60 mm reichte nicht mehr, seit die Kamera-Geometrie
                             # gemessen ist (15.12.): Die Kanten hinter einer Kreuzung liegen weiter voraus, dort ist
                             # die Vorhersage naturgemaess unsicherer -> das Modell wurde in der Kreuzung blind.
KAP_UNBESTAETIGT = 2.0 / 1000.0  # Hinter den zuletzt angenommenen Kanten ist die Spur nur hochgerechnet: So stark
                             # kann sie dort unerwartet biegen (1/mm, ca. eine Kurve R 47,5 cm). Daraus ein seitlicher
                             # Spielraum 0,5 * k * s^2 fuer die Ausreisser-Pruefung und die Suchfenster.
KAP_MAX = 1.0 / 280.0        # engste Kurve: R 47,5 cm, die "Welle" im Regelwerk (+-4,5 cm, 75 cm lang) hat R 32 cm
KAP_VORWISSEN = 3.0 / 1000.0 # schwaches Vorwissen "eher gerade" (1 Sigma, 1/mm) fuer jede Stuetzstelle: wo das Bild
                             # nichts sagt (weit voraus, hinter dem Bildrand), wird die Spur gerade statt zur Spirale
NEU_ANTEIL = 0.5             # neue Stuetzstelle am fernen Ende: halbe Kruemmung der letzten (unbekannt, eher gerader)
KAP_GLATT = 3.0 / 1000.0     # Vorwissen "kein Ueberschwingen": 2. Differenz der Kruemmung (1 Sigma, 1/mm). Ein Sprung
                             # gerade -> Kurve (2,1 1/m) bleibt moeglich, ein Hin und Her (-2, +1, 0) wird teuer.
HUBER = 1.5                  # ab 1,5 Sigma zaehlt eine Kante weniger
ITER = 2                     # Kalman-Update zweimal (Kurve ist nicht linear)
ABLEITUNG_EINMAL = True      # 2. Iteration mit den Ableitungen der 1. (nur die Lage der Kurve neu): spart auf der
                             # Kamera die teuerste Rechnung (laufende Summen ueber die Kurve), Ergebnis fast gleich
LOT_EINMAL = True            # Fusspunkte der Kanten nur in der ersten Iteration suchen (Rechenzeit auf der Kamera);
                             # die zweite rechnet an denselben Stellen der neuen Kurve (Abstand dort fast gleich)
ITER2_AB_MM = 20.0           # 2. Iteration nur, wenn die 1. die Kurve an einer angenommenen Kante um mindestens so viel
                             # verschoben hat (mm) oder danach andere Kanten als Ausreisser gelten wuerden. Sonst aendert
                             # sie fast nichts (die Kurve ist bei kleinen Schritten fast linear) und kostet auf der
                             # Kamera ca. 5 ms. 0 = immer zwei Iterationen.
AUSGABE_LINEAR = True        # ohne 2. Iteration: Ausgabekurve aus der Kurve der 1. und ihren Ableitungen (spart eine
                             # Abtastung der Kurve pro Bild)
ITER_START = 6
START_KANTEN = 12            # so viele Kanten braucht ein neues Modell
START_RMS = 25.0             # ... und so gut muessen sie passen (mm)
MIN_KANTEN = 8               # weniger angenommene Kanten = blind
BLIND_MAX_MM = 450.0         # so weit nur nach Vorhersage fahren, dann ungueltig
BLIND_MAX_BILDER = 36        # ohne Bewegungsangabe: so viele Bilder
BLIND_VERGESSEN_MM = 2000.0  # so lange blind: Modell verwerfen
SCHLECHT_ANTEIL = 0.35       # weniger Kanten angenommen als dieser Anteil ...
SCHLECHT_MIN = 20            # ... (bei mindestens so vielen Kanten) ...
SCHLECHT_BILDER = 10         # ... so viele Bilder hintereinander: Modell neu aufsetzen
SIGMA_D_GUELTIG = 60.0       # Ausgabe nur, wenn die seitliche Lage so genau bekannt ist (mm)
D_MAX = 300.0                # Hinterachse hoechstens so weit neben der Spurmitte (mm; Rand der Spur: HALB). Sagt das
                             # Modell mehr, passt es nicht (18.12., Matte: Modell folgte der falschen Linie, Lage lief
                             # bis 780 mm weg und blieb gueltig): neu aufsetzen, ungueltig. Faehrt das Auto wirklich so weit
                             # neben der Spur, soll es ohnehin anhalten.


def sigma_messung(y):
    """Messfehler einer Kante (1 Sigma, mm) im Abstand y: Pixelgroesse und Kalibrierung, waechst mit y."""
    return 3.0 + 0.008 * y + 0.00002 * y * y


def sigma_system(y):
    """Fehler, der fuer alle Kanten eines Bilds aehnlich ist und sich nicht herausmittelt (Kalibrierung,
    Geometrie-Tabelle, Kamera-Mast schwankt, Spur nicht ganz so wie das Modell): fuer die Ausreisser-Pruefung."""
    return 8.0 + 0.015 * y


def spielraum(s_hinter):
    """Seitlicher Spielraum (mm) einer Vorhersage s_hinter mm hinter den zuletzt bestaetigten Kanten."""
    return 0.5 * KAP_UNBESTAETIGT * s_hinter * s_hinter if s_hinter > 0.0 else 0.0


N_EFF = 30                   # so viel Information wie hoechstens 30 unabhaengige Kanten pro Bild (die Fehler
                             # benachbarter Kanten haengen zusammen; sonst wird das Modell zu selbstsicher)


def _hut(s):
    """Gewichte der Knoten an der Stelle s (lineare Interpolation, ausserhalb konstant)."""
    w = [0.0] * N_KNOTEN
    if s <= 0.0:
        w[0] = 1.0
        return w
    t = s / KNOTEN_MM
    k = int(t)
    if k >= N_KNOTEN - 1:
        w[N_KNOTEN - 1] = 1.0
        return w
    f = t - k
    w[k] = 1.0 - f
    w[k + 1] = f
    return w


_phi_merk = [None, None, None, None, None]     # u, Integrale Mitte, Ende, Anzahl Knoten != 0 (Mitte, Ende)


def _phi_tabelle(u):
    """Integrale der Hutfunktionen von 0 bis zur Mitte und zum Ende jedes Abschnitts. Sie haengen nur von u ab,
    nicht vom Zustand; pro Bild wird die Kurve mehrmals mit demselben u abgetastet, also nur einmal rechnen.
    Dazu je Abschnitt, bis zu welchem Knoten die Integrale nicht 0 sind (dahinter traegt die Kruemmung nichts bei)."""
    m = _phi_merk
    if m[0] is not None and m[0] == u:
        return m[1], m[2], m[3], m[4]
    h = SCHRITT
    phi = [0.0] * N_KNOTEN
    w_alt = _hut(u)
    tm, tn, km, kn = [], [], [], []
    for i in range(M):
        s0 = i * h + u
        w_m = _hut(s0 + 0.5 * h)
        w_n = _hut(s0 + h)
        phi_m = [0.0] * N_KNOTEN
        for k in range(N_KNOTEN):
            phi_m[k] = phi[k] + 0.25 * h * (w_alt[k] + w_m[k])
        for k in range(N_KNOTEN):
            phi[k] += 0.5 * h * (w_alt[k] + w_n[k])
        w_alt = w_n
        tm.append(phi_m)
        tn.append(phi[:])
        k = N_KNOTEN
        while k > 0 and phi_m[k - 1] == 0.0:
            k -= 1
        km.append(k)
        k = N_KNOTEN
        while k > 0 and phi[k - 1] == 0.0:
            k -= 1
        kn.append(k)
    m[0], m[1], m[2], m[3], m[4] = u, tm, tn, km, kn
    return tm, tn, km, kn


def abtasten(q, u=0.0, ableitung=True):
    """Kurve fuer den Zustand q (Stuetzstellen um u verschoben) alle SCHRITT mm: Listen x, y, th und
    (falls gewuenscht) dx/dq, dy/dq."""
    d, th = q[0], q[1]
    kap = q[2:2 + N_KNOTEN]
    h = SCHRITT
    c, s = math.cos(th), math.sin(th)
    x, y = -d * c, d * s
    xs, ys, ths = [x], [y], [th]
    dxs = dys = None
    if ableitung:
        dx = [0.0] * N
        dy = [0.0] * N
        dx[0], dy[0] = -c, s                 # dP(0)/dd = -N(0)
        dx[1], dy[1] = d * s, d * c          # dP(0)/dth = d * T(0)
        # Gespeichert wird je Punkt nur der Anfang bis zur letzten Stelle != 0 (Rechenzeit auf der Kamera):
        # Kruemmungen weiter vorn und der Tempo-Faktor wirken dort noch nicht (Rest = 0).
        dxs, dys = [dx[:2]], [dy[:2]]
    tm, tn, km, kn = _phi_tabelle(u)         # Integral der Hutfunktionen von 0 bis s (Mitte / Ende des Abschnitts)
    sin, cos = math.sin, math.cos
    for i in range(M):
        phi_m = tm[i]
        t_m = th
        kmi = km[i]
        for k in range(kmi):
            t_m += kap[k] * phi_m[k]
        sm, cm = sin(t_m), cos(t_m)
        x += h * sm
        y += h * cm
        if ableitung:
            # dP/dq += h * N(th_m) * dth_m/dq, mit N = (cos, -sin), dth/dth0 = 1, dth/dkap_k = phi_k
            hc = h * cm
            hs = h * sm
            dx[1] += hc
            dy[1] -= hs
            for k in range(kmi):
                p = phi_m[k]
                if p != 0.0:
                    dx[2 + k] += hc * p
                    dy[2 + k] -= hs * p
            dxs.append(dx[:2 + kmi])          # km waechst mit s: dahinter ist alles 0
            dys.append(dy[:2 + kmi])
        phi_n = tn[i]
        t_n = th
        for k in range(kn[i]):
            t_n += kap[k] * phi_n[k]
        xs.append(x)
        ys.append(y)
        ths.append(t_n)
    return xs, ys, ths, dxs, dys


def lot(kurve, px, py, i0=None):
    """Lot vom Punkt auf die abgetastete Kurve: (i, f, quer, best) mit s = (i + f) * SCHRITT,
    quer = Abstand mit Vorzeichen (+ = rechts der Kurve). None, wenn das Lot vor dem Anfang oder hinter dem Ende
    der Kurve liegt."""
    l = _lot_nh(kurve, px, py, i0)
    return None if l is None else l[:4]


def _lot_nh(kurve, px, py, i0=None, best=None):
    """Wie lot(), dazu die Normale (nx, ny) an der Stelle: (i, f, quer, best, nx, ny). Die Normale braucht auch
    die Jacobi-Zeile; so wird sie nur einmal gerechnet (Rechenzeit auf der Kamera).
    best: naechster Kurvenpunkt, schon gesucht (z. B. mit ulab), sonst sucht _lot_nh selbst."""
    xs, ys = kurve[0], kurve[1]
    if best is not None:
        i0 = -1
    else:
        best, bd = 0, 1e30
    if i0 is not None and i0 >= 0:
        # erst in der Naehe der letzten Kante suchen (Kanten kommen Zeile fuer Zeile, die Stelle wandert langsam)
        i_lo = i0 - 4 if i0 > 4 else 0
        i_hi = i0 + 5 if i0 + 5 < M + 1 else M + 1
        for i in range(i_lo, i_hi):
            dx, dy = px - xs[i], py - ys[i]
            dd = dx * dx + dy * dy
            if dd < bd:
                bd, best = dd, i
        if (best == i_lo or best == (i0 + 4 if i0 + 4 < M else M)) and 0 < best < M:
            i0 = None                               # Rand des Fensters: doch ueberall suchen
    if i0 is None:
        bd = 1e30
        for i in range(M + 1):
            dx, dy = px - xs[i], py - ys[i]
            dd = dx * dx + dy * dy
            if dd < bd:
                bd, best = dd, i
    # die zwei Abschnitte am naechsten Punkt; bei Gleichstand gewinnt der vordere (wie sort() der Tupel)
    k_dd = k_i = k_f = None
    for i in (best - 1, best):
        if 0 <= i < M:
            ax, ay = xs[i], ys[i]
            ux, uy = xs[i + 1] - ax, ys[i + 1] - ay
            ll = ux * ux + uy * uy
            f = ((px - ax) * ux + (py - ay) * uy) / ll
            fc = 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)
            qx, qy = ax + fc * ux - px, ay + fc * uy - py
            dd = qx * qx + qy * qy
            if k_i is None or dd < k_dd or (dd == k_dd and f < k_f and i == k_i):
                k_dd, k_i, k_f = dd, i, f
    if k_i is None:
        return None
    i, f = k_i, k_f
    if (i == 0 and f < -0.2) or (i == M - 1 and f > 1.0):
        return None                                 # (knapp vor dem Anfang zaehlt noch als Anfang)
    f = 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)
    ths = kurve[2]
    t = ths[i] + f * (ths[i + 1] - ths[i])
    nx, ny = math.cos(t), -math.sin(t)
    qx = xs[i] + f * (xs[i + 1] - xs[i])
    qy = ys[i] + f * (ys[i + 1] - ys[i])
    return i, f, (px - qx) * nx + (py - qy) * ny, best, nx, ny


def _jacobi(kurve, i, f):
    """d(quer)/dq an der Stelle (i, f), in internen Einheiten: -N . dP/dq * SKALA."""
    ths, dxs, dys = kurve[2], kurve[3], kurve[4]
    t = ths[i] + f * (ths[i + 1] - ths[i])
    nx, ny = math.cos(t), -math.sin(t)
    a, b = dxs[i], dys[i]
    a2, b2 = dxs[i + 1], dys[i + 1]
    g = 1.0 - f
    return [-(nx * (g * a[k] + f * a2[k]) + ny * (g * b[k] + f * b2[k])) * SKALA[k] for k in range(N)]


def _jacobi_m(kurve, i, f, nx, ny):
    """Wie _jacobi, aber nur die Eintraege, die != 0 sein koennen (d, th, Kruemmungen bis zur Kante; dahinter und
    der Tempo-Faktor sind 0), und mit der Normale (nx, ny) aus _lot_nh. Gleiche Rechnung, gleiches Ergebnis."""
    dxs, dys = kurve[3], kurve[4]
    a, b = dxs[i], dys[i]
    a2, b2 = dxs[i + 1], dys[i + 1]
    g = 1.0 - f
    la = len(a)
    m = len(a2)
    H = [0.0] * m
    for k in range(m):
        if k < la:
            H[k] = -(nx * (g * a[k] + f * a2[k]) + ny * (g * b[k] + f * b2[k])) * SKALA[k]
        else:
            H[k] = -(nx * (g * 0.0 + f * a2[k]) + ny * (g * 0.0 + f * b2[k])) * SKALA[k]
    return H


def _quad_m(H, P):
    """H P H^T fuer eine Zeile H aus _jacobi_m (die fehlenden Eintraege sind 0)."""
    m = len(H)
    s = 0.0
    for i in range(m):
        Pi = P[i]
        t = 0.0
        for j in range(m):
            t += Pi[j] * H[j]
        s += H[i] * t
    return s


def _passt_richtung(kurve, i, f, richtung, cos_max):
    """Laeuft die Linie (Einheitsvektor) ungefaehr in Richtung der Spur an der Stelle (i, f)? (Vorzeichen egal)"""
    if richtung is None:
        return False
    ths = kurve[2]
    t = ths[i] + f * (ths[i + 1] - ths[i])
    return abs(richtung[0] * math.sin(t) + richtung[1] * math.cos(t)) >= cos_max


def _inverse(A):
    """Inverse einer symmetrischen, positiv definiten Matrix (Cholesky)."""
    n = len(A)
    L = [[0.0] * n for _ in range(n)]
    sqrt = math.sqrt
    for i in range(n):
        Li = L[i]
        Ai = A[i]
        for j in range(i + 1):
            s = Ai[j]
            Lj = L[j]
            for k in range(j):
                s -= Li[k] * Lj[k]
            if i == j:
                Li[i] = sqrt(s if s > 1e-12 else 1e-12)
            else:
                Li[j] = s / Lj[j]
    R = [[0.0] * n for _ in range(n)]          # Inverse von L
    for i in range(n):
        Li = L[i]
        Ri = R[i]
        d = Li[i]
        Ri[i] = 1.0 / d
        for j in range(i):
            s = 0.0
            for k in range(j, i):
                s -= Li[k] * R[k][j]
            Ri[j] = s / d
    inv = [[0.0] * n for _ in range(n)]
    for i in range(n):
        inv_i = inv[i]
        for j in range(i + 1):
            s = 0.0
            for k in range(i, n):
                Rk = R[k]
                s += Rk[i] * Rk[j]
            inv_i[j] = s
            inv[j][i] = s
    return inv


def _nicht_null(H):
    """Indizes der Eintraege != 0 (H ist duenn: Kruemmung hinter der Kante und Tempo wirken nicht)."""
    return [k for k in range(N) if H[k] != 0.0]


def _quad(H, P, nz=None):
    """H P H^T (nur ueber die Eintraege != 0, gleiche Reihenfolge, also dasselbe Ergebnis)"""
    if nz is None:
        nz = _nicht_null(H)
    s = 0.0
    for i in nz:
        Pi = P[i]
        t = 0.0
        for j in nz:
            t += Pi[j] * H[j]
        s += H[i] * t
    return s


# ---------------------------------------------------------------------------------------------- numpy / ulab
COS_RICHTUNG = math.cos(RICHTUNG_GRAD * GRAD)
_np_fest = {}                    # einmal angelegte Arrays (untere Dreiecksmatrix, SKALA)
_np_tab = [None, None, None]     # u, Integrale der Hutfunktionen (Mitte, Ende) als Arrays


def _lt():
    """(M + 1) x M: Zeile i hat Einsen in den Spalten < i. LT . v = laufende Summe von v (cumsum fehlt in ulab)."""
    m = _np_fest.get("lt")
    if m is None:
        m = np.array([[1.0 if j < i else 0.0 for j in range(M)] for i in range(M + 1)])
        _np_fest["lt"] = m
    return m


BLOCK = 8                        # laufende Summen in Bloecken dieser Laenge (M muss ein Vielfaches sein)


def _laufende_summe(Z):
    """(M + 1) x K: Zeile i = Summe der Zeilen 0 ... i-1 von Z (M x K), erste Zeile 0. Wie np.dot(_lt(), Z), aber in
    Bloecken: ulab rechnet bei dot jede Null der Dreiecksmatrix mit (auf der Kamera teuer)."""
    if M % BLOCK:
        return np.dot(_lt(), Z)
    L = _np_fest.get("lt_block")
    if L is None:
        L = np.array([[1.0 if j <= i else 0.0 for j in range(BLOCK)] for i in range(BLOCK)])
        _np_fest["lt_block"] = L
    teile = [np.zeros((1, Z.shape[1]))]
    o = None
    for b in range(0, M, BLOCK):
        C = np.dot(L, Z[b:b + BLOCK])
        if o is not None:
            C = C + o
        teile.append(C)
        o = C[BLOCK - 1:BLOCK]
    return np.concatenate(tuple(teile))


def _skala_np():
    m = _np_fest.get("skala")
    if m is None:
        m = np.array(SKALA).reshape((1, N))
        _np_fest["skala"] = m
    return m


def _hut_np(S):
    """_hut() fuer ein Array von Stellen S: Gewichte (len(S) x N_KNOTEN), lineare Interpolation, aussen konstant."""
    t = (S / KNOTEN_MM).reshape((len(S), 1))
    W = np.maximum(1.0 - abs(t - _knoten_np()), 0.0)
    W[:, 0] = np.where(S <= 0.0, 1.0, W[:, 0])
    W[:, N_KNOTEN - 1] = np.where(S >= (N_KNOTEN - 1) * KNOTEN_MM, 1.0, W[:, N_KNOTEN - 1])
    return W


def _knoten_np():
    m = _np_fest.get("knoten")
    if m is None:
        m = np.array([float(k) for k in range(N_KNOTEN)]).reshape((1, N_KNOTEN))
        _np_fest["knoten"] = m
    return m


def _tabellen_np(u):
    """Wie _phi_tabelle(u) (gleiche Trapez-Integration), als Arrays M x N_KNOTEN: Integrale bis zur Mitte (TM)
    und zum Ende (TN) jedes Abschnitts."""
    if _np_tab[0] is not None and _np_tab[0] == u:
        return _np_tab[1], _np_tab[2]
    h = SCHRITT
    s_n = _np_fest.get("s_n")
    if s_n is None:
        s_n = _np_fest["s_n"] = np.array([i * h for i in range(M + 1)])
        _np_fest["s_m"] = np.array([(i + 0.5) * h for i in range(M)])
    W_n = _hut_np(s_n + u)                                                  # Abschnittsgrenzen
    W_m = _hut_np(_np_fest["s_m"] + u)                                      # Mitten
    W0 = W_n[:M]
    CUM = _laufende_summe((W0 + W_n[1:]) * (0.5 * h))                       # Integral bis zur Grenze i
    TN = CUM[1:]
    TM = CUM[:M] + (W0 + W_m) * (0.25 * h)
    _np_tab[0], _np_tab[1], _np_tab[2] = u, TM, TN
    return TM, TN


def abtasten_np(q, u=0.0, ableitung=True):
    """Wie abtasten(), aber mit numpy/ulab: (xs, ys, ths, DX, DY) als Arrays, xs/ys/ths mit M + 1 Punkten,
    DX/DY (M + 1) x N (d(x, y)/dq an jedem Punkt; None ohne ableitung)."""
    d, th = q[0], q[1]
    h = SCHRITT
    TM, TN = _tabellen_np(u)
    kap = np.array(q[2:2 + N_KNOTEN])
    th_m = np.dot(TM, kap) + th              # Richtung in der Mitte jedes Abschnitts
    th_n = np.dot(TN, kap) + th              # ... am Ende
    hs = np.sin(th_m) * h
    hc = np.cos(th_m) * h
    c, s = math.cos(th), math.sin(th)
    ths = np.concatenate((np.array([th]), th_n))
    # laufende Summen (erster Punkt 0) aller Spalten auf einmal: h sin, h cos und dazu fuer die Ableitungen
    # h cos * phi_k, h sin * phi_k
    Z = np.zeros((M, 2 + 2 * N_KNOTEN if ableitung else 2))
    Z[:, 0] = hs
    Z[:, 1] = hc
    if ableitung:
        Z[:, 2:2 + N_KNOTEN] = TM * hc.reshape((M, 1))
        Z[:, 2 + N_KNOTEN:] = TM * hs.reshape((M, 1))
    C = _laufende_summe(Z)
    sx = C[:, 0]
    sy = C[:, 1]
    xs = sx + (-d * c)
    ys = sy + d * s
    if not ableitung:
        return xs, ys, ths, None, None
    DX = np.zeros((M + 1, N))
    DY = np.zeros((M + 1, N))
    DX[:, 0] = -c                            # dP/dd = -N(0)
    DY[:, 0] = s
    DX[:, 1] = sy + d * s                    # dP/dth: d * T(0) + Summe h * N(th_m)
    DY[:, 1] = d * c - sx
    DX[:, 2:2 + N_KNOTEN] = C[:, 2:2 + N_KNOTEN]          # dP/dkap_k: Summe h * N(th_m) * phi_k
    DY[:, 2:2 + N_KNOTEN] = -C[:, 2 + N_KNOTEN:]
    return xs, ys, ths, DX, DY


# Naechster Kurvenpunkt je Kante, in ganzen mm (Viper): ulab braucht dafuer eine Matrix Kanten x Kurvenpunkte.
# Lage + 32768 (nie negativ), auf +-10000 mm begrenzt: Abstandsquadrate bleiben unter 2^31.
_NAECHSTER_SRC = """
@micropython.viper
def naechster(ex, ey, n: int, kx, ky, m: int, aus):
    EX = ptr16(ex)
    EY = ptr16(ey)
    KX = ptr16(kx)
    KY = ptr16(ky)
    O = ptr16(aus)
    e = 0
    while e < n:
        x = int(EX[e])
        y = int(EY[e])
        best = 0
        dx = int(KX[0]) - x
        dy = int(KY[0]) - y
        bd = dx * dx + dy * dy
        i = 1
        while i < m:
            dx = int(KX[i]) - x
            dy = int(KY[i]) - y
            d = dx * dx + dy * dy
            if d < bd:
                bd = d
                best = i
            i += 1
        O[e] = best
        e += 1
"""
_naechster_f = [None]    # (Funktion, Viper ja/nein), beim Laden bestimmt (_naechster_pruefen)


def _mm16(a):
    """Lage in ganzen mm + 32768 als uint16 (fuer _naechster)."""
    return np.array(np.floor(np.clip(a, -10000.0, 10000.0) + 32768.5), dtype=np.uint16)


def _naechster_pruefen():
    if np is None:
        _naechster_f[0] = (None, False)
        return
    z = Zufall(7)
    ex = [32768 + z(4000) - 2000 for _ in range(30)]
    ey = [32768 + z(3000) for _ in range(30)]
    kx, ky = [32768], [32768 + 100]
    for _ in range(M):
        kx.append(kx[-1] + z(60) - 30)
        ky.append(ky[-1] + 50 - z(20))

    def probe(f, viper):
        if viper:
            a = np.zeros(30, dtype=np.int16)
            f(np.array(ex, dtype=np.uint16), np.array(ey, dtype=np.uint16), 30, np.array(kx, dtype=np.uint16),
              np.array(ky, dtype=np.uint16), M + 1, a)
            return a.tolist()
        a = [0] * 30
        f(ex, ey, 30, kx, ky, M + 1, a)
        return a
    f, viper = viper_waehlen(_NAECHSTER_SRC, "naechster", probe)
    _naechster_f[0] = (f, True) if viper else (None, False)


def _naechster(xs, ys, EXu, EYu, EXc, EYc):
    """Index (int16) des naechsten Kurvenpunkts je Kante. Viper oder numpy (am PC) rechnen in ganzen mm, gleich."""
    E = len(EXu)
    KX = _mm16(xs)
    KY = _mm16(ys)
    if _naechster_f[0] is None:
        _naechster_pruefen()
    f, viper = _naechster_f[0]
    if viper and EXu.itemsize == 2 and KX.itemsize == 2:
        aus = np.zeros(E, dtype=np.int16)
        spur("Viper naechster ...")
        f(EXu, EYu, E, KX, KY, M + 1, aus)
        spur("Viper naechster ok")
        return aus
    i64 = getattr(np, "int64", None)
    if i64 is not None:                     # numpy am PC: dieselbe Rechnung in ganzen Zahlen
        dx = KX.astype(i64).reshape((1, M + 1)) - EXu.astype(i64).reshape((E, 1))
        dy = KY.astype(i64).reshape((1, M + 1)) - EYu.astype(i64).reshape((E, 1))
        return np.argmin(dx * dx + dy * dy, axis=1)
    dxm = EXc - xs.reshape((1, M + 1))      # ulab ohne Viper: in Gleitkomma
    dym = EYc - ys.reshape((1, M + 1))
    return np.argmin(dxm * dxm + dym * dym, axis=1)


def _lot_np(xs, ys, EXc, EYc, EX2, EY2, E, EXu, EYu):
    """Lot aller Kanten auf die Kurve (wie lot()): naechster Punkt, dann der naehere der zwei Abschnitte daneben.
    -> (i, fc, fi, gueltig): Abschnitt (int), Lage 0 ... 1, Abschnitt als Kommazahl, 1.0 = Lot auf der Kurve."""
    best = _naechster(xs, ys, EXu, EYu, EXc, EYc)
    i1 = np.clip(best - 1, 0, M - 1)
    i2 = np.clip(best, 0, M - 1)
    f12, d12 = _abschnitte(xs, ys, EX2, EY2, np.concatenate((i1, i2)))     # beide Abschnitte auf einmal
    f1, f2 = f12[:E], f12[E:]
    d1, d2 = d12[:E], d12[E:]
    D1 = np.where(best >= 1, d1, 1e30)
    D2 = np.where(best <= M - 1, d2, 1e30)
    nimm1 = D1 <= D2                                    # Gleichstand: der vordere (wie lot())
    i = np.where(nimm1, i1, i2)
    f = np.where(nimm1, f1, f2)
    fi = i * 1.0
    gueltig = (np.minimum(D1, D2) < 1e29) * 1.0
    gueltig = gueltig * (1.0 - ((fi < 0.5) * 1.0) * ((f < -0.2) * 1.0))
    gueltig = gueltig * (1.0 - ((fi > M - 1.5) * 1.0) * ((f > 1.0) * 1.0))
    return i, np.clip(f, 0.0, 1.0), fi, gueltig


def _abschnitte(xs, ys, EX, EY, i):
    """Fuer jede Kante den Abschnitt i (Index-Array): Lage f entlang des Abschnitts (0 ... 1, ungeklemmt) und
    Abstandsquadrat zum geklemmten Fusspunkt."""
    ax = nimm(xs, i)
    ay = nimm(ys, i)
    ux = nimm(xs, i, 1) - ax
    uy = nimm(ys, i, 1) - ay
    f = ((EX - ax) * ux + (EY - ay) * uy) / (ux * ux + uy * uy)
    fc = np.clip(f, 0.0, 1.0)
    qx = ax + fc * ux - EX
    qy = ay + fc * uy - EY
    return f, qx * qx + qy * qy


def _inv_arr(Aa):
    """Inverse eines Arrays (symmetrisch gemacht), mit linalg oder sonst mit _inverse."""
    if _LINALG:
        Ai = np.linalg.inv(Aa)
    else:
        Ai = np.array(_inverse(Aa.tolist()))
    return (Ai + Ai.transpose()) * 0.5


def _vorwissen_np():
    """Konstanter Teil des Vorwissens als Matrix (interne Einheiten): "eher gerade" auf der Diagonale der
    Kruemmungen und "glatt" (2. Differenz). Information A += V, b += V . q/SKALA (wie _vorwissen)."""
    m = _np_fest.get("vorwissen")
    if m is None:
        V = [[0.0] * N for _ in range(N)]
        for k in range(N_KNOTEN):
            V[2 + k][2 + k] += (SKALA[2 + k] / KAP_VORWISSEN) ** 2
        w = (SKALA[2] / KAP_GLATT) ** 2
        c3 = (1.0, -2.0, 1.0)
        for k in range(1, N_KNOTEN - 1):
            idx = (1 + k, 2 + k, 3 + k)
            for a1 in range(3):
                for a2 in range(3):
                    V[idx[a1]][idx[a2]] += w * c3[a1] * c3[a2]
        m = np.array(V)
        _np_fest["vorwissen"] = m
    return m


def _inverse_np(A):
    """Inverse (Liste von Listen) mit ulab/numpy, sonst wie _inverse."""
    if _LINALG:
        Ai = np.linalg.inv(np.array(A))
        return ((Ai + Ai.transpose()) * 0.5).tolist()
    return _inverse(A)


def _vektor_pruefen():
    """Kann diese numpy/ulab-Fassung alles, was das Spurmodell braucht? Kurzer Probelauf (Kurve, Update mit ein
    paar Kanten, Randlinien-Projektion). Sonst zurueck zu reinem Python (langsam, aber es laeuft)."""
    global VEKTOR, _LINALG
    if not VEKTOR:
        return "ohne numpy/ulab (reines Python, langsam)"
    try:
        G = Spurmodell()
        kanten = [(-255.0 + 0.02 * y, y, -1) for y in range(200, 900, 50)] + \
                 [(255.0 + 0.02 * y, y, 1) for y in range(200, 900, 50)]
        G.messen(kanten)
        G.vorhersagen(20.0, 0.01)
        G.messen(kanten)
        if G.q is None or not (abs(G.q[0]) < 50.0):
            raise ValueError("Probelauf: Spur nicht gefunden (d = %s)" % (None if G.q is None else G.q[0]))
        from boden import bild_np
        bild_np(np.array([0.0, 100.0]), np.array([500.0, 800.0]))
        return "mit %s%s%s" % ("ulab " + getattr(_ulab_modul(), "__version__", "?") if _ulab_modul() else "numpy",
                                "" if _LINALG else " (ohne linalg)", " und Viper" if _sammeln[0] is not None else "")
    except Exception as e:
        VEKTOR = False
        return "numpy/ulab unvollstaendig (%r), reines Python (langsam)" % (e,)


def _ulab_modul():
    try:
        import ulab
        return ulab
    except ImportError:
        return None


class Spurmodell:
    def __init__(self):
        self.q = None                # Zustand (physikalische Einheiten) oder None = keine Spur bekannt
        self.u = 0.0                 # Abstand Stuetzstelle 0 hinter dem Fusspunkt (mm)
        self.P = None                # Kovarianz in internen Einheiten
        self.kurve = None            # Abtastung fuer q (ohne Ableitungen), fuer die Ausgabe
        self.blind_mm = 0.0
        self.blind_bilder = 0
        self.schlecht = 0
        self.angenommen = 0
        self.abgelehnt = 0
        self.rms = 0.0
        self.neustarts = 0
        self.zu_weit = 0              # wie oft neu aufgesetzt, weil das Modell das Auto neben der Spur sah (D_MAX)
        self.ausreisser = 0          # Summe der abgelehnten Kanten (Statistik)
        self.punkte_zuletzt = 0      # fuer Aufrufer wie beim Spurgedaechtnis
        self._ds = 0.0
        self.tempo_faktor = 1.0      # bleibt beim Neustart des Modells erhalten
        self.sigma_tempo = SIGMA_TEMPO0
        self.merken = False          # True: Kanten des letzten Bilds mit Entscheidung merken (zum Ansehen am PC)
        self.letzte_kanten = []
        self._kurve_merk = None      # (q, u, ableitung, kurve) der letzten Abtastung
        self._np_merk = None         # (q, u, Arrays, Listen) der letzten Abtastung mit numpy/ulab
        self.s_bestaetigt = 0.0      # bis hierhin (mm entlang der Spur ab Fusspunkt) passten zuletzt Kanten
        self.iter_gespart = 0        # so oft war die 2. Iteration nicht noetig (ITER2_AB_MM, Statistik) ...
        self.iter_bilder = 0         # ... von so vielen Bildern mit Spur

    def _kurve_np(self, q, u, ableitung=True):
        """abtasten_np() mit Merker (wie _kurve): (xs, ys, ths, DX, DY) als Arrays."""
        m = self._np_merk
        if m is not None and m[0] is q and m[1] == u and (m[2][3] is not None or not ableitung):
            return m[2]
        kv = abtasten_np(q, u, ableitung)
        self._np_merk = (q, u, kv, None)
        return kv

    def _kurve(self, q, u, ableitung):
        """abtasten() mit Merker: Pro Bild braucht es dieselbe Kurve mehrmals (Ende des Updates -> Vorhersage im
        naechsten Bild, Randlinien -> erste Iteration). q wird nie veraendert, nur ersetzt; deshalb reicht 'is'.
        Mit VEKTOR und ohne Ableitung: Listen aus der numpy-Abtastung."""
        if VEKTOR and not ableitung:
            kv = self._kurve_np(q, u, False)
            m = self._np_merk
            if m[3] is None:
                self._np_merk = (m[0], m[1], m[2], (kv[0].tolist(), kv[1].tolist(), kv[2].tolist(), None, None))
            return self._np_merk[3]
        m = self._kurve_merk
        if m is not None and m[0] is q and m[1] == u and (m[2] or not ableitung):
            return m[3]
        kurve = abtasten(q, u, ableitung)
        self._kurve_merk = (q, u, ableitung, kurve)
        return kurve

    # ------------------------------------------------------------------ 1. Vorhersage
    def vorhersagen(self, ds=None, dpsi=None, sigma_ds=None, sigma_dpsi=None, tempo_geschaetzt=False,
                    dpsi_aus_tempo=False):
        """Bewegung seit dem letzten Bild: ds mm, dpsi rad (+ = links). Ohne Angabe nur Unsicherheit dazu.
        sigma_ds / sigma_dpsi: wie ungenau die Bewegung ist (1 Sigma, mm / rad); ohne Angabe ODO_QUER/ODO_DREH.
        tempo_geschaetzt: ds kommt aus einem angenommenen Tempo; das Modell rechnet mit ds * f und schaetzt f.
        dpsi_aus_tempo: dpsi kommt ebenfalls aus dem angenommenen Tempo (Lenkwinkel * Weg), also auch * f.
        (Mit Gyro ist dpsi gemessen und haengt nicht am Tempo.)"""
        if self.q is None:
            return
        n = N
        if ds is None:
            self._ds = 0.0
            Q = [0.0] * n
            Q[0] = OHNE_BEWEGUNG_D ** 2
            Q[1] = OHNE_BEWEGUNG_TH ** 2
            for i in range(n):
                self.P[i][i] += Q[i] / (SKALA[i] * SKALA[i])
            return
        self._ds = abs(ds)
        if ds == 0.0 and dpsi == 0.0:
            # Auto steht: Spur bleibt, wo sie ist (nur etwas Unsicherheit fuer Lenkspiel und Wackeln)
            self.P[0][0] += 0.25 / (SKALA[0] * SKALA[0])
            self.P[1][1] += DREH_RAUSCHEN ** 2 / (SKALA[1] * SKALA[1])
            return
        q, u = self.q, self.u
        ds_ann, dpsi_ann = ds, dpsi
        if tempo_geschaetzt:
            ds = ds * q[I_TEMPO]
            if dpsi_aus_tempo:
                dpsi = dpsi * q[I_TEMPO]
        kurve = self._kurve(q, u, False)
        # neue Hinterachse im alten Fahrzeugsystem (Fahrt auf einem Kreisbogen), Lot auf die alte Kurve
        tx, ty = -ds * math.sin(0.5 * dpsi), ds * math.cos(0.5 * dpsi)
        best = None
        if VEKTOR:
            m = self._np_merk                  # dieselbe Kurve als Arrays: naechster Punkt mit ulab
            if m is not None and m[3] is kurve:
                dx = m[2][0] - tx
                dy = m[2][1] - ty
                best = int(np.argmin(dx * dx + dy * dy))
        l = _lot_nh(kurve, tx, ty, best=best)
        if l is None:
            self.q = None
            return
        i, f, quer = l[0], l[1], l[2]
        s_f = (i + f) * SCHRITT
        th_f = kurve[2][i] + f * (kurve[2][i + 1] - kurve[2][i])
        neu = [quer, th_f + dpsi] + q[2:]
        # F (Ableitung des neuen Zustands nach dem alten) ist die Einheitsmatrix bis auf die Zeilen 0 und 1:
        w0, wf = _hut(u), _hut(u + s_f)
        F0 = [1.0, -ds * math.cos(q[1])] + [-0.5 * ds * ds * w0[k] for k in range(N_KNOTEN)] + [0.0]
        F1 = [0.0, 1.0] + [0.5 * s_f * (w0[k] + wf[k]) for k in range(N_KNOTEN)] + [0.0]
        if tempo_geschaetzt:
            # Wirkung des Tempo-Faktors: mehr Weg -> mehr seitlicher Versatz und mehr Spur-Drehung (Kruemmung),
            # und (ohne Gyro) mehr Drehung des Autos
            kap_f = sum(wf[k] * q[2 + k] for k in range(N_KNOTEN))
            F0[I_TEMPO] = -ds_ann * math.sin(q[1])
            F1[I_TEMPO] = kap_f * ds_ann * math.cos(q[1]) + (dpsi_ann if dpsi_aus_tempo else 0.0)
        # P = F P F^T + Q, in internen Einheiten. F weicht nur in den Zeilen 0 und 1 von der Einheitsmatrix ab:
        # nur diese Zeilen von F P und diese Spalten von (F P) F^T rechnen, der Rest bleibt wie er ist.
        Fs0 = [F0[b] * SKALA[b] / SKALA[0] for b in range(n)]
        Fs1 = [F1[b] * SKALA[b] / SKALA[1] for b in range(n)]
        P = self.P
        Pa = None
        if VEKTOR:
            # F in internen Einheiten: Einheitsmatrix mit den Zeilen 0 und 1 von oben
            Fa = np.eye(n)
            Fa[0, :] = np.array(Fs0)
            Fa[1, :] = np.array(Fs1)
            Pa = np.dot(np.dot(Fa, np.array(P)), Fa.transpose())
        else:
            nz0 = [k for k in range(n) if Fs0[k] != 0.0]
            nz1 = [k for k in range(n) if Fs1[k] != 0.0]
            FP = [P[a][:] for a in range(n)]
            FP[0] = [sum(Fs0[k] * P[k][b] for k in nz0) for b in range(n)]
            FP[1] = [sum(Fs1[k] * P[k][b] for k in nz1) for b in range(n)]
            Pn = [FP[a][:] for a in range(n)]
            for a in range(n):
                FPa = FP[a]
                Pn[a][0] = sum(FPa[k] * Fs0[k] for k in nz0)
                Pn[a][1] = sum(FPa[k] * Fs1[k] for k in nz1)
        Q = [0.0] * n
        if sigma_dpsi is None:
            sigma_dpsi = ODO_DREH * abs(dpsi) + DREH_RAUSCHEN
        Q[0] = (ODO_QUER * ds) ** 2 + 0.25 + (0.5 * ds * sigma_dpsi) ** 2
        if sigma_ds is not None:
            Q[0] += (sigma_ds * math.sin(q[1])) ** 2
        Q[1] = sigma_dpsi ** 2 + DREH_RAUSCHEN ** 2
        for j in range(N_KNOTEN):
            Q[2 + j] = KAP_RAUSCHEN ** 2 * (s_f / KNOTEN_MM)
        if tempo_geschaetzt:
            Q[I_TEMPO] = TEMPO_RAUSCHEN ** 2
        if Pa is not None:
            Pa = Pa + np.diag(np.array([Q[a] / (SKALA[a] * SKALA[a]) for a in range(n)]))
            Pn = ((Pa + Pa.transpose()) * 0.5).tolist()          # symmetrisch halten
        else:
            for a in range(n):
                Pn[a][a] += Q[a] / (SKALA[a] * SKALA[a])
            for a in range(n):                        # symmetrisch halten
                for b in range(a):
                    m = 0.5 * (Pn[a][b] + Pn[b][a])
                    Pn[a][b] = m
                    Pn[b][a] = m
        self.q = neu
        self.P = Pn
        self.u = u + s_f
        self.s_bestaetigt = max(0.0, self.s_bestaetigt - s_f)
        # an Stuetzstellen vorbeigefahren: vorne weg, hinten eine neue (Kruemmung wie die letzte, unsicher)
        while self.u >= KNOTEN_MM:
            self._schieben(1)
            self.u -= KNOTEN_MM
        while self.u < 0.0:
            self._schieben(-1)
            self.u += KNOTEN_MM

    def _schieben(self, richtung):
        """Stuetzstellen um eine weiterschieben (richtung +1: vorne wegfallen lassen, hinten anhaengen)."""
        q, P, n = self.q, self.P, N
        letzte = 1 + N_KNOTEN                                # Index der letzten Stuetzstelle
        if richtung > 0:
            ordnung = [0, 1] + list(range(3, letzte + 1)) + [letzte, I_TEMPO]     # erste weg, letzte doppelt
        else:
            ordnung = [0, 1, 2] + list(range(2, letzte)) + [I_TEMPO]            # erste doppelt, letzte weg
        self.q = [q[k] for k in ordnung]
        Pn = [[P[a][b] for b in ordnung] for a in ordnung]
        k_neu = letzte if richtung > 0 else 2
        if richtung > 0:
            # unbekannte Spur: Kruemmung zur Haelfte wie die letzte Stuetzstelle (Kovarianzen entsprechend)
            for a in range(n):
                Pn[a][k_neu] *= NEU_ANTEIL
                Pn[k_neu][a] *= NEU_ANTEIL
            self.q[k_neu] *= NEU_ANTEIL
        Pn[k_neu][k_neu] += (SIGMA_KAP0 / SKALA[k_neu]) ** 2
        self.P = Pn

    # ------------------------------------------------------------------ 2. Messung
    def messen(self, kanten):
        """kanten: Liste (x, y, seite[, verbunden]) in mm. seite -1 = linke Kante, +1 = rechte (wie der Scanner sie
        fand; nur fuer den Start benutzt, danach entscheidet das Modell, zu welcher Seite eine Kante passt).
        verbunden (Standard True): die Kante haengt ohne Luecke an den Kanten vor dem Auto."""
        if self.q is not None and len(kanten) > KANTEN_MAX:
            # nur beim Nachfuehren: zum Start alle Kanten (selten, und dort zaehlt jede zusammenhaengende Kante)
            schritt = len(kanten) / float(KANTEN_MAX)
            idx = [int(i * schritt) for i in range(KANTEN_MAX)]
            kanten = kanten.auswahl(idx) if isinstance(kanten, Kanten) else [kanten[j] for j in idx]
        if self.q is None:
            self._starten(kanten)
        else:
            self.iter_bilder += 1
            self._update(kanten, ITER, scanner_seiten=False)
            gesamt = self.angenommen + self.abgelehnt
            if gesamt >= SCHLECHT_MIN and self.angenommen < SCHLECHT_ANTEIL * gesamt:
                self.schlecht += 1
            else:
                self.schlecht = 0
            if self.schlecht >= SCHLECHT_BILDER:
                self.q = None             # Modell passt dauerhaft nicht: neu aufsetzen (naechstes Bild)
                self.schlecht = 0
                self.neustarts += 1
        if self.q is not None and self.angenommen >= MIN_KANTEN:
            self.blind_mm = 0.0
            self.blind_bilder = 0
        else:
            self.blind_mm += self._ds
            self.blind_bilder += 1
            if self.q is not None and self.blind_mm > BLIND_VERGESSEN_MM:
                self.q = None
        if self.q is not None and abs(self.q[0]) > D_MAX:
            self.q = None                 # Auto weit neben der Spur: Modell passt nicht, neu aufsetzen
            self.neustarts += 1
            self.zu_weit += 1
        tz = _ticks_us()
        self.kurve = self._kurve(self.q, self.u, False) if self.q is not None else None
        _teil("Messen: Ausgabekurve", tz)
        self.punkte_zuletzt = self.angenommen

    def _starten(self, kanten):
        self.angenommen = self.abgelehnt = 0
        if len(kanten) < START_KANTEN:
            return
        if isinstance(kanten, Kanten):
            kanten = kanten.liste()
        kanten = [k for k in kanten if len(k) < 4 or k[3]]      # zum Start nur zusammenhaengende Kanten
        if len(kanten) < START_KANTEN:
            return
        # Startwert: Mitte aus den naechsten Kanten beider Seiten
        nah = sorted(kanten, key=lambda k: k[1])[:12]
        li = [k[0] for k in nah if k[2] < 0]
        re = [k[0] for k in nah if k[2] > 0]
        if li and re:
            mitte = 0.5 * (sum(li) / len(li) + sum(re) / len(re))
        elif li:
            mitte = sum(li) / len(li) + HALB
        else:
            mitte = sum(re) / len(re) - HALB
        self.q = [-mitte, 0.0] + [0.0] * N_KNOTEN + [self.tempo_faktor]
        self.u = 0.0
        sig = [SIGMA_D0, SIGMA_TH0] + [SIGMA_KAP0] * N_KNOTEN + [max(self.sigma_tempo, 0.1)]
        self.P = [[0.0] * N for _ in range(N)]
        for i in range(N):
            self.P[i][i] = (sig[i] / SKALA[i]) ** 2
        self._update(kanten, ITER_START, scanner_seiten=True)
        if self.angenommen < START_KANTEN or self.rms > START_RMS:
            self.q = None
            self.P = None
        else:
            self.neustarts += 1

    def _update(self, kanten, iterationen, scanner_seiten):
        if VEKTOR:
            self._update_np(kanten, iterationen, scanner_seiten)
        else:
            self._update_py(kanten, iterationen, scanner_seiten)

    def _update_np(self, kanten, iterationen, scanner_seiten):
        """Wie _update_py, aber alle Kanten auf einmal mit numpy/ulab (Lot, Jacobi-Zeilen, Ausreisser, Information).
        Unterschied: Das Lot sucht immer den naechsten Kurvenpunkt ueberhaupt (nicht erst nahe der letzten Kante)."""
        tz = _ticks_us()
        q0 = self.q
        P0 = self.P
        P0a = np.array(P0)
        L0a = _inv_arr(P0a)
        V = _vorwissen_np()
        q = q0[:]
        n = N
        E = len(kanten)
        A = None
        Ainv = None
        s_best_iter = 0.0
        if E:
            if isinstance(kanten, Kanten):                       # Arrays aus kantensuche / v2.zusammenhang
                EX, EY, SEITE = kanten.x, kanten.y, kanten.seite
                if kanten.verb is not None:
                    VERB, HATR, RX, RY = kanten.verb, kanten.hat_r, kanten.rx, kanten.ry
                else:
                    VERB = np.ones(E)
                    HATR = np.zeros(E)
                    RX = RY = HATR
            else:
                EX = np.array([k[0] for k in kanten])
                EY = np.array([k[1] for k in kanten])
                SEITE = np.array([float(k[2]) for k in kanten])
                VERB = np.array([1.0 if (len(k) < 4 or k[3]) else 0.0 for k in kanten])
                ri = [k[4] if len(k) > 4 else None for k in kanten]
                HATR = np.array([0.0 if r is None else 1.0 for r in ri])
                RX = np.array([0.0 if r is None else r[0] for r in ri])
                RY = np.array([0.0 if r is None else r[1] for r in ri])
            SM = 3.0 + 0.008 * EY + 0.00002 * EY * EY            # sigma_messung
            SY = 8.0 + 0.015 * EY                                 # sigma_system
            SM2 = SM * SM
            SS = SM2 + SY * SY
            EXc = EX.reshape((E, 1))
            EYc = EY.reshape((E, 1))
            EX2 = np.concatenate((EX, EX))                        # fuer beide Abschnitte auf einmal (_abschnitte)
            EY2 = np.concatenate((EY, EY))
            EXu = _mm16(EX)                                       # fuer den naechsten Kurvenpunkt (_naechster)
            EYu = _mm16(EY)
            SK = _skala_np()
        H = None
        hph = None
        letzte = None
        q0a = np.array(q0)
        SKa = _skala_np().reshape((n,))
        qa = q0a
        linear = None                 # (Kurve mit Ableitungen bei q0, Schritt): Ausgabekurve ohne neue Abtastung
        tz = _teil("Messen: Vorbereitung", tz)
        spur("Messen: %d Kanten, %d Iterationen" % (E, iterationen))
        for it in range(iterationen):
            dz = (qa - q0a) / SKa
            ok = aus = 0
            summe = 0.0
            s_best = 0.0
            Ad = bd = None
            if E:
                # 2. Iteration (ABLEITUNG_EINMAL): Kurve nur neu abtasten (ohne Ableitungen), Jacobi-Zeilen wie zuvor
                fest = it > 0 and ABLEITUNG_EINMAL and LOT_EINMAL and not scanner_seiten
                if it == 0:
                    xs, ys, ths, DX, DY = self._kurve_np(q0, self.u)
                elif fest:
                    xs, ys, ths = self._kurve_np(q, self.u, False)[0:3]
                else:
                    xs, ys, ths, DX, DY = self._kurve_np(q, self.u)
                tz = _teil("Messen: Kurve", tz)
                spur("Iteration %d: Kurve fertig; Lot ..." % it)
                neu_lot = not (it > 0 and LOT_EINMAL)
                if neu_lot:     # sonst Fusspunkte (i, f) aus der ersten Iteration: die Kurve hat sich kaum bewegt
                    i, fc, fi, gueltig = _lot_np(xs, ys, EXc, EYc, EX2, EY2, E, EXu, EYu)
                th_i = nimm(ths, i)
                t = th_i + fc * (nimm(ths, i, 1) - th_i)
                nx = np.cos(t)
                ny = -np.sin(t)
                x_i = nimm(xs, i)
                y_i = nimm(ys, i)
                qx = x_i + fc * (nimm(xs, i, 1) - x_i)
                qy = y_i + fc * (nimm(ys, i, 1) - y_i)
                quer = (EX - qx) * nx + (EY - qy) * ny
                if not fest:
                    # Jacobi-Zeilen: d(quer)/dq in internen Einheiten
                    g = (1.0 - fc).reshape((E, 1))
                    fr = fc.reshape((E, 1))
                    H = -(nx.reshape((E, 1)) * (g * nimm_zeilen(DX, i) + fr * nimm_zeilen(DX, i, 1))
                          + ny.reshape((E, 1)) * (g * nimm_zeilen(DY, i) + fr * nimm_zeilen(DY, i, 1))) * SK
                tz = _teil("Messen: Lot und Jacobi", tz)
                if scanner_seiten:
                    sgn = np.where(SEITE < 0.0, -1.0, 1.0)
                else:
                    sgn = np.where(quer > 0.0, 1.0, -1.0)
                r = quer - sgn * HALB
                if hph is None:                       # H P0 H^T aus der ersten Iteration (wie _update_py)
                    hph = np.sum(np.dot(H, P0a) * H, axis=1)
                    S = hph + SS
                    sqS = np.sqrt(S)
                    w4 = (1.0 - VERB) * np.maximum(1.0 - HATR, (hph > GETRENNT_SIGMA * GETRENNT_SIGMA) * 1.0)
                if neu_lot:                           # haengt nur an den Fusspunkten (und hph)
                    s_kante = (fi + fc) * SCHRITT
                    sp = s_kante - self.s_bestaetigt
                    spiel = np.where(sp > 0.0, sp * sp * (0.5 * KAP_UNBESTAETIGT), 0.0)
                    # Ausreisser: ueber GATE Sigma (mit Spielraum hinter den bestaetigten Kanten) oder ueber R_MAX
                    grenze12 = np.minimum((S + spiel * spiel) * (GATE * GATE), R_MAX * R_MAX)
                r2 = r * r
                if scanner_seiten and it >= 2:
                    grenze = 120.0 * 120.0 if it < iterationen - 1 else 60.0 * 60.0
                    weg = (r2 > grenze) * 1.0
                else:
                    w12 = (r2 > grenze12) * 1.0
                    w3 = HATR * ((abs(RX * (-ny) + RY * nx) < COS_RICHTUNG) * 1.0)
                    weg = np.maximum(w12, np.maximum(w3, w4))
                an = gueltig * (1.0 - weg)
                ok = int(np.sum(an) + 0.5)
                z = abs(r) / sqS
                wt = np.where(z <= HUBER, 1.0, HUBER / np.maximum(z, 1e-9)) / SM2 * an
                HwT = (H * wt.reshape((E, 1))).transpose()
                Ad = np.dot(HwT, H)
                bd = np.dot(HwT, r)
                if it == iterationen - 1:             # nur fuer die Ausgabe (letzte Iteration)
                    aus = int(np.sum(gueltig * weg) + 0.5)
                    if ok:
                        summe = float(np.sum(an * r2))
                        s_best = float(np.max(an * s_kante))
                    letzte = (gueltig, weg, sgn, r)
                tz = _teil("Messen: Pruefen und Information", tz)
            c = 1.0 if ok <= N_EFF else N_EFF / float(ok)
            # Information: Vorwissen aus dem letzten Bild + Kanten + Vorwissen zur Kruemmung (wie _update_py)
            Aa = L0a + V
            ba = np.dot(L0a, dz) + np.dot(V, qa / SKa)
            if Ad is not None:
                Aa = Aa + Ad * c
                ba = ba + bd * c
            if float(np.max(abs(qa[2:2 + N_KNOTEN]))) > KAP_MAX:
                for k in range(N_KNOTEN):            # nicht enger als KAP_MAX (selten)
                    kk = q[2 + k]
                    if abs(kk) > KAP_MAX:
                        r_ = (kk - (KAP_MAX if kk > 0 else -KAP_MAX)) / SKALA[2 + k]
                        w_ = 1.0 / (0.05 * KAP_MAX / SKALA[2 + k]) ** 2
                        Aa[2 + k, 2 + k] = Aa[2 + k, 2 + k] + w_
                        ba[2 + k] = ba[2 + k] + w_ * r_
            A = Aa
            spur("Iteration %d: Loesen ..." % it)
            Ainv = _inv_arr((Aa + Aa.transpose()) * 0.5)
            schritt = np.dot(Ainv, ba)                # Schritt in internen Einheiten (mit -1)
            qa = qa - schritt * SKa
            q = qa.tolist()
            if (it == 0 and iterationen == 2 and ok and ITER2_AB_MM > 0.0 and ABLEITUNG_EINMAL and LOT_EINMAL
                    and not scanner_seiten):
                dq = np.dot(H, schritt) * (-1.0)      # so weit hat sich die Kurve an jeder Kante verschoben (mm)
                r_neu = r + dq                        # Reste nach dem Schritt (linear)
                weg_neu = np.maximum((r_neu * r_neu > grenze12) * 1.0, np.maximum(w3, w4))
                if (float(np.max(abs(dq) * an)) < ITER2_AB_MM
                        and float(np.sum(abs(weg_neu - weg) * gueltig)) < 0.5):
                    # 2. Iteration sparen: Die Kurve hat sich kaum bewegt, und dieselben Kanten wuerden angenommen.
                    # Ausgabe wie in der letzten Iteration.
                    aus = int(np.sum(gueltig * weg) + 0.5)
                    summe = float(np.sum(an * r_neu * r_neu))
                    s_best = float(np.max(an * s_kante))
                    letzte = (gueltig, weg, sgn, r_neu)
                    self.angenommen, self.abgelehnt = ok, aus
                    s_best_iter = s_best
                    self.rms = math.sqrt(summe / ok)
                    self.iter_gespart += 1
                    linear = (xs, ys, ths, DX, DY, qa - q0a)
                    tz = _teil("Messen: Loesen", tz)
                    break
            tz = _teil("Messen: Loesen", tz)
            self.angenommen, self.abgelehnt = ok, aus
            s_best_iter = s_best
            self.rms = math.sqrt(summe / ok) if ok else 0.0
        if self.merken:
            self.letzte_kanten = []
            if letzte is not None:
                gl, wl, sl, rl = letzte[0].tolist(), letzte[1].tolist(), letzte[2].tolist(), letzte[3].tolist()
                for j, k in enumerate(kanten.liste() if isinstance(kanten, Kanten) else kanten):
                    if gl[j] < 0.5:
                        self.letzte_kanten.append((k[0], k[1], 0, 0.0))
                    elif wl[j] > 0.5:
                        self.letzte_kanten.append((k[0], k[1], 9, rl[j]))
                    else:
                        self.letzte_kanten.append((k[0], k[1], int(sl[j]), rl[j]))
        q[I_TEMPO] = min(TEMPO_GRENZEN[1], max(TEMPO_GRENZEN[0], q[I_TEMPO]))
        self.q = q
        if linear is not None and AUSGABE_LINEAR:
            # Ausgabekurve fuer das neue q aus der Kurve bei q0 und ihren Ableitungen (der Schritt war klein, siehe
            # ITER2_AB_MM: Fehler weit unter 1 mm). Die Richtung ths haengt linear an q, die ist exakt.
            xs0, ys0, ths0, DX0, DY0, d = linear
            TN = _tabellen_np(self.u)[1]
            dth = float(d[1])
            ths_n = ths0 + np.concatenate((np.array([dth]), np.dot(TN, d[2:2 + N_KNOTEN]) + dth))
            self._np_merk = (q, self.u, (xs0 + np.dot(DX0, d), ys0 + np.dot(DY0, d), ths_n, None, None), None)
        self.P = Ainv.tolist() if A is not None else P0
        if A is not None and self.angenommen >= MIN_KANTEN:
            self.s_bestaetigt = s_best_iter
        self.tempo_faktor = q[I_TEMPO]
        self.sigma_tempo = math.sqrt(self.P[I_TEMPO][I_TEMPO]) * SKALA[I_TEMPO]
        self.ausreisser += self.abgelehnt

    def _update_py(self, kanten, iterationen, scanner_seiten):
        q0 = self.q
        P0 = self.P
        L0 = _inverse(P0)
        q = q0[:]
        A = None
        n = N
        hph_merk = {}                  # H P0 H^T je Kante aus der ersten Iteration (P0 bleibt gleich, H fast)
        for it in range(iterationen):
            kurve = self._kurve(q0 if it == 0 else q, self.u, True)     # it 0: q hat die Werte von q0
            dz = [(q[k] - q0[k]) / SKALA[k] for k in range(n)]
            Ad = [[0.0] * n for _ in range(n)]          # Information aus den Kanten (wird unten gedeckelt)
            bd = [0.0] * n
            ok = aus = 0
            summe = 0.0
            s_best = 0.0
            merken = self.merken and it == iterationen - 1
            if merken:
                self.letzte_kanten = []
            cos_richtung = math.cos((RICHTUNG_GRAD) * GRAD)
            i_alt = None
            seite_alt = 0
            for j_kante, kante in enumerate(kanten):
                ex, ey, seite = kante[0], kante[1], kante[2]
                verbunden = len(kante) < 4 or kante[3]
                richtung = kante[4] if len(kante) > 4 else None
                l = _lot_nh(kurve, ex, ey, i_alt if seite == seite_alt else None)
                seite_alt = seite
                if l is None:
                    i_alt = None
                    if merken:
                        self.letzte_kanten.append((ex, ey, 0, 0.0))     # 0 = kein Lot (ausserhalb der Kurve)
                    continue
                i, f, quer, i_alt, nx, ny = l
                if scanner_seiten:
                    sgn = -1.0 if seite < 0 else 1.0
                else:
                    sgn = 1.0 if quer > 0.0 else -1.0
                r = quer - sgn * HALB
                H = _jacobi_m(kurve, i, f, nx, ny)    # nur die Eintraege, die != 0 sein koennen
                nz = range(len(H))
                sm = sigma_messung(ey)
                sy = sigma_system(ey)
                hph = hph_merk.get(j_kante)
                if hph is None:
                    hph = _quad_m(H, P0)
                    hph_merk[j_kante] = hph
                S = hph + sm * sm + sy * sy
                s_kante = (i + f) * SCHRITT
                S_pruef = S + spielraum(s_kante - self.s_bestaetigt) ** 2
                if scanner_seiten and it >= 2:
                    grenze = 120.0 * 120.0 if it < iterationen - 1 else 60.0 * 60.0
                    if r * r > grenze:
                        aus += 1
                        if merken:
                            self.letzte_kanten.append((ex, ey, 9, r))   # 9 = abgelehnt
                        continue
                elif (r * r > GATE * GATE * S_pruef or abs(r) > R_MAX
                      or (richtung is not None and not _passt_richtung(kurve, i, f, richtung, cos_richtung))
                      or (not verbunden and (richtung is None or hph > GETRENNT_SIGMA ** 2))):
                    aus += 1
                    if merken:
                        self.letzte_kanten.append((ex, ey, 9, r))
                    continue
                if merken:
                    self.letzte_kanten.append((ex, ey, int(sgn), r))
                z = abs(r) / math.sqrt(S)
                w = (1.0 if z <= HUBER else HUBER / z) / (sm * sm)
                for a in nz:                                # nur Eintraege != 0 (gleiches Ergebnis)
                    ha = H[a] * w
                    if ha != 0.0:
                        Aa = Ad[a]
                        for c in nz:
                            if c > a:
                                break
                            Aa[c] += ha * H[c]
                        bd[a] += ha * r
                ok += 1
                if s_kante > s_best:
                    s_best = s_kante
                summe += r * r
            c = 1.0 if ok <= N_EFF else N_EFF / float(ok)
            A = [[L0[a][k] + c * Ad[a][k] for k in range(n)] for a in range(n)]
            b = [sum(L0[a][k] * dz[k] for k in range(n)) + c * bd[a] for a in range(n)]
            # Kruemmung: schwaches Vorwissen "eher gerade" und physikalische Grenze (Scheinmessungen)
            for k in range(N_KNOTEN):
                kk = q[2 + k]
                w = (SKALA[2 + k] / KAP_VORWISSEN) ** 2
                A[2 + k][2 + k] += w
                b[2 + k] += w * kk / SKALA[2 + k]
            # ... und glatt: 2. Differenz (k-1, k, k+1) mit Gewichten (1, -2, 1)
            w = (SKALA[2] / KAP_GLATT) ** 2
            for k in range(1, N_KNOTEN - 1):
                idx = (1 + k, 2 + k, 3 + k)
                c3 = (1.0, -2.0, 1.0)
                dd = (q[idx[0]] - 2.0 * q[idx[1]] + q[idx[2]]) / SKALA[2]
                for a1 in range(3):
                    b[idx[a1]] += w * c3[a1] * dd
                    for a2 in range(3):
                        A[idx[a1]][idx[a2]] += w * c3[a1] * c3[a2]
            # ... und nicht enger als KAP_MAX (weich, an jeder Stuetzstelle; dazwischen ist die Kruemmung linear)
            for k in range(N_KNOTEN):
                kk = q[2 + k]
                if abs(kk) > KAP_MAX:
                    r = (kk - (KAP_MAX if kk > 0 else -KAP_MAX)) / SKALA[2 + k]
                    w = 1.0 / (0.05 * KAP_MAX / SKALA[2 + k]) ** 2
                    A[2 + k][2 + k] += w
                    b[2 + k] += w * r
            for a in range(n):
                for c in range(a):
                    A[c][a] = A[a][c]
            Ainv = _inverse(A)
            dzn = [-sum(Ainv[a][k] * b[k] for k in range(n)) for a in range(n)]
            q = [q[k] + dzn[k] * SKALA[k] for k in range(n)]
            self.angenommen, self.abgelehnt = ok, aus
            s_best_iter = s_best
            self.rms = math.sqrt(summe / ok) if ok else 0.0
        q[I_TEMPO] = min(TEMPO_GRENZEN[1], max(TEMPO_GRENZEN[0], q[I_TEMPO]))
        self.q = q
        self.P = Ainv if A is not None else P0        # Inverse von A aus der letzten Iteration
        if A is not None and self.angenommen >= MIN_KANTEN:
            self.s_bestaetigt = s_best_iter
        self.tempo_faktor = q[I_TEMPO]
        self.sigma_tempo = math.sqrt(self.P[I_TEMPO][I_TEMPO]) * SKALA[I_TEMPO]
        self.ausreisser += self.abgelehnt

    # ------------------------------------------------------------------ 3. Ausgabe
    def zielpunkt(self, L, faktor=1.2):
        """Punkt der Spurmitte im Abstand L (mm) von der Hinterachse: (x, y) oder None. Gesucht wird bis zur
        Bogenlaenge faktor * L; reicht die Kurve so nicht bis L (enge Kurve), der Punkt dort."""
        if self.kurve is None:
            return None
        xs, ys = self.kurve[0], self.kurve[1]
        d0 = math.sqrt(xs[0] * xs[0] + ys[0] * ys[0])        # math.hypot gibt es in MicroPython nicht
        if d0 >= L:
            return (xs[0], ys[0])
        smax = faktor * L
        for i in range(1, M + 1):
            d1 = math.sqrt(xs[i] * xs[i] + ys[i] * ys[i])
            if d1 >= L:
                f = (L - d0) / (d1 - d0)
                return (xs[i - 1] + f * (xs[i] - xs[i - 1]), ys[i - 1] + f * (ys[i] - ys[i - 1]))
            if i * SCHRITT >= smax:
                return (xs[i], ys[i])
            d0 = d1
        return (xs[M], ys[M])

    def kruemmung(self, s=0.0):
        """Kruemmung (1/mm, + = rechts) im Abstand s entlang der Spur vor dem Fusspunkt."""
        w = _hut(self.u + s)
        return sum(w[k] * self.q[2 + k] for k in range(N_KNOTEN))

    def sigma_d(self):
        return math.sqrt(self.P[0][0]) * SKALA[0] if self.P is not None else 1e9

    def gueltig(self):
        return (self.q is not None and self.sigma_d() <= SIGMA_D_GUELTIG and self.blind_mm <= BLIND_MAX_MM
                and self.blind_bilder <= BLIND_MAX_BILDER)

    def groessen(self):
        """Physikalische Groessen fuer Log und Anzeige."""
        if self.q is None:
            return None
        q = self.q
        kap = q[2:2 + N_KNOTEN]
        kmax = max(kap[:5], key=abs)
        w = _hut(self.u)
        k0 = sum(w[k] * kap[k] for k in range(N_KNOTEN))
        return {"d_mm": q[0], "th_grad": (q[1]) / GRAD, "kap0_pro_m": k0 * 1000.0,
                "radius_mm": (1.0 / kmax) if abs(kmax) > 1e-6 else 0.0,
                "sigma_d_mm": self.sigma_d(), "sigma_th_grad": (math.sqrt(self.P[1][1]) * SKALA[1]) / GRAD,
                "angenommen": self.angenommen, "abgelehnt": self.abgelehnt, "rms_mm": self.rms,
                "tempo_faktor": q[I_TEMPO], "sigma_tempo": math.sqrt(self.P[I_TEMPO][I_TEMPO]) * SKALA[I_TEMPO]}


_naechster_pruefen()
_spur_alt = SPUR[0]
SPUR[0] = 0                      # Selbsttest beim Laden ohne Schritt-Meldungen
meldung("Selbsttest Spurmodell ...")
RECHNUNG = _vektor_pruefen()     # z. B. "mit ulab 6.5.2": steht beim Start im Terminal (main_v2.py)
meldung("Selbsttest fertig")
SPUR[0] = _spur_alt
