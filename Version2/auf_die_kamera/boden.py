"""Bildpunkt -> Bodenpunkt (mm) mit der Geometrie-Tabelle. Reines Python, laeuft auch auf der Kamera.

Koordinaten: x quer (+ rechts), y vor der Hinterachse.
"""
import math

try:
    from geometrie_tabelle import KEIN_WERT, RASTER, ZEILEN
    from geometrie_tabelle import KAMERA_C, KAMERA_F, KAMERA_K, KAMERA_MITTE, KAMERA_R
except ImportError:                     # am PC aus einem anderen Ordner geladen
    ZEILEN, RASTER, KEIN_WERT = {}, 8, 32767
    KAMERA_R = KAMERA_C = KAMERA_F = KAMERA_MITTE = KAMERA_K = None


def boden(v, u):
    """Bildpunkt (Spalte u, Zeile v) -> (x, y) in mm oder None."""
    t = ZEILEN.get(v)
    if t is None:
        return None
    xs, ys = t
    i = int(u) // RASTER
    if i >= len(xs) - 1:
        i = len(xs) - 2
    u0 = i * RASTER
    u1 = 319 if i + 1 == len(xs) - 1 else (i + 1) * RASTER
    x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
    if x0 == KEIN_WERT or x1 == KEIN_WERT:
        return None
    w = (u - u0) / (u1 - u0)
    return (x0 + (x1 - x0) * w, y0 + (y1 - y0) * w)


def bild(x, y):
    """Bodenpunkt (x, y) in mm -> Bildpunkt (u, v) in Pixeln (Gegenrichtung zu boden) oder None (hinter der Kamera)."""
    R, C = KAMERA_R, KAMERA_C
    px, py, pz = x - C[0], y - C[1], -C[2]
    cx = R[0] * px + R[1] * py + R[2] * pz
    cy = R[3] * px + R[4] * py + R[5] * pz
    cz = R[6] * px + R[7] * py + R[8] * pz
    if cz <= 1.0:
        return None
    a, b = cx / cz, cy / cz
    r = math.sqrt(a * a + b * b)
    if r < 1e-9:
        return (KAMERA_MITTE[0], KAMERA_MITTE[1])
    th = math.atan(r)
    t2 = th * th
    k = KAMERA_K
    thd = th * (1.0 + t2 * (k[0] + t2 * (k[1] + t2 * (k[2] + t2 * k[3]))))
    s = thd / r
    return (KAMERA_F[0] * a * s + KAMERA_MITTE[0], KAMERA_F[1] * b * s + KAMERA_MITTE[1])


def bild_np(X, Y):
    """Wie bild(), fuer Arrays (numpy oder ulab): (u, v, ok) als Arrays, ok = 1.0 vor der Kamera, sonst 0.0
    (u, v sind dort ohne Bedeutung)."""
    import spurmodell as SM
    np = SM.np
    R, C = KAMERA_R, KAMERA_C
    px, py, pz = X - C[0], Y - C[1], -C[2]
    cx = px * R[0] + py * R[1] + R[2] * pz
    cy = px * R[3] + py * R[4] + R[5] * pz
    cz = px * R[6] + py * R[7] + R[8] * pz
    ok = (cz > 1.0) * 1.0
    cz = np.maximum(cz, 1.0)
    a, b = cx / cz, cy / cz
    r = np.maximum(np.sqrt(a * a + b * b), 1e-9)
    th = _atan(np, r)
    t2 = th * th
    k = KAMERA_K
    thd = th * (1.0 + t2 * (k[0] + t2 * (k[1] + t2 * (k[2] + t2 * k[3]))))
    s = thd / r
    return a * s * KAMERA_F[0] + KAMERA_MITTE[0], b * s * KAMERA_F[1] + KAMERA_MITTE[1], ok


def _atan(np, x):
    f = getattr(np, "atan", None)          # ulab und numpy 2: atan, aeltere numpy: arctan
    return f(x) if f is not None else np.arctan(x)
