/*
 * car_pwm.c - siehe car_pwm.h
 *
 * FTM2 wird hier komplett selbst eingestellt (die HE-ARC-Funktion iFlextimer_Config
 * wird NICHT benutzt: sie startet mit 10 % Tastgrad, das waere bei 50 Hz ein
 * 2-ms-Puls = Vollgas fuer den Fahrtregler).
 *
 * Takt: Bustakt 50 MHz / 16 = 3,125 MHz -> 0,32 us Aufloesung.
 * 50 Hz -> MOD = 62499 (passt in 16 Bit). Neue Pulsbreiten werden vom FTM erst am
 * Periodenende uebernommen, es entstehen also keine verstuemmelten Pulse.
 */
#include "car_pwm.h"
#include "car_config.h"
#include "MK64F12.h"
#include "Utils/def.h"

#if (PWM_FREQ_HZ < 40) || (PWM_FREQ_HZ > 400)
#error "PWM_FREQ_HZ muss zwischen 40 und 400 liegen"
#endif

#define FTM2_PRESCALE_SHIFT 4u                                    /* 2^4 = 16 */
#define FTM2_TICK_HZ ((uint32_t)PERIPHERAL_BUS_CLOCK >> FTM2_PRESCALE_SHIFT)
#define FTM2_MOD_VALUE ((FTM2_TICK_HZ / (uint32_t)PWM_FREQ_HZ) - 1u)

#define ESC_LIMIT_LO (ESC_NEUTRAL_US - ESC_FWD_MAX_US)
#define ESC_LIMIT_HI (ESC_NEUTRAL_US + ESC_FWD_MAX_US)

static volatile uint16_t s_servo_us = SERVO_CENTER_US;
static volatile uint16_t s_esc_us = ESC_NEUTRAL_US;

static uint32_t us_to_ticks(uint16_t us)
{
    return ((uint32_t)us * (FTM2_TICK_HZ / 1000u)) / 1000u;
}

void car_pwm_init(void)
{
    SIM->SCGC6 |= SIM_SCGC6_FTM2_MASK;
    SIM->SCGC3 |= SIM_SCGC3_FTM2_MASK;
    SIM->SCGC5 |= SIM_SCGC5_PORTB_MASK;

    FTM2->SC = 0;                              /* Zaehler anhalten */
    FTM2->MODE |= FTM_MODE_WPDIS_MASK;         /* Schreibschutz aus */
    FTM2->MODE &= ~FTM_MODE_FTMEN_MASK;        /* einfacher (TPM-kompatibler) Modus */
    FTM2->QDCTRL &= ~FTM_QDCTRL_QUADEN_MASK;
    FTM2->CNTIN = 0;
    FTM2->MOD = FTM2_MOD_VALUE;
    FTM2->CNT = 0;

    /* kantenausgerichtete PWM, Puls = High */
    FTM2->CONTROLS[0].CnSC = FTM_CnSC_MSB_MASK | FTM_CnSC_ELSB_MASK;
    FTM2->CONTROLS[1].CnSC = FTM_CnSC_MSB_MASK | FTM_CnSC_ELSB_MASK;
    FTM2->CONTROLS[0].CnV = us_to_ticks(SERVO_CENTER_US);
    FTM2->CONTROLS[1].CnV = us_to_ticks(ESC_NEUTRAL_US);
    s_servo_us = SERVO_CENTER_US;
    s_esc_us = ESC_NEUTRAL_US;

    PORTB->PCR[18] = PORT_PCR_MUX(3); /* FTM2_CH0 -> J7 */
    PORTB->PCR[19] = PORT_PCR_MUX(3); /* FTM2_CH1 -> J8 */

    FTM2->SC = FTM_SC_CLKS(1) | FTM_SC_PS(FTM2_PRESCALE_SHIFT); /* los */
}

void car_pwm_servo_us(uint16_t us)
{
    if (us < SERVO_ABS_MIN_US)
    {
        us = SERVO_ABS_MIN_US;
    }
    if (us > SERVO_ABS_MAX_US)
    {
        us = SERVO_ABS_MAX_US;
    }
    s_servo_us = us;
    FTM2->CONTROLS[0].CnV = us_to_ticks(us);
}

void car_pwm_esc_us(uint16_t us)
{
    if (us < ESC_LIMIT_LO)
    {
        us = ESC_LIMIT_LO;
    }
    if (us > ESC_LIMIT_HI)
    {
        us = ESC_LIMIT_HI;
    }
    s_esc_us = us;
    FTM2->CONTROLS[1].CnV = us_to_ticks(us);
}

uint16_t car_pwm_get_servo_us(void)
{
    return s_servo_us;
}

uint16_t car_pwm_get_esc_us(void)
{
    return s_esc_us;
}
