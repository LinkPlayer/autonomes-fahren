/*
 * car_main.c - Hauptprogramm des K64 (NXP Cup, Team HSD)
 *
 * Aufgaben des K64:  Kamera-Nachrichten empfangen -> PD-Lenkregler -> Servo,
 *                    Gas mit Rampe -> Fahrtregler, Not-Stopp, Bedienung, Log.
 * Aufgaben der Kamera: Bild auswerten, Versatz der Streckenmitte schicken.
 *
 * Bedienung (DIP-Schalter, Taster, LEDs): siehe Car/car_logic.h und ANLEITUNG_K64.md
 * Live-Log: SEGGER "J-Link RTT Viewer" (Teil des J-Link Software Pack).
 */
#include "MK64F12.h"
#include "Utils/def.h"
#include "Modules/mCpu.h"

#include "Car/car_config.h"
#include "Car/car_time.h"
#include "Car/car_pwm.h"
#include "Car/car_io.h"
#include "Car/cam_uart.h"
#include "Car/camproto.h"
#include "Car/controller.h"
#include "Car/car_logic.h"
#include "Car/car_fmt.h"
#include "RTT/SEGGER_RTT.h"

#define FW_VERSION "v0.1 (2026-11-29)"

/* Alles, was man im Debugger beobachten moechte, liegt in g_car
   (MCUXpresso: Expressions-Ansicht -> g_car eintragen, Programm pausieren). */
typedef struct
{
    /* Kamera */
    CamMsg cam_msg;           /* letzte gueltige Nachricht */
    uint32_t cam_last_ms;     /* Zeitpunkt der letzten Nachricht */
    uint32_t cam_valid_ms;    /* Zeitpunkt der letzten Nachricht mit gueltiger Linie */
    bool cam_seen;
    bool have_valid;
    uint32_t cam_seq_gaps;    /* fehlende Nachrichten laut Zaehler */
    uint16_t cam_rate_hz;     /* Nachrichten pro Sekunde */
    float err;                /* Regelfehler -1..1 */
    float steer;              /* Lenkbefehl -1..1 */
    /* Bedienung */
    CarInputs io;
    CarMode mode;
    float kp, kd;
    /* Ausgaenge */
    LogicOut out;
    bool wdog_reset;
} CarState;

CarState g_car;

static CamParser s_parser;
static PdCtrl s_pd;
static Logic s_logic;
static Button s_sw1, s_sw2;
static uint16_t s_rate_cnt;
static uint8_t s_status_seq;

/* ---------------------------------------------------------------------- */
static void log_line(const char *text)
{
    char buf[160];
    StrBuf b;
    uint32_t t = car_millis();
    sb_init(&b, buf, sizeof(buf));
    sb_char(&b, '[');
    sb_fix(&b, (int32_t)(t / 10u), 2); /* Sekunden mit 2 Nachkommastellen */
    sb_str(&b, "] ");
    sb_str(&b, text);
    sb_str(&b, "\r\n");
    SEGGER_RTT_WriteString(0, buf);
}

static void log_event(const char *a, const char *b2)
{
    char buf[120];
    StrBuf b;
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, a);
    sb_str(&b, b2);
    log_line(buf);
}

/* ---------------------------------------------------------------------- */
/* Neue Nachricht von der Kamera: Regler rechnen                            */
static void on_cam_msg(const CamMsg *m, uint32_t now)
{
    if (g_car.cam_seen && (uint8_t)(g_car.cam_msg.seq + 1u) != m->seq)
    {
        g_car.cam_seq_gaps++;
    }
    g_car.cam_seen = true;
    g_car.cam_last_ms = now;
    g_car.cam_msg = *m;
    s_rate_cnt++;

    if (m->flags & CAM_FLAG_VALID)
    {
        float dt = 0.02f;
        if (g_car.have_valid)
        {
            uint32_t gap = now - g_car.cam_valid_ms;
            if (gap > CAM_LINE_LOST_MS)
            {
                pd_reset(&s_pd); /* nach laengerer Pause: D-Anteil nicht aus altem Wert */
            }
            else
            {
                dt = (float)gap * 0.001f;
            }
        }
        g_car.err = logic_cam_error(m);
        g_car.steer = pd_update(&s_pd, g_car.err, dt);
        g_car.cam_valid_ms = now;
        g_car.have_valid = true;
    }
    /* ohne gueltige Linie: letzte Lenkung halten (bis CAM_LINE_LOST_MS -> Stopp) */
}

/* ---------------------------------------------------------------------- */
static void send_status(void)
{
    char buf[80];
    int n;
    int32_t steer_pm = (int32_t)(g_car.steer * 1000.0f);
    n = camproto_format_status(buf, sizeof(buf), s_status_seq++, (uint8_t)g_car.mode,
                               (uint8_t)s_logic.run, (uint8_t)s_logic.stop, (int16_t)steer_pm,
                               car_pwm_get_servo_us(), car_pwm_get_esc_us(),
                               (uint16_t)(g_car.io.vbat * 100.0f));
    (void)cam_uart_write(buf, n);
}

