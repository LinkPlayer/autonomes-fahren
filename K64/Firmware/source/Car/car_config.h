/*
 * car_config.h - ALLE Einstellwerte des Autos an einer Stelle.
 *
 * Pulsbreiten fuer Servo und Fahrtregler sind in Mikrosekunden (us).
 * Wie man die Werte am Auto ermittelt: ANLEITUNG_K64.md, Abschnitt 6.
 * Nach jeder Aenderung: neu bauen und flashen.
 */
#ifndef CAR_CONFIG_H
#define CAR_CONFIG_H

/* ================================================================== */
/* Lenkservo an J7 (FTM2 Kanal 0, Pin PTB18)                          */
/* ================================================================== */
/* Kalibriert am 03.12. (Dylan, SERVO-KAL): mechanische Anschlaege bei 1780 us (links) und
   930 us (rechts). Bei diesem Auto lenken GROESSERE Werte nach LINKS.
   - Grenzen 40 bzw. 50 us vor dem Anschlag, dort brummt der Servo nicht mehr.
   - Mitte = Mitte zwischen den Anschlaegen: (1780 + 930) / 2 = 1355 (Augenmass: ca. 1350).
     Das Lenkspiel (ca. 3-4 Grad) stoert dabei nicht, weil der Servo es an beiden Anschlaegen
     gleich weit zur Seite drueckt.
   - Ca. 12 us pro Grad am Rad (Annahme: Anschlag = 35 Grad) -> Grenzen ca. 31 Grad.
     (Die +-190 us aus dem ersten Teamtest waeren nur ca. 15 Grad gewesen.)
   Richtung von hinten mit dem Schwenk-Test (DIP4) pruefen: zuerst muss LINKS kommen. */
#define SERVO_CENTER_US      1355  /* Raeder gerade                                       */
#define SERVO_LEFT_US        1740  /* voll links, knapp VOR dem mechanischen Anschlag     */
#define SERVO_RIGHT_US        980  /* voll rechts, knapp VOR dem mechanischen Anschlag    */
/* Ob "links" kleinere oder groessere Werte braucht, haengt vom Einbau ab.
   LEFT darf also auch groesser als RIGHT sein (so wie hier). */
#define SERVO_ABS_MIN_US      800  /* absolute Grenzen, auch im Kalibriermodus */
#define SERVO_ABS_MAX_US     2200
#define SERVO_KAL_STEP_US      10  /* Schrittweite der Taster im Modus SERVO-KAL */

/* ================================================================== */
/* Fahrtregler (ESC) an J8 (FTM2 Kanal 1, Pin PTB19)                   */
/* Der PULSAR B-30 ist ein FLUGREGLER (Anleitung Pulsar B, 03.12.):     */
/*  - Minimum (1000 us) = Motor aus. Nur wenn er das beim Einschalten   */
/*    sieht, wird er scharf (Zellen-Pieptoene, dann "Beep--Beep").      */
/*    Sieht er mehr, piept er immer weiter ("Gas nicht auf 0") und      */
/*    bleibt aus. So war es am 03.12. mit 1500 us.                       */
/*  - Laengere Pulse = mehr Gas, nur vorwaerts. Kein Rueckwaerts, keine */
/*    Bremse: Beim Stopp rollt das Auto aus.                             */
/*  - Wird er einmal auf einen anderen Gasweg kalibriert, hier anpassen.*/
/* ACHTUNG: rote Ader des ESC-Steckers NICHT auf J8 Pin 2 stecken.    */
/* ================================================================== */
#define ESC_NEUTRAL_US       1000  /* Motor aus (Gas-Minimum). Muss der Regler beim Einschalten sehen. */
#define ESC_FWD_SIGN          (+1) /* +1 lassen: beim Flugregler sind kuerzere Pulse nur "aus".
                                      Dreht der Motor falsch herum: zwei Motorkabel tauschen. */
