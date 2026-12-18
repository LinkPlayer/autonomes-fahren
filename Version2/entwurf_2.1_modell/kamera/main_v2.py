"""Version 2.1 auf der Kamera (OpenMV RT1062): ein Programm, ohne 1.0.

Pro Bild: Graubild aufnehmen -> v2.verarbeite (Kantenbild mit Sobel, Kanten suchen, Spurmodell) -> $L an den K64
(UART1, P4) -> LEDs -> wahlweise Aufnahme auf die SD-Karte -> mit IDE: Modell ins Bild malen. Dazu liest die Kamera
den $S-Status des K64 mit: Lenkung und Zustand fuer die Bewegung des Autos, und wann aufgenommen wird.

Dateien auf die Kamera: alles aus Version2/auf_die_kamera auf die SD-Karte, in denselben Ordner (siehe LIESMICH.txt):
  main.py      = diese Datei (main_v2.py umbenannt)
  v2.py, kantenbild.py, kantensuche.py, spurmodell.py, boden.py, geometrie_tabelle.py   aus Version2/kamera
  sobel.mpy    vom anderen Team (nicht im Repo, Version2/README.md). Fehlt es, rechnet die Kamera das Kantenbild
               selbst (dasselbe Ergebnis, aber langsamer); das steht beim Start im Terminal.

LEDs: gruen = Spur gefunden, rot = keine Spur. Blinkt beim Start die blaue LED 5-mal schnell, konnte 2.1 nicht
geladen werden (Datei fehlt?): dann meldet die Kamera nur "ungueltig", das Auto faehrt nicht. Gibt 2.1 waehrend der
Fahrt einen Fehler, schaltet es sich ab und meldet ab da "ungueltig" (rote LED, der K64 haelt an). Der Fehler steht
im Terminal der IDE und in kamera_log.txt auf der SD-Karte.

Erster Test: Auto auf die Strecke stellen (Raeder in der Luft, Regler-Stecker ab), mit der IDE starten. Im Bild malt
2.1 die erwarteten Randlinien gestrichelt und die drei Zielpunkte als Kreuze: Sie sollen auf den Kanten bzw. der
Spurmitte liegen. Im Terminal stehen jede Sekunde die Bilder/s und alle 50 Bilder die Rechenzeit.

Protokoll zum K64: Kamera/Schnittstelle_Kamera_K64.md (seit 1.0 unveraendert).
"""
import math
import time
from array import array

V2_FEHLER = None
try:
    import v2
except Exception as _e:
    v2 = None
    V2_FEHLER = _e

# ---------------------------------------------------------------- Einstellungen
BAUD = 115200
BILD_DREHEN = False   # True, wenn die Kamera auf dem Kopf montiert ist (dreht um 180 Grad)
W, H = 320, 240       # QVGA, Graustufen
ZEICHNEN = True       # Modell ins Bild malen (nur wenn die IDE verbunden ist und dabei nicht aufgenommen wird)
ZEIT_AUSGEBEN = True  # alle 50 Bilder: Rechenzeit pro Bild im Terminal der IDE ...
TEILE_AUSGEBEN = True # ... und eine Zeile mit der Rechenzeit der Teile (Kantenbild, Suche, Messen ...)

# Bewegung des Autos seit dem letzten Bild (fuer die Vorhersage des Spurmodells): Fahrradmodell aus dem Servo-Wert im
# $S-Status des K64 (10x pro Sekunde) und einem angenommenen Tempo. Das Spurmodell schaetzt selbst, wie weit das Tempo
# daneben liegt (Tempo-Faktor in der Zeitausgabe). Trotzdem bitte grob messen (Zeit fuer 3 m).
TEMPO_MM_S = 500.0                    # Tempo bei FAHR_GAS_FEST_US (ESC 1070 us), mm/s, ungefaehr
LENK_MAX_GRAD = 35.0                  # Radeinschlag bei SERVO_LINKS / SERVO_RECHTS (Geodreieck, 30.11.)
SERVO_MITTE, SERVO_LINKS, SERVO_RECHTS = 1355, 1740, 980
RADSTAND_MM = 210.0
STATUS_ALT_MS = 500                   # aelterer $S-Status: so tun, als stuende das Auto
FAHREN = 3                            # Zustand "FAHREN" im $S-Status

