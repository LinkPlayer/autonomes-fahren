# main.py - NXP Cup Kamera v0 (OpenMV Cam RT1062): Strecke erkennen, Versatz an K64 schicken
#
# Ablauf pro Bild:
#   1. Graustufenbild 320x240 aufnehmen
#   2. Zeile fuer Zeile von unten nach oben: von der Mitte nach links und rechts laufen,
#      bis die Helligkeit stark abfaellt (weisse Spur -> schwarze Randlinie)
#   3. Mitte der Spur in drei Zeilen (nah / mittel / fern) -> Versatz zur Fahrzeugmitte
#   4. Nachricht $L,... ueber UART1 (P4) an den K64 schicken; der K64 regelt die Lenkung
#   5. Wahlweise Rohbild + Werte auf die SD-Karte schreiben (AUFNAHME, siehe unten)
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
# 04.12. (Teststrecke): Kamera deutlich steiler nach unten geneigt. Das eigene Auto ist jetzt
# unten im Bild (Stossstange ab Zeile ~171, Vorderraeder Zeile ~187-210), daneben die Randlinien.
# Alle Zeilen/Spalten unten sind fuer diese Neigung eingestellt (aus dem Screenshot 12:08).
# Die Simulation hat noch die alte Kamera und nimmt ihre eigenen Werte (nxpsim/kamera_algo.py).
X_MITTE = 148         # Bildspalte der Fahrzeugmitte: Mitte von Stossstange und Vorderraedern im Bild.
                      # Pruefen: Auto mittig und gerade auf eine Gerade, LENKTEST -> Lenkwert etwa 0
                      # (ANLEITUNG_K64 Abschn. 9). Vorher (alte Neigung) 150.
Y_START = 230         # unterste ausgewertete Bildzeile (neben dem Auto, siehe AUTO_...)
Y_ENDE = 36           # oberste ausgewertete Bildzeile, ca. 70-80 cm voraus (vorher 100 bei alter Neigung)
SCHRITT = 2           # jede 2. Zeile auswerten
SCHWELLE = 30         # Mindest-Helligkeitsabfall weiss -> schwarz (0..255)
KONTRAST = 70         # ... und die dunkle Seite hat hoechstens 70 % der Helligkeit der hellen
                      # (verhindert Fehlkanten durch Rauschen, Glanzflecken und Schatten)
MIN_BREITE = 24       # schmaler als das (Pixel) ist keine Spur
HALB_MAX = 24         # so viele Zeilen ueber der letzten guten Zeile darf eine einzelne Kante reichen
ZIEL_BIS = 110        # Start-/Ziellinie nur bis zu dieser Zeile suchen (nah vor der Stossstange; Zeilen mit
                      # dem eigenen Auto werden dabei uebersprungen). Alte Neigung: 160.
LUECKE_MIN = 7        # Kreuzung: so viele ausgewertete Zeilen in Folge ganz ohne Kanten (weniger: Rauschen meldet Kreuzungen)
NEUSTART_TOL = 8      # Nach einer Luecke (mind. 2 Zeilen verworfen) muessen BEIDE Kanten wieder da sein,
NEUSTART_BREITE = 20  # hoechstens 4 + NEUSTART_TOL Pixel neben der Fortsetzung, Breite hoechstens 20 % daneben.
                      # Sonst haelt die Auswertung Tuerrahmen/Kisten hinter dem Spurende fuer die Spur (04.12.)
Y_NAH, Y_MITTE, Y_FERN = 158, 110, 56    # Zeilen fuer die drei Versatzwerte (alte Neigung: 210, 160, 120).
                      # Etwa dieselben Abstaende wie vorher (gleiche Spurbreite im Bild): nah direkt vor
                      # der Stossstange, fern ca. 65 cm voraus. Damit passen Kp und Gewichte im K64 weiter.
# Das eigene Auto im Bild: ab Zeile AUTO_OBEN (nach unten) zwischen den Spalten AUTO_L und AUTO_R.
# Dort wird keine Kante gesucht; links und rechts davon schon (Randlinien neben dem Auto).
# Grosszuegig wegen Raeder, Kabel und Reflexen. AUTO_OBEN = 240 schaltet das aus.
AUTO_OBEN = 165       # Stossstange beginnt bei Zeile ~171
# Enge Kurven (04.12.): Ist nur eine Linie im Bild, laeuft die Mitte an dieser Linie entlang weiter
# ("Kette"), mit der Spurbreite einer Geraden und quer zur Linie gemessen (Dylans Idee: Richtung
# der Linie aus den Punkten darueber/darunter). Vorher fehlte dann "nah" -> Auto blieb stehen.
KETTE = True          # False = aus (alte Kamera in der Simulation)
KETTE_MIN = 10        # so viele Zeilen mit nur einer Linie reichen fuer "gueltig" (ohne 2 gute Zeilen)
KANTE_FEST = 3        # eine Kante gilt erst nach so vielen Zeilen in Folge als "bekannt". Vorher darf
                      # eine andere Kante sie ersetzen (04.12.: das fast waagrechte Ende der Insel wurde
                      # in der untersten Zeile gefunden, danach galt die echte Inselkante als "unstetig"
                      # und wurde fuer das ganze Bild verworfen -> Flackern zwischen zwei Deutungen)
KETTE_MAX_BILDER = 100 # hoechstens so viele Bilder in Folge nur mit der Kette gueltig (ca. 2-3 s), dann
                      # muss wieder ein Bild mit beiden Linien kommen. Notbremse, falls die Pruefung
                      # "neben der Strecke" (AUSSEN_PRUEFEN) einmal nicht greift. Auf der Strecke
                      # reicht das fuer jede Kurve (auch leicht versetzt in einer langen Kurve).
BREITE_UNTEN = 236    # Spurbreite (Pixel) einer Geraden in Zeile Y_START, solange noch nichts gelernt ist
BREITE_STEIG = 0.86   # ... pro Zeile nach oben so viel schmaler (gemessen im Bild vom 04.12. 12:08)
FERN_HOCHRECHNEN = 0.5  # fehlt "fern": mitte + 0.5 * (mitte - nah) * Abstand (0 = mitte kopieren wie frueher).
                      # 08.12. Simulation: 0.75 -> Oval 5 mm mehr Abweichung (schneidet die Kurven), 0.5 -> 3 mm,
                      # Acht deutlich besser. Mehr "fern" liess das echte Auto am 04.12. enge Kurven schneiden.
KETTE_S0 = 0.45       # Neigung der Randlinien (Pixel pro Zeile) auf einer Geraden
SPRUNG_MAX = 0        # nah/mitte/fern aendern sich pro Bild hoechstens um so viel Promille (0 = aus).
                      # 04.12.: mit 200 fuhr das Auto mehrfach von der Strecke (bremst die grossen,
                      # echten Spruenge der Kette beim Einlenken) -> aus, bis mit Aufnahmen geprueft.
                      # Springt ein Wert (z. B. "mitte" beim Einfahren in die Kurve von gemessen auf
                      # die Kette), wird daraus eine kurze Rampe statt eines Rucks (04.12.).
