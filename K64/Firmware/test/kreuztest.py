"""Kreuztest: Nachrichten mit der Funktion aus kamera/main.py bauen, mit dem C-Parser lesen."""
import os, random, subprocess, sys
HIER = os.path.dirname(os.path.abspath(__file__))
for kand in (os.path.join(HIER, "..", "..", "..", "Kamera", "OpenMV"), os.path.join(HIER, "..", "kamera")):
    if os.path.exists(os.path.join(kand, "main.py")):
        sys.path.insert(0, kand)
        break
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
