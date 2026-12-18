"""Fahrt-Aufzeichnungen: ein Ordner pro Fahrt, gleich fuer Simulation und echtes Auto.

    <Fahrt>/meta.json      Quelle, Strecke, Kamera, Fahrzeug, Licht, Firmware-Einstellungen
    <Fahrt>/bilder.u8      alle Kamerabilder roh hintereinander (je 240 x 320 Byte)
                           oder (Auto, seit 04.12.) b00000.jpg, b00001.jpg ... je ein Bild
    <Fahrt>/bilder.csv     pro Bild: Zeit, Ergebnis der Kamera ($L), bei Simulation Sollwerte
    <Fahrt>/takt.csv       alle 10 ms: K64 (Servo, ESC, Zustand ...) und Fahrzeug (Position ...)
    <Fahrt>/k64_log.txt    Log des K64 (wie im RTT Viewer)
    <Fahrt>/ergebnis.json  Zusammenfassung (Runden, Abweichung, Ereignisse)

Rohbilder statt Video: verlustfrei (der Kamera-Algorithmus sieht exakt dieselben Pixel)
und blitzschnell zum Vor- und Zurueckspulen. 1 Minute bei 30 Bilder/s = 138 MB.
"""
import csv
import datetime
import glob
import json
import os
import re

import cv2
import numpy as np

W, H = 320, 240
FORMAT = "nxp-fahrt/1"


def neuer_ordner(basis, name):
    stempel = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    ordner = os.path.join(basis, "%s_%s" % (stempel, re.sub(r"[^A-Za-z0-9_-]+", "_", name)))
    os.makedirs(ordner, exist_ok=True)
    return ordner


class Schreiber:
    def __init__(self, ordner, meta, bild_spalten, takt_spalten):
        self.ordner = ordner
        os.makedirs(ordner, exist_ok=True)
        meta = dict(meta)
        meta.setdefault("format", FORMAT)
        meta.setdefault("erstellt", datetime.datetime.now().isoformat(timespec="seconds"))
        meta["bild"] = {"breite": W, "hoehe": H}
        self.meta = meta
        self._json("meta.json", meta)
        self.f_bilder = open(os.path.join(ordner, "bilder.u8"), "wb")
        self.f_bcsv = open(os.path.join(ordner, "bilder.csv"), "w", newline="", encoding="utf-8")
        self.f_tcsv = open(os.path.join(ordner, "takt.csv"), "w", newline="", encoding="utf-8")
        self.f_log = open(os.path.join(ordner, "k64_log.txt"), "w", encoding="utf-8")
        self.bild_spalten = list(bild_spalten)
        self.takt_spalten = list(takt_spalten)
        self.w_b = csv.writer(self.f_bcsv)
        self.w_t = csv.writer(self.f_tcsv)
        self.w_b.writerow(self.bild_spalten)
        self.w_t.writerow(self.takt_spalten)
        self.n_bilder = 0

    def _json(self, name, daten):
        with open(os.path.join(self.ordner, name), "w", encoding="utf-8") as f:
            json.dump(daten, f, indent=1, ensure_ascii=False, default=_json_default)

    def bild(self, img, werte):
        img = np.ascontiguousarray(img, dtype=np.uint8)
        assert img.shape == (H, W)
        self.f_bilder.write(img.tobytes())
        self.w_b.writerow([_fmt(werte.get(k, "")) for k in self.bild_spalten])
        self.n_bilder += 1

    def takt(self, werte):
        self.w_t.writerow([_fmt(werte.get(k, "")) for k in self.takt_spalten])

    def log(self, zeilen):
        for z in zeilen:
            self.f_log.write(z + "\n")

    def schliessen(self, ergebnis=None):
        for f in (self.f_bilder, self.f_bcsv, self.f_tcsv, self.f_log):
            f.close()
        if ergebnis is not None:
            self._json("ergebnis.json", ergebnis)


