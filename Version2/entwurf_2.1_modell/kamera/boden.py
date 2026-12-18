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


_tab_np = []             # (Zeilen-Index je Bildzeile, xs, ys aller Zeilen hintereinander, Werte je Zeile) als Arrays


def boden_np(V, U):
    """Wie boden(), fuer Arrays (numpy oder ulab) von Bildzeilen V und Spalten U (ganze Zahlen >= 0):
    (x, y, ok) als float-Arrays, ok = 1.0, wo boden() einen Punkt liefert (sonst sind x, y ohne Bedeutung)."""
    import spurmodell as SM
    np = SM.np
    if not _tab_np:
        zeilen = sorted(ZEILEN)
        k = len(ZEILEN[zeilen[0]][0]) if zeilen else 2
        ridx = [-1.0] * 512
        tx, ty = [], []
        for r, v in enumerate(zeilen):
            ridx[v] = float(r)
            tx.extend(ZEILEN[v][0])
            ty.extend(ZEILEN[v][1])
        if not zeilen:
            tx, ty = [float(KEIN_WERT)] * k, [float(KEIN_WERT)] * k
        _tab_np.extend([np.array(ridx), np.array([float(a) for a in tx]), np.array([float(a) for a in ty]), k])
    ridx, tx, ty, k = _tab_np
    r = SM.nimm(ridx, V)
    gut = (r >= 0.0) * 1.0
    i = np.minimum(np.floor(U * (1.0 / RASTER)), float(k - 2))      # Spalte der Stuetzstelle links (wie boden)
    j = np.array(np.maximum(r, 0.0) * float(k) + i, dtype=np.uint16)
    x0 = SM.nimm(tx, j)
    x1 = SM.nimm(tx, j, 1)
    y0 = SM.nimm(ty, j)
    y1 = SM.nimm(ty, j, 1)
    u0 = i * float(RASTER)
    u1 = np.minimum(u0 + float(RASTER), 319.0)
    w = (U - u0) / (u1 - u0)
    ok = gut * (x0 != float(KEIN_WERT)) * (x1 != float(KEIN_WERT))
    return x0 + (x1 - x0) * w, y0 + (y1 - y0) * w, ok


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
