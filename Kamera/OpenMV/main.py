# main.py - NXP Cup Kamera v0 (OpenMV Cam RT1062): Strecke erkennen, Versatz an K64 schicken
#
# Ablauf pro Bild:
#   1. Graustufenbild 320x240 aufnehmen
#   2. Zeile fuer Zeile von unten nach oben: von der Mitte nach links und rechts laufen,
#      bis die Helligkeit stark abfaellt (weisse Spur -> schwarze Randlinie)
#   3. Mitte der Spur in drei Zeilen (nah / mittel / fern) -> Versatz zur Fahrzeugmitte
#   4. Nachricht $L,... ueber UART1 (P4) an den K64 schicken; der K64 regelt die Lenkung
#
# Versatz: Promille der halben Spurbreite, + = Spurmitte liegt rechts vom Auto.
# Protokoll: Kamera/Schnittstelle_Kamera_K64.md
#
# Auf die Kamera kopieren: als main.py auf das Laufwerk der Kamera (startet dann von selbst),
# oder in der OpenMV IDE oeffnen und mit dem gruenen Pfeil starten.

# ---------------------------------------------------------------- Einstellungen
BAUD = 115200
BILD_DREHEN = False   # True, wenn die Kamera auf dem Kopf montiert ist (dreht um 180 Grad)
W, H = 320, 240       # QVGA
X_MITTE = 160         # Bildspalte direkt vor der Fahrzeugmitte (spaeter aus der Kalibrierung)
Y_START = 230         # unterste ausgewertete Bildzeile (darunter evtl. eigenes Auto im Bild)
Y_ENDE = 70           # oberste ausgewertete Bildzeile
SCHRITT = 2           # jede 2. Zeile auswerten
SCHWELLE = 30         # Mindest-Helligkeitsabfall weiss -> schwarz (0..255)
KONTRAST = 70         # ... und die dunkle Seite hat hoechstens 70 % der Helligkeit der hellen
                      # (verhindert Fehlkanten durch Rauschen, Glanzflecken und Schatten)
MIN_BREITE = 24       # schmaler als das (Pixel) ist keine Spur
Y_NAH, Y_MITTE, Y_FERN = 210, 160, 120   # Zeilen fuer die drei Versatzwerte
DEBUG_ZEICHNEN = True # Kanten/Mitte ins Bild malen (nur fuer die IDE, kostet etwas Zeit)

KEINE = 0xFFFF        # "keine Kante gefunden"
MAX_ZEILEN = 200

# ---------------------------------------------------------------- Protokoll


def nachricht_L(seq, flags, nah, mitte, fern, qualitaet):
    """Zeile '$L,seq,flags,nah,mitte,fern,qualitaet*CS\\n' (CS = XOR, zwei Hex-Ziffern)."""
    s = "L,%d,%d,%d,%d,%d,%d" % (seq & 255, flags, nah, mitte, fern, qualitaet)
    cs = 0
    for ch in s:
        cs ^= ord(ch)
    return "$%s*%02X\n" % (s, cs)


# ---------------------------------------------------------------- Zeilensuche
# Referenz in normalem Python. Die schnelle Viper-Version unten macht GENAU dasselbe.
# out bekommt pro Zeile drei Werte: y, linke Kante, rechte Kante (KEINE = nicht gefunden).

def zeilen_scan_py(buf, w, y0, y1, step, thr, kon, start, out):
    center = start
    lastw = 0
    n = 0
    y = y0
    while y > y1:
        row = y * w
        left = KEINE
        x = center
        while x >= 2:
            a = buf[row + x]
            b = buf[row + x - 2]
            if a - b > thr and b * 100 < a * kon:
                left = x - 1
                break
            x -= 1
        right = KEINE
        x = center
        while x < w - 2:
            a = buf[row + x]
            b = buf[row + x + 2]
            if a - b > thr and b * 100 < a * kon:
                right = x + 1
                break
            x += 1
        i = 3 * n
        out[i] = y
        out[i + 1] = left
        out[i + 2] = right
        if left != KEINE and right != KEINE:
            lastw = right - left
            center = (left + right) >> 1
        elif left != KEINE and lastw > 0:
            center = left + (lastw >> 1)
        elif right != KEINE and lastw > 0:
            center = right - (lastw >> 1)
        if center < 2:
            center = 2
        if center > w - 3:
            center = w - 3
        n += 1
        y -= step
    return n


