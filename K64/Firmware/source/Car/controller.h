/*
 * controller.h - PD-Lenkregler mit gefiltertem D-Anteil
 *
 * Wird mit jeder NEUEN Kameranachricht aufgerufen (nicht jede 10 ms), damit der
 * D-Anteil echte Aenderungen zwischen zwei Bildern sieht.
 */
#ifndef CONTROLLER_H
#define CONTROLLER_H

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

#endif
