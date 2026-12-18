"""Version 2.0 auf der Kamera (OpenMV RT1062) - ENTWURF, noch nie auf der Kamera gelaufen.

Alles von 1.0 bleibt (Kamera-Start, UART, LEDs, Aufnahme, Kreuzung, Ziellinie, "neben der Strecke"). Neu ist nur,
woher nah/mitte/fern kommen: aus dem Spurmodell (v2.py). Die Bewegung des Autos kommt aus dem $S-Status des K64
(Servo-Wert, 10x pro Sekunde) und einem angenommenen Tempo; dafuer muss an der Firmware nichts geaendert werden.

Dateien auf die Kamera: alles aus Version2/auf_die_kamera (fertig umbenannt) auf die SD-Karte, in denselben Ordner:
  main.py               = diese Datei (main_v2.py umbenannt)
  kamera_1.py           = Kamera/OpenMV/main.py von 1.0, nur umbenannt
  v2.py, spurmodell.py, kantensuche.py, boden.py, geometrie_tabelle.py   aus Version2/kamera
Zurueck zu 1.0: kamera_1.py wieder als main.py speichern.

LEDs wie bei 1.0: gruen = Spur gefunden, rot = keine Spur. Blinkt beim Start die blaue LED 5-mal schnell, konnte 2.0
nicht geladen werden (Datei fehlt?); dann laeuft 1.0 allein (MODUS "schatten") bzw. das Auto faehrt nicht ("fahren").
Gibt 2.0 waehrend der Fahrt einen Fehler, schaltet es sich ab: im Schattenbetrieb lenkt 1.0 weiter, beim Fahren meldet
die Kamera "ungueltig" (rote LED, der K64 haelt an). Der Fehler steht im Terminal und in kamera_log.txt auf der Karte.

Erster Test ohne Strecke: Auto auf die Papierstrecke stellen (Raeder in der Luft, Regler-Stecker ab), mit der IDE
starten (MODUS = "schatten": 1.0 lenkt, 2.0 rechnet mit). Im Terminal stehen jede Sekunde die Bilder/s (wie bei 1.0)
und alle 50 Bilder die Rechenzeit von 1.0 und 2.0. Im Bild der IDE malt 2.0 die erwarteten Randlinien gestrichelt und
die drei Zielpunkte als Kreuze: Sie sollen auf den Kanten bzw. der Spurmitte liegen. Mit 1.0 allein schafft die Kamera
ca. 45 Bilder/s. Faellt sie mit 2.0 unter ca. 25 Bilder/s, muss 2.0 erst schneller werden (Version2/README.md).
Erst wenn das passt: MODUS = "fahren".
"""
import math
import time

import kamera_1 as M1

# 2.0 laden. Fehlt eine Datei oder passt etwas nicht, laeuft 1.0 weiter, und der Fehler steht im Terminal der IDE und in
# kamera_log.txt auf der SD-Karte. Ohne IDE sieht man es an der blauen LED: sie blinkt beim Start 5-mal schnell.
V2_FEHLER = None
try:
    import v2
except Exception as _e:
    v2 = None
    V2_FEHLER = _e

# "schatten": 1.0 lenkt wie bisher (der K64 bekommt die Werte von 1.0), 2.0 rechnet nur mit: Rechenzeit messen,
#             in der IDE ansehen, ob das Modell zur Spur passt. Fuer die ersten Tests.
# "fahren":   2.0 lenkt.
MODUS = "schatten"
ZEICHNEN_V2 = True                    # Modell ins Bild malen (nur mit IDE und wenn dabei nicht aufgenommen wird)

# Tempo des Autos bei FAHR_GAS_FEST_US (ESC 1070 us), mm/s, ungefaehr. Das Spurmodell schaetzt beim Fahren selbst,
# wie weit diese Annahme daneben liegt (Tempo-Faktor in der Zeitausgabe). Trotzdem bitte grob messen (Zeit fuer 3 m).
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
    # Das Tempo ist nur angenommen: das Spurmodell schaetzt den Faktor (wahres / angenommenes Tempo) selbst und
    # rechnet Weg und Drehung damit hoch. Uebrig bleibt die Unsicherheit der Lenkung (Spiel, Status 0,1 s alt).
    return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.05 * ds + 0.5, "sigma_dpsi_rad": 0.2 * abs(dpsi) + 0.005,
            "tempo_geschaetzt": True, "dpsi_aus_tempo": True}


ZEIT_AUSGEBEN = True                  # alle 50 Bilder: Rechenzeit von 1.0 und 2.0 im Terminal der IDE
TEILE_AUSGEBEN = True                 # ... und eine Zeile mit der Rechenzeit der Teile von 2.0 (Suche, Messen, ...)
_zeichnen = False
try:
    import omv
    _zeichnen = ZEICHNEN_V2 and omv.debug_mode() is True and not M1.AUFNAHME_MIT_IDE
except Exception:
    pass
_zeit = {"n": 0, "ges": 0, "eins": 0}
_verarbeite_1 = M1.verarbeite


def verarbeite_1(buf, scanner, out, start, zustand=None):
    t0 = time.ticks_us()
    erg = _verarbeite_1(buf, scanner, out, start, zustand)
    _zeit["eins"] += time.ticks_diff(time.ticks_us(), t0)
    return erg


