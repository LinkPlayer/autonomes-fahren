"""Einstellwerte des Kamera-Programms 3.0 an einer Stelle (auch die Werte, die die Kamera dem K64 schickt).

Oben die Werte, die man am ehesten aendert: Profil fuer den K64 und Aufnahme. Darunter die Auswertung.
"""

# --- Werte fuer den K64 (Profil) --------------------------------------------------------------------------------------
# Die Kamera schickt die Werte des gewaehlten Profils an den K64 ($P, Kamera/Schnittstelle_Kamera_K64.md), sobald er
# sich meldet. Er uebernimmt sie nur im Stand und nur innerhalb seiner Grenzen (car_config.h); Gas-Maximum,
# Servo-Grenzen und Not-Stopp kann die Kamera nicht aendern. Der Name des Profils steht in jeder Aufnahme.
#   KP    Kp x 100                    KD    Kd in ms                  GL    Lenk-Glaettung in ms (0 = aus)
#   GAS   Gas auf der Geraden, us ueber 1000 (Motor aus)              GASK  Gas in der engsten Kurve
#   KRV   Kruemmung (1/km = 1000 / Radius in m), ab der GASK gilt (dazwischen linear)
#   WN, WM, WF   Gewichte nah / mitte / fern x 100
#   P1, P2  was Poti 1 / 2 mit DIP4 an verstellt: 0 nichts, 1 KP, 2 KD, 3 GL, 4 GAS, 5 GASK (Mitte = Wert hier)
#   MESS  Dauer der MESSFAHRT in ms (DIP2 + DIP3)
#   GAS ueber 150 geht erst mit der K64-Firmware 3.2 (bis 250). Mit aelterer Firmware faehrt das Auto dann nicht los.
#   PP    Pure Pursuit (K64-Firmware ab 3.1): Zielpunkt so viele mm vor dem Drehpunkt des Autos, 150 ... 600.
#         0 = PD-Regler (KP, KD, WN, WM, WF). Mit PP > 0 gelten diese fuenf Werte nicht.
#   DREH, VOR   nur fuer Pure Pursuit: Drehpunkt (mm vor der Hinterachse), Zeit vom Bild, bis das Auto dreht (ms).
#         Groesseres VOR = frueher einlenken, aber mit 200 pendelt das Auto zwischen den Schleifen (beta.7, 23.12.)
#   TEMPO nur fuer Pure Pursuit: Tempo bei GAS in mm/s. Nicht angegeben: aus TEMPO_TABELLE (unten)
# Nur fuer die Kamera (gehen nicht an den K64):
#   INNEN_L, INNEN_R   in Links- / Rechtskurven so viele mm neben der Spurmitte fahren, zur Innenseite (0 = Mitte)
#   INNEN_JE_M   hoechstens so viele mm je Meter Fahrt zur Seite wandern (damit die Lenkung nicht zuckt)
#   SEITE  nach einer Kurve so viele mm auf der Innenseite bleiben, statt gleich zur Mitte zu lenken (0 = gleich). Auf der Acht
#         ist das die Aussenseite der naechsten Schleife. NUR FUER DIE ACHT: dreht die naechste Kurve in dieselbe Richtung,
#         faehrt das Auto sie von innen an
#   HALT  so viele Meter nach dem Start von selbst anhalten (nur Testfahrten, 1 Runde zu Hause = 6 m), 0 = aus.
#         IM RENNEN MUSS DAS 0 SEIN (oder fehlen).
PROFIL = "gas_210_beide"     # Testreihe 3.0.0-beta.8: gas_210_beide, dann gas_210_aussen, dann gas_250_aussen
# Lenkmitte (K64-Firmware ab 3.2, Wert LV): Um so viele us hat sich die Lenkung verschoben, seit die Lenkkurve gemessen
# wurde (22.12.: geradeaus bei ca. 1400 us). -40 = Spurstangen verstellt: links 1 Umdrehung kuerzer, rechts 1 laenger,
# geradeaus jetzt bei ca. 1360 us, links mehr Einschlag. 0 = Spurstangen wie bis 22.12. Erlaubt -80 ... 80.
LENK_VERSATZ_US = -40
PP_STANDARD = {"PP": 0, "DREH": 100, "VOR": 160}     # gilt, wenn das Profil nichts anderes sagt
KAMERA_STANDARD = {"INNEN_L": 0, "INNEN_R": 0, "INNEN_JE_M": 200, "SEITE": 0, "HALT": 0}
GAS_LANGSAM = 62      # kleinstes Gas (us ueber 1000), so langsam rollt das Auto kurz vor dem Halt
HALT_LANGSAM_M = 1.0  # HALT: so viele Meter vorher auf GAS_LANGSAM
PROFILE = {
    # wie zuletzt mit 1.0 gefahren (08.-18.12.): Kp 1,3 (am ruhigsten), Gas 1070 us, kein Kurventempo
    "wie_1_0": {"KP": 130, "KD": 80, "GL": 0, "GAS": 70, "GASK": 70, "KRV": 2000,
                "WN": 50, "WM": 35, "WF": 15, "P1": 1, "P2": 2, "MESS": 3000},
    # etwas schneller auf Geraden, in engen Kurven (Radius 0,5 m und enger) wieder 1070 us; Poti 1 = Gas
    "schneller": {"KP": 130, "KD": 80, "GL": 0, "GAS": 90, "GASK": 70, "KRV": 2000,
                  "WN": 50, "WM": 35, "WF": 15, "P1": 4, "P2": 1, "MESS": 3000},
    # Testreihe 3.0.0-alpha.6: wie "wie_1_0", nur die Werte im Namen sind anders
    "kp_160": {"KP": 160, "KD": 80, "GL": 0, "GAS": 70, "GASK": 70, "KRV": 2000,
               "WN": 50, "WM": 35, "WF": 15, "P1": 1, "P2": 2, "MESS": 3000},
    "kp_160_gl_100": {"KP": 160, "KD": 80, "GL": 100, "GAS": 70, "GASK": 70, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 1, "P2": 2, "MESS": 3000},
    "gl_100": {"KP": 130, "KD": 80, "GL": 100, "GAS": 70, "GASK": 70, "KRV": 2000,
               "WN": 50, "WM": 35, "WF": 15, "P1": 1, "P2": 2, "MESS": 3000},
    # Pure Pursuit (3.0.0-beta.1): gleiches Gas wie bisher, danach etwas schneller
    "pp_250": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 70, "GASK": 70, "KRV": 2000,
               "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000},
    "pp_250_gas_80": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 80, "GASK": 80, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000},
    # schneller (3.0.0-beta.2): jede Stufe erst, wenn die davor sauber lief. Mehr als 150 laesst der K64 nicht zu
    "pp_250_gas_100": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 100, "GASK": 100, "KRV": 2000,
                       "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000},
    "pp_250_gas_120": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 120, "GASK": 120, "KRV": 2000,
                       "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000},
    "pp_250_gas_140": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 140, "GASK": 140, "KRV": 2000,
                       "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000},
    # 3.0.0-beta.3: haelt nach ca. 5 Runden (31 m) von selbst an. "innen": Rechtskurven 8 cm neben der Mitte innen. Links
    # nicht: dort steht die Lenkung schon am Anschlag, innen hinein triebe es das Auto nur weiter nach aussen
    "gas_140_mitte": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 140, "GASK": 140, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31},
    "gas_140_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 140, "GASK": 140, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    "gas_150_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 150, "GASK": 150, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    # 3.0.0-beta.4, nur mit K64-Firmware 3.2 (Gas ueber 150): jede Stufe erst, wenn die davor sauber lief
    "gas_170_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 170, "GASK": 170, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    "gas_190_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 190, "GASK": 190, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    # 3.0.0-beta.5: gas_190_innen fuhr am 23.12. sauber mit 4,8 s pro Runde, gas_210_innen mit 4,5 s. Mit gas_230_innen rutschte
    # Otto in der linken Schleife hinaus: Mehr als ca. 4 m/s^2 quer halten die Reifen nicht. Schneller war er damit auch nicht
    "gas_210_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 210, "GASK": 210, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    "gas_230_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 230, "GASK": 230, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    # 3.0.0-beta.6: viel Gas auf den Geraden, in den Schleifen nur so viel, wie die Reifen halten (GASK). Mehr als 250 laesst
    # der K64 nicht zu
    "gas_250_kurve_190": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 250, "GASK": 190, "KRV": 2000,
                          "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    "gas_250_kurve_200": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 250, "GASK": 200, "KRV": 2000,
                          "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    # 3.0.0-beta.7, "frueh": frueher einlenken (VOR 200 statt 160). NICHT MEHR BENUTZEN: Damit pendelte das Auto am 23.12. zwischen
    # den Schleifen und war nicht schneller (4,6 bis 4,8 s statt 4,57 s mit gas_210_innen)
    "gas_210_frueh": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 210, "GASK": 210, "KRV": 2000, "VOR": 200,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31, "INNEN_R": 80},
    "gas_210_frueh_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 210, "GASK": 210, "KRV": 2000, "VOR": 200,
                            "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31,
                            "INNEN_L": 80, "INNEN_R": 80},
    "gas_250_frueh_innen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 250, "GASK": 200, "KRV": 2000, "VOR": 200,
                            "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31,
                            "INNEN_L": 80, "INNEN_R": 80},
    # 3.0.0-beta.8, wieder VOR 160. "beide": Links- und Rechtskurven 8 cm innen. "aussen" (Dylans Idee): nach der Schleife auf
    # der Seite bleiben und so die naechste von aussen anfahren. Nur fuer die Acht: dort dreht sie immer andersherum
    "gas_210_beide": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 210, "GASK": 210, "KRV": 2000,
                      "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31,
                      "INNEN_L": 80, "INNEN_R": 80},
    "gas_210_aussen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 210, "GASK": 210, "KRV": 2000,
                       "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31,
                       "INNEN_L": 80, "INNEN_R": 80, "INNEN_JE_M": 250, "SEITE": 1200},
    "gas_250_aussen": {"PP": 250, "KP": 160, "KD": 80, "GL": 0, "GAS": 250, "GASK": 200, "KRV": 2000,
                       "WN": 50, "WM": 35, "WF": 15, "P1": 0, "P2": 0, "MESS": 3000, "HALT": 31,
                       "INNEN_L": 80, "INNEN_R": 80, "INNEN_JE_M": 250, "SEITE": 1200},
}

