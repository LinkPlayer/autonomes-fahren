/*
 * car_logic.c - siehe car_logic.h
 */
#include "car_logic.h"
#include "car_config.h"

/* --- Pruefung der Einstellwerte beim Uebersetzen ------------------------- */
#if (ESC_FWD_START_US >= ESC_FWD_MAX_US)
#error "ESC_FWD_START_US muss kleiner als ESC_FWD_MAX_US sein"
#endif
#if (ESC_FWD_MAX_US > 500)
#error "ESC_FWD_MAX_US groesser als 500 us ist nicht erlaubt"
#endif
#if (POTI_GAS_MAX_US <= ESC_FWD_START_US) || (POTI_GAS_MAX_US > ESC_FWD_MAX_US)
#error "POTI_GAS_MAX_US muss groesser als ESC_FWD_START_US und hoechstens ESC_FWD_MAX_US sein"
#endif
#if (ESC_FWD_SIGN != 1) && (ESC_FWD_SIGN != -1)
#error "ESC_FWD_SIGN muss +1 oder -1 sein"
#endif
#if POTI_LENKUNG && ((FAHR_GAS_FEST_US <= ESC_FWD_START_US) || (FAHR_GAS_FEST_US > POTI_GAS_MAX_US))
#error "FAHR_GAS_FEST_US muss groesser als ESC_FWD_START_US und hoechstens POTI_GAS_MAX_US sein"
#endif
#if (SERVO_LEFT_US < SERVO_ABS_MIN_US) || (SERVO_LEFT_US > SERVO_ABS_MAX_US) || \
    (SERVO_RIGHT_US < SERVO_ABS_MIN_US) || (SERVO_RIGHT_US > SERVO_ABS_MAX_US) ||  \
    (SERVO_CENTER_US < SERVO_ABS_MIN_US) || (SERVO_CENTER_US > SERVO_ABS_MAX_US)
#error "Servo-Werte liegen ausserhalb von SERVO_ABS_MIN_US..SERVO_ABS_MAX_US"
#endif

#define BTN_DEBOUNCE_N       3    /* 3 gleiche Abtastungen (30 ms) */
#define BTN_REPEAT_DELAY_MS  500
#define BTN_REPEAT_MS        100
#define POT_DEADZONE         0.03f
#define SWEEP_STEP_MS        1500

static float clampf(float v, float lo, float hi)
{
    if (!(v == v)) /* NaN */
    {
        return 0.0f;
    }
    if (v < lo)
    {
        return lo;
    }
    if (v > hi)
    {
        return hi;
    }
    return v;
}

static uint16_t round_us(float us, int32_t lo, int32_t hi)
{
    int32_t v = (int32_t)(us >= 0.0f ? us + 0.5f : us - 0.5f);
    if (v < lo)
    {
        v = lo;
    }
    if (v > hi)
    {
        v = hi;
    }
    return (uint16_t)v;
}

/* ------------------------------------------------------------------------ */
void button_update(Button *b, bool raw, uint32_t now_ms)
{
    b->pressed = false;
    b->repeat = false;
    if (raw != b->state)
    {
        b->cnt++;
        if (b->cnt >= BTN_DEBOUNCE_N)
        {
            b->state = raw;
            b->cnt = 0;
            if (raw)
            {
                b->pressed = true;
                b->t_next_rep = now_ms + BTN_REPEAT_DELAY_MS;
            }
        }
    }
    else
    {
        b->cnt = 0;
    }
    if (b->state && !b->pressed && (int32_t)(now_ms - b->t_next_rep) >= 0)
    {
        b->repeat = true;
        b->t_next_rep = now_ms + BTN_REPEAT_MS;
    }
}

/* ------------------------------------------------------------------------ */
float logic_glaett_from_pot(float pot)
{
    pot = clampf(pot, 0.0f, 1.0f);
    if (pot < 0.03f)
    {
        return 0.0f;                      /* Linksanschlag: aus */
    }
    return pot * LENK_GLAETT_MAX_S;
}

uint16_t logic_steer_to_us(float u)
{
    float us;
    u = clampf(u, -1.0f, 1.0f);
    if (u >= 0.0f)
    {
        us = (float)SERVO_CENTER_US + u * (float)(SERVO_RIGHT_US - SERVO_CENTER_US);
    }
    else
    {
        us = (float)SERVO_CENTER_US + (-u) * (float)(SERVO_LEFT_US - SERVO_CENTER_US);
    }
    return round_us(us, SERVO_ABS_MIN_US, SERVO_ABS_MAX_US);
}

