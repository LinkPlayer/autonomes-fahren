# uart_test.py - Verbindungstest Kamera -> K64 OHNE Bildverarbeitung (OpenMV Cam RT1062)
#
# Schickt erfundene Linien-Nachrichten (Sinus), damit am K64 der Servo hin- und herlenkt.
# So pruefen wir Kabel, Baudrate, Protokoll und K64-Firmware, bevor die Bilderkennung fertig ist.
#
# Verkabelung (3,3 V, gemeinsame Masse!):
#   Kamera P4 (UART1 TX)  ->  K64-Board J12 Pin 4 (RX)
#   Kamera P5 (UART1 RX)  <-  K64-Board J12 Pin 5 (TX)
#   Kamera GND            --  K64-Board J12 Pin 1 (GND)
#
# K64: Betriebsart LENKTEST (DIP2 aus, DIP3 an). Erwartet: Servo pendelt alle 4 s
# links/rechts, LED2 am Board leuchtet. Alle 10 s meldet der Test 2 s lang "keine Linie"
# -> LED2 blinkt, der Servo bleibt stehen.
# Im OpenMV-Terminal erscheinen die Statuszeilen des K64 ($S,...).
#
# Servo erst nach dem Kalibrieren (SERVO-KAL) anstecken, der Test lenkt bis an die Anschlaege.
# Ohne Servo zeigen LED2, das RTT-Log und die $S-Zeilen, ob die Verbindung steht.
# Erst die Kamera einschalten, dann den K64. Aus: erst K64, dann Kamera.
# Vorher die Kamera allein pruefen: uart_schleife.py (P4 und P5 verbunden).

import time
from machine import UART

BAUD = 115200
PERIODE_S = 4.0        # eine volle Links-Rechts-Schwingung
AMPLITUDE = 600        # Promille der halben Spurbreite
RATE_HZ = 30           # Nachrichten pro Sekunde (wie spaeter die Kamera)

uart = UART(1, BAUD)
try:
    uart.init(BAUD, bits=8, parity=None, stop=1, timeout=0, rxbuf=512)
except Exception:
    pass


def nachricht_L(seq, flags, nah, mitte, fern, qualitaet):
    """Baut eine Zeile '$L,...*CS\\n' (Protokoll: Kamera/Schnittstelle_Kamera_K64.md)."""
    s = "L,%d,%d,%d,%d,%d,%d" % (seq & 255, flags, nah, mitte, fern, qualitaet)
    cs = 0
    for ch in s:
        cs ^= ord(ch)
    return "$%s*%02X\n" % (s, cs)


# einfache Dreieck-/Sinus-Naeherung ohne math-Modul
def welle(t):
    x = (t % PERIODE_S) / PERIODE_S          # 0..1
    tri = 4 * x - 1 if x < 0.5 else 3 - 4 * x  # -1..1
    return tri * (1.5 - 0.5 * tri * tri)       # weich gemacht (wie Sinus)


print("uart_test: sende $L-Nachrichten mit %d Hz an UART1 (P4)" % RATE_HZ)
seq = 0
rx = b""
t0 = time.ticks_ms()
t_print = t0
gesendet = 0
letzter_status = ""
while True:
    t = time.ticks_diff(time.ticks_ms(), t0) / 1000.0
    v = int(AMPLITUDE * welle(t))
    # jede 10. Sekunde 2 s lang "keine Linie" melden
    gueltig = (int(t) % 10) < 8
    flags = 1 if gueltig else 0
    uart.write(nachricht_L(seq, flags, v // 2, v, v, 90 if gueltig else 0))
    seq += 1
    gesendet += 1

    # Status vom K64 lesen
    n = uart.any()
    if n:
        d = uart.read(n)
        if d:
            rx += d
        while b"\n" in rx:
            zeile, rx = rx.split(b"\n", 1)
            if zeile.startswith(b"$S"):
                letzter_status = zeile.decode()
        if len(rx) > 200:
            rx = b""

    if time.ticks_diff(time.ticks_ms(), t_print) >= 1000:
        t_print = time.ticks_ms()
        print("gesendet: %d  Versatz=%5d  Linie=%s  K64: %s" % (
            gesendet, v, "ja" if gueltig else "NEIN", letzter_status or "(nichts empfangen)"))
        gesendet = 0
    time.sleep_ms(1000 // RATE_HZ)
