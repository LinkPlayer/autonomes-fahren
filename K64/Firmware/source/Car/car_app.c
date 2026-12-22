/*
 * car_app.c - siehe car_app.h
 *
 * Enthaelt alles, was frueher in car_main.c zwischen "Eingaenge lesen" und
 * "Ausgaenge schreiben" stand: Kamera-Nachrichten -> PD-Regler, Bedienung,
 * Betriebsarten/Start/Stopp (car_logic), Statuszeile an die Kamera, Log.
 */
#include "car_app.h"
#include "car_config.h"
#include "car_fmt.h"

/* --- Pruefung der Einstellwerte beim Uebersetzen ------------------------- */
#if (FAHR_GAS_KURVE_US < ESC_FWD_START_US) || (FAHR_GAS_KURVE_US > ESC_FWD_MAX_US)
#error "FAHR_GAS_KURVE_US muss zwischen ESC_FWD_START_US und ESC_FWD_MAX_US liegen"
#endif
#if (FAHR_KRV_PRO_KM < PAR_KRV_MIN) || (FAHR_KRV_PRO_KM > PAR_KRV_MAX)
#error "FAHR_KRV_PRO_KM muss zwischen PAR_KRV_MIN und PAR_KRV_MAX liegen"
#endif
#if (MESSFAHRT_MS < PAR_MESS_MS_MIN) || (MESSFAHRT_MS > PAR_MESS_MS_MAX)
#error "MESSFAHRT_MS muss zwischen PAR_MESS_MS_MIN und PAR_MESS_MS_MAX liegen"
#endif
#if (LENK_VERSATZ_US < -LENK_VERSATZ_MAX_US) || (LENK_VERSATZ_US > LENK_VERSATZ_MAX_US)
#error "LENK_VERSATZ_US muss zwischen -LENK_VERSATZ_MAX_US und LENK_VERSATZ_MAX_US liegen"
#endif
#if (POTI1_STANDARD < 0) || (POTI1_STANDARD > 5) || (POTI2_STANDARD < 0) || (POTI2_STANDARD > 5)
#error "POTI1_STANDARD und POTI2_STANDARD: 0..5"
#endif

/* ---------------------------------------------------------------------- */
uint16_t car_app_clamp_servo(uint16_t us)
{
    if (us < SERVO_ABS_MIN_US)
    {
        us = SERVO_ABS_MIN_US;
    }
    if (us > SERVO_ABS_MAX_US)
    {
        us = SERVO_ABS_MAX_US;
    }
    return us;
}

uint16_t car_app_clamp_esc(uint16_t us)
{
    if (us < ESC_NEUTRAL_US - ESC_FWD_MAX_US)
    {
        us = ESC_NEUTRAL_US - ESC_FWD_MAX_US;
    }
    if (us > ESC_NEUTRAL_US + ESC_FWD_MAX_US)
    {
        us = ESC_NEUTRAL_US + ESC_FWD_MAX_US;
    }
    return us;
}

/* ---------------------------------------------------------------------- */
void car_app_log(CarApp *a, uint32_t now_ms, const char *text)
{
    if (a->log_fn)
    {
        a->log_fn(a->log_ctx, now_ms, text);
    }
}

static void log_event(CarApp *a, uint32_t now, const char *s1, const char *s2)
{
    char buf[120];
    StrBuf b;
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, s1);
    sb_str(&b, s2);
    car_app_log(a, now, buf);
}

/* ---------------------------------------------------------------------- */
/* Einstellwerte (seit 3.0)                                                 */
static const char *const PAR_NAMEN[PAR_ANZAHL] = {"KP", "KD", "GL", "GAS", "GASK", "KRV",
                                                  "WN", "WM", "WF", "P1", "P2", "MESS",
                                                  "PP", "DREH", "VOR", "TEMPO", "LV"};

const char *car_app_par_name(int nr)
{
    return (nr >= 0 && nr < PAR_ANZAHL) ? PAR_NAMEN[nr] : "?";
}