_VIPER_SRC = """
@micropython.viper
def zeilen_scan_vp(buf, w: int, y0: int, y1: int, step: int, thr: int, kon: int, start: int, out) -> int:
    p = ptr8(buf)
    o = ptr16(out)
    center = start
    lastw = 0
    n = 0
    y = y0
    while y > y1:
        row = y * w
        left = 0xFFFF
        x = center
        while x >= 2:
            a = int(p[row + x])
            b = int(p[row + x - 2])
            if a - b > thr and b * 100 < a * kon:
                left = x - 1
                break
            x -= 1
        right = 0xFFFF
        x = center
        while x < w - 2:
            a = int(p[row + x])
            b = int(p[row + x + 2])
            if a - b > thr and b * 100 < a * kon:
                right = x + 1
                break
            x += 1
        i = 3 * n
        o[i] = y
        o[i + 1] = left
        o[i + 2] = right
        if left != 0xFFFF and right != 0xFFFF:
            lastw = right - left
            center = (left + right) >> 1
        elif left != 0xFFFF and lastw > 0:
            center = left + (lastw >> 1)
        elif right != 0xFFFF and lastw > 0:
            center = right - (lastw >> 1)
        if center < 2:
            center = 2
        if center > w - 3:
            center = w - 3
        n += 1
        y -= step
    return n
"""


def baue_scanner(testbild):
    """Nimmt Viper (schnell), wenn es geht und dasselbe Ergebnis liefert, sonst Python."""
    from array import array
    try:
        import micropython
        g = {"micropython": micropython}
        exec(_VIPER_SRC, g)
        vp = g["zeilen_scan_vp"]
        o1 = array("H", [0] * (3 * MAX_ZEILEN))
        o2 = array("H", [0] * (3 * MAX_ZEILEN))
        n1 = zeilen_scan_py(testbild, W, Y_START, Y_ENDE, SCHRITT, SCHWELLE, KONTRAST, X_MITTE, o1)
        n2 = vp(testbild, W, Y_START, Y_ENDE, SCHRITT, SCHWELLE, KONTRAST, X_MITTE, o2)
        if n1 == n2 and list(o1[:3 * n1]) == list(o2[:3 * n2]):
            print("Zeilensuche: Viper (schnell)")
            return vp
        print("WARNUNG: Viper-Ergebnis weicht ab -> Python")
    except Exception as e:
        print("Viper nicht verfuegbar (%s) -> Python" % e)
    return zeilen_scan_py


# ---------------------------------------------------------------- Auswertung

