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
/* ACHTUNG, offen seit 02.12.: Der PULSAR B-30 kennt zwei Betriebsarten */
/*  - Flugmodus (ab Werk): 1000 us = aus, nur vorwaerts. Er wird nur    */
/*    scharf, wenn er beim Einschalten 1000 us sieht.                   */
/*  - 4D-Modus (vor/zurueck): 1500 us = Stillstand, 1000 us = voll      */
/*    rueckwaerts.                                                       */
/* Diese Firmware rechnet mit dem 4D-Modus (Neutral 1500 us). Ist der   */
/* Regler im Flugmodus schon scharf, sind 1500 us HALBES GAS. Bis das   */
/* geklaert ist: Fahrtregler nicht an J8 (ANLEITUNG_K64, Abschnitt 1).  */
/* ACHTUNG: rote Ader des ESC-Steckers NICHT auf J8 Pin 2 stecken.    */
/* ================================================================== */
#define ESC_NEUTRAL_US       1500  /* Stillstand. Muss der Regler beim Einschalten sehen. */
#define ESC_FWD_SIGN          (+1) /* +1: vorwaerts = laengere Pulse, -1: kuerzere Pulse */
#define ESC_FWD_START_US       60  /* Abstand zu NEUTRAL, ab dem der Motor dreht (Totzone) */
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
/* Gewichte der drei Vorausschau-Punkte der Kamera (nah / mittel / fern), Summe = 1 */
#define CTRL_W_NEAR          0.2f
#define CTRL_W_MID           0.5f
#define CTRL_W_FAR           0.3f
/* Kamera schickt Versatz in Promille der halben Spurbreite -> 0.001 macht daraus -1..1 */
#define CTRL_ERR_SCALE       0.001f
/* Poti 2 verstellt im Modus FAHREN Kp (DIP4 aus) oder Kd (DIP4 an):
   Mitte = Faktor 1.0, Linksanschlag 0.5, Rechtsanschlag 2.0. 0 = Poti 2 ignorieren. */
#define CTRL_TUNE_WITH_POT2     1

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
