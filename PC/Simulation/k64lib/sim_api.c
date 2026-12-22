/*
 * sim_api.c - C-Schnittstelle der K64-Logik fuer die Simulation (Python/ctypes).
 *
 * Uebersetzt zusammen mit den ECHTEN Firmware-Dateien aus K64/Firmware/source/Car:
 *   car_app.c car_logic.c controller.c camproto.c car_fmt.c
 * Bauen: python Simulation/k64lib/build_k64lib.py
 *
 * Alle Strukturen bestehen nur aus 4-Byte-Feldern (int32/float), damit Python sie
 * ohne Ueberraschungen lesen kann. Es wird keine C-Standardbibliothek benutzt
 * (kein malloc/memcpy), deshalb laeuft die DLL unter Windows ohne Zusatz-DLLs.
 */
#include <stdint.h>
#include "Car/car_app.h"
#include "Car/car_config.h"
#include "Car/car_fmt.h"

#if defined(_WIN32)
#define SIM_API __declspec(dllexport)
#else
#define SIM_API __attribute__((visibility("default")))
#endif

#ifndef SIM_SRC_HASH
#define SIM_SRC_HASH "unbekannt"
#endif

#define SIM_API_VERSION 1
#define SIM_MAX 8
#define SIM_LOG_CAP 32768
#define SIM_TX_CAP 4096

/* --- nur fuer den Windows-Build ohne C-Bibliothek ----------------------- */
#if defined(SIM_FREESTANDING)
int _fltused = 0;
void *memcpy(void *d, const void *s, unsigned long long n);
void *memset(void *d, int c, unsigned long long n);
void *memcpy(void *d, const void *s, unsigned long long n)
{
    unsigned char *a = (unsigned char *)d;
    const unsigned char *b = (const unsigned char *)s;
    while (n--)
    {
        *a++ = *b++;
    }
    return d;
}
void *memset(void *d, int c, unsigned long long n)
{
    unsigned char *a = (unsigned char *)d;
    while (n--)
    {
        *a++ = (unsigned char)c;
    }
    return d;
}
#endif

typedef struct
{
    int32_t dip1, dip2, dip3, dip4; /* 1 = AN */
    int32_t sw1, sw2;               /* 1 = gedrueckt */
    float pot1, pot2;               /* 0..1 */
    float vbat;                     /* Volt */
} SimIn;

typedef struct
{
    int32_t servo_us, esc_us, leds;
    int32_t mode, run, stop, refused;
    float steer, err, kp, kd, thr;
    int32_t cam_rate_hz, cam_fresh, line_ok;
    int32_t n_ok, n_bad_cs, n_bad_fmt, n_unknown, seq_gaps;
    int32_t off0, off1, off2, flags, quality;
    float p_term, d_term;
} SimOut;

typedef struct
{
    int32_t servo_center, servo_left, servo_right, servo_abs_min, servo_abs_max;
    int32_t esc_neutral, esc_fwd_sign, esc_fwd_start, esc_fwd_max, esc_arm_ms;
    float esc_ramp_per_s;
    int32_t pwm_freq_hz, cam_baud, cam_timeout_ms, cam_line_lost_ms;
    float kp, kd, d_filter_hz, w_near, w_mid, w_far, err_scale;
    int32_t tune_with_pot2, start_delay_ms, loop_period_ms, status_period_ms;
    float glaett_s, glaett_max_s;
} SimConfig;

typedef struct
{
    int used;
    CarApp app;
    CarAppOut last;
    char log[SIM_LOG_CAP];
    int log_n;
    int log_lost;
    char tx[SIM_TX_CAP];
    int tx_n;
} SimInst;

static SimInst g_sim[SIM_MAX];

static SimInst *get(int h)
{
    if (h < 0 || h >= SIM_MAX || !g_sim[h].used)
    {
        return 0;
    }
    return &g_sim[h];
}

static void sim_log_fn(void *ctx, uint32_t now_ms, const char *text)
{
    SimInst *s = (SimInst *)ctx;
    char buf[260];
    StrBuf b;
    int i;
    sb_init(&b, buf, sizeof(buf));
    sb_char(&b, '[');
    sb_fix(&b, (int32_t)(now_ms / 10u), 2);
    sb_str(&b, "] ");
    sb_str(&b, text);
    sb_char(&b, '\n');
    if (s->log_n + b.len >= SIM_LOG_CAP)
    {
        s->log_lost++;
        return;
    }
    for (i = 0; i < b.len; i++)
    {
        s->log[s->log_n++] = buf[i];
    }
}

