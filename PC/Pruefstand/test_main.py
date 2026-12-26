"""Test von Kamera/main.py am PC: die echte Hauptschleife der Kamera mit Ersatz-Kamera und Ersatz-UART, verbunden mit
dem echten K64 (Firmware-Logik aus der Simulation, PC/Simulation/k64lib, so eingestellt wie auf dem Auto).

Geprueft wird der ganze Ablauf zwischen Kamera und K64:
  - der K64 meldet sich ($S mit dem Feld "werte") -> die Kamera schickt ihr Profil ($P) -> der K64 uebernimmt es
    ($Q, Log "Kamera-Wert ...") -> die Kamera zeigt "Werte 17/17"
  - $L mit Kruemmung kommt beim K64 ohne Formatfehler an
  - FAHREN: Start mit SW1, Gas aus dem Profil mit Kurventempo; Not-Stopp, wenn die Kamera verstummt
  - Zeichnen fuer die IDE: alle Positionen als Tupel (Firmware 5), keine Ausnahme
  - mit --halt M: das Auto haelt M Meter nach dem Start von selbst an (HALT im Profil), vorher wird es langsam
  - mit --ablehnen: der K64 nimmt GAS nicht an (zu viel fuer seine Firmware) -> das Auto faehrt nicht los

Bilder: aus der Simulation gerendert (Fahrt ueber die Acht, Kamera wie am Auto) oder mit --fahrt aus einer Aufnahme.

    python PC/Pruefstand/test_main.py
    python PC/Pruefstand/test_main.py --fahrt ..\\Fahrten\\auto_1812_004 --profil schneller --sekunden 20
    python PC/Pruefstand/test_main.py --aufnahme     ohne IDE, Aufnahme auf eine Ersatz-SD-Karte, bilder.csv pruefen
    python PC/Pruefstand/test_main.py --halt 3 --aufnahme
"""
import argparse
import math
import os
import sys
import time as _zeit
import types

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
for _p in (os.path.join(REPO, "Kamera"), os.path.join(REPO, "PC", "Simulation"), HIER):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BILD_MS = 21          # ca. 47 Bilder/s wie die Kamera


class Ende(Exception):
    """Genug Bilder: beendet main.run()."""


class Fehler:
    liste = []


def _tupel(pos, n, wer):
    if not isinstance(pos, tuple) or len(pos) != n or not all(isinstance(v, int) for v in pos):
        Fehler.liste.append("%s: Position %r ist kein Tupel aus %d ganzen Zahlen (Firmware 5)" % (wer, pos, n))


class ErsatzBild:
    zeichnungen = 0

    def __init__(self, a):
        self.a = a

    def width(self):
        return 320

    def height(self):
        return 240

    def bytearray(self):
        return bytearray(self.a.tobytes())

    def draw_cross(self, pos, **k):
        _tupel(pos, 2, "draw_cross")
        ErsatzBild.zeichnungen += 1

    def draw_circle(self, pos, **k):
        _tupel(pos, 3, "draw_circle")
        ErsatzBild.zeichnungen += 1

    def draw_line(self, pos, **k):
        _tupel(pos, 4, "draw_line")
        ErsatzBild.zeichnungen += 1

    def draw_rectangle(self, pos, **k):
        _tupel(pos, 4, "draw_rectangle")

    def draw_string(self, pos, text, **k):
        _tupel(pos, 2, "draw_string")
        if not isinstance(text, str):
            Fehler.liste.append("draw_string: Text ist kein str")

    def save(self, pfad, **k):
        with open(pfad, "wb") as f:      # nur damit die Datei da ist (Aufnahme-Test)
            f.write(b"jpg")


class Welt:
    """Uhr, Bilder, K64 und die Leitung dazwischen."""

    def __init__(self, bilder, k64, bed, sw1_ab_ms, verstummen_ab_ms):
        self.bilder = bilder
        self.k64 = k64
        self.bed = bed
        self.jetzt = 0
        self.t_k64 = 0
        self.rx = b""                 # K64 -> Kamera
        self.n = 0
        self.sw1_ab = sw1_ab_ms
        self.verstummen_ab = verstummen_ab_ms
        self.verlauf = []             # (ms, run, esc_us, servo_us) des K64
        self.letzte_S = ""
        self.log = []

    def _k64_bis(self, t):
        while self.t_k64 + 10 <= t:
            self.t_k64 += 10
            self.bed.sw1 = self.sw1_ab <= self.t_k64 < self.sw1_ab + 60
            o = self.k64.tick(self.t_k64, self.bed)
            self.verlauf.append((self.t_k64, o["run"], o["esc_us"], o["servo_us"], o["n_bad_fmt"], o["n_ok"]))
            tx = self.k64.take_tx()
            self.rx += tx
            for z in tx.decode().splitlines():
                if z.startswith("$S"):
                    self.letzte_S = z
            self.log += self.k64.take_log()

    def schnappschuss(self, time=None):
        if self.n >= len(self.bilder):
            raise Ende()
        self.jetzt += BILD_MS
        self._k64_bis(self.jetzt)
        b = ErsatzBild(self.bilder[self.n])
        self.n += 1
        return b

    def schreiben(self, s):
        if self.jetzt < self.verstummen_ab:
            self.k64.rx(s.encode() if isinstance(s, str) else s, self.jetzt)


