"""Kamera-Programm 3.0 auf der OpenMV Cam RT1062: Spur erkennen, Zielpunkte an den K64, Werte fuer den K64.

Pro Bild: Graubild holen -> kamera_app.KameraApp (Kantenbild, Kanten, Bogen, Gedaechtnis, Not-Halt) -> $L an den K64
(UART1, P4), dazu am Anfang die Werte des Profils ($P) -> LEDs -> wahlweise Aufnahme auf die SD-Karte -> mit IDE:
Kanten, Mittelpunkte, Weg und Zielpunkte ins Bild malen, oben zwei Statuszeilen. Vom K64 kommt 10-mal pro Sekunde der
$S-Status (Gas und Lenkung fuer das Gedaechtnis, wann aufgenommen wird) und die Antworten $Q auf die Werte.

Dateien auf die Kamera (alle in denselben Ordner; steckt eine SD-Karte, auf die Karte):
    main.py, kamera_app.py, spur.py, bogen.py, kanten.py, kantenbild.py, boden.py, kamera_geometrie.py,
    protokoll.py, einstellungen.py, viper.py      aus Kamera/ im Repo
    sobel.mpy                                      vom anderen Team (nicht im Repo). Fehlt es, rechnet unser
                                                   Viper-Nachbau dasselbe, nur langsamer (steht beim Start da).
Einstellen: nur in einstellungen.py (Profil fuer den K64, Aufnahme, Anzeige).

LEDs: gruen = Spur gefunden, rot = ungueltig (Grund im Terminal, in der IDE oben im Bild und in bilder.csv), blau =
Aufnahme laeuft. Blinkt beim Start die blaue LED 5-mal schnell, fehlt eine Datei: Dann meldet die Kamera immer
"ungueltig", das Auto faehrt nicht; der Fehler steht im Terminal und in kamera_log.txt auf der SD-Karte.

Erster Test: Auto auf die Strecke (Raeder in der Luft, Regler-Stecker ab), mit der IDE starten. Im Bild: weisse Kreuze
auf den gefundenen Kanten, schwarze Kreise = Mittelpunkte, schwarze Linie = Weg der Spurmitte (grau = aus dem
Gedaechtnis), grosse Kreuze = Zielpunkte 26 / 39 / 60 cm, weisser Kreis = Ecke einer Kreuzung.

Protokoll: Kamera/Schnittstelle_Kamera_K64.md (Version 2.1).
"""
import time

VERSION = "3.0.0-beta.3"
FEHLER = None
try:
    import einstellungen as E
    import protokoll as P
    import kamera_app
except Exception as _e:
    kamera_app = None
    FEHLER = _e
    try:
        import einstellungen as E
    except Exception:
        E = None
    try:
        import protokoll as P
    except Exception:
        P = None


def _e(name, standard):
    return getattr(E, name, standard) if E is not None else standard


BAUD = _e("BAUD", 115200)
BILD_DREHEN = _e("BILD_DREHEN", False)
AUFNAHME = _e("AUFNAHME", 0)
SD = "/sdcard"        # Firmware 5: SD-Karte hier, interner Speicher unter /flash (dorthin nie)
W, H = 320, 240


def nachricht_ungueltig(seq):
    """$L "ungueltig", auch wenn protokoll.py fehlt."""
    if P is not None:
        return P.nachricht_L(seq, 0, 0, 0, 0, 0)
    s = "L,%d,0,0,0,0,0" % (seq & 255)
    cs = 0
    for ch in s:
        cs ^= ord(ch)
    return "$%s*%02X\n" % (s, cs)


# ---------------------------------------------------------------- Log auf der SD-Karte
LOG_WARTET = []        # Zeilen aus Countdown und Fahrt, noch nicht auf der Karte


def sd_log(text, sofort=True):
    """Eine Zeile an kamera_log.txt auf der Karte anhaengen (Zeit seit dem Einschalten) und ausgeben. sofort=False: nur
    merken. Die Datei zu oeffnen dauert bis 100 ms: im Countdown brach der K64 deshalb einmal ab (22.12., "Kamera
    fehlt"), und in der Fahrt faehrt das Auto so lange ohne neue Werte. log_schreiben() holt es im Stand nach."""
    zeile = "%8.1f s  %s" % (time.ticks_ms() / 1000.0, text)
    print(zeile)
    if not _e("AUFNAHME_LOG", True):
        return
    LOG_WARTET.append(zeile)
    if sofort or len(LOG_WARTET) >= 100:
        log_schreiben()


