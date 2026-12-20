#!/bin/sh
# sobel.mpy aus dem Quelltext des anderen Teams bauen (Doku/Notizen.md, 19.12.2026).
# Der Quelltext gehoert dem Team und liegt nicht im Repo; build_sobel/ steht deshalb in .gitignore.
#
# Aufruf (aus dem Repo-Ordner):
#   sh PC/Pruefstand/sobel_bauen.sh <Ordner des Teams> <MicroPython-Ordner, Version v1.28.0> [Zielordner]
#   <Ordner des Teams>: mit Makefile, sobel_core.c, sobel_core.h, sobel_mod.c
#   MicroPython holen:  git clone --depth 1 --branch v1.28.0 https://github.com/micropython/micropython.git
# Braucht: arm-none-eabi-gcc, make, gcc, python3 mit pyelftools.
#   Ubuntu oder WSL: sudo apt install gcc-arm-none-eabi build-essential git python3 python3-pyelftools
#
# Ergebnis:
#   <Ziel>/arm/sobel.mpy  fuer die Kamera (ARCH=armv7emsp, Einstellungen des Teams)
#   <Ziel>/x64/sobel.mpy  nur fuer die PC-Tests (test_kantenbild.py --sobel-x64). Mit -Os gebaut: Die x64-Fassung
#                         mit -O2 stuerzt beim Laden ab (19.12. mit MicroPython 1.28 gesehen); die ARM-Fassung
#                         laeuft im nachgebildeten Cortex-M7 (test_kantenbild.py --qemu).
set -e
if [ $# -lt 2 ]; then
    sed -n '2,19p' "$0"
    exit 1
fi
QUELLE=$(realpath "$1")
MPY=$(realpath "$2")
ZIEL=$(realpath -m "${3:-build_sobel}")
DATEIEN="Makefile sobel_core.c sobel_core.h sobel_mod.c"

for d in arm x64; do
    rm -rf "$ZIEL/$d"
    mkdir -p "$ZIEL/$d"
    for f in $DATEIEN; do
        cp "$QUELLE/$f" "$ZIEL/$d/"
    done
done
make -C "$ZIEL/arm" MPY_DIR="$MPY" ARCH=armv7emsp
make -C "$ZIEL/x64" MPY_DIR="$MPY" ARCH=x64 CFLAGS_EXTRA=-Os
echo
echo "Fertig:"
sha256sum "$ZIEL/arm/sobel.mpy" "$ZIEL/x64/sobel.mpy"
