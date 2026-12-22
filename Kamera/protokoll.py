"""Protokoll Kamera <-> K64 (Version 2.1, 22.12.2026), Seite der Kamera.

Beschreibung: Kamera/Schnittstelle_Kamera_K64.md. Aenderungen nur zusammen mit dieser Datei und dem K64
(K64/Firmware/source/Car/camproto.c), beide Seiten gleichzeitig. Geprueft mit K64/Firmware/test/kreuztest.py.

  Kamera -> K64:  $L,<seq>,<flags>,<nah>,<mitte>,<fern>,<qualitaet>[,<kruemmung>]*CS
                  $P,<name>,<wert>*CS
  K64 -> Kamera:  $S,<seq>,<modus>,<zustand>,<stopgrund>,<lenkung>,<servo_us>,<esc_us>,<ubat_cV>,
                     <kp_x100>,<kd_ms>,<glaett_ms>[,<werte>]*CS
                  $Q,<name>,<wert>,<status>*CS
"""

GUELTIG = 1           # flags Bit 0: Linie gueltig
KREUZUNG = 2          # flags Bit 1: Kreuzung
ZIEL = 4              # flags Bit 2: Start-/Ziellinie im Nahbereich

MODI = {0: "FAHREN", 1: "SERVO-KAL", 2: "LENKTEST", 3: "MESSFAHRT"}
ZUSTAENDE = {0: "Startphase", 1: "bereit", 2: "Countdown", 3: "faehrt"}
STOPGRUENDE = {0: "-", 1: "Taster", 2: "DIP1 aus", 3: "Kamera-Timeout", 4: "keine Linie",
               5: "Betriebsart gewechselt", 6: "Ziel", 7: "Messfahrt zu Ende"}
Q_STATUS = {0: "uebernommen", 1: "ausserhalb der Grenzen", 2: "nicht im Stand", 3: "unbekannter Name"}
FAEHRT = 3            # Zustand "faehrt"
MESSFAHRT = 3         # Modus


def pruefsumme(s):
    """XOR aller Zeichen (ohne $ und *)."""
    cs = 0
    for ch in s:
        cs ^= ord(ch)
    return cs


def _zeile(s):
    return "$%s*%02X\n" % (s, pruefsumme(s))


def _begrenzt(v, grenze):
    v = int(v)
    return -grenze if v < -grenze else (grenze if v > grenze else v)


def nachricht_L(seq, flags, nah, mitte, fern, qualitaet, kruemmung=None):
    """$L-Zeile. kruemmung (1/km, + = rechts) nur fuer den K64 ab 3.0 (Version 2), sonst None."""
    s = "L,%d,%d,%d,%d,%d,%d" % (seq & 255, flags & 255, _begrenzt(nah, 2000), _begrenzt(mitte, 2000),
                                 _begrenzt(fern, 2000), max(0, min(100, int(qualitaet))))
    if kruemmung is not None:
        s += ",%d" % _begrenzt(kruemmung, 5000)
    return _zeile(s)


def nachricht_P(name, wert):
    """$P-Zeile: ein Einstellwert fuer den K64."""
    return _zeile("P,%s,%d" % (name, int(wert)))


def _pruefen(zeile, typ):
    """'$X,...*CS' -> Liste der Felder nach dem Typ, oder None (falscher Typ, Pruefsumme, Format)."""
    zeile = zeile.strip()
    if len(zeile) < 6 or zeile[0] != "$" or zeile[1] != typ or zeile[2] != ",":
        return None
    stern = zeile.rfind("*")
    if stern < 0 or stern + 3 != len(zeile):
        return None
    try:
        if int(zeile[stern + 1:], 16) != pruefsumme(zeile[1:stern]):
            return None
    except ValueError:
        return None
    return zeile[3:stern].split(",")


def lies_S(zeile):
    """$S-Zeile -> dict mit den Feldern (werte = None bei alter Firmware mit 12 Feldern), sonst None."""
    f = _pruefen(zeile, "S")
    if f is None or len(f) < 8:
        return None
    try:
        z = [int(x) for x in f]
    except ValueError:
        return None
    d = {"seq": z[0], "modus": z[1], "zustand": z[2], "stopgrund": z[3], "lenkung": z[4],
         "servo_us": z[5], "esc_us": z[6], "ubat_cV": z[7]}
    if len(z) >= 11:
        d["kp_x100"], d["kd_ms"], d["glaett_ms"] = z[8], z[9], z[10]
    d["werte"] = z[11] if len(z) >= 12 else None
    return d


def lies_Q(zeile):
    """$Q-Zeile -> (name, wert, status) oder None."""
    f = _pruefen(zeile, "Q")
    if f is None or len(f) != 3:
        return None
    try:
        return f[0], int(f[1]), int(f[2])
    except ValueError:
        return None
