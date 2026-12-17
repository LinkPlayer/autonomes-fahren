"""Steuerung fuer den Test unter echtem MicroPython am PC (Unix-Port, 32-Bit-Float wie die Kamera).

Liefert die Bilder einer Aufnahme an das Ersatz-Kameramodul (csi.py), den $S-Status an das Ersatz-UART
(machine.py), eine simulierte Uhr (BILD_MS pro Bild) und sammelt, was die Kamera sendet und welche LED leuchtet.
Wird von lauf.py benutzt; nicht auf die Kamera kopieren.
"""
import gc
import time as echt     # die echte Uhr, nur zum Messen der Rechenzeit (vor dem Ersetzen geladen)

BILD_MS = 22
W, H = 320, 240
IDE = False             # omv.debug_mode()

t_us = 0
_nr = -1                # Zahl der snapshot()-Aufrufe - 1
_datei = None
_anzahl = 0
_puffer = None
status = []
_aus = None
_t_zurueck = None
_led = {}


class Ende(Exception):
    pass


def start(bilder_datei, anzahl, status_datei, aus_datei):
    global _datei, _anzahl, _puffer, status, _aus
    _datei = open(bilder_datei, "rb")
    _anzahl = anzahl
    _puffer = bytearray(W * H)
    status = [z.rstrip("\n") for z in open(status_datei)]
    _aus = open(aus_datei, "w")


def bild_index():
    return _nr - 1 if _nr > 0 else 0          # das erste Bild holen kamera_start() und run() (wie test_main_v2)


def naechstes_bild():
    global t_us, _nr, _t_zurueck
    jetzt = echt.ticks_us()
    if _t_zurueck is not None:
        _aus.write("T %d %d %d\n" % (bild_index(), echt.ticks_diff(jetzt, _t_zurueck), gc.mem_alloc()))
    _nr += 1
    t_us += BILD_MS * 1000
    i = bild_index()
    if i >= _anzahl:
        raise Ende()
    _datei.seek(i * W * H)
    _datei.readinto(_puffer)
    _t_zurueck = echt.ticks_us()
    return Bild(_puffer)


def gesendet(d):
    if isinstance(d, (bytes, bytearray)):
        d = d.decode()
    _aus.write("L %d %s\n" % (bild_index(), d.strip()))


def led(name, an):
    if _led.get(name) != an:
        _led[name] = an
        _aus.write("LED %d %s %d\n" % (bild_index(), name, an))


def notiz(text):
    _aus.write("N %s\n" % text)


def schliessen():
    if _aus:
        _aus.close()


class Bild:
    def __init__(self, buf):
        self.buf = buf

    def bytearray(self):
        return self.buf

    def width(self):
        return W

    def height(self):
        return H

    def set_pixel(self, *a, **k):
        pass

    def draw_line(self, *a, **k):
        pass

    def draw_rectangle(self, *a, **k):
        pass

    def save(self, *a, **k):
        pass
