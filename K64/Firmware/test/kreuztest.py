"""Kreuztest: Nachrichten mit nachricht_L() aus Kamera/main.py bauen, mit dem C-Parser lesen."""
import os, random, subprocess, sys
HIER = os.path.dirname(os.path.abspath(__file__))
for kand in (os.path.join(HIER, "..", "..", "..", "Kamera"), os.path.join(HIER, "..", "kamera")):
    if os.path.exists(os.path.join(kand, "main.py")):
        sys.path.insert(0, kand)
        break
else:
    # Umbau 3.0 (18.12.2026): 1.0 liegt nur noch im Archiv-Release, 3.0 ist noch im Aufbau.
    print("kreuztest uebersprungen: keine Kamera/main.py (3.0 im Aufbau)")
    sys.exit(0)
import main as kam
random.seed(1)
soll, text = [], []
for i in range(5000):
    v = (i & 255, random.choice([0, 1, 3, 5]), random.randint(-2000, 2000), random.randint(-2000, 2000),
         random.randint(-2000, 2000), random.randint(0, 100))
    soll.append(v)
    text.append(kam.nachricht_L(*v))
    if i % 97 == 0:
        text.append("$L,1,1,2,3*00\n")          # kaputte Zeile dazwischen
    if i % 101 == 0:
        text.append("Muell ohne Dollar\n")
exe = os.path.join(HIER, "parse_stdin.exe" if os.name == "nt" else "parse_stdin")
r = subprocess.run([exe], input="".join(text).encode(), capture_output=True)
ist = [tuple(int(x) for x in z.split()) for z in r.stdout.decode().splitlines()]
print(r.stderr.decode().strip())
print("gleich:", ist == soll, "(%d Nachrichten)" % len(ist))
sys.exit(0 if ist == soll else 1)
