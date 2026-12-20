"""Test: Kantenbild 3.0 (Kamera/kantenbild.py) rechnet auf allen Wegen Bit fuer Bit wie Sobel.

Prueft
  1. am PC (normales Python): Weg "python" und "numpy" gegen eine eigene, ganz einfache Rechnung mit den
     3x3-Kernen, auf kuenstlichen Bildern und, wenn vorhanden, auf echten Aufnahmen;
  2. unter MicroPython am PC (--micropython, auch mehrmals): Viper, Python und sobel.mpy (--sobel-x64);
  3. im nachgebildeten Cortex-M7 (--qemu): MicroPython 1.28 wie auf der Kamera, ARM mit 32 Bit, Viper und
     sobel.mpy fuer die Kamera (--sobel-arm). Die Zeiten dort sagen nichts, nur das Ergebnis zaehlt;
  4. mit mpy-cross (--mpy-cross): die Viper-Teile lassen sich fuer den Prozessor der Kamera uebersetzen.
Dazu immer die 1.0-Kantensuche aus Kamera/werkzeuge/kanten_tempo.py (Viper gegen Python).

Aufruf (aus dem Repo-Ordner), Beispiel mit allem:
  python PC/Pruefstand/test_kantenbild.py --aufnahmen ../Fahrten \
      --micropython /pfad/micropython --sobel-x64 /pfad/x64/sobel.mpy \
      --qemu /pfad/micropython/ports/qemu/build-MPS2_AN500/firmware.elf --mpy-dir /pfad/micropython \
      --sobel-arm /pfad/arm/sobel.mpy --mpy-cross /pfad/mpy-cross
Ohne Angaben laeuft nur Teil 1 (und 4, wenn mpy-cross im PATH ist).

sobel.mpy und sein Quelltext gehoeren einem anderen Team und liegen nicht im Repo (Doku/Notizen.md, 19.12.).
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", ".."))
KAMERA = os.path.join(REPO, "Kamera")
TEMPO = os.path.join(KAMERA, "werkzeuge", "kanten_tempo.py")
sys.path.insert(0, KAMERA)

W, H = 320, 240
ZEILENZAHLEN = (15, 30, 60)
SCHWELLEN = (200, 120)

# Dieser Teil laeuft in normalem Python UND in MicroPython (dort als Text uebergeben): Bilder, Zeilen, Pruefsumme.
GEMEINSAM = r'''
def bild(nr):
    """Kuenstliches Graubild 320 x 240: 0 = Spur mit zwei Randlinien und Rauschen, 1 = Streifen und Stoerpixel."""
    buf = bytearray(320 * 240)
    s = 7 + nr
    for y in range(240):
        links = 40 + (240 - y) // 3
        rechts = 280 - (240 - y) // 3
        for x in range(320):
            s = (s * 75 + 74) % 65537
            if nr == 0:
                v = 60 if (links <= x < links + 6 or rechts - 6 < x <= rechts) else 200
                v = v + s % 21 - 10
            else:
                v = 230 - s % 40 if (x // 9) % 3 else 25 + s % 40
                if s % 7 == 0:
                    v = s % 256
            buf[y * 320 + x] = max(0, min(255, v))
    return buf


def zeilen_fuer(n):
    z = []
    for i in range(n):
        y = 230 - (i * 194 + (n - 1) // 2) // (n - 1)
        if y not in z:
            z.append(y)
    return z


def pruefsumme(b):
    a = 1
    c = 0
    for v in b:
        a = (a + v) % 65521
        c = (c + a) % 65521
    return c * 65536 + a


def zeilen_bytes(karte, zeilen):
    return b"".join(bytes(karte[y * 320:(y + 1) * 320]) for y in zeilen)
'''
_ns = {}
exec(GEMEINSAM, _ns)
bild, zeilen_fuer, pruefsumme, zeilen_bytes = (_ns[n] for n in ("bild", "zeilen_fuer", "pruefsumme",
                                                                "zeilen_bytes"))

ZIEL_SKRIPT = r'''
import sys
import kantenbild as K
import viper as V
import einstellungen as E
E.MELDEN = False
print("SYSTEM", sys.implementation.name, sys.implementation.version, getattr(sys.implementation, "_machine", ""))
for weg in ("sobel.mpy", "sobel.mpy band", "viper", "python"):
    print("WEG", weg.replace(" ", "_"), K.waehlen(weg).replace(" ", "_"))
suche10, ist_viper = V.uebersetzen(SUCHE10_SRC, "suche10")
print("SUCHE10", "viper" if ist_viper else "python")
from array import array
for nr in (0, 1):
    buf = bild(nr)
    for n in ZEILENZAHLEN:
        zeilen = zeilen_fuer(n)
        A = K.Band(zeilen)
        for thr in SCHWELLEN:
            for weg in ("sobel.mpy", "sobel.mpy band", "viper", "python"):
                if weg == "python" and n != ZEILENZAHLEN[0]:
                    continue
                if K.waehlen(weg) != weg:
                    continue
                k = K.rechnen(buf, 320, 240, A, thr)
                print("ERG", nr, n, thr, weg.replace(" ", "_"), pruefsumme(zeilen_bytes(k, zeilen)))
        schritt = max(1, 194 // (len(zeilen) - 1))
        out = array("H", [0] * (3 * ((230 - 35) // schritt + 2)))
        m = suche10(buf, 320, 230, 35, schritt, 30, 70, 148, out, 55623333)
        print("SUCHE", nr, n, m, pruefsumme(bytes(out)[:6 * m]))
print("ENDE")
'''


def suche10_src():
    t = open(TEMPO, encoding="utf-8").read()
    m = re.search(r'_SUCHE10_SRC = """(.*?)"""', t, re.S)
    return m.group(1)


def sobel_definition(buf, zeilen, thr):
    """Ganz einfache Rechnung mit den 3x3-Kernen (unabhaengig von kantenbild.py) -> Bytes der Suchzeilen."""
    kx = ((-1, 0, 1), (-2, 0, 2), (-1, 0, 1))
    ky = ((-1, -2, -1), (0, 0, 0), (1, 2, 1))
    out = bytearray()
    for y in zeilen:
        reihe = bytearray(W)
        for x in range(1, W - 1):
            gx = gy = 0
            for j in range(3):
                for i in range(3):
                    p = buf[(y - 1 + j) * W + x - 1 + i]
                    gx += kx[j][i] * p
                    gy += ky[j][i] * p
            reihe[x] = 1 if abs(gx) + abs(gy) >= thr else 0
        out += reihe
    return bytes(out)


def soll_werte():
    """Erwartete Pruefsummen (aus der einfachen Rechnung) und die 1.0-Suche in Python."""
    import viper as V
    import einstellungen as E
    from array import array
    E.MELDEN = False
    suche10, _ = V.uebersetzen(suche10_src(), "suche10")
    erg, suche = {}, {}
    for nr in (0, 1):
        buf = bild(nr)
        for n in ZEILENZAHLEN:
            zeilen = zeilen_fuer(n)
            for thr in SCHWELLEN:
                erg[(nr, n, thr)] = pruefsumme(sobel_definition(buf, zeilen, thr))
            schritt = max(1, 194 // (len(zeilen) - 1))
            out = array("H", [0] * (3 * ((230 - 35) // schritt + 2)))
            m = suche10(buf, 320, 230, 35, schritt, 30, 70, 148, out, 55623333)
            suche[(nr, n)] = (m, pruefsumme(bytes(out)[:6 * m]))
    return erg, suche


def teil1(aufnahmen, fehler):
    """Normales Python: Wege python und numpy gegen die einfache Rechnung."""
    import kantenbild as K
    import einstellungen as E
    E.MELDEN = False
    bilder = [bild(0), bild(1)] + echte_bilder(aufnahmen)
    wege = ["python"] + (["numpy"] if K.np is not None else [])
    n_pruef = 0
    for b in bilder:
        for n in ZEILENZAHLEN:
            zeilen = zeilen_fuer(n)
            A = K.Band(zeilen)
            for thr in SCHWELLEN:
                soll = sobel_definition(b, zeilen, thr)
                for weg in wege:
                    if weg == "python" and n != ZEILENZAHLEN[0]:
                        continue
                    assert K.waehlen(weg) == weg
                    ist = zeilen_bytes(K.rechnen(b, W, H, A, thr), zeilen)
                    n_pruef += 1
                    if ist != soll:
                        fehler.append("Teil 1: %s weicht ab (%d Zeilen, Schwelle %d)" % (weg, n, thr))
    print("Teil 1 (Python, %s): %d Vergleiche, %d Bilder (%d echte)" % ("/".join(wege), n_pruef, len(bilder),
                                                                          len(bilder) - 2))


def echte_bilder(ordner, anzahl=4):
    if not ordner:
        return []
    try:
        import cv2
    except ImportError:
        print("  (kein OpenCV: echte Bilder uebersprungen)")
        return []
    dateien = sorted(glob.glob(os.path.join(ordner, "*", "t*", "b*.jpg")))
    if not dateien:
        return []
    auswahl = [dateien[i * len(dateien) // anzahl] for i in range(anzahl)]
    out = []
    for p in auswahl:
        im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        if im is not None and im.shape == (H, W):
            out.append(bytearray(im.tobytes()))
    return out


def dateien_fuer_ziel(sobel_mpy):
    d = {}
    for name in ("kantenbild.py", "viper.py", "einstellungen.py"):
        d[name] = open(os.path.join(KAMERA, name), "rb").read()
    if sobel_mpy:
        d["sobel.mpy"] = open(sobel_mpy, "rb").read()
    return d


def ziel_text():
    return ("SUCHE10_SRC = %r\nZEILENZAHLEN = %r\nSCHWELLEN = %r\n" % (suche10_src(), ZEILENZAHLEN, SCHWELLEN)
            + GEMEINSAM + ZIEL_SKRIPT)


def auswerten(text, name, erg, suche, mit_sobel, fehler):
    zeilen = text.splitlines()
    if "ENDE" not in zeilen:
        fehler.append("%s: kein ENDE (Absturz?). Letzte Zeilen: %s" % (name, zeilen[-5:]))
        return
    wege = {}
    n_erg = 0
    for z in zeilen:
        t = z.split()
        if t[:1] == ["WEG"]:
            wege[t[1].replace("_", " ")] = t[2].replace("_", " ")
        elif t[:1] == ["ERG"]:
            nr, n, thr = int(t[1]), int(t[2]), int(t[3])
            weg = t[4].replace("_", " ")
            n_erg += 1
            if int(t[-1]) != erg[(nr, n, thr)]:
                fehler.append("%s: %s weicht ab (Bild %d, %d Zeilen, Schwelle %d)" % (name, weg, nr, n, thr))
        elif t[:1] == ["SUCHE"]:
            nr, n, m, s = int(t[1]), int(t[2]), int(t[3]), int(t[4])
            if (m, s) != suche[(nr, n)]:
                fehler.append("%s: 1.0-Suche weicht ab (Bild %d, %d Zeilen)" % (name, nr, n))
    erwartet = ["viper", "python"] + (["sobel.mpy", "sobel.mpy band"] if mit_sobel else [])
    for w in erwartet:
        if wege.get(w) != w:
            fehler.append("%s: Weg %s nicht verfuegbar (%s)" % (name, w, wege.get(w)))
    system = [z for z in zeilen if z.startswith("SYSTEM") or z.startswith("SUCHE10")]
    print("%s: %d Vergleiche; Wege %s; %s" % (name, n_erg, ", ".join(w for w in wege if wege[w] == w),
                                              " | ".join(system)))


def teil2(micropython, sobel_x64, erg, suche, fehler):
    with tempfile.TemporaryDirectory() as tmp:
        for name, inhalt in dateien_fuer_ziel(sobel_x64).items():
            with open(os.path.join(tmp, name), "wb") as f:
                f.write(inhalt)
        skript = os.path.join(tmp, "ziel.py")
        with open(skript, "w") as f:
            f.write(ziel_text())
        env = dict(os.environ, MICROPYPATH=tmp)
        r = subprocess.run([micropython, skript], capture_output=True, text=True, env=env, timeout=600)
        auswerten(r.stdout + r.stderr, "MicroPython " + os.path.basename(micropython), erg, suche,
                  bool(sobel_x64), fehler)


def teil3(firmware, mpy_dir, sobel_arm, erg, suche, fehler):
    """Im nachgebildeten Cortex-M7: Dateien ueber ein kleines Dateisystem im Speicher einspielen."""
    dateien = dateien_fuer_ziel(sobel_arm)
    einspielen = (
        "import sys, io, vfs\n"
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
    with tempfile.TemporaryDirectory() as tmp:
        skript = os.path.join(tmp, "ziel_qemu.py")
        with open(skript, "w") as f:
            f.write(einspielen + ziel_text())
        geraet = ("execpty:qemu-system-arm -machine mps2-an500 -nographic -monitor null -semihosting "
                  "-serial pty -kernel %s" % firmware)
        r = subprocess.run([sys.executable, os.path.join(mpy_dir, "tools", "pyboard.py"), "-d", geraet, skript],
                           capture_output=True, text=True, timeout=1800)
        auswerten(r.stdout + r.stderr, "qemu Cortex-M7", erg, suche, bool(sobel_arm), fehler)


def teil4(mpy_cross, fehler):
    """Viper-Teile fuer den Prozessor der Kamera uebersetzen (armv7emsp)."""
    import kantenbild as K
    quellen = {"sobel_zeilen": K._SOBEL_SRC, "suche10": suche10_src()}
    with tempfile.TemporaryDirectory() as tmp:
        for name, src in quellen.items():
            p = os.path.join(tmp, name + ".py")
            with open(p, "w") as f:
                f.write("import micropython\n" + src)
            r = subprocess.run([mpy_cross, "-march=armv7emsp", p], capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(p[:-3] + ".mpy"):
                fehler.append("mpy-cross %s: %s" % (name, (r.stdout + r.stderr).strip()))
    v = subprocess.run([mpy_cross, "--version"], capture_output=True, text=True).stdout.strip()
    print("Teil 4 (mpy-cross -march=armv7emsp): %s; %s" % (", ".join(quellen), v))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--aufnahmen", help="Ordner mit Aufnahmen (auto_*/t*/b*.jpg), fuer echte Bilder")
    ap.add_argument("--micropython", action="append", default=[], help="MicroPython am PC (auch mehrmals)")
    ap.add_argument("--sobel-x64", help="sobel.mpy fuer den PC (ARCH=x64)")
    ap.add_argument("--qemu", help="firmware.elf von MicroPython ports/qemu, BOARD=MPS2_AN500")
    ap.add_argument("--mpy-dir", help="MicroPython-Quelltext (fuer tools/pyboard.py)")
    ap.add_argument("--sobel-arm", help="sobel.mpy fuer die Kamera (ARCH=armv7emsp)")
    ap.add_argument("--mpy-cross", default=shutil.which("mpy-cross"), help="mpy-cross (MicroPython 1.28)")
    a = ap.parse_args()
    fehler = []
    teil1(a.aufnahmen, fehler)
    erg, suche = soll_werte()
    for mp in a.micropython:
        teil2(mp, a.sobel_x64, erg, suche, fehler)
    if a.qemu:
        teil3(a.qemu, a.mpy_dir, a.sobel_arm, erg, suche, fehler)
    if a.mpy_cross:
        teil4(a.mpy_cross, fehler)
    if fehler:
        print("FEHLER:")
        for f in fehler:
            print("  " + f)
        sys.exit(1)
    print("BESTANDEN")


if __name__ == "__main__":
    main()
