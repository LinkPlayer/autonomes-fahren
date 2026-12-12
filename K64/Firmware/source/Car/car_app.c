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
}

/* ---------------------------------------------------------------------- */
/* Neue Nachricht von der Kamera: Regler rechnen                            */
static void on_cam_msg(CarApp *a, const CamMsg *m, uint32_t now)
{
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
        a->err = logic_cam_error(m);
        a->steer = pd_update(&a->pd, a->err, dt);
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
    sb_str(&b, " Kp=");
    sb_float(&b, a->kp, 2);
    sb_str(&b, " Kd=");
    sb_float(&b, a->kd, 3);
    sb_str(&b, " Glaett=");
    sb_float(&b, a->glaett_s, 2);
    sb_char(&b, 's');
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

    /* Reglerparameter (Potis im Modus FAHREN und LENKTEST) */
    a->kp = CTRL_KP;
    a->kd = CTRL_KD;
    a->glaett_s = LENK_GLAETT_S;
    if (a->poti_lenkung && (a->mode == MODE_FAHREN || a->mode == MODE_LENKTEST))
    {
        /* 08.12.: Poti 1 = Kp, Poti 2 = Kd, Geschwindigkeit fest (siehe POTI_LENKUNG) */
        a->kp_poti = CTRL_KP * logic_tune_factor(io->pot1);
        a->kd_poti = CTRL_KD * logic_kd_factor(io->pot2);
        a->kp = a->kp_poti;
        a->kd = a->kd_poti;
        a->glaett_s = io->dip[3] ? LENK_GLAETT_DIP4_S : LENK_GLAETT_S;
    }
#if CTRL_TUNE_WITH_POT2
    else if (a->mode == MODE_FAHREN || a->mode == MODE_LENKTEST)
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
    /* Gas: bei POTI_LENKUNG in FAHREN fest (Poti 1 verstellt dann Kp), sonst Poti 1 */
    in.pot1 = (a->poti_lenkung && a->mode == MODE_FAHREN) ? logic_gas_fest_pot() : io->pot1;
    in.pot2 = io->pot2;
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
            (uint16_t)(a->kd * 1000.0f + 0.5f), (uint16_t)(a->glaett_s * 1000.0f + 0.5f));
    }
    /* Statuszeile ins Log */
    if ((uint32_t)(now - a->t_log) >= LOG_PERIOD_MS)
    {
        a->t_log = now;
        log_status(a, now, servo_us, esc_us);
    }
}