void car_app_par_grenzen(int nr, int32_t *lo, int32_t *hi)
{
    switch (nr)
    {
    case PAR_KP:
        *lo = 0;
        *hi = PAR_KP_X100_MAX;
        break;
    case PAR_KD:
        *lo = 0;
        *hi = PAR_KD_MS_MAX;
        break;
    case PAR_GL:
        *lo = 0;
        *hi = (int32_t)(LENK_GLAETT_MAX_S * 1000.0f + 0.5f);
        break;
    case PAR_GAS:
        *lo = ESC_FWD_START_US + 1;
        *hi = ESC_FWD_MAX_US;
        break;
    case PAR_GASK:
        *lo = ESC_FWD_START_US;
        *hi = ESC_FWD_MAX_US;
        break;
    case PAR_KRV:
        *lo = PAR_KRV_MIN;
        *hi = PAR_KRV_MAX;
        break;
    case PAR_WN:
    case PAR_WM:
    case PAR_WF:
        *lo = 0;
        *hi = 100;
        break;
    case PAR_P1:
    case PAR_P2:
        *lo = POTI_NICHTS;
        *hi = POTI_GASK;
        break;
    case PAR_MESS:
        *lo = PAR_MESS_MS_MIN;
        *hi = PAR_MESS_MS_MAX;
        break;
    case PAR_PP: /* dazu: 1 .. PP_ZIEL_MIN_MM - 1 geht nicht (car_app_par_setzen) */
        *lo = 0;
        *hi = PP_ZIEL_MAX_MM;
        break;
    case PAR_DREH:
        *lo = 0;
        *hi = PP_DREH_MAX_MM;
        break;
    case PAR_VOR:
        *lo = 0;
        *hi = PP_VORAUS_MAX_MS;
        break;
    case PAR_TEMPO:
        *lo = 0;
        *hi = PP_TEMPO_MAX_MM_S;
        break;
    case PAR_LV:
        *lo = -LENK_VERSATZ_MAX_US;
        *hi = LENK_VERSATZ_MAX_US;
        break;
    default:
        *lo = 0;
        *hi = -1;
        break;
    }
}

static void par_standard(CarApp *a)
{
    a->par[PAR_KP] = (int32_t)(CTRL_KP * 100.0f + 0.5f);
    a->par[PAR_KD] = (int32_t)(CTRL_KD * 1000.0f + 0.5f);
    a->par[PAR_GL] = (int32_t)(LENK_GLAETT_S * 1000.0f + 0.5f);
    a->par[PAR_GAS] = FAHR_GAS_FEST_US;
    a->par[PAR_GASK] = FAHR_GAS_KURVE_US;
    a->par[PAR_KRV] = FAHR_KRV_PRO_KM;
    a->par[PAR_WN] = (int32_t)(CTRL_W_NEAR * 100.0f + 0.5f);
    a->par[PAR_WM] = (int32_t)(CTRL_W_MID * 100.0f + 0.5f);
    a->par[PAR_WF] = (int32_t)(CTRL_W_FAR * 100.0f + 0.5f);
    a->par[PAR_P1] = POTI1_STANDARD;
    a->par[PAR_P2] = POTI2_STANDARD;
    a->par[PAR_MESS] = MESSFAHRT_MS;
    a->par[PAR_PP] = PP_ZIEL_MM;
    a->par[PAR_DREH] = PP_DREH_MM;
    a->par[PAR_VOR] = PP_VORAUS_MS;
    a->par[PAR_TEMPO] = PP_TEMPO_MM_S;
    a->par[PAR_LV] = LENK_VERSATZ_US;
}

int car_app_par_anzahl_kamera(const CarApp *a)
{
    int n = 0, i;
    for (i = 0; i < PAR_ANZAHL; i++)
    {
        n += (a->par_von_kamera >> i) & 1u;
    }
    return n;
}

