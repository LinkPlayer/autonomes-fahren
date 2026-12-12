"""Version 2.0 auf der Kamera (OpenMV RT1062) - ENTWURF, noch nie auf der Kamera gelaufen.

Alles von 1.0 bleibt (Kamera-Start, UART, LEDs, Aufnahme, Kreuzung, Ziellinie, "neben der Strecke"). Neu ist nur,
woher nah/mitte/fern kommen: aus dem Spurmodell (v2.py). Die Bewegung des Autos kommt aus dem $S-Status des K64
(Servo-Wert, 10x pro Sekunde) und einem angenommenen Tempo; dafuer muss an der Firmware nichts geaendert werden.

Dateien auf die Kamera (alle in denselben Ordner wie main.py):
  main.py               = diese Datei (main_v2.py umbenannt)
  kamera_1.py           = Kamera/OpenMV/main.py von 1.0, nur umbenannt
  v2.py, spurmodell.py, kantensuche.py, boden.py, geometrie_tabelle.py   aus Version2/kamera
Zurueck zu 1.0: kamera_1.py wieder als main.py speichern.

Erster Test ohne Strecke: Auto auf die Papierstrecke stellen (Raeder in der Luft, Regler-Stecker ab), mit der IDE
starten. Im Terminal stehen dann jede Sekunde die Bilder/s (wie bei 1.0) und alle 50 Bilder die Rechenzeit von 1.0
und 2.0. Mit 1.0 allein schafft die Kamera ca. 45 Bilder/s. Faellt sie mit 2.0 unter ca. 25 Bilder/s, muss 2.0 erst
schneller werden (siehe Version2/README.md).
"""
import math
import time

import kamera_1 as M1
import v2

# Tempo des Autos bei FAHR_GAS_FEST_US (ESC 1070 us), mm/s. BITTE MESSEN (z. B. Zeit fuer 3 m Gerade): In der
# Simulation geht es mit 15 % Fehler gut, mit 35 % Fehler kann das Modell die Spur verlieren.
TEMPO_MM_S = 500.0
LENK_MAX_GRAD = 35.0                  # Radeinschlag bei SERVO_LINKS / SERVO_RECHTS (Geodreieck, 30.11.)
SERVO_MITTE, SERVO_LINKS, SERVO_RECHTS = 1355, 1740, 980
RADSTAND_MM = 210.0
STATUS_ALT_MS = 500                   # aelterer $S-Status: so tun, als stuende das Auto
FAHREN = 3                            # Zustand "FAHREN" im $S-Status

_k64 = {"servo": SERVO_MITTE, "zustand": 0, "t": None}
_t_bild = [None]
_k64_lesen_1 = M1.k64_lesen


def k64_lesen(zeile):
    """Wie in 1.0, merkt sich zusaetzlich Zustand und Servo-Wert: '$S,seq,modus,zustand,stopp,lenkung,servo,...'"""
    erg = _k64_lesen_1(zeile)
    try:
        teile = zeile.split("*")[0].split(",")
        if teile[0] == "$S":
            _k64["zustand"] = int(teile[3])
            _k64["servo"] = int(teile[6])
            _k64["t"] = time.ticks_ms()
    except (ValueError, IndexError):
        pass
    return erg


def bewegung():
    """Fahrt und Drehung seit dem letzten Bild: Fahrradmodell aus dem Servo-Wert und dem angenommenen Tempo."""
    jetzt = time.ticks_ms()
    alt = _t_bild[0]
    _t_bild[0] = jetzt
    if alt is None:
        return None
    t = _k64["t"]
    if t is None or time.ticks_diff(jetzt, t) > STATUS_ALT_MS or _k64["zustand"] != FAHREN:
        return {"ds_mm": 0.0, "dpsi_rad": 0.0}
    s = _k64["servo"]
    if s >= SERVO_MITTE:
        winkel = LENK_MAX_GRAD * (s - SERVO_MITTE) / (SERVO_LINKS - SERVO_MITTE)        # + = links
    else:
        winkel = -LENK_MAX_GRAD * (SERVO_MITTE - s) / (SERVO_MITTE - SERVO_RECHTS)
    ds = TEMPO_MM_S * time.ticks_diff(jetzt, alt) / 1000.0
    dpsi = ds * math.tan(winkel * v2.GRAD) / RADSTAND_MM
    # Unsicherheit: Tempo nur angenommen, Lenkung mit Spiel und 0,1 s alt
    return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.3 * ds + 1.0, "sigma_dpsi_rad": 0.3 * abs(dpsi) + 0.01}


ZEIT_AUSGEBEN = True                  # alle 50 Bilder: Rechenzeit von 1.0 und 2.0 im Terminal der IDE
_zeit = {"n": 0, "ges": 0, "eins": 0}
_verarbeite_1 = M1.verarbeite


def verarbeite_1(buf, scanner, out, start, zustand=None):
    t0 = time.ticks_us()
    erg = _verarbeite_1(buf, scanner, out, start, zustand)
    _zeit["eins"] += time.ticks_diff(time.ticks_us(), t0)
    return erg


def verarbeite(buf, scanner, out, start, zustand=None):
    if zustand is None:
        zustand = M1.neuer_zustand()
    b = bewegung()
    if b is not None:
        zustand["bewegung"] = b
    t0 = time.ticks_us()
    erg = v2.verarbeite(M1, buf, scanner, out, start, zustand)
    _zeit["ges"] += time.ticks_diff(time.ticks_us(), t0)
    _zeit["n"] += 1
    if ZEIT_AUSGEBEN and _zeit["n"] >= 50:
        n = _zeit["n"]
        G = zustand.get("g2")
        print("Rechenzeit pro Bild: gesamt %.1f ms, davon 1.0 %.1f ms, Spurmodell + Kantensuche %.1f ms (%s, %d Kanten)" % (
            _zeit["ges"] / 1000.0 / n, _zeit["eins"] / 1000.0 / n, (_zeit["ges"] - _zeit["eins"]) / 1000.0 / n,
            "gezielt" if zustand.get("gezielt") else "Scanner", G.angenommen if G else 0))
        _zeit["n"] = _zeit["ges"] = _zeit["eins"] = 0
    return erg


M1.verarbeite_1 = verarbeite_1       # Original von 1.0 (v2.py ruft es auf), mit Zeitmessung
M1.k64_lesen = k64_lesen
M1.verarbeite = verarbeite
M1.run()