def log_schreiben():
    """Gemerkte Zeilen auf die Karte schreiben."""
    try:
        f = open(SD + "/kamera_log.txt", "a")
        for zeile in LOG_WARTET:
            f.write(zeile + "\n")
        f.close()
    except Exception:
        pass
    LOG_WARTET[:] = []


def melden(text, fehler=None):
    """Ins Terminal der IDE und in kamera_log.txt."""
    if fehler is not None:
        try:
            import sys
            sys.print_exception(fehler)
        except Exception:
            print(repr(fehler))
        text = "%s: %r" % (text, fehler)
    sd_log(text)


# ---------------------------------------------------------------- Aufnahme (Format nxp-fahrt/1 wie die Simulation)
def aufnahme_noetig(art, k64, gueltig):
    """Soll dieses Bild gespeichert werden (ohne Nachlauf)? k64 = dict aus protokoll.lies_S (frisch) oder None."""
    if art == 2:
        return True
    if art == 3:
        return gueltig
    if art not in (1, 4) or k64 is None:
        return False
    if art == 4:   # nur waehrend der Fahrt: FAHREN oder MESSFAHRT, Countdown oder faehrt
        return k64["modus"] in (0, 3) and k64["zustand"] in (2, 3)
    return k64["modus"] in (0, 2)   # FAHREN (auch stehend) oder LENKTEST: Die Kamera lenkt


def _leer_loeschen(ordner):
    """Ordner einer frueheren Aufnahme ohne Bilder entfernen (mit den vorab angelegten leeren Unterordnern)."""
    import os
    try:
        namen = os.listdir(ordner)
        if "b00000.jpg" in namen or ("t000" in namen and os.listdir(ordner + "/t000")):
            return
        for name in namen:
            if len(name) == 4 and name[0] == "t":
                os.rmdir(ordner + "/" + name)
            else:
                os.remove(ordner + "/" + name)
        os.rmdir(ordner)
    except OSError:
        pass


class Aufnahme:
    SPALTEN = ("idx,t_ms,bild_nr,gueltig,flags,nah,mitte,fern,qualitaet,dauer_ms,schreib_ms,nachricht,k64_status,"
               "grund,kr,ged,suche,text,us_kantenbild,us_suche_bogen,us_gedaechtnis\n")

    def __init__(self, meta):
        import os
        import json
        basis = SD + "/fahrten"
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
        self.f_csv.write(self.SPALTEN)
        self.n = 0
        self.mb = 0.0
        self.t0 = None
        self.t_sichern = 0
        self.schreib_ms = 0
        self.max_ms = 0
        self.summe_ms = 0
        self.n_log = 0
        self.ordner_da = 0        # so viele Unterordner sind angelegt
        self.vorbereiten()

    def vorbereiten(self):
        """Unterordner fuer die naechsten Bilder vorab anlegen (im Stand): in der Fahrt kostet jeder ca. 40 ms."""
        import os
        soll = self.n // _e("AUFNAHME_ORDNER_BILDER", 250) + _e("AUFNAHME_ORDNER_VORAB", 8)
        while self.ordner_da < soll:
            os.mkdir(self.ordner + "/t%03d" % self.ordner_da)
            self.ordner_da += 1

    def bild(self, img, jetzt, bild_nr, app, e, dauer_ms, stufen=(0, 0, 0)):
        t_a = time.ticks_ms()
        if self.t0 is None:
            self.t0 = jetzt
            self.t_sichern = jetzt
        k = self.n // _e("AUFNAHME_ORDNER_BILDER", 250)
        teil = self.ordner + "/t%03d" % k
        if k >= self.ordner_da:           # sehr lange Fahrt: die vorab angelegten Ordner sind voll
            import os
            os.mkdir(teil)
            self.ordner_da = k + 1
        img.save(teil + "/b%05d.jpg" % self.n, quality=_e("AUFNAHME_QUALITAET", 90))
        z = app.letzte.strip()
        flags = int(z.split(",")[2]) if z.startswith("$L") else 0
        self.f_csv.write('%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,"%s","%s",%d,%d,%d,%s,"%s",%d,%d,%d\n' % (
            self.n, time.ticks_diff(jetzt, self.t0), bild_nr, 1 if e.gueltig else 0, flags,
            e.werte[0], e.werte[1], e.werte[2], app.qualitaet, dauer_ms, self.schreib_ms, z, app.k64_zeile,
            e.grund, int(e.kruemmung * 1000.0) if e.gueltig else 0, 1 if e.gedaechtnis else 0, app.spur.art,
            e.text().replace('"', "'"), stufen[0], stufen[1], stufen[2]))
        self.n += 1
        self.mb += 0.025
        if time.ticks_diff(jetzt, self.t_sichern) >= 2000:
            self.sichern(jetzt)
        self.schreib_ms = time.ticks_diff(time.ticks_ms(), t_a)

    def sichern(self, jetzt):
        """Gepuffertes auf die Karte schreiben: Bei Stromausfall bleibt alles bis hierhin."""
        self.f_csv.flush()
        self.t_sichern = jetzt


