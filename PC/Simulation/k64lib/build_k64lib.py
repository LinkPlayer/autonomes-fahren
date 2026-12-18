"""Baut die ECHTE K64-Logik (K64/Firmware/source/Car) als Bibliothek fuer die Simulation.

Aufruf (aus dem Repo-Ordner):
    python PC/Simulation/k64lib/build_k64lib.py

Ergebnis: PC/Simulation/k64lib/bin/carsim_win64.dll (Windows) bzw. carsim_linux64.so (Linux).
Die Simulation baut die Bibliothek auch selbst neu, wenn sich die Firmware geaendert hat
und ein Compiler da ist.

Compiler (der erste, der gefunden wird):
    Umgebungsvariable CC, gcc, clang, cc, oder "python -m ziglang cc".
    Unter Windows am einfachsten:  pip install ziglang
"""
import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HIER, "..", "..", ".."))
FW_SRC = os.path.join(REPO, "K64", "Firmware", "source")
FW_CAR = os.path.join(FW_SRC, "Car")
BIN = os.path.join(HIER, "bin")

FIRMWARE_C = ["car_app.c", "car_logic.c", "controller.c", "camproto.c", "car_fmt.c"]
FIRMWARE_H = ["car_app.h", "car_logic.h", "controller.h", "camproto.h", "car_fmt.h",
              "car_io.h", "car_config.h"]


def quelldateien():
    """Alle Dateien, aus denen die Bibliothek entsteht (fuer den Pruef-Hash)."""
    dateien = [os.path.join(FW_CAR, f) for f in FIRMWARE_C + FIRMWARE_H]
    dateien.append(os.path.join(HIER, "sim_api.c"))
    return dateien


def quell_hash():
    """SHA-1 ueber alle Quellen, Zeilenenden vereinheitlicht (CRLF == LF)."""
    h = hashlib.sha1()
    for pfad in quelldateien():
        h.update(os.path.basename(pfad).encode())
        with open(pfad, "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def lib_name(windows=None):
    if windows is None:
        windows = os.name == "nt"
    if windows:
        return "carsim_win64.dll"
    if sys.platform == "darwin":
        return "carsim_mac.dylib"
    return "carsim_%s64.so" % ("linux" if platform.machine() in ("x86_64", "AMD64") else platform.machine())


def lib_pfad(windows=None):
    return os.path.join(BIN, lib_name(windows))


def finde_compiler():
    if os.environ.get("CC"):
        return os.environ["CC"].split()
    for c in ("gcc", "clang", "cc"):
        if shutil.which(c):
            return [c]
    try:
        import ziglang  # noqa: F401
        return [sys.executable, "-m", "ziglang", "cc"]
    except ImportError:
        return None


def bauen(compiler=None, windows_cross=False, leise=False):
    """Baut die Bibliothek. Rueckgabe: Pfad oder None (Fehlertext wird ausgegeben)."""
    os.makedirs(BIN, exist_ok=True)
    h = quell_hash()
    quellen = [os.path.join(FW_CAR, f) for f in FIRMWARE_C] + [os.path.join(HIER, "sim_api.c")]
    gemeinsam = ["-O2", "-std=c99", "-I", FW_SRC, '-DSIM_SRC_HASH="%s"' % h]

    if windows_cross:
        # Windows-DLL ohne C-Bibliothek, gebaut auf Linux mit clang + lld (so entsteht die
        # mitgelieferte DLL). Keine Abhaengigkeiten, laeuft auf jedem 64-Bit-Windows.
        ausgabe = lib_pfad(windows=True)
        cmd = ["clang", "--target=x86_64-pc-windows-msvc", "-ffreestanding", "-fno-builtin",
               "-nostdlib", "-mno-stack-arg-probe", "-DSIM_FREESTANDING", "-fuse-ld=lld",
               "-shared", "-Wl,/NOENTRY", "-o", ausgabe] + gemeinsam + quellen
    else:
        compiler = compiler or finde_compiler()
        if not compiler:
            print("FEHLER: kein C-Compiler gefunden. Unter Windows: pip install ziglang")
            return None
        ausgabe = lib_pfad()
        cmd = list(compiler) + ["-shared", "-o", ausgabe] + gemeinsam + quellen
        if os.name != "nt":
            cmd.insert(len(compiler), "-fPIC")
    if not leise:
        print("Baue %s (Quell-Hash %s) ..." % (os.path.basename(ausgabe), h))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        print("FEHLER beim Start des Compilers:", e)
        return None
    if r.returncode != 0:
        print("FEHLER beim Bauen:\n" + " ".join(cmd) + "\n" + r.stdout + r.stderr)
        return None
    for nebenprodukt in (".lib", ".exp", ".pdb"):  # Windows-Beiwerk entfernen
        p = os.path.splitext(ausgabe)[0] + nebenprodukt
        if os.path.exists(p):
            os.remove(p)
    with open(ausgabe + ".hash", "w") as f:  # damit die Simulation ohne Laden pruefen kann
        f.write(h + "\n")
    if not leise:
        print("OK:", ausgabe)
    return ausgabe


def gespeicherter_hash(windows=None):
    """Hash, mit dem die vorhandene Bibliothek gebaut wurde (oder None)."""
    try:
        with open(lib_pfad(windows) + ".hash") as f:
            return f.read().strip()
    except OSError:
        return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--windows-cross", action="store_true", help="Windows-DLL auf Linux bauen (clang + lld)")
    ap.add_argument("--hash", action="store_true", help="nur den Quell-Hash ausgeben")
    a = ap.parse_args()
    if a.hash:
        print(quell_hash())
        sys.exit(0)
    sys.exit(0 if bauen(windows_cross=a.windows_cross) else 1)
