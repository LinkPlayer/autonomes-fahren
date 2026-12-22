/*
 * car_app.h - die komplette Fahrlogik des K64, OHNE Hardwarezugriff.
 *
 * Wer ruft das auf?
 *   - car_main.c auf dem K64: liest DIP/Taster/Potis/UART, ruft car_app_* auf,
 *     schreibt servo_us/esc_us/LEDs auf die Hardware.
 *   - die Simulation (PC/Simulation/k64lib): genau derselbe Code, nur mit simulierten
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

#define CAR_APP_STATUS_MAX 240   /* $S-Zeile und Antworten $Q */
#define CAR_APP_ANTWORT_MAX 160  /* $Q-Zeilen, die noch an die Kamera muessen */

/* Einstellwerte (seit 3.0): aus car_config.h, von der Kamera mit $P aenderbar.
   Namen, Einheiten und Grenzen: Kamera/Schnittstelle_Kamera_K64.md und car_app.c */
typedef enum
{
    PAR_KP = 0, /* Kp x 100 */
    PAR_KD,     /* Kd in ms */
    PAR_GL,     /* Lenk-Glaettung in ms */
    PAR_GAS,    /* Gas auf der Geraden, us ueber ESC_NEUTRAL_US */
    PAR_GASK,   /* Gas in der engsten Kurve, us ueber ESC_NEUTRAL_US */
    PAR_KRV,    /* Kruemmung (1/km), ab der GASK gilt */
    PAR_WN,     /* Gewichte nah / mitte / fern x 100 */
    PAR_WM,
    PAR_WF,
    PAR_P1,     /* was Poti 1 / Poti 2 verstellt (mit DIP4 an) */
    PAR_P2,
    PAR_MESS,   /* Dauer der MESSFAHRT in ms */
    PAR_PP,     /* Pure Pursuit: Zielpunkt so viele mm vor dem Drehpunkt, 0 = PD-Regler (seit 3.1) */
    PAR_DREH,   /* Pure Pursuit: Drehpunkt so viele mm vor der Hinterachse */
    PAR_VOR,    /* Pure Pursuit: Zeit vom Bild, bis das Auto dreht (ms) */
    PAR_TEMPO,  /* Pure Pursuit: Tempo bei GAS (mm/s) */
    PAR_LV,     /* Pure Pursuit: Lenkmitte so viele us bei groesseren Pulsen als in LENK_KURVE (seit 3.2) */
    PAR_ANZAHL
} ParNr;

/* Belegung der Potis (P1, P2) */
#define POTI_NICHTS 0
#define POTI_KP     1
#define POTI_KD     2
#define POTI_GL     3
#define POTI_GAS    4
#define POTI_GASK   5

typedef struct
{
    uint16_t servo_us;  /* -> FTM2 Kanal 0 (J7) */
    uint16_t esc_us;    /* -> FTM2 Kanal 1 (J8) */
    uint8_t leds;       /* Bit 0 = LED1 ... Bit 3 = LED4 */
    char status[CAR_APP_STATUS_MAX]; /* Zeilen an die Kamera ($S, $Q), nur wenn status_len > 0 */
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
    PpCtrl pp;                /* Pure Pursuit (seit 3.1), rechnet nur, wenn PAR_PP > 0 */
    /* Bedienung */
    CarInputs io;
    CarMode mode;
    float kp, kd;
    float kp_poti;            /* zuletzt mit Poti 2 (DIP4 aus) eingestellter Kp */
    float kd_poti;            /* zuletzt mit Poti 2 (DIP4 an) eingestellter Kd */
    float glaett_s;           /* Lenk-Glaettung (s von gerade bis voll), 0 = aus */
    bool poti_lenkung;        /* Potis nach P1/P2, Gas aus den Werten (POTI_LENKUNG; Simulation: aus) */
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
    /* Einstellwerte (seit 3.0) */
    int32_t par[PAR_ANZAHL];
    uint32_t par_von_kamera;  /* Bit je Wert: von der Kamera uebernommen */
    char antwort[CAR_APP_ANTWORT_MAX]; /* $Q-Zeilen, die noch an die Kamera muessen */
    int antwort_len;
    uint32_t antwort_verloren;
    int16_t kr;               /* Kruemmung voraus aus der letzten gueltigen $L-Zeile (1/km) */
    float gas_us;             /* Gas-Ziel in FAHREN (us ueber NEUTRAL, nach Kurventempo) */
    /* NUR fuer Simulation/Tests: Kp/Kd fest vorgeben (Wert < 0 = aus, Normalfall) */
    float kp_override;
    float kd_override;
    float glaett_override;    /* >= 0: Lenk-Glaettung fest (Simulation), sonst Firmware/Poti 2 */
} CarApp;

void car_app_init(CarApp *a, uint32_t now_ms, CarLogFn log_fn, void *log_ctx);
void car_app_rx_char(CarApp *a, char c, uint32_t now_ms);
void car_app_tick(CarApp *a, uint32_t now_ms, const CarInputs *io, CarAppOut *out);
void car_app_log(CarApp *a, uint32_t now_ms, const char *text);

/* Einstellwerte: Name ("KP" ...), Grenzen, setzen wie bei $P (Rueckgabe: Status wie in $Q) */
const char *car_app_par_name(int nr);
void car_app_par_grenzen(int nr, int32_t *lo, int32_t *hi);
int car_app_par_setzen(CarApp *a, const char *name, int32_t wert, uint32_t now_ms);
int car_app_par_anzahl_kamera(const CarApp *a);

/* dieselben Grenzen wie car_pwm.c (zweite Sicherung dort bleibt) */
uint16_t car_app_clamp_servo(uint16_t us);
uint16_t car_app_clamp_esc(uint16_t us);

#endif
