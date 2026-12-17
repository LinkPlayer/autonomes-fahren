"""Ersatz fuer machine (UART zum K64, LEDs) beim Test unter MicroPython am PC. Nicht auf die Kamera kopieren."""
import uhr


class UART:
    def __init__(self, *a, **k):
        self.rx = b""
        self.letztes = -1

    def init(self, *a, **k):
        pass

    def write(self, d):
        uhr.gesendet(d)

    def any(self):
        i = uhr.bild_index()
        if i != self.letztes and i < len(uhr.status) and uhr.status[i]:
            self.rx += (uhr.status[i] + "\n").encode()
            self.letztes = i
        return len(self.rx)

    def read(self, k):
        d = self.rx[:k]
        self.rx = self.rx[k:]
        return d


class LED:
    def __init__(self, name):
        self.name = name

    def on(self):
        uhr.led(self.name, 1)

    def off(self):
        uhr.led(self.name, 0)
