"""Pruefstand: wertet ein Kamera-Programm (1.0 oder 2.0) auf echten Aufnahmen und in der Simulation aus.

Alle Groessen in physikalischen Einheiten:
- e = 0,5 nah + 0,35 mitte + 0,15 fern, umgerechnet in mm (1000 Promille = halbe Spurbreite = 255 mm)
- Rucke: nachgerechneter Lenkregler wie auf dem K64 (Kp 1,3, Kd 0,08 s, D-Filter 8 Hz), Servo in us;
  ein Ruck = Servo springt um mehr als 50 bzw. 100 us und innerhalb von 3 Bildern zurueck
- ungueltig: Bilder ohne gueltige Spur; laengste Luecke in ms (ab 300 ms haelt der K64 an)
- Simulation: Abstand Fahrzeugmitte zur Spurmitte (mm), Spur verlassen, Kamerafehler gegen die
  Wahrheit (mm), Rucke im echten Servo-Befehl, Verzug der Kamera gegen die Wahrheit (ms)

Aufruf:
  python pruefe.py --aufnahmen <Ordner mit auto_NNN> [--programm main.py] [--sim] [--aus erg.json]
  python pruefe.py ... --vergleich alt.json      (neben ein frueheres Ergebnis stellen)

Ein Kamera-Programm braucht dieselbe Schnittstelle wie Kamera/OpenMV/main.py:
neuer_zustand(), verarbeite(buf, scanner, out, start, zustand), zeilen_scan_py, MAX_ZEILEN, X_MITTE.
2.0 bekommt vor jedem Bild zusaetzlich zustand["bewegung"] = {"ds_mm": ..., "dpsi_rad": ...}.
"""
import argparse
import copy
import json
import math
import os
import sys
import time
from array import array
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "werkzeug"))
sys.path.insert(0, HIER)
from aufnahme import MAIN_1, REPO, SIMULATION, Aufnahme, lade_modul  # noqa: E402
import testfaelle as T  # noqa: E402

MM_PRO_PROMILLE = 0.255
RADSTAND_MM = 210.0
LENK_MAX_GRAD = 35.0      # Servo 1740 us = 35 Grad links, 980 us = 35 Grad rechts (gemessen 30.11.)
TEMPO_MM_S = 500.0        # angenommenes Tempo bei ESC 1070 us (ohne Hall-Sensor unbekannt)
KAMERA_JSON = os.path.join(REPO, "Version2", "geometrie", "kamera_auto_vorlaeufig.json")
PD = dict(kp=1.3, kd=0.08, fc=8.0)
SERVO_MITTE, SERVO_WEG = 1355.0, 380.0


# ------------------------------------------------------------------ Kennzahlen
def pd_servo(e_mm, dt_s, kp=PD["kp"], kd=PD["kd"], fc=PD["fc"]):
    """Lenkregler des K64 nachgerechnet. e in mm (NaN = ungueltig: Lenkung bleibt). Gibt Servo-us."""
    tau = 1.0 / (2.0 * math.pi * fc)
    a = dt_s / (tau + dt_s)
    df, alt, u = 0.0, None, 0.0
    out = np.empty(len(e_mm))
    for i, x in enumerate(e_mm):
        if np.isfinite(x):
            x = x / MM_PRO_PROMILLE / 1000.0
            if alt is not None:
                df += a * ((x - alt) / dt_s - df)
            alt = x
            u = max(-1.0, min(1.0, kp * x + kd * df))
        out[i] = SERVO_MITTE - SERVO_WEG * u
    return out


def rucke(servo, maske, schwelle):
    n = 0
    for i in range(1, len(servo) - 3):
        if not maske[i]:
            continue
        d = servo[i] - servo[i - 1]
        if abs(d) < schwelle:
            continue
        if any(-(servo[i + j] - servo[i]) * np.sign(d) > 0.6 * abs(d) for j in (1, 2, 3)):
            n += 1
    return n


def laengste_luecke(gueltig, maske):
    best = cur = 0
    for g, m in zip(gueltig, maske):
        cur = cur + 1 if (m and not g) else 0
        best = max(best, cur)
    return best