def _fmt(v):
    if isinstance(v, (bool, np.bool_)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return round(float(v), 4)
    return v


def _json_default(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    return str(o)


def _lies_csv(pfad):
    """CSV -> dict Spalte -> np.array (Zahlen) bzw. Liste (Text)."""
    if not os.path.exists(pfad):
        return {}
    with open(pfad, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        try:
            kopf = next(r)
        except StopIteration:
            return {}
        zeilen = list(r)
    daten = {}
    for i, k in enumerate(kopf):
        spalte = [z[i] if i < len(z) else "" for z in zeilen]
        try:
            daten[k] = np.array([float(x) if x != "" else np.nan for x in spalte])
        except ValueError:
            daten[k] = spalte
    return daten


class Fahrt:
    """Eine Aufzeichnung zum Anschauen und Auswerten."""

    def __init__(self, ordner):
        self.ordner = ordner
        with open(os.path.join(ordner, "meta.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        pfad = os.path.join(ordner, "bilder.u8")
        n = os.path.getsize(pfad) // (W * H) if os.path.exists(pfad) else 0
        self.bilder = np.memmap(pfad, dtype=np.uint8, mode="r", shape=(n, H, W)) if n else \
            np.zeros((0, H, W), np.uint8)
        if not n:
            # Aufnahme vom Auto mit einzelnen JPG-Dateien (b00000.jpg, b00001.jpg ...; seit 04.12.),
            # seit 08.12. in Unterordnern t000, t001 ... (je AUFNAHME_ORDNER_BILDER Bilder)
            jpgs = [(f, os.path.join(ordner, f)) for f in os.listdir(ordner)
                    if f.startswith("b") and f.lower().endswith(".jpg")]
            for t in os.listdir(ordner):
                if t.startswith("t") and os.path.isdir(os.path.join(ordner, t)):
                    jpgs += [(f, os.path.join(ordner, t, f)) for f in os.listdir(os.path.join(ordner, t))
                             if f.startswith("b") and f.lower().endswith(".jpg")]
            jpgs.sort()
            if jpgs:
                import cv2
                bilder = []
                for f, pfad in jpgs:
                    b = cv2.imread(pfad, cv2.IMREAD_GRAYSCALE)
                    if b is None or b.shape != (H, W):
                        break           # letzte Datei evtl. unvollstaendig (Strom aus)
                    bilder.append(b)
                if bilder:
                    self.bilder = np.stack(bilder)
        self.b = _lies_csv(os.path.join(ordner, "bilder.csv"))
        self.t = _lies_csv(os.path.join(ordner, "takt.csv"))
        lp = os.path.join(ordner, "k64_log.txt")
        self.log = open(lp, encoding="utf-8").read().splitlines() if os.path.exists(lp) else []
        ep = os.path.join(ordner, "ergebnis.json")
        self.ergebnis = json.load(open(ep, encoding="utf-8")) if os.path.exists(ep) else {}
        # Bild-Zeiten (ms)
        if "t_ms" in self.b and len(self.b["t_ms"]) >= len(self.bilder):
            self.bild_t = np.asarray(self.b["t_ms"][:len(self.bilder)], float)
        else:
            fps = float(self.meta.get("fps", 30.0))
            self.bild_t = np.arange(len(self.bilder)) * 1000.0 / fps
        # Echtes Auto: kein takt.csv, aber die $S-Zeilen des K64 stehen pro Bild in bilder.csv
        if not self.t and isinstance(self.b.get("k64_status"), list):
            self.t = takt_aus_k64_status(self.b["k64_status"][:self.n], self.bild_t, self.b)

    @property
    def n(self):
        return len(self.bilder)

    @property
    def ist_simulation(self):
        return self.meta.get("quelle") == "simulation"

    def index_bei(self, t_ms):
        if self.n == 0:
            return 0
        return int(np.clip(np.searchsorted(self.bild_t, t_ms, side="right") - 1, 0, self.n - 1))

    def takt_index_bei(self, t_ms):
        if "t_ms" not in self.t or len(self.t["t_ms"]) == 0:
            return None
        return int(np.clip(np.searchsorted(self.t["t_ms"], t_ms, side="right") - 1, 0,
                           len(self.t["t_ms"]) - 1))

    def wert(self, quelle, spalte, i, standard=np.nan):
        d = self.b if quelle == "b" else self.t
        if spalte in d and i is not None and 0 <= i < len(d[spalte]):
            return d[spalte][i]
        return standard


# ---------------------------------------------------------------- Import
def importiere_video(pfad, ziel_basis, name=None, max_bilder=None):
    """Video (mp4/avi/...) oder Bilderordner (jpg/png/bmp) -> Fahrt-Ordner. Bilder werden
    in Graustufen 320 x 240 umgerechnet. Rueckgabe: Ordnerpfad."""
    name = name or os.path.splitext(os.path.basename(os.path.normpath(pfad)))[0]
    ordner = neuer_ordner(ziel_basis, "import_" + name)
    log_csv = None
    if os.path.isdir(pfad):
        dateien = sorted(f for f in glob.glob(os.path.join(pfad, "*"))
                         if f.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".pgm")))
        for kand in ("log.csv", "fahrt.csv"):
            if os.path.exists(os.path.join(pfad, kand)):
                log_csv = os.path.join(pfad, kand)
        fps = 30.0
        quelle = iter(cv2.imread(f, cv2.IMREAD_GRAYSCALE) for f in dateien)
    else:
        cap = cv2.VideoCapture(pfad)
        if not cap.isOpened():
            raise IOError("Video kann nicht geoeffnet werden: %s" % pfad)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

        def _frames():
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                yield cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f
            cap.release()
        quelle = _frames()

    kamera_log = _lies_kamera_log(log_csv) if log_csv else None
    spalten = ["idx", "t_ms", "gueltig", "flags", "nah", "mitte", "fern", "qualitaet",
               "nachricht", "k64_status"]
    s = Schreiber(ordner, {"quelle": "video" if not log_csv else "auto", "datei": os.path.abspath(pfad),
                           "fps": fps}, spalten, ["t_ms"])
    for i, img in enumerate(quelle):
        if img is None:
            continue
        if max_bilder and i >= max_bilder:
            break
        if img.shape != (H, W):
            img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
        werte = {"idx": i, "t_ms": i * 1000.0 / fps}
        if kamera_log and i < len(kamera_log):
            werte.update(kamera_log[i])
        s.bild(img, werte)
    s.schliessen()
    return ordner


def _lies_kamera_log(pfad):
    """log.csv der Kamera (main.py mit AUFNAHME = True): idx, t_ms, nachricht, k64_status."""
    zeilen = []
    with open(pfad, newline="", encoding="utf-8", errors="replace") as f:
        for z in csv.DictReader(f):
            w = {"t_ms": float(z.get("t_ms", 0) or 0), "nachricht": z.get("nachricht", ""),
                 "k64_status": z.get("k64_status", "")}
            m = re.match(r"\$L,(\d+),(\d+),(-?\d+),(-?\d+),(-?\d+),(\d+)\*", w["nachricht"])
            if m:
                seq, fl, a, b, c, q = (int(x) for x in m.groups())
                w.update({"flags": fl, "gueltig": fl & 1, "nah": a, "mitte": b, "fern": c,
                          "qualitaet": q})
            zeilen.append(w)
    return zeilen


_S_ZEILE = re.compile(r"\$S,(\d+),(\d+),(\d+),(\d+),(-?\d+),(\d+),(\d+),(\d+)\*")


def takt_aus_k64_status(status, zeiten, b=None):
    """$S-Zeilen (eine pro Bild) -> Spalten wie in takt.csv: Zustand, Lenkbefehl, Servo, ESC.
    Dazu der Regelfehler e aus den Kamerawerten (Gewichte aus car_config.h). Fehlt der
    Status, steht 255/0/0 bzw. NaN da (die Anzeige wandelt mode/run/stop in Zahlen um)."""
    n = min(len(status), len(zeiten))
    spalten = {k: [] for k in ("t_ms", "mode", "run", "stop", "steer", "servo_us", "esc_us", "ubat")}
    treffer = 0
    for i in range(n):
        m = _S_ZEILE.match(status[i] or "")
        spalten["t_ms"].append(float(zeiten[i]))
        if m:
            _seq, mo, ru, st, le, se, es, ub = (int(x) for x in m.groups())
            werte = (mo, ru, st, le / 1000.0, se, es, ub / 100.0)
            treffer += 1
        else:
            werte = (255, 0, 0, np.nan, np.nan, np.nan, np.nan)
        for k, v in zip(("mode", "run", "stop", "steer", "servo_us", "esc_us", "ubat"), werte):
            spalten[k].append(v)
    if not treffer:
        return {}
    t = {k: np.asarray(v, float) for k, v in spalten.items()}
    if b is not None and all(k in b for k in ("nah", "mitte", "fern", "gueltig")):
        try:
            from .k64 import firmware_config
            c = firmware_config()
            e = (c["w_near"] * np.asarray(b["nah"][:n], float) + c["w_mid"] * np.asarray(b["mitte"][:n], float) +
                 c["w_far"] * np.asarray(b["fern"][:n], float)) * c["err_scale"]
            t["err"] = np.where(np.asarray(b["gueltig"][:n], float) > 0, np.clip(e, -2.0, 2.0), np.nan)
        except Exception:
            pass
    return t


def finde_fahrten(basis):
    """Alle Fahrt-Ordner unter basis, neueste zuerst."""
    if not os.path.isdir(basis):
        return []
    ordner = [os.path.join(basis, d) for d in os.listdir(basis)
              if os.path.exists(os.path.join(basis, d, "meta.json"))]
    return sorted(ordner, reverse=True)