# Aufnahme auf die SD-Karte (Ordner fahrten/auto_001, auto_002 ... im Format der Simulation), wie bei 1.0.
# Am PC mit Version2/pruefstand/pruefe.py oder Simulation/auswertung.py nachrechnen.
AUFNAHME = 0          # 0 = aus (fuer Fahrten), 1 = in FAHREN und LENKTEST (und 2 s danach), 2 = immer,
                      # 3 = solange die Kamera die Spur sieht (und 2 s danach),
                      # 4 = nur waehrend der Fahrt: K64 in FAHREN, ab dem Countdown bis 2 s nach dem Halt.
                      # Nur zur Fehlersuche einschalten, mit frisch formatierter oder neuer Karte: Eine langsame
                      # oder beschaedigte Karte kann die Kamera kurz aufhalten (03.12.).
AUFNAHME_JEDES = 2    # jedes n-te Bild speichern
AUFNAHME_ORDNER_BILDER = 250  # so viele Bilder (JPG) je Unterordner (t000, t001 ...): viele Dateien in einem
                      # Ordner machen das Speichern langsam (08.12.)
AUFNAHME_QUALITAET = 90    # JPG-Qualitaet (90: ca. 15-25 kB pro Bild)
AUFNAHME_MIT_IDE = False   # mit USB/IDE nicht aufnehmen: Dann haengt die Karte auch am PC
AUFNAHME_MAX_MB = 3000     # pro Einschalten hoechstens so viel
AUFNAHME_NACHLAUF_MS = 2000
AUFNAHME_START_MS = 2000   # fruehestens so lange nach dem Start anlegen (vorher sendet die Kamera schon normal)
AUFNAHME_STAU_MS = 120     # dauert das Speichern eines Bildes laenger: Aufnahme aus (der K64 haelt nach
                           # 150 ms ohne Kamera-Nachricht an, eine haengende Karte soll nie das Fahren stoeren)
AUFNAHME_LOG = True        # kamera_log.txt auf der Karte: Start, Fehler, Bildrate, Speicherzeiten (Fehlersuche)
SD = "/sdcard"        # Firmware 5: SD-Karte hier, interner Speicher unter /flash (dorthin nie)

MAX_ZEILEN = 200


def _nachricht_ersatz(seq, flags, nah, mitte, fern, qualitaet):
    """Wie v2.nachricht_L, fuer den Fall, dass v2.py fehlt (dann nur "ungueltig")."""
    s = "L,%d,%d,%d,%d,%d,%d" % (seq & 255, flags, nah, mitte, fern, qualitaet)
    cs = 0
    for ch in s:
        cs ^= ord(ch)
    return "$%s*%02X\n" % (s, cs)


nachricht_L = v2.nachricht_L if v2 is not None else _nachricht_ersatz

# ---------------------------------------------------------------- K64-Status und Bewegung
_k64 = {"servo": SERVO_MITTE, "zustand": 0, "t": None}
_t_bild = [None]


def k64_lesen(zeile):
    """'$S,seq,modus,zustand,stopp,lenkung,servo,esc,ubat[,kp_x100,kd_ms]*CS' -> (modus, zustand), sonst None.
    Merkt sich Zustand und Servo-Wert fuer bewegung()."""
    try:
        teile = zeile.split("*")[0].split(",")
        if teile[0] != "$S":
            return None
        modus, zustand = int(teile[2]), int(teile[3])
        _k64["zustand"] = zustand
        _k64["servo"] = int(teile[6])
        _k64["t"] = time.ticks_ms()
        return modus, zustand
    except (ValueError, IndexError):
        return None


