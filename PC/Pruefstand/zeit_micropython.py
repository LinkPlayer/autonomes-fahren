"""Rechenzeit und Speicher des Kamera-Programms 3.0 unter MicroPython am PC messen, Stufe fuer Stufe.

Auf der Kamera kostet vor allem jede neue Kommazahl Zeit (Speicher holen und aufraeumen). Am PC sieht man unter
MicroPython, welche Stufe wie viel Zeit braucht und wie viel Speicher sie sich pro Bild holt. Die Zeiten sind am PC
viel kleiner (Kamera grob 30- bis 40-mal langsamer), das Verhaeltnis der Stufen passt aber ungefaehr.

Ablauf: aufeinanderfolgende Bilder einer Aufnahme (mit dt, Gas und Servo aus bilder.csv) durch kamera_app.KameraApp,
wie in main.py. Ausgabe: Mittel und Maximum pro Bild, dann je Stufe ms pro Bild und Byte pro Bild.

    python PC/Pruefstand/zeit_micropython.py --micropython ~/mp/ports/unix/build-standard/micropython \\
        --aufnahme ..\\Fahrten\\auto_1812_004 [--von 300 --anzahl 300] [--sobel-x64 build_sobel/x64/sobel.mpy]
Mit 32-Bit-Kommazahlen und ulab wie auf der Kamera: MicroPython mit ulab bauen (PC/Pruefstand/LIESMICH.md).
"""
import argparse
import csv
import os
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
KAMERA = os.path.join(REPO, "Kamera")
sys.path.insert(0, HIER)
sys.path.insert(0, KAMERA)

DATEIEN = ("einstellungen.py", "viper.py", "kantenbild.py", "kanten.py", "boden.py", "kamera_geometrie.py",
           "bogen.py", "spur.py", "protokoll.py", "kamera_app.py")

# Laeuft unter MicroPython. Jede Stufe wird umwickelt: Zeit (ticks_us) und neuer Speicher (gc.mem_alloc, gc aus).
SKRIPT = r"""
import sys, time, gc
import einstellungen as E
E.MELDEN = False
import kamera_app, spur, bogen, kanten, kantenbild
modus = sys.argv[1]
T = {}
def wrap(obj, name, key):
    f = getattr(obj, name)
    def w(*a, **k):
        if modus == "speicher":
            m0 = gc.mem_alloc()
            r = f(*a, **k)
            d = gc.mem_alloc() - m0
        else:
            t = time.ticks_us()
            r = f(*a, **k)
            d = time.ticks_diff(time.ticks_us(), t)
        s = T.get(key)
        if s is None:
            T[key] = [d, 1]
        else:
            s[0] += d
            s[1] += 1
        return r
    setattr(obj, name, w)
buf = bytearray(320 * 240)
app = kamera_app.KameraApp()
if modus != "gesamt":
    for o, n, k in ((kamera_app.KameraApp, "bild", "1 alles (app.bild)"), (kantenbild, "rechnen", "2 Kantenbild"),
                    (kanten.Kanten, "fenster", "3 Fenstersuche"), (kanten.Kanten, "start", "3 Startsuche"),
                    (bogen, "auswerten", "4 auswerten (ganz)"), (bogen, "bodenpunkte", "4a bodenpunkte"),
                    (bogen, "kette", "4b kette"), (bogen, "knick", "4c knick"), (bogen, "mittelpunkte", "4d mittelpunkte"),
                    (bogen, "bogen_fit", "4e bogen_fit"), (spur.Spur, "vorhersage", "5 vorhersage"),
                    (spur.Spur, "merken", "6 merken"), (spur.Spur, "bewegen", "7 bewegen")):
        wrap(o, n, k)
takt = [z.split(";", 1) for z in open("takt.txt").read().split("\n") if z]
f = open("bilder.u8", "rb")
n, gesamt, maxi = 0, 0, 0
for dt, st in takt:
    f.readinto(buf)
    if st.startswith("$S"):
        try:
            app.zeile_vom_k64(st)
        except Exception:
            pass
    if modus == "speicher":
        gc.collect()
        gc.disable()
    t = time.ticks_us()
    app.bild(buf, int(dt))
    d = time.ticks_diff(time.ticks_us(), t)
    if modus == "speicher":
        gc.enable()
    n += 1
    gesamt += d
    maxi = max(maxi, d)
print("BILDER", n, gesamt / n / 1000.0, maxi / 1000.0, "ulab" if bogen.ulab_an() else "python")
for k in sorted(T):
    print("STUFE", modus, k.replace(" ", "_"), T[k][0] / n, T[k][1] / n)
"""


