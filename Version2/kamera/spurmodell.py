"""Spurmodell (Version 2.0, Entwurf 3): die Spurmitte als glatte Kurve mit Kruemmungsverlauf, geschaetzt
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

GRAD = 0.017453292519943295      # pi / 180 (math.radians fehlt in manchen MicroPython-Versionen)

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
KANTEN_MAX = 60              # hoechstens so viele Kanten pro Bild verrechnen (gleichmaessig ausgewaehlt): mehr bringt
                             # wegen N_EFF keine Information, kostet auf der Kamera aber Rechenzeit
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
        dxs, dys = [dx[:]], [dy[:]]
    tm, tn, km, kn = _phi_tabelle(u)         # Integral der Hutfunktionen von 0 bis s (Mitte / Ende des Abschnitts)
    for i in range(M):
        phi_m = tm[i]
        t_m = th
        for k in range(km[i]):
            t_m += kap[k] * phi_m[k]
        sm, cm = math.sin(t_m), math.cos(t_m)
        x += h * sm
        y += h * cm
        if ableitung:
            # dP/dq += h * N(th_m) * dth_m/dq, mit N = (cos, -sin), dth/dth0 = 1, dth/dkap_k = phi_k
            dx[1] += h * cm
            dy[1] -= h * sm
            for k in range(km[i]):
                p = phi_m[k]
                if p != 0.0:
                    dx[2 + k] += h * cm * p
                    dy[2 + k] -= h * sm * p
            dxs.append(dx[:])
            dys.append(dy[:])
        phi_n = tn[i]
        t_n = th
        for k in range(kn[i]):
            t_n += kap[k] * phi_n[k]
        xs.append(x)
        ys.append(y)
        ths.append(t_n)
    return xs, ys, ths, dxs, dys


def lot(kurve, px, py, i0=None):
    """Lot vom Punkt auf die abgetastete Kurve: (i, f, quer) mit s = (i + f) * SCHRITT,
    quer = Abstand mit Vorzeichen (+ = rechts der Kurve). None, wenn das Lot vor dem Anfang oder hinter dem Ende
    der Kurve liegt."""
    xs, ys = kurve[0], kurve[1]
    best, bd = 0, 1e30
    if i0 is not None:
        # erst in der Naehe der letzten Kante suchen (Kanten kommen Zeile fuer Zeile, die Stelle wandert langsam)
        for i in range(max(0, i0 - 4), min(M + 1, i0 + 5)):
            dx, dy = px - xs[i], py - ys[i]
            dd = dx * dx + dy * dy
            if dd < bd:
                bd, best = dd, i
        if best in (max(0, i0 - 4), min(M, i0 + 4)) and 0 < best < M:
            i0 = None                               # Rand des Fensters: doch ueberall suchen
    if i0 is None:
        bd = 1e30
        for i in range(M + 1):
            dx, dy = px - xs[i], py - ys[i]
            dd = dx * dx + dy * dy
            if dd < bd:
                bd, best = dd, i
    kandidaten = []
    for i in (best - 1, best):
        if 0 <= i < M:
            ax, ay = xs[i], ys[i]
            ux, uy = xs[i + 1] - ax, ys[i + 1] - ay
            ll = ux * ux + uy * uy
            f = ((px - ax) * ux + (py - ay) * uy) / ll
            fc = 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)
            qx, qy = ax + fc * ux - px, ay + fc * uy - py
            kandidaten.append((qx * qx + qy * qy, i, f))
    if not kandidaten:
        return None
    kandidaten.sort()
    _dd, i, f = kandidaten[0]
    if (i == 0 and f < -0.2) or (i == M - 1 and f > 1.0):
        return None                                 # (knapp vor dem Anfang zaehlt noch als Anfang)
    f = 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)
    ths = kurve[2]
    t = ths[i] + f * (ths[i + 1] - ths[i])
    nx, ny = math.cos(t), -math.sin(t)
    qx = xs[i] + f * (xs[i + 1] - xs[i])
    qy = ys[i] + f * (ys[i + 1] - ys[i])
    return i, f, (px - qx) * nx + (py - qy) * ny, best


def _jacobi(kurve, i, f):
    """d(quer)/dq an der Stelle (i, f), in internen Einheiten: -N . dP/dq * SKALA."""
    ths, dxs, dys = kurve[2], kurve[3], kurve[4]
    t = ths[i] + f * (ths[i + 1] - ths[i])
    nx, ny = math.cos(t), -math.sin(t)
    a, b = dxs[i], dys[i]
    a2, b2 = dxs[i + 1], dys[i + 1]
    g = 1.0 - f
    return [-(nx * (g * a[k] + f * a2[k]) + ny * (g * b[k] + f * b2[k])) * SKALA[k] for k in range(N)]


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
    for i in range(n):
        for j in range(i + 1):
            s = A[i][j]
            Li, Lj = L[i], L[j]
            for k in range(j):
                s -= Li[k] * Lj[k]
            if i == j:
                L[i][i] = math.sqrt(s if s > 1e-12 else 1e-12)
            else:
                L[i][j] = s / L[j][j]
    Li = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li[i][i] = 1.0 / L[i][i]
        for j in range(i):
            s = 0.0
            for k in range(j, i):
                s -= L[i][k] * Li[k][j]
            Li[i][j] = s / L[i][i]
    inv = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = 0.0
            for k in range(i, n):
                s += Li[k][i] * Li[k][j]
            inv[i][j] = s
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
        self.ausreisser = 0          # Summe der abgelehnten Kanten (Statistik)
        self.punkte_zuletzt = 0      # fuer Aufrufer wie beim Spurgedaechtnis
        self._ds = 0.0
        self.tempo_faktor = 1.0      # bleibt beim Neustart des Modells erhalten
        self.sigma_tempo = SIGMA_TEMPO0
        self.merken = False          # True: Kanten des letzten Bilds mit Entscheidung merken (zum Ansehen am PC)
        self.letzte_kanten = []
        self._kurve_merk = None      # (q, u, ableitung, kurve) der letzten Abtastung
        self.s_bestaetigt = 0.0      # bis hierhin (mm entlang der Spur ab Fusspunkt) passten zuletzt Kanten

    def _kurve(self, q, u, ableitung):
        """abtasten() mit Merker: Pro Bild braucht es dieselbe Kurve mehrmals (Ende des Updates -> Vorhersage im
        naechsten Bild, Randlinien -> erste Iteration). q wird nie veraendert, nur ersetzt; deshalb reicht 'is'."""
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
        l = lot(kurve, tx, ty)
        if l is None:
            self.q = None
            return
        i, f, quer = l[0], l[1], l[2]
        s_f = (i + f) * SCHRITT
        th_f = kurve[2][i] + f * (kurve[2][i + 1] - kurve[2][i])
        neu = [quer, th_f + dpsi] + q[2:]
        F = [[0.0] * n for _ in range(n)]
        for a in range(n):
            F[a][a] = 1.0
        w0, wf = _hut(u), _hut(u + s_f)
        F[0][1] = -ds * math.cos(q[1])
        for k in range(N_KNOTEN):
            F[0][2 + k] = -0.5 * ds * ds * w0[k]
            F[1][2 + k] = 0.5 * s_f * (w0[k] + wf[k])
        if tempo_geschaetzt:
            # Wirkung des Tempo-Faktors: mehr Weg -> mehr seitlicher Versatz und mehr Spur-Drehung (Kruemmung),
            # und (ohne Gyro) mehr Drehung des Autos
            kap_f = sum(wf[k] * q[2 + k] for k in range(N_KNOTEN))
            F[0][I_TEMPO] = -ds_ann * math.sin(q[1])
            F[1][I_TEMPO] = kap_f * ds_ann * math.cos(q[1]) + (dpsi_ann if dpsi_aus_tempo else 0.0)
        # P = F P F^T + Q, in internen Einheiten. F weicht nur in den Zeilen 0 und 1 von der Einheitsmatrix ab:
        # nur diese Zeilen von F P und diese Spalten von (F P) F^T rechnen, der Rest bleibt wie er ist.
        Fs0 = [F[0][b] * SKALA[b] / SKALA[0] for b in range(n)]
        Fs1 = [F[1][b] * SKALA[b] / SKALA[1] for b in range(n)]
        nz0 = [k for k in range(n) if Fs0[k] != 0.0]
        nz1 = [k for k in range(n) if Fs1[k] != 0.0]
        P = self.P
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
        for a in range(n):
            Pn[a][a] += Q[a] / (SKALA[a] * SKALA[a])
        for a in range(n):                            # symmetrisch halten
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
        if len(kanten) > KANTEN_MAX:
            schritt = len(kanten) / float(KANTEN_MAX)
            kanten = [kanten[int(i * schritt)] for i in range(KANTEN_MAX)]
        if self.q is None:
            self._starten(kanten)
        else:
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
        self.kurve = self._kurve(self.q, self.u, False) if self.q is not None else None
        self.punkte_zuletzt = self.angenommen

    def _starten(self, kanten):
        self.angenommen = self.abgelehnt = 0
        if len(kanten) < START_KANTEN:
            return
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
                l = lot(kurve, ex, ey, i_alt if seite == seite_alt else None)
                seite_alt = seite
                if l is None:
                    i_alt = None
                    if merken:
                        self.letzte_kanten.append((ex, ey, 0, 0.0))     # 0 = kein Lot (ausserhalb der Kurve)
                    continue
                i, f, quer, i_alt = l
                if scanner_seiten:
                    sgn = -1.0 if seite < 0 else 1.0
                else:
                    sgn = 1.0 if quer > 0.0 else -1.0
                r = quer - sgn * HALB
                H = _jacobi(kurve, i, f)
                nz = _nicht_null(H)
                sm = sigma_messung(ey)
                sy = sigma_system(ey)
                hph = hph_merk.get(j_kante)
                if hph is None:
                    hph = _quad(H, P0, nz)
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