AUTO_L, AUTO_R = 95, 212   # Auto mit Raedern und Kabeln: Spalte ~105-200
# Kreuzung in X-Form (08.12., Acht): Kurz vor der Kreuzung enden die Inseln mitten im Bild, und die
# Randlinien biegen in die Seitenarme ab. Vorher folgte die Auswertung dann der einen Linie in den rechten
# Arm (Auto bog ab). Jetzt gilt "Kreuzung", wenn auf beiden Seiten die Kante mitten im Bild endet oder die
# letzte einzelne Kante nach aussen abknickt. Dann folgt die Auswertung keiner einzelnen Linie mehr, sondern
# sucht den geraden Arm gegenueber (beide Kanten, so breit wie die Spur) und lenkt dorthin.
KREUZUNG_BILDER = 25  # so viele Bilder nach dem letzten Anzeichen bleibt "Kreuzung" an (ca. 0,5 s)
KREUZUNG_BLIND = 12   # so viele Bilder darf die Kamera mitten in der Kreuzung ohne Spur die letzten Werte
                      # weiter melden (ca. 0,27 s, gerade drueber). Danach "ungueltig", der K64 haelt nach
                      # weiteren 300 ms an. 08.12.: noetig waren hoechstens ca. 6 Bilder (0,13 s).
KREUZUNG_BREIT = 1.25 # im Kreuzungsmodus: Zeile breiter als 1,25 Spurbreiten -> eine Kante gehoert zum Seitenarm
RAND = 10             # endet eine Kante naeher als das am Bildrand oder am Auto, hat sie nur das Bild verlassen
ARM_MIN = 4           # so viele Zeilen in Folge braucht der gerade Arm
ARM_BREITE = 25       # Breite des Arms hoechstens so viel Prozent neben der Spurbreite einer Geraden
AUSSEN_PRUEFEN = True # Auto neben der Strecke erkennen und "ungueltig" melden (dann haelt der K64 an).
                      # Geprueft wird an den Kanten: Innen (zur Bildmitte) muss es heller sein als hinter
                      # der schwarzen Linie. Steht das Auto neben der Strecke, ist es umgekehrt: innen
                      # grauer Boden, hinter der Linie die weisse Spur (04.12.: Auto fuhr sonst neben
                      # dem Rand und durch den Flur weiter). Auf einer Strecke, deren Umgebung heller ist
                      # als die Spur (z. B. Papier auf weissen Fliesen), auf False stellen.
AUSSEN_ABSTAND = 15   # so viel heller (0..255, mind. 1/8 der Helligkeit) muss eine Seite sein
AUSSEN_MIN = 3        # ungueltig ab so vielen Kanten "von aussen gesehen", wenn das mehr sind als "von innen"
DEBUG_ZEICHNEN = True # Kanten/Mitte ins Bild malen (nur wenn die IDE verbunden ist; Firmware 5.x: Positionen als Tupel)

# Aufnahme auf die SD-Karte (Ordner fahrten/auto_001, auto_002 ... im Format der Simulation).
# Am PC mit Simulation/auswertung.py ansehen: Dort wird jedes Bild mit dieser main.py nachgerechnet.
AUFNAHME = 0          # 0 = aus (fuer Fahrten), 1 = in FAHREN und LENKTEST (und 2 s danach), 2 = immer,
                      # 3 = solange die Kamera die Linie sieht (und 2 s danach). 3 braucht keinen K64-Status:
                      # Auto hochheben -> nach 2 s Pause (blaue LED aus) -> dann gefahrlos ausschalten.
                      # 4 = nur waehrend der Fahrt: K64 in FAHREN, ab dem Countdown bis 2 s nach dem Halt
                      # (braucht den K64-Status, Terminal zeigt "K64: $S,...").
                      # Nur zur Fehlersuche einschalten, mit frisch formatierter oder neuer Karte:
                      # Eine langsame oder beschaedigte Karte kann die Kamera kurz aufhalten (03.12.).
AUFNAHME_JEDES = 2    # jedes n-te Bild speichern (2 = ca. 23 Bilder/s)
AUFNAHME_JPG = 1      # 1 = jedes Bild als eigene JPG-Datei (b00000.jpg ...), robust, wie andere Gruppen
AUFNAHME_ORDNER_BILDER = 250  # so viele Bilder je Unterordner (t000, t001 ...). Viele Dateien in einem Ordner
                      # machen das Speichern langsam (08.12.: 12 ms am Anfang, 29 ms nach 1400 Bildern,
                      # die Kamera fiel dadurch von 43 auf 33 Bilder/s)
                      # 0 = alle Bilder roh in eine Datei bilder.u8 (beim 1. Versuch 03.12. kaputt)
AUFNAHME_QUALITAET = 90    # JPG-Qualitaet (90: ca. 15-25 kB pro Bild)
AUFNAHME_MIT_IDE = False   # mit USB/IDE nicht aufnehmen: Dann haengt die Karte auch am PC
AUFNAHME_MAX_MB = 3000     # pro Einschalten hoechstens so viel (30 Bilder/s = 2,3 MB/s)
AUFNAHME_NACHLAUF_MS = 2000
AUFNAHME_START_MS = 2000   # fruehestens so lange nach dem Start anlegen (vorher sendet die Kamera schon normal)
AUFNAHME_STAU_MS = 120     # dauert das Speichern eines Bildes laenger: Aufnahme aus (der K64 haelt nach
                           # 150 ms ohne Kamera-Nachricht an, eine haengende Karte soll nie das Fahren stoeren)
AUFNAHME_LOG = True        # kamera_log.txt auf der Karte: Start, Fehler, Bildrate, Speicherzeiten (Fehlersuche)
SD = "/sdcard"        # Firmware 5: SD-Karte hier, interner Speicher unter /flash (dorthin nie)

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

def maske_wert():
    """Auto-Ausschnitt als eine Zahl fuer die Zeilensuche: Zeile | links << 9 | rechts << 18."""
    return (AUTO_OBEN & 0x1FF) | ((AUTO_L & 0x1FF) << 9) | ((AUTO_R & 0x1FF) << 18)


def zeilen_scan_py(buf, w, y0, y1, step, thr, kon, start, out, maske=0):
    mo = maske & 0x1FF              # ab dieser Zeile ist das eigene Auto im Bild ...
    ml = (maske >> 9) & 0x1FF       # ... zwischen diesen Spalten: dort nicht suchen
    mr = (maske >> 18) & 0x1FF
    center = start
    lastw = 0
    n = 0
    y = y0
    while y > y1:
        row = y * w
        xl = center
        xr = center
        if y >= mo and mr > ml:
            if xl > ml:
                xl = ml
            if xr < mr:
                xr = mr
        left = KEINE
        x = xl
        while x >= 2:
            a = buf[row + x]
            b = buf[row + x - 2]
            if a - b > thr and b * 100 < a * kon:
                left = x - 1
                break
            x -= 1
        right = KEINE
        x = xr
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
def zeilen_scan_vp(buf, w: int, y0: int, y1: int, step: int, thr: int, kon: int, start: int, out, maske: int) -> int:
    p = ptr8(buf)
    o = ptr16(out)
    mo = maske & 0x1FF
    ml = (maske >> 9) & 0x1FF
    mr = (maske >> 18) & 0x1FF
    center = start
    lastw = 0
    n = 0
    y = y0
    while y > y1:
        row = y * w
        xl = center
        xr = center
        if y >= mo and mr > ml:
            if xl > ml:
                xl = ml
            if xr < mr:
                xr = mr
        left = 0xFFFF
        x = xl
        while x >= 2:
            a = int(p[row + x])
            b = int(p[row + x - 2])
            if a - b > thr and b * 100 < a * kon:
                left = x - 1
                break
            x -= 1
        right = 0xFFFF
        x = xr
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
        mw = maske_wert()
        n1 = zeilen_scan_py(testbild, W, Y_START, Y_ENDE, SCHRITT, SCHWELLE, KONTRAST, X_MITTE, o1, mw)
        n2 = vp(testbild, W, Y_START, Y_ENDE, SCHRITT, SCHWELLE, KONTRAST, X_MITTE, o2, mw)
        if n1 == n2 and list(o1[:3 * n1]) == list(o2[:3 * n2]):
            print("Zeilensuche: Viper (schnell)")
            return vp
        print("WARNUNG: Viper-Ergebnis weicht ab -> Python")
    except Exception as e:
        print("Viper nicht verfuegbar (%s) -> Python" % e)
    return zeilen_scan_py