def bilder_holen(ordner, von, anzahl, ziel):
    import pruefe
    a = pruefe.Aufnahme(ordner)
    with open(os.path.join(ordner, "bilder.csv"), encoding="utf-8", errors="replace") as f:
        zeilen = list(csv.DictReader(f))
    bis = min(a.n, von + anzahl)
    with open(os.path.join(ziel, "bilder.u8"), "wb") as fb, open(os.path.join(ziel, "takt.txt"), "w") as ft:
        for i in range(von, bis):
            fb.write(a.bild(i).tobytes())
            dt = int(a.t_ms[i] - a.t_ms[i - 1]) if i > 0 else 21
            ft.write("%d;%s\n" % (dt, zeilen[i].get("k64_status") or ""))
    return bis - von


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--micropython", required=True, help="MicroPython am PC (unix-Port)")
    ap.add_argument("--aufnahme", required=True, help="Ordner einer Aufnahme (auto_...)")
    ap.add_argument("--von", type=int, default=0)
    ap.add_argument("--anzahl", type=int, default=300)
    ap.add_argument("--sobel-x64", help="sobel.mpy fuer MicroPython am PC (sonst rechnet Viper)")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        for name in DATEIEN:
            with open(os.path.join(KAMERA, name), "rb") as f, open(os.path.join(tmp, name), "wb") as g:
                g.write(f.read())
        if a.sobel_x64:
            with open(a.sobel_x64, "rb") as f, open(os.path.join(tmp, "sobel.mpy"), "wb") as g:
                g.write(f.read())
        with open(os.path.join(tmp, "zeit.py"), "w") as f:
            f.write(SKRIPT)
        n = bilder_holen(a.aufnahme, a.von, a.anzahl, tmp)
        print("%d Bilder aus %s (ab %d)" % (n, os.path.basename(os.path.normpath(a.aufnahme)), a.von))
        stufen = {}
        for modus in ("gesamt", "zeit", "speicher"):
            r = subprocess.run([a.micropython, "-X", "heapsize=16M", "zeit.py", modus], capture_output=True, text=True,
                               cwd=tmp, timeout=1800, env=dict(os.environ, MICROPYPATH=tmp))
            if r.returncode != 0:
                print(r.stdout[-1500:], r.stderr[-1500:])
                return 1
            for z in r.stdout.splitlines():
                t = z.split()
                if t[:1] == ["BILDER"] and modus == "gesamt":
                    print("Ohne Messung je Stufe: im Mittel %.2f ms pro Bild, hoechstens %.2f ms (Kreisbogen: %s)" % (
                        float(t[2]), float(t[3]), t[4]))
                elif t[:1] == ["STUFE"]:
                    stufen.setdefault(t[2], {})[t[1]] = (float(t[3]), float(t[4]))
        print("%-22s %10s %12s %10s" % ("Stufe", "ms/Bild", "Byte/Bild", "Aufrufe"))
        for k in sorted(stufen):
            z, s = stufen[k].get("zeit", (0, 0)), stufen[k].get("speicher", (0, 0))
            print("%-22s %10.3f %12.0f %10.1f" % (k.replace("_", " "), z[0] / 1000.0, s[0], z[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