def module_einsetzen(welt):
    """Ersatz fuer csi, machine, omv, pyb; Uhr fuer main.py."""
    csi = types.ModuleType("csi")
    csi.GRAYSCALE, csi.QVGA = 1, 2

    class CSI:
        def reset(self):
            pass

        def pixformat(self, f):
            pass

        def framesize(self, f):
            pass

        def vflip(self, v):
            pass

        def hmirror(self, v):
            pass

        def snapshot(self, time=None):
            return welt.schnappschuss()
    csi.CSI = CSI
    machine = types.ModuleType("machine")

    class UART:
        def __init__(self, nr, baud=115200):
            pass

        def init(self, *a, **k):
            pass

        def any(self):
            return len(welt.rx)

        def read(self, n):
            d, welt.rx = welt.rx[:n], welt.rx[n:]
            return d

        def write(self, s):
            welt.schreiben(s)
            return len(s)

    class LED:
        def __init__(self, name):
            pass

        def on(self):
            pass

        def off(self):
            pass
    machine.UART, machine.LED = UART, LED
    omv = types.ModuleType("omv")
    omv.debug_mode = lambda: True
    omv.version_string = lambda: "5.0.1 (Test)"
    sys.modules.update({"csi": csi, "machine": machine, "omv": omv})

    uhr = types.SimpleNamespace()
    uhr.ticks_ms = lambda: welt.jetzt
    uhr.ticks_us = lambda: int(_zeit.perf_counter() * 1e6)
    uhr.ticks_diff = lambda a, b: a - b
    uhr.ticks_add = lambda a, b: a + b
    uhr.sleep_ms = lambda ms: None
    return uhr


def bilder_simulation(sekunden, strecke="acht", v=400.0):
    """Gerenderte Bilder einer Fahrt ueber die Strecke (Mittellinie mit leichtem Pendeln), Kamera wie am Auto."""
    from nxpsim.kamera_modell import KameraModell
    from nxpsim.render import KameraRenderer, Licht
    from nxpsim.strecke import Strecke
    km = KameraModell.aus_kalibrierung(os.path.join(REPO, "PC", "Kalibrierung", "kamera_auto.json"))
    st = Strecke.vorlage(strecke)
    rd = KameraRenderer(km, st.welt(seed=3), Licht())
    s0 = getattr(st, "start_s_mm", 0.0) or 0.0
    out = []
    n = int(sekunden * 1000 / BILD_MS)
    for i in range(n):
        s = s0 + i * v * BILD_MS / 1000.0
        X, Y, p = st.punkt(s)
        e = 50.0 * math.sin(2 * math.pi * s / 2500.0)
        de = 50.0 * 2 * math.pi / 2500.0 * math.cos(2 * math.pi * s / 2500.0)
        out.append(rd.render((X + e * math.sin(p), Y - e * math.cos(p), p - math.atan(de))))
    return out


def bilder_aufnahme(ordner, sekunden):
    import pruefe
    a = pruefe.Aufnahme(ordner)
    n = min(a.n, int(sekunden * 1000 / BILD_MS))
    return [a.bild(i) for i in range(n)]


def k64_letzte(welt):
    """Letzte $S-Zeile, die der K64 geschickt hat."""
    return welt.letzte_S


def letzte_L(ausgabe):
    """Letzter Ueberblick im Terminal; UNGUELTIG, wenn dort die Linie fehlt."""
    z = [z for z in ausgabe if "Bilder/s | ok" in z]
    return z[-1] if z and " | ok 0 von" not in z[-1] else "UNGUELTIG"


