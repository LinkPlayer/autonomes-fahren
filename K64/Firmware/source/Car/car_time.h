/*
 * car_time.h - Millisekunden-Takt (SysTick) und Watchdog
 */
#ifndef CAR_TIME_H
#define CAR_TIME_H

#include <stdint.h>
#include <stdbool.h>

void car_time_init(void);        /* SysTick auf 1 kHz */
uint32_t car_millis(void);       /* ms seit dem Start (laeuft nach 49 Tagen ueber) */

bool car_wdog_was_reset(void);   /* war der letzte Neustart ein Watchdog-Neustart? */
void car_wdog_init(uint32_t timeout_ms);
void car_wdog_kick(void);        /* in jeder Runde der Hauptschleife aufrufen */
void car_wdog_disable(void);     /* Watchdog sicher aus (falls CAR_USE_WATCHDOG = 0) */

#endif
