"""Test der Kamera-Dateien unter echtem MicroPython (so nah an der Kamera, wie es am PC geht).

Der PC-Test test_main_v2.py laeuft unter CPython: Kommazahlen mit 64 Bit, alle Bibliotheken da. Die Kamera hat
MicroPython mit 32-Bit-Kommazahlen und weniger Funktionen. Dieser Test laesst den Ordner Version2/auf_die_kamera (2.1)
unter dem Unix-Port von MicroPython laufen, gebaut mit 32-Bit-Kommazahlen wie die Kamera, auf den Bildern einer
Aufnahme. Kamera, UART und LEDs sind Ersatzmodule (Ordner micropython/). sobel.mpy gibt es hier nicht: das Kantenbild
rechnet der eigene Ersatz (Viper), wie auf einer Kamera ohne sobel.mpy. Geprueft wird:
  - laeuft ohne Fehler (fehlende Funktionen, Viper, Speicher), sendet pro Bild eine $L-Nachricht
  - Abweichung zu CPython (test_main_v2.py) durch die 32-Bit-Kommazahlen
  - LEDs: gruen bei gueltig, rot bei ungueltig, ab dem ersten Bild
  - alle Viper-Funktionen lassen sich fuer den ARM-Prozessor der Kamera uebersetzen (mpy-cross)
  - Rechenzeit pro Bild unter MicroPython am PC und Speicherbedarf

MicroPython bauen (einmal, ca. 2 Minuten):
  git clone --depth 1 --branch v1.26.1 https://github.com/micropython/micropython.git
  make -C micropython/mpy-cross
  make -C micropython/ports/unix VARIANT=standard FROZEN_MANIFEST= MICROPY_PY_BTREE=0 MICROPY_PY_SSL=0 \\
       MICROPY_PY_FFI=0 MICROPY_USE_READLINE=0 CFLAGS_EXTRA="-DMICROPY_FLOAT_IMPL=MICROPY_FLOAT_IMPL_FLOAT"
  -> micropython/ports/unix/build-standard/micropython (Pfad mit --micropython angeben)

Aufruf: python test_micropython.py --micropython /pfad/micropython [--aufnahme /tmp/karte/auto_005] [--bilder 300]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import test_main_v2 as T  # noqa: E402

ERSATZ = os.path.join(HIER, "micropython")


def ordner_bauen(basis, art):
    """Dateien wie auf der Karte plus Ersatzmodule. art: "fahren" oder "ohne_v2" (v2.py fehlt)."""
    ordner = tempfile.mkdtemp(prefix="mp_%s_" % art, dir=basis)
    for n in os.listdir(T.AUF_DIE_KAMERA):
        if n.endswith(".py") and not (art == "ohne_v2" and n == "v2.py"):
            shutil.copy(os.path.join(T.AUF_DIE_KAMERA, n), os.path.join(ordner, n))
    for n in os.listdir(ERSATZ):
        if n.endswith(".py"):
            shutil.copy(os.path.join(ERSATZ, n), os.path.join(ordner, n))
    return ordner


def mp_lauf(mp, ordner, art, bilder_datei, n, status_datei, heap, ide):
    aus = os.path.join(ordner, "ergebnis.txt")
    cmd = [mp, "-X", "heapsize=%s" % heap, os.path.join(ordner, "lauf.py"), ordner, art, bilder_datei, str(n),
           status_datei, aus] + (["ide"] if ide else [])
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, cwd=ordner)
    dauer = time.time() - t0
    nachrichten, leds, zeiten, notizen = [], [], [], []
    if os.path.exists(aus):
        for z in open(aus):
            teile = z.rstrip("\n").split(" ", 2)
            if teile[0] == "L":
                nachrichten.append((int(teile[1]), teile[2]))
            elif teile[0] == "LED":
                i, rest = teile[1], teile[2].split()
                leds.append((int(i), rest[0], int(rest[1])))
            elif teile[0] == "T":
                w = teile[2].split()
                zeiten.append((int(teile[1]), int(w[0]), int(w[1])))
            elif teile[0] == "N":
                notizen.append(z[2:].strip())
    return {"nachrichten": nachrichten, "leds": leds, "zeiten": zeiten, "notizen": notizen, "stdout": p.stdout,
            "stderr": p.stderr, "rc": p.returncode, "dauer": dauer}


def werte(nachrichten):
    """$L,seq,flags,a,b,c,q*CS -> Array (flags, a, b, c, q) je Bild."""
    w = []
    for _i, d in nachrichten:
        kern = d.strip()[1:].split("*")[0].split(",")
        w.append([float(x) for x in kern[2:]])
    return np.array(w, float)


def led_pruefen(erg):
    """Leuchtet nach jedem Bild genau die richtige LED (gruen = gueltig, rot = ungueltig)?"""
    zustand = {}
    ereignisse = {}
    for i, name, an in erg["leds"]:
        ereignisse.setdefault(i, []).append((name, an))
    falsch = 0
    ohne = 0
    for i, d in erg["nachrichten"]:
        for name, an in ereignisse.get(i, []):
            zustand[name] = an
        flags = int(d.strip()[1:].split("*")[0].split(",")[2])
        g, r = zustand.get("LED_GREEN"), zustand.get("LED_RED")
        if g is None and r is None:
            ohne += 1
        elif (flags & 1) != (g == 1) or (flags & 1) == (r == 1):
            falsch += 1
    return falsch, ohne


def viper_fuer_arm(mpy_cross):
    """Alle Viper-Funktionen von 2.1 mit mpy-cross fuer den Prozessor der Kamera (Cortex-M7, 32 Bit) uebersetzen.
    Am PC (64 Bit) faellt manches nicht auf: z. B. ist 1 << 30 auf der Kamera keine kleine Zahl, Viper bricht dann
    mit ViperTypeError ab (18.12.). -> Liste der Fehler (leer = gut)."""
    import subprocess
    import tempfile
    sys.path.insert(0, T.KAMERA_2)
    try:
        import kantenbild as KB2
        import kantensuche as KS2
        import spurmodell as SM2
        import v2 as V2
    finally:
        sys.path.remove(T.KAMERA_2)         # sonst findet der CPython-Lauf "ohne_v2" diese v2.py
        for name in ("v2", "kantenbild", "kantensuche", "spurmodell", "boden", "geometrie_tabelle"):
            sys.modules.pop(name, None)
    quellen = {"sammeln": SM2._SAMMELN_SRC, "naechster": SM2._NAECHSTER_SRC, "fenster": KS2._FENSTER_SRC,
               "zus": V2._ZUS_SRC, "suche": KS2._SUCHE_SRC, "start": KS2._START_SRC, "seiten": KS2._SEITEN_SRC,
               "sobel": KB2._SOBEL_SRC}
    fehler = []
    with tempfile.TemporaryDirectory() as d:
        for name, src in sorted(quellen.items()):
            q = os.path.join(d, name + ".py")
            with open(q, "w") as f:
                f.write("import micropython\n" + src)
            for arch in ("armv7emsp", "armv7emdp"):
                p = subprocess.run([mpy_cross, "-march=" + arch, "-o", os.path.join(d, name + "_" + arch + ".mpy"), q],
                                   capture_output=True, text=True)
                if p.returncode != 0:
                    fehler.append("%s (%s): %s" % (name, arch, (p.stdout + p.stderr).strip().splitlines()[-1]))
    return fehler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--micropython", default=os.environ.get("MICROPYTHON", "/tmp/mp32"))
    ap.add_argument("--mpy-cross", default=os.environ.get("MPY_CROSS", "/tmp/mp/mpy-cross/build/mpy-cross"),
                    help="mpy-cross von MicroPython: prueft die Viper-Funktionen fuer den ARM-Prozessor der Kamera")
    ap.add_argument("--aufnahme", default="/tmp/karte/auto_005")
    ap.add_argument("--von", type=int, default=150)
    ap.add_argument("--bilder", type=int, default=300)
    ap.add_argument("--heap", default="2M", help="Heap fuer MicroPython (64 Bit am PC braucht mehr als die Kamera)")
    ap.add_argument("--arten", default="fahren,ohne_v2")
    a = ap.parse_args()
    if not os.path.exists(a.micropython):
        print("MicroPython nicht gefunden (%s), siehe Anleitung oben in dieser Datei" % a.micropython)
        return 2
    arm_ok = True
    if os.path.exists(a.mpy_cross):
        f = viper_fuer_arm(a.mpy_cross)
        arm_ok = not f
        print("Viper fuer ARM (mpy-cross): " + ("alle uebersetzbar" if arm_ok else "FEHLER: " + "; ".join(f)))
    else:
        print("Viper fuer ARM nicht geprueft: mpy-cross fehlt (%s; make -C micropython/mpy-cross)" % a.mpy_cross)
    A = T.Aufnahme(a.aufnahme)
    idx = [i for i in A.indizes if i >= a.von][:a.bilder]
    bilder, status = [], []
    for i in idx:
        b = A.bild(i)
        if b is None:
            continue
        bilder.append(np.ascontiguousarray(b, dtype=np.uint8))
        status.append(A.zeilen[i].get("k64_status", ""))
    basis = tempfile.mkdtemp(prefix="test_micropython_")
    bilder_datei = os.path.join(basis, "bilder.u8")
    with open(bilder_datei, "wb") as f:
        for b in bilder:
            assert b.shape == (240, 320)
            f.write(b.tobytes())
    status_datei = os.path.join(basis, "status.txt")
    with open(status_datei, "w") as f:
        for s in status:
            f.write(s.replace("\n", "") + "\n")

    sys.path.insert(0, os.path.join(T.REPO, "Version2"))
    import auf_die_kamera_bauen
    v = auf_die_kamera_bauen.veraltet()
    ok = not v
    print("Ordner auf_die_kamera:", "aktuell" if not v else "VERALTET (%s)" % ", ".join(v))
    print("MicroPython:", subprocess.run([a.micropython, "-c", "import sys; print(sys.version); "
                                          "print('32-Bit-Float:', 16777217.0 == 16777216.0)"],
                                         capture_output=True, text=True).stdout.replace("\n", " "))

    T.zeit_ersetzen()
    mp_zeit = {}
    for art in a.arten.split(","):
        ordner = ordner_bauen(basis, art)
        erg = mp_lauf(a.micropython, ordner, art, bilder_datei, len(bilder), status_datei, a.heap, ide=False)
        fehler = [n for n in erg["notizen"] if n.startswith("FEHLER")]
        ende = "ENDE" in erg["notizen"]
        w_mp = werte(erg["nachrichten"])
        # dasselbe unter CPython (64 Bit)
        gesendet, _dauer, _z = T.lauf(bilder, status, art, basis)
        w_py = werte([(i, d.decode() if isinstance(d, (bytes, bytearray)) else d) for i, d in gesendet])
        n = min(len(w_mp), len(w_py))
        gl_flags = int(np.sum(w_mp[:n, 0] == w_py[:n, 0])) if n else 0
        dw = np.abs(w_mp[:n, 1:4] - w_py[:n, 1:4]) if n else np.zeros((1, 3))
        g_mp = int(np.sum(w_mp[:, 0].astype(int) & 1)) if len(w_mp) else 0
        led_falsch, led_ohne = led_pruefen(erg)
        z = np.array([t[1] for t in erg["zeiten"][5:]], float) / 1000.0
        mem = max([t[2] for t in erg["zeiten"]] or [0])
        mp_zeit[art] = float(np.median(z)) if len(z) else float("nan")
        print("\n== %s ==" % art)
        print("  MicroPython: %s, %d Nachrichten (CPython %d), gueltig %d" % (
            "ohne Fehler bis zum letzten Bild" if ende and not fehler else "ABBRUCH", len(w_mp), len(w_py), g_mp))
        for f in fehler:
            print("  " + f)
        if erg["rc"] != 0 and not fehler:
            print("  Rueckgabe %d: %s" % (erg["rc"], erg["stderr"][-800:]))
        print("  gleiche Flags wie CPython: %d von %d Bildern; Abweichung der Werte: Mittel %.2f, groesste %.0f "
              "(nah/mitte/fern, Einheit wie im $L)" % (gl_flags, n, float(np.mean(dw)), float(np.max(dw))))
        print("  LEDs: %d Bilder mit falscher LED, %d Bilder ganz ohne LED" % (led_falsch, led_ohne))
        print("  Rechenzeit unter MicroPython am PC: Median %.1f ms pro Bild, 90 %%: %.1f ms; Heap belegt bis %d kB "
              "(64 Bit)" % (mp_zeit[art], float(np.percentile(z, 90)) if len(z) else float("nan"), mem // 1024))
        zeilen = [s for s in erg["stdout"].splitlines() if "Rechenzeit" in s or "Viper" in s or "Version" in s
                  or "WARN" in s or "nicht" in s]
        for s in zeilen[:4]:
            print("  | " + s)
        ok = ok and ende and not fehler and len(w_mp) >= len(bilder) - 1 and led_falsch == 0 and led_ohne == 0
        if art == "fahren":
            ok = ok and g_mp > 0.9 * len(w_mp) and gl_flags >= 0.95 * n
        if art == "ohne_v2":
            ok = ok and g_mp == 0
    ok = ok and arm_ok
    print("\nBESTANDEN" if ok else "\nNICHT BESTANDEN")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