static bool gleicher_name(const char *x, const char *y)
{
    while (*x && *x == *y)
    {
        x++;
        y++;
    }
    return *x == *y;
}

static void antwort_merken(CarApp *a, const char *name, int32_t wert, int status)
{
    char buf[40];
    int n = camproto_format_antwort(buf, (int)sizeof(buf), name, wert, (uint8_t)status);
    int i;
    if (a->antwort_len + n > CAR_APP_ANTWORT_MAX)
    {
        a->antwort_verloren++;
        return;
    }
    for (i = 0; i < n; i++)
    {
        a->antwort[a->antwort_len++] = buf[i];
    }
}

int car_app_par_setzen(CarApp *a, const char *name, int32_t wert, uint32_t now_ms)
{
    int nr, status;
    int32_t lo, hi;
    char buf[120];
    StrBuf b;
    for (nr = 0; nr < PAR_ANZAHL; nr++)
    {
        if (gleicher_name(name, PAR_NAMEN[nr]))
        {
            break;
        }
    }
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, "Kamera-Wert ");
    sb_str(&b, name);
    sb_str(&b, " = ");
    sb_int(&b, wert);
    if (nr >= PAR_ANZAHL)
    {
        sb_str(&b, ": unbekannt");
        car_app_log(a, now_ms, buf);
        antwort_merken(a, name, 0, CAMPROTO_Q_NAME);
        return CAMPROTO_Q_NAME;
    }
    car_app_par_grenzen(nr, &lo, &hi);
    if (nr == PAR_PP && wert > 0)
    {
        lo = PP_ZIEL_MIN_MM; /* 0 = PD-Regler, sonst nicht zu nah */
    }
    if (wert < lo || wert > hi)
    {
        status = CAMPROTO_Q_GRENZE;
        sb_str(&b, ": abgelehnt, erlaubt ");
        sb_int(&b, lo);
        sb_str(&b, "..");
        sb_int(&b, hi);
        car_app_log(a, now_ms, buf);
    }
    else if (a->logic.run == RUN_COUNTDOWN || a->logic.run == RUN_DRIVING)
    {
        status = CAMPROTO_Q_FAEHRT;
        sb_str(&b, ": nicht uebernommen, das Auto faehrt");
        car_app_log(a, now_ms, buf);
    }
    else
    {
        status = CAMPROTO_Q_OK;
        if (!((a->par_von_kamera >> nr) & 1u) || a->par[nr] != wert)
        {
            sb_str(&b, " (vorher ");
            sb_int(&b, a->par[nr]);
            sb_str(&b, ((a->par_von_kamera >> nr) & 1u) ? ")" : " aus car_config.h)");
            car_app_log(a, now_ms, buf);
        }
        a->par[nr] = wert;
        a->par_von_kamera |= 1u << nr;
    }
    antwort_merken(a, name, a->par[nr], status);
    return status;
}

/* Fehler aus nah/mitte/fern mit den Gewichten. Ohne Kamera-Gewichte genau wie bisher
   (logic_cam_error mit den Gewichten aus car_config.h). */
static float cam_fehler(const CarApp *a, const CamMsg *m)
{
    const uint32_t w_bits = (1u << PAR_WN) | (1u << PAR_WM) | (1u << PAR_WF);
    int32_t s = a->par[PAR_WN] + a->par[PAR_WM] + a->par[PAR_WF];
    float e;
    if ((a->par_von_kamera & w_bits) == 0u || s <= 0)
    {
        return logic_cam_error(m);
    }
    e = ((float)a->par[PAR_WN] * (float)m->off[0] + (float)a->par[PAR_WM] * (float)m->off[1] +
         (float)a->par[PAR_WF] * (float)m->off[2]) / (float)s;
    e *= CTRL_ERR_SCALE;
    if (e > 2.0f)
    {
        e = 2.0f;
    }
    if (e < -2.0f)
    {
        e = -2.0f;
    }
    return e;
}