uint16_t logic_thr_to_us(float thr)
{
    float d;
    if (!(thr > 0.0f)) /* auch NaN */
    {
        return ESC_NEUTRAL_US;
    }
    if (thr > 1.0f)
    {
        thr = 1.0f;
    }
    d = (float)ESC_FWD_START_US + thr * (float)(ESC_FWD_MAX_US - ESC_FWD_START_US);
    return round_us((float)ESC_NEUTRAL_US + (float)ESC_FWD_SIGN * d,
                    ESC_NEUTRAL_US - ESC_FWD_MAX_US, ESC_NEUTRAL_US + ESC_FWD_MAX_US);
}

float logic_cam_error(const CamMsg *m)
{
    float e = CTRL_W_NEAR * (float)m->off[0] + CTRL_W_MID * (float)m->off[1] +
              CTRL_W_FAR * (float)m->off[2];
    return clampf(e * CTRL_ERR_SCALE, -2.0f, 2.0f);
}

float logic_tune_factor(float pot)
{
    pot = clampf(pot, 0.0f, 1.0f);
    if (pot < 0.5f)
    {
        return 0.5f + pot;              /* 0.5 .. 1.0 */
    }
    return 1.0f + (pot - 0.5f) * 2.0f;  /* 1.0 .. 2.0 */
}

float logic_kd_factor(float pot)
{
    pot = clampf(pot, 0.0f, 1.0f);
    if (pot < POT_DEADZONE)
    {
        return 0.0f;                    /* Linksanschlag: kein D-Anteil */
    }
    return 2.0f * pot;                  /* Mitte 1.0, Rechtsanschlag 2.0 */
}

float logic_gas_fest_pot(void)
{
    /* Poti-1-Stellung, die nach logic_pot_gas() und logic_thr_to_us() genau
       ESC_NEUTRAL_US + FAHR_GAS_FEST_US ergibt */
    float thr = (float)(FAHR_GAS_FEST_US - ESC_FWD_START_US) / (float)(POTI_GAS_MAX_US - ESC_FWD_START_US);
    thr = clampf(thr, 0.0f, 1.0f);
    return POT_DEADZONE + thr * (1.0f - POT_DEADZONE);
}

float logic_pot_deadzone(float pot)
{
    pot = clampf(pot, 0.0f, 1.0f);
    if (pot < POT_DEADZONE)
    {
        return 0.0f;
    }
    return (pot - POT_DEADZONE) / (1.0f - POT_DEADZONE);
}

float logic_pot_gas(float pot)
{
    return logic_pot_deadzone(pot) * (float)(POTI_GAS_MAX_US - ESC_FWD_START_US) /
           (float)(ESC_FWD_MAX_US - ESC_FWD_START_US);
}

CarMode logic_mode_from_dip(bool dip2, bool dip3)
{
    return (CarMode)((dip2 ? 1 : 0) | (dip3 ? 2 : 0));
}

const char *logic_mode_name(CarMode m)
{
    switch (m)
    {
    case MODE_FAHREN:
        return "FAHREN";
    case MODE_SERVO_KAL:
        return "SERVO-KAL";
    case MODE_LENKTEST:
        return "LENKTEST";
    case MODE_MESSFAHRT:
        return "MESSFAHRT";
    default:
        return "?";
    }
}

const char *logic_run_name(RunState r)
{
    switch (r)
    {
    case RUN_ARMING:
        return "STARTPHASE";
    case RUN_READY:
        return "BEREIT";
    case RUN_COUNTDOWN:
        return "COUNTDOWN";
    case RUN_DRIVING:
        return "FAEHRT";
    default:
        return "?";
    }
}

const char *logic_stop_name(StopReason s)
{
    switch (s)
    {
    case STOP_NONE:
        return "-";
    case STOP_BUTTON:
        return "Taster";
    case STOP_MOTOR_OFF:
        return "Motor nicht freigegeben (DIP1 aus)";
    case STOP_CAM_TIMEOUT:
        return "keine Nachrichten von der Kamera";
    case STOP_LINE_LOST:
        return "Kamera sieht keine Linie";
    case STOP_MODE_CHANGE:
        return "Betriebsart gewechselt";
    case STOP_FINISH:
        return "Ziel";
    case STOP_MESS_ENDE:
        return "Messfahrt zu Ende";
    default:
        return "?";
    }
}

/* ------------------------------------------------------------------------ */
void logic_init(Logic *L, uint32_t now_ms)
{
    L->t_boot = now_ms;
    L->t_state = now_ms;
    L->t_last = now_ms;
    L->mode = MODE_NONE;
    L->run = RUN_ARMING;
    L->stop = STOP_NONE;
    L->thr = 0.0f;
    L->kal_us = SERVO_CENTER_US;
    L->servo_f = (float)SERVO_CENTER_US;
}