# --- Kamera, Verbindung, Anzeige --------------------------------------------------------------------------------------
BAUD = 115200
BILD_DREHEN = False   # True, wenn die Kamera auf dem Kopf montiert ist (dreht um 180 Grad)
ZEICHNEN = True       # mit IDE: Kanten, Mittelpunkte, Weg und Zielpunkte ins Bild malen (kostet nur mit USB Zeit)
ZEIT_AUSGEBEN = 50    # alle so viele Bilder: Rechenzeit im Terminal (0 = nie)
STATUS_ALT_MS = 500   # aelterer $S-Status: Gas und Lenkung unbekannt (fuer die Bewegung im Gedaechtnis)

# --- Aufnahme auf die SD-Karte (wie 1.0, Format nxp-fahrt/1) ---------------------------------------------------------
# 0 = aus, 1 = in FAHREN und LENKTEST (und 2 s danach), 2 = immer, 3 = solange die Kamera die Spur sieht,
# 4 = nur waehrend der Fahrt: FAHREN oder MESSFAHRT ab dem Countdown bis 2 s nach dem Halt.
# Nur mit frisch formatierter oder neuer Karte: eine langsame Karte haelt die Kamera auf (03.12.).
AUFNAHME = 4
AUFNAHME_JEDES = 2            # jedes n-te Bild speichern
AUFNAHME_ORDNER_BILDER = 250  # so viele Bilder (JPG) je Unterordner (t000, t001 ...)
AUFNAHME_ORDNER_VORAB = 8     # so viele Unterordner im Stand vorab anlegen (reicht fuer ca. 100 s Fahrt)
AUFNAHME_QUALITAET = 90       # JPG-Qualitaet
AUFNAHME_MIT_IDE = False      # mit USB/IDE nicht aufnehmen: dann haengt die Karte auch am PC
AUFNAHME_MAX_MB = 3000
AUFNAHME_NACHLAUF_MS = 2000
AUFNAHME_START_MS = 2000
AUFNAHME_STAU_MS = 120        # Speichern dauert laenger: Stau (der K64 haelt nach 150 ms ohne Nachricht an) ...
AUFNAHME_STAU_ANZAHL = 2      # ... beim so vielten Stau Aufnahme aus (ein einzelner Ausreisser zaehlt nur ins Log) ...
AUFNAHME_STAU_HART_MS = 140   # ... oder sofort, wenn ein Speichern so lange dauert (dann hat der K64 sicher angehalten)
AUFNAHME_LOG = True           # kamera_log.txt auf der Karte