# ------------------------------------------------------------------ Aufnahmen
def _schritt_ms(A, idx):
    """Zeit je Rechenschritt bei Bild idx: Abstand zum vorigen gespeicherten Bild / 2 (die Kamera speichert jedes
    2. Bild, nachgerechnet wird jedes gespeicherte zweimal). Faellt auf 25 ms zurueck."""
    if not hasattr(A, "_schritt"):
        A._schritt = {}
        vor = None
        for i in A.indizes:
            t = int(A.zeilen[i].get("t_ms") or 0)
            if vor is not None and 0 < t - vor[1] < 500:
                A._schritt[i] = (t - vor[1]) / 2.0
            vor = (i, t)
    return A._schritt.get(idx, 25.0)


def bewegung_k64(A, idx, tempo_mm_s=None):
    """Bewegung je Rechenschritt aus dem K64-Status: Lenkwinkel aus dem Servo, Tempo angenommen (das Spurmodell
    schaetzt den Faktor selbst, wie auf der Kamera in main_v2.py). Grob: der Status kommt nur 10x/s und ca. 90 ms
    verspaetet, die Lenkung hat Spiel."""
    k = A.k64(idx)
    if k is None or k["zustand"] != 3:
        return {"ds_mm": 0.0, "dpsi_rad": 0.0}
    v = TEMPO_MM_S if tempo_mm_s is None else tempo_mm_s
    s = k["servo_us"]
    d = LENK_MAX_GRAD * (s - 1355.0) / 385.0 if s >= 1355 else -LENK_MAX_GRAD * (1355.0 - s) / 375.0
    ds = v * _schritt_ms(A, idx) / 1000.0
    dpsi = ds * math.tan(math.radians(d)) / RADSTAND_MM
    return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.05 * ds + 0.5, "sigma_dpsi_rad": 0.2 * abs(dpsi) + 0.005,
            "tempo_geschaetzt": True, "dpsi_aus_tempo": True}


def nachrechnen(M, A, bewegung=None):
    """Jedes gespeicherte Bild zweimal (die Kamera speichert jedes 2. Bild). Gibt je Durchgang eine Zeile."""
    zustand = M.neuer_zustand()
    start = M.X_MITTE
    out = array("H", [0] * (3 * M.MAX_ZEILEN))
    zeilen = []
    for idx in A.indizes:
        img = A.bild(idx)
        if img is None:
            continue
        buf = bytearray(np.ascontiguousarray(img).tobytes())
        k = A.k64(idx)
        for wdh in range(2):
            if bewegung is not None:
                zustand["bewegung"] = bewegung(A, idx)
            erg = M.verarbeite(buf, M.zeilen_scan_py, out, start, zustand)
            n, g, w, q, kr, fl, st = erg[:7]
            if st is not None and st >= 0:
                start = st
            zeilen.append(dict(idx=idx, wdh=wdh, g=bool(g), nah=w[0], mitte=w[1], fern=w[2], flags=fl,
                               fahrt=(k is None or k["zustand"] == 3)))
    return zeilen


def e_reihe(zeilen):
    return np.array([MM_PRO_PROMILLE * (0.5 * z["nah"] + 0.35 * z["mitte"] + 0.15 * z["fern"]) if z["g"] else np.nan
                     for z in zeilen])


