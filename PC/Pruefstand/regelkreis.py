"""Die ganze Kette im Kreis: echte Kamera-Software, echte K64-Logik und ein Auto, das sich wie unseres verhaelt.

    gerendertes Bild -> Kamera/kamera_app.py -> $L, $P -> K64-Firmware (PC/Simulation/k64lib) -> Servo- und Gas-Puls
    -> Auto faehrt weiter -> naechstes Bild ...

Kamera- und K64-Code laufen unveraendert, auch das Profil geht wie am Auto mit $P an den K64. Das Auto ist an Dylans
sechs Fahrten vom 23.12. vermessen (AUTO unten; bis 22.12. an auto_017): Lenkkurve, Verzoegerung, Haengen der Lenkung,
Schraeglauf in Kurven, schief sitzende Kamera und Tempo.

    python PC/Pruefstand/regelkreis.py                             Profile gas_190_innen und gas_210_innen, 4 Starts
    python PC/Pruefstand/regelkreis.py --profil pp_250 --tempo 540 810 1080 --starts 8
    python PC/Pruefstand/regelkreis.py --stress                    Auto absichtlich anders als gedacht
Je Fahrt eine Runde ausgewertet, das Anfahren zaehlt nicht. "Rad auf der Linie" heisst: Vorder- oder Hinterachse mehr als
170 mm neben der Mitte (halbe Spur 255 mm minus halbe Autobreite 85 mm).
"""
import argparse
import math
import multiprocessing
import os
import random
import sys
from collections import deque

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import pruefe  # noqa: E402  (stellt die Pfade ein)

import einstellungen as E  # noqa: E402

RADIUS_MM = 450.0
HEIM = {"name": "heim", "titel": "Acht zu Hause", "start": [0.0, 0.0, 0.0],
        "teile": [["gerade", RADIUS_MM]] + [["kurve", RADIUS_MM, 45.0]] * 6 + [["gerade", 2 * RADIUS_MM]] +
                 [["kurve", RADIUS_MM, -45.0]] * 6 + [["gerade", RADIUS_MM]]}
RAND_MM = 170.0

# Das Auto, gemessen am 23.12. an auto_027 ... auto_029 (Gas 150, 170, 190, je zwei Fahrten; streckenplan.py). Seit dem
# 22.12. sind die Spurstangen verstellt (LV = -40), und die neue Mutter am Lenkschieber laesst die Lenkung etwas haengen.
# Rundenzeiten: gerechnet 5,75 / 5,30 / 4,95 s, gefahren 5,72 / 5,20 / 4,78 s. Neben der Mitte passt es auf ca. 3-4 cm. Mit
# mehr Gas treibt das echte Auto schneller nach aussen als das gerechnete.
AUTO = dict(
    lenkkurve=((900, 3.38), (980, 2.84), (1060, 2.26), (1100, 2.00), (1150, 1.47), (1200, 1.06), (1250, 0.71), (1300, 0.29),
               (1355, 0.13), (1400, 0.0), (1440, -0.29), (1500, -0.61), (1560, -1.10), (1620, -1.68), (1680, -2.03),
               (1740, -2.39), (1820, -2.73)),    # Servo-Puls (us) -> Kruemmung der Bahn (1/m, + = rechts), mit LV verschoben.
                                     # Gemessen ist 980 ... 1740 mit LV = -40, der Rest ist verlaengert
    drehpunkt_mm=100.0,              # das Auto dreht sich um einen Punkt so weit vor der Hinterachse (Schraeglauf)
    schraege_grad=4.5,               # die Kamera schaut so weit nach links neben die Fahrtrichtung
    totzeit_ms=95, traegheit_ms=30.0,    # Puls -> Drehung (dazu im Mittel 10 ms PWM)
    langsam_anteil=0.27, langsam_ms=150.0,   # so viel der Drehung kommt langsamer nach
    tempo_mm_s=550.0, tempo_rechts=8.0, tempo_links=31.0,    # bei 1070 us geradeaus, langsamer je 1/m Kruemmung;
                                     # bei anderem Gas im Verhaeltnis von E.TEMPO_TABELLE. Rechte Schleife 7 % schneller als links
    tempo_ms=700.0,                  # so traege aendert sich das Tempo
    versatz_us=0.0,                  # die ganze Lenkung steht so viel us weiter rechts, ohne dass Kamera und K64 es wissen
                                     # (bis 22.12.: 5 von 17 Fahrten ca. 20-28, seit der Mutter in 6 Fahrten hoechstens 10).
                                     # Bekannt ist LENK_VERSATZ_US (LV), gilt auch hier
    haft_us=25.0, haft_ende_us=20.0, # die Lenkung haengt: so weit laeuft der Servo voraus, bis die Raeder nachkommen, in der
                                     # Mitte und bei vollem Einschlag (halber Unterschied zwischen "von links" und "von rechts
                                     # kommend"). Beim Fahren 23.12.: 15-30, im Stand 35 (davor 50). Bis 22.12.: hoechstens 5
    untersteuern=0.08,               # bei mehr Tempo lenkt es schwaecher: Kruemmung / (1 + 0,08 v^2), v in m/s (bis 1,4 m/s)
)
KAMERA_MS = 27.0                     # vom Bild bis die $L-Zeile beim K64 ist
TEMPO_ALPHA7 = ((1000, 0.0), (1030, 0.0), (1063, 170.0), (1103, 360.0))   # so stand es bis 3.0.0-alpha.7