def bewegung():
    """Fahrt und Drehung seit dem letzten Bild: Fahrradmodell aus dem Servo-Wert und dem angenommenen Tempo."""
    jetzt = time.ticks_ms()
    alt = _t_bild[0]
    _t_bild[0] = jetzt
    if alt is None:
        return None
    t = _k64["t"]
    if t is None or time.ticks_diff(jetzt, t) > STATUS_ALT_MS or _k64["zustand"] != FAHREN:
        return {"ds_mm": 0.0, "dpsi_rad": 0.0}
    s = _k64["servo"]
    if s >= SERVO_MITTE:
        winkel = LENK_MAX_GRAD * (s - SERVO_MITTE) / (SERVO_LINKS - SERVO_MITTE)        # + = links
    else:
        winkel = -LENK_MAX_GRAD * (SERVO_MITTE - s) / (SERVO_MITTE - SERVO_RECHTS)
    ds = TEMPO_MM_S * time.ticks_diff(jetzt, alt) / 1000.0
    dpsi = ds * math.tan(winkel * 0.017453292519943295) / RADSTAND_MM
    # Das Tempo ist nur angenommen: das Spurmodell schaetzt den Faktor (wahres / angenommenes Tempo) selbst und
    # rechnet Weg und Drehung damit hoch. Uebrig bleibt die Unsicherheit der Lenkung (Spiel, Status 0,1 s alt).
    return {"ds_mm": ds, "dpsi_rad": dpsi, "sigma_ds_mm": 0.05 * ds + 0.5, "sigma_dpsi_rad": 0.2 * abs(dpsi) + 0.005,
            "tempo_geschaetzt": True, "dpsi_aus_tempo": True}


# ---------------------------------------------------------------- Aufnahme auf SD-Karte
# Format nxp-fahrt/1 wie die Simulation: meta.json, Bilder als JPG (t000/b00000.jpg ...), bilder.csv (pro Bild Zeit,
# Werte, $L und die letzte $S-Zeile vom K64). Fehler beim Schreiben schalten nur die Aufnahme ab, nie die Erkennung.

def aufnahme_noetig(art, k64, k64_frisch, gueltig=False):
    """Soll dieses Bild gespeichert werden (ohne Nachlauf)? k64 = (modus, zustand)."""
    if art == 2:
        return True
    if art == 3:
        return gueltig
    if art not in (1, 4) or k64 is None or not k64_frisch:
        return False
    if art == 4:
        return k64[0] == 0 and k64[1] in (2, 3)   # FAHREN: Countdown oder Fahrt
    return k64[0] in (0, 2)   # FAHREN (auch stehend) oder LENKTEST: Die Kamera lenkt


def _leer_loeschen(ordner):
    """Ordner einer frueheren Aufnahme ohne Bilder entfernen."""
    import os
    try:
        namen = os.listdir(ordner)
        if "b00000.jpg" in namen or "t000" in namen:
            return
        if "bilder.u8" in namen and os.stat(ordner + "/bilder.u8")[6] > 0:
            return
        for name in namen:
            os.remove(ordner + "/" + name)
        os.rmdir(ordner)
    except OSError:
        pass


