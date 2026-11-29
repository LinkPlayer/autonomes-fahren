/*
 * sim_regelkreis.c - geschlossener Regelkreis am PC mit dem ECHTEN Firmware-Code
 * (logic_cam_error, pd_update, logic_steer_to_us) und einem einfachen Automodell.
 *
 *   gcc -std=c99 -O2 -I../source -o sim_regelkreis sim_regelkreis.c \
 *       ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/camproto.c \
 *       ../source/Car/car_fmt.c -lm && ./sim_regelkreis
 *
 * Modell: kinematisches Einspurmodell, Radstand 0,21 m, max. Lenkeinschlag 25 Grad,
 * Servo als Verzoegerung 1. Ordnung (40 ms), Kamera 30 Bilder/s mit 1 Bild Verzoegerung,
 * Messung in 0,246 / 0,422 / 0,661 m vor der Hinterachse (Zeilen aus kamera/main.py).
 * Strecke: Oval ("0") aus zwei Geraden (1,5 m) und zwei Halbkreisen (Radius Mittellinie).
 */
#define _USE_MATH_DEFINES
#include <math.h>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#include <stdio.h>
#include "Car/car_config.h"
#include "Car/camproto.h"
#include "Car/controller.h"
#include "Car/car_logic.h"

#define L_RADSTAND 0.21
#define DELTA_MAX (25.0 * M_PI / 180.0)
#define HALB_SPUR 0.275
#define GERADE 1.5

static double g_radius = 0.8;

/* Punkt auf der Mittellinie bei Bogenlaenge s (Oval, im Uhrzeigersinn = Rechtskurven) */
static void mittellinie(double s, double *x, double *y)
{
    double R = g_radius, umfang = 2 * GERADE + 2 * M_PI * R;
    s = fmod(s, umfang);
    if (s < 0)
        s += umfang;
    if (s < GERADE) /* unten, Richtung +x */
    {
        *x = s;
        *y = 0;
        return;
    }
    s -= GERADE;
    if (s < M_PI * R) /* rechter Halbkreis, Mittelpunkt (GERADE, -R) */
    {
        double a = s / R;
        *x = GERADE + R * sin(a);
        *y = -R + R * cos(a);
        return;
    }
    s -= M_PI * R;
    if (s < GERADE) /* oben, Richtung -x */
    {
        *x = GERADE - s;
        *y = -2 * R;
        return;
    }
    s -= GERADE;
    {
        double a = s / R; /* linker Halbkreis, Mittelpunkt (0, -R) */
        *x = -R * sin(a);
        *y = -R - R * cos(a);
    }
}

/* seitlicher Versatz der Mittellinie in der Bildzeile "d vor der Hinterachse":
   Schnitt der Querlinie mit der Mittellinie, naechster Treffer zur Fahrzeugachse */
static int versatz(double px, double py, double psi, double d, double s_hint, double *lat)
{
    double best = 1e9;
    int found = 0;
    double hx = cos(psi), hy = sin(psi), nx = sin(psi), ny = -cos(psi); /* n = rechts */
    double s, prev_f = 0;
    int first = 1;
    double prev_l = 0;
    for (s = s_hint - 0.5; s < s_hint + 2.5; s += 0.002)
    {
        double cx, cy, f, l;
        mittellinie(s, &cx, &cy);
        f = (cx - px) * hx + (cy - py) * hy - d;
        l = (cx - px) * nx + (cy - py) * ny;
        if (!first && ((f <= 0 && prev_f > 0) || (f >= 0 && prev_f < 0)))
        {
            double t = prev_f / (prev_f - f);
            double lat_i = prev_l + t * (l - prev_l);
            if (fabs(lat_i) < fabs(best))
            {
                best = lat_i;
                found = 1;
            }
        }
        prev_f = f;
        prev_l = l;
        first = 0;
    }
    *lat = best;
    return found;
}

static double us_to_delta(uint16_t us)
{
    /* Umkehrung von logic_steer_to_us: Puls -> Lenkeinschlag (+ = rechts) */
    double d = (double)us - SERVO_CENTER_US;
    double r = (double)SERVO_RIGHT_US - SERVO_CENTER_US;
    double l = (double)SERVO_LEFT_US - SERVO_CENTER_US;
    if (d == 0)
        return 0;
    if ((d > 0) == (r > 0))
        return d / r * DELTA_MAX;
    return -d / l * DELTA_MAX;
}