#define ESC_FWD_START_US       60  /* Abstand zu NEUTRAL, ab dem das Auto faehrt (Teamtest: 60-70) */
#define ESC_FWD_MAX_US        250  /* hoechster Abstand zu NEUTRAL = Vollgas fuer uns, mehr kann auch die Kamera nicht
                                      verlangen. Bis 3.1: 150 (ca. 1,1 m/s). 250 waeren ca. 1,8 m/s (hochgerechnet aus
                                      den Fahrten vom 22.12. bis 150). (max. 500) */
#define POTI_GAS_MAX_US       150  /* so viel Gas hoechstens mit einem Poti: MESSFAHRT (Poti 1 ganz rechts) und FAHREN mit
                                      DIP4 an (dort auch mehr, wenn die Kamera selbst schon mehr verlangt) */
#define ESC_ARM_MS           3000  /* nach dem Einschalten so lange nur NEUTRAL senden */
#define ESC_RAMP_US_PER_S     150  /* Gas steigt hoechstens um so viele us pro Sekunde (bis 3.1: 72). Weniger Gas gilt sofort. */

/* PWM-Frequenz fuer Servo UND Fahrtregler (beide haengen an FTM2), 40..400 Hz */
#define PWM_FREQ_HZ            50

/* ================================================================== */
/* Kamera-Verbindung: UART4 an Stecker J12 (Pin 1 GND, 4 RX, 5 TX)    */
/* ================================================================== */
#define CAM_BAUD           115200
#define CAM_TIMEOUT_MS        150  /* laenger keine gueltige Nachricht -> Not-Stopp      */
#define CAM_LINE_LOST_MS      300  /* so lange darf die Kamera "keine Linie" melden      */

/* ================================================================== */
/* Lenkregler (PD)                                                     */
/* Fehler e: -1..+1 (+ = Streckenmitte liegt rechts vom Auto)          */
/* Lenkung u: -1..+1 (+ = rechts), u = Kp*e + Kd*de/dt                 */
/* ================================================================== */
#define CTRL_KP              2.0f  /* Simulation 2026-11-30: 1.2 zu schwach fuer enge Kurven (R 0,6 m) */
#define CTRL_KD              0.08f /* Sekunden */
#define CTRL_D_FILTER_HZ     8.0f  /* Glaettung des D-Anteils */
/* Gewichte der drei Vorausschau-Punkte der Kamera (nah / mittel / fern), Summe = 1.
   04.12.: vorher 0.2/0.5/0.3. Damit schnitt das Auto auf der echten Strecke die engen
   Kurven (Mitte R 47 cm, innen 20 cm) und fuhr innen ueber die Linie. Simulation
   (Regressionstest, alle Strecken bis 1,1 m/s): mit 0.5/0.35/0.15 mittlere Abweichung
   -20..-45 %, groesste Abweichung auf der Regelwerk-Strecke 126 -> 78 mm. Mehr "fern"
   erst wieder, wenn das Auto schneller faehrt und pendelt. */
#define CTRL_W_NEAR          0.5f
#define CTRL_W_MID           0.35f
#define CTRL_W_FAR           0.15f
/* Kamera schickt Versatz in Promille der halben Spurbreite -> 0.001 macht daraus -1..1 */
#define CTRL_ERR_SCALE       0.001f
/* Poti 2 in FAHREN und LENKTEST (Mitte = Faktor 1.0, Linksanschlag 0.5, Rechtsanschlag 2.0):
   DIP4 aus: Poti 2 verstellt Kp. Kd bleibt auf dem zuletzt mit DIP4 an eingestellten Wert.
   DIP4 an:  Poti 2 verstellt Kd (oder die Lenk-Glaettung, siehe CTRL_POT2_DIP4). Kp bleibt auf
             dem zuletzt mit DIP4 aus eingestellten Wert.
   Nach dem Einschalten gelten CTRL_KP und CTRL_KD, bis Poti 2 sie in der jeweiligen DIP4-Stellung
   verstellt. Achtung: Nach dem Umlegen von DIP4 gilt sofort die Poti-2-Stellung fuer den anderen
   Wert. 0 = Poti 2 ignorieren. */
