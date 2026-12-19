"""Viper-Funktionen mit Ersatz in Python.

Viper ist Maschinencode und viel schneller als Python. Geht Viper nicht (am PC mit normalem Python) oder ist es in
einstellungen.py abgeschaltet, nehmen wir denselben Text als Python: gleiches Ergebnis, nur langsamer.

Achtung: Auf der Kamera rechnet Viper mit 32-Bit-Zahlen, am PC mit 64 Bit. Feste Zahlen deshalb unter 2^30,
Produkte unter 2^31. Am PC prueft PC/Pruefstand/test_kantenbild.py die Viper-Teile auch fuer den Prozessor der Kamera.
"""
import einstellungen as E

STAND = {}  # Name -> "Viper" oder "Python", zum Ansehen


def meldung(text):
    """Startmeldung ins Terminal (abschaltbar mit einstellungen.MELDEN)."""
    if E.MELDEN:
        print("3.0: " + text)


def _zeiger(x):
    return x


def uebersetzen(src, name):
    """Funktion `name` aus dem Text `src` (mit @micropython.viper). -> (funktion, True wenn Viper)."""
    if E.VIPER and name not in E.VIPER_AUS:
        try:
            import micropython
            g = {"micropython": micropython}
            exec(src, g)
            STAND[name] = "Viper"
            return g[name], True
        except (ImportError, AttributeError):
            pass  # kein Viper hier (normales Python am PC)
        except Exception as e:
            meldung("Viper %s nicht uebersetzbar (%r) -> Python" % (name, e))
    g = {"ptr8": _zeiger, "ptr16": _zeiger, "ptr32": _zeiger}
    exec(src.replace("@micropython.viper\n", ""), g)
    STAND[name] = "Python"
    return g[name], False