class Aufnahme:
    def __init__(self, sd, meta):
        import os
        import json
        basis = sd + "/fahrten"
        try:
            os.mkdir(basis)
        except OSError:
            pass
        nr = 0
        for name in os.listdir(basis):
            if name.startswith("auto_"):
                try:
                    nr = max(nr, int(name[5:]))
                except ValueError:
                    continue
                _leer_loeschen(basis + "/" + name)
        meta["name"] = "auto_%03d" % (nr + 1)
        self.ordner = basis + "/" + meta["name"]
        os.mkdir(self.ordner)
        f = open(self.ordner + "/meta.json", "w")
        f.write(json.dumps(meta))
        f.close()
        self.f_csv = open(self.ordner + "/bilder.csv", "w")
        self.f_csv.write("idx,t_ms,bild_nr,gueltig,flags,nah,mitte,fern,qualitaet,"
                         "dauer_ms,schreib_ms,nachricht,k64_status\n")
        self.n = 0
        self.mb = 0.0
        self.max_mb = AUFNAHME_MAX_MB
        self.t0 = None
        self.t_sichern = 0
        self.schreib_ms = 0
        self.max_ms = 0             # laengstes Speichern seit dem letzten Log-Eintrag
        self.summe_ms = 0
        self.n_log = 0

    def bild(self, img, jetzt, bild_nr, gueltig, flags, werte, qualitaet, dauer_ms, nachricht, k64_status):
        t_a = time.ticks_ms()
        if self.t0 is None:
            self.t0 = jetzt
            self.t_sichern = jetzt
        teil = self.ordner + "/t%03d" % (self.n // AUFNAHME_ORDNER_BILDER)
        if self.n % AUFNAHME_ORDNER_BILDER == 0:
            import os
            os.mkdir(teil)
        img.save(teil + "/b%05d.jpg" % self.n, quality=AUFNAHME_QUALITAET)
        self.f_csv.write('%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,"%s","%s"\n' % (
            self.n, time.ticks_diff(jetzt, self.t0), bild_nr, 1 if gueltig else 0, flags,
            werte[0], werte[1], werte[2], qualitaet, dauer_ms, self.schreib_ms,
            nachricht.strip(), k64_status.strip()))
        self.n += 1
        self.mb += 0.025
        if time.ticks_diff(jetzt, self.t_sichern) >= 2000:
            self.sichern(jetzt)
        self.schreib_ms = time.ticks_diff(time.ticks_ms(), t_a)

    def sichern(self, jetzt):
        """Gepuffertes auf die Karte schreiben: Bei Stromausfall bleibt alles bis hierhin."""
        self.f_csv.flush()
        self.t_sichern = jetzt


def sd_log(text):
    """Eine Zeile an kamera_log.txt auf der Karte anhaengen (Zeit seit dem Einschalten) und ausgeben."""
    zeile = "%8.1f s  %s" % (time.ticks_ms() / 1000.0, text)
    print(zeile)
    if not AUFNAHME_LOG:
        return
    try:
        f = open(SD + "/kamera_log.txt", "a")
        f.write(zeile + "\n")
        f.close()
    except Exception:
        pass


def sd_bereit():
    """Ist die Karte unter SD erreichbar? Sonst einmal selbst einhaengen: Manche Karten sind beim
    Einschalten noch nicht bereit, dann startet die Kamera aus dem internen Speicher (OpenMV-Forum).
    -> "da", "selbst eingehaengt" oder None"""
    import os
    try:
        os.stat(SD)
        return "da"
    except OSError:
        pass
    try:
        import machine
        karte = machine.SDCard()
        try:
            fs = os.VfsFat(karte)
            os.mount(fs, SD)
        except AttributeError:
            import vfs
            vfs.mount(vfs.VfsFat(karte), SD)
        os.stat(SD)
        return "selbst eingehaengt"
    except Exception as e:
        print("SD-Karte nicht einhaengbar:", e)
        return None


def aufnahme_starten():
    # Kein os.statvfs: Das zaehlt bei FAT32 unter Umstaenden die ganze Zuordnungstabelle durch und
    # haelt die Kamera dann Sekunden auf. Ist die Karte voll, bricht das Schreiben ab (Aufnahme aus).
    import os
    t0 = time.ticks_ms()
    karte = sd_bereit()
    if karte is None:
        print("Aufnahme aus: keine SD-Karte (%s)" % SD)
        return None
    fw = "?"
    try:
        import omv
        fw = omv.version_string()
    except Exception:
        pass
    sd_log("=== Kamera-Start (Firmware %s), Version %s, main.py laeuft aus %s, Karte %s (%d ms)" % (
        fw, v2.VERSION if v2 else "? (v2.py fehlt)", os.getcwd(), karte, time.ticks_diff(time.ticks_ms(), t0)))
    meta = {"format": "nxp-fahrt/1", "quelle": "auto", "fps": 30.0, "firmware": fw,
            "bild": {"breite": W, "hoehe": H},
            "main_py": {"BILD_DREHEN": BILD_DREHEN},
            "aufnahme": {"art": AUFNAHME, "jedes": AUFNAHME_JEDES, "jpg": 1,
                         "ordner_bilder": AUFNAHME_ORDNER_BILDER}}
    if v2 is not None:
        meta["version"] = v2.VERSION
        meta["kamera_parameter"] = {"X_MITTE": v2.X_MITTE, "Y_START": v2.Y_START, "Y_ENDE": v2.Y_ENDE,
                                    "AUTO_OBEN": v2.AUTO_OBEN, "AUTO_L": v2.AUTO_L, "AUTO_R": v2.AUTO_R,
                                    "Y_NAH": v2.Y_NAH, "Y_MITTE": v2.Y_MITTE, "Y_FERN": v2.Y_FERN}
        meta["v2"] = {"ZEILEN_ABSTAND": v2.ZEILEN_ABSTAND, "SOBEL_SCHWELLE": v2.SOBEL_SCHWELLE,
                      "SOBEL_AUTO": v2.SOBEL_AUTO, "HELLER": v2.HELLER, "KANTENBILD": v2.KB.ART[0],
                      "KANTEN_MAX": v2.SM.KANTEN_MAX, "TEMPO_MM_S": TEMPO_MM_S}
    try:
        a = Aufnahme(SD, meta)
    except Exception as e:
        sd_log("Aufnahme aus, Fehler beim Anlegen: %r" % (e,))
        return None
    sd_log("Aufnahme bereit: %s (Anlegen %d ms, Art %d, jedes %d. Bild)" % (
        a.ordner, time.ticks_diff(time.ticks_ms(), t0), AUFNAHME, AUFNAHME_JEDES))
    return a


# ---------------------------------------------------------------- Kamera, LEDs, Meldungen

def kamera_start():
    try:
        import csi
        cam = csi.CSI()
        cam.reset()
        cam.pixformat(csi.GRAYSCALE)
        cam.framesize(csi.QVGA)
        if BILD_DREHEN:
            cam.vflip(True)
            cam.hmirror(True)
        cam.snapshot(time=1000)
        print("Kamera-API: csi")
        return cam.snapshot
    except ImportError:
        import sensor
        sensor.reset()
        sensor.set_pixformat(sensor.GRAYSCALE)
        sensor.set_framesize(sensor.QVGA)
        if BILD_DREHEN:
            sensor.set_vflip(True)
            sensor.set_hmirror(True)
        sensor.skip_frames(time=1000)
        print("Kamera-API: sensor")
        return sensor.snapshot


def leds_holen():
    """(gruen, rot, blau); jede LED einzeln, damit eine fehlende die anderen nicht abschaltet."""
    def led(name, nr):
        try:
            from machine import LED
            return LED(name)
        except Exception:
            try:
                import pyb
                return pyb.LED(nr)
            except Exception:
                return None
    return led("LED_GREEN", 2), led("LED_RED", 1), led("LED_BLUE", 3)


def melden(text, fehler=None):
    """Ins Terminal der IDE und in kamera_log.txt auf der SD-Karte."""
    print(text)
    if fehler is not None:
        try:
            import sys
            sys.print_exception(fehler)
        except Exception:
            print(repr(fehler))
    try:
        sd_log(text if fehler is None else "%s: %r" % (text, fehler))
    except Exception:
        pass


def _blau_blinken(blau, n):
    if blau is None:
        return
    try:
        for _ in range(n):
            blau.on()
            time.sleep_ms(100)
            blau.off()
            time.sleep_ms(100)
    except Exception:
        pass


# ---------------------------------------------------------------- Hauptschleife

def run():
    from machine import UART

    snap = kamera_start()
    uart = UART(1, BAUD)
    try:
        uart.init(BAUD, bits=8, parity=None, stop=1, timeout=0, rxbuf=512)
    except Exception:
        pass
    led_gruen, led_rot, led_blau = leds_holen()

    # Ist die IDE verbunden? Nur dann lohnt das Zeichnen. Mit IDE haengt die SD-Karte auch am PC,
    # deshalb dann keine Aufnahme (zwei Schreiber zerstoeren sonst das Dateisystem).
    ide = None
    try:
        import omv
        ide = omv.debug_mode()
    except Exception:
        pass
    zeichnen = ZEICHNEN and ide is True and not AUFNAHME_MIT_IDE and v2 is not None
    # Der Aufnahme-Ordner wird erst angelegt, wenn der K64 sich meldet (bei AUFNAHME = 2 oder 3 sofort).
    # So schreibt die Kamera nichts auf die Karte, wenn sie nur zum Kopieren am PC haengt.
    aufn = None
    aufn_moeglich = bool(AUFNAHME) and (not ide or AUFNAHME_MIT_IDE)
    if AUFNAHME and not aufn_moeglich:
        print("Aufnahme aus, solange die IDE verbunden ist (ohne USB starten)")

    img = snap()
    if img.width() != W or img.height() != H:
        raise ValueError("Bildgroesse %dx%d statt %dx%d" % (img.width(), img.height(), W, H))
    v2_an = v2 is not None
    if v2 is None:
        _blau_blinken(led_blau, 5)
        melden("2.1 nicht geladen: die Kamera meldet ungueltig, das Auto faehrt nicht (Dateien auf der Karte "
               "pruefen)", V2_FEHLER)
    else:
        try:
            v2.KB.waehlen()
            print("Version %s, Kantenbild: %s, Spurmodell %s" % (v2.VERSION, v2.KB.ART[0], v2.SM.RECHNUNG))
            print("Viper: " + ", ".join("%s %s" % (k, "ja" if v2.SM.VIPER_STAND[k] else "nein")
                                        for k in sorted(v2.SM.VIPER_STAND)))
        except Exception as e:
            v2_an = False
            _blau_blinken(led_blau, 5)
            melden("2.1 Start fehlgeschlagen: die Kamera meldet ungueltig, das Auto faehrt nicht", e)
    out = array("H", [0] * (3 * MAX_ZEILEN))
    zustand = v2.neuer_zustand() if v2 is not None else None
    start = v2.X_MITTE if v2 is not None else W // 2

    seq = 0
    rx = b""
    k64_status = ""
    bilder = 0
    t_info = time.ticks_ms()
    letzte = ""
    bild_nr = 0
    k64 = None              # (modus, zustand) aus der letzten $S-Zeile
    t_k64 = 0
    aufn_bis = 0            # Nachlauf: bis dahin weiter aufnehmen
    aufn_aktiv = False
    t_start = time.ticks_ms()
    t_aufn_log = t_start
    bilder_log = 0
    zeit = {"n": 0, "ges": 0}

    while True:
        img = snap()
        buf = img.bytearray()
        t_us = time.ticks_us()
        bew = bewegung()
        gueltig, werte, qualitaet, flags = False, [0, 0, 0], 0, 0
        if v2_an:
            if bew is not None:
                zustand["bewegung"] = bew
            try:
                _n, gueltig, werte, qualitaet, _kr, flags, start = v2.verarbeite(buf, None, out, start, zustand)
            except Exception as e:
                v2_an = False
                gueltig, werte, qualitaet, flags = False, [0, 0, 0], 0, 0
                melden("2.1 nach einem Fehler abgeschaltet: die Kamera meldet ungueltig, das Auto haelt an", e)
        dauer_us = time.ticks_diff(time.ticks_us(), t_us)
        dauer_ms = dauer_us // 1000

        letzte = nachricht_L(seq, flags, werte[0], werte[1], werte[2], qualitaet)
        uart.write(letzte)
        seq = (seq + 1) & 255
        bilder += 1
        bild_nr += 1

        if led_gruen and led_rot:
            if gueltig:
                led_gruen.on()
                led_rot.off()
            else:
                led_gruen.off()
                led_rot.on()

        # Aufnahme: vor dem Zeichnen, damit das Rohbild gespeichert wird
        if (aufn is None and aufn_moeglich and time.ticks_diff(time.ticks_ms(), t_start) >= AUFNAHME_START_MS
                and (AUFNAHME in (2, 3) or k64 is not None)):
            aufn = aufnahme_starten()
            aufn_moeglich = aufn is not None
            t_aufn_log = time.ticks_ms()
            bilder_log = 0
        if aufn is not None:
            jetzt = time.ticks_ms()
            frisch = k64 is not None and time.ticks_diff(jetzt, t_k64) < 500
            war_aktiv = aufn_aktiv
            if aufnahme_noetig(AUFNAHME, k64, frisch, gueltig):
                aufn_bis = time.ticks_add(jetzt, AUFNAHME_NACHLAUF_MS)
                aufn_aktiv = True
            elif aufn_aktiv and time.ticks_diff(aufn_bis, jetzt) <= 0:
                aufn_aktiv = False
            try:
                if aufn_aktiv and not war_aktiv:
                    sd_log("Aufnahme laeuft (ab Bild %d)" % aufn.n)
                if aufn_aktiv and bild_nr % AUFNAHME_JEDES == 0:
                    t_s = time.ticks_ms()
                    aufn.bild(img, jetzt, bild_nr, gueltig, flags, werte, qualitaet, dauer_ms, letzte, k64_status)
                    d = time.ticks_diff(time.ticks_ms(), t_s)
                    aufn.summe_ms += d
                    aufn.n_log += 1
                    if d > aufn.max_ms:
                        aufn.max_ms = d
                    if d > AUFNAHME_STAU_MS:
                        aufn.sichern(jetzt)
                        sd_log("Aufnahme aus: Speichern von Bild %d dauerte %d ms (Karte zu langsam?), %d Bilder in %s"
                               % (aufn.n - 1, d, aufn.n, aufn.ordner))
                        aufn = None
                        aufn_moeglich = False
                        aufn_aktiv = False
                if aufn is not None and war_aktiv and not aufn_aktiv:
                    aufn.sichern(jetzt)
                    sd_log("Aufnahme pausiert, %d Bilder in %s" % (aufn.n, aufn.ordner))
                if aufn is not None and aufn.mb >= aufn.max_mb:
                    aufn.sichern(jetzt)
                    sd_log("Aufnahme voll (%d MB), aus" % int(aufn.mb))
                    aufn = None
                    aufn_moeglich = False
                    aufn_aktiv = False
                # alle 10 s ins Log: Bildrate und wie lange das Speichern dauert
                if aufn is not None and aufn_aktiv and time.ticks_diff(jetzt, t_aufn_log) >= 10000:
                    fps_l = bilder_log * 1000 / time.ticks_diff(jetzt, t_aufn_log)
                    sd_log("%d Bilder gespeichert, %.1f Bilder/s ausgewertet, Speichern max %d ms, Mittel %d ms" % (
                        aufn.n, fps_l, aufn.max_ms, aufn.summe_ms // max(1, aufn.n_log)))
                    aufn.max_ms = 0
                    aufn.summe_ms = 0
                    aufn.n_log = 0
                    t_aufn_log = jetzt
                    bilder_log = 0
            except Exception as e:      # SD-Fehler duerfen die Linienerkennung nie stoppen
                sd_log("Aufnahme-Fehler, Aufnahme aus: %r" % (e,))
                aufn = None
                aufn_moeglich = False
                aufn_aktiv = False
            bilder_log += 1
            if led_blau:
                if aufn_aktiv:
                    led_blau.on()
                else:
                    led_blau.off()

        if zeichnen and v2_an and not aufn_aktiv:
            t1 = time.ticks_us()
            try:
                v2.zeichne(buf, W, H, zustand)
                if v2.AUTO_OBEN < H and v2.AUTO_R > v2.AUTO_L:
                    img.draw_rectangle((v2.AUTO_L, v2.AUTO_OBEN, v2.AUTO_R - v2.AUTO_L, H - v2.AUTO_OBEN),
                                       color=(128, 128, 128))
            except Exception as e:
                zeichnen = False
                melden("Zeichnen abgeschaltet (nur die Anzeige, 2.1 rechnet weiter)", e)
            v2.TEILE["Zeichnen (nur mit IDE)"] = v2.TEILE.get("Zeichnen (nur mit IDE)", 0) + time.ticks_diff(
                time.ticks_us(), t1)

        # Status vom K64 mitlesen (Bewegung, Anzeige, Aufnahme)
        k = uart.any()
        if k:
            d = uart.read(k)
            if d:
                rx += d
            while b"\n" in rx:
                zeile, rx = rx.split(b"\n", 1)
                if zeile.startswith(b"$S"):
                    k64_status = zeile.decode()
                    z = k64_lesen(k64_status)
                    if z is not None:
                        k64 = z
                        t_k64 = time.ticks_ms()
            if len(rx) > 200:
                rx = b""

        if v2_an:
            zeit["ges"] += dauer_us
            zeit["n"] += 1
            if ZEIT_AUSGEBEN and zeit["n"] >= 50:
                zeit_ausgeben(zeit, zustand)
        jetzt = time.ticks_ms()
        if time.ticks_diff(jetzt, t_info) >= 1000:
            fps = bilder * 1000 / time.ticks_diff(jetzt, t_info)
            t_info = jetzt
            bilder = 0
            sei = (zustand.get("seiten") if zustand else None) or (0, 0)
            print("%4.1f Bilder/s | %s | innen/aussen %d/%d | K64: %s%s" % (
                fps, letzte.strip(), sei[0], sei[1], k64_status or "-",
                " | AUFNAHME %d" % aufn.n if aufn_aktiv else ""))


def zeit_ausgeben(zeit, zustand):
    """Rechenzeit pro Bild (Mittel ueber die letzten Bilder) und die Teile (v2.TEILE), dann zuruecksetzen."""
    n = zeit["n"]
    G = zustand.get("g2")
    gr = G.groessen() if G else None
    print("Rechenzeit pro Bild %.1f ms (Kantenbild %.1f ms), %s, %d Kanten%s%s" % (
        zeit["ges"] / 1000.0 / n, v2.TEILE.get("Kantenbild", 0) / 1000.0 / n,
        "gezielt" if zustand.get("gezielt") else "Startsuche", G.angenommen if G else 0,
        (", d %.0f mm, Richtung %.1f Grad, Tempo-Faktor %.2f" % (gr["d_mm"], gr["th_grad"], gr["tempo_faktor"]))
        if gr else ", keine Spur",
        (", Sobel-Schwelle %d" % zustand.get("schwelle", 0)) if v2.SOBEL_AUTO else ""))
    if TEILE_AUSGEBEN and v2.TEILE:
        print("  Teile in ms pro Bild: " + ", ".join("%s %.1f" % (k, v2.TEILE[k] / 1000.0 / n)
                                                     for k in sorted(v2.TEILE)))
        if G and G.iter_bilder > zeit.get("iter_b", 0):
            print("  Nur eine Iteration in %.0f %% der Bilder mit Spur" % (
                100.0 * (G.iter_gespart - zeit.get("iter_g", 0)) / (G.iter_bilder - zeit.get("iter_b", 0))))
    if G:
        zeit["iter_g"], zeit["iter_b"] = G.iter_gespart, G.iter_bilder
    v2.TEILE.clear()
    zeit["n"] = zeit["ges"] = 0


run()
