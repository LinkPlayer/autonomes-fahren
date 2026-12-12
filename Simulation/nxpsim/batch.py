"""Viele Simulationen ohne Oberflaeche (Regressionstest, Parameter-Suche).

Beispiel:
    python -m nxpsim.batch                 # Standard-Szenarien
    python -m nxpsim.batch --gas 0.3 0.4 0.5 --strecke oval kurs
Ergebnis: Tabelle in der Konsole + batch_ergebnis.csv
"""
import argparse
import copy
import csv
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .k64 import firmware_config
from .render import LICHT_VORLAGEN
from .simulation import SimEinstellungen, Simulation


def bewerte(sim):
    """Kennzahlen eines Laufs (zusaetzlich zur Zusammenfassung)."""
    erg = sim.zusammenfassung()
    b = [x for x in sim.bilder_info if x["v"] > 0.2]      # nur waehrend der Fahrt
    for k, name in enumerate(("nah", "mitte", "fern")):
        f = np.array([x[name] - x["wahr_" + name] for x in b
                      if x["gueltig"] and np.isfinite(x["wahr_" + name])])
        erg["fehler_%s_median" % name] = float(np.median(np.abs(f))) if len(f) else float("nan")
        erg["fehler_%s_p95" % name] = float(np.percentile(np.abs(f), 95)) if len(f) else float("nan")
        erg["fehler_%s_mittel" % name] = float(np.mean(f)) if len(f) else float("nan")
    erg["kreuzung_meldungen"] = int(sum(1 for x in b if x["kreuzung"]))
    erg["ziel_k64"] = int(sum(1 for e in sim.ereignisse if e[2].startswith("Start-/Ziellinie Nr.")))
    erg["ziel_wahr"] = int(sim.linie_wahr)
    erg["ungueltig"] = int(sum(1 for x in b if not x["gueltig"]))
    return erg


def _lauf(args):
    name, e = args
    t0 = time.time()
    sim = Simulation(e)
    sim.lauf()
    erg = bewerte(sim)
    erg["name"] = name
    erg["rechenzeit_s"] = time.time() - t0
    return erg


SPALTEN = [("name", "%-28s"), ("runden", "%3d"), ("rundenzeit", "%6.2f"), ("abweichung_mittel_mm", "%5.0f"),
           ("abweichung_max_mm", "%5.0f"), ("spur_verlassen", "%3d"), ("geschwindigkeit_mittel", "%5.2f"),
           ("fehler_nah_median", "%5.0f"), ("fehler_mitte_median", "%5.0f"), ("fehler_fern_median", "%5.0f"),
           ("fehler_mitte_p95", "%5.0f"), ("kreuzung_meldungen", "%4d"), ("ungueltig", "%4d"),
           ("ziel_k64", "%3d"), ("ziel_wahr", "%3d")]
KOPF = ["Szenario", "Rd", "t/Rd", "e_mit", "e_max", "raus", "v", "F_nah", "F_mit", "F_fern",
        "F95mi", "Kreuz", "ungl", "Ziel", "ZielW"]


def tabelle(ergebnisse, datei=None):
    print(" ".join("%6s" % k if i else "%-28s" % k for i, k in enumerate(KOPF)))
    for e in ergebnisse:
        e = dict(e)
        e["rundenzeit"] = float(np.mean(e["rundenzeiten_s"])) if e["rundenzeiten_s"] else float("nan")
        zeile = []
        for i, (k, fmt) in enumerate(SPALTEN):
            v = e.get(k)
            try:
                zeile.append((fmt % v) if i == 0 else ("%6s" % (fmt % v)))
            except TypeError:
                zeile.append("%6s" % "-")
        print(" ".join(zeile))
    if datei:
        with open(datei, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow([k for k, _ in SPALTEN])
            for e in ergebnisse:
                e = dict(e)
                e["rundenzeit"] = float(np.mean(e["rundenzeiten_s"])) if e["rundenzeiten_s"] else ""
                w.writerow([e.get(k, "") for k, _ in SPALTEN])


def szenarien(strecken=("oval", "kurs", "acht", "beispiel"), gase=(0.25, 0.35, 0.45), lichter=("normal",),
              dauer_s=30.0, seed=1):
    erg = []
    for st in strecken:
        for g in gase:
            for li in lichter:
                e = SimEinstellungen(strecke=st, gas=g, dauer_s=dauer_s, seed=seed)
                e.licht = copy.deepcopy(LICHT_VORLAGEN[li])
                erg.append(("%s gas %.2f %s" % (st, g, li if li != "normal" else ""), e))
    return erg


def lauf_alle(liste, prozesse=None):
    prozesse = prozesse or max(1, (os.cpu_count() or 2) - 1)
    if prozesse == 1:
        return [_lauf(x) for x in liste]
    with ProcessPoolExecutor(prozesse) as ex:
        return list(ex.map(_lauf, liste))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Viele Simulationen ohne Oberflaeche")
    ap.add_argument("--strecke", nargs="+", default=["oval", "kurs", "acht", "beispiel"])
    ap.add_argument("--gas", nargs="+", type=float, default=[0.25, 0.35, 0.45])
    ap.add_argument("--licht", nargs="+", default=["normal"], help=", ".join(LICHT_VORLAGEN))
    ap.add_argument("--dauer", type=float, default=30.0)
    ap.add_argument("--lenkung", type=float, default=0.0, help="max. Lenkeinschlag in Grad (0 = Standard)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--prozesse", type=int, default=0)
    ap.add_argument("--csv", default="batch_ergebnis.csv")
    ap.add_argument("--kamera", default="", help="Kalibrierung (pose.json mit lens) statt der Standardkamera, "
                    "z. B. ../Version2/geometrie/kamera_auto_vorlaeufig.json")
    a = ap.parse_args(argv)
    liste = szenarien(a.strecke, a.gas, a.licht, a.dauer, a.seed)
    if a.kamera:
        # echte Kamera: dann auch main.py mit den Einstellungen des echten Autos (nicht den alten Sim-Werten)
        for _n, e in liste:
            e.kamera_kalibrierung = os.path.abspath(a.kamera)
            e.kamera_wie_auto = True
    if a.lenkung > 0:
        # voller Ausschlag der Firmware (Mittel aus links und rechts) = a.lenkung Grad
        cfg = firmware_config()
        weg = (abs(cfg["servo_left"] - cfg["servo_center"]) +
               abs(cfg["servo_right"] - cfg["servo_center"])) / 2.0
        for _n, e in liste:
            e.fahrzeug.lenk_max_grad = a.lenkung
            e.fahrzeug.servo_us_pro_grad = weg / a.lenkung
    print("%d Simulationen ..." % len(liste))
    t0 = time.time()
    erg = lauf_alle(liste, a.prozesse or None)
    print("fertig nach %.0f s\n" % (time.time() - t0))
    tabelle(erg, a.csv)
    print("\nRd = Runden, e = Abstand Fahrzeugmitte zur Streckenmitte (mm), raus = Spur verlassen,")
    print("F = Fehler der Kamera gegen die Wahrheit (Promille, Median; F95 = 95 % der Bilder darunter),")
    print("Kreuz = Bilder mit Kreuzungs-Meldung, ungl = Bilder ohne gueltige Linie,")
    print("Ziel = vom K64 gezaehlte Start-/Ziellinien, ZielW = wirklich ueberfahren (nur Strecken mit Linie)")


if __name__ == "__main__":
    sys.exit(main())