#define CTRL_TUNE_WITH_POT2     1
/* Was Poti 2 mit DIP4 an verstellt: 1 = Kd, 2 = Lenk-Glaettung (Linksanschlag aus, Rechtsanschlag
   LENK_GLAETT_MAX_S) */
#define CTRL_POT2_DIP4          1

/* Potis und DIP4 seit 3.0 (19.12., Dylan): Was Poti 1 und Poti 2 in FAHREN und LENKTEST verstellen,
   steht in den Kamera-Werten (P1, P2, siehe unten) bzw. in POTI1_STANDARD / POTI2_STANDARD.
   DIP4 an = Potis verstellen, DIP4 aus = Potis ohne Wirkung (es gelten genau die Werte).
   Mitte = Wert (aus der Kamera bzw. hier), Kp und Gas: Linksanschlag 0.5 x, Rechtsanschlag 2 x;
   Kd und Glaettung: Linksanschlag 0, Rechtsanschlag 2 x.
     1 = so (3.0)
     0 = alte Belegung fuer die Simulation: Poti 1 = Geschwindigkeit, Poti 2 = Kp bzw. mit DIP4 an Kd
         (CTRL_TUNE_WITH_POT2, CTRL_POT2_DIP4). Die Simulation stellt das immer auf 0 (dort ist Poti 1
         das Gas der Gas-Stufen). */
#define POTI_LENKUNG            1
/* Geschwindigkeit in FAHREN ohne Kamera-Werte (GAS): Abstand zu ESC_NEUTRAL_US in us, groesser als
   ESC_FWD_START_US und hoechstens ESC_FWD_MAX_US. 70 = 1070 us, so schnell fuhr das Auto seit dem 08.12.
   bei fast allen Fahrten: ca. 0,5 m/s (gemessen 22.12. an 22 Runden; vorher stand hier falsch 0,15-0,2). */
#define FAHR_GAS_FEST_US       70
/* Kurventempo ohne Kamera-Werte (GASK, KRV): Gas in der engsten Kurve und die Kruemmung (1/km), ab der
   es gilt. Gleich FAHR_GAS_FEST_US = kein Kurventempo. */
#define FAHR_GAS_KURVE_US      70
#define FAHR_KRV_PRO_KM      2000

/* Lenk-Glaettung (Idee Dylan 04.12.): Der Servo bekommt den neuen Lenkwert nicht sofort, sondern
   naehert sich ihm "Stueckchen fuer Stueckchen". Jeder Schritt (alle 10 ms) ist begrenzt.
   Angegeben als Zeit von gerade bis voll eingeschlagen (s). 0 = aus (Servo bekommt jeden Wert
   sofort; der Servo selbst braucht dafuer ca. 0.1 s). Kleine Korrekturen kommen weiter sofort an,
   nur grosse Spruenge werden verteilt.
   Simulation 04.12. (Kp 3, 3 Strecken, mit und ohne Flackern der Kamera):
     0.13 s -> Lenkspruenge pro 20 ms von ~300 auf 60 us, Spurfehler gleich, nie raus
     0.19 s -> bei mehr Tempo mit Flackern 1x raus
     0.26 s und mehr -> kommt in Kurven nicht mehr rum (mehrfach raus)
   Zum Ausprobieren z. B. 0.12f. Mit CTRL_POT2_DIP4 = 2 und DIP4 an gilt Poti 2 statt dieses Werts. */
#define LENK_GLAETT_S           0.0f
/* Groesste Lenk-Glaettung (auch Grenze fuer den Kamera-Wert GL).
   CTRL_POT2_DIP4 = 2: Poti 2 Linksanschlag = aus, Mitte = 0.125 s, Rechtsanschlag = 0.25 s */
#define LENK_GLAETT_MAX_S       0.25f