_ST = _RD = None


def _tabelle(T, x, weiter=False):
    if x <= T[0][0]:
        return T[0][1]
    for k in range(1, len(T)):
        if x <= T[k][0]:
            (a, va), (b, vb) = T[k - 1], T[k]
            return va + (vb - va) * (x - a) / (b - a)
    if weiter:                       # wie spur.Spur.tabelle: hinter dem Ende mit der letzten Steigung
        (a, va), (b, vb) = T[-2], T[-1]
        return vb + (vb - va) * (x - b) / (b - a)
    return T[-1][1]


def _strecke():
    global _ST, _RD
    if _ST is None:
        km, KameraRenderer, Licht, Strecke = pruefe._sim_teile()
        _ST = Strecke.aus_dict(HEIM)
        _RD = KameraRenderer(km, _ST.welt(seed=3), Licht())
    return _ST, _RD


def fahren(profil, runden=1.4, seed=1, faktor_tempo=1.0, wissen=1.0, rauschen=3.0, fps=40.0, start_d=0.0, auto=None,
           werte=None, kamera=None, alpha7=False, bilder=None):
    """Eine Fahrt auf der Acht zu Hause. profil: Name aus einstellungen.PROFILE.
    faktor_tempo: das Auto faehrt so viel schneller als gemessen, Kamera und K64 wissen davon (TEMPO_TABELLE, TEMPO).
    wissen: das Auto faehrt noch einmal so viel schneller, ohne dass sie es wissen.
    auto: andere Werte fuer AUTO. werte: andere $P-Werte als im Profil. kamera: andere INNEN_L, INNEN_R, HALT.
    alpha7: Kamera wie bis 3.0.0-alpha.7 (Schraege nicht herausgerechnet, alte TEMPO_TABELLE).
    bilder: Liste, in die je Bild (Zeit, Pose, Ergebnis) kommt.
    -> dict mit P = Zeilen (Zeit ms, s, d hinten, Winkel, Servo-Puls, d vorn, Kruemmung, Tempo)"""
    import boden
    import kamera_app
    from nxpsim.k64 import K64, Bedienung
    A = dict(AUTO)
    A.update(auto or {})
    st, rd = _strecke()
    rng = random.Random(seed)
    rd.rng = np.random.default_rng(1000 + seed)
    alt = E.TEMPO_TABELLE
    E.TEMPO_TABELLE = TEMPO_ALPHA7 if alpha7 else tuple((a, b * faktor_tempo) for a, b in alt)
    boden.schraege(0.0 if alpha7 else E.KAMERA_SCHRAEG_GRAD)
    try:
        app = kamera_app.KameraApp(profil)
        app.werte.update(werte or {})
        lv = float(app.werte["LV"])                  # Spurstangen verstellt: Auto, Kamera und K64 gleich
        app.spur.versatz_us = lv
        kw = dict(app.kamera_werte, **(kamera or {}))
        app.spur.innen_l, app.spur.innen_r, app.halt_m = float(kw["INNEN_L"]), float(kw["INNEN_R"]), kw["HALT"]
        k = K64(0)
        k.set_poti_lenkung(True)
        bed = Bedienung(dip=[True, False, False, False])
        s0 = 300.0
        X, Y, p = st.punkt(s0)
        X, Y = X - start_d * math.sin(p), Y + start_d * math.cos(p)     # Hinterachse, p = Laengsachse des Autos
        idx = int(np.argmin(np.abs(np.asarray(st.s) - s0)))
        c = A["drehpunkt_mm"] / 1000.0
        T_f = 1000.0 / fps
        zum_k64, zur_kamera = deque(), deque()
        dq = deque([1355.0] * int(A["totzeit_ms"]))
        lage = 1355.0                                # wirksamer Servo-Puls nach Totzeit und Traegheit
        kap_l = 0.0                                  # langsamer Teil der Drehung
        servo = puls = rad = 1355.0                  # rad: wo die Raeder stehen (wie lage, ausser die Lenkung haengt)
        esc, v, kap = 1000, 0.0, 0.0
        t = 0
        t_bild = t_alt = 0.0
        weg, s_alt, t_los = 0.0, s0, None
        P, n_ung, n_bild, n_spr, w_alt, fehler = [], 0, 0, 0, None, None
        ziel = runden * st.laenge
        while weg < ziel and t < 240000:
            faehrt = t_los is not None
            if t >= t_bild:
                img = rd.render(pruefe.kamera_pose((X, Y, p), A["schraege_grad"]))
                while zur_kamera and zur_kamera[0][0] <= t:
                    app.zeile_vom_k64(zur_kamera.popleft()[1])
                e, senden = app.bild(bytearray(img.tobytes()), t - t_alt if n_bild else 0.0)
                if bilder is not None and faehrt:
                    bilder.append((t, (X, Y, p), e, app.spur.art))
                if e.gueltig and rauschen:           # Rauschen der Zielpunkte wie in den Aufnahmen
                    import protokoll
                    e.werte = [int(round(w + rng.gauss(0.0, rauschen))) for w in e.werte]
                    senden = [protokoll.nachricht_L(app.seq - 1, 1 | (2 if e.kreuzung else 0), *e.werte, app.qualitaet,
                                                    app.gasabzug(e.kruemmung * 1000.0) if app.k64_neu else None)
                              if z.startswith("$L") else z for z in senden]
                if faehrt:
                    n_bild += 1
                    n_ung += not e.gueltig
                    if e.gueltig and w_alt is not None and max(abs(a - b) for a, b in zip(e.werte, w_alt)) > 300:
                        n_spr += 1
                    w_alt = e.werte if e.gueltig else w_alt
                else:
                    n_bild += 1
                zum_k64.append((t + KAMERA_MS, "".join(senden).encode()))
                t_alt = t
                t_bild += T_f if faehrt else 50.0     # im Stand reichen 20 Bilder/s
            while zum_k64 and zum_k64[0][0] <= t:
                k.rx(zum_k64.popleft()[1], t)
            if t % 10 == 0:
                bed.sw1 = 3500 <= t < 3600            # nach der Startphase SW1 druecken
                o = k.tick(t, bed)
                servo, esc = o["servo_us"], o["esc_us"]
                for z in k.take_tx().decode().splitlines():
                    zur_kamera.append((t + 6, z))
                if t_los is None and o["run"] == 3:
                    t_los = t
                    t_bild, n_bild = t, 0
                    app.e = None
                elif faehrt and o["run"] != 3:
                    fehler = "Not-Stopp (%s)" % {3: "Kamera", 4: "keine Linie"}.get(o["stop"], o["stop"])
                    break
            if t % 20 == 0:
                puls = servo
            dq.append(puls)
            lage += (dq.popleft() - lage) / A["traegheit_ms"]
            h = A["haft_ende_us"] + (A["haft_us"] - A["haft_ende_us"]) * max(0.0, 1.0 - abs(rad - 1355.0) / 380.0)
            rad = min(max(rad, lage - h), lage + h) if h > 0 else lage
            if faehrt:
                kap = _tabelle(A["lenkkurve"], rad - lv - A["versatz_us"]) / (1.0 + A["untersteuern"] * (v / 1000.0) ** 2)
                kap_l += (kap - kap_l) / A["langsam_ms"]
                kap += A["langsam_anteil"] * (kap_l - kap)
                gas = _tabelle(alt, esc, True) / _tabelle(alt, 1070)
                soll = (A["tempo_mm_s"] - (A["tempo_rechts"] * kap if kap > 0 else -A["tempo_links"] * kap)) * gas
                v += (soll * faktor_tempo * wissen - v) / A["tempo_ms"]
                r = p + c * kap                       # Fahrtrichtung der Hinterachse: laeuft in Kurven nach aussen
                X += v * math.cos(r) * 0.001
                Y += v * math.sin(r) * 0.001
                p -= v * kap * 1e-6
                if t % 5 == 0:
                    n = st.naechster(X, Y, idx)
                    idx = n.idx
                    weg += (n.s - s_alt + st.laenge / 2) % st.laenge - st.laenge / 2
                    s_alt = n.s
                    d_v = st.naechster(X + 210 * math.cos(p), Y + 210 * math.sin(p), idx).e
                    P.append((t, n.s, n.e, (p - n.psi + math.pi) % (2 * math.pi) - math.pi, servo, d_v, kap, v))
                    if abs(n.e) > 350:
                        fehler = "neben der Strecke"
                        break
            t += 1
        meldungen = list(app.meldungen)
        k.close()
    finally:
        E.TEMPO_TABELLE = alt
        boden.schraege(E.KAMERA_SCHRAEG_GRAD)
    return dict(P=np.array(P), fehler=fehler, ungueltig=n_ung, bilder=n_bild, spruenge=n_spr, runden=weg / st.laenge,
                meldungen=meldungen)


