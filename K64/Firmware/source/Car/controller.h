/*
 * controller.h - die zwei Lenkregler:
 *   1. PD-Regler mit gefiltertem D-Anteil (wie bisher)
 *   2. Pure Pursuit mit Vorausrechnen (seit 3.1, Kamera-Wert PP > 0)
 *
 * Beide rechnen mit jeder NEUEN Kameranachricht (nicht alle 10 ms), damit z. B. der D-Anteil
 * echte Aenderungen zwischen zwei Bildern sieht.
 */
#ifndef CONTROLLER_H
#define CONTROLLER_H

#include <stdint.h>

typedef struct
{
    float kp;
    float kd;
    float d_cut_hz;   /* Grenzfrequenz des D-Filters */
    float prev_err;
    float d_filt;     /* gefilterte Ableitung des Fehlers (1/s) */
    int has_prev;
    /* zum Anzeigen */
    float p_term;
    float d_term;
    float u;
} PdCtrl;

void pd_init(PdCtrl *c, float kp, float kd, float d_cut_hz);
void pd_reset(PdCtrl *c);
/* err: Fehler -1..1, dt_s: Zeit seit dem letzten Aufruf in Sekunden.
   Rueckgabe: Lenkbefehl -1..1 (+ = rechts) */
float pd_update(PdCtrl *c, float err, float dt_s);

/* ---------------------------------------------------------------------- */
/* Pure Pursuit mit Vorausrechnen (seit 3.1)                                */
/*
 * Idee: Das Auto soll auf einem Kreis zu einem Punkt der Spurmitte fahren, der ein Stueck voraus liegt.
 *   - Dieser Kreis hat eine Kruemmung (1/Radius); die LENK_KURVE sagt, welcher Servo-Puls dazu gehoert.
 *   - Gerechnet wird vom Drehpunkt des Autos. Der liegt nicht auf der Hinterachse, sondern ein Stueck
 *     davor, weil die Raeder in engen Kurven seitlich rutschen (gemessen 22.12.).
 *   - Vom Bild bis das Auto wirklich dreht vergehen ca. 0,16 s. In der Zeit faehrt es weiter, mit den
 *     Lenkbefehlen, die schon unterwegs sind. Der Regler kennt sie und rechnet aus, wo das Auto dann
 *     steht. Von dort zielt er.
 */
#define PP_SPEICHER 40 /* so viele Takte (10 ms) merkt er sich die eigene Lenkung */

typedef struct
{
    float ziel_mm;    /* Abstand Drehpunkt -> Zielpunkt */
    float dreh_mm;    /* Drehpunkt so weit vor der Hinterachse */
    float voraus_ms;  /* Zeit vom Bild, bis das Auto dreht */
    float tempo_mm_s; /* Tempo des Autos */
} PpWerte;

typedef struct
{
    float versatz_us;      /* Lenkmitte verschoben (LV, LENK_VERSATZ_US): die ganze LENK_KURVE liegt so viel hoeher */
    float kr[PP_SPEICHER]; /* Kruemmung (1/km, + = rechts) des Servo-Pulses je Takt, Ringspeicher */
    int32_t pos;           /* naechster Platz im Ringspeicher */
    /* zum Anzeigen */
    float ziel_x, ziel_r;  /* Zielpunkt: quer (mm, + = rechts) und Abstand vom vorausgerechneten Drehpunkt */
    float kr_soll;         /* gewuenschte Kruemmung (1/km) */
    float u;               /* Lenkbefehl -1..1 */
} PpCtrl;

/* LENK_KURVE (car_config.h): Servo-Puls (us) -> Kruemmung der Bahn (1/km, + = rechts) und umgekehrt, ohne Versatz */
float lenk_kruemmung(float servo_us);
float lenk_puls(float kr);

/* Speicher so fuellen, als haette das Auto die ganze Zeit mit diesem Puls gelenkt (versatz_us danach = 0) */
void pp_reset(PpCtrl *p, float servo_us);
/* alle LOOP_PERIOD_MS: Servo-Puls merken, der gerade ausgegeben wird */
void pp_takt(PpCtrl *p, float servo_us);
/* neue Kameranachricht: off = nah / mitte / fern (Promille). Rueckgabe: Lenkbefehl -1..1 (+ = rechts) */
float pp_lenken(PpCtrl *p, const int16_t off[3], const PpWerte *w);

#endif
