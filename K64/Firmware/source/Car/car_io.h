/*
 * car_io.h - Bedienelemente des Boards: DIP-Schalter, Taster, Potis, LEDs, Akkuspannung
 * (nutzt die HE-ARC-Module mSwitch, mAd, mLeds)
 */
#ifndef CAR_IO_H
#define CAR_IO_H

#include <stdint.h>
#include <stdbool.h>

typedef struct
{
    bool dip[4];   /* dip[0] = DIP1 ... dip[3] = DIP4, true = AN */
    bool sw1, sw2; /* Taster, true = gedrueckt (roh, nicht entprellt) */
    float pot1;    /* 0..1, geglaettet */
    float pot2;    /* 0..1, geglaettet */
    float vbat;    /* Volt, geglaettet (nur gueltig, wenn der Akku an J2 haengt) */
} CarInputs;

void car_io_init(void);
void car_io_read(CarInputs *io, bool with_vbat);
void car_io_leds(uint8_t mask); /* Bit 0 = LED1 ... Bit 3 = LED4 */

#endif