# ---------------------------------------------------------------- Auswertung

def neuer_zustand():
    """Was sich die Auswertung von Bild zu Bild merkt: die Spurbreite pro Zeile, gelernt auf
    geraden Stuecken (damit werden die Versatzwerte in Kurven richtig skaliert). Dazu an Kreuzungen:
    "kreuzung" (so viele Bilder gelten noch die Kreuzungsregeln), "arm" (Richtung des geraden Arms
    als Mitte = a + b * Zeile), "letzte" (nah/mitte des letzten gueltigen Bildes), "halten"."""
    from array import array
    return {"breite": array("f", [0.0] * MAX_ZEILEN), "gerade": 0, "kreuzung": 0, "arm": None}


def seite(buf, w, y, x, richtung, b):
    """Kante bei (x, y); richtung -1 = linke Kante (die Linie liegt links davon), +1 = rechte.
    Vergleicht die Helligkeit innen (Richtung Bildmitte) mit der hinter der schwarzen Linie.
    -> 1: innen heller (so sieht es auf der Spur aus: weisse Spur | Linie | Boden),
      -1: hinter der Linie heller (Auto steht neben der Spur: Boden | Linie | weisse Spur),
       0: unklar (Bildrand, beide Seiten aehnlich, z. B. Nachbarspur)."""
    row = y * w
    s = 0
    k = 3
    while k < 7:
        xx = x - richtung * k
        if xx < 0 or xx >= w:
            return 0
        s += buf[row + xx]
        k += 1
    innen = s >> 2
    tief = buf[row + x]
    xx = x + richtung
    ende = x + richtung * (int(0.12 * b) + 6)
    while xx != ende:
        if xx < 0 or xx >= w:
            return 0
        v = buf[row + xx]
        if v < tief:
            tief = v
        elif v - tief > ((innen - tief) >> 1):
            break               # hinter der Linie wird es wieder hell
        xx += richtung
    else:
        return 1                # hinter der Linie bleibt es dunkel
    s = 0
    k = 1
    while k < 5:
        x2 = xx + richtung * k
        if x2 < 0 or x2 >= w:
            return 0
        s += buf[row + x2]
        k += 1
    aussen = s >> 2
    abst = innen >> 3
    if abst < AUSSEN_ABSTAND:
        abst = AUSSEN_ABSTAND
    if aussen > innen + abst:
        return -1
    if innen > aussen + abst:
        return 1
    return 0


def frei_im_bild(x, y):
    """True: Stelle (x, y) liegt frei im Bild, nicht am Bildrand und nicht am eigenen Auto. Endet dort eine
    Kante, ist die Linie zu Ende (Insel, Ecke einer Kreuzung) und nicht nur aus dem Bild gelaufen."""
    if x < RAND or x > W - 1 - RAND:
        return False
    if AUTO_R > AUTO_L and y >= AUTO_OBEN - RAND and AUTO_L - RAND < x < AUTO_R + RAND:
        return False
    return True


def breite_gerade(tab, i, y):
    """Spurbreite einer Geraden in Zeile y (Index i): gelernt, sonst aus BREITE_UNTEN, sonst 0 (unbekannt)."""
    if tab is not None and 0 <= i < len(tab) and tab[i] > 0:
        return tab[i]
    if BREITE_UNTEN > 0:
        return BREITE_UNTEN - BREITE_STEIG * (Y_START - y)
    return 0.0


_ARM_OUT = None


