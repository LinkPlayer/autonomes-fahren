# uart_diagnose.py - Fehlersuche am UART der Kamera (OpenMV Cam RT1062)
#
# Aufbau: NUR P4 und P5 der Kamera mit einem Jumperkabel verbinden. Sonst nichts anschliessen,
# P4/P5 auch NICHT auf 3,3 V oder GND legen (P4 ist ein Ausgang).
# In der OpenMV IDE starten und die Ausgabe im Terminal lesen. Das Skript laeuft einmal durch:
#   A. UART(1) ganz einfach (ohne init): kommt "hallo" zurueck?
#   B. UART(1) wie in uart_test.py (mit init(..., timeout=0, rxbuf=512)): kommt es zurueck?
#   C. Kabel ohne UART: P4 als Schaltausgang, P5 als Eingang. Folgt P5 dem P4?
# Am Ende steht, was das Ergebnis bedeutet.

import time
from machine import Pin, UART

BAUD = 115200
TEXT = b"hallo 123\n"


def uart_probe(mit_init):
    try:
        u = UART(1, BAUD)
    except Exception as e:
        print("  UART(1) laesst sich nicht anlegen:", e)
        return False
    if mit_init:
        try:
            u.init(BAUD, bits=8, parity=None, stop=1, timeout=0, rxbuf=512)
            print("  init ok")
        except Exception as e:
            print("  init-Fehler:", e)
    print("  ", u)
    time.sleep_ms(20)
    while u.any():          # alten Kram verwerfen
        u.read()
    u.write(TEXT)
    time.sleep_ms(50)
    d = u.read(u.any() or 1) if u.any() else None
    print("  gesendet:", TEXT, " zurueck:", d)
    return d == TEXT


print("=== A. UART(1) ohne Zusatzeinstellungen ===")
a = uart_probe(False)
print("  ->", "OK" if a else "nichts zurueck")

print("=== B. UART(1) mit init wie in uart_test.py ===")
b = uart_probe(True)
print("  ->", "OK" if b else "nichts zurueck")

print("=== C. Kabel P4 -> P5 ohne UART ===")
c = False
try:
    aus = Pin("P4", Pin.OUT)
    ein = Pin("P5", Pin.IN, Pin.PULL_UP)
    treffer = 0
    for i in range(10):
        soll = i & 1
        aus.value(soll)
        time.sleep_ms(5)
        if ein.value() == soll:
            treffer += 1
    aus.value(1)
    print("  P5 folgt P4: %d von 10" % treffer)
    c = treffer == 10
    print("  ->", "OK, P4 und P5 sind verbunden" if c else "P5 folgt NICHT (5 von 10 = keine Verbindung)")
except Exception as e:
    print("  Pin-Fehler:", e)

print("=== Ergebnis ===")
if a and b:
    print("UART auf P4/P5 funktioniert. Fehler liegt woanders (Kabel zum K64, Skript).")
elif a and not b:
    print("UART geht nur OHNE init(...). -> Die init-Zeile in unseren Skripten ist das Problem.")
elif c:
    print("Kabel P4-P5 ist ok, aber der UART kommt nicht zurueck.")
    print("-> UART(1) liegt in dieser Firmware nicht auf P4/P5 oder ist anders eingestellt.")
else:
    print("Kabel P4-P5 verbindet nicht. -> Falsche Pins (Beschriftung auf der Kamera pruefen)")
    print("   oder Kabel/Kontakt kaputt (anderes Jumperkabel probieren).")
print("Bitte die ganze Ausgabe oben an Claude schicken.")