/* ================================================================== */
/* Pure Pursuit mit Vorausrechnen (seit 3.1, 22.12.)                   */
/* ================================================================== */
/* Zweiter Lenkregler neben dem PD (controller.h). Umschalten mit dem Kamera-Wert PP:
     PP = 0    PD-Regler wie bisher (Standard, auch ohne Kamera-Werte)
     PP > 0    Pure Pursuit, Zielpunkt so viele mm vor dem Drehpunkt des Autos
   Die Werte sind an Dylans zwei Fahrten vom 22.12. gemessen (auto_017, 22 Runden, Doku/Notizen.md). */
#define PP_ZIEL_MM              0  /* 0 = PD-Regler */
#define PP_ZIEL_MIN_MM        150  /* Grenzen fuer den Kamera-Wert PP (0 geht immer) */
#define PP_ZIEL_MAX_MM        600
/* Drehpunkt: Das Auto dreht sich in Kurven nicht um die Hinterachse, sondern um einen Punkt davor
   (die Raeder rutschen seitlich, in den Schleifen steht das Auto ca. 11 Grad schraeg). */
#define PP_DREH_MM            100
#define PP_DREH_MAX_MM        200
/* Zeit vom Bild, bis das Auto dreht: Kamera rechnet, UART, Servo, Reifen */
#define PP_VORAUS_MS          160
#define PP_VORAUS_MAX_MS      300
/* Tempo bei dem Gas aus GAS (mm/s). Dazwischen linear, ab PP_GAS_STEHT_US ueber NEUTRAL faehrt es. */
#define PP_TEMPO_MM_S         540
#define PP_TEMPO_MAX_MM_S    3000
#define PP_GAS_STEHT_US        35
/* Lenkkurve: Servo-Puls (us) -> Kruemmung der Bahn in 1/km (= 1000 / Radius in m), + = rechts.
   Puls steigend, Kruemmung fallend. Gemessen 22.12. zwischen 980 und 1740 us (17 Fahrten). Die Punkte ganz aussen
   (900, 1820) sind verlaengert: Der Servo kommt dort nicht hin, sie werden nur mit LENK_VERSATZ_US gebraucht.
   Nach Umbauten an der Lenkung neu messen (PC/Pruefstand/streckenplan.py). */
#define LENK_KURVE                                                                             \
    {                                                                                          \
        {900, 3400}, {980, 2850}, {1060, 2310}, {1100, 2040}, {1150, 1500}, {1200, 1080},      \
        {1250, 720}, {1300, 300}, {1355, 130}, {1400, 0}, {1440, -280}, {1500, -580},          \
        {1560, -1050}, {1620, -1600}, {1680, -1930}, {1740, -2230}, {1820, -2600}              \
    }
/* Lenkmitte verschoben (Kamera-Wert LV, seit 3.2): Um so viele us liegt die ganze Lenkkurve bei groesseren Pulsen als
   oben gemessen. 0 = wie gemessen (geradeaus bei 1400). Werden die Spurstangen verstellt, sodass das Auto z. B. bei
   1360 us geradeaus faehrt: -40. Die Servo-Grenzen (SERVO_LEFT_US, SERVO_RIGHT_US) bleiben gleich. */
#define LENK_VERSATZ_US         0
#define LENK_VERSATZ_MAX_US    80  /* Grenze fuer LV, nach beiden Seiten */
/* Was die Kamera 3.0 mit nah / mitte / fern meint (muss zu Kamera/einstellungen.py passen:
   HALB_MM und ZIEL_MM): Promille von KAM_HALB_MM, gemessen im Abstand KAM_ZIEL_MM von der Hinterachse */
#define KAM_HALB_MM        255.0f
#define KAM_ZIEL_MM        {260.0f, 390.0f, 600.0f}

