/*
 * car_pwm.h - Servo- und Fahrtregler-Pulse mit FTM2
 *
 *   Kanal 0 (PTB18) -> Stecker J7 "STEERING SERVO"
 *   Kanal 1 (PTB19) -> Stecker J8 "SPARE SERVO" = Fahrtregler
 *
 * Gleich beim Start: Servo = SERVO_CENTER_US, Fahrtregler = ESC_NEUTRAL_US.
 */
#ifndef CAR_PWM_H
#define CAR_PWM_H

#include <stdint.h>

void car_pwm_init(void);
void car_pwm_servo_us(uint16_t us); /* wird auf SERVO_ABS_MIN_US..SERVO_ABS_MAX_US begrenzt */
void car_pwm_esc_us(uint16_t us);   /* wird auf NEUTRAL +- ESC_FWD_MAX_US begrenzt */
uint16_t car_pwm_get_servo_us(void);
uint16_t car_pwm_get_esc_us(void);

#endif