# --- Viper (Maschinencode) -----------------------------------------------------------------------------------------
# Haengt eine Viper-Schleife auf der Kamera, kann die IDE sie nicht anhalten. Dann hier abschalten.
VIPER = True          # False: alles in Python (gleiches Ergebnis, viel langsamer)
VIPER_AUS = ()        # einzelne Viper-Funktionen abschalten, z. B. ("sobel",)
MELDEN = True         # beim Start ins Terminal schreiben, welcher Weg gewaehlt wurde
ULAB = True           # Kreisbogen mit ulab rechnen (auf der Kamera dabei, viel weniger Speicher), False: in Python

# --- Kantenbild (Sobel) --------------------------------------------------------------------------------------------
# Kante, wenn |gx| + |gy| >= SOBEL_SCHWELLE (0 ... 2040). Ein Helligkeitssprung von d Graustufen quer zur Zeile gibt
# g = 4 d, Schwelle 200 heisst also: Sprung ab 50 Graustufen.
SOBEL_SCHWELLE = 200
# Weg fuers Kantenbild: None = automatisch (sobel.mpy, wenn es da ist und die Probe besteht, sonst Viper).
# Zum Vergleichen fest einstellbar: "sobel.mpy", "viper", "python" (am PC auch "numpy").
SOBEL_WEG = None