/* ================================================================== */
/* Einstellwerte von der Kamera ($P, seit 3.0)                         */
/* ================================================================== */
/* Die Kamera 3.0 schickt Kp, Kd, Glaettung, Gas, Kurventempo, Gewichte, Poti-Belegung und die
   Dauer der Messfahrt (Kamera/einstellungen.py, Kamera/Schnittstelle_Kamera_K64.md). Der K64
   uebernimmt einen Wert nur im Stand (Startphase oder BEREIT) und nur innerhalb dieser Grenzen.
   Gas-Maximum (ESC_FWD_MAX_US), Servo-Grenzen und Not-Stopp-Zeiten kann die Kamera NICHT aendern.
   Ohne Kamera-Werte gelten die Werte aus dieser Datei. */
#define PAR_KP_X100_MAX      1000  /* Kp hoechstens 10 */
#define PAR_KD_MS_MAX         500  /* Kd hoechstens 0,5 s */
#define PAR_KRV_MIN           100  /* Kruemmung 1/km fuer GASK: 100 = Radius 10 m ... */
#define PAR_KRV_MAX          5000  /* ... 5000 = Radius 0,2 m */
#define PAR_MESS_MS_MIN       500
#define PAR_MESS_MS_MAX     10000
/* Potis in FAHREN und LENKTEST mit DIP4 an, ohne Kamera-Werte (P1, P2):
   0 nichts, 1 Kp, 2 Kd, 3 Lenk-Glaettung, 4 Gas, 5 Gas in Kurven */
#define POTI1_STANDARD          1
#define POTI2_STANDARD          2

/* ================================================================== */
/* MESSFAHRT (DIP2 + DIP3 an, bis 18.12. MOTORTEST)                    */
/* ================================================================== */
/* Poti 1 = Gas (wie frueher im MOTORTEST), Poti 2 = Lenkung (Mitte gerade, Linksanschlag voll links,
   Rechtsanschlag voll rechts). Start mit SW1 (Countdown), dann faehrt das Auto so lange und das Gas
   geht weg (Stoppgrund "Messfahrt zu Ende"). Fuer Tempo je Gaswert und Kurvenradius je Lenkwert.
   Kamera-Wert MESS aendert die Dauer (PAR_MESS_MS_MIN..PAR_MESS_MS_MAX). Nur mit genug Platz! */
#define MESSFAHRT_MS         3000
#define MESS_LENK_TOTZONE    0.04f /* Poti 2 so nah an der Mitte = genau gerade */

/* ================================================================== */
/* Start-/Ziellinie (Kamera setzt Flag "Ziel", Bit 2)                  */
/* ================================================================== */
/* Nach einer erkannten Linie so lange keine weitere zaehlen (ms).
   Zurzeit wird nur gezaehlt und geloggt (Rundenzeit); das Auto faehrt weiter. */
#define ZIEL_SPERRE_MS       2000

/* ================================================================== */
/* Start / Sicherheit / Sonstiges                                      */
/* ================================================================== */
#define START_DELAY_MS       1000  /* Wartezeit nach Druck auf SW1, bevor das Auto losfaehrt */
#define START_SPERRE_MS      1000  /* nach einem Stopp so lange kein neuer Start: Wer beim Anhalten zweimal auf SW1
                                      drueckt, startet das Auto sonst gleich wieder (so am 22.12.) */
#define LOOP_PERIOD_MS         10  /* Hauptschleife 100 Hz */
#define STATUS_PERIOD_MS      100  /* Status an die Kamera senden (10 Hz) */
#define LOG_PERIOD_MS         200  /* Statuszeile im RTT-Log (5 Hz) */
#define CAR_USE_WATCHDOG        1  /* 1 = Neustart, wenn die Hauptschleife haengt */
#define WATCHDOG_TIMEOUT_MS   200
/* Der K64 misst die Spannung an J2. Bei uns kommt dort ein Spannungswandler an (7,3 V), nicht
   der Akku -> warnen, wenn der Wandler einbricht. Den Akku selbst ueberwacht der K64 so NICHT
   (Tiefentlade-Schutz im Fahrtregler einschalten oder LiPo-Warner benutzen). */
#define VBAT_WARN_V          6.8f

#endif