def mass(r, ab=0.35):
    """Zahlen ueber eine Runde nach dem Anfahren."""
    L, P = _strecke()[0].laenge, r["P"]
    leer = dict(max_mm=np.nan, rms_mm=np.nan, links_mm=np.nan, rechts_mm=np.nan, lenkweg=np.nan, runde_s=np.nan)
    if len(P) < 50:
        return dict(leer, fehler=r["fehler"] or "kurz", spruenge=r["spruenge"], ungueltig=r["ungueltig"])
    ds = (np.diff(P[:, 1]) + L / 2) % L - L / 2
    fort = np.r_[0, np.cumsum(ds)] / L
    Q = P[fort > ab]
    m = dict(leer)
    if len(Q) > 50:
        s, d = Q[:, 1], Q[:, 2]
        li, re = (s > 900) & (s < 2100), (s > 3900) & (s < 5100)
        so = Q[::20, 4]
        m = dict(max_mm=float(np.maximum(np.abs(d), np.abs(Q[:, 5])).max()), rms_mm=float(np.sqrt(np.mean(d ** 2))),
                 links_mm=float(-np.median(d[li])) if li.any() else np.nan,
                 rechts_mm=float(np.median(d[re])) if re.any() else np.nan,
                 lenkweg=float(np.abs(np.diff(so)).sum() / (len(so) * 0.1)),
                 runde_s=float((Q[-1, 0] - Q[0, 0]) / 1000.0 / (fort[-1] - ab)))
    elif r["fehler"]:
        m["max_mm"] = 999.0
    return dict(m, fehler=r["fehler"], spruenge=r["spruenge"] / max(r["runden"], 0.1), ungueltig=r["ungueltig"])