# --- Suchzeilen und Kanten ------------------------------------------------------------------------------------------
Y_UNTEN = 230         # unterste Suchzeile (Bildzeile, direkt vor dem Auto)
Y_OBEN = 36           # oberste Suchzeile (weit voraus, wie 1.0)
ZEILEN_ANZAHL = 30    # so viele Suchzeilen, gleichmaessig verteilt (Doku/Notizen.md: einstellbar, Pruefstand entscheidet)
X_AUTO = 148          # Bildspalte der Fahrzeugmitte unten im Bild (von 1.0: Mitte von Stossstange und Vorderraedern)
AUTO_OBEN = 165       # ab dieser Bildzeile ist unten das eigene Auto im Bild ...
AUTO_L, AUTO_R = 95, 212   # ... zwischen diesen Spalten (dort nicht suchen, wie 1.0)
# Umriss des eigenen Autos (gemessen 23.12. an 1297 Bildern, mit eingeschlagenen Raedern, ein paar Pixel Rand dazu): ab
# Bildzeile ... von Spalte ... bis Spalte. Faehrt das Auto auf der Randlinie, liegt sie dort unter dem Auto.
AUTO_UMRISS = ((168, 116, 178), (184, 102, 191), (214, 114, 197))
KANTE_HELLER = 40     # Spurseite muss heller sein als die Linienseite (Summe von je 2 Pixeln, also im Mittel 20 Graustufen)
JENSEITS_PIXEL = 40   # Hinter der Linie (so viele Pixel weit) darf es hoechstens so viel heller sein als auf der Spurseite ...
JENSEITS_HELLER = 60  # ... (Summe von je 2 Pixeln, also im Mittel 30 Graustufen). Sonst liegt die Spur hinter der Linie
                      # und "Spurseite" ist der Boden daneben (23.12., rausgefahren mit Gas 230). JENSEITS_PIXEL = 0: aus
