"""Ersatz fuer das Kameramodul csi (Test unter MicroPython am PC, nicht auf die Kamera kopieren)."""
import uhr

GRAYSCALE = 1
QVGA = 2


class CSI:
    def reset(self):
        pass

    def pixformat(self, *a):
        pass

    def framesize(self, *a):
        pass

    def vflip(self, *a):
        pass

    def hmirror(self, *a):
        pass

    def snapshot(self, time=None):
        return uhr.naechstes_bild()