/* ---------------------------------------------------------------------- */
SIM_API int sim_version(void)
{
    return SIM_API_VERSION;
}

SIM_API const char *sim_src_hash(void)
{
    return SIM_SRC_HASH;
}

SIM_API int sim_new(uint32_t now_ms)
{
    int h;
    for (h = 0; h < SIM_MAX; h++)
    {
        if (!g_sim[h].used)
        {
            g_sim[h].used = 1;
            g_sim[h].log_n = 0;
            g_sim[h].log_lost = 0;
            g_sim[h].tx_n = 0;
            car_app_init(&g_sim[h].app, now_ms, sim_log_fn, &g_sim[h]);
            g_sim[h].app.poti_lenkung = false; /* Simulation: Poti 1 = Gas der Gas-Stufen, Poti 2 = Kp */
            return h;
        }
    }
    return -1;
}

SIM_API void sim_free(int h)
{
    SimInst *s = get(h);
    if (s)
    {
        s->used = 0;
    }
}

SIM_API void sim_reset(int h, uint32_t now_ms)
{
    SimInst *s = get(h);
    if (s)
    {
        s->log_n = 0;
        s->log_lost = 0;
        s->tx_n = 0;
        car_app_init(&s->app, now_ms, sim_log_fn, s);
        s->app.poti_lenkung = false;
    }
}

SIM_API void sim_log(int h, uint32_t now_ms, const char *text)
{
    SimInst *s = get(h);
    if (s)
    {
        car_app_log(&s->app, now_ms, text);
    }
}

/* Zeichen, die zum Zeitpunkt now_ms beim K64 ankommen */
SIM_API void sim_rx(int h, const char *data, int n, uint32_t now_ms)
{
    SimInst *s = get(h);
    int i;
    if (!s)
    {
        return;
    }
    for (i = 0; i < n; i++)
    {
        car_app_rx_char(&s->app, data[i], now_ms);
    }
}

SIM_API void sim_tick(int h, uint32_t now_ms, const SimIn *in, SimOut *out)
{
    SimInst *s = get(h);
    CarInputs io;
    CarApp *a;
    int i;
    if (!s)
    {
        return;
    }
    a = &s->app;
    io.dip[0] = in->dip1 != 0;
    io.dip[1] = in->dip2 != 0;
    io.dip[2] = in->dip3 != 0;
    io.dip[3] = in->dip4 != 0;
    io.sw1 = in->sw1 != 0;
    io.sw2 = in->sw2 != 0;
    io.pot1 = in->pot1;
    io.pot2 = in->pot2;
    io.vbat = in->vbat;
    car_app_tick(a, now_ms, &io, &s->last);

    /* $S-Zeile fuer die Kamera aufheben */
    if (s->last.status_len > 0 && s->tx_n + s->last.status_len < SIM_TX_CAP)
    {
        for (i = 0; i < s->last.status_len; i++)
        {
            s->tx[s->tx_n++] = s->last.status[i];
        }
    }

    out->servo_us = s->last.servo_us;
    out->esc_us = s->last.esc_us;
    out->leds = s->last.leds;
    out->mode = (int32_t)a->mode;
    out->run = (int32_t)a->logic.run;
    out->stop = (int32_t)a->logic.stop;
    out->refused = (int32_t)a->out.refused;
    out->steer = a->steer;
    out->err = a->err;
    out->kp = a->kp;
    out->kd = a->kd;
    out->thr = a->out.thr;
    out->cam_rate_hz = a->cam_rate_hz;
    out->cam_fresh = a->cam_seen && (uint32_t)(now_ms - a->cam_last_ms) <= CAM_TIMEOUT_MS;
    out->line_ok = a->have_valid && (uint32_t)(now_ms - a->cam_valid_ms) <= CAM_LINE_LOST_MS;
    out->n_ok = (int32_t)a->parser.n_ok;
    out->n_bad_cs = (int32_t)a->parser.n_bad_cs;
    out->n_bad_fmt = (int32_t)a->parser.n_bad_fmt;
    out->n_unknown = (int32_t)a->parser.n_unknown;
    out->seq_gaps = (int32_t)a->cam_seq_gaps;
    out->off0 = a->cam_msg.off[0];
    out->off1 = a->cam_msg.off[1];
    out->off2 = a->cam_msg.off[2];
    out->flags = a->cam_msg.flags;
    out->quality = a->cam_msg.quality;
    out->p_term = a->pd.p_term;
    out->d_term = a->pd.d_term;
}