static void set_run(Logic *L, LogicOut *out, RunState r, StopReason why, uint32_t now)
{
    L->run = r;
    L->stop = why;
    L->t_state = now;
    out->event = true;
}

void logic_step(Logic *L, const LogicIn *in, LogicOut *out)
{
    const uint32_t now = in->now_ms;
    float dt = (float)(uint32_t)(now - L->t_last) * 0.001f;
    bool uses_motor, needs_cam;
    int32_t servo = SERVO_CENTER_US;
    bool blink_slow = ((now / 500u) & 1u) != 0u;
    bool blink_mid = ((now / 250u) & 1u) != 0u;
    bool blink_fast = ((now / 100u) & 1u) != 0u;
    uint8_t leds = 0;

    if (dt > 0.1f)
    {
        dt = 0.1f;
    }
    L->t_last = now;
    out->event = false;
    out->refused = STOP_NONE;

    /* --- Betriebsart gewechselt? ---------------------------------------- */
    if (in->mode != L->mode)
    {
        bool was_moving = (L->run == RUN_DRIVING || L->run == RUN_COUNTDOWN);
        L->mode = in->mode;
        L->thr = 0.0f;
        L->kal_us = SERVO_CENTER_US;
        L->t_state = now;
        if (L->run != RUN_ARMING)
        {
            L->run = RUN_READY;
            L->stop = was_moving ? STOP_MODE_CHANGE : STOP_NONE;
        }
        out->event = true;
    }

    /* --- Startphase: Fahrtregler muss eine Weile NEUTRAL sehen ----------- */
    if (L->run == RUN_ARMING && (uint32_t)(now - L->t_boot) >= ESC_ARM_MS)
    {
        set_run(L, out, RUN_READY, STOP_NONE, now);
    }

    uses_motor = (L->mode == MODE_FAHREN || L->mode == MODE_MESSFAHRT);
    needs_cam = (L->mode == MODE_FAHREN);

    /* --- Lenkung je nach Betriebsart --------------------------------------- */
    switch (L->mode)
    {
    case MODE_FAHREN:
        /* Nur waehrend der Fahrt lenken. Im Stand (Startphase, BEREIT, Countdown, nach einem
           Stopp) stehen die Raeder gerade, sonst zappelt die Lenkung, wenn man das Auto
           hochhebt (Dylan 04.12.). */
        servo = (L->run == RUN_DRIVING && in->cam_fresh) ? logic_steer_to_us(in->steer_cmd)
                                                         : SERVO_CENTER_US;
        break;
    case MODE_LENKTEST:
        servo = in->cam_fresh ? logic_steer_to_us(in->steer_cmd) : SERVO_CENTER_US;
        break;
    case MODE_SERVO_KAL:
        if (!in->dip4)
        {
            if (in->sw1_pressed || in->sw1_repeat)
            {
                L->kal_us += SERVO_KAL_STEP_US;
            }
            if (in->sw2_pressed || in->sw2_repeat)
            {
                L->kal_us -= SERVO_KAL_STEP_US;
            }
            if (L->kal_us < SERVO_ABS_MIN_US)
            {
                L->kal_us = SERVO_ABS_MIN_US;
            }
            if (L->kal_us > SERVO_ABS_MAX_US)
            {
                L->kal_us = SERVO_ABS_MAX_US;
            }
            servo = L->kal_us;
        }
        else
        {
            /* Schwenk-Test mit den eingestellten Werten: links, mitte, rechts, mitte */
            uint32_t idx = ((uint32_t)(now - L->t_state) / SWEEP_STEP_MS) % 4u;
            servo = (idx == 0u) ? SERVO_LEFT_US : (idx == 2u) ? SERVO_RIGHT_US : SERVO_CENTER_US;
        }
        break;
    case MODE_MESSFAHRT:
        /* fester Lenkwert von Poti 2, auch im Stand: so sieht man vor dem Start, wie es lenkt */
        servo = logic_steer_to_us(in->mess_lenkung);
        break;
    default:
        servo = SERVO_CENTER_US;
        break;
    }

    /* --- Start / Stopp ---------------------------------------------------- */
    if (uses_motor && L->run != RUN_ARMING)
    {
        if (L->run == RUN_READY)
        {
            bool gesperrt = L->stop != STOP_NONE && (uint32_t)(now - L->t_state) < START_SPERRE_MS;
            if (in->sw1_pressed && !gesperrt)
            {
                if (!in->motor_enable)
                {
                    out->refused = STOP_MOTOR_OFF;
                }
                else if (needs_cam && !in->cam_fresh)
                {
                    out->refused = STOP_CAM_TIMEOUT;
                }
                else if (needs_cam && !in->line_ok)
                {
                    out->refused = STOP_LINE_LOST;
                }
                else
                {
                    set_run(L, out, RUN_COUNTDOWN, STOP_NONE, now);
                }
            }
        }
        else /* COUNTDOWN oder DRIVING */
        {
            StopReason why = STOP_NONE;
            if (!in->motor_enable)
            {
                why = STOP_MOTOR_OFF;
            }
            else if (in->sw1_pressed || in->sw2_pressed)
            {
                why = STOP_BUTTON;
            }
            else if (needs_cam && !in->cam_fresh)
            {
                why = STOP_CAM_TIMEOUT;
            }
            else if (needs_cam && !in->line_ok)
            {
                why = STOP_LINE_LOST;
            }

            if (why == STOP_NONE && L->mode == MODE_MESSFAHRT && L->run == RUN_DRIVING && in->mess_ms > 0u &&
                (uint32_t)(now - L->t_state) >= in->mess_ms)
            {
                why = STOP_MESS_ENDE;
            }

            if (why != STOP_NONE)
            {
                set_run(L, out, RUN_READY, why, now);
            }
            else if (L->run == RUN_COUNTDOWN && (uint32_t)(now - L->t_state) >= START_DELAY_MS)
            {
                set_run(L, out, RUN_DRIVING, STOP_NONE, now);
            }
        }
    }

    /* --- Gas mit Rampe (nur hochwaerts begrenzt, runter sofort) ----------- */
    if (L->run == RUN_DRIVING)
    {
        float target = in->gas_direkt ? clampf(in->gas_thr, 0.0f, 1.0f) : logic_pot_gas(in->pot1);
        if (target > L->thr)
        {
            L->thr += dt * (float)ESC_RAMP_US_PER_S / (float)(ESC_FWD_MAX_US - ESC_FWD_START_US);
            if (L->thr > target)
            {
                L->thr = target;
            }
        }
        else
        {
            L->thr = target;
        }
    }
    else
    {
        L->thr = 0.0f;
    }

    /* --- Lenk-Glaettung: dem neuen Wert Stueckchen fuer Stueckchen naehern ----- */
    if ((L->mode == MODE_FAHREN || L->mode == MODE_LENKTEST) && in->glaett_s > 0.0f)
    {
        float voll = (float)(SERVO_LEFT_US - SERVO_CENTER_US);
        float rechts = (float)(SERVO_CENTER_US - SERVO_RIGHT_US);
        float schritt, diff;
        if (voll < 0.0f)
        {
            voll = -voll;
        }
        if (rechts < 0.0f)
        {
            rechts = -rechts;
        }
        if (rechts > voll)
        {
            voll = rechts;
        }
        schritt = voll * dt / in->glaett_s;   /* hoechstens so viel us in diesem Schritt */
        diff = (float)servo - L->servo_f;
        if (diff > schritt)
        {
            diff = schritt;
        }
        else if (diff < -schritt)
        {
            diff = -schritt;
        }
        L->servo_f += diff;
        servo = (int32_t)(L->servo_f + (L->servo_f >= 0.0f ? 0.5f : -0.5f));
    }
    else
    {
        L->servo_f = (float)servo;
    }
    out->servo_us = (uint16_t)servo;
    out->thr = L->thr;
    out->esc_us = (L->run == RUN_DRIVING) ? logic_thr_to_us(L->thr) : (uint16_t)ESC_NEUTRAL_US;

    /* --- LEDs ---------------------------------------------------------------
       LED1 Lebenszeichen: blinkt langsam, schnell = Startphase
       LED2 Kamera:        an = Linie erkannt, blinkt = Kamera sendet aber keine Linie
       LED3 Motor:         an = DIP1 an und Betriebsart mit Motor, blinkt schnell = Countdown
       LED4 Fahrt:         an = faehrt, blinkt = wurde gestoppt (Grund im RTT-Log) */
    if (L->run == RUN_ARMING ? blink_fast : blink_slow)
    {
        leds |= 0x01u;
    }
    if (in->cam_fresh && (in->line_ok || blink_mid))
    {
        leds |= 0x02u;
    }
    if (L->run == RUN_COUNTDOWN ? blink_fast : (uses_motor && in->motor_enable))
    {
        leds |= 0x04u;
    }
    if (L->run == RUN_DRIVING || (uses_motor && L->stop != STOP_NONE && blink_mid))
    {
        leds |= 0x08u;
    }
    out->leds = leds;
}