def main():
    ap = argparse.ArgumentParser(description="Kamera/main.py mit dem echten K64 am PC testen")
    ap.add_argument("--fahrt", help="Aufnahme statt gerenderter Bilder")
    ap.add_argument("--profil", default="schneller", help="Profil aus einstellungen.py (Standard: schneller)")
    ap.add_argument("--sekunden", type=float, default=12.0)
    ap.add_argument("--aufnahme", action="store_true",
                    help="ohne IDE laufen lassen und auf eine Ersatz-SD-Karte aufnehmen (bilder.csv pruefen)")
    ap.add_argument("--halt", type=float, default=0.0, help="HALT (m) im Profil: von selbst anhalten")
    ap.add_argument("--ablehnen", action="store_true", help="mehr Gas im Profil, als der K64 erlaubt: faehrt nicht los")
    a = ap.parse_args()

    from nxpsim.k64 import K64, Bedienung
    import einstellungen as E
    E.PROFIL = a.profil
    E.PROFILE[a.profil] = dict(E.PROFILE[a.profil], HALT=a.halt)      # ohne --halt nie von selbst anhalten
    if a.ablehnen:
        E.PROFILE[a.profil]["GAS"] = 501
    E.MELDEN = True
    print("Bilder %s ..." % ("aus " + a.fahrt if a.fahrt else "aus der Simulation (Acht)"))
    bilder = bilder_aufnahme(a.fahrt, a.sekunden) if a.fahrt else bilder_simulation(a.sekunden)
    k64 = K64(0)
    k64.set_poti_lenkung(True)
    bed = Bedienung(dip=[True, False, False, False], pot1=0.5, pot2=0.5)    # FAHREN, Motor frei, Potis aus
    verstummen = len(bilder) * BILD_MS - 1500             # die letzten 1,5 s schickt die Kamera nichts mehr
    welt = Welt(bilder, k64, bed, sw1_ab_ms=4000, verstummen_ab_ms=verstummen)
    uhr = module_einsetzen(welt)
    import main as kamera_main
    kamera_main.time = uhr
    ausgabe = []                         # was main.py ins Terminal schreibt
    kamera_main.print = lambda *t, **k: (ausgabe.append(" ".join(str(x) for x in t)), print(*t, **k))
    sd = None
    if a.aufnahme:
        import tempfile
        sd = tempfile.mkdtemp(prefix="sd_")
        sys.modules["omv"].debug_mode = lambda: False     # ohne IDE: Aufnahme an
        kamera_main.SD = sd
        kamera_main.AUFNAHME = 2
    t0 = _zeit.perf_counter()
    try:
        kamera_main.run()
    except Ende:
        pass
    dauer = _zeit.perf_counter() - t0

    werte = E.PROFILE[a.profil]
    ok = []

    def pruefe(bed_, text):
        ok.append((bool(bed_), text))
        print("%s %s" % ("ok    " if bed_ else "FEHLER", text))

    print()
    print("%d Bilder in %.1f s am PC, %d Zeichnungen" % (welt.n, dauer, ErsatzBild.zeichnungen))
    if a.ablehnen:
        pruefe(any("Kamera-Wert GAS = 501: abgelehnt" in z for z in welt.log), "K64 lehnt GAS = 501 ab")
        pruefe(any("K64 lehnt GAS = 501 ab" in z for z in ausgabe), "das steht im Terminal der Kamera")
        pruefe(any("K64 nimmt Werte nicht an" in z for z in ausgabe), "Grund 8 in der Zaehlung im Terminal")
        pruefe(all(v[1] != 3 and v[2] == 1000 for v in welt.verlauf), "das Auto faehrt nicht los, Motor bleibt aus")
        n_fehler = sum(1 for b, _ in ok if not b)
        print("\n%d Pruefungen ok, %d Fehler" % (len(ok) - n_fehler, n_fehler))
        return 1 if n_fehler else 0
    uebernommen = [z for z in welt.log if "Kamera-Wert" in z and "abgelehnt" not in z and "nicht" not in z]
    pruefe(any("Kamera-Wert KP = %d" % werte["KP"] in z for z in welt.log) or werte["KP"] == 200,
           "K64 hat KP aus dem Profil uebernommen")
    pruefe(not any("abgelehnt" in z or "unbekannt" in z for z in welt.log), "K64 hat keinen Wert abgelehnt")
    pruefe(len(uebernommen) >= 1, "Log des K64 zeigt die Kamera-Werte (%d Zeilen)" % len(uebernommen))
    letzte = welt.verlauf[-1]
    pruefe(letzte[4] == 0, "keine Formatfehler beim K64 (7 Felder in $L werden verstanden)")
    pruefe(letzte[5] > welt.n * 0.8, "K64 hat %d Nachrichten bekommen" % letzte[5])
    faehrt = [v for v in welt.verlauf if v[1] == 3]
    pruefe(len(faehrt) > 100, "K64 ist gefahren (%d Takte FAEHRT)" % len(faehrt))
    if faehrt:
        esc = sorted(set(v[2] for v in faehrt))
        print("       Gas beim Fahren (us): %d .. %d" % (esc[0], esc[-1]))
        pruefe(esc[-1] <= 1000 + werte["GAS"], "Gas nie ueber GAS = %d" % werte["GAS"])
        voll = [v[2] for v in faehrt if v[0] > faehrt[0][0] + 1500]        # nach der Rampe
        if a.halt:
            pass
        elif werte["GASK"] < werte["GAS"]:
            # Aus einer Aufnahme (--fahrt) kann auch gar keine Kurve dabei sein
            pruefe((a.fahrt or min(voll) < 1000 + werte["GAS"]) and min(voll) >= 1000 + werte["GASK"],
                   "Kurventempo: in Kurven weniger Gas, hoechstens bis GASK (%d .. %d)" % (min(voll), max(voll)))
        else:
            pruefe(min(voll) == max(voll) == 1000 + werte["GAS"], "ohne Kurventempo immer GAS (%d)" % min(voll))
    if a.halt:
        langsam = [v for v in faehrt if v[2] == 1000 + E.GAS_LANGSAM and v[0] > faehrt[0][0] + 1000]
        ende = faehrt[-1][0]
        danach = [v for v in welt.verlauf if v[0] > ende]
        pruefe(ende < verstummen - 500, "haelt von selbst an, bevor die Kamera verstummt (%.1f s nach dem Start)"
               % ((ende - faehrt[0][0]) / 1000.0))
        pruefe(len(langsam) > 50 and langsam[-1][0] == ende, "davor langsam: %.1f s mit Gas %d"
               % (len(langsam) / 100.0, E.GAS_LANGSAM))
        pruefe(danach and all(v[2] == 1000 for v in danach), "danach Motor aus (1000 us)")
        pruefe(any("STOPP" in z and "keine Linie" in z for z in welt.log), "Stoppgrund im K64: keine Linie")
        pruefe(any("Testfahrt zu Ende" in z for z in ausgabe), "Meldung im Terminal: Testfahrt zu Ende")
        pruefe(kamera_main.P.lies_S(k64_letzte(welt)) is not None and "UNGUELTIG" not in letzte_L(ausgabe),
               "danach meldet die Kamera die Linie wieder (neuer Start moeglich)")
    else:
        stopp = [v for v in welt.verlauf if v[0] > verstummen and v[1] != 3]
        pruefe(len(stopp) > 0 and stopp[0][0] - verstummen <= 200, "Not-Stopp, nachdem die Kamera verstummt ist")
    zeit = [z for z in ausgabe if z.startswith("Rechenzeit pro Bild")]
    pruefe(zeit and all("Kantenbild" in z and "Gedaechtnis" in z and "Rest" in z for z in zeit),
           "Rechenzeit mit Stufen im Terminal (%d Zeilen)" % len(zeit))
    if zeit:
        print("       " + zeit[-1])
    if a.aufnahme:
        import csv
        import glob
        dateien = glob.glob(os.path.join(sd, "fahrten", "auto_*", "bilder.csv"))
        pruefe(len(dateien) == 1, "Aufnahme angelegt (bilder.csv)")
        if dateien:
            with open(dateien[0], encoding="utf-8") as f:
                zeilen = list(csv.DictReader(f))
            pruefe(len(zeilen) > 10, "%d Bilder in bilder.csv" % len(zeilen))
            spalten = ("us_kantenbild", "us_suche_bogen", "us_gedaechtnis")
            pruefe(all(all(z.get(s, "").isdigit() for s in spalten) for z in zeilen) and
                   all(None not in z for z in zeilen), "Zeit je Stufe in jeder Zeile, Spalten passen")
            if a.halt:
                n7 = sum(1 for z in zeilen if z["grund"] == "7")
                pruefe(5 <= n7 <= 30, "Grund 7 (Testfahrt zu Ende) in bilder.csv (%d Bilder)" % n7)
        log = open(os.path.join(sd, "kamera_log.txt"), encoding="utf-8").read().splitlines()
        pruefe(any("Aufnahme laeuft" in z for z in log) and not kamera_main.LOG_WARTET,
               "kamera_log.txt vollstaendig (%d Zeilen)" % len(log))
    else:
        pruefe(ErsatzBild.zeichnungen > 0, "fuer die IDE gezeichnet")
    for f in Fehler.liste[:5]:
        pruefe(False, f)
    print("\nLetzte Zeilen im Log des K64:")
    for z in welt.log[-6:]:
        print("   ", z)
    n_fehler = sum(1 for b, _ in ok if not b)
    print("\n%d Pruefungen ok, %d Fehler" % (len(ok) - n_fehler, n_fehler))
    return 1 if n_fehler else 0


if __name__ == "__main__":
    sys.exit(main())
