/*
 * controller.c - siehe controller.h
 */
#include "controller.h"
#include "car_config.h"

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

/* ---------------------------------------------------------------------- */
/* Pure Pursuit mit Vorausrechnen (seit 3.1), siehe controller.h            */

typedef struct
{
    int16_t us; /* Servo-Puls */
    int16_t kr; /* Kruemmung der Bahn in 1/km, + = rechts */
} LenkPunkt;

/* us steigend, kr fallend (groesserer Puls = weiter links) */
static const LenkPunkt LENK[] = LENK_KURVE;
#define LENK_N ((int)(sizeof(LENK) / sizeof(LENK[0])))

/* Abstand der drei Kamera-Zielpunkte von der Hinterachse (mm) */
static const float KAM_ZIEL[3] = KAM_ZIEL_MM;

#define PP_ZIEL_NAH_MM 80.0f /* naeher zielt Pure Pursuit nie */

float lenk_kruemmung(float servo_us)
{
    int k;
    if (!(servo_us > (float)LENK[0].us)) /* auch NaN */
    {
        return (float)LENK[0].kr;
    }
    for (k = 1; k < LENK_N; k++)
    {
        if (servo_us <= (float)LENK[k].us)
        {
            float a = (float)LENK[k - 1].us, b = (float)LENK[k].us;
            float ka = (float)LENK[k - 1].kr, kb = (float)LENK[k].kr;
            return ka + (kb - ka) * (servo_us - a) / (b - a);
        }
    }
    return (float)LENK[LENK_N - 1].kr;
}

float lenk_puls(float kr)
{
    int k;
    if (kr >= (float)LENK[0].kr)
    {
        return (float)LENK[0].us;
    }
    for (k = 1; k < LENK_N; k++)
    {
        if (kr >= (float)LENK[k].kr)
        {
            float a = (float)LENK[k - 1].us, b = (float)LENK[k].us;
            float ka = (float)LENK[k - 1].kr, kb = (float)LENK[k].kr;
            return a + (b - a) * (ka - kr) / (ka - kb);
        }
    }
    return (float)LENK[LENK_N - 1].us; /* staerker links geht nicht (auch NaN) */
}

/* Wurzel ohne C-Mathebibliothek (die Firmware wird ohne sie gebaut): Newton-Verfahren */
static float wurzel(float x)
{
    float r;
    int i;
    if (!(x > 0.0f))
    {
        return 0.0f;
    }
    r = (x > 1.0f) ? x : 1.0f;
    for (i = 0; i < 40; i++)
    {
        float n = 0.5f * (r + x / r);
        if (n >= r) /* wird nicht mehr kleiner: fertig */
        {
            break;
        }
        r = n;
    }
    return r;
}

/* Servo-Puls -> Lenkbefehl -1..1 (Umkehrung von logic_steer_to_us) */
static float puls_zu_lenkung(float us)
{
    float d = us - (float)SERVO_CENTER_US;
    float r = (float)(SERVO_RIGHT_US - SERVO_CENTER_US);
    float l = (float)(SERVO_LEFT_US - SERVO_CENTER_US);
    float u = (d * r > 0.0f) ? d / r : -d / l;
    if (u > 1.0f)
    {
        u = 1.0f;
    }
    if (u < -1.0f)
    {
        u = -1.0f;
    }
    return u;
}

void pp_reset(PpCtrl *p, float servo_us)
{
    float kr = lenk_kruemmung(servo_us);
    int i;
    for (i = 0; i < PP_SPEICHER; i++)
    {
        p->kr[i] = kr;
    }
    p->versatz_us = 0.0f;
    p->pos = 0;
    p->ziel_x = 0.0f;
    p->ziel_r = 0.0f;
    p->kr_soll = 0.0f;
    p->u = 0.0f;
}

void pp_takt(PpCtrl *p, float servo_us)
{
    p->kr[p->pos] = lenk_kruemmung(servo_us - p->versatz_us);
    p->pos = (p->pos + 1) % PP_SPEICHER;
}

/* Richtung (sx, sy) um den kleinen Winkel a (rad, + = rechts) drehen */
static void drehen(float *sx, float *sy, float a)
{
    float c = 1.0f - 0.5f * a * a;
    float x = *sx * c + *sy * a;
    float y = *sy * c - *sx * a;
    *sx = x;
    *sy = y;
}