/* Pure Pursuit: Tempo (mm/s) aus dem Gas, das der Fahrtregler gerade bekommt. TEMPO gilt bei GAS,
   dazwischen linear ab PP_GAS_STEHT_US. Motor aus = 0 (dann wird auch nichts vorausgerechnet). */
static float pp_tempo(const CarApp *a)
{
    float ist = (float)(((int32_t)a->out.esc_us - ESC_NEUTRAL_US) * ESC_FWD_SIGN);
    float voll = (float)(a->par[PAR_GAS] - PP_GAS_STEHT_US);
    float v;
    if (ist <= (float)PP_GAS_STEHT_US || voll <= 0.0f)
    {
        return 0.0f;
    }
    v = (float)a->par[PAR_TEMPO] * (ist - (float)PP_GAS_STEHT_US) / voll;
    return (v > (float)PP_TEMPO_MAX_MM_S) ? (float)PP_TEMPO_MAX_MM_S : v;
}

/* Poti-Stellung auf einen Wert anwenden (P1/P2, nur mit DIP4 an) */
static void poti_anwenden(int32_t was, float pot, float *kp, float *kd, float *gl, float *gas, float *gask)
{
    switch (was)
    {
    case POTI_KP:
        *kp *= logic_tune_factor(pot);
        break;
    case POTI_KD:
        *kd *= logic_kd_factor(pot);
        break;
    case POTI_GL:
        *gl *= logic_kd_factor(pot);
        break;
    case POTI_GAS:
        *gas *= logic_tune_factor(pot);
        break;
    case POTI_GASK:
        *gask *= logic_tune_factor(pot);
        break;
    default:
        break;
    }
}

/* ---------------------------------------------------------------------- */
void car_app_init(CarApp *a, uint32_t now_ms, CarLogFn log_fn, void *log_ctx)
{
    /* alles auf 0 (ohne memset, damit kein libc noetig ist) */
    uint8_t *p = (uint8_t *)a;
    uint32_t i;
    for (i = 0; i < (uint32_t)sizeof(*a); i++)
    {
        p[i] = 0;
    }
    camproto_init(&a->parser);
    pd_init(&a->pd, CTRL_KP, CTRL_KD, CTRL_D_FILTER_HZ);
    pp_reset(&a->pp, (float)SERVO_CENTER_US);
    logic_init(&a->logic, now_ms);
    a->mode = MODE_NONE;
    a->kp = CTRL_KP;
    a->kd = CTRL_KD;
    a->kp_poti = CTRL_KP;
    a->kd_poti = CTRL_KD;
    a->glaett_s = LENK_GLAETT_S;
    a->poti_lenkung = (POTI_LENKUNG != 0);
    a->io.pot2 = 0.5f;
    a->last_run = RUN_ARMING;
    a->last_mode = MODE_NONE;
    a->out.servo_us = SERVO_CENTER_US;
    a->out.esc_us = ESC_NEUTRAL_US;
    a->log_fn = log_fn;
    a->log_ctx = log_ctx;
    a->kp_override = -1.0f;
    a->kd_override = -1.0f;
    a->glaett_override = -1.0f;
    par_standard(a);
    a->gas_us = (float)FAHR_GAS_FEST_US;
}

