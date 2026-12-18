"""Der ECHTE Kamera-Code (bis zum Umbau 3.0: main.py von 1.0 aus dem Archiv) am PC.

main.py wird als Modul geladen; benutzt werden genau die Funktionen, die auch auf der
Kamera laufen: verarbeite() -> zeilen_scan_py() + auswerten(), und nachricht_L().
(Die schnelle Viper-Variante gibt es nur auf der Kamera; sie liefert dort laut
Selbsttest beim Start dasselbe Ergebnis wie die Python-Variante.)

Parameter wie SCHWELLE oder Y_NAH koennen pro Instanz geaendert werden, ohne main.py zu
aendern - so lassen sich in der Auswertung neue Einstellungen an alten Aufnahmen testen.
"""
import importlib.util
import inspect
import os
from array import array

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
# Welche main.py die Simulation benutzt, sagt die Umgebungsvariable NXPSIM_MAIN_PY.
# Umbau 3.0 (18.12.2026): Das Kamera-Programm 3.0 ist noch nicht angeschlossen, und 1.0 liegt
# nur noch im Archiv-Release. Bis dahin also immer NXPSIM_MAIN_PY setzen
# (ANLEITUNG_SIMULATION.md, Abschnitt 0).
MAIN_PY = os.environ.get("NXPSIM_MAIN_PY") or ""

PARAMETER = ["X_MITTE", "Y_START", "Y_ENDE", "SCHRITT", "SCHWELLE", "KONTRAST", "MIN_BREITE", "HALB_MAX",
             "LUECKE_MIN", "ZIEL_BIS", "NEUSTART_TOL", "NEUSTART_BREITE",
             "Y_NAH", "Y_MITTE", "Y_FERN", "AUTO_OBEN", "AUTO_L", "AUTO_R", "KETTE", "KETTE_MIN",
             "BREITE_UNTEN", "SPRUNG_MAX"]

# X_MITTE in main.py gilt fuer das echte Auto (gemessene Einbaulage der Kamera). Die Kamera der
# Simulation sitzt ideal in der Fahrzeugmitte, fuer sie ist dieser Wert richtig:
SIM_X_MITTE = 160
# Seit 04.12. ist die echte Kamera steiler geneigt (eigenes Auto unten im Bild), main.py ist darauf
# eingestellt. Die Kamera der Simulation hat noch die alte Neigung; fuer sie gelten diese Werte
# (Stand vor dem Umbau, ohne Auto-Ausschnitt). Erst aendern, wenn das Kameramodell neu vermessen ist.
SIM_KAMERA = {"X_MITTE": SIM_X_MITTE, "Y_START": 230, "Y_ENDE": 100, "ZIEL_BIS": 160,
              "Y_NAH": 210, "Y_MITTE": 160, "Y_FERN": 120, "AUTO_OBEN": 240, "AUTO_L": 0, "AUTO_R": 0,
              "KETTE": 0, "BREITE_UNTEN": 0}

_modul = None


def lade_main(pfad=MAIN_PY):
    global _modul
    if _modul is None:
        if not pfad or not os.path.isfile(pfad):
            raise FileNotFoundError(
                "Kein Kamera-Programm (%r). Das Programm 3.0 ist noch nicht an die Simulation "
                "angeschlossen. Bis dahin die main.py von 1.0 aus dem Release archiv-2026-12-18 "
                "mit NXPSIM_MAIN_PY angeben, siehe ANLEITUNG_SIMULATION.md, Abschnitt 0." % pfad)
        spec = importlib.util.spec_from_file_location("kamera_main", pfad)
        _modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_modul)   # run() wird nicht gestartet (__name__ != "__main__")
    return _modul


def standard_parameter():
    m = lade_main()
    return {k: getattr(m, k) for k in PARAMETER if hasattr(m, k)}


def sim_parameter(parameter=None):
    """Kamera-Parameter fuer die simulierte, ideal eingebaute Kamera (X_MITTE = SIM_X_MITTE)."""
    p = dict(SIM_KAMERA)
    if parameter:
        p.update(parameter)
    return p


class KameraAlgo:
    def __init__(self, parameter=None):
        self.m = lade_main()
        self.par = standard_parameter()
        if parameter:
            self.par.update({k: v for k, v in parameter.items() if k in self.par})
        self.out = array("H", [0] * (3 * self.m.MAX_ZEILEN))
        self.start = self.par["X_MITTE"]
        self.seq = 0
        # neuere main.py merkt sich etwas zwischen den Bildern (gelernte Spurbreite)
        self.mit_zustand = len(inspect.signature(self.m.verarbeite).parameters) >= 5
        self.zustand = self.m.neuer_zustand() if self.mit_zustand else None

    def _setze(self):
        for k, v in self.par.items():
            setattr(self.m, k, int(v))

    def reset(self):
        self.start = self.par["X_MITTE"]
        self.seq = 0
        if self.mit_zustand:
            self.zustand = self.m.neuer_zustand()

    def gelernte_breite(self):
        """Gelernte Spurbreite pro ausgewerteter Zeile (Pixel, 0 = noch nicht gelernt)."""
        if not self.mit_zustand:
            return None
        p = self.par
        n = (p["Y_START"] - p["Y_ENDE"] + p["SCHRITT"] - 1) // p["SCHRITT"]
        ys = [p["Y_START"] - i * p["SCHRITT"] for i in range(n)]
        return ys, list(self.zustand["breite"][:n])

    def bild(self, img, start=None, seq_erhoehen=True, lernen=True):
        """img: uint8 (240 x 320). Rueckgabe: dict mit allem, was die Kamera berechnet.
        lernen=False: das Gedaechtnis (gelernte Spurbreite) wird nicht veraendert - fuer das
        Anzeigen einzelner Bilder in beliebiger Reihenfolge."""
        self._setze()
        m = self.m
        buf = bytearray(np.ascontiguousarray(img, dtype=np.uint8).tobytes())
        st = self.start if start is None else start
        if self.mit_zustand:
            z = self.zustand
            if not lernen:
                from array import array as _array
                z = {"breite": _array("f", z["breite"]), "gerade": z["gerade"]}
            n, gueltig, werte, qualitaet, kreuzung, flags, start_neu = m.verarbeite(
                buf, m.zeilen_scan_py, self.out, st, z)
        else:
            n, gueltig, werte, qualitaet, kreuzung, flags, start_neu = m.verarbeite(
                buf, m.zeilen_scan_py, self.out, st)
        nachricht = m.nachricht_L(self.seq, flags, werte[0], werte[1], werte[2], qualitaet)
        o = np.frombuffer(self.out, dtype=np.uint16)[:3 * n].reshape(-1, 3).astype(np.int32)
        erg = {"n": n, "gueltig": bool(gueltig), "werte": list(werte), "qualitaet": qualitaet,
               "kreuzung": bool(kreuzung), "flags": flags, "start": st, "start_neu": start_neu,
               "nachricht": nachricht, "seq": self.seq, "zeilen": o}
        if start is None:
            self.start = start_neu
        if seq_erhoehen:
            self.seq = (self.seq + 1) & 255
        return erg