def melden(text, fehler=None):
    """Ins Terminal der IDE und in kamera_log.txt auf der SD-Karte."""
    print(text)
    if fehler is not None:
        try:
            import sys
            sys.print_exception(fehler)
        except Exception:
            print(repr(fehler))
    try:
        M1.sd_log(text if fehler is None else "%s: %r" % (text, fehler))
    except Exception:
        pass


def ungueltig(erg):
    """Ergebnis von 1.0 als 'ungueltig' (Flag-Bit 0 aus): Der K64 haelt dann nach seiner Wartezeit an, rote LED."""
    n, gueltig, werte, qualitaet, kreuzung, flags, start = erg
    return n, False, werte, 0, kreuzung, flags & ~1, start


_v2_aus = [False]


def verarbeite(buf, scanner, out, start, zustand=None):
    global _zeichnen
    if zustand is None:
        zustand = M1.neuer_zustand()
    if _v2_aus[0]:
        # 2.0 ist nach einem Fehler aus: im Schattenbetrieb weiter wie 1.0, beim Fahren ungueltig (Auto haelt an)
        erg1 = _verarbeite_1(buf, scanner, out, start, zustand)
        return erg1 if MODUS != "fahren" else ungueltig(erg1)
    b = bewegung()
    if b is not None:
        zustand["bewegung"] = b
    t0 = time.ticks_us()
    try:
        erg = v2.verarbeite(M1, buf, scanner, out, start, zustand)
    except Exception as e:
        _v2_aus[0] = True
        melden("2.0 nach einem Fehler abgeschaltet (%s)" % (
            "1.0 lenkt weiter" if MODUS != "fahren" else "Kamera meldet ungueltig, das Auto haelt an"), e)
        erg1 = _verarbeite_1(buf, scanner, out, start, zustand)
        return erg1 if MODUS != "fahren" else ungueltig(erg1)
    _zeit["ges"] += time.ticks_diff(time.ticks_us(), t0)
    _zeit["n"] += 1
    if _zeichnen:
        t1 = time.ticks_us()
        try:
            v2.zeichne(buf, M1.W, M1.H, zustand)
        except Exception as e:
            _zeichnen = False
            melden("Zeichnen von 2.0 abgeschaltet (nur die Anzeige, 2.0 rechnet weiter)", e)
        v2.TEILE["Zeichnen (nur mit IDE)"] = v2.TEILE.get("Zeichnen (nur mit IDE)", 0) + time.ticks_diff(
            time.ticks_us(), t1)
    if ZEIT_AUSGEBEN and _zeit["n"] >= 50:
        n = _zeit["n"]
        G = zustand.get("g2")
        gr = G.groessen() if G else None
        print("%s: Rechenzeit pro Bild %.1f ms (1.0 %.1f ms, Spurmodell + Kantensuche %.1f ms), %s, %d Kanten%s" % (
            MODUS, _zeit["ges"] / 1000.0 / n, _zeit["eins"] / 1000.0 / n, (_zeit["ges"] - _zeit["eins"]) / 1000.0 / n,
            "gezielt" if zustand.get("gezielt") else "Scanner", G.angenommen if G else 0,
            (", d %.0f mm, Richtung %.1f Grad, Tempo-Faktor %.2f" % (gr["d_mm"], gr["th_grad"], gr["tempo_faktor"]))
            if gr else ", keine Spur"))
        if TEILE_AUSGEBEN and v2.TEILE:
            print("  Teile in ms pro Bild: " + ", ".join("%s %.1f" % (k, v2.TEILE[k] / 1000.0 / n)
                                                         for k in sorted(v2.TEILE)))
            if G and G.iter_bilder > _zeit.get("iter_b", 0):
                print("  Nur eine Iteration in %.0f %% der Bilder mit Spur" % (
                    100.0 * (G.iter_gespart - _zeit.get("iter_g", 0)) / (G.iter_bilder - _zeit.get("iter_b", 0))))
        if G:
            _zeit["iter_g"], _zeit["iter_b"] = G.iter_gespart, G.iter_bilder
        v2.TEILE.clear()
        _zeit["n"] = _zeit["ges"] = _zeit["eins"] = 0
    if MODUS != "fahren":
        return zustand["erg1"]          # Schattenbetrieb: der K64 bekommt die Werte von 1.0
    return erg


def _blau_blinken(n):
    try:
        blau = M1.leds_holen()[2]
        for _ in range(n):
            blau.on()
            time.sleep_ms(100)
            blau.off()
            time.sleep_ms(100)
    except Exception:
        pass


if v2 is None:
    _blau_blinken(5)
    if MODUS == "fahren":
        melden("2.0 nicht geladen, MODUS fahren: die Kamera meldet ungueltig, das Auto faehrt nicht", V2_FEHLER)
        _v2_aus[0] = True
        M1.verarbeite = verarbeite
    else:
        melden("2.0 nicht geladen: 1.0 laeuft allein (Dateien auf der Karte pruefen)", V2_FEHLER)
else:
    print("Version 2.0, MODUS %s, Spurmodell %s" % (MODUS, v2.SM.RECHNUNG))
    print("2.0 Viper: " + ", ".join("%s %s" % (k, "ja" if v2.SM.VIPER_STAND[k] else "nein")
                                    for k in sorted(v2.SM.VIPER_STAND)))
    M1.verarbeite_1 = verarbeite_1       # Original von 1.0 (v2.py ruft es auf), mit Zeitmessung
    M1.k64_lesen = k64_lesen
    M1.verarbeite = verarbeite
M1.run()
