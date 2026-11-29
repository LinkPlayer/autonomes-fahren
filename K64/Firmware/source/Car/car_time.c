/*
 * car_time.c - siehe car_time.h
 *
 * SysTick: Kerntakt 100 MHz (eingestellt von mCpu_Setup) / 100000 = 1 kHz.
 * Watchdog: Takt = LPO 1 kHz, also Zeitangabe direkt in ms. Waehrend der Debugger
 * das Programm anhaelt (Pause/Breakpoint), ist der Watchdog automatisch aus.
 */
#include "car_time.h"
#include "MK64F12.h"
#include "Utils/def.h"

static volatile uint32_t s_ms = 0;

void SysTick_Handler(void)
{
    s_ms++;
}

void car_time_init(void)
{
    (void)SysTick_Config(CORE_CLOCK / 1000u);
}

uint32_t car_millis(void)
{
    return s_ms;
}

bool car_wdog_was_reset(void)
{
    return (RCM->SRS0 & RCM_SRS0_WDOG_MASK) != 0u;
}

void car_wdog_init(uint32_t timeout_ms)
{
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    /* Entsperren: zwei feste Werte, danach max. 256 Bustakte Zeit fuer die Konfiguration */
    WDOG->UNLOCK = 0xC520u;
    WDOG->UNLOCK = 0xD928u;
    __NOP();
    __NOP();
    __NOP();
    __NOP();
    WDOG->PRESC = WDOG_PRESC_PRESCVAL(0);              /* kein Vorteiler */
    WDOG->TOVALH = (uint16_t)(timeout_ms >> 16);
    WDOG->TOVALL = (uint16_t)(timeout_ms & 0xFFFFu);
    /* CLKSRC = 0 (LPO 1 kHz), DBGEN = 0 (im Debug-Halt aus), Bit 8 ist laut Datenblatt 1 */
    WDOG->STCTRLH = (uint16_t)(0x0100u | WDOG_STCTRLH_WAITEN_MASK | WDOG_STCTRLH_STOPEN_MASK |
                               WDOG_STCTRLH_ALLOWUPDATE_MASK | WDOG_STCTRLH_WDOGEN_MASK);
    __set_PRIMASK(primask);
}

void car_wdog_kick(void)
{
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    WDOG->REFRESH = 0xA602u;
    WDOG->REFRESH = 0xB480u;
    __set_PRIMASK(primask);
}

void car_wdog_disable(void)
{
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    WDOG->UNLOCK = 0xC520u;
    WDOG->UNLOCK = 0xD928u;
    __NOP();
    __NOP();
    __NOP();
    __NOP();
    WDOG->STCTRLH = (uint16_t)(0x0100u | WDOG_STCTRLH_WAITEN_MASK | WDOG_STCTRLH_STOPEN_MASK |
                               WDOG_STCTRLH_ALLOWUPDATE_MASK); /* WDOGEN = 0 */
    __set_PRIMASK(primask);
}
