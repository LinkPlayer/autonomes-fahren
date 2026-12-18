"""Ersatz fuer sobel.mpy am PC (CPython mit numpy): dieselben Aufrufe, Ergebnisse und Fehler wie das Modul, das uns
das andere Team gegeben hat (Version2/README.md). Nur fuer die Tests (test_main_v2.py, test_kantenbild.py), damit
auch der Weg "sobel.mpy ist da" am PC laeuft. Nicht auf die Kamera kopieren.
"""
import numpy as np

_BINS = 64
_SHIFT = 5
_MAX = 2040


def _rechnen(src, dst, w, h, thr, hist):
    if w <= 0 or h <= 0 or w * h > len(src) or w * h > len(dst):
        raise ValueError("buffer smaller than width*height")
    if w < 3 or h < 3 or thr < 0 or thr > _MAX:
        raise ValueError("invalid size or threshold")
    B = np.frombuffer(src, dtype=np.uint8, count=w * h).reshape(h, w).astype(np.int32)
    s = B[:-2] + 2 * B[1:-1] + B[2:]
    d = B[2:] - B[:-2]
    g = np.abs(s[:, 2:] - s[:, :-2]) + np.abs(d[:, :-2] + 2 * d[:, 1:-1] + d[:, 2:])
    K = np.frombuffer(dst, dtype=np.uint8, count=w * h).reshape(h, w)
    K[0, :] = 0
    K[h - 1, :] = 0
    K[1:h - 1, 0] = 0
    K[1:h - 1, w - 1] = 0
    K[1:h - 1, 1:w - 1] = g >= thr
    if hist is not None:
        z = np.bincount((g >> _SHIFT).ravel(), minlength=_BINS)
        for i in range(_BINS):
            hist[i] = int(z[i])


def sobel_into(src, dst, width, height, threshold):
    _rechnen(src, dst, int(width), int(height), int(threshold), None)


def sobel_into_hist(src, dst, width, height, threshold, hist):
    if len(memoryview(hist).cast("B")) < _BINS * 4:
        raise ValueError("hist smaller than 64 uint32")
    _rechnen(src, dst, int(width), int(height), int(threshold), hist)


def level(hist, permille):
    if len(memoryview(hist).cast("B")) < _BINS * 4:
        raise ValueError("hist smaller than 64 uint32")
    if permille < 1 or permille > 1000:
        raise ValueError("permille must be 1..1000")
    total = sum(int(hist[i]) for i in range(_BINS)) & 0xFFFFFFFF
    if total == 0:
        return 0
    ziel = (total // 1000) * permille + ((total % 1000) * permille + 999) // 1000
    summe = 0
    for i in range(_BINS - 1, -1, -1):
        summe += int(hist[i])
        if summe >= ziel:
            return i << _SHIFT
    return 0


def pack_bits(src, dst, n_pixels):
    if n_pixels <= 0 or n_pixels > len(src) or n_pixels // 8 > len(dst):
        raise ValueError("buffer too small for n_pixels")
    if n_pixels % 8:
        raise ValueError("n_pixels must be a positive multiple of 8")
    a = np.packbits(np.frombuffer(src, dtype=np.uint8, count=n_pixels) != 0)
    memoryview(dst)[:n_pixels // 8] = a.tobytes()