def _eine(a):
    return fahren(**a)


def viele(faelle, kerne=None):
    """Mehrere Fahrten gleichzeitig rechnen. faelle: Liste von dicts fuer fahren()."""
    _strecke()
    kerne = kerne or max(1, multiprocessing.cpu_count())
    if kerne == 1 or len(faelle) == 1:
        return [_eine(a) for a in faelle]
    art = "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
    with multiprocessing.get_context(art).Pool(kerne) as po:
        return po.map(_eine, faelle, chunksize=1)


def starts(n, seed=5):
    """n verschiedene Fahrten: Bildrauschen, Startplatz, Bildrate, dazu Kamera-Schraege und Schraeglauf leicht anders."""
    r = np.random.default_rng(seed)
    return [dict(seed=k, start_d=float(r.uniform(-40, 40)), fps=float(r.uniform(37, 44)),
                 auto=dict(schraege_grad=AUTO["schraege_grad"] + float(r.uniform(-1, 1)), drehpunkt_mm=float(r.uniform(80, 120))))
            for k in range(n)]


def _kurve(f=1.0, dx=0.0):
    return tuple((x + dx, k * f) for x, k in AUTO["lenkkurve"])


STRESS = [("wie gemessen", {}),
          ("Lenkung 15 % schwaecher", dict(auto=dict(lenkkurve=_kurve(0.85)))),
          ("Lenkung 15 % staerker", dict(auto=dict(lenkkurve=_kurve(1.15)))),
          ("Lenkung 35 us weiter rechts", dict(auto=dict(lenkkurve=_kurve(dx=35.0)))),    # so war es bei auto_020 Fahrt 1
          ("Lenkung 35 us weiter links", dict(auto=dict(lenkkurve=_kurve(dx=-35.0)))),
          ("Lenkung haengt nicht", dict(auto=dict(haft_us=0.0, haft_ende_us=0.0))),
          ("Lenkung haengt ueberall, 100 us", dict(auto=dict(haft_us=50.0, haft_ende_us=50.0))),
          ("Verzoegerung 40 ms kuerzer", dict(auto=dict(totzeit_ms=55))),
          ("Verzoegerung 40 ms laenger", dict(auto=dict(totzeit_ms=135))),
          ("Schraeglauf halb", dict(auto=dict(drehpunkt_mm=50.0))),
          ("Schraeglauf 1,5-fach", dict(auto=dict(drehpunkt_mm=150.0))),
          ("Kamera 2 Grad weniger schief", dict(auto=dict(schraege_grad=2.5))),
          ("25 % schneller als gedacht", dict(wissen=1.25)),
          ("25 % langsamer als gedacht", dict(wissen=0.75)),
          ("Rauschen 15 Promille", dict(rauschen=15.0))]


