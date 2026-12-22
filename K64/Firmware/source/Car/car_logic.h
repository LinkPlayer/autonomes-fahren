/*
 * car_logic.h - Betriebsarten, Start/Stopp, Sicherheit, LED-Anzeige.
 *
 * Reine Logik ohne Hardwarezugriff -> kann am PC getestet werden (test/).
 *
 * DIP-Schalter (SW3):
 *   DIP1      Motor freigeben (AUS = Motor bekommt nie Gas)
 *   DIP2+3    Betriebsart:
 *               DIP2 aus, DIP3 aus  FAHREN     Kamera lenkt, Start mit SW1, Gas aus den Werten
 *                                              (Kamera oder car_config.h), weniger in Kurven
 *               DIP2 an,  DIP3 aus  SERVO-KAL  Servo mit SW1/SW2 in 10-us-Schritten verstellen
 *                                              (DIP4 an: Schwenk-Test links/mitte/rechts)
 *               DIP2 aus, DIP3 an   LENKTEST   Kamera lenkt, Motor immer aus (Auto schieben)
 *               DIP2 an,  DIP3 an   MESSFAHRT  Poti 1 = Gas, Poti 2 = Lenkung, Start mit SW1,
 *                                              faehrt MESSFAHRT_MS lang, dann Gas weg (bis 18.12.
 *                                              MOTORTEST: Lenkung gerade, ohne Zeitgrenze)
 *   DIP4      FAHREN und LENKTEST: Potis an (verstellen die Werte P1/P2, car_app.c).
 *             SERVO-KAL: Schwenk-Test.
 *
 * Taster: SW1 = Start (und Stopp), SW2 = Stopp.
 */
#ifndef CAR_LOGIC_H
#define CAR_LOGIC_H

#include <stdint.h>
#include <stdbool.h>
#include "camproto.h"

typedef enum
{
    MODE_FAHREN = 0,
    MODE_SERVO_KAL = 1,
    MODE_LENKTEST = 2,
    MODE_MESSFAHRT = 3,
    MODE_NONE = 255
} CarMode;

typedef enum
{
    RUN_ARMING = 0,    /* Startphase nach dem Einschalten: Fahrtregler bekommt NEUTRAL */
    RUN_READY = 1,     /* bereit, wartet auf SW1 */
    RUN_COUNTDOWN = 2, /* SW1 gedrueckt, faehrt nach START_DELAY_MS los */
    RUN_DRIVING = 3    /* Motor darf laufen */
} RunState;

typedef enum
{
    STOP_NONE = 0,
    STOP_BUTTON = 1,      /* Taster gedrueckt */
    STOP_MOTOR_OFF = 2,   /* DIP1 aus */
    STOP_CAM_TIMEOUT = 3, /* keine Nachrichten von der Kamera */
    STOP_LINE_LOST = 4,   /* Kamera sieht keine Linie */
    STOP_MODE_CHANGE = 5, /* Betriebsart gewechselt */
    STOP_FINISH = 6,      /* Ziel erkannt (spaeter) */
    STOP_MESS_ENDE = 7    /* MESSFAHRT: Zeit um */
} StopReason;

/* entprellter Taster */
typedef struct
{
    bool state;        /* gedrueckt (entprellt) */
    bool pressed;      /* gerade eben gedrueckt (nur in diesem Schritt) */
    bool repeat;       /* Wiederholung beim Festhalten (nur in diesem Schritt) */
    uint8_t cnt;
    uint32_t t_next_rep;
} Button;

void button_update(Button *b, bool raw, uint32_t now_ms);

typedef struct
{
    uint32_t now_ms;
    CarMode mode;
    bool motor_enable; /* DIP1 */
    bool dip4;
    bool sw1_pressed, sw1_repeat;
    bool sw2_pressed, sw2_repeat;
    float pot1, pot2;  /* 0..1 */
    bool cam_fresh;    /* Kamera-Nachricht juenger als CAM_TIMEOUT_MS */
    bool line_ok;      /* gueltige Linie innerhalb CAM_LINE_LOST_MS */
    float steer_cmd;   /* Ausgang des Lenkreglers -1..1 */
    float glaett_s;    /* Lenk-Glaettung: Zeit von gerade bis voll eingeschlagen, 0 = aus */
    bool gas_direkt;   /* true: Gas = gas_thr (0..1), sonst aus pot1 (mit Totzone) */
    float gas_thr;     /* 0..1 = ESC_FWD_START_US .. ESC_FWD_MAX_US */
    float mess_lenkung; /* MESSFAHRT: Lenkung -1..1 (+ = rechts) */
    uint32_t mess_ms;   /* MESSFAHRT: so lange fahren, 0 = ohne Grenze */
} LogicIn;

typedef struct
{
    uint16_t servo_us;
    uint16_t esc_us;
    float thr;          /* Gas nach Rampe 0..1 */
    uint8_t leds;       /* Bit 0 = LED1 ... Bit 3 = LED4 */
    bool event;         /* Betriebsart oder Zustand hat sich geaendert */
    StopReason refused; /* SW1 gedrueckt, aber Start nicht moeglich: Grund */
} LogicOut;

typedef struct
{
    uint32_t t_boot;
    uint32_t t_state;
    uint32_t t_last;
    CarMode mode;
    RunState run;
    StopReason stop;
    float thr;
    int32_t kal_us;
    float servo_f;      /* zuletzt ausgegebener Servo-Puls (us), fuer die Lenk-Glaettung */
} Logic;

void logic_init(Logic *L, uint32_t now_ms);
void logic_step(Logic *L, const LogicIn *in, LogicOut *out);

/* Hilfsfunktionen (auch fuer Tests) */
uint16_t logic_steer_to_us(float u);  /* -1..1 (+ = rechts) -> Servo-Puls */
uint16_t logic_thr_to_us(float thr);  /* 0..1 -> Fahrtregler-Puls */
float logic_cam_error(const CamMsg *m);
float logic_tune_factor(float pot);   /* 0..1 -> 0.5..2.0, Mitte = 1.0 */
float logic_glaett_from_pot(float pot); /* 0..1 -> 0 (aus) .. LENK_GLAETT_MAX_S */
float logic_pot_deadzone(float pot);  /* kleine Werte -> 0 */
float logic_pot_gas(float pot);       /* Poti 1 -> Gas 0..1, ganz rechts = POTI_GAS_MAX_US */
float logic_kd_factor(float pot);     /* 0..1 -> 0 (Linksanschlag) .. 2.0, Mitte = 1.0 */
float logic_gas_fest_pot(void);       /* Poti-1-Wert fuer FAHR_GAS_FEST_US (POTI_LENKUNG) */
CarMode logic_mode_from_dip(bool dip2, bool dip3);
const char *logic_mode_name(CarMode m);
const char *logic_run_name(RunState r);
const char *logic_stop_name(StopReason s);

#endif
