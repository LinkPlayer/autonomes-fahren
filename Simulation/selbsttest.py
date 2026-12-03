"""Prueft, ob alles fuer die Simulation da ist und funktioniert (dauert ca. 1 Minute).

    python selbsttest.py
"""
import os
import sys
import tempfile
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ERGEBNIS = []


def pruefe(name, fn):
    t0 = time.time()
    try:
        info = fn()
        ERGEBNIS.append(True)
        print("  OK      %-40s %s (%.1f s)" % (name, info or "", time.time() - t0))
    except Exception as ex:
        ERGEBNIS.append(False)
        print("  FEHLER  %-40s %s" % (name, ex))
        traceback.print_exc(limit=3)


def pakete():
    import cv2
    import matplotlib
    import numpy
    return "Python %s, numpy %s, OpenCV %s, matplotlib %s" % (
        sys.version.split()[0], numpy.__version__, cv2.__version__, matplotlib.__version__)


def fenster():
    import matplotlib
    try:
        import tkinter  # noqa: F401
        tk = "tkinter da"
    except ImportError:
        raise RuntimeError("tkinter fehlt - Fenster gehen nicht (Python von python.org installieren)")
    return "%s, Backend %s" % (tk, matplotlib.get_backend())


def k64():
    from nxpsim import k64
    k = k64.K64(0)
    aus = k.tick(10, k64.Bedienung())
    k.close()
    if aus["servo_us"] < 800 or aus["esc_us"] != k64.firmware_config()["esc_neutral"]:
        raise RuntimeError("unerwartete Ausgaben: %s" % aus)
    i = k64.INFO
    if i.get("warnung"):
        raise RuntimeError(i["warnung"])
    return "Bibliothek %s, Hash %s" % (os.path.basename(i["pfad"]), i.get("hash_ist"))


def kamera_code():
    from nxpsim.kamera_algo import MAIN_PY, KameraAlgo, sim_parameter
    from nxpsim.kamera_modell import KameraModell
    from nxpsim.render import KameraRenderer
    from nxpsim.strecke import Strecke
    st = Strecke.vorlage("gerade")
    r = KameraRenderer(KameraModell.standard(), st.welt())
    x, y, psi = st.punkt(1000.0)
    img = r.render((x, y, psi), 0)
    e = KameraAlgo(sim_parameter()).bild(img)
    if not e["gueltig"] or abs(e["werte"][0]) > 80:
        raise RuntimeError("Gerade nicht erkannt: %s" % e["nachricht"].strip())
    return "%s -> %s" % (os.path.relpath(MAIN_PY), e["nachricht"].strip())


def simulation():
    from nxpsim.simulation import SimEinstellungen, Simulation
    d = tempfile.mkdtemp(prefix="nxpsim_test_")
    sim = Simulation(SimEinstellungen(strecke="oval", gas=0.35, dauer_s=14), aufnahme_basis=d)
    erg = sim.lauf()
    ordner = sim.schliessen()
    if erg["spur_verlassen"] or erg["geschwindigkeit_max"] < 0.5:
        raise RuntimeError("Auto faehrt nicht richtig: %s" % {k: erg[k] for k in (
            "spur_verlassen", "geschwindigkeit_max", "abweichung_max_mm")})
    from nxpsim.aufzeichnung import Fahrt
    f = Fahrt(ordner)
    if f.n < 300:
        raise RuntimeError("Aufnahme unvollstaendig (%d Bilder)" % f.n)
    simulation.ordner = ordner
    return "%d Runde(n), v %.2f m/s, max. %.0f mm neben der Mitte, %d Bilder aufgenommen" % (
        erg["runden"], erg["geschwindigkeit_mittel"], erg["abweichung_max_mm"], f.n)


def auswertung():
    import numpy as np
    from nxpsim.analyse import geschwindigkeit_aus_bildern, kamera_aus_meta
    from nxpsim.aufzeichnung import Fahrt
    f = Fahrt(simulation.ordner)
    erg = geschwindigkeit_aus_bildern(f, kamera_aus_meta(f.meta), schritt=1)
    vw = np.interp(erg["t_ms"], f.t["t_ms"], f.t["v"])
    ok = np.isfinite(erg["v_mps"]) & (vw > 0.4)
    fehler = float(np.median(np.abs(erg["v_mps"][ok] - vw[ok])))
    if fehler > 0.1:
        raise RuntimeError("Geschwindigkeit aus Bild weicht %.2f m/s ab" % fehler)
    return "Tempo aus Kamerabild: Abweichung %.3f m/s" % fehler


def oberflaeche():
    import matplotlib
    matplotlib.use("Agg")
    from nxpsim.oberflaeche import Betrachter
    b = Betrachter(simulation.ordner)
    b.gehe(b.f.n // 2)
    p = b.speichern(os.path.join(simulation.ordner, "selbsttest.png"))
    return "Bild: %s" % p


if __name__ == "__main__":
    print("Selbsttest Simulation")
    pruefe("Python-Pakete", pakete)
    pruefe("Fenster (tkinter)", fenster)
    pruefe("K64-Logik (Bibliothek)", k64)
    pruefe("Kamera-Code main.py", kamera_code)
    pruefe("Simulation + Aufnahme (14 s Oval)", simulation)
    if ERGEBNIS[-1]:
        pruefe("Auswertung (Tempo aus Bild)", auswertung)
        pruefe("Oberflaeche (ohne Fenster)", oberflaeche)
    print("\n%s: %d von %d Pruefungen ok" % ("ALLES OK" if all(ERGEBNIS) else "PROBLEME", sum(ERGEBNIS),
                                            len(ERGEBNIS)))
    sys.exit(0 if all(ERGEBNIS) else 1)
