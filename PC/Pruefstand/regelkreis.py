"""Die ganze Kette im Kreis: echte Kamera-Software, echte K64-Logik und ein Auto, das sich wie unseres verhaelt.

    gerendertes Bild (mit dem eigenen Auto) -> Kamera/kamera_app.py -> $L, $P -> K64-Firmware (PC/Simulation/k64lib) -> Servo- und Gas-Puls
    -> Auto faehrt weiter -> naechstes Bild ...

Kamera- und K64-Code laufen unveraendert, auch das Profil geht wie am Auto mit $P an den K64. Das Auto ist an Dylans
Fahrten vom 22. und 23.12. vermessen (AUTO unten): Einschlag, Verzoegerung, Haengen der Lenkung, Reifen (Schraeglauf und
Haftung), schief sitzende Kamera und Tempo. Im Bild ist auch das eigene Auto zu sehen, es verdeckt die Randlinie, wenn es auf
ihr faehrt.

    python PC/Pruefstand/regelkreis.py                             drei Profile von beta.7, 4 Starts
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

import cv2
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
RADSTAND_M = 0.21

# Das Auto: Vorder- und Hinterraeder je zu einem Rad zusammengefasst, die Reifen halten nur eine begrenzte Querkraft. Gemessen
# am 23.12. an 12 Fahrten (auto_032 ... auto_037, Gas 190 bis 250): Die genauen Servo- und Gas-Pulse (aufgenommene $L-Zeilen noch
# einmal durch die K64-Logik geschickt) in das nachgebaute Auto gegeben, 354 Stuecke von je 1,3 s, und Weg, Abstand zur Mitte,
# Winkel und die Drehung von Bild zu Bild mit den Aufnahmen verglichen.
# WICHTIG: Bis beta.7 stand hier ein Auto, das 180 ms nach dem Puls dreht. Das echte dreht nach 110 bis 120 ms (gleich gemessen).
# Damit sah VOR 200 gut aus, auf der Strecke pendelte Otto. Neue Werte deshalb immer auch gegen die Verzoegerung pruefen.
# Gerechnet (4 Starts) / gefahren: Runde (s), groesster Abstand nach aussen links und rechts (Median, mm), Lenkweg (us/s):
#   gas_210_innen       4,71 / 4,57 | 115, 83 / 125, 89   |  570 / 539
#   gas_250_kurve_200   4,64 / 4,64 | 116, 43 / 181, 101  |  565 / 698
#   gas_210_frueh       4,68 / 4,78 |  91, 82 / 153, 140  |  817 / 1100
#   gas_210_frueh_innen 4,61 / 4,62 |  56, 75 / 108, 114  |  857 / 938
#   gas_250_frueh_innen 4,55 / 4,71 |  37, 48 / 183, 175  | 1229 / 1278
# Das echte Auto treibt also weiter hinaus als dieses hier, mit Gas 250 um 6 bis 15 cm. Dem Lenkweg kann man eher trauen.
AUTO = dict(
    lenk_links=1.146e-3, lenk_rechts=1.257e-3,   # Einschlag der Vorderraeder (rad) je us Servo-Puls neben der Lenkmitte
    lenkmitte_us=1335.0,             # geradeaus, bei LV = -40 (Spurstangen wie seit 22.12.)
    totzeit_ms=91.0, traegheit_ms=5.0,   # Puls -> Raeder (dazu im Mittel 10 ms PWM)
    haft_us=0.0,                     # die Lenkung haengt: so weit laeuft der Servo voraus, bis die Raeder nachkommen
    vorn_links=0.436, vorn_rechts=0.496,         # so viel Querkraft halten die Vorderreifen (Anteil der Last), Links-/Rechtskurve
    hinten_links=0.469, hinten_rechts=0.536,     # Hinterreifen
    steif_vorn=6.09, steif_hinten=3.98, reifen_form=1.034,   # Verlauf der Querkraft ueber dem Schraeglauf (Pacejka B, C)
    schwerpunkt_mm=60.0,             # der Schwerpunkt liegt so weit hinter der Vorderachse (Radstand 210 mm)
    drehtraegheit=0.00527,           # Traegheitsmoment / Masse (m^2)
    tempo_mm_s=569.0,                # bei 1070 us geradeaus; anderes Gas im Verhaeltnis von E.TEMPO_TABELLE
    tempo_auf_ms=218.0, tempo_ab_ms=218.0, tempo_max=5.45,   # so traege wird es schneller / langsamer, hoechstens m/s^2
    bremst_links=1.46, bremst_rechts=0.97,       # so stark bremsen die eingeschlagenen Vorderraeder (1 = volle Querkraft)
    schraege_grad=3.2,               # die Kamera schaut so weit nach links neben die Laengsachse des Autos
    versatz_us=0.0,                  # die ganze Lenkung steht so viel us weiter rechts, ohne dass Kamera und K64 es wissen
)
KAMERA_MS = 27.0                     # vom Bild bis die $L-Zeile beim K64 ist
TEMPO_ALPHA7 = ((1000, 0.0), (1030, 0.0), (1063, 170.0), (1103, 360.0))   # so stand es bis 3.0.0-alpha.7

_ST = _RD = None
_DINGE = 0                           # Dinge neben der Strecke (Schuhe, Papier, Kabel ...): Saat, 0 = keine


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


def _reifen(schraeglauf, steif, form):
    """Querkraft eines Reifens (Anteil von dem, was er hoechstens haelt) bei diesem Schraeglauf (rad)."""
    return math.sin(form * math.atan(steif * schraeglauf))


def _strecke():
    global _ST, _RD
    if _ST is None:
        km, KameraRenderer, Licht, Strecke = pruefe._sim_teile()
        _ST = Strecke.aus_dict(HEIM)
        w = _ST.welt(seed=3)
        if _DINGE:
            dinge_hinlegen(w, _DINGE)
        _RD = KameraRenderer(km, w, Licht())
    return _ST, _RD


def dinge_hinlegen(w, saat, anzahl=60):
    """Dunkle und helle Dinge auf den Boden neben der Strecke malen (Welt w): Dort findet die Kamera falsche Kanten."""
    r = np.random.default_rng(saat)
    bild = w.hell.copy()
    f = 1.0 / w.mm_pro_px
    for _ in range(anzahl):
        x, y = int(r.uniform(0, w.b)), int(r.uniform(0, w.h))
        a, b = r.uniform(60, 180) * f, r.uniform(15, 60) * f
        cv2.ellipse(bild, (x, y), (int(a), int(b)), float(r.uniform(0, 180)), 0, 360, float(r.choice((25.0, 45.0, 170.0, 225.0))), -1)
    w.hell = np.where(w.mat == 0, bild, w.hell).astype(np.float32)


def auto_ins_bild(img, servo_us):
    """Das eigene Auto ins Bild malen, wie es in Dylans Aufnahmen aussieht (gemessen 23.12.): Stossstange, Vorderraeder
    (mitgelenkt), dahinter die Elektronik. Es verdeckt die Randlinie, wenn das Auto auf ihr faehrt."""
    cv2.rectangle(img, (120, 212), (180, 239), 70, -1)
    cv2.rectangle(img, (128, 214), (160, 232), 110, -1)
    cv2.circle(img, (146, 235), 5, 250, -1)
    cv2.ellipse(img, (182, 212), (10, 9), 0, -90, 120, 60, 1)
    cv2.rectangle(img, (132, 184), (162, 214), 28, -1)
    cv2.rectangle(img, (112, 196), (180, 202), 30, -1)
    w = (servo_us - 1355.0) / 385.0 * -24.0
    for x in (117, 177):
        cv2.fillConvexPoly(img, cv2.boxPoints(((x, 198), (16, 25), w)).astype(np.int32), 26)
    cv2.fillConvexPoly(img, np.array([(123, 171), (171, 171), (174, 178), (165, 186), (129, 186), (119, 178)], np.int32), 24)
    return img


def fahren(profil, runden=1.4, seed=1, faktor_tempo=1.0, wissen=1.0, rauschen=6.0, fps=40.0, start_d=0.0, auto=None,
           werte=None, kamera=None, alpha7=False, bilder=None):
    """Eine Fahrt auf der Acht zu Hause. profil: Name aus einstellungen.PROFILE.
    faktor_tempo: das Auto faehrt so viel schneller als gemessen, Kamera und K64 wissen davon (TEMPO_TABELLE, TEMPO).
    wissen: das Auto faehrt noch einmal so viel schneller, ohne dass sie es wissen.
    auto: andere Werte fuer AUTO. werte: andere $P-Werte als im Profil. kamera: andere Werte aus KAMERA_STANDARD.
    alpha7: Kamera wie bis 3.0.0-alpha.7 (Schraege nicht herausgerechnet, alte TEMPO_TABELLE).
    bilder: Liste, in die je Bild (Zeit, Pose, Ergebnis, Suche, Servo-Puls laut K64-Status) kommt.
    -> dict mit P = Zeilen (Zeit ms, s, d hinten, Winkel, Servo-Puls, d vorn, Kruemmung, Tempo, Gas-Puls)"""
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
        app.spur.kurven_werte(kw)
        app.halt_m = kw["HALT"]
        k = K64(0)
        k.set_poti_lenkung(True)
        bed = Bedienung(dip=[True, False, False, False])
        s0 = 300.0
        X, Y, p = st.punkt(s0)
        X, Y = X - start_d * math.sin(p), Y + start_d * math.cos(p)     # Hinterachse, p = Laengsachse des Autos
        idx = int(np.argmin(np.abs(np.asarray(st.s) - s0)))
        T_f = 1000.0 / fps
        zum_k64, zur_kamera = deque(), deque()
        dq = deque([1355.0] * int(A["totzeit_ms"]))
        lage = 1355.0                                # wirksamer Servo-Puls nach Totzeit und Traegheit
        servo = puls = rad = 1355.0                  # rad: wo die Raeder stehen (wie lage, ausser die Lenkung haengt)
        mitte = A["lenkmitte_us"] + lv + 40.0 + A["versatz_us"]
        lh = A["schwerpunkt_mm"] / 1000.0            # Schwerpunkt bis Vorderachse, lb: bis Hinterachse
        lb = RADSTAND_M - lh
        esc, v, vy, dreh = 1000, 0.0, 0.0, 0.0       # Tempo laengs (mm/s) und quer (m/s, Schwerpunkt), Drehung (rad/s, + = links)
        t = 0
        t_bild = t_alt = 0.0
        weg, s_alt, t_los = 0.0, s0, None
        P, n_ung, n_bild, n_spr, w_alt, fehler = [], 0, 0, 0, None, None
        ziel = runden * st.laenge
        while weg < ziel and t < 240000:
            faehrt = t_los is not None
            if t >= t_bild:
                img = auto_ins_bild(rd.render(pruefe.kamera_pose((X, Y, p), A["schraege_grad"])), rad)
                while zur_kamera and zur_kamera[0][0] <= t:
                    app.zeile_vom_k64(zur_kamera.popleft()[1])
                e, senden = app.bild(bytearray(img.tobytes()), t - t_alt if n_bild else 0.0)
                if bilder is not None and faehrt:
                    bilder.append((t, (X, Y, p), e, app.spur.art, app.k64["servo_us"] if app.k64 else 0))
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
            h = A["haft_us"]
            rad = min(max(rad, lage - h), lage + h)
            if faehrt:
                z = rad - mitte
                lenk = z * (A["lenk_links"] if z > 0 else A["lenk_rechts"])
                u, vx = max(v / 1000.0, 0.15), v / 1000.0
                qv = -_reifen(math.atan2(vy + lh * dreh, u) - lenk, A["steif_vorn"], A["reifen_form"])
                qh = -_reifen(math.atan2(vy - lb * dreh, u), A["steif_hinten"], A["reifen_form"])
                fv = 9.81 * lb / RADSTAND_M * qv * (A["vorn_links"] if qv > 0 else A["vorn_rechts"])        # je kg Masse
                fh = 9.81 * lh / RADSTAND_M * qh * (A["hinten_links"] if qh > 0 else A["hinten_rechts"])
                soll = A["tempo_mm_s"] / 1000.0 * faktor_tempo * wissen * _tabelle(alt, esc, True) / _tabelle(alt, 1070)
                zug = (soll - vx) / (A["tempo_auf_ms"] if soll > vx else A["tempo_ab_ms"]) * 1000.0
                zug = max(-A["tempo_max"], min(A["tempo_max"], zug))
                brems = A["bremst_links"] if qv > 0 else A["bremst_rechts"]
                v += zug + vy * dreh - fv * math.sin(lenk) * brems      # m/s^2 mal 1 ms = mm/s
                v = max(v, 0.0)
                vy, dreh = (vy + (fv * math.cos(lenk) + fh - vx * dreh) * 0.001,
                            dreh + (lh * fv * math.cos(lenk) - lb * fh) / A["drehtraegheit"] * 0.001)
                vq = (vy - lb * dreh) * 1000.0                      # Hinterachse quer (mm/s)
                X += (v * math.cos(p) - vq * math.sin(p)) * 0.001
                Y += (v * math.sin(p) + vq * math.cos(p)) * 0.001
                p += dreh * 0.001
                if t % 5 == 0:
                    n = st.naechster(X, Y, idx)
                    idx = n.idx
                    weg += (n.s - s_alt + st.laenge / 2) % st.laenge - st.laenge / 2
                    s_alt = n.s
                    d_v = st.naechster(X + 210 * math.cos(p), Y + 210 * math.sin(p), idx).e
                    P.append((t, n.s, n.e, (p - n.psi + math.pi) % (2 * math.pi) - math.pi, servo, d_v,
                              -dreh / max(v / 1000.0, 0.05), v, esc))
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
    """n verschiedene Fahrten: Bildrauschen, Startplatz, Bildrate, dazu Kamera-Schraege und Hinterreifen leicht anders."""
    r = np.random.default_rng(seed)
    return [dict(seed=k, start_d=float(r.uniform(-40, 40)), fps=float(r.uniform(37, 44)),
                 auto=dict(schraege_grad=AUTO["schraege_grad"] + float(r.uniform(-1, 1)),
                           steif_hinten=AUTO["steif_hinten"] * float(r.uniform(0.85, 1.15))))
            for k in range(n)]


def _mal(f, *namen):
    return dict(auto={n: f * AUTO[n] for n in namen})


_LENK, _VORN, _HINTEN = ("lenk_links", "lenk_rechts"), ("vorn_links", "vorn_rechts"), ("hinten_links", "hinten_rechts")
STRESS = [("wie gemessen", {}),
          ("Lenkung 15 % schwaecher", _mal(0.85, *_LENK)),
          ("Lenkung 15 % staerker", _mal(1.15, *_LENK)),
          ("Lenkung 35 us weiter rechts", dict(auto=dict(versatz_us=35.0))),    # so war es bei auto_020 Fahrt 1
          ("Lenkung 35 us weiter links", dict(auto=dict(versatz_us=-35.0))),
          ("Lenkung haengt, 50 us", dict(auto=dict(haft_us=25.0))),
          ("Lenkung haengt, 100 us", dict(auto=dict(haft_us=50.0))),
          ("Verzoegerung 20 ms kuerzer", dict(auto=dict(totzeit_ms=AUTO["totzeit_ms"] - 20.0))),
          ("... und Rauschen 15 Promille", dict(auto=dict(totzeit_ms=AUTO["totzeit_ms"] - 20.0), rauschen=15.0)),
          ("Verzoegerung 40 ms laenger", dict(auto=dict(totzeit_ms=AUTO["totzeit_ms"] + 40.0))),
          ("Hinterreifen weicher", _mal(0.7, "steif_hinten")),
          ("Hinterreifen steifer", _mal(1.4, "steif_hinten")),
          ("Kamera 2 Grad weniger schief", dict(auto=dict(schraege_grad=AUTO["schraege_grad"] - 2.0))),
          ("Kamera 2 Grad schiefer", dict(auto=dict(schraege_grad=AUTO["schraege_grad"] + 2.0))),
          ("6 % schneller als gedacht", dict(wissen=1.06)),
          ("15 % schneller als gedacht", dict(wissen=1.15)),
          ("15 % langsamer als gedacht", dict(wissen=0.85)),
          ("Reifen halten 10 % weniger", _mal(0.9, *(_VORN + _HINTEN))),
          ("Reifen halten 10 % mehr", _mal(1.1, *(_VORN + _HINTEN))),
          ("Vorderreifen halten 10 % weniger", _mal(0.9, *_VORN)),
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
    ap.add_argument("--profil", nargs="+", default=["gas_210_beide", "gas_210_aussen", "gas_250_aussen"])
    ap.add_argument("--tempo", nargs="+", type=float, default=[540.0], help="Tempo in mm/s (gemessen: 540 bei 1070 us)")
    ap.add_argument("--starts", type=int, default=4)
    ap.add_argument("--runden", type=float, default=1.4)
    ap.add_argument("--stress", action="store_true", help="Auto absichtlich anders als gedacht, je ein Start")
    ap.add_argument("--alpha7", action="store_true", help="Kamera wie bis 3.0.0-alpha.7 (Schraege, Tempotabelle)")
    ap.add_argument("--dinge", type=int, default=0, help="Dinge neben der Strecke (Schuhe, Papier ...): Saat, 0 = keine")
    a = ap.parse_args()
    global _DINGE
    _DINGE = a.dinge
    for v in a.tempo:
        f = v / 540.0
        if a.stress:
            faelle = [dict(s, profil=p, faktor_tempo=f, runden=a.runden, alpha7=a.alpha7) for _, s in STRESS for p in a.profil]
            M = [mass(r) for r in viele(faelle)]
            print("%.2f m/s, groesste Abweichung (RMS) in mm, X = Not-Stopp oder neben der Strecke" % (v / 1000))
            print("%-34s" % "" + "".join("%20s" % p for p in a.profil))
            for i, (n, _) in enumerate(STRESS):
                z = M[i * len(a.profil):(i + 1) * len(a.profil)]
                print("%-34s" % n + "".join("%20s" % ("X" if m["fehler"] else "%.0f (%.0f)" % (m["max_mm"], m["rms_mm"]))
                                            for m in z))
        else:
            st = starts(a.starts)
            faelle = [dict(s, profil=p, faktor_tempo=f, runden=a.runden, alpha7=a.alpha7) for p in a.profil for s in st]
            R = viele(faelle)
            for i, p in enumerate(a.profil):
                print("%.2f m/s  %s" % (v / 1000, zeile(p, [mass(r) for r in R[i * len(st):(i + 1) * len(st)]])))


if __name__ == "__main__":
    main()