static void lauf(double v, double radius, double kp, double kd, int verbose)
{
    const double dt = 0.001;
    const double d_rows[3] = {0.246, 0.422, 0.661};
    double x = 0, y = 0.08, psi = 0.0; /* Start 8 cm links der Mitte */
    double delta = 0, s_hint = 0, t;
    double max_ab = 0, summe = 0;
    int n = 0, verloren = 0;
    uint16_t servo_us = SERVO_CENTER_US;
    PdCtrl pd;
    CamMsg pending = {'L', 0, 0, {0, 0, 0}, 0}, now_msg;
    int have_pending = 0;
    double t_cam = 0, t_last = 0;
    double runde = 2 * GERADE + 2 * M_PI * radius;
    g_radius = radius;
    pd_init(&pd, (float)kp, (float)kd, CTRL_D_FILTER_HZ);

    for (t = 0; t < 2.2 * runde / v; t += dt)
    {
        /* Kamera alle 33 ms, Ergebnis kommt 1 Bild spaeter an */
        if (t >= t_cam)
        {
            int i, ok = 1;
            if (have_pending)
            {
                now_msg = pending;
                if (now_msg.flags & CAM_FLAG_VALID)
                {
                    float e = logic_cam_error(&now_msg);
                    float u = pd_update(&pd, e, (float)(t - t_last));
                    servo_us = logic_steer_to_us(u);
                    t_last = t;
                }
            }
            {
                /* wie kamera/main.py: fehlende Zeile von der naeheren uebernehmen */
                int found[3];
                double lat[3];
                for (i = 0; i < 3; i++)
                {
                    found[i] = versatz(x, y, psi, d_rows[i], s_hint, &lat[i]);
                    if (found[i])
                    {
                        lat[i] = lat[i] / HALB_SPUR * 1000.0;
                        if (lat[i] > 2000)
                            lat[i] = 2000;
                        if (lat[i] < -2000)
                            lat[i] = -2000;
                    }
                }
                for (i = 1; i < 3; i++)
                    if (!found[i] && found[i - 1])
                    {
                        lat[i] = lat[i - 1];
                        found[i] = 1;
                    }
                ok = found[0];
                if (!ok)
                    verloren++;
                for (i = 0; i < 3; i++)
                    pending.off[i] = (int16_t)(found[i] ? lat[i] : 0);
                if (fabs(lat[0]) > 1300) /* Kamera sieht die Spur nicht mehr sicher */
                    ok = 0;
            }
            pending.flags = ok ? CAM_FLAG_VALID : 0;
            have_pending = 1;
            t_cam += 1.0 / 30.0;
        }
        /* Servo: Verzoegerung 1. Ordnung */
        delta += (us_to_delta(servo_us) - delta) * dt / 0.040;
        /* Fahrzeug */
        x += v * cos(psi) * dt;
        y += v * sin(psi) * dt;
        psi += v / L_RADSTAND * tan(delta) * dt * -1.0; /* delta + = rechts = Uhrzeigersinn */
        /* Abstand der Hinterachse zur Mittellinie */
        {
            double s, best = 1e9, bs = s_hint;
            for (s = s_hint - 0.2; s < s_hint + 0.4; s += 0.002)
            {
                double cx, cy, dd;
                mittellinie(s, &cx, &cy);
                dd = hypot(cx - x, cy - y);
                if (dd < best)
                {
                    best = dd;
                    bs = s;
                }
            }
            s_hint = bs;
            if (t > 1.0)
            {
                if (best > max_ab)
                    max_ab = best;
                summe += best;
                n++;
            }
        }
    }
    printf("v=%.1f m/s  R=%.1f m  Kp=%.2f Kd=%.3f:  max. Abweichung %4.1f cm, Mittel %4.1f cm%s%s\n",
           v, radius, kp, kd, max_ab * 100, summe / n * 100, verloren ? "  (Linie verloren!)" : "",
           max_ab > 0.18 ? "  -> VERLAESST SPUR" : "");
    (void)verbose;
}

int main(void)
{
    lauf(1.0, 0.8, CTRL_KP, CTRL_KD, 0);
    lauf(1.5, 0.8, CTRL_KP, CTRL_KD, 0);
    lauf(2.0, 0.8, CTRL_KP, CTRL_KD, 0);
    lauf(1.0, 0.6, CTRL_KP, CTRL_KD, 0);
    lauf(1.5, 0.6, CTRL_KP, CTRL_KD, 0);
    lauf(1.0, 0.5, CTRL_KP, CTRL_KD, 0);
    printf("-- Poti 2 (Faktor 0.5 / 2.0 auf Kp):\n");
    lauf(1.5, 0.8, CTRL_KP * 0.5, CTRL_KD, 0);
    lauf(1.5, 0.8, CTRL_KP * 2.0, CTRL_KD, 0);
    printf("-- Kd 0 / doppelt:\n");
    lauf(1.5, 0.8, CTRL_KP, 0.0, 0);
    lauf(1.5, 0.8, CTRL_KP, CTRL_KD * 2.0, 0);
    return 0;
}