def zeile(name, ms):
    mx = np.array([m["max_mm"] for m in ms])
    raus = sum(1 for m in ms if m["fehler"])
    return ("%-34s groesste Abweichung %3.0f mm (Median), %3.0f mm (schlechteste) | RMS %2.0f mm | aussen links %3.0f, "
            "rechts %3.0f mm | Rad auf der Linie %d, raus %d von %d | Spruenge/Runde %.1f | Lenkweg %3.0f us/s | "
            "Runde %.1f s" % (name, np.nanmedian(mx), np.nanmax(mx), np.nanmedian([m["rms_mm"] for m in ms]),
                              np.nanmedian([m["links_mm"] for m in ms]), np.nanmedian([m["rechts_mm"] for m in ms]),
                              int((mx > RAND_MM).sum()), raus, len(ms), np.mean([m["spruenge"] for m in ms]),
                              np.nanmedian([m["lenkweg"] for m in ms]), np.nanmedian([m["runde_s"] for m in ms])))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profil", nargs="+", default=["gas_190_innen", "gas_210_innen"])
    ap.add_argument("--tempo", nargs="+", type=float, default=[540.0], help="Tempo in mm/s (gemessen: 540 bei 1070 us)")
    ap.add_argument("--starts", type=int, default=4)
    ap.add_argument("--runden", type=float, default=1.4)
    ap.add_argument("--stress", action="store_true", help="Auto absichtlich anders als gedacht, je ein Start")
    ap.add_argument("--alpha7", action="store_true", help="Kamera wie bis 3.0.0-alpha.7 (Schraege, Tempotabelle)")
    a = ap.parse_args()
    for v in a.tempo:
        f = v / 540.0
        if a.stress:
            faelle = [dict(s, profil=p, faktor_tempo=f, runden=a.runden, alpha7=a.alpha7) for _, s in STRESS for p in a.profil]
            M = [mass(r) for r in viele(faelle)]
            print("%.2f m/s, groesste Abweichung (RMS) in mm, X = Not-Stopp oder neben der Strecke" % (v / 1000))
            print("%-34s" % "" + "".join("%16s" % p for p in a.profil))
            for i, (n, _) in enumerate(STRESS):
                z = M[i * len(a.profil):(i + 1) * len(a.profil)]
                print("%-34s" % n + "".join("%16s" % ("X" if m["fehler"] else "%.0f (%.0f)" % (m["max_mm"], m["rms_mm"]))
                                            for m in z))
        else:
            st = starts(a.starts)
            faelle = [dict(s, profil=p, faktor_tempo=f, runden=a.runden, alpha7=a.alpha7) for p in a.profil for s in st]
            R = viele(faelle)
            for i, p in enumerate(a.profil):
                print("%.2f m/s  %s" % (v / 1000, zeile(p, [mass(r) for r in R[i * len(st):(i + 1) * len(st)]])))


if __name__ == "__main__":
    main()
