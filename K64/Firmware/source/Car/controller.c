/*
 * controller.c - siehe controller.h
 */
#include "controller.h"

#define PD_TWO_PI 6.2831853f

void pd_init(PdCtrl *c, float kp, float kd, float d_cut_hz)
{
    c->kp = kp;
    c->kd = kd;
    c->d_cut_hz = d_cut_hz;
    pd_reset(c);
}

void pd_reset(PdCtrl *c)
{
    c->prev_err = 0.0f;
    c->d_filt = 0.0f;
    c->has_prev = 0;
    c->p_term = 0.0f;
    c->d_term = 0.0f;
    c->u = 0.0f;
}

float pd_update(PdCtrl *c, float err, float dt_s)
{
    float d_raw, tau, a, u;

    /* unsinnige Zeitabstaende begrenzen (z.B. nach einer Pause) */
    if (dt_s < 0.002f)
    {
        dt_s = 0.002f;
    }
    if (dt_s > 0.1f)
    {
        dt_s = 0.1f;
    }

    if (c->has_prev)
    {
        d_raw = (err - c->prev_err) / dt_s;
        /* Tiefpass 1. Ordnung: d_filt folgt d_raw mit Zeitkonstante tau */
        tau = (c->d_cut_hz > 0.0f) ? 1.0f / (PD_TWO_PI * c->d_cut_hz) : 0.0f;
        a = dt_s / (tau + dt_s);
        c->d_filt += a * (d_raw - c->d_filt);
    }
    else
    {
        c->d_filt = 0.0f; /* erster Wert nach Reset: keine Ableitung moeglich */
    }
    c->prev_err = err;
    c->has_prev = 1;

    c->p_term = c->kp * err;
    c->d_term = c->kd * c->d_filt;
    u = c->p_term + c->d_term;
    if (u > 1.0f)
    {
        u = 1.0f;
    }
    if (u < -1.0f)
    {
        u = -1.0f;
    }
    c->u = u;
    return u;
}
