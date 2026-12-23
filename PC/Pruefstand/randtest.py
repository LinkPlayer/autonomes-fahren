"""Haelt die Kamera die Spur auch, wenn das Auto halb neben der Strecke faehrt? (23.12.2026, nach den Ausfahrten mit Gas 230)

Auf der Acht zu Hause (gerendert, mit dem eigenen Auto im Bild und Dingen auf dem Boden daneben) faehrt das Auto erst in der
Mitte, treibt dann auf den Abstand d neben die Mitte, bleibt dort und kommt zurueck. Die Kamera-Software laeuft unveraendert
mit Gedaechtnis. Fuer jedes Bild wird der mittlere Zielpunkt (39 cm voraus) mit dem echten verglichen:
    richtig      hoechstens 60 mm daneben
    falsch       weiter daneben (das Auto wuerde falsch lenken)
    ungueltig    die Kamera sagt "keine Spur"
Ab 170 mm stehen die Raeder einer Seite auf der Linie, ab ca. 340 mm waere das ganze Auto neben der Strecke. Bis etwa 250 mm
soll die Kamera die Spur halten; weiter draussen darf (und soll) sie "ungueltig" sagen.

    python PC/Pruefstand/randtest.py                      alle Abstaende, 12 Startpunkte, mit und ohne Dinge daneben
    python PC/Pruefstand/randtest.py --d 200 -200 --dinge 5
"""
import argparse
import math
import multiprocessing
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import pruefe  # noqa: E402  (stellt die Pfade ein)
import regelkreis  # noqa: E402

import einstellungen as E  # noqa: E402

TEMPO = 1400.0          # mm/s
FPS = 38.0
RICHTIG_MM = 60.0


def _bahn(d_max, s):
    """Abstand zur Mitte ueber dem Weg s (mm): 300 mm Mitte, in 900 mm hinaus, 600 mm draussen, in 900 mm zurueck. So schnell
    trieb Otto bei den Ausfahrten mit Gas 230 nach aussen."""
    if s < 300.0:
        return 0.0
    if s < 1200.0:
        return d_max * 0.5 * (1.0 - math.cos(math.pi * (s - 300.0) / 900.0))
    if s < 1800.0:
        return d_max
    if s < 2700.0:
        return d_max * 0.5 * (1.0 + math.cos(math.pi * (s - 1800.0) / 900.0))
    return 0.0


def eine(a):
    """Eine Fahrt. a = (d_max, s0, Saat der Dinge, dreh). dreh: Das Auto dreht sich so viel mal schwaecher, als das Gedaechtnis
    aus dem Servo-Puls rechnet. -> je Bild (d, Art, Fehler mm), Art 0 richtig, 1 falsch, 2 ungueltig."""
    d_max, s0, _, dreh = a
    import spur
    st, rd = regelkreis._strecke()
    rd.rng = np.random.default_rng(int(s0) + 7)
    sp = spur.Spur(gedaechtnis=True)
    schritt = TEMPO / FPS
    dt = 1000.0 / FPS
    out = []

    n = int(3000.0 / schritt)
    # Lage des Autos: Es treibt mehr, als es schaut (halber Winkel der Bahn), und in Kurven schaut es nach innen
    # (Schraeglauf, 100 mm je 1/m Kruemmung, kommt ueber ca. 150 mm Weg)
    lage = []
    schraeg = 0.0
    for i in range(n):
        s = i * schritt
        X, Y, p = st.punkt((s0 + s) % st.laenge)
        X2, Y2, p2 = st.punkt((s0 + s + 20.0) % st.laenge)
        kp = ((p2 - p + math.pi) % (2 * math.pi) - math.pi) / 20.0 * 1000.0      # Kruemmung der Spur (1/m, + = links)
        schraeg += (0.1 * kp - schraeg) * (schritt / 150.0 if i else 1.0)
        d = _bahn(d_max, s)
        dd = (_bahn(d_max, s + 5.0) - _bahn(d_max, s - 5.0)) / 10.0
        lage.append((X - d * math.sin(p), Y + d * math.cos(p), p + 0.5 * math.atan(dd) + schraeg, d))
    kappa = [0.0]                    # Drehung je Bild (1/m, + = rechts)
    for alt, neu in zip(lage[:-1], lage[1:]):
        weg = math.hypot(neu[0] - alt[0], neu[1] - alt[1])
        dp = (neu[2] - alt[2] + math.pi) % (2 * math.pi) - math.pi
        kappa.append(-dp / weg * 1000.0 if weg > 0 else 0.0)
    voraus = int(round(E.SERVO_VERZUG_MS / dt))      # so viele Bilder eher steht der Servo schon so
    for i in range(1, n):
        neu = lage[i]
        servo = int(round(pruefe._servo_fuer(kappa[min(i + voraus, n - 1)] * dreh)))
        img = regelkreis.auto_ins_bild(rd.render(pruefe.kamera_pose(neu[:3])), servo)
        e = sp.bild(bytearray(img.tobytes()), dt, servo, int(round(pruefe._gas_fuer(TEMPO))))
        wahr = pruefe.wahre_ziele(st, (s0 + i * schritt) % st.laenge, neu[:3], E.ZIEL_MM)[1]
        if not e.gueltig or e.ziele[1] is None:
            out.append((neu[3], 2, float("nan")))
        elif wahr is not None:
            f = math.hypot(e.ziele[1][0] - wahr[0], e.ziele[1][1] - wahr[1])
            out.append((neu[3], 0 if f <= RICHTIG_MM else 1, f))
        else:
            out.append((neu[3], 0, 0.0))
    return a, np.array(out)


