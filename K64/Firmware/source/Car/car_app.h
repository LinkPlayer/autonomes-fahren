/*
 * car_app.h - die komplette Fahrlogik des K64, OHNE Hardwarezugriff.
 *
 * Wer ruft das auf?
 *   - car_main.c auf dem K64: liest DIP/Taster/Potis/UART, ruft car_app_* auf,
 *     schreibt servo_us/esc_us/LEDs auf die Hardware.
 *   - die Simulation (Simulation/k64lib): genau derselbe Code, nur mit simulierten
 *     Eingaengen. Was in der Simulation passiert, passiert so auch auf dem Auto.
 *
 * Ablauf:
 *   car_app_rx_char()  fuer jedes Zeichen von der Kamera (sofort beim Empfang)
 *   car_app_tick()     alle LOOP_PERIOD_MS (10 ms)
 */
#ifndef CAR_APP_H
#define CAR_APP_H

#include <stdint.h>
#include <stdbool.h>
#include "camproto.h"
#include "controller.h"
#include "car_logic.h"
#include "car_io.h"

/* Log-Ausgabe: auf dem K64 ueber RTT, in der Simulation ins Log-Fenster */
typedef void (*CarLogFn)(void *ctx, uint32_t now_ms, const char *text);

#define CAR_APP_STATUS_MAX 80

typedef struct
{
    uint16_t servo_us;  /* -> FTM2 Kanal 0 (J7) */
    uint16_t esc_us;    /* -> FTM2 Kanal 1 (J8) */
    uint8_t leds;       /* Bit 0 = LED1 ... Bit 3 = LED4 */
    char status[CAR_APP_STATUS_MAX]; /* $S-Zeile an die Kamera, nur wenn status_len > 0 */
    int status_len;
} CarAppOut;

typedef struct
{
    /* Kamera */
    CamParser parser;
    CamMsg cam_msg;           /* letzte gueltige Nachricht */
    uint32_t cam_last_ms;     /* Zeitpunkt der letzten Nachricht */
    uint32_t cam_valid_ms;    /* Zeitpunkt der letzten Nachricht mit gueltiger Linie */
    bool cam_seen;
    bool have_valid;
    uint32_t cam_seq_gaps;    /* fehlende Nachrichten laut Zaehler */
    uint16_t cam_rate_hz;     /* Nachrichten pro Sekunde */
    uint16_t rate_cnt;
    float err;                /* Regelfehler -1..1 */
    float steer;              /* Lenkbefehl -1..1 */
    PdCtrl pd;
    /* Bedienung */
    CarInputs io;
    CarMode mode;
    float kp, kd;
    float kp_poti;            /* zuletzt mit Poti 2 (DIP4 aus) eingestellter Kp */
    float kd_poti;            /* zuletzt mit Poti 2 (DIP4 an) eingestellter Kd */
    float glaett_s;           /* Lenk-Glaettung (s von gerade bis voll), 0 = aus */
    bool poti_lenkung;        /* Poti 1 = Kp, Poti 2 = Kd, Gas fest (POTI_LENKUNG; Simulation: aus) */
    Button sw1, sw2;
    /* Logik und Ausgaenge */
    Logic logic;
    LogicOut out;
    /* interne Zeitpunkte / Merker */
    uint32_t t_status, t_log, t_rate;
    RunState last_run;
    CarMode last_mode;
    bool vbat_warned;
    /* Start-/Ziellinie */
    uint16_t ziel_anzahl;   /* wie oft erkannt */
    uint32_t ziel_ms;       /* Zeitpunkt der letzten gezaehlten Linie */
    bool ziel_vorher;       /* Flag in der letzten Nachricht gesetzt */
    uint8_t status_seq;
    /* Log */
    CarLogFn log_fn;
    void *log_ctx;
    /* NUR fuer Simulation/Tests: Kp/Kd fest vorgeben (Wert < 0 = aus, Normalfall) */
    float kp_override;
    float kd_override;
    float glaett_override;    /* >= 0: Lenk-Glaettung fest (Simulation), sonst Firmware/Poti 2 */
} CarApp;

void car_app_init(CarApp *a, uint32_t now_ms, CarLogFn log_fn, void *log_ctx);
void car_app_rx_char(CarApp *a, char c, uint32_t now_ms);
void car_app_tick(CarApp *a, uint32_t now_ms, const CarInputs *io, CarAppOut *out);
void car_app_log(CarApp *a, uint32_t now_ms, const char *text);

/* dieselben Grenzen wie car_pwm.c (zweite Sicherung dort bleibt) */
uint16_t car_app_clamp_servo(uint16_t us);
uint16_t car_app_clamp_esc(uint16_t us);

#endif