float pp_lenken(PpCtrl *p, const int16_t off[3], const PpWerte *w)
{
    float x[3], r[3];                 /* Punkte der Spurmitte: quer (+ = rechts) und Abstand (hinten < 0) */
    float px = 0.0f, py = w->dreh_mm; /* Drehpunkt, Auto wie im Bild */
    float sx = 0.0f, sy = 1.0f;       /* Richtung des Autos */
    float ds = w->tempo_mm_s * (float)LOOP_PERIOD_MS * 0.001f;
    float ziel = w->ziel_mm;
    int n = (int)(w->voraus_ms / (float)LOOP_PERIOD_MS + 0.5f);
    int i;

    if (n > PP_SPEICHER)
    {
        n = PP_SPEICHER;
    }
    /* 1. Vorausrechnen: Wo steht der Drehpunkt, wenn die neue Lenkung wirkt? Die Lenkung der letzten
          n Takte ist noch unterwegs. Je Takt ein Stueck Kreisbogen. */
    if (ds > 0.0f)
    {
        for (i = 0; i < n; i++)
        {
            float a = ds * p->kr[(p->pos - n + i + PP_SPEICHER) % PP_SPEICHER] * 1.0e-6f;
            drehen(&sx, &sy, 0.5f * a);
            px += ds * sx;
            py += ds * sy;
            drehen(&sx, &sy, 0.5f * a);
        }
    }
    /* 2. Die drei Punkte der Spurmitte, vom vorausgerechneten Drehpunkt aus gesehen */
    for (i = 0; i < 3; i++)
    {
        float L = KAM_ZIEL[i], grenze = 0.98f * L;
        float bx = (float)off[i] * (KAM_HALB_MM * 0.001f), by, y;
        if (bx > grenze)
        {
            bx = grenze;
        }
        if (bx < -grenze)
        {
            bx = -grenze;
        }
        by = wurzel(L * L - bx * bx) - py;
        bx -= px;
        x[i] = bx * sy - by * sx;
        y = bx * sx + by * sy;
        r[i] = wurzel(x[i] * x[i] + y * y);
        if (y < 0.0f)
        {
            r[i] = -r[i];
        }
    }
    /* 3. Wie weit quer liegt der Weg im Abstand ziel? Parabel x(r) durch die drei Punkte. Auf einem Kreis
          durch den Drehpunkt gilt genau x = Kruemmung * r * r / 2, die Parabel ist dort also exakt. */
    if (ziel > r[2]) /* weiter als der ferne Punkt: bis dorthin */
    {
        ziel = r[2];
    }
    if (ziel < PP_ZIEL_NAH_MM) /* kein brauchbares Ziel mehr: nicht ins Unendliche lenken */
    {
        ziel = PP_ZIEL_NAH_MM;
    }
    if (r[1] - r[0] > 20.0f && r[2] - r[1] > 20.0f)
    {
        p->ziel_x = x[0] * (ziel - r[1]) * (ziel - r[2]) / ((r[0] - r[1]) * (r[0] - r[2])) +
                    x[1] * (ziel - r[0]) * (ziel - r[2]) / ((r[1] - r[0]) * (r[1] - r[2])) +
                    x[2] * (ziel - r[0]) * (ziel - r[1]) / ((r[2] - r[0]) * (r[2] - r[1]));
    }
    else /* Punkte liegen seltsam (z. B. am Anschlag der Werte): der mittlere */
    {
        ziel = (r[1] > PP_ZIEL_NAH_MM) ? r[1] : PP_ZIEL_NAH_MM;
        p->ziel_x = x[1];
    }
    p->ziel_r = ziel;
    /* 4. Kreis vom Drehpunkt durch diesen Punkt: Kruemmung = 2 x / r^2 (hier in 1/km), dann der Puls dazu */
    p->kr_soll = 2.0e6f * p->ziel_x / (ziel * ziel);
    p->u = puls_zu_lenkung(lenk_puls(p->kr_soll) + p->versatz_us); /* begrenzt auf die Servo-Grenzen */
    return p->u;
}