def rechnen(abstaende, starts=12, dinge=(0, 5, 9), kerne=None):
    """Alle Fahrten. -> Liste (d_max, s0, Dinge, Bilder)."""
    erg = []
    for saat in dinge:
        regelkreis._ST = regelkreis._RD = None
        regelkreis._DINGE = saat
        laenge = regelkreis._strecke()[0].laenge
        jobs = [(float(d), float(k * laenge / starts), saat, 1.0 + 0.15 * (k % 3 - 1)) for d in abstaende for k in range(starts)]
        kerne = kerne or max(1, multiprocessing.cpu_count())
        if kerne == 1 or "fork" not in multiprocessing.get_all_start_methods():
            r = [eine(j) for j in jobs]
        else:
            with multiprocessing.get_context("fork").Pool(kerne) as po:
                r = po.map(eine, jobs, chunksize=1)
        erg += [(j[0], j[1], j[2], z) for j, z in r]
    return erg


def tabelle(erg):
    """Je Abstand: Anteil richtig / falsch / ungueltig der Bilder, in denen das Auto draussen ist, und Fahrten ohne Fehler."""
    zeilen = []
    for d in sorted(set(r[0] for r in erg)):
        Z = [r[3] for r in erg if r[0] == d]
        A = np.vstack([z[np.abs(z[:, 0]) >= 0.7 * abs(d)] if d else z for z in Z])
        gut = sum(1 for z in Z if (z[:, 1] == 0).all())
        ok = A[:, 1] < 2
        zeilen.append("%+5.0f mm: richtig %5.1f %%, falsch %4.1f %%, ungueltig %4.1f %% | Fehler im Mittel %3.0f mm, 95 %% unter "
                      "%3.0f mm | Fahrten ganz ohne Fehler %2d von %2d"
                      % (d, 100 * np.mean(A[:, 1] == 0), 100 * np.mean(A[:, 1] == 1), 100 * np.mean(A[:, 1] == 2),
                         np.mean(A[ok, 2]) if ok.any() else np.nan, np.percentile(A[ok, 2], 95) if ok.any() else np.nan,
                         gut, len(Z)))
    return zeilen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--d", nargs="+", type=float, default=[-250, -220, -190, -160, -120, 0, 120, 160, 190, 220, 250],
                    help="Abstaende neben der Mitte in mm (+ = links)")
    ap.add_argument("--starts", type=int, default=12)
    ap.add_argument("--dinge", nargs="+", type=int, default=[0, 5, 9], help="Dinge neben der Strecke (Saat, 0 = keine)")
    a = ap.parse_args()
    E.MELDEN = False
    for z in tabelle(rechnen(a.d, a.starts, a.dinge)):
        print(z)


if __name__ == "__main__":
    main()