static void log_status(uint32_t now)
{
    char buf[200];
    StrBuf b;
    bool fresh = g_car.cam_seen && (uint32_t)(now - g_car.cam_last_ms) <= CAM_TIMEOUT_MS;
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, logic_mode_name(g_car.mode));
    sb_char(&b, ' ');
    sb_str(&b, logic_run_name(s_logic.run));
    sb_str(&b, " | Kamera ");
    if (fresh)
    {
        sb_int(&b, g_car.cam_rate_hz);
        sb_str(&b, "Hz ");
        sb_str(&b, (g_car.cam_msg.flags & CAM_FLAG_VALID) ? "Linie " : "KEINE-Linie ");
        sb_int(&b, g_car.cam_msg.off[0]);
        sb_char(&b, '/');
        sb_int(&b, g_car.cam_msg.off[1]);
        sb_char(&b, '/');
        sb_int(&b, g_car.cam_msg.off[2]);
    }
    else
    {
        sb_str(&b, "fehlt");
    }
    sb_str(&b, " | e=");
    sb_float(&b, g_car.err, 3);
    sb_str(&b, " u=");
    sb_float(&b, g_car.steer, 3);
    sb_str(&b, " | Servo ");
    sb_int(&b, car_pwm_get_servo_us());
    sb_str(&b, " ESC ");
    sb_int(&b, car_pwm_get_esc_us());
    sb_str(&b, " | P1=");
    sb_float(&b, g_car.io.pot1, 2);
    sb_str(&b, " P2=");
    sb_float(&b, g_car.io.pot2, 2);
    sb_str(&b, " Kp=");
    sb_float(&b, g_car.kp, 2);
    sb_str(&b, " Kd=");
    sb_float(&b, g_car.kd, 3);
    sb_str(&b, " | Ub=");
    sb_float(&b, g_car.io.vbat, 1);
    sb_char(&b, 'V');
    log_line(buf);
}

static void log_comm_stats(void)
{
    char buf[160];
    StrBuf b;
    CamUartStats st;
    cam_uart_stats(&st);
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, "Verbindung: ok=");
    sb_int(&b, (int32_t)s_parser.n_ok);
    sb_str(&b, " Pruefsumme-falsch=");
    sb_int(&b, (int32_t)s_parser.n_bad_cs);
    sb_str(&b, " Format-falsch=");
    sb_int(&b, (int32_t)s_parser.n_bad_fmt);
    sb_str(&b, " Luecken=");
    sb_int(&b, (int32_t)g_car.cam_seq_gaps);
    sb_str(&b, " UART-Fehler=");
    sb_int(&b, (int32_t)(st.overrun + st.framing + st.noise + st.rx_full));
    sb_str(&b, " Bytes=");
    sb_int(&b, (int32_t)st.rx_bytes);
    log_line(buf);
}