/* ---------------------------------------------------------------------- */
/* Neue Nachricht von der Kamera: Regler rechnen                            */
static void on_cam_msg(CarApp *a, const CamMsg *m, uint32_t now)
{
    if (m->type == 'P')
    {
        (void)car_app_par_setzen(a, m->name, m->wert, now);
        return;
    }
    if (a->cam_seen && (uint8_t)(a->cam_msg.seq + 1u) != m->seq)
    {
        a->cam_seq_gaps++;
    }
    a->cam_seen = true;
    a->cam_last_ms = now;
    a->cam_msg = *m;
    a->rate_cnt++;

    /* Start-/Ziellinie: steigende Flanke zaehlen, danach ZIEL_SPERRE_MS lang nicht mehr */
    {
        bool ziel = (m->flags & CAM_FLAG_FINISH) != 0u;
        if (ziel && !a->ziel_vorher &&
            (a->ziel_anzahl == 0u || (uint32_t)(now - a->ziel_ms) >= (uint32_t)ZIEL_SPERRE_MS))
        {
            char buf[80];
            StrBuf b;
            uint32_t runde_ms = now - a->ziel_ms;
            a->ziel_anzahl++;
            sb_init(&b, buf, sizeof(buf));
            sb_str(&b, "Start-/Ziellinie Nr. ");
            sb_int(&b, (int32_t)a->ziel_anzahl);
            if (a->ziel_anzahl > 1u)
            {
                sb_str(&b, " (seit der letzten ");
                sb_fix(&b, (int32_t)(runde_ms / 10u), 2);
                sb_str(&b, " s)");
            }
            car_app_log(a, now, buf);
            a->ziel_ms = now;
        }
        a->ziel_vorher = ziel;
    }

    if (m->flags & CAM_FLAG_VALID)
    {
        float dt = 0.02f;
        if (a->have_valid)
        {
            uint32_t gap = now - a->cam_valid_ms;
            if (gap > CAM_LINE_LOST_MS)
            {
                pd_reset(&a->pd); /* nach laengerer Pause: D-Anteil nicht aus altem Wert */
            }
            else
            {
                dt = (float)gap * 0.001f;
            }
        }
        a->err = cam_fehler(a, m);
        if (a->par[PAR_PP] > 0)
        {
            PpWerte w;
            w.ziel_mm = (float)a->par[PAR_PP];
            w.dreh_mm = (float)a->par[PAR_DREH];
            w.voraus_ms = (float)a->par[PAR_VOR];
            w.tempo_mm_s = pp_tempo(a);
            a->steer = pp_lenken(&a->pp, m->off, &w);
            pd_reset(&a->pd);
        }
        else
        {
            a->steer = pd_update(&a->pd, a->err, dt);
        }
        a->kr = m->has_kr ? m->kr : 0;
        a->cam_valid_ms = now;
        a->have_valid = true;
    }
    /* ohne gueltige Linie: letzte Lenkung halten (bis CAM_LINE_LOST_MS -> Stopp) */
}

void car_app_rx_char(CarApp *a, char c, uint32_t now_ms)
{
    CamMsg msg;
    if (camproto_feed(&a->parser, c, &msg))
    {
        on_cam_msg(a, &msg, now_ms);
    }
}

/* ---------------------------------------------------------------------- */
static void log_status(CarApp *a, uint32_t now, uint16_t servo_us, uint16_t esc_us)
{
    char buf[200];
    StrBuf b;
    bool fresh = a->cam_seen && (uint32_t)(now - a->cam_last_ms) <= CAM_TIMEOUT_MS;
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, logic_mode_name(a->mode));
    sb_char(&b, ' ');
    sb_str(&b, logic_run_name(a->logic.run));
    sb_str(&b, " | Kamera ");
    if (fresh)
    {
        sb_int(&b, a->cam_rate_hz);
        sb_str(&b, "Hz ");
        sb_str(&b, (a->cam_msg.flags & CAM_FLAG_VALID) ? "Linie " : "KEINE-Linie ");
        sb_int(&b, a->cam_msg.off[0]);
        sb_char(&b, '/');
        sb_int(&b, a->cam_msg.off[1]);
        sb_char(&b, '/');
        sb_int(&b, a->cam_msg.off[2]);
    }
    else
    {
        sb_str(&b, "fehlt");
    }
    sb_str(&b, " | e=");
    sb_float(&b, a->err, 3);
    sb_str(&b, " u=");
    sb_float(&b, a->steer, 3);
    sb_str(&b, " | Servo ");
    sb_int(&b, servo_us);
    sb_str(&b, " ESC ");
    sb_int(&b, esc_us);
    sb_str(&b, " | P1=");
    sb_float(&b, a->io.pot1, 2);
    sb_str(&b, " P2=");
    sb_float(&b, a->io.pot2, 2);
    if (a->par[PAR_PP] > 0)
    {
        sb_str(&b, " PP=");
        sb_int(&b, a->par[PAR_PP]);
        sb_str(&b, "mm");
    }
    else
    {
        sb_str(&b, " Kp=");
        sb_float(&b, a->kp, 2);
        sb_str(&b, " Kd=");
        sb_float(&b, a->kd, 3);
    }
    sb_str(&b, " Glaett=");
    sb_float(&b, a->glaett_s, 2);
    sb_char(&b, 's');
    if (a->mode == MODE_FAHREN)
    {
        sb_str(&b, " Gas=");
        sb_int(&b, (int32_t)(a->gas_us + 0.5f));
        sb_str(&b, " kr=");
        sb_int(&b, a->kr);
    }
    sb_str(&b, " | Ub=");
    sb_float(&b, a->io.vbat, 1);
    sb_char(&b, 'V');
    car_app_log(a, now, buf);
}