HELL_BILDER = 10      # Ist der Boden heller als die Spur (weisser Hallenboden), geht das so nicht. Sieht die Kamera im Stand so
                      # viele Bilder hintereinander beide Linien nur ohne die Regel, schaltet sie die Regel selbst ab
FENSTER_MM = 70       # mit Gedaechtnis: so weit (quer, mm) links und rechts der Vorhersage suchen ...
FENSTER_WACHS = 0.25  # ... und je mm Fahrt ohne Sicht so viel mm weiter (die Vorhersage wird ungenauer)

# --- Einbau der Kamera -------------------------------------------------------------------------------------------------
# Geradeaus faehrt das Auto so viel Grad rechts neben der Kamera-Achse (die Kamera schaut etwas nach links). Gemessen
# 22.12. an drei Fahrten auf der Acht (PC/Pruefstand/streckenplan.py). Kamera verdreht oder neu montiert: neu messen.
KAMERA_SCHRAEG_GRAD = 4.5     # 0 = wie bis alpha.7

# --- Mittelpunkte und Bogen -----------------------------------------------------------------------------------------
HALB_MM = 255.0       # halbe Spurbreite: Innenkante der Linie bis Spurmitte (51 cm zwischen den Innenkanten)
SPRUNG_MM = 60.0      # Kette einer Randlinie: Nachbarpunkt hoechstens (SPRUNG_MM + SPRUNG_JE_M * y) je Zeile weiter
SPRUNG_JE_M = 150.0
MIN_PUNKTE = 5        # weniger Mittelpunkte: ungueltig
AUSREISSER_MM = 40.0  # Mittelpunkte weiter weg vom Bogen fliegen raus
NAH_GEWICHT_M = 0.8   # Gewicht eines Mittelpunkts: 1 / (1 + (y / NAH_GEWICHT_M)^2), nahe Punkte zaehlen mehr
INNEN_KR = 1.5        # Kurven innen fahren (INNEN_L, INNEN_R im Profil): voll ab dieser Kruemmung (1/m), davor anteilig
KURVE_KR = 1.0        # SEITE im Profil: ab dieser Kruemmung (1/m, Radius 1 m) ist es eine Kurve
WEITER_HINTER_KNICK = True    # Kreuzung: Kanten ab der Ecke mitnehmen, die mit dem Stueck davor auf einer Geraden liegen ...
WEITER_TOLERANZ_MM = 40.0     # ... hoechstens so weit (quer, mm) neben der Geraden, plus WEITER_TOLERANZ_JE_M je m weiter
WEITER_TOLERANZ_JE_M = 60.0   # (20.12.: 30 und 60 gleich gut, 100 nimmt zu viel Falsches mit)
WEITER_AB_MM = 350.0          # ... und erst so weit hinter der Ecke (Kreuzung 55 cm). Direkt dahinter liegt der Anfang des
                              # Seitenarms: Der bog den Weg zur Seite (Fahrten 22.12.). 0 = wie bis alpha.6
LUECKE_ZEILEN = 6     # Randlinie mit Luecke von so vielen Suchzeilen (mitten in der Kreuzung): kurzes nahes Stueck
                      # davor zaehlt nur, wenn es auf der Geraden des fernen liegt (WEITER_TOLERANZ_MM), 0 = aus
FERN_LUECKE_ZEILEN = 3   # Stuecke einer Randlinie hinter so einer Luecke (Suchzeilen ohne Kante) zaehlen nur mit mindestens ...
FERN_MIN_PUNKTE = 3   # ... so vielen Kanten. Ein einzelner ferner Punkt (Rand der Querspur, Boden daneben) biegt sonst den
                      # ganzen Weg (22.12. und 23.12.; bis beta.5: Luecke 6, 2 Kanten). 0 = aus