/* ---------------------------------------------------------------------- */
/* 100-Hz-Takt                                                             */
static void control_tick(uint32_t now)
{
    static uint32_t t_status = 0, t_log = 0, t_rate = 0, t_vbat = 0, t_stats = 0;
    static RunState last_run = RUN_ARMING;
    static CarMode last_mode = MODE_NONE;
    static bool vbat_warned = false;
    LogicIn in;
    CarInputs io;
    float f;

    /* Eingaenge */
    car_io_read(&io, (uint32_t)(now - t_vbat) >= 100u);
    if ((uint32_t)(now - t_vbat) >= 100u)
    {
        t_vbat = now;
    }
    g_car.io = io;
    button_update(&s_sw1, io.sw1, now);
    button_update(&s_sw2, io.sw2, now);
    g_car.mode = logic_mode_from_dip(io.dip[1], io.dip[2]);

    /* Reglerparameter (Poti 2 im Modus FAHREN) */
    g_car.kp = CTRL_KP;
    g_car.kd = CTRL_KD;
#if CTRL_TUNE_WITH_POT2
    if (g_car.mode == MODE_FAHREN)
    {
        f = logic_tune_factor(io.pot2);
        if (io.dip[3])
        {
            g_car.kd = CTRL_KD * f;
        }
        else
        {
            g_car.kp = CTRL_KP * f;
        }
    }
#else
    (void)f;
#endif
    s_pd.kp = g_car.kp;
    s_pd.kd = g_car.kd;

    /* Logik */
    in.now_ms = now;
    in.mode = g_car.mode;
    in.motor_enable = io.dip[0];
    in.dip4 = io.dip[3];
    in.sw1_pressed = s_sw1.pressed;
    in.sw1_repeat = s_sw1.repeat;
    in.sw2_pressed = s_sw2.pressed;
    in.sw2_repeat = s_sw2.repeat;
    in.pot1 = io.pot1;
    in.pot2 = io.pot2;
    in.cam_fresh = g_car.cam_seen && (uint32_t)(now - g_car.cam_last_ms) <= CAM_TIMEOUT_MS;
    in.line_ok = g_car.have_valid && (uint32_t)(now - g_car.cam_valid_ms) <= CAM_LINE_LOST_MS;
    in.steer_cmd = g_car.steer;
    logic_step(&s_logic, &in, &g_car.out);

    /* Ausgaenge */
    car_pwm_servo_us(g_car.out.servo_us);
    car_pwm_esc_us(g_car.out.esc_us);
    car_io_leds(g_car.out.leds);

    /* Ereignisse ins Log */
    if (g_car.mode != last_mode)
    {
        log_event("Betriebsart: ", logic_mode_name(g_car.mode));
        last_mode = g_car.mode;
    }
    if (s_logic.run != last_run)
    {
        if (s_logic.run == RUN_READY && s_logic.stop != STOP_NONE)
        {
            log_event("STOPP: ", logic_stop_name(s_logic.stop));
        }
        else if (s_logic.run == RUN_READY && last_run == RUN_ARMING)
        {
            log_line("Startphase vorbei, Fahrtregler bereit");
        }
        else if (s_logic.run == RUN_COUNTDOWN)
        {
            log_line("Start gedrueckt -> Countdown");
        }
        else if (s_logic.run == RUN_DRIVING)
        {
            log_line("FAEHRT");
        }
        last_run = s_logic.run;
    }
    if (g_car.out.refused != STOP_NONE)
    {
        log_event("Start nicht moeglich: ", logic_stop_name(g_car.out.refused));
    }
    if (g_car.mode == MODE_SERVO_KAL && (s_sw1.pressed || s_sw1.repeat || s_sw2.pressed || s_sw2.repeat))
    {
        char buf[40];
        StrBuf b;
        sb_init(&b, buf, sizeof(buf));
        sb_str(&b, "Servo = ");
        sb_int(&b, g_car.out.servo_us);
        sb_str(&b, " us");
        log_line(buf);
    }

    /* Nachrichtenrate */
    if ((uint32_t)(now - t_rate) >= 1000u)
    {
        t_rate = now;
        g_car.cam_rate_hz = s_rate_cnt;
        s_rate_cnt = 0;
    }
    /* Akku */
    if (io.vbat > 5.0f && io.vbat < VBAT_WARN_V && !vbat_warned && now > 5000u)
    {
        log_line("WARNUNG: Akkuspannung niedrig!");
        vbat_warned = true;
    }
    /* Status an Kamera und ins Log */
    if ((uint32_t)(now - t_status) >= STATUS_PERIOD_MS)
    {
        t_status = now;
        send_status();
    }
    if ((uint32_t)(now - t_log) >= LOG_PERIOD_MS)
    {
        t_log = now;
        log_status(now);
    }
    if ((uint32_t)(now - t_stats) >= 5000u)
    {
        t_stats = now;
        log_comm_stats();
    }
}

/* ---------------------------------------------------------------------- */
int main(void)
{
    uint32_t t_next;
    int c;
    CamMsg msg;

    mCpu_Setup();      /* HE-ARC: Takt 100 MHz aus dem 8-MHz-Quarz, Pins */
    car_pwm_init();    /* sofort sichere Pulse: Servo Mitte, Fahrtregler Neutral */
    car_time_init();   /* 1-ms-Takt */
    SEGGER_RTT_Init();
    car_io_init();
    cam_uart_init(CAM_BAUD);
    camproto_init(&s_parser);
    pd_init(&s_pd, CTRL_KP, CTRL_KD, CTRL_D_FILTER_HZ);
    __enable_irq();

    g_car.wdog_reset = car_wdog_was_reset();
    log_line("==== NXP Cup K64 Firmware " FW_VERSION " ====");
    if (g_car.wdog_reset)
    {
        log_line("ACHTUNG: letzter Neustart kam vom Watchdog (Hauptschleife hing)!");
    }
    log_line("DIP1 = Motor frei | DIP2/3 = Betriebsart | SW1 = Start/Stopp, SW2 = Stopp");

    logic_init(&s_logic, car_millis());
#if CAR_USE_WATCHDOG
    car_wdog_init(WATCHDOG_TIMEOUT_MS);
#else
    car_wdog_disable();
#endif

    t_next = car_millis();
    for (;;)
    {
        uint32_t now = car_millis();

        /* 1) alle empfangenen Zeichen der Kamera verarbeiten */
        while ((c = cam_uart_getc()) >= 0)
        {
            if (camproto_feed(&s_parser, (char)c, &msg))
            {
                on_cam_msg(&msg, now);
            }
        }

        /* 2) alle 10 ms: Bedienung, Logik, Ausgaenge */
        if ((int32_t)(now - t_next) >= 0)
        {
            t_next += LOOP_PERIOD_MS;
            if ((int32_t)(now - t_next) > 50) /* nach einer Pause nicht "aufholen" */
            {
                t_next = now + LOOP_PERIOD_MS;
            }
            control_tick(now);
#if CAR_USE_WATCHDOG
            car_wdog_kick();
#endif
        }
    }
}
