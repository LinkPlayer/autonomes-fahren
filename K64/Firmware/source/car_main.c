/*
 * car_main.c - Hauptprogramm des K64 (NXP Cup, Team HSD)
 *
 * Aufgaben des K64:  Kamera-Nachrichten empfangen -> Lenkregler (PD oder Pure Pursuit) -> Servo,
 *                    Gas mit Rampe -> Fahrtregler, Not-Stopp, Bedienung, Log.
 * Aufgaben der Kamera: Bild auswerten, Versatz der Streckenmitte schicken.
 *
 * Diese Datei ist nur noch der "Kleber" zur Hardware. Die ganze Logik steckt in
 * Car/car_app.c - genau dieser Code laeuft auch in der Simulation (PC/Simulation/).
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
#include "Car/car_app.h"
#include "Car/car_fmt.h"
#include "RTT/SEGGER_RTT.h"

#define FW_VERSION "3.1 (2026-12-22)"

/* Alles, was man im Debugger beobachten moechte, liegt in g_car
   (MCUXpresso: Expressions-Ansicht -> g_car eintragen, Programm pausieren),
   z. B. g_car.out.servo_us, g_car.steer, g_car.logic.run */
CarApp g_car;
bool g_wdog_reset;

/* ---------------------------------------------------------------------- */
/* Log ueber RTT: "[Sekunden] Text"                                         */
static void rtt_log(void *ctx, uint32_t now_ms, const char *text)
{
    char buf[220];
    StrBuf b;
    (void)ctx;
    sb_init(&b, buf, sizeof(buf));
    sb_char(&b, '[');
    sb_fix(&b, (int32_t)(now_ms / 10u), 2); /* Sekunden mit 2 Nachkommastellen */
    sb_str(&b, "] ");
    sb_str(&b, text);
    sb_str(&b, "\r\n");
    SEGGER_RTT_WriteString(0, buf);
}

static void log_comm_stats(uint32_t now)
{
    char buf[160];
    StrBuf b;
    CamUartStats st;
    cam_uart_stats(&st);
    sb_init(&b, buf, sizeof(buf));
    sb_str(&b, "Verbindung: ok=");
    sb_int(&b, (int32_t)g_car.parser.n_ok);
    sb_str(&b, " Pruefsumme-falsch=");
    sb_int(&b, (int32_t)g_car.parser.n_bad_cs);
    sb_str(&b, " Format-falsch=");
    sb_int(&b, (int32_t)g_car.parser.n_bad_fmt);
    sb_str(&b, " Luecken=");
    sb_int(&b, (int32_t)g_car.cam_seq_gaps);
    sb_str(&b, " UART-Fehler=");
    sb_int(&b, (int32_t)(st.overrun + st.framing + st.noise + st.rx_full));
    sb_str(&b, " Bytes=");
    sb_int(&b, (int32_t)st.rx_bytes);
    rtt_log(0, now, buf);
}

/* ---------------------------------------------------------------------- */
/* 100-Hz-Takt: Eingaenge lesen -> car_app -> Ausgaenge schreiben           */
static void control_tick(uint32_t now)
{
    static uint32_t t_vbat = 0, t_stats = 0;
    CarInputs io;
    CarAppOut out;
    bool with_vbat = (uint32_t)(now - t_vbat) >= 100u;

    car_io_read(&io, with_vbat);
    if (with_vbat)
    {
        t_vbat = now;
    }

    car_app_tick(&g_car, now, &io, &out);

    car_pwm_servo_us(out.servo_us);
    car_pwm_esc_us(out.esc_us);
    car_io_leds(out.leds);
    if (out.status_len > 0)
    {
        (void)cam_uart_write(out.status, out.status_len);
    }

    if ((uint32_t)(now - t_stats) >= 5000u)
    {
        t_stats = now;
        log_comm_stats(now);
    }
}

/* ---------------------------------------------------------------------- */
int main(void)
{
    uint32_t t_next;
    int c;

    mCpu_Setup();      /* HE-ARC: Takt 100 MHz aus dem 8-MHz-Quarz, Pins */
    car_pwm_init();    /* sofort sichere Pulse: Servo Mitte, Fahrtregler Neutral */
    car_time_init();   /* 1-ms-Takt */
    SEGGER_RTT_Init();
    car_io_init();
    cam_uart_init(CAM_BAUD);
    __enable_irq();

    car_app_init(&g_car, car_millis(), rtt_log, 0);
    g_wdog_reset = car_wdog_was_reset();
    rtt_log(0, car_millis(), "==== NXP Cup K64 Firmware " FW_VERSION " ====");
    if (g_wdog_reset)
    {
        rtt_log(0, car_millis(), "ACHTUNG: letzter Neustart kam vom Watchdog (Hauptschleife hing)!");
    }
    rtt_log(0, car_millis(), "DIP1 = Motor frei | DIP2/3 = Betriebsart | DIP4 = Potis an | SW1 = Start/Stopp, SW2 = Stopp");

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
            car_app_rx_char(&g_car, (char)c, now);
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