# Kreuzung an der Luecke erkennen (Dylan 20.12.): beide Randlinien haben eine Luecke (mindestens LUECKE_ZEILEN
# Suchzeilen) wie eine Kreuzung, links und rechts im gleichen Abstand. Dann geht jede Randlinie als Gerade durch die
# Kanten kurz vor und kurz hinter der Luecke. Mitten in der Kreuzung (nah keine Kante) zaehlt hinten nur das
# gerade Stueck. Gemessen 20.12. (Lenktests): Luecke an der Kreuzung in 95-100 % der Bilder, im Median 59-60 cm lang.
KREUZUNG_LUECKE = True        # False: wie 3.0.0-alpha.3 (nur Knick)
KREUZUNG_MIN_MM = 400.0       # Luecke einer Randlinie (Kante davor bis Kante dahinter) mindestens ...
KREUZUNG_MAX_MM = 900.0       # ... hoechstens so lang (Kreuzung 55 cm)
KREUZUNG_VERSATZ_MM = 150.0   # Luecke beginnt links und rechts hoechstens so weit auseinander
KREUZUNG_VOR_MM = 200.0       # Gerade durch die Kanten so weit vor der Luecke ...
KREUZUNG_NACH_MM = 250.0      # ... und so weit dahinter (danach kommt oft gleich die naechste Kurve; 350 kippte die Gerade)
KREUZUNG_TOL_MM = 25.0        # Kanten weiter neben der Geraden zaehlen nicht (Ecke, Raender der Querspur, Kurve)
KREUZUNG_GERADE_MM = 450.0    # beginnt die Luecke naeher (oder Auto mitten drin): Weg als Gerade statt Kreisbogen
KREUZUNG_ZUG = 1000.0         # ... so stark zieht der Bogen dann zur Geraden (gross = Gerade)
KREUZUNG_HALTEN_MS = 1000.0   # so lange nach dem letzten Bild mit Luecke gilt die Kreuzung noch (mitten drin) ...
NAH_FEHLT_MM = 400.0          # ... und eine Randlinie, deren erste Kante weiter weg ist, gilt als "mitten in der Kreuzung"
GERADE_ZUG = 0.0      # Zug zur Geraden, wenn die Mittelpunkte nur kurz reichen, 0 = aus. 20.12.: 0,05 macht in den
GERADE_ZUG_SPANNE_M = 0.4   # Aufnahmen weniger Spruenge, biegt aber enge Kurven der Simulation gerade (voll bei 0 m Spanne)
ZIEL_MM = (260.0, 390.0, 600.0)   # Zielpunkte nah / mitte / fern: Abstand von der Hinterachse
R_MIN_M = 0.30        # engere Kurve (Radius der Spurmitte) ist nicht moeglich: ungueltig (offiziell ca. 0,47 m)
KNICK_GRAD = 30.0     # Knick in einer Randlinie (Kreuzung): Richtung aendert sich um mehr als so viel ...
KNICK_JE_M = 12.0     # ... und schneller als so viel pro Meter (1/m). Engste offizielle Linie: ca. 5 pro Meter.
KNICK_PRUEFEN_MM = 250.0  # Knick nur, wenn die Linie auch einen Punkt weiter (hoechstens so weit weg) abbiegt. Sonst ist es ein
                      # einzelner falscher Punkt oder ein Absatz (Fuge zwischen zwei Teilen): Punkt weg, Linie weiter (23.12.)
KNICK_FENSTER = 5     # Fenstersuche: vor dem Knick hoechstens 3 Punkte, dahinter noch mindestens so viele: keine Ecke, sondern
                      # eine Stoerung direkt vor dem Auto (hinter echten Ecken am 22. und 23.12.: hoechstens 3)
KNICK_MIN_VOR = 1     # Knick erst, wenn so viele Punkte der Randlinie davor liegen (22.12.: 2 machte mehr ungueltig)
KNICK_HALTEN = 0.7    # Hysterese gegen Flackern: war im letzten Bild auf derselben Seite hoechstens KNICK_HALTEN_MM
KNICK_HALTEN_MM = 150.0   # daneben ein Knick, reicht so viel mal KNICK_GRAD und KNICK_JE_M (1 = aus, wie bis alpha.4)
SPRUNG_ZIEL_MM = 100.0       # Fenstersuche: Der mittlere Zielpunkt darf hoechstens so weit neben dem aus dem Gedaechtnis
                             # liegen (gemessen beim Fahren: hoechstens 84), sonst neu suchen (23.12.)
