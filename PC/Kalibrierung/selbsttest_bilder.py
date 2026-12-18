"""Selbsttest fuer die Rapid3r-Kamerakalibrierung (cam_calib) - ganz ohne Kamera.

Erzeugt kuenstliche OpenMV-Bilder mit einer BEKANNTEN Weitwinkel-Linse und einer
BEKANNTEN Einbaulage der Kamera:
  selbsttest/lens_frames/   Monitor-Muster aus vielen Blickwinkeln   -> fuer `cam_calib fit`
  selbsttest/mat_frames/    Kalibriermatte von den Stationen A-D     -> fuer `cam_calib pose`
  selbsttest/wahrheit.json  die richtigen Werte zum Vergleichen

Damit laesst sich pruefen, ob Python, OpenCV und cam_calib auf dem eigenen PC
richtig laufen, BEVOR Zeit an Monitor und Matte verbracht wird.

Aufruf (im Ordner Rapid3r-Kamera-Kalibrierung, nachdem `python -m cam_calib monitor`
gelaufen ist):
    python <pfad>/selbsttest_bilder.py

Danach:
    python -m cam_calib fit selbsttest/lens_frames --out selbsttest/lens.json
    python -m cam_calib pose selbsttest/mat_frames --mat "sheets/mat_A0+++_lowink.json" --lens selbsttest/lens.json --scale-v 299/300 --out selbsttest/pose.json
Erwartung: beide Male PASS, Pose ca. x=2 d=95 z=365 mm, pitch=32 yaw=0.8 roll=-0.5 Grad.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np

W, H = 640, 480  # VGA wie calib_capture.py / mat_capture.py
K = np.array([[300.0, 0.0, 322.5], [0.0, 300.0, 236.8], [0.0, 0.0, 1.0]])
D = np.array([-0.030, 0.002, 0.0, 0.0]).reshape(4, 1)
CAM_POS = np.array([2.0, 95.0, 365.0])  # x rechts, d vorwaerts, z hoch (mm) ab Hinterachsmitte
PITCH, YAW, ROLL = 32.0, 0.8, -0.5  # Grad: pitch + = nach unten, yaw + = rechts
PRINT_SCALE_V = 299.0 / 300.0  # Druckdrift der langen Mattenseite (siehe KURZANLEITUNG)
MONITOR_MARGIN_PX = 40  # wie cam_calib/monitor.py
TEX_PPM = 2.0  # Texturaufloesung der Matte (px pro mm)


def rot_car_to_cam(pitch: float, yaw: float, roll: float) -> np.ndarray:
    p, y, r = (math.radians(a) for a in (pitch, yaw, roll))
    f = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), -math.sin(p)])
    r0 = np.cross(f, [0.0, 0.0, 1.0])
    r0 /= np.linalg.norm(r0)
    d0 = np.cross(f, r0)
    right = r0 * math.cos(r) + d0 * math.sin(r)
    down = d0 * math.cos(r) - r0 * math.sin(r)
    return np.vstack([right, down, f])


def pixel_rays(ss: int) -> np.ndarray:
    jj, ii = np.meshgrid(np.arange(W * ss), np.arange(H * ss))
    pts = np.stack([(jj + 0.5) / ss - 0.5, (ii + 0.5) / ss - 0.5], -1).reshape(-1, 1, 2).astype(np.float64)
    crit = (cv2.TERM_CRITERIA_COUNT + cv2.TERM_CRITERIA_EPS, 50, 1e-12)
    n = cv2.fisheye.undistortPoints(pts, K, D, criteria=crit).reshape(-1, 2)
    rays = np.column_stack([n, np.ones(len(n))])
    return rays / np.linalg.norm(rays, axis=1, keepdims=True)


def finish(img_ss: np.ndarray, ss: int, rng: np.random.Generator, gain: float) -> np.ndarray:
    img = cv2.GaussianBlur(img_ss.astype(np.float32), (0, 0), 0.6 * ss)
    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:H, 0:W]
    rr = np.hypot(xx - K[0, 2], yy - K[1, 2]) / 400.0
    img = img * gain * (1.0 - 0.25 * rr**2) + rng.normal(0, 1.5, (H, W))
    return np.clip(img, 0, 255).astype(np.uint8)


def monitor_frames(monitor_png: Path, board_json: Path, out_dir: Path, rng: np.random.Generator, count: int) -> None:
    board = json.loads(board_json.read_text(encoding="utf-8"))
    mon = cv2.imread(str(monitor_png), cv2.IMREAD_GRAYSCALE)
    if mon is None:
        raise SystemExit(f"{monitor_png} nicht lesbar - zuerst `python -m cam_calib monitor` ausfuehren")
    mh, mw = mon.shape
    sx, sy, sq_mm = board["squares_x"], board["squares_y"], board["square_mm"]
    sq_px = min((mw - 2 * MONITOR_MARGIN_PX) // sx, (mh - 2 * MONITOR_MARGIN_PX) // sy)
    x0p, y0p = (mw - sx * sq_px) / 2, (mh - sy * sq_px) / 2
    px_per_mm = sq_px / sq_mm
    tex = 22.0 + (mon.astype(np.float32) / 255.0) * (225.0 - 22.0)
    centre_b = np.array([sx * sq_mm / 2, sy * sq_mm / 2, 0.0])
    size_mm = max(sx, sy) * sq_mm
    ss = 2
    rays = pixel_rays(ss)
    out_dir.mkdir(parents=True, exist_ok=True)
    for k in range(count):
        u, v = rng.uniform(15, W - 15), rng.uniform(15, H - 15)
        rc = cv2.fisheye.undistortPoints(np.array([[[u, v]]], np.float64), K, D).reshape(2)
        zb = np.array([rc[0], rc[1], 1.0])
        zb /= np.linalg.norm(zb)
        dist = rng.uniform(0.45, 1.6) * size_mm
        xb = np.cross([0.0, 1.0, 0.0], zb)
        xb /= np.linalg.norm(xb)
        yb = np.cross(zb, xb)
        spin, tx, ty = (math.radians(a) for a in (rng.uniform(-25, 25), rng.uniform(-45, 45), rng.uniform(-45, 45)))
        rz = np.array([[math.cos(spin), -math.sin(spin), 0], [math.sin(spin), math.cos(spin), 0], [0, 0, 1]])
        rx = np.array([[1, 0, 0], [0, math.cos(tx), -math.sin(tx)], [0, math.sin(tx), math.cos(tx)]])
        ry = np.array([[math.cos(ty), 0, math.sin(ty)], [0, 1, 0], [-math.sin(ty), 0, math.cos(ty)]])
        rb = np.column_stack([xb, yb, zb]) @ rz @ rx @ ry
        t = zb * dist - rb @ centre_b
        n = rb[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (n @ t) / (rays @ n)
        b = (rays * s[:, None] - t) @ rb
        mapx = (x0p + b[:, 0] * px_per_mm).astype(np.float32)
        mapy = (y0p + b[:, 1] * px_per_mm).astype(np.float32)
        front = (s > 0) & np.isfinite(s)
        sampled = cv2.remap(tex, np.nan_to_num(mapx, nan=-1e4).reshape(H * ss, W * ss),
                            np.nan_to_num(mapy, nan=-1e4).reshape(H * ss, W * ss),
                            cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=-1).reshape(-1)
        inside = front & (sampled >= 0)
        bezel = front & ~inside & (mapx > -40) & (mapx < mw + 40) & (mapy > -40) & (mapy < mh + 40)
        img = np.where(inside, sampled, np.where(bezel, 15.0, 95 + 40 * rays[:, 1]))
        cv2.imwrite(str(out_dir / f"{k:04d}.bmp"), finish(img.reshape(H * ss, W * ss), ss, rng, rng.uniform(0.9, 1.05)))


def mat_texture(mat: dict) -> tuple[np.ndarray, float, float]:
    """Matte aus der JSON-Beschreibung rendern (Marker auf Weiss). Rueckgabe: Textur, Ursprung x/y (mm)."""
    pat = mat["pattern"]
    cols, rows, marker, pitch = pat["cols"], pat["rows"], pat["marker_mm"], pat["pitch_mm"]
    paper_w, paper_h = 904.0, 2500.0  # A0+++ (cam_calib/sheets.py)
    w_mm, h_mm = (cols - 1) * pitch + marker, (rows - 1) * pitch + marker
    ox, oy = (paper_w - w_mm) / 2, (paper_h - h_mm) / 2
    tex = np.full((int(paper_h * TEX_PPM), int(paper_w * TEX_PPM)), 255, np.uint8)
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, pat["dictionary"]))
    m_px = int(round(marker * TEX_PPM))
    for mid in range(cols * rows):
        r, c = divmod(mid, cols)
        img = cv2.aruco.generateImageMarker(dictionary, mid, m_px, borderBits=1)
        x = int(round((ox + c * pitch) * TEX_PPM))
        y = int(round((oy + r * pitch) * TEX_PPM))
        tex[y:y + m_px, x:x + m_px] = img
    return tex, ox, oy


def mat_frames(mat_json: Path, out_dir: Path, rng: np.random.Generator, per_station: int,
               place_mm: float, place_deg: float) -> None:
    mat = json.loads(mat_json.read_text(encoding="utf-8"))
    raster, ox, oy = mat_texture(mat)
    tex = 28.0 + (raster.astype(np.float32) / 255.0) * (215.0 - 28.0)
    ss = 3
    rays_car = pixel_rays(ss) @ rot_car_to_cam(PITCH, YAW, ROLL)
    down = rays_car[:, 2] < -1e-6
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.where(down, -CAM_POS[2] / rays_car[:, 2], np.nan)
    x = CAM_POS[0] + s * rays_car[:, 0]
    d = CAM_POS[1] + s * rays_car[:, 1]
    body = (np.abs(x) < 95) & (d > -40) & (d < 265)  # das Auto verdeckt den Boden unter sich
    out_dir.mkdir(parents=True, exist_ok=True)
    for st in sorted(mat["stations"], key=lambda e: e["name"]):
        for rep in range(1, per_station + 1):
            u_s = st["rear_axle_u_mm"] + rng.normal(0, place_mm)
            v_s = st["rear_axle_v_mm"] * PRINT_SCALE_V + rng.normal(0, place_mm)
            h = math.radians(st["heading_deg"] + rng.normal(0, place_deg))
            u = u_s + x * math.cos(h) - d * math.sin(h)
            v = (v_s - x * math.sin(h) - d * math.cos(h)) / PRINT_SCALE_V
            mapx = np.nan_to_num((u + ox) * TEX_PPM, nan=-1e4).astype(np.float32).reshape(H * ss, W * ss)
            mapy = np.nan_to_num((v + oy) * TEX_PPM, nan=-1e4).astype(np.float32).reshape(H * ss, W * ss)
            sampled = cv2.remap(tex, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                borderValue=-1).reshape(-1)
            img = np.where(sampled >= 0, sampled, 95.0)
            img = np.where(body, 35.0, img)
            img = np.where(down, img, 150.0)
            name = f"{st['name'].lower()}{rep}.bmp"
            cv2.imwrite(str(out_dir / name), finish(img.reshape(H * ss, W * ss), ss, rng, rng.uniform(0.85, 1.1)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--monitor", type=Path, default=Path("out/cam_calib/sheets/monitor.png"))
    ap.add_argument("--board", type=Path, default=Path("out/cam_calib/sheets/board.json"))
    ap.add_argument("--mat", type=Path, default=Path("sheets/mat_A0+++_lowink.json"))
    ap.add_argument("--out", type=Path, default=Path("selbsttest"))
    ap.add_argument("--monitor-bilder", type=int, default=140)
    ap.add_argument("--pro-station", type=int, default=6)
    ap.add_argument("--streuung-mm", type=float, default=0.5, help="Ungenauigkeit beim Aufstellen (Position)")
    ap.add_argument("--streuung-grad", type=float, default=0.15, help="Ungenauigkeit beim Aufstellen (Richtung)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    print("erzeuge Monitor-Bilder ...")
    monitor_frames(a.monitor, a.board, a.out / "lens_frames", rng, a.monitor_bilder)
    print("erzeuge Matten-Bilder ...")
    mat_frames(a.mat, a.out / "mat_frames", rng, a.pro_station, a.streuung_mm, a.streuung_grad)
    truth = {
        "linse_vga": {"fx": K[0, 0], "fy": K[1, 1], "cx": K[0, 2], "cy": K[1, 2], "k1_k4": D.reshape(-1).tolist()},
        "pose": {"x_mm": CAM_POS[0], "d_mm": CAM_POS[1], "z_mm": CAM_POS[2],
                 "pitch_deg": PITCH, "yaw_deg": YAW, "roll_deg": ROLL},
        "druckskala_v": "299/300",
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "wahrheit.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    print(f"fertig: {a.out}/ (lens_frames, mat_frames, wahrheit.json)")


if __name__ == "__main__":
    main()
