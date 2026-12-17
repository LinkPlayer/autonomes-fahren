"""Wo braucht 2.0 die Zeit? Wie lauf.py, misst aber die Rechenzeit einzelner Funktionen (echte Uhr).
micropython profil.py ORDNER BILDER N STATUS AUS
"""
import sys

ordner, bilder, n, status, aus = sys.argv[1:6]
sys.path.insert(0, ordner)
import gc   # noqa: E402
import uhr  # noqa: E402

uhr.start(bilder, int(n), status, aus)
echt = uhr.echt


class Zeit:
    @staticmethod
    def ticks_us():
        return uhr.t_us

    @staticmethod
    def ticks_ms():
        return uhr.t_us // 1000

    @staticmethod
    def ticks_diff(a, b):
        return a - b

    @staticmethod
    def ticks_add(a, b):
        return a + b

    @staticmethod
    def sleep_ms(ms):
        pass


sys.modules["time"] = Zeit()
SUMME = {}
ANZAHL = {}
_tiefe = [0]


def messen(name, f, methode=False):
    def w(*a, **k):
        t0 = echt.ticks_us()
        try:
            return f(*a, **k)
        finally:
            dt = echt.ticks_diff(echt.ticks_us(), t0)
            SUMME[name] = SUMME.get(name, 0) + dt
            ANZAHL[name] = ANZAHL.get(name, 0) + 1
    return w


import kamera_1 as M1   # noqa: E402
import spurmodell as SM  # noqa: E402
import kantensuche as KS  # noqa: E402
import v2  # noqa: E402

M1.verarbeite = messen("1.0 verarbeite", M1.verarbeite)
for name in ("vorhersagen", "messen", "zielpunkt", "_update", "_update_np", "_update_py", "_starten", "_schieben", "_kurve", "_kurve_np", "_vorwissen"):
    if hasattr(SM.Spurmodell, name):
        setattr(SM.Spurmodell, name, messen("SM." + name, getattr(SM.Spurmodell, name)))
for name in ("abtasten", "abtasten_np", "lot", "_lot_nh", "_inverse", "_inverse_np", "_quad", "_quad_m", "_jacobi", "_jacobi_m", "_nicht_null", "_phi_tabelle", "_abschnitte", "_tabellen_np"):
    if hasattr(SM, name):
        setattr(SM, name, messen("SM." + name, getattr(SM, name)))
for name in ("suchen", "auftraege", "randlinien", "_randlinien_np", "fenster_suche_py"):
    if hasattr(KS, name):
        setattr(KS, name, messen("KS." + name, getattr(KS, name)))
for name in ("zusammenhang", "kanten_aus_zeilen", "_abstaende_fuer"):
    if hasattr(v2, name):
        setattr(v2, name, messen("v2." + name, getattr(v2, name)))
v2.verarbeite = messen("v2.verarbeite (alles)", v2.verarbeite)
import boden as B  # noqa: E402
if hasattr(SM, "_ticks_us"):
    SM._ticks_us = echt.ticks_us
    SM._ticks_diff = echt.ticks_diff
    KS._ticks_us = echt.ticks_us
    v2._ticks_us = echt.ticks_us
B.boden = messen("boden", B.boden)
KS.boden = B.boden
v2.boden = B.boden
if hasattr(SM, "boden"):
    SM.boden = B.boden

try:
    import main  # noqa: F401
except uhr.Ende:
    pass
bilder_n = ANZAHL.get("v2.verarbeite (alles)", 1)
print("\nZeit pro Bild (MicroPython am PC, %d Bilder; Funktionen koennen ineinander stecken):" % bilder_n)
for name in sorted(SUMME, key=lambda k: -SUMME[k]):
    print("  %-26s %7.3f ms  (%5.1f Aufrufe pro Bild)" % (name, SUMME[name] / 1000.0 / bilder_n,
                                                         ANZAHL[name] / bilder_n))
uhr.schliessen()