def kennzahlen_aufnahme(zeilen, von=None, bis=None):
    e = e_reihe(zeilen)
    fahrt = np.array([z["fahrt"] for z in zeilen])
    g = np.array([z["g"] for z in zeilen])
    idx = np.array([z["idx"] for z in zeilen])
    servo = pd_servo(e, 0.025)
    if von is not None:
        m = (idx >= von) & (idx <= bis)
    else:
        m = fahrt
    # Spruenge zwischen gespeicherten Bildern (2. Durchgang)
    zweite = np.array([z["wdh"] == 1 for z in zeilen])
    e2, m2 = e[zweite], m[zweite]
    d = np.abs(np.diff(e2))
    ok = m2[1:] & m2[:-1] & np.isfinite(d)
    dauer_min = max(np.sum(m) * 0.025 / 60.0, 1e-9)
    return {
        "bilder": int(np.sum(m2)),
        "spruenge_25": int(np.sum(d[ok] > 25)), "spruenge_40": int(np.sum(d[ok] > 40)),
        "spruenge_75": int(np.sum(d[ok] > 75)),
        "max_sprung_mm": float(np.max(d[ok])) if np.any(ok) else 0.0,
        "rucke_50": rucke(servo, m, 50), "rucke_100": rucke(servo, m, 100),
        "rucke_100_pro_min": rucke(servo, m, 100) / dauer_min,
        "servo_spanne_us": float(np.max(servo[m]) - np.min(servo[m])) if np.any(m) else 0.0,
        "ungueltig": int(np.sum(m & ~g)), "luecke_ms": 25 * laengste_luecke(g, m),
        "kreuzung": int(np.sum(m & np.array([bool(z["flags"] & 2) for z in zeilen]))),
    }


def lauf_aufnahme(job):
    programm, ordner = job[0], job[1]
    tempo = job[2] if len(job) > 2 else None
    M = lade_modul(programm, "kamera_programm")
    A = Aufnahme(ordner)
    t0 = time.time()
    braucht = str(getattr(M, "VERSION", "1")).startswith("2")
    zeilen = nachrechnen(M, A, (lambda A_, i: bewegung_k64(A_, i, tempo)) if braucht else None)
    erg = {"gesamt": kennzahlen_aufnahme(zeilen), "brennpunkte": {}}
    for (name, von, bis, art, text) in T.BRENNPUNKTE:
        if name == A.name:
            erg["brennpunkte"]["%s %d-%d" % (name, von, bis)] = dict(kennzahlen_aufnahme(zeilen, von, bis), art=art, text=text)
    erg["sekunden"] = time.time() - t0
    return A.name, erg