START_PRUEFEN = True         # Fenstersuche leer, Startsuche weicht stark vom Gedaechtnis ab: erst glauben, wenn ...
START_ABWEICHUNG_MM = 120.0  # ... der nahe Zielpunkt mehr als so weit daneben liegt ...
START_ABWEICHUNG_MITTE_MM = 150.0   # ... oder der mittlere mehr als so weit (23.12.) ...
START_BESTAETIGEN = 3        # ... so viele Bilder hintereinander (bis dahin Gedaechtnis)

# --- Gedaechtnis, Bewegung, Not-Halt --------------------------------------------------------------------------------
# Bewegung des Autos zwischen zwei Bildern (fuer das Gedaechtnis).
# TEMPO_TABELLE: gemessen 22.12. auf der Acht (PC/Pruefstand/streckenplan.py), im Mittel ueber eine Runde: 1070 us =
# 0,52 m/s (31 Runden), 1080 us = 0,585, 1100 us = 0,725, 1120 us = 0,87, 1140 us = 1,015 m/s (je 9 bis 27 Runden).
# 23.12.: 1150 us = 1,06 (am 22.12. 1,10), 1170 us = 1,16, 1190 us = 1,26 m/s (je 9 Runden). Das Gas wirkt je nach Ladung des
# Akkus ein paar Prozent staerker oder schwaecher, deshalb stehen hier Werte dazwischen. 23.12. abends: 1210 us = 1,40 m/s
# (9 Runden), 1230 us = 1,47 m/s (2 Runden). 1063 us aus den Aufnahmen vom 18.12., ungenau. Ueber 1230 us rechnet das
# Programm geradlinig weiter.
# LENK_TABELLE und SERVO_VERZUG_MS (19.12.) hat die Messung vom 22.12. bestaetigt, nur voll links lenkt das Auto etwas
# schwaecher (1740 us: ca. -2,28 statt -2,50). Fuer das Gedaechtnis macht das keinen Unterschied, deshalb bleibt es so.
# Nach Umbauten an Lenkung oder Antrieb neu messen.
TEMPO_TABELLE = ((1000, 0.0), (1035, 0.0), (1063, 450.0), (1070, 520.0), (1080, 585.0), (1100, 725.0), (1120, 870.0),
                 (1140, 1015.0), (1150, 1075.0), (1170, 1175.0), (1190, 1270.0),
                 (1210, 1390.0), (1230, 1480.0))                                   # Gas-Puls (us) -> Tempo (mm/s)
# Beide gelten fuer die Spurstangen wie bis 22.12.; danach verschiebt LENK_VERSATZ_US (oben) die LENK_TABELLE.
LENK_TABELLE = ((980, 3.21), (1111, 1.78), (1201, 1.03), (1269, 0.56), (1320, 0.17), (1355, 0.05), (1440, 0.0),
                (1505, -0.59), (1596, -1.41), (1740, -2.50))           # Servo-Puls (us) -> Kruemmung (1/m, + rechts)
HAFT_QUER = 4.2       # mehr Querbeschleunigung (m/s^2, gerechnet mit dem Tempo aus der TEMPO_TABELLE) halten die Reifen
                      # nicht: Mit Gas 210 und 230 wird die Kurve trotz vollem Einschlag weiter (gemessen 23.12., links 4,2
                      # bis 4,4, rechts 4,2). Ohne diese Grenze dreht sich der gemerkte Weg zu schnell. Reifen neu: neu messen
SERVO_VERZUG_MS = 80  # die Drehung folgt dem Servo-Wert im $S-Status ca. so viel spaeter
GEDAECHTNIS_MS = 1000 # Gedaechtnis gilt hoechstens so lange ohne passende Kanten (auch im Stand)
NOTHALT_MM = 450.0    # so weit ohne passende Kanten (nur Gedaechtnis) -> ungueltig, der K64 haelt nach 300 ms
VORHERSAGE_MM = 1600.0    # so weit voraus merken (dahinter gerade weiter, wenn nichts gesehen)
