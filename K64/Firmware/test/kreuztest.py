"""Kreuztest: Nachrichten mit Kamera/protokoll.py bauen und mit dem C-Parser des K64 lesen, Antworten des K64
($Q, $S) mit Kamera/protokoll.py lesen. Alles muss gleich herauskommen.

    gcc -std=c99 -I../source -o parse_stdin parse_stdin.c ../source/Car/camproto.c ../source/Car/car_fmt.c
    python kreuztest.py
"""
import os
import random
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HIER, "..", "..", "..", "Kamera")))
import protokoll as P  # noqa: E402

random.seed(1)
soll, text = [], []
namen = ["KP", "KD", "GL", "GAS", "GASK", "KRV", "WN", "WM", "WF", "P1", "P2", "MESS", "PP", "DREH", "VOR", "TEMPO", "LV"]
for i in range(5000):
    if i % 7 == 3:
        name, wert = random.choice(namen), random.randint(-20000, 20000)
        soll.append(("P", name, wert))
        soll.append(("Q", name, wert, wert & 3))
        text.append(P.nachricht_P(name, wert))
        continue
    v = (i & 255, random.choice([0, 1, 3, 5]), random.randint(-2000, 2000), random.randint(-2000, 2000),
         random.randint(-2000, 2000), random.randint(0, 100))
    kr = random.randint(-5000, 5000) if i % 2 else None
    soll.append(("L",) + v + ((1, kr) if kr is not None else (0, 0)))
    text.append(P.nachricht_L(*v, kruemmung=kr))
    if i % 97 == 0:
        text.append("$L,1,1,2,3*00\n")          # kaputte Zeile dazwischen
    if i % 101 == 0:
        text.append("Muell ohne Dollar\n")
soll.append(("S", {"seq": 79, "modus": 3, "zustand": 2, "stopgrund": 7, "lenkung": -84, "servo_us": 1386,
                   "esc_us": 1070, "ubat_cV": 733, "kp_x100": 130, "kd_ms": 80, "glaett_ms": 120, "werte": 11}))
exe = os.path.join(HIER, "parse_stdin.exe" if os.name == "nt" else "parse_stdin")
r = subprocess.run([exe], input="".join(text).encode(), capture_output=True)
ist = []
for z in r.stdout.decode().splitlines():
    art, rest = z[0], z[2:]
    if art == "L":
        ist.append(("L",) + tuple(int(x) for x in rest.split()))
    elif art == "P":
        name, wert = rest.split()
        ist.append(("P", name, int(wert)))
    elif art == "Q":
        q = P.lies_Q(rest)
        ist.append(("Q",) + (q if q else ("?", 0, -1)))
    elif art == "S":
        ist.append(("S", P.lies_S(rest)))
print(r.stderr.decode().strip())
gleich = ist == soll
if not gleich:
    for k, (a, b) in enumerate(zip(ist, soll)):
        if a != b:
            print("erster Unterschied bei", k, ":", a, "statt", b)
            break
print("gleich:", gleich, "(%d Nachrichten)" % len(ist))
sys.exit(0 if gleich else 1)
