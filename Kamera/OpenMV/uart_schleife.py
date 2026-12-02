# uart_schleife.py - Schleifentest nur fuer die Kamera (OpenMV Cam RT1062), ohne K64
#
# Prueft, ob der UART der Kamera funktioniert: Die Kamera schickt Zeilen auf P4 (TX) und liest
# sie auf P5 (RX) wieder ein.
#
# Aufbau: NUR P4 und P5 der Kamera mit einem Jumperkabel verbinden. Sonst nichts anschliessen,
# also nicht gleichzeitig mit dem K64-Board verbinden. Kamera per USB am PC.
# In der OpenMV IDE starten. Erwartet im Terminal jede Sekunde:
#   "10 gesendet, 10 richtig zurueck, 0 falsch  -> ok"
#   NICHTS zurueck -> Kabel steckt nicht auf P4/P5 oder hat keinen Kontakt
#   falsch > 0     -> Wackelkontakt oder Stoerung
#   "vom K64" > 0   -> die Kamera haengt am K64 statt an der Bruecke (dann uart_test.py nehmen)
# Danach das Kabel abziehen und mit uart_test.py die Verbindung zum K64 pruefen.

import time
from machine import UART

BAUD = 115200          # wie CAM_BAUD im K64 (car_config.h)

uart = UART(1, BAUD)   # UART1 = P4 (TX) / P5 (RX), der einzige UART am Stecker der RT1062
try:
    uart.init(BAUD, bits=8, parity=None, stop=1, timeout=0, rxbuf=512)
except Exception:
    pass

print("uart_schleife: P4 und P5 mit einem Kabel verbinden, dann kommen die Zeilen zurueck")
nr = 0
gesendet = 0
richtig = 0
falsch = 0
vom_k64 = 0
rx = b""
t_print = time.ticks_ms()
while True:
    erwartet = "Test %d" % nr
    uart.write(erwartet + "\n")
    gesendet += 1
    nr += 1
    time.sleep_ms(100)

    n = uart.any()
    if n:
        d = uart.read(n)
        if d:
            rx += d
    while b"\n" in rx:
        zeile, rx = rx.split(b"\n", 1)
        if zeile == erwartet.encode():
            richtig += 1
        elif zeile.startswith(b"$S"):
            vom_k64 += 1          # Statuszeile des K64: Kamera haengt am Board
        else:
            falsch += 1
    if len(rx) > 200:          # Muell ohne Zeilenende
        rx = b""
        falsch += 1

    if time.ticks_diff(time.ticks_ms(), t_print) >= 1000:
        t_print = time.ticks_ms()
        if vom_k64 > 0 and richtig == 0:
            urteil = "Statuszeilen vom K64 kommen an: Kamera haengt am K64. Dafuer uart_test.py nehmen"
        elif richtig == 0 and falsch == 0:
            urteil = "NICHTS zurueck: Kabel P4-P5 pruefen"
        elif falsch == 0 and richtig == gesendet:
            urteil = "ok"
        else:
            urteil = "Fehler: Wackelkontakt oder Stoerung?"
        print("%d gesendet, %d richtig zurueck, %d falsch, %d vom K64  -> %s" % (
            gesendet, richtig, falsch, vom_k64, urteil))
        gesendet = 0
        richtig = 0
        falsch = 0
        vom_k64 = 0