/* ---------------------------------------------------------------------- */
/* 100-Hz-Takt                                                             */
void car_app_tick(CarApp *a, uint32_t now, const CarInputs *io, CarAppOut *out)
{
    LogicIn in;
    float f;
    uint16_t servo_us, esc_us;

    out->status_len = 0;

    /* Eingaenge */
    a->io = *io;
    button_update(&a->sw1, io->sw1, now);
    button_update(&a->sw2, io->sw2, now);
    a->mode = logic_mode_from_dip(io->dip[1], io->dip[2]);

    /* Reglerparameter und Gas */
    if (a->poti_lenkung)
    {
        /* 3.0: Werte aus car_config.h oder von der Kamera ($P); mit DIP4 an verstellen die Potis
           den Wert, der unter P1 bzw. P2 steht (Mitte = Wert). */
        float kp = (float)a->par[PAR_KP] / 100.0f;
        float kd = (float)a->par[PAR_KD] / 1000.0f;
        float gl = (float)a->par[PAR_GL] / 1000.0f;
        float gas = (float)a->par[PAR_GAS];
        float gask = (float)a->par[PAR_GASK];
        float k, anteil;
        if (io->dip[3] && (a->mode == MODE_FAHREN || a->mode == MODE_LENKTEST))
        {
            float gas_max = (gas > (float)POTI_GAS_MAX_US) ? gas : (float)POTI_GAS_MAX_US;
            poti_anwenden(a->par[PAR_P1], io->pot1, &kp, &kd, &gl, &gas, &gask);
            poti_anwenden(a->par[PAR_P2], io->pot2, &kp, &kd, &gl, &gas, &gask);
            if (gas > gas_max) /* mit dem Poti hoechstens POTI_GAS_MAX_US oder das, was die Kamera verlangt */
            {
                gas = gas_max;
            }
        }
        if (gl > LENK_GLAETT_MAX_S)
        {
            gl = LENK_GLAETT_MAX_S;
        }
        if (gas > (float)ESC_FWD_MAX_US)
        {
            gas = (float)ESC_FWD_MAX_US;
        }
        if (gask > gas)
        {
            gask = gas;
        }
        /* Kurventempo: weniger Gas, je staerker die Kamera die Spur voraus gekruemmt sieht */
        k = (float)(a->kr < 0 ? -a->kr : a->kr);
        anteil = k / (float)a->par[PAR_KRV];
        if (anteil > 1.0f)
        {
            anteil = 1.0f;
        }
        a->gas_us = gas - (gas - gask) * anteil;
        a->kp = kp;
        a->kd = kd;
        a->glaett_s = gl;
    }
    else
    {
        /* alte Belegung (Simulation): Poti 1 = Gas, Poti 2 = Kp bzw. mit DIP4 an Kd */
        a->kp = CTRL_KP;
        a->kd = CTRL_KD;
        a->glaett_s = LENK_GLAETT_S;
#if CTRL_TUNE_WITH_POT2
        if (a->mode == MODE_FAHREN || a->mode == MODE_LENKTEST)
        {
            f = logic_tune_factor(io->pot2);
            if (io->dip[3])
            {
                /* DIP4 an: Kp bleibt wie zuletzt mit DIP4 aus eingestellt */
#if CTRL_POT2_DIP4 == 2
                a->glaett_s = logic_glaett_from_pot(io->pot2);
#else
                a->kd_poti = CTRL_KD * f;
#endif
            }
            else
            {
                a->kp_poti = CTRL_KP * f;
            }
            a->kp = a->kp_poti;
            a->kd = a->kd_poti;
        }
#else
        (void)f;
#endif
    }
    if (a->kp_override >= 0.0f)
    {
        a->kp = a->kp_override;
    }
    if (a->kd_override >= 0.0f)
    {
        a->kd = a->kd_override;
    }
    if (a->glaett_override >= 0.0f)
    {
        a->glaett_s = a->glaett_override;
    }
    a->pd.kp = a->kp;
    a->pd.kd = a->kd;

    /* Logik */
    in.now_ms = now;
    in.mode = a->mode;
    in.motor_enable = io->dip[0];
    in.dip4 = io->dip[3];
    in.sw1_pressed = a->sw1.pressed;
    in.sw1_repeat = a->sw1.repeat;
    in.sw2_pressed = a->sw2.pressed;
    in.sw2_repeat = a->sw2.repeat;
    /* Gas: 3.0 in FAHREN aus den Werten (mit Kurventempo), sonst Poti 1 (MESSFAHRT, Simulation) */
    in.pot1 = io->pot1;
    in.pot2 = io->pot2;
    in.gas_direkt = a->poti_lenkung && a->mode == MODE_FAHREN;
    in.gas_thr = (a->gas_us - (float)ESC_FWD_START_US) / (float)(ESC_FWD_MAX_US - ESC_FWD_START_US);
    if (!(in.gas_thr > 0.0f))
    {
        in.gas_thr = 0.0f;
    }
    /* MESSFAHRT: Poti 2 = Lenkung (Mitte gerade), feste Dauer */
    in.mess_lenkung = (io->pot2 - 0.5f) * 2.0f;
    if (in.mess_lenkung < MESS_LENK_TOTZONE && in.mess_lenkung > -MESS_LENK_TOTZONE)
    {
        in.mess_lenkung = 0.0f;
    }
    in.mess_ms = (uint32_t)a->par[PAR_MESS];
    in.cam_fresh = a->cam_seen && (uint32_t)(now - a->cam_last_ms) <= CAM_TIMEOUT_MS;
    in.line_ok = a->have_valid && (uint32_t)(now - a->cam_valid_ms) <= CAM_LINE_LOST_MS;
    in.steer_cmd = a->steer;
    in.glaett_s = a->glaett_s;
    logic_step(&a->logic, &in, &a->out);

    /* Ausgaenge (gleiche Grenzen wie car_pwm.c) */
    servo_us = car_app_clamp_servo(a->out.servo_us);
    esc_us = car_app_clamp_esc(a->out.esc_us);
    out->servo_us = servo_us;
    out->esc_us = esc_us;
    out->leds = a->out.leds;
    a->pp.versatz_us = (float)a->par[PAR_LV];
    pp_takt(&a->pp, (float)servo_us); /* Pure Pursuit merkt sich, wie gelenkt wurde */

    /* Ereignisse ins Log */
    if (a->mode != a->last_mode)
    {
        log_event(a, now, "Betriebsart: ", logic_mode_name(a->mode));
        a->last_mode = a->mode;
    }
    if (a->logic.run != a->last_run)
    {
        if (a->logic.run == RUN_READY && a->logic.stop != STOP_NONE)
        {
            log_event(a, now, "STOPP: ", logic_stop_name(a->logic.stop));
        }
        else if (a->logic.run == RUN_READY && a->last_run == RUN_ARMING)
        {
            car_app_log(a, now, "Startphase vorbei, Fahrtregler bereit");
        }
        else if (a->logic.run == RUN_COUNTDOWN)
        {
            car_app_log(a, now, "Start gedrueckt -> Countdown");
        }
        else if (a->logic.run == RUN_DRIVING && a->mode == MODE_MESSFAHRT)
        {
            char buf[100];
            StrBuf b;
            sb_init(&b, buf, sizeof(buf));
            sb_str(&b, "MESSFAHRT: Servo ");
            sb_int(&b, a->out.servo_us);
            sb_str(&b, " us, Poti 1 = ");
            sb_float(&b, io->pot1, 2);
            sb_str(&b, ", ");
            sb_int(&b, a->par[PAR_MESS]);
            sb_str(&b, " ms");
            car_app_log(a, now, buf);
        }
        else if (a->logic.run == RUN_DRIVING)
        {
            car_app_log(a, now, "FAEHRT");
        }
        a->last_run = a->logic.run;
    }
    if (a->out.refused != STOP_NONE)
    {
        log_event(a, now, "Start nicht moeglich: ", logic_stop_name(a->out.refused));
    }
    if (a->mode == MODE_SERVO_KAL &&
        (a->sw1.pressed || a->sw1.repeat || a->sw2.pressed || a->sw2.repeat))
    {
        char buf[40];
        StrBuf b;
        sb_init(&b, buf, sizeof(buf));
        sb_str(&b, "Servo = ");
        sb_int(&b, servo_us);
        sb_str(&b, " us");
        car_app_log(a, now, buf);
    }

    /* Nachrichtenrate */
    if ((uint32_t)(now - a->t_rate) >= 1000u)
    {
        a->t_rate = now;
        a->cam_rate_hz = a->rate_cnt;
        a->rate_cnt = 0;
    }
    /* Akku */
    if (io->vbat > 5.0f && io->vbat < VBAT_WARN_V && !a->vbat_warned && now > 5000u)
    {
        car_app_log(a, now, "WARNUNG: Akkuspannung niedrig!");
        a->vbat_warned = true;
    }
    /* Status an die Kamera */
    if ((uint32_t)(now - a->t_status) >= STATUS_PERIOD_MS)
    {
        int32_t steer_pm = (int32_t)(a->steer * 1000.0f);
        a->t_status = now;
        out->status_len = camproto_format_status(
            out->status, CAR_APP_STATUS_MAX, a->status_seq++, (uint8_t)a->mode,
            (uint8_t)a->logic.run, (uint8_t)a->logic.stop, (int16_t)steer_pm, servo_us, esc_us,
            (uint16_t)(io->vbat * 100.0f), (uint16_t)(a->kp * 100.0f + 0.5f),
            (uint16_t)(a->kd * 1000.0f + 0.5f), (uint16_t)(a->glaett_s * 1000.0f + 0.5f),
            (uint16_t)car_app_par_anzahl_kamera(a));
    }
    /* Antworten auf $P an die Kamera (hinter der $S-Zeile) */
    if (a->antwort_len > 0 && out->status_len + a->antwort_len <= CAR_APP_STATUS_MAX)
    {
        int i;
        for (i = 0; i < a->antwort_len; i++)
        {
            out->status[out->status_len++] = a->antwort[i];
        }
        a->antwort_len = 0;
    }
    /* Statuszeile ins Log */
    if ((uint32_t)(now - a->t_log) >= LOG_PERIOD_MS)
    {
        a->t_log = now;
        log_status(a, now, servo_us, esc_us);
    }
}