def auswerten(out, n):
    """-> (gueltig, [nah, mitte, fern], qualitaet, kreuzung, start_naechstes_bild)"""
    zeilen = {}          # y -> (mitte, breite) fuer gute Zeilen
    gute = 0
    luecke = 0
    gute_unten = False
    kreuzung = False
    start = X_MITTE
    for i in range(n):
        y = out[3 * i]
        l = out[3 * i + 1]
        r = out[3 * i + 2]
        if l != KEINE and r != KEINE and r - l >= MIN_BREITE:
            if gute == 0:
                start = (l + r) >> 1    # unterste gute Zeile: Startpunkt fuers naechste Bild
            gute += 1
            zeilen[y] = ((l + r) * 0.5, r - l)
            if luecke >= 3 and gute_unten:
                kreuzung = True         # Spur unterbrochen und danach wieder da (Versuch)
            luecke = 0
            gute_unten = True
        else:
            luecke += 1

    # Pro Zielzeile alle guten Zeilen im Fenster +-3 Schritte nehmen, Zeilen mit
    # unpassender Breite (Rauschen, Glanz) verwerfen und den Median der Mitten benutzen.
    # So verfaelscht eine einzelne gestoerte Zeile den Wert nicht mehr.
    werte = []
    for ziel in (Y_NAH, Y_MITTE, Y_FERN):
        kand = []
        for fenster in (3 * SCHRITT, 6 * SCHRITT):
            kand = [zeilen[y] for y in range(ziel - fenster, ziel + fenster + 1) if y in zeilen]
            if kand:
                break
        if kand:
            breiten = sorted([b for _m, b in kand])
            mb = breiten[len(breiten) // 2]
            mitten = sorted([m for m, b in kand if abs(b - mb) <= 0.2 * mb + 2])
            mitte = mitten[len(mitten) // 2]
            v = int((mitte - X_MITTE) * 2000 / mb)   # Promille der halben Spurbreite
            werte.append(max(-2000, min(2000, v)))
        else:
            werte.append(None)

    # fehlende Werte von weiter unten uebernehmen (fern <- mitte <- nah) und umgekehrt
    for i in (1, 2):
        if werte[i] is None:
            werte[i] = werte[i - 1]
    for i in (1, 0):
        if werte[i] is None:
            werte[i] = werte[i + 1]
    gueltig = gute >= 5 and werte[0] is not None
    if not gueltig:
        werte = [0, 0, 0]
    qualitaet = (100 * gute) // n if n else 0
    return gueltig, werte, qualitaet, kreuzung, start


def verarbeite(buf, scanner, out, start):
    """Ein Bild komplett auswerten (ohne Hardware). Wird von run() UND von der
    Simulation am PC benutzt - so laeuft dort genau derselbe Code.
    -> (n, gueltig, werte, qualitaet, kreuzung, flags, start_naechstes_bild)"""
    n = scanner(buf, W, Y_START, Y_ENDE, SCHRITT, SCHWELLE, KONTRAST, start, out)
    gueltig, werte, qualitaet, kreuzung, start_neu = auswerten(out, n)
    flags = (1 if gueltig else 0) | (2 if kreuzung else 0)
    return n, gueltig, werte, qualitaet, kreuzung, flags, (start_neu if gueltig else X_MITTE)


# ---------------------------------------------------------------- Kamera / Hauptschleife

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
    try:
        from machine import LED
        return LED("LED_GREEN"), LED("LED_RED")
    except Exception:
        try:
            import pyb
            return pyb.LED(2), pyb.LED(1)
        except Exception:
            return None, None


def run():
    import time
    from array import array
    from machine import UART

    snap = kamera_start()
    uart = UART(1, BAUD)
    try:
        uart.init(BAUD, bits=8, parity=None, stop=1, timeout=0, rxbuf=512)
    except Exception:
        pass
    led_gruen, led_rot = leds_holen()

    img = snap()
    if img.width() != W or img.height() != H:
        raise ValueError("Bildgroesse %dx%d statt %dx%d" % (img.width(), img.height(), W, H))
    scanner = baue_scanner(img.bytearray())
    out = array("H", [0] * (3 * MAX_ZEILEN))

    seq = 0
    start = X_MITTE
    rx = b""
    k64_status = ""
    bilder = 0
    t_info = time.ticks_ms()
    letzte = ""

    while True:
        img = snap()
        buf = img.bytearray()
        n, gueltig, werte, qualitaet, kreuzung, flags, start = verarbeite(buf, scanner, out, start)

        letzte = nachricht_L(seq, flags, werte[0], werte[1], werte[2], qualitaet)
        uart.write(letzte)
        seq = (seq + 1) & 255
        bilder += 1

        if led_gruen:
            if gueltig:
                led_gruen.on()
                led_rot.off()
            else:
                led_gruen.off()
                led_rot.on()

        if DEBUG_ZEICHNEN:
            for i in range(n):
                y = out[3 * i]
                l = out[3 * i + 1]
                r = out[3 * i + 2]
                if l != KEINE:
                    img.set_pixel(l, y, 255)
                if r != KEINE:
                    img.set_pixel(r, y, 255)
                if l != KEINE and r != KEINE:
                    img.set_pixel((l + r) >> 1, y, 0)
            for y, v in ((Y_NAH, werte[0]), (Y_MITTE, werte[1]), (Y_FERN, werte[2])):
                img.draw_line(X_MITTE, y, X_MITTE + v * 40 // 1000, y, color=255, thickness=2)
            img.draw_line(X_MITTE, Y_START, X_MITTE, Y_ENDE, color=128)

        # Status vom K64 mitlesen (nur zur Anzeige)
        k = uart.any()
        if k:
            d = uart.read(k)
            if d:
                rx += d
            while b"\n" in rx:
                zeile, rx = rx.split(b"\n", 1)
                if zeile.startswith(b"$S"):
                    k64_status = zeile.decode()
            if len(rx) > 200:
                rx = b""

        jetzt = time.ticks_ms()
        if time.ticks_diff(jetzt, t_info) >= 1000:
            fps = bilder * 1000 / time.ticks_diff(jetzt, t_info)
            t_info = jetzt
            bilder = 0
            print("%4.1f Bilder/s | %s | K64: %s" % (fps, letzte.strip(), k64_status or "-"))


if __name__ == "__main__":
    run()