# ------------------------------------------------------------------ Simulation
def lauf_sim(job):
    programm, kamera, strecke, gas, dauer = job[:5]
    bewegung = job[5] if len(job) > 5 else "wahr"
    tempo = job[6] if len(job) > 6 else None
    sys.path.insert(0, SIMULATION)
    import nxpsim.kamera_algo as ka
    ka.MAIN_PY = programm
    ka._modul = None
    ka.lade_main(programm)          # Standardpfad in lade_main() ist beim Import festgelegt -> ausdruecklich laden
    from nxpsim.batch import LICHT_VORLAGEN
    from nxpsim.simulation import SimEinstellungen, Simulation
    e = SimEinstellungen(strecke=strecke, gas=gas, dauer_s=dauer, seed=1)
    e.licht = copy.deepcopy(LICHT_VORLAGEN["normal"])
    e.kamera_kalibrierung = kamera
    e.kamera_wie_auto = True
    sim = Simulation(e)
    if os.path.abspath(sim.algo.m.__file__) != os.path.abspath(programm):
        raise RuntimeError("Simulation hat das falsche Programm geladen: %s" % sim.algo.m.__file__)
    ist_2 = str(getattr(sim.algo.m, "VERSION", "1")).startswith("2")
    if ist_2:
        # 2.0: Bewegung seit dem letzten Bild (Quelle siehe schatten_sim.Bewegung: wahr, sensor, k64, ohne)
        from schatten_sim import Bewegung
        quelle = Bewegung(sim, bewegung, tempo)
        alt_bild = sim.algo.bild

        def bild_mit_bewegung(img, *a, **k):
            bew = quelle.naechste()
            if bew is not None:
                sim.algo.zustand["bewegung"] = bew
            return alt_bild(img, *a, **k)
        sim.algo.bild = bild_mit_bewegung
    z = sim.lauf()
    takt = sim.takt
    fahr = np.array([w["run"] == 3 for w in takt])
    servo = np.array([w["servo_us"] for w in takt], float)
    # Rucke im echten Servo-Befehl (10-ms-Takt): Sprung und innerhalb von 50 ms zurueck
    n50 = n100 = 0
    for i in range(1, len(servo) - 5):
        if not fahr[i]:
            continue
        d = servo[i] - servo[i - 1]
        for schwelle in (50, 100):
            if abs(d) >= schwelle and any(-(servo[i + j] - servo[i]) * np.sign(d) > 0.6 * abs(d) for j in range(1, 6)):
                if schwelle == 50:
                    n50 += 1
                else:
                    n100 += 1
    b = sim.bilder_info
    gueltig = np.array([x["gueltig"] for x in b])
    if ist_2 and hasattr(sim.algo.m, "_abstaende_fuer"):
        # 2.0 meldet Zielpunkte im Abstand L (nicht Zeilen): Wahrheit dazu aus der Strecke
        from schatten_sim import wahrer_zielpunkt
        m = sim.algo.m
        d, x_auto = m._abstaende_fuer(m.Y_NAH, m.Y_MITTE, m.Y_FERN, m.X_MITTE)
        idx = None
        for x in b:
            idx = sim.strecke.naechster(x["x_mm"], x["y_mm"], idx_hint=idx).idx
            for k, L in zip(("nah", "mitte", "fern"), d):
                zp = wahrer_zielpunkt(sim.strecke, (x["x_mm"], x["y_mm"], x["psi"]), idx, L)
                x["wahr_" + k] = np.nan if zp is None else max(-2000.0, min(2000.0, (zp[0] - x_auto) / MM_PRO_PROMILLE))
    fehler = {}
    for k in ("nah", "mitte", "fern"):
        f = np.array([abs(x[k] - x["wahr_" + k]) * MM_PRO_PROMILLE for x in b if x["gueltig"] and np.isfinite(x["wahr_" + k])])
        fehler[k] = (float(np.median(f)), float(np.percentile(f, 95))) if len(f) else (None, None)
    # Verzug: um wie viele Bilder muss die Kamera-mitte verschoben werden, damit sie am besten zur Wahrheit passt?
    cam = np.array([x["mitte"] if x["gueltig"] else np.nan for x in b], float)
    wahr = np.array([x["wahr_mitte"] for x in b], float)
    beste = (None, -2.0)
    for lag in range(0, 9):
        a1, a2 = cam[lag:], wahr[:len(wahr) - lag]
        ok = np.isfinite(a1) & np.isfinite(a2)
        if np.sum(ok) > 50:
            r = np.corrcoef(a1[ok], a2[ok])[0, 1]
            if r > beste[1]:
                beste = (lag, r)
    dt_bild = (b[-1]["t_ms"] - b[0]["t_ms"]) / max(len(b) - 1, 1) if len(b) > 1 else 33.0
    dauer_min = max(np.sum(fahr) * 0.010 / 60.0, 1e-9)
    return "%s %.2f" % (strecke, gas), {
        "runden": z["runden"], "e_mit_mm": z["abweichung_mittel_mm"], "e_max_mm": z["abweichung_max_mm"],
        "raus": z["spur_verlassen"], "rucke_50": n50, "rucke_100": n100, "rucke_100_pro_min": n100 / dauer_min,
        "f_nah_mm": fehler["nah"][0], "f_mitte_mm": fehler["mitte"][0], "f_fern_mm": fehler["fern"][0],
        "f95_mitte_mm": fehler["mitte"][1], "ungueltig": int(np.sum(~gueltig)),
        "luecke_ms": laengste_luecke(gueltig, np.ones_like(gueltig)) * dt_bild,
        "verzug_ms": (beste[0] or 0) * dt_bild,
    }