/* Kp/Kd fest vorgeben (Wert < 0 = wieder Firmware-Verhalten) */
SIM_API void sim_set_override(int h, float kp, float kd)
{
    SimInst *s = get(h);
    if (s)
    {
        s->app.kp_override = kp;
        s->app.kd_override = kd;
    }
}

static int take(char *src, int *n, char *buf, int cap)
{
    int i, k = *n;
    if (k > cap - 1)
    {
        k = cap - 1;
    }
    for (i = 0; i < k; i++)
    {
        buf[i] = src[i];
    }
    buf[k] = 0;
    for (i = k; i < *n; i++) /* Rest nach vorne schieben */
    {
        src[i - k] = src[i];
    }
    *n -= k;
    return k;
}

/* Poti-Belegung: 1 = wie auf dem Auto seit 3.0 (Werte von der Kamera, Potis nach P1/P2 mit DIP4, Gas aus den
   Werten mit Kurventempo), 0 = alte Belegung der Simulation (Poti 1 = Gas, Poti 2 = Kp), so startet jede Instanz */
SIM_API void sim_set_poti_lenkung(int h, int an)
{
    SimInst *s = get(h);
    if (s)
    {
        s->app.poti_lenkung = an != 0;
    }
}

/* Lenk-Glaettung fest vorgeben (s von gerade bis voll, Wert < 0 = wieder Firmware-Verhalten) */
SIM_API void sim_set_glaett(int h, float s_voll)
{
    SimInst *s = get(h);
    if (s)
    {
        s->app.glaett_override = s_voll;
    }
}

/* Zeichen K64 -> Kamera abholen */
SIM_API int sim_take_tx(int h, char *buf, int cap)
{
    SimInst *s = get(h);
    if (!s || cap <= 0)
    {
        return 0;
    }
    return take(s->tx, &s->tx_n, buf, cap);
}

/* Log-Text abholen */
SIM_API int sim_take_log(int h, char *buf, int cap)
{
    SimInst *s = get(h);
    if (!s || cap <= 0)
    {
        return 0;
    }
    return take(s->log, &s->log_n, buf, cap);
}

SIM_API void sim_get_config(SimConfig *c)
{
    c->servo_center = SERVO_CENTER_US;
    c->servo_left = SERVO_LEFT_US;
    c->servo_right = SERVO_RIGHT_US;
    c->servo_abs_min = SERVO_ABS_MIN_US;
    c->servo_abs_max = SERVO_ABS_MAX_US;
    c->esc_neutral = ESC_NEUTRAL_US;
    c->esc_fwd_sign = ESC_FWD_SIGN;
    c->esc_fwd_start = ESC_FWD_START_US;
    c->esc_fwd_max = ESC_FWD_MAX_US;
    c->esc_arm_ms = ESC_ARM_MS;
    c->esc_ramp_per_s = (float)ESC_RAMP_US_PER_S / (float)(ESC_FWD_MAX_US - ESC_FWD_START_US);
    c->pwm_freq_hz = PWM_FREQ_HZ;
    c->cam_baud = CAM_BAUD;
    c->cam_timeout_ms = CAM_TIMEOUT_MS;
    c->cam_line_lost_ms = CAM_LINE_LOST_MS;
    c->kp = CTRL_KP;
    c->kd = CTRL_KD;
    c->d_filter_hz = CTRL_D_FILTER_HZ;
    c->w_near = CTRL_W_NEAR;
    c->w_mid = CTRL_W_MID;
    c->w_far = CTRL_W_FAR;
    c->err_scale = CTRL_ERR_SCALE;
    c->tune_with_pot2 = CTRL_TUNE_WITH_POT2;
    c->start_delay_ms = START_DELAY_MS;
    c->loop_period_ms = LOOP_PERIOD_MS;
    c->status_period_ms = STATUS_PERIOD_MS;
    c->glaett_s = LENK_GLAETT_S;
    c->glaett_max_s = LENK_GLAETT_MAX_S;
}
