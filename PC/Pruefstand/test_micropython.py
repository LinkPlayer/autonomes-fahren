"""Laeuft das Kamera-Programm 3.0 unter echtem MicroPython genauso wie am PC?

Gerechnet wird mit Kamera/kamera_app.py (dasselbe wie in main.py), Bild fuer Bild mit Gedaechtnis, auf Bildern aus der
Simulation (Fahrt ueber die Acht auf eine Kreuzung zu) und wahlweise echten Aufnahmen. Verglichen werden die $L-Zeilen
(nah, mitte, fern, Kruemmung, gueltig) mit normalem Python am PC:
  1. MicroPython am PC (--micropython, auch mehrmals): 64-Bit-Kommazahlen, muss genau gleich sein.
  2. MicroPython am PC mit 32-Bit-Kommazahlen und ulab wie auf der Kamera (--micropython-32, auch mehrmals): Der
     Kreisbogen rechnet dann mit ulab. Kleine Unterschiede durch die 32-Bit-Kommazahlen sind erlaubt (--toleranz).
  3. Nachgebildeter Cortex-M7 (--qemu): MicroPython 1.28 wie auf der Kamera, ARM, 32-Bit-Kommazahlen, Viper als
     ARM-Maschinencode, ohne ulab. Kleine Unterschiede durch die 32-Bit-Kommazahlen sind erlaubt (--toleranz, Promille).
  4. mpy-cross -march=armv7emsp (--mpy-cross): alle Viper-Teile lassen sich fuer den Prozessor der Kamera uebersetzen.

Werkzeuge bauen: PC/Pruefstand/LIESMICH.md. Beispiel:
    python PC/Pruefstand/test_micropython.py --micropython ~/mp/ports/unix/build-standard/micropython \\
        --micropython-32 ~/mp/ports/unix/build-ulab/micropython-ulab \\
        --qemu ~/mp/ports/qemu/build-MPS2_AN500/firmware.elf --mpy-dir ~/mp --mpy-cross ~/mp/mpy-cross/build/mpy-cross \\
        [--sobel-x64 build_sobel/x64/sobel.mpy] [--sobel-arm build_sobel/arm/sobel.mpy] [--aufnahmen ..\\Fahrten]
"""
import argparse
import binascii
import glob
import math
import os
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
KAMERA = os.path.join(REPO, "Kamera")
for _p in (KAMERA, os.path.join(REPO, "PC", "Simulation")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DATEIEN = ("einstellungen.py", "viper.py", "kantenbild.py", "kanten.py", "boden.py", "kamera_geometrie.py",
           "bogen.py", "spur.py", "protokoll.py", "kamera_app.py")

# Laeuft auf allen Zielen gleich: App anlegen, K64 meldet sich (Firmware 3.0, faehrt), dann Bild fuer Bild. Mit dem Profil
# rutschen die Zielpunkte neben die Spurmitte (INNEN_L, INNEN_R, SEITE), so wird auch das verglichen.
VORBEREITEN = """
import einstellungen as E
E.MELDEN = False
import kamera_app, protokoll as P, kantenbild
app = kamera_app.KameraApp("gas_210_aussen")
app.zeile_vom_k64(P._zeile("S,1,0,%d,0,0,1355,1190,730,130,80,0,0" % P.FAEHRT))
print("WEG", kantenbild.ART[0])
import bogen
print("BOGEN", "ulab" if bogen.ulab_an() else "python")
"""
BILD = """
e, z = app.bild(buf, 21)
print("ERG", e.gueltig, e.grund, z[0].strip())
print("SEITE", int(app.spur.innen_mm))
"""


def bilder_simulation(n=10):
    """n aufeinanderfolgende Bilder: Fahrt ueber die Acht auf die Kreuzung zu (Gedaechtnis, Knick, gerade weiter)."""
    from nxpsim.kamera_modell import KameraModell
    from nxpsim.render import KameraRenderer, Licht
    from nxpsim.strecke import Strecke
    km = KameraModell.aus_kalibrierung(os.path.join(REPO, "PC", "Kalibrierung", "kamera_auto.json"))
    st = Strecke.vorlage("acht")
    rd = KameraRenderer(km, st.welt(seed=3), Licht())
    out = []
    for i in range(n):
        s = 2600.0 + i * 8.5 * 3            # 0,4 m/s, jedes dritte Bild
        X, Y, p = st.punkt(s)
        e = 40.0 * math.sin(s / 400.0)
        out.append(bytes(rd.render((X + e * math.sin(p), Y - e * math.cos(p), p)).tobytes()))
    return out


def bilder_aufnahmen(ordner, n=3):
    if not ordner:
        return []
    import cv2
    dateien = sorted(glob.glob(os.path.join(ordner, "*", "t*", "b*.jpg")))
    out = []
    for i in range(n):
        if dateien:
            im = cv2.imread(dateien[(2 * i + 1) * len(dateien) // (2 * n)], cv2.IMREAD_GRAYSCALE)
            if im is not None and im.shape == (240, 320):
                out.append(bytes(im.tobytes()))
    return out


def soll_cpython(bilder):
    """Dasselbe in normalem Python am PC."""
    ns = {}
    exec(VORBEREITEN, ns)
    out = []
    for b in bilder:
        ns["buf"] = bytearray(b)
        e, z = ns["app"].bild(ns["buf"], 21)
        out.append((e.gueltig, e.grund, z[0].strip()))
    return out


def lies_ergebnis(text):
    weg, erg = None, []
    for z in text.splitlines():
        t = z.split(None, 3)
        if t[:1] == ["WEG"]:
            weg = t[1]
        elif t[:1] == ["BOGEN"]:
            print("  Kreisbogen: %s" % t[1])
        elif t[:1] == ["ERG"] and len(t) == 4:
            erg.append((t[1] == "True", int(t[2]), t[3]))
    seite = [int(z.split()[1]) for z in text.splitlines() if z.startswith("SEITE ")]
    if seite:
        print("  Zielpunkte neben der Spurmitte: %d ... %d mm" % (min(seite), max(seite)))
    return weg, erg


def L_werte(zeile):
    """'$L,seq,flags,nah,mitte,fern,q,kr*CS' -> (flags, nah, mitte, fern, kr)"""
    f = zeile.split("*")[0].split(",")
    return int(f[2]), int(f[3]), int(f[4]), int(f[5]), int(f[7]) if len(f) > 7 else 0


def vergleichen(name, soll, ist, toleranz, fehler):
    if len(ist) != len(soll):
        fehler.append("%s: %d statt %d Ergebnisse (Absturz?)" % (name, len(ist), len(soll)))
        return
    gleich, max_d, max_kr = 0, 0, 0
    for k, (s, i) in enumerate(zip(soll, ist)):
        if s == i:
            gleich += 1
            continue
        if s[0] != i[0]:
            fehler.append("%s: Bild %d gueltig %s statt %s (Grund %d statt %d)" % (name, k, i[0], s[0], i[1], s[1]))
            continue
        a, b = L_werte(s[2]), L_werte(i[2])
        d = max(abs(a[j] - b[j]) for j in (1, 2, 3))
        dkr = abs(a[4] - b[4])
        max_d, max_kr = max(max_d, d), max(max_kr, dkr)
        if a[0] != b[0] or d > toleranz or dkr > 10 * toleranz:
            fehler.append("%s: Bild %d weicht ab: %s statt %s" % (name, k, i[2], s[2]))
    print("%s: %d von %d Bildern genau gleich, sonst hoechstens %d Promille (Kruemmung %d 1/km) daneben" % (
        name, gleich, len(soll), max_d, max_kr))


def ziel_unix(micropython, bilder, sobel_x64):
    with tempfile.TemporaryDirectory() as tmp:
        for name in DATEIEN:
            with open(os.path.join(KAMERA, name), "rb") as f, open(os.path.join(tmp, name), "wb") as g:
                g.write(f.read())
        if sobel_x64:
            with open(sobel_x64, "rb") as f, open(os.path.join(tmp, "sobel.mpy"), "wb") as g:
                g.write(f.read())
        for k, b in enumerate(bilder):
            with open(os.path.join(tmp, "b%02d.raw" % k), "wb") as f:
                f.write(b)
        skript = VORBEREITEN + "for k in range(%d):\n    buf = bytearray(open('b%%02d.raw' %% k, 'rb').read())\n" % len(
            bilder) + "".join("    " + z + "\n" for z in BILD.strip().splitlines())
        with open(os.path.join(tmp, "ziel.py"), "w") as f:
            f.write(skript)
        r = subprocess.run([micropython, "-X", "heapsize=8M", "ziel.py"], capture_output=True, text=True, cwd=tmp,
                           timeout=600, env=dict(os.environ, MICROPYPATH=tmp))
        if r.returncode != 0:
            print(r.stdout[-2000:], r.stderr[-2000:])
        return r.stdout + r.stderr


def ziel_qemu(firmware, mpy_dir, bilder, sobel_arm):
    """Im nachgebildeten Cortex-M7: Dateien ueber ein kleines Dateisystem im Speicher, Bilder einzeln (base64)."""
    sys.path.insert(0, os.path.join(mpy_dir, "tools"))
    import pyboard
    dateien = {}
    for name in DATEIEN:
        with open(os.path.join(KAMERA, name), "rb") as f:
            dateien[name] = f.read()
    if sobel_arm:
        with open(sobel_arm, "rb") as f:
            dateien["sobel.mpy"] = f.read()
    einspielen = (
        "import sys, io, vfs, binascii\n"
        "_D = %r\n"
        "class _Datei(io.IOBase):\n"
        "  def __init__(self, b):\n"
        "    self.b = b\n"
        "    self.off = 0\n"
        "  def ioctl(self, req, arg):\n"
        "    return 0 if req == 4 else -1\n"
        "  def readinto(self, buf):\n"
        "    n = min(len(buf), len(self.b) - self.off)\n"
        "    buf[:n] = self.b[self.off:self.off + n]\n"
        "    self.off += n\n"
        "    return n\n"
        "class _FS:\n"
        "  def mount(self, ro, mkfs):\n"
        "    pass\n"
        "  def chdir(self, p):\n"
        "    pass\n"
        "  def stat(self, p):\n"
        "    if p.lstrip('/') in _D:\n"
        "      return (32768, 0, 0, 0, 0, 0, len(_D[p.lstrip('/')]), 0, 0, 0)\n"
        "    raise OSError(2)\n"
        "  def open(self, p, mode):\n"
        "    return _Datei(_D[p.lstrip('/')])\n"
        "vfs.mount(_FS(), '/z')\n"
        "sys.path.insert(0, '/z')\n" % (dateien,))
    geraet = ("execpty:qemu-system-arm -machine mps2-an500 -nographic -monitor null -semihosting "
              "-serial pty -kernel %s" % firmware)
    pyb = pyboard.Pyboard(geraet)
    out = []
    try:
        pyb.enter_raw_repl()
        out.append(pyb.exec_(einspielen, timeout=120).decode())
        out.append(pyb.exec_(VORBEREITEN + "buf = bytearray(76800)\n", timeout=300).decode())
        stueck = 7680                         # Bild in 10 Stuecken: wenig Speicher im nachgebildeten Cortex-M7
        for b in bilder:
            for k in range(0, len(b), stueck):
                pyb.exec_("buf[%d:%d] = binascii.a2b_base64(%r)" % (
                    k, k + stueck, binascii.b2a_base64(b[k:k + stueck]).decode().strip()), timeout=60)
            pyb.exec_("import gc\ngc.collect()", timeout=60)
            out.append(pyb.exec_(BILD, timeout=600).decode())
        pyb.exit_raw_repl()
    except pyboard.PyboardError as ex:
        out.append("FEHLER %r" % (ex,))
    finally:
        pyb.close()
    return "".join(out)


def mpy_cross_pruefen(mpy_cross, fehler):
    """Alle Viper-Teile fuer den Prozessor der Kamera (armv7emsp) uebersetzen."""
    import kanten as KA
    import kantenbild as KB
    quellen = {"sobel_zeilen": KB._SOBEL_SRC, "erste_kante": KA._ERSTE_SRC, "naechste_kante": KA._NAECHSTE_SRC}
    with tempfile.TemporaryDirectory() as tmp:
        for name, src in quellen.items():
            p = os.path.join(tmp, name + ".py")
            with open(p, "w") as f:
                f.write("import micropython\n" + src)
            r = subprocess.run([mpy_cross, "-march=armv7emsp", p], capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(p[:-3] + ".mpy"):
                fehler.append("mpy-cross %s: %s" % (name, (r.stdout + r.stderr).strip()))
    print("mpy-cross -march=armv7emsp: %s uebersetzt" % ", ".join(quellen))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--micropython", action="append", default=[], help="MicroPython am PC (auch mehrmals)")
    ap.add_argument("--micropython-32", action="append", default=[],
                    help="MicroPython am PC mit 32-Bit-Kommazahlen (mit ulab wie die Kamera), auch mehrmals")
    ap.add_argument("--sobel-x64", help="sobel.mpy fuer MicroPython am PC (sonst rechnet Viper)")
    ap.add_argument("--qemu", help="firmware.elf von MicroPython ports/qemu, BOARD=MPS2_AN500")
    ap.add_argument("--mpy-dir", help="MicroPython-Quelltext (fuer tools/pyboard.py)")
    ap.add_argument("--sobel-arm", help="sobel.mpy fuer die Kamera (armv7emsp)")
    ap.add_argument("--mpy-cross", help="mpy-cross (Viper fuer armv7emsp uebersetzen)")
    ap.add_argument("--aufnahmen", help="Ordner mit Aufnahmen (auto_*/t*/b*.jpg), dazu echte Bilder")
    ap.add_argument("--toleranz", type=int, default=20, help="erlaubter Unterschied bei 32 Bit (Promille)")
    a = ap.parse_args()
    import einstellungen as E
    E.MELDEN = False
    bilder = bilder_simulation() + bilder_aufnahmen(a.aufnahmen)
    print("%d Bilder (%d aus der Simulation)" % (len(bilder), 10))
    soll = soll_cpython(bilder)
    print("CPython: %d gueltig, Beispiel %s" % (sum(1 for s in soll if s[0]), soll[0][2]))
    fehler = []
    for mp in a.micropython:
        text = ziel_unix(mp, bilder, a.sobel_x64)
        weg, ist = lies_ergebnis(text)
        print("  Kantenbild-Weg: %s" % weg)
        vergleichen("MicroPython " + os.path.basename(os.path.dirname(mp)), soll, ist, 0, fehler)
    for mp in a.micropython_32:
        text = ziel_unix(mp, bilder, a.sobel_x64)
        weg, ist = lies_ergebnis(text)
        print("  Kantenbild-Weg: %s" % weg)
        vergleichen("MicroPython 32 Bit " + os.path.basename(mp), soll, ist, a.toleranz, fehler)
    if a.qemu:
        text = ziel_qemu(a.qemu, a.mpy_dir, bilder, a.sobel_arm)
        weg, ist = lies_ergebnis(text)
        print("  Kantenbild-Weg: %s" % weg)
        if "FEHLER" in text or "Traceback" in text:
            print(text[-1500:])
        vergleichen("qemu Cortex-M7 (32 Bit)", soll, ist, a.toleranz, fehler)
    if a.mpy_cross:
        mpy_cross_pruefen(a.mpy_cross, fehler)
    for f in fehler:
        print("FEHLER", f)
    print("BESTANDEN" if not fehler else "%d FEHLER" % len(fehler))
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