def sd_bereit():
    """Ist die Karte unter SD erreichbar? Sonst einmal selbst einhaengen. -> "da", "selbst eingehaengt" oder None"""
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


def aufnahme_starten(app):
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
    sd_log("=== Kamera-Start (Firmware %s), Version %s, laeuft aus %s, Karte %s" % (fw, VERSION, os.getcwd(), karte))
    meta = {"format": "nxp-fahrt/1", "quelle": "auto", "fps": 47.0, "firmware": fw, "version": VERSION,
            "bild": {"breite": W, "hoehe": H}, "main_py": {"BILD_DREHEN": BILD_DREHEN},
            "aufnahme": {"art": AUFNAHME, "jedes": _e("AUFNAHME_JEDES", 2), "jpg": 1,
                         "ordner_bilder": _e("AUFNAHME_ORDNER_BILDER", 250)}}
    if app is not None:
        meta["profil"] = app.profil
        meta["werte"] = app.werte
        meta["kamera_werte"] = app.kamera_werte
        meta["einstellungen"] = {k: getattr(E, k) for k in dir(E)
                                 if k.isupper() and isinstance(getattr(E, k), (int, float, str))}
    try:
        a = Aufnahme(meta)
    except Exception as e:
        sd_log("Aufnahme aus, Fehler beim Anlegen: %r" % (e,))
        return None
    sd_log("Aufnahme bereit: %s (Anlegen %d ms, Art %d, jedes %d. Bild)" % (
        a.ordner, time.ticks_diff(time.ticks_ms(), t0), AUFNAHME, _e("AUFNAHME_JEDES", 2)))
    return a