# ------------------------------------------------------------------ Ausgabe
def tabelle(titel, daten, spalten, vergleich=None):
    print("\n" + titel)
    kopf = "%-28s" % "" + "".join("%11s" % s for s, _f in spalten)
    print(kopf)
    for name, d in daten.items():
        zeile = "%-28s" % name[:28]
        for s, f in spalten:
            v = d.get(s)
            txt = "-" if v is None else (f % v)
            if vergleich is not None and name in vergleich and vergleich[name].get(s) is not None and v is not None:
                txt = (f % vergleich[name][s]).strip() + ">" + txt.strip()
            zeile += "%11s" % txt
        print(zeile)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--programm", default=MAIN_1)
    ap.add_argument("--aufnahmen", help="Ordner mit auto_NNN-Unterordnern")
    ap.add_argument("--nur", nargs="*", help="nur diese Aufnahmen (z. B. auto_005)")
    ap.add_argument("--sim", action="store_true", help="auch die Simulationsszenarien")
    ap.add_argument("--kamera", default=KAMERA_JSON)
    ap.add_argument("--prozesse", type=int, default=2)
    ap.add_argument("--aus", default="")
    ap.add_argument("--vergleich", default="")
    ap.add_argument("--tempo", type=float, default=None, help="angenommenes Tempo in den Aufnahmen (mm/s), nur 2.0")
    ap.add_argument("--bewegung", default="wahr", choices=("wahr", "sensor", "gyro", "k64", "ohne"),
                    help="Simulation, nur 2.0: woher die Bewegung kommt (siehe schatten_sim.Bewegung)")
    ap.add_argument("--sim-tempo", type=float, default=None, help="Simulation, --bewegung k64: angenommenes Tempo (mm/s)")
    a = ap.parse_args()
    programm = os.path.abspath(a.programm)
    print("Programm:", programm)
    ergebnis = {"programm": programm, "aufnahmen": {}, "brennpunkte": {}, "sim": {}}
    jobs = []
    if a.aufnahmen:
        for name in sorted(T.AUFNAHMEN):
            if a.nur and name not in a.nur:
                continue
            o = os.path.join(a.aufnahmen, name)
            if os.path.isdir(o):
                jobs.append(("a", (programm, o, a.tempo)))
    if a.sim:
        for st in T.SIM_STRECKEN:
            for g in T.SIM_GAS:
                jobs.append(("s", (programm, os.path.abspath(a.kamera), st, g, T.SIM_DAUER_S, a.bewegung,
                                   a.sim_tempo)))
    t0 = time.time()
    with ProcessPoolExecutor(max(1, a.prozesse)) as ex:
        futs = [(art, ex.submit(lauf_aufnahme if art == "a" else lauf_sim, job)) for art, job in jobs]
        for art, fu in futs:
            name, erg = fu.result()
            if art == "a":
                ergebnis["aufnahmen"][name] = erg["gesamt"]
                ergebnis["brennpunkte"].update(erg["brennpunkte"])
            else:
                ergebnis["sim"][name] = erg
    print("fertig nach %.0f s" % (time.time() - t0))

    alt = json.load(open(a.vergleich)) if a.vergleich else {}
    if ergebnis["aufnahmen"]:
        tabelle("Aufnahmen (nur Fahrt; Spruenge/max in mm, Rucke im nachgerechneten Servo)", ergebnis["aufnahmen"],
                [("spruenge_40", "%d"), ("spruenge_75", "%d"), ("max_sprung_mm", "%.0f"), ("rucke_50", "%d"),
                 ("rucke_100", "%d"), ("rucke_100_pro_min", "%.1f"), ("ungueltig", "%d"), ("luecke_ms", "%d")],
                alt.get("aufnahmen"))
        tabelle("Brennpunkte (Stellen, an denen 1.0 gescheitert ist)", ergebnis["brennpunkte"],
                [("max_sprung_mm", "%.0f"), ("servo_spanne_us", "%.0f"), ("rucke_50", "%d"), ("rucke_100", "%d"),
                 ("ungueltig", "%d")], alt.get("brennpunkte"))
    if ergebnis["sim"]:
        tabelle("Simulation (echte Kamerageometrie, Einstellungen des Autos)", ergebnis["sim"],
                [("e_mit_mm", "%.0f"), ("e_max_mm", "%.0f"), ("raus", "%d"), ("rucke_100", "%d"), ("f_nah_mm", "%.0f"),
                 ("f_mitte_mm", "%.0f"), ("f_fern_mm", "%.0f"), ("ungueltig", "%d"), ("verzug_ms", "%.0f")],
                alt.get("sim"))
    if a.aus:
        with open(a.aus, "w", encoding="utf-8") as f:
            json.dump(ergebnis, f, indent=1, ensure_ascii=False)
        print("\ngespeichert:", a.aus)


if __name__ == "__main__":
    main()
