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
#define ESC_FWD_MAX_US        150  /* hoechster Abstand zu NEUTRAL = Vollgas fuer uns.
                                      Fuer die ersten Tests klein lassen! (max. 500) */
#define ESC_ARM_MS           3000  /* nach dem Einschalten so lange nur NEUTRAL senden */
#define ESC_RAMP_PER_S       0.8f  /* Gas steigt hoechstens um 0.8 pro Sekunde (0..1)  */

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

/* Beide Potis fuer die Lenkung (08.12., Wunsch Dylan), solange das Auto mit fester Geschwindigkeit
   faehrt. Gilt in FAHREN und LENKTEST:
     1 = Poti 1 verstellt Kp: Mitte = CTRL_KP, Linksanschlag 0.5 x, Rechtsanschlag 2 x
           (mit CTRL_KP 2.0: links 1.0, Mitte 2.0, rechts 4.0; am 08.12. am besten ca. 1.3, Fahrt 6),
         Poti 2 verstellt Kd: Linksanschlag 0 (kein D-Anteil), Mitte = CTRL_KD, Rechtsanschlag 2 x,
         Geschwindigkeit fest = FAHR_GAS_FEST_US (im MOTORTEST bleibt Poti 1 das Gas),
         DIP4 an = Lenk-Glaettung LENK_GLAETT_DIP4_S an, DIP4 aus = LENK_GLAETT_S (normal 0 = aus).
         CTRL_TUNE_WITH_POT2 und CTRL_POT2_DIP4 gelten dann nicht.
     0 = wie vorher: Poti 1 = Geschwindigkeit, Poti 2 = Kp bzw. mit DIP4 an Kd (siehe oben).
   Die Simulation stellt das immer auf 0 (dort ist Poti 1 das Gas der Gas-Stufen). */
#define POTI_LENKUNG            1
/* Feste Geschwindigkeit bei POTI_LENKUNG 1: Abstand zu ESC_NEUTRAL_US in us, groesser als
   ESC_FWD_START_US und hoechstens ESC_FWD_MAX_US. 70 = 1070 us, so schnell fuhr das Auto am 08.12.
   bei allen Fahrten (Poti 1 knapp ueber dem Anfahrpunkt). */
#define FAHR_GAS_FEST_US       70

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
/* CTRL_POT2_DIP4 = 2: Poti 2 Linksanschlag = aus, Mitte = 0.125 s, Rechtsanschlag = 0.25 s */
#define LENK_GLAETT_MAX_S       0.25f
/* POTI_LENKUNG 1: Lenk-Glaettung mit DIP4 an (08.12., zum Vergleichen auf der Strecke: DIP4 an/aus) */
#define LENK_GLAETT_DIP4_S      0.12f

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