# ---------------------------------------------------------------- Kamera, LEDs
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

    app = None
    if kamera_app is None:
        _blau_blinken(led_blau, 5)
        melden("3.0 nicht geladen: die Kamera meldet ungueltig, das Auto faehrt nicht (Dateien pruefen)", FEHLER)
    else:
        try:
            app = kamera_app.KameraApp()
            import kantenbild
            print("Version %s, Profil '%s', Kantenbild: %s, %d Suchzeilen" % (
                VERSION, app.profil, kantenbild.ART[0],
                len(app.spur.zeilen)))
            print("Werte fuer den K64:", ", ".join("%s %d" % (k, app.werte[k]) for k in kamera_app.REIHENFOLGE
                                                   if k in app.werte))
            print("Werte nur fuer die Kamera:", ", ".join("%s %d" % (k, app.kamera_werte[k])
                                                          for k in sorted(app.kamera_werte)))
            if app.halt_m:
                print("ACHTUNG, nur fuer Testfahrten: haelt %d m nach dem Start von selbst an (HALT im Profil)" % app.halt_m)
        except Exception as e:
            app = None
            _blau_blinken(led_blau, 5)
            melden("3.0 Start fehlgeschlagen: die Kamera meldet ungueltig, das Auto faehrt nicht", e)
    zeichnen = _e("ZEICHNEN", True) and ide is True and app is not None
    aufn = None
    aufn_moeglich = bool(AUFNAHME) and (not ide or _e("AUFNAHME_MIT_IDE", False))
    if AUFNAHME and not aufn_moeglich:
        print("Aufnahme aus, solange die IDE verbunden ist (ohne USB starten)")

    img = snap()
    if img.width() != W or img.height() != H:
        raise ValueError("Bildgroesse %dx%d statt %dx%d" % (img.width(), img.height(), W, H))

    seq = 0
    rx = b""
    bilder = 0
    bild_nr = 0
    t_alt = time.ticks_ms()
    t_info = t_alt
    t_start = t_alt
    aufn_bis = 0
    aufn_aktiv = False
    staus = 0                   # langsame Speichervorgaenge (ueber AUFNAHME_STAU_MS) in dieser Aufnahme
    t_aufn_log = t_start
    bilder_log = 0
    zeit_n, zeit_us, zeichnen_us = 0, 0, 0
    stufen_us = [0, 0, 0]       # Kantenbild, Suche+Bogen, Gedaechtnis (spur.STUFEN)
    zeit_jedes = _e("ZEIT_AUSGEBEN", 50)

    while True:
        img = snap()
        jetzt = time.ticks_ms()
        dt = time.ticks_diff(jetzt, t_alt)
        t_alt = jetzt
        buf = img.bytearray()

        # Zeilen vom K64 ($S, $Q) vor dem Auswerten lesen: Gas und Lenkung fuer das Gedaechtnis
        k = uart.any()
        if k:
            d = uart.read(k)
            if d:
                rx += d
            while b"\n" in rx:
                zeile, rx = rx.split(b"\n", 1)
                if app is not None and zeile.startswith(b"$"):
                    try:
                        app.zeile_vom_k64(zeile.decode())
                    except Exception:
                        pass        # kaputte Zeile (Stoerung): ignorieren
            if len(rx) > 300:            # so lang ohne Zeilenende: Stoerung. Nur bis zum letzten '$' verwerfen,
                i = rx.rfind(b"$")       # dort kann schon die naechste gueltige Zeile beginnen
                rx = rx[i:] if 0 < i < len(rx) - 1 else b""

        t_us = time.ticks_us()
        e = None
        stufen = (0, 0, 0)
        if app is not None:
            try:
                e, senden = app.bild(buf, dt)
                stufen = app.spur.zeiten          # Zeit je Stufe in diesem Bild (us), dann neu zaehlen
                app.spur.zeiten = [0, 0, 0]
            except Exception as ex:
                app = None
                zeichnen = False
                melden("3.0 nach einem Fehler abgeschaltet: die Kamera meldet ungueltig, das Auto haelt an", ex)
        dauer_us = time.ticks_diff(time.ticks_us(), t_us)
        for k in range(3):
            stufen_us[k] += stufen[k]
        if app is None:
            senden = [nachricht_ungueltig(seq)]
            seq = (seq + 1) & 255
        for z in senden:
            uart.write(z)
        gueltig = e is not None and e.gueltig
        bilder += 1
        bild_nr += 1
        steht = app is None or app.k64 is None or app.k64["zustand"] not in (2, 3)    # weder Countdown noch Fahrt
        if app is not None:
            for m in app.meldungen:
                sd_log(m, steht)
            app.meldungen = []
        if steht and LOG_WARTET:
            log_schreiben()

        if led_gruen and led_rot:
            if gueltig:
                led_gruen.on()
                led_rot.off()
            else:
                led_gruen.off()
                led_rot.on()

        # Aufnahme: vor dem Zeichnen, damit das Rohbild gespeichert wird
        if (aufn is None and aufn_moeglich and time.ticks_diff(jetzt, t_start) >= _e("AUFNAHME_START_MS", 2000)
                and (AUFNAHME in (2, 3) or (app is not None and app.k64 is not None))):
            aufn = aufnahme_starten(app)
            aufn_moeglich = aufn is not None
            staus = 0
            t_aufn_log = jetzt
            bilder_log = 0
        if aufn is not None and e is not None:
            war_aktiv = aufn_aktiv
            k64 = app.k64 if app.k64_frisch() else None
            if aufnahme_noetig(AUFNAHME, k64, gueltig):
                aufn_bis = time.ticks_add(jetzt, _e("AUFNAHME_NACHLAUF_MS", 2000))
                aufn_aktiv = True
            elif aufn_aktiv and time.ticks_diff(aufn_bis, jetzt) <= 0:
                aufn_aktiv = False
            try:
                if aufn_aktiv and not war_aktiv:
                    sd_log("Aufnahme laeuft (ab Bild %d)" % aufn.n, steht)
                if aufn_aktiv and bild_nr % _e("AUFNAHME_JEDES", 2) == 0:
                    t_s = time.ticks_ms()
                    aufn.bild(img, jetzt, bild_nr, app, e, dauer_us // 1000, stufen)
                    d = time.ticks_diff(time.ticks_ms(), t_s)
                    aufn.summe_ms += d
                    aufn.n_log += 1
                    if d > aufn.max_ms:
                        aufn.max_ms = d
                    if d > _e("AUFNAHME_STAU_MS", 120):
                        staus += 1
                        if staus >= _e("AUFNAHME_STAU_ANZAHL", 2) or d > _e("AUFNAHME_STAU_HART_MS", 140):
                            aufn.sichern(jetzt)
                            sd_log("Aufnahme aus: Speichern von Bild %d dauerte %d ms (%d. Stau, Karte zu langsam?), "
                                   "%d Bilder" % (aufn.n - 1, d, staus, aufn.n))
                            aufn = None
                            aufn_moeglich = False
                            aufn_aktiv = False
                        else:
                            sd_log("Speichern von Bild %d dauerte %d ms (%d. Stau), Aufnahme laeuft weiter"
                                   % (aufn.n - 1, d, staus), steht)
                if aufn is not None and war_aktiv and not aufn_aktiv:
                    aufn.sichern(jetzt)
                    aufn.vorbereiten()
                    sd_log("Aufnahme pausiert, %d Bilder in %s" % (aufn.n, aufn.ordner))
                if aufn is not None and aufn.mb >= _e("AUFNAHME_MAX_MB", 3000):
                    aufn.sichern(jetzt)
                    sd_log("Aufnahme voll (%d MB), aus" % int(aufn.mb))
                    aufn = None
                    aufn_moeglich = False
                    aufn_aktiv = False
                if aufn is not None and aufn_aktiv and time.ticks_diff(jetzt, t_aufn_log) >= 10000:
                    sd_log("%d Bilder gespeichert, %.1f Bilder/s, Speichern max %d ms, Mittel %d ms" % (
                        aufn.n, bilder_log * 1000 / time.ticks_diff(jetzt, t_aufn_log), aufn.max_ms,
                        aufn.summe_ms // max(1, aufn.n_log)), steht)
                    aufn.max_ms = aufn.summe_ms = aufn.n_log = 0
                    t_aufn_log = jetzt
                    bilder_log = 0
            except Exception as ex:      # SD-Fehler duerfen die Erkennung nie stoppen
                sd_log("Aufnahme-Fehler, Aufnahme aus: %r" % (ex,))
                aufn = None
                aufn_moeglich = False
                aufn_aktiv = False
            bilder_log += 1
            if led_blau:
                if aufn_aktiv:
                    led_blau.on()
                else:
                    led_blau.off()

        if zeichnen and not aufn_aktiv and app is not None:
            t1 = time.ticks_us()
            try:
                app.zeichnen(img)
            except Exception as ex:
                zeichnen = False
                melden("Zeichnen abgeschaltet (nur die Anzeige, 3.0 rechnet weiter)", ex)
            zeichnen_us += time.ticks_diff(time.ticks_us(), t1)

        # Terminal: jede Sekunde ein Ueberblick, alle ZEIT_AUSGEBEN Bilder die Rechenzeit
        zeit_us += dauer_us
        zeit_n += 1
        if zeit_jedes and zeit_n >= zeit_jedes:
            m = 1000.0 * zeit_n
            print("Rechenzeit pro Bild %.1f ms: Kantenbild %.1f, Suche+Bogen %.1f, Gedaechtnis %.1f, Rest %.1f "
                  "(Zeichnen %.1f ms)" % (zeit_us / m, stufen_us[0] / m, stufen_us[1] / m, stufen_us[2] / m,
                                          (zeit_us - sum(stufen_us)) / m, zeichnen_us / m))
            zeit_n, zeit_us, zeichnen_us = 0, 0, 0
            stufen_us = [0, 0, 0]
        if time.ticks_diff(jetzt, t_info) >= 1000:
            fps = bilder * 1000 / time.ticks_diff(jetzt, t_info)
            t_info = jetzt
            bilder = 0
            if app is not None:
                z = app.zaehler_abholen()
                n = sum(z.values())
                gruende = ", ".join("%s %d" % (g, z[g]) for g in z if g != "ok")
                kn, st = app.diag
                print("%4.1f Bilder/s | ok %d von %d%s | %s | K64: %s%s%s" % (
                    fps, z.get("ok", 0), n, (" | " + gruende) if gruende else "", app.letzte.strip(),
                    app.werte_text(), " | AUFNAHME %d" % aufn.n if (aufn is not None and aufn_aktiv) else "",
                    (" | Knick %d, Startsuche %d" % (kn, st)) if (kn or st) else ""))
            else:
                print("%4.1f Bilder/s | 3.0 aus (Fehler beim Start oder waehrend der Fahrt), sende ungueltig" % fps)


if __name__ == "__main__":
    run()