def arm_suchen(buf, scanner, tab, y_von, am, bm):
    """Gerader Arm einer Kreuzung: Zeilen ab y_von nach oben einzeln absuchen, Start bei der vorhergesagten
    Mitte am + bm * y (bzw. der Mitte der Zeile darunter, solange sie zum Arm passt). Ein eigener Start ist
    noetig, weil die normale Suche ueber der Kreuzung oft mitten auf einer Insel beginnt und sie nicht sieht.
    -> laengste Folge [(y, l, r), ...] mit beiden Kanten und der Breite einer Spur, oder None."""
    global _ARM_OUT
    if _ARM_OUT is None:
        from array import array
        _ARM_OUT = array("H", [0] * 3)
    o = _ARM_OUT
    maske = maske_wert()
    beste = []
    lauf = []
    x = -1
    y = y_von
    while y > Y_ENDE:
        x0 = x if x >= 0 else int(am + bm * y)
        x0 = 2 if x0 < 2 else (W - 3 if x0 > W - 3 else x0)
        scanner(buf, W, y, y - 1, 1, SCHWELLE, KONTRAST, x0, o, maske)
        l = o[1]
        r = o[2]
        bg = breite_gerade(tab, (Y_START - y) // SCHRITT, y)
        ok = (l != KEINE and r != KEINE and bg >= MIN_BREITE and
              abs((r - l) - bg) <= ARM_BREITE * bg / 100)
        # zur Zeile darunter passend: jede Kante stetig, Breite aendert sich nur wie bei einer Spur
        if ok and lauf and (abs(l - lauf[-1][1]) > 3 * SCHRITT or abs(r - lauf[-1][2]) > 3 * SCHRITT or
                            abs((r - l) - (lauf[-1][2] - lauf[-1][1])) > 2 * SCHRITT):
            if len(lauf) > len(beste):
                beste = lauf
            lauf = []
        if ok:
            lauf.append((y, l, r))
            x = (l + r) >> 1
        else:
            if len(lauf) > len(beste):
                beste = lauf
            lauf = []
            x = -1
            if len(beste) >= 3 * ARM_MIN:
                break           # langer Arm gefunden und zu Ende: Rest nicht mehr absuchen (Rechenzeit)
        y -= SCHRITT
    if len(lauf) > len(beste):
        beste = lauf
    return beste if len(beste) >= ARM_MIN else None


def auswerten(out, n, zustand=None, buf=None, scanner=None):
    """-> (gueltig, [nah, mitte, fern], qualitaet, kreuzung, start_naechstes_bild)

    Von unten nach oben:
    - "Gute" Zeile: beide Kanten gefunden.
    - "Halbe" Zeile: nur eine Kante (in engen Kurven verlaesst die Innenkante das Bild).
      Die Mitte wird aus dieser Kante und der erwarteten Breite geschaetzt - aber nur bis
      HALB_MAX Zeilen ueber der letzten guten Zeile (an Kreuzungen fuehrt die eine Kante
      sonst in den falschen Abzweig).
    - Jede Kante muss zur Zeile darunter passen (die Spur ist stetig). Eine verlorene Kante
      zaehlt nur, wenn sie gleich wieder auftaucht - sonst wuerde in engen Kurven die
      Gegenseite der Kurve als Spur genommen.
    - Kreuzung: Luecke ganz ohne Kanten (mind. LUECKE_MIN Zeilen), danach geht die Spur weiter.
    - Neustart nach verworfenen Zeilen (Kreuzung, Spurende): nur mit beiden Kanten nahe der
      Fortsetzung und passender Breite (NEUSTART_TOL, NEUSTART_BREITE). Sonst werden Tuerrahmen
      oder Kisten hinter dem Spurende zur Spur.
    """
    tab = zustand["breite"] if zustand is not None else None
    zeilen = []                 # (y, mitte, breite, gut)
    pruef = []                  # (y, l, r, breite) jeder 3. angenommenen Zeile: Auto neben der Spur?
    gute = 0
    halbe = 0
    start = -1
    kreuzung = False
    leer = 0
    luecke = False
    s0 = s1 = s2 = sb = syb = 0.0       # Ausgleichsgerade Breite(y) der guten Zeilen
    l_alt = r_alt = -1
    y_l = y_r = 0
    s_l = s_r = 0.0             # Steigung der Kanten (Pixel pro Zeile), um sie weiterzufuehren
    l_weg = r_weg = False
    l_n = r_n = 0               # so viele Zeilen hat die Kante schon (ab KANTE_FEST gilt sie als bekannt)
    sm = sym = 0.0              # Ausgleichsgerade Mitte(y) der guten Zeilen (Richtung der Spur)
    y_gut0 = -1                 # unterste gute Zeile
    l_fehlt = r_fehlt = 0       # so viele Zeilen fehlt die bekannte Kante schon
    offen_l = offen_r = False   # Kante endet mitten im Bild (Insel zu Ende, Ecke einer Kreuzung)
    knick = False               # letzte einzelne Kante knickt nach aussen ab (Seitenarm)
    knick_n = 0
    kr = zustand is not None and zustand.get("kreuzung", 0) > 0   # Kreuzungsregeln an
    kr_hier = False             # Kreuzung in diesem Bild erkannt
    l_durch = r_durch = True    # Kante ueber dem Auto bisher in jeder Zeile gefunden
    l_roh = r_roh = KEINE       # Kanten der Zeile darunter, wie gefunden (vor der Pruefung)
    y_gut = Y_START + SCHRITT    # letzte gute Zeile
    y_akz = Y_START + SCHRITT    # letzte angenommene Zeile (gut oder halb)
    for i in range(n):
        y = out[3 * i]
        l = out[3 * i + 1]
        r = out[3 * i + 2]
        if luecke:
            l_weg = r_weg = False   # nach einer Luecke duerfen beide Kanten neu anfangen
        # Neustart: ueber der letzten angenommenen Zeile wurden mind. 2 Zeilen verworfen
        # (Kreuzung, Spurende, Spur aus dem Bild). Dann gelten strengere Regeln (unten).
        # Ausnahme: Die Luecke kommt vom eigenen Auto (letzte angenommene Zeile im Auto-Bereich,
        # dort ist die Linie oft hinter dem Ausschnitt versteckt). Dann geht die Linie einfach weiter.
        # (08.12.: nur, wenn die Kante ueber dem Auto Zeile fuer Zeile weiterlaeuft. Sonst wurde an der
        # Kreuzung die Randlinie eines Seitenarms weit oben zur "Fortsetzung" und das Auto bog ab.)
        if y >= AUTO_OBEN:
            l_durch = r_durch = True
            l_roh = r_roh = KEINE   # neben dem Auto findet die Suche oft eine falsche Kante (Linie verdeckt)
        else:               # dieselbe Kante: in jeder Zeile da und hoechstens 3 Schritte versetzt
            l_durch = l_durch and l != KEINE and (l_roh == KEINE or -3 * SCHRITT <= l - l_roh <= 3 * SCHRITT)
            r_durch = r_durch and r != KEINE and (r_roh == KEINE or -3 * SCHRITT <= r - r_roh <= 3 * SCHRITT)
            l_roh = l
            r_roh = r
        # Pro Kante: Sie lag zuletzt neben dem Auto (bzw. es gab noch keine Zeile) und laeuft darueber weiter.
        # (08.12. nachmittags: vorher zaehlte die letzte Zeile irgendeiner Kante. Reichte die Innenkante am
        # Bildrand 2 Zeilen ueber das Auto, ging die Aussenkante verloren -> mitte/fern fehlten 1 Bild lang.)
        auto_l = l_durch and AUTO_R > AUTO_L and (y_l >= AUTO_OBEN if l_alt >= 0 else y_akz >= AUTO_OBEN)
        auto_r = r_durch and AUTO_R > AUTO_L and (y_r >= AUTO_OBEN if r_alt >= 0 else y_akz >= AUTO_OBEN)
        auto_luecke = auto_l or auto_r
        neu = len(zeilen) > 0 and y_akz - y > 3 * SCHRITT and not auto_luecke
        # Kante muss dort liegen, wo die Kante von unten (gerade weitergefuehrt) hinkommt.
        # So werden z. B. die gebogenen Randlinien einer Kreuzung nicht fuer die Spur gehalten.
        # Eine Kante mit erst 1-2 Zeilen (z. B. das waagrechte Ende einer Linie) ist noch nicht sicher:
        # Passt die naechste nicht dazu, faengt die Kante dort neu an, statt verworfen zu werden.
        if l != KEINE and l_alt >= 0:
            d = y_l - y
            tol = 4 + (NEUSTART_TOL if neu and d > NEUSTART_TOL else d)
            v = l - (l_alt + s_l * (y - y_l))
            if v > tol or -v > tol or (l_weg and d > 4 * SCHRITT):
                if l_n >= KANTE_FEST:
                    l = KEINE
                else:
                    l_alt = -1
                    s_l = 0.0
                    l_weg = False
                    l_n = 0
        if r != KEINE and r_alt >= 0:
            d = y_r - y
            tol = 4 + (NEUSTART_TOL if neu and d > NEUSTART_TOL else d)
            v = r - (r_alt + s_r * (y - y_r))
            if v > tol or -v > tol or (r_weg and d > 4 * SCHRITT):
                if r_n >= KANTE_FEST:
                    r = KEINE
                else:
                    r_alt = -1
                    s_r = 0.0
                    r_weg = False
                    r_n = 0
        # Bekannte Kante fehlt: nicht gefunden, oder statt ihr eine Kante weiter aussen (eine Kante weiter
        # innen ist z. B. ein Querstrich der Ziellinie, die Spur geht dahinter weiter). Endet sie mitten im
        # Bild? Nach 3 Zeilen ohne sie wird nachgesehen, wo sie jetzt waere. Am Bildrand/Auto hat sie nur das
        # Bild verlassen. Lief sie zuletzt schon schraeg (mehr als 0,9 Pixel pro Zeile), biegt sie in einer
        # Kurve weg (Insel einer Schleife, Scheitel einer engen Kurve). Nur eine fast gerade Kante, die
        # abbricht, ist eine Oeffnung.
        if l == KEINE and l_alt >= 0 and l_n >= KANTE_FEST:
            xp = l_alt + s_l * (y - y_l)
            if out[3 * i + 1] == KEINE or out[3 * i + 1] < xp:
                l_fehlt += 1
                if l_fehlt == 3 and -0.9 <= s_l <= 0.9 and frei_im_bild(xp, y):
                    offen_l = True
        else:
            l_fehlt = 0
        if r == KEINE and r_alt >= 0 and r_n >= KANTE_FEST:
            xp = r_alt + s_r * (y - y_r)
            if out[3 * i + 2] == KEINE or out[3 * i + 2] > xp:
                r_fehlt += 1
                if r_fehlt == 3 and -0.9 <= s_r <= 0.9 and frei_im_bild(xp, y):
                    offen_r = True
        else:
            r_fehlt = 0
        # Nur noch eine Kante, und die andere Seite ist offen: Knickt diese Kante nach aussen ab (2 Zeilen
        # lang), ist es die Randlinie eines Seitenarms -> ab hier keine Zeilen mit nur einer Kante mehr.
        if (l == KEINE) != (r == KEINE) and not knick:
            if l != KEINE and offen_r and l_alt >= 0 and y_l != y:
                sk = 0.5 * s_l + 0.5 * max(-4.0, min(4.0, (l - l_alt) / (y - y_l)))
                knick_n = knick_n + 1 if sk > 0.2 else 0
            elif r != KEINE and offen_l and r_alt >= 0 and y_r != y:
                sk = 0.5 * s_r + 0.5 * max(-4.0, min(4.0, (r - r_alt) / (y - y_r)))
                knick_n = knick_n + 1 if sk < -0.2 else 0
            if knick_n >= 2:
                knick = True
        if not kr_hier and ((offen_l and offen_r) or knick):
            kr_hier = True
            kr = True
        if knick and (l == KEINE or r == KEINE):
            continue
        if kr and (neu or (not zeilen and y < Y_NAH - 4 * SCHRITT)):
            continue            # Kreuzung: Spur, die erst weit vorne beginnt, nur ueber die Suche nach dem
                                # geraden Arm (unten), sonst wird ein Seitenarm zur Spur
        if kr and l != KEINE and r != KEINE:
            bg = breite_gerade(tab, i, y)
            if bg >= MIN_BREITE and r - l > KREUZUNG_BREIT * bg:
                # Kreuzung: Eine der Kanten gehoert schon zum Seitenarm (08.12.: an der Einfahrt in die
                # 90-Grad-Kreuzung war rechts die ferne Kante des Arms, Mitte 45 Pixel zu weit rechts ->
                # Lenkruck nach rechts, und der falsche Wert wurde durch die Kreuzung gehalten). Nur wenn eine
                # Kante gegenueber der Zeile darunter gesprungen ist und die andere glatt weiterlaeuft, die
                # gesprungene weglassen. Gehen beide gleichmaessig auseinander, stimmt die Mitte noch.
                dl = l - l_alt if l_alt >= 0 else 999
                dr = r - r_alt if r_alt >= 0 else 999
                dl = dl if dl >= 0 else -dl
                dr = dr if dr >= 0 else -dr
                tl = 3 * SCHRITT + (y_l - y if l_alt >= 0 else 0)
                tr = 3 * SCHRITT + (y_r - y if r_alt >= 0 else 0)
                if dr > tr and dl <= tl:
                    r = KEINE
                elif dl > tl and dr <= tr:
                    l = KEINE
        if l == KEINE and r == KEINE:
            if not (y >= AUTO_OBEN and AUTO_R > AUTO_L):   # im Auto-Bereich ist "leer" keine Kreuzung
                leer += 1
                if leer >= LUECKE_MIN and (gute + halbe) > 0:
                    luecke = True
            continue
        leer = 0
        # erwartete Breite: Ausgleichsgerade der guten Zeilen darunter, sonst gelernte Breite
        if s0 >= 4:
            dn = s0 * s2 - s1 * s1
            if dn > 1.0:
                bb = (s0 * syb - s1 * sb) / dn
                b_erw = (sb - bb * s1) / s0 + bb * y
            else:
                b_erw = sb / s0
        elif tab is not None and tab[i] > 0:
            b_erw = tab[i]
        elif s0 > 0:
            b_erw = sb / s0
        else:
            b_erw = 0.0
        # Neustart nur mit beiden Kanten und passender Breite. Eine einzelne Kante oder eine
        # falsche Breite nach einer Luecke ist meist etwas neben/hinter der Strecke.
        if neu and (l == KEINE or r == KEINE or
                    (b_erw >= MIN_BREITE and
                     abs((r - l) - b_erw) > NEUSTART_BREITE * b_erw / 100 + 2)):
            continue
        if l != KEINE and r != KEINE:
            if r - l < MIN_BREITE:
                continue
            if kr:              # Kreuzung: viel breiter als eine Spur ist die Kreuzungsflaeche selbst
                bg = breite_gerade(tab, i, y)
                if bg >= MIN_BREITE and r - l > 1.5 * bg:
                    continue
            m = (l + r) * 0.5
            b = r - l
            bw = b
            gut = True
        elif b_erw >= MIN_BREITE and y_gut - y <= HALB_MAX and (gute > 0 or not kr):
            m = l + b_erw * 0.5 if l != KEINE else r - b_erw * 0.5
            b = b_erw
            bw = b
            gut = False
        elif KETTE and not kr and y >= Y_MITTE - 3 * SCHRITT and (
                (l != KEINE and ((l_alt >= 0 and y_l - y <= 2 * SCHRITT) or auto_l)) or
                (r != KEINE and ((r_alt >= 0 and y_r - y <= 2 * SCHRITT) or auto_r))):
            # (Eine Kante, die in diesem Bild noch nie angenommen wurde, reicht nicht: Vorher galt jede neue
            # Einzelkante als "Kette", z. B. die Ecke des Teppichs an der Kreuzung -> nah +1000, Lenkruck.)
            # Enge Kurve: Die andere Linie ist aus dem Bild, die eine Linie laeuft aber Zeile fuer
            # Zeile weiter (Kette). Mitte = halbe Spurbreite einer Geraden, quer zur Linie gemessen:
            # Je schraeger die Linie im Bild liegt (Neigung s aus den Zeilen darunter), desto weiter
            # liegt die Mitte waagrecht weg (Faktor wurzel(1+s^2), bezogen auf die Gerade).
            if tab is not None and tab[i] > 0:
                b = tab[i]
            else:
                b = BREITE_UNTEN - BREITE_STEIG * (Y_START - y)
            if b < MIN_BREITE:
                continue
            sk = s_l if l != KEINE else s_r
            f = ((1.0 + sk * sk) / (1.0 + KETTE_S0 * KETTE_S0)) ** 0.5
            f = 1.0 if f < 1.0 else (2.5 if f > 2.5 else f)
            m = l + f * b * 0.5 if l != KEINE else r - f * b * 0.5
            bw = f * b          # schraeg gemessene Breite wie bei den halben Zeilen (08.12.: sonst lagen bei
                                # "mitte" Zeilen mit 130 und mit 205 Pixel Breite gemischt, und je nachdem,
                                # welche Sorte eine Zeile mehr hatte, sprang der Wert um ein Drittel -> Lenkruck)
            gut = False
        else:
            continue
        if l != KEINE:
            if l_alt >= 0 and y_l != y:
                s_l = 0.5 * s_l + 0.5 * max(-4.0, min(4.0, (l - l_alt) / (y - y_l)))
            l_alt = l
            y_l = y
            l_weg = False
            l_n += 1
        elif l_alt >= 0:
            if l_n >= KANTE_FEST:
                l_weg = True
            else:               # unsichere Kante gleich wieder weg: vergessen
                l_alt = -1
                s_l = 0.0
                l_n = 0
        if r != KEINE:
            if r_alt >= 0 and y_r != y:
                s_r = 0.5 * s_r + 0.5 * max(-4.0, min(4.0, (r - r_alt) / (y - y_r)))
            r_alt = r
            y_r = y
            r_weg = False
            r_n += 1
        elif r_alt >= 0:
            if r_n >= KANTE_FEST:
                r_weg = True
            else:
                r_alt = -1
                s_r = 0.0
                r_n = 0
        if gut:
            if luecke:
                kreuzung = True
            y_gut = y
            gute += 1
            s0 += 1
            s1 += y
            s2 += y * y
            sb += b
            syb += y * b
            sm += m
            sym += y * m
            if y_gut0 < 0:
                y_gut0 = y
        else:
            halbe += 1
        luecke = False
        if start < 0:
            start = int(m)          # unterste Zeile: Startpunkt fuers naechste Bild
        y_akz = y
        if len(zeilen) % 3 == 0:
            pruef.append((y, l, r, b))
        zeilen.append((y, m, bw, gut))

    # Kreuzung: den geraden Arm gegenueber suchen (ueber der letzten angenommenen Zeile). Richtung: die
    # guten Zeilen dieses Bildes (Spur vor der Kreuzung), sonst der Arm aus dem letzten Bild, sonst geradeaus.
    arm = None
    gute_haupt = gute           # gute Zeilen der normalen Suche (ohne Arm)
    if kr and scanner is not None and buf is not None:
        if s0 >= 5 and y_gut0 - y_gut >= 20:
            dn = s0 * s2 - s1 * s1
            bm = (s0 * sym - s1 * sm) / dn if dn > 1.0 else 0.0
            bm = -1.0 if bm < -1.0 else (1.0 if bm > 1.0 else bm)
            am = (sm - bm * s1) / s0
        elif zustand is not None and zustand.get("arm") is not None:
            am, bm = zustand["arm"]
        else:
            am, bm = X_MITTE, 0.0
        y_arm = (y_akz if zeilen else Y_START + SCHRITT) - SCHRITT
        arm = arm_suchen(buf, scanner, tab, y_arm, am, bm)
        if arm is None and (am != X_MITTE or bm != 0.0):
            # 08.12.: Ein falscher Arm (kurzes Stueck am Bildrand) blieb als Vorhersage stehen, danach wurde
            # nur noch dort gesucht und der echte Arm geradeaus nicht mehr gefunden -> ungueltig
            arm = arm_suchen(buf, scanner, tab, y_arm, X_MITTE, 0.0)
        if arm is not None:
            a0 = a1 = a2 = am_s = aym = 0.0
            for (y, l, r) in arm:
                m = (l + r) * 0.5
                zeilen.append((y, m, r - l, True))
                if len(zeilen) % 3 == 0:
                    pruef.append((y, l, r, r - l))
                a0 += 1
                a1 += y
                a2 += y * y
                am_s += m
                aym += y * m
            gute += len(arm)
            dn = a0 * a2 - a1 * a1
            bm = (a0 * aym - a1 * am_s) / dn if dn > 1.0 else 0.0
            bm = -1.0 if bm < -1.0 else (1.0 if bm > 1.0 else bm)
            if zustand is not None:
                zustand["arm"] = ((am_s - bm * a1) / a0, bm)

    # Pro Zielzeile alle Zeilen im Fenster +-3 Schritte nehmen (gute bevorzugt), Zeilen mit
    # unpassender Breite (Rauschen, Glanz) verwerfen und den Median der Mitten benutzen. Ist dort nichts,
    # das Fenster auf +-6 und zuletzt +-12 Schritte vergroessern. (08.12.: In Kurven endete die Kette oft
    # knapp unter dem Fenster von "fern". Dann wurde "mitte" kopiert, und sobald die Kette eine Zeile
    # weiter reichte, sprang fern von ca. 400 auf 1400 -> Lenkruck.)
    werte = []
    for ziel in (Y_NAH, Y_MITTE, Y_FERN):
        wert = None
        for fenster in (3 * SCHRITT, 6 * SCHRITT, 12 * SCHRITT):
            kand = [(m, b) for (y, m, b, g) in zeilen if g and -fenster <= y - ziel <= fenster]
            if len(kand) < 2:
                kand = [(m, b) for (y, m, b, g) in zeilen if -fenster <= y - ziel <= fenster]
            if kand:
                breiten = sorted([b for _m, b in kand])
                mb = breiten[len(breiten) // 2]
                mitten = sorted([m for m, b in kand if abs(b - mb) <= 0.2 * mb + 2])
                mitte = mitten[len(mitten) // 2]
                # Promille der halben Spurbreite. Bezug: gelernte Breite auf der Geraden (in
                # Kurven ist die gemessene Breite groesser, weil die Zeile die Spur schraeg schneidet)
                iz = (Y_START - ziel) // SCHRITT
                b0 = tab[iz] if tab is not None and 0 <= iz < n and tab[iz] > 0 else mb
                wert = max(-2000, min(2000, int((mitte - X_MITTE) * 2000 / b0)))
                break
        werte.append(wert)

    # Kreuzung: Fehlen nah/mitte (Auto mitten in der Kreuzung, vorne nur der gerade Arm), gelten die Werte
    # aus dem letzten Bild weiter. Den fernen Wert des Arms ueberall einzusetzen gaebe einen Ruck.
    # Hoechstens 3 * KREUZUNG_BILDER Bilder (ca. 1,6 s; 08.12.: die Kreuzung dauerte bis zu 1,1 s, nach 0,55 s
    # sprang nah sonst auf den fernen Wert des Arms).
    if zustand is not None:
        h = zustand.get("halten", 0)
        if kr and werte[0] is None and zustand.get("letzte") is not None and h < 3 * KREUZUNG_BILDER:
            werte[0] = zustand["letzte"][0]
            if werte[1] is None:
                werte[1] = zustand["letzte"][1]
            zustand["halten"] = h + 1
        elif werte[0] is not None:
            zustand["halten"] = 0
    # Fehlt nur fern (in Kurven endet die Spur seitlich im Bild), aus nah und mitte weiterrechnen statt
    # mitte zu kopieren. 08.12.: Mit der Kopie sprang fern um bis zu 1000, sobald die Spur wieder bis
    # nach oben reichte (Lenkruck); mit dem Hochrechnen deutlich weniger.
    if werte[2] is None and werte[0] is not None and werte[1] is not None and not kr and FERN_HOCHRECHNEN > 0:
        v = werte[1] + FERN_HOCHRECHNEN * (werte[1] - werte[0]) * (Y_MITTE - Y_FERN) / (Y_NAH - Y_MITTE)
        werte[2] = int(max(-2000, min(2000, v)))
    # fehlende Werte von weiter unten uebernehmen (fern <- mitte <- nah) und umgekehrt
    for i in (1, 2):
        if werte[i] is None:
            werte[i] = werte[i - 1]
    for i in (1, 0):
        if werte[i] is None:
            werte[i] = werte[i + 1]
    # gueltig: genug Zeilen, und mind. 2 mit beiden Linien. In engen Kurven reicht auch eine
    # lange Kette mit nur einer Linie (Breite dann aus der auf Geraden gelernten Tabelle).
    gueltig = (gute + halbe) >= 5 and (gute >= 2 or (KETTE and halbe >= KETTE_MIN)) and werte[0] is not None
    # Steht das Auto neben der Strecke? Dann sieht es die Randlinie von aussen (hinter der Linie
    # ist es heller als davor). Ohne diese Pruefung baut die Kette aus der Randlinie eine "Spur"
    # auf dem Boden daneben, und das Auto faehrt dort weiter (04.12.).
    innen = aussen = 0
    if AUSSEN_PRUEFEN and buf is not None and gueltig:
        for (y, l, r, b) in pruef:
            if l != KEINE:
                v = seite(buf, W, y, l, -1, b)
                if v > 0:
                    innen += 1
                elif v < 0:
                    aussen += 1
            if r != KEINE:
                v = seite(buf, W, y, r, 1, b)
                if v > 0:
                    innen += 1
                elif v < 0:
                    aussen += 1
        if aussen >= AUSSEN_MIN and aussen > innen:
            gueltig = False
    if zustand is not None:
        zustand["seiten"] = (innen, aussen)
        if gute >= 2:
            zustand["nur_kette"] = 0
        elif gueltig:
            k = zustand.get("nur_kette", 0) + 1
            zustand["nur_kette"] = k
            if k > KETTE_MAX_BILDER:
                gueltig = False
    if zustand is not None:
        zustand["arm_zeilen"] = arm
        k = zustand.get("kreuzung", 0)
        w = zustand.get("kr_warte", 0)
        if kr_hier:
            k = KREUZUNG_BILDER
            w = 0
        elif (gute_haupt >= 10 and y_gut0 >= Y_NAH and y_gut <= Y_MITTE and arm is None and
              not (offen_l or offen_r)):
            k = 0               # wieder normale Spur vom Auto bis weit nach vorne, kein Arm, keine Oeffnung
                                # (08.12.: nur Zeilen neben dem Auto reichten vorher; mitten auf der
                                # Kreuzung sahen die Ecken des Teppichs dort wie eine Spur aus)
        elif k > 0 and (gute_haupt >= 4 or w >= KREUZUNG_BILDER):
            k -= 1              # nur herunterzaehlen, wenn vor dem Auto wieder Spur zu sehen ist (08.12.:
                                # sonst lief der Modus mitten auf der 90-Grad-Kreuzung ab, und die Kette
                                # folgte der gestrichelten Startlinie daneben -> voll rechts, dann voll links).
                                # Hoechstens KREUZUNG_BILDER Bilder warten, dann trotzdem weiterzaehlen.
        elif k > 0:
            w += 1
        zustand["kr_warte"] = w
        zustand["kreuzung"] = k
        if k == 0:
            zustand["arm"] = None
    if kr:
        kreuzung = True
    # Mitten in der Kreuzung gar keine Spur (90-Grad-Kreuzung: links und rechts nur weiss): die letzten Werte
    # weiter melden, damit das Auto gerade drueberfaehrt, hoechstens KREUZUNG_BLIND Bilder lang.
    if zustand is not None:
        b = zustand.get("blind", 0)
        if gueltig:
            zustand["blind"] = 0
        elif kr and zustand.get("letzte") is not None and b < KREUZUNG_BLIND:
            gueltig = True
            werte = list(zustand["letzte"])
            zustand["blind"] = b + 1
    if not gueltig:
        werte = [0, 0, 0]
    elif zustand is not None:
        zustand["letzte"] = (werte[0], werte[1], werte[2])
    qualitaet = (100 * gute) // n if n else 0

    # Spurbreite lernen, wenn das Bild nach gerader Spur aussieht: fast alle Zeilen gut,
    # keine Luecke, Mitte unten/mitte/oben fast auf einer Linie
    if zustand is not None and gute >= 0.85 * n and halbe == 0 and not kreuzung and gute >= 10:
        mu, mm, mo = zeilen[0][1], zeilen[gute // 2][1], zeilen[-1][1]
        bu = zeilen[0][2]
        if abs(mo - mu) <= 0.3 * bu and abs(mm - (mu + mo) * 0.5) <= 0.04 * bu + 2:
            k = 0.5 if zustand["gerade"] < 5 else 0.1
            j = 0
            for i in range(n):
                if j < len(zeilen) and zeilen[j][0] == out[3 * i]:
                    b = zeilen[j][2]
                    tab[i] = b if tab[i] <= 0 else tab[i] + k * (b - tab[i])
                    j += 1
            zustand["gerade"] += 1
    return gueltig, werte, qualitaet, kreuzung, (start if start >= 0 else X_MITTE)


def ziellinie(buf, out, n):
    """Start-/Ziellinie: dunkle Querstriche innen auf der weissen Spur, nah vor dem Auto.

    In jeder Zeile des Nahbereichs werden 7 Punkte zwischen den Kanten angeschaut (Kanten aus
    der Zeile selbst oder der letzten guten Zeile darunter). Sind mind. 3 davon dunkel
    (unter 50 % der hellsten), ist die Zeile "quer". Die Linie ist schmal: nur 1..8 solche
    Zeilen, und darunter und darueber muss die Spur frei sein. Ein grosser Schatten oder eine
    Kreuzung zaehlt so nicht."""
    l0 = -1
    r0 = -1
    quer = 0
    frei_unten = False
    frei_oben = False
    for i in range(n):
        y = out[3 * i]
        if y < ZIEL_BIS:
            break
        l = out[3 * i + 1]
        r = out[3 * i + 2]
        if l != KEINE and r != KEINE and r - l >= MIN_BREITE:
            l0 = l
            r0 = r
        if l0 < 0:
            continue
        if y >= AUTO_OBEN and AUTO_R > AUTO_L:
            continue                    # eigenes Auto im Bild: dort keine Querstriche suchen
        row = y * W
        b = r0 - l0
        hell = 0
        for k in range(1, 8):
            v = buf[row + l0 + (b * k) // 8]
            if v > hell:
                hell = v
        dunkel = 0
        for k in range(1, 8):
            if buf[row + l0 + (b * k) // 8] * 100 < hell * 50:
                dunkel += 1
        if dunkel >= 3:
            if frei_oben:
                return False            # zweites dunkles Band: keine einfache Linie
            quer += 1
        elif quer == 0:
            frei_unten = True
        else:
            frei_oben = True
    return 0 < quer <= 8 and frei_unten and frei_oben


def verarbeite(buf, scanner, out, start, zustand=None):
    """Ein Bild komplett auswerten (wird auch von der Simulation am PC benutzt).
    -> (n, gueltig, werte, qualitaet, kreuzung, flags, start_naechstes_bild)"""
    n = scanner(buf, W, Y_START, Y_ENDE, SCHRITT, SCHWELLE, KONTRAST, start, out, maske_wert())
    gueltig, werte, qualitaet, kreuzung, start_neu = auswerten(out, n, zustand, buf, scanner)
    if zustand is not None and SPRUNG_MAX > 0:
        # Vergleich mit dem letzten Bild: grosse Spruenge in Schritten nachziehen
        alt = zustand.get("werte")
        if gueltig:
            if alt is not None:
                werte = [a + max(-SPRUNG_MAX, min(SPRUNG_MAX, w - a)) for w, a in zip(werte, alt)]
            zustand["werte"] = werte
        else:
            zustand["werte"] = None
    ziel = gueltig and ziellinie(buf, out, n)
    flags = (1 if gueltig else 0) | (2 if kreuzung else 0) | (4 if ziel else 0)
    return n, gueltig, werte, qualitaet, kreuzung, flags, (start_neu if gueltig else X_MITTE)


# ---------------------------------------------------------------- Kamera


# ---------------------------------------------------------------- Aufnahme auf SD-Karte
# Format nxp-fahrt/1 wie die Simulation: meta.json, bilder.u8 (Rohbilder 320 x 240 hintereinander),
# bilder.csv (pro Bild Zeit, Werte, $L und die letzte $S-Zeile vom K64). Fehler beim Schreiben
# schalten nur die Aufnahme ab, nie die Linienerkennung.


def k64_lesen(zeile):
    """'$S,seq,modus,zustand,stopp,lenkung,servo,esc,ubat[,kp_x100,kd_ms]*CS' -> (modus, zustand), sonst None.
    (kp_x100 und kd_ms schickt der K64 seit 08.12. mit; hier nicht gebraucht, sie landen in bilder.csv.)"""
    try:
        teile = zeile.split("*")[0].split(",")
        if teile[0] != "$S":
            return None
        return int(teile[2]), int(teile[3])
    except (ValueError, IndexError):
        return None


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
        self.jpg = bool(AUFNAHME_JPG)
        self.f_bild = None if self.jpg else open(self.ordner + "/bilder.u8", "wb")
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

    def bild(self, img, buf, jetzt, bild_nr, gueltig, flags, werte, qualitaet, dauer_ms, nachricht,
             k64_status):
        import time
        t_a = time.ticks_ms()
        if self.t0 is None:
            self.t0 = jetzt
            self.t_sichern = jetzt
        if self.jpg:
            teil = self.ordner + "/t%03d" % (self.n // AUFNAHME_ORDNER_BILDER)
            if self.n % AUFNAHME_ORDNER_BILDER == 0:
                import os
                os.mkdir(teil)
            img.save(teil + "/b%05d.jpg" % self.n, quality=AUFNAHME_QUALITAET)
        else:
            self.f_bild.write(buf)
        self.f_csv.write('%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,"%s","%s"\n' % (
            self.n, time.ticks_diff(jetzt, self.t0), bild_nr, 1 if gueltig else 0, flags,
            werte[0], werte[1], werte[2], qualitaet, dauer_ms, self.schreib_ms,
            nachricht.strip(), k64_status.strip()))
        self.n += 1
        self.mb += 0.025 if self.jpg else len(buf) / 1000000.0
        if time.ticks_diff(jetzt, self.t_sichern) >= 2000:
            self.sichern(jetzt)
        self.schreib_ms = time.ticks_diff(time.ticks_ms(), t_a)

    def sichern(self, jetzt):
        """Gepuffertes auf die Karte schreiben: Bei Stromausfall bleibt alles bis hierhin."""
        if self.f_bild is not None:
            self.f_bild.flush()
        self.f_csv.flush()
        self.t_sichern = jetzt


def sd_log(text):
    """Eine Zeile an kamera_log.txt auf der Karte anhaengen (Zeit seit dem Einschalten) und ausgeben."""
    import time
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
    import time
    t0 = time.ticks_ms()
    karte = sd_bereit()
    if karte is None:
        print("Aufnahme aus: keine SD-Karte (%s)" % SD)
        return None
    try:
        import omv
        fw = omv.version_string()
    except Exception:
        fw = "?"
    sd_log("=== Kamera-Start (Firmware %s), main.py laeuft aus %s, Karte %s (%d ms)" % (
        fw, os.getcwd(), karte, time.ticks_diff(time.ticks_ms(), t0)))
    meta = {"format": "nxp-fahrt/1", "quelle": "auto", "fps": 30.0,
            "bild": {"breite": W, "hoehe": H},
            "kamera_parameter": {"X_MITTE": X_MITTE, "Y_START": Y_START, "Y_ENDE": Y_ENDE,
                                 "SCHRITT": SCHRITT, "SCHWELLE": SCHWELLE, "KONTRAST": KONTRAST,
                                 "MIN_BREITE": MIN_BREITE, "HALB_MAX": HALB_MAX,
                                 "LUECKE_MIN": LUECKE_MIN, "ZIEL_BIS": ZIEL_BIS,
                                 "NEUSTART_TOL": NEUSTART_TOL, "NEUSTART_BREITE": NEUSTART_BREITE,
                                 "AUTO_OBEN": AUTO_OBEN, "AUTO_L": AUTO_L, "AUTO_R": AUTO_R,
                                 "Y_NAH": Y_NAH, "Y_MITTE": Y_MITTE, "Y_FERN": Y_FERN},
            "main_py": {"BILD_DREHEN": BILD_DREHEN},
            "aufnahme": {"art": AUFNAHME, "jedes": AUFNAHME_JEDES, "jpg": AUFNAHME_JPG,
                         "ordner_bilder": AUFNAHME_ORDNER_BILDER}}
    try:
        import omv
        meta["firmware"] = omv.version_string()
    except Exception:
        pass
    try:
        a = Aufnahme(SD, meta)
    except Exception as e:
        sd_log("Aufnahme aus, Fehler beim Anlegen: %r" % (e,))
        return None
    sd_log("Aufnahme bereit: %s (Anlegen %d ms, Art %d, jedes %d. Bild)" % (
        a.ordner, time.ticks_diff(time.ticks_ms(), t0), AUFNAHME, AUFNAHME_JEDES))
    return a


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
    led_gruen, led_rot, led_blau = leds_holen()

    # Ist die IDE verbunden? Nur dann lohnt das Zeichnen. Mit IDE haengt die SD-Karte auch am PC,
    # deshalb dann keine Aufnahme (zwei Schreiber zerstoeren sonst das Dateisystem).
    ide = None
    try:
        import omv
        ide = omv.debug_mode()
    except Exception:
        pass
    zeichnen = DEBUG_ZEICHNEN and ide is not False
    # Der Aufnahme-Ordner wird erst angelegt, wenn der K64 sich meldet (bei AUFNAHME = 2 sofort).
    # So schreibt die Kamera nichts auf die Karte, wenn sie nur zum Kopieren am PC haengt.
    aufn = None
    aufn_moeglich = bool(AUFNAHME) and (not ide or AUFNAHME_MIT_IDE)
    if AUFNAHME and not aufn_moeglich:
        print("Aufnahme aus, solange die IDE verbunden ist (ohne USB starten)")

    img = snap()
    if img.width() != W or img.height() != H:
        raise ValueError("Bildgroesse %dx%d statt %dx%d" % (img.width(), img.height(), W, H))
    scanner = baue_scanner(img.bytearray())
    out = array("H", [0] * (3 * MAX_ZEILEN))

    seq = 0
    start = X_MITTE
    zustand = neuer_zustand()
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

    while True:
        img = snap()
        buf = img.bytearray()
        t_us = time.ticks_us()
        n, gueltig, werte, qualitaet, kreuzung, flags, start = verarbeite(buf, scanner, out, start, zustand)
        dauer_ms = time.ticks_diff(time.ticks_us(), t_us) // 1000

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
                    aufn.bild(img, buf, jetzt, bild_nr, gueltig, flags, werte, qualitaet, dauer_ms,
                              letzte, k64_status)
                    d = time.ticks_diff(time.ticks_ms(), t_s)
                    aufn.summe_ms += d
                    aufn.n_log += 1
                    if d > aufn.max_ms:
                        aufn.max_ms = d
                    if d > AUFNAHME_STAU_MS:
                        aufn.sichern(jetzt)
                        sd_log("Aufnahme aus: Speichern von Bild %d dauerte %d ms (Karte zu langsam?), %d Bilder in %s" % (
                            aufn.n - 1, d, aufn.n, aufn.ordner))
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

        if zeichnen:
            for i in range(n):
                y = out[3 * i]
                l = out[3 * i + 1]
                r = out[3 * i + 2]
                if l != KEINE:
                    img.set_pixel((l, y), (255, 255, 255))
                if r != KEINE:
                    img.set_pixel((r, y), (255, 255, 255))
                if l != KEINE and r != KEINE:
                    img.set_pixel(((l + r) >> 1, y), (0, 0, 0))
            for y, v in ((Y_NAH, werte[0]), (Y_MITTE, werte[1]), (Y_FERN, werte[2])):
                img.draw_line((X_MITTE, y, X_MITTE + v * 40 // 1000, y), color=(255, 255, 255), thickness=2)
            img.draw_line((X_MITTE, Y_START, X_MITTE, Y_ENDE), color=(128, 128, 128))
            if AUTO_OBEN < H and AUTO_R > AUTO_L:
                img.draw_rectangle((AUTO_L, AUTO_OBEN, AUTO_R - AUTO_L, H - AUTO_OBEN), color=(128, 128, 128))
            arm = zustand.get("arm_zeilen")
            if arm:             # Kreuzung: Rahmen um den geraden Arm, auf den das Auto zufaehrt
                x0 = min([a[1] for a in arm])
                x1 = max([a[2] for a in arm])
                img.draw_rectangle((x0, arm[-1][0], x1 - x0, arm[0][0] - arm[-1][0] + 1), color=(255, 255, 255))

        # Status vom K64 mitlesen (Anzeige, Aufnahme und wann aufgenommen wird)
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

        jetzt = time.ticks_ms()
        if time.ticks_diff(jetzt, t_info) >= 1000:
            fps = bilder * 1000 / time.ticks_diff(jetzt, t_info)
            t_info = jetzt
            bilder = 0
            sei = zustand.get("seiten") or (0, 0)
            print("%4.1f Bilder/s | %s | innen/aussen %d/%d | K64: %s%s" % (
                fps, letzte.strip(), sei[0], sei[1], k64_status or "-",
                " | AUFNAHME %d" % aufn.n if aufn_aktiv else ""))


if __name__ == "__main__":
    run()
