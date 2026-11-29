/*
 * car_io.c - siehe car_io.h
 *
 * Schaltplan: DIP-Schalter und Taster schalten 3,3 V gegen 4k7-Pull-downs
 * -> HIGH = AN/gedrueckt. LEDs (PTB20..23) leuchten bei HIGH.
 */
#include "car_io.h"
#include "MK64F12.h"
#include "Modules/mSwitch.h"
#include "Modules/mAd.h"
#include "Modules/mLeds.h"

#define POT_SMOOTH  0.3f
#define VBAT_SMOOTH 0.2f

static float s_pot1 = 0.0f, s_pot2 = 0.5f, s_vbat = 0.0f;
static bool s_first = true;

static float pot01(ADCInputEnum ch)
{
    /* mAd_Read liefert +1 (ADC = 0) .. -1 (ADC = Maximum) */
    float v = (1.0f - mAd_Read(ch)) * 0.5f;
    if (v < 0.0f)
    {
        v = 0.0f;
    }
    if (v > 1.0f)
    {
        v = 1.0f;
    }
    return v;
}

void car_io_init(void)
{
    mLeds_Setup();
    mSwitch_Setup();
    mAd_Setup();
    car_io_leds(0);
}

void car_io_read(CarInputs *io, bool with_vbat)
{
    float p1, p2;
    io->dip[0] = mSwitch_ReadSwitch(kSw1);
    io->dip[1] = mSwitch_ReadSwitch(kSw2);
    io->dip[2] = mSwitch_ReadSwitch(kSw3);
    io->dip[3] = mSwitch_ReadSwitch(kSw4);
    io->sw1 = mSwitch_ReadPushBut(kPushButSW1);
    io->sw2 = mSwitch_ReadPushBut(kPushButSW2);

    p1 = pot01(kPot1);
    p2 = pot01(kPot2);
    if (s_first)
    {
        s_pot1 = p1;
        s_pot2 = p2;
    }
    else
    {
        s_pot1 += POT_SMOOTH * (p1 - s_pot1);
        s_pot2 += POT_SMOOTH * (p2 - s_pot2);
    }
    if (with_vbat || s_first)
    {
        float vb = mAd_Read(kUBatt);
        s_vbat = s_first ? vb : s_vbat + VBAT_SMOOTH * (vb - s_vbat);
    }
    s_first = false;
    io->pot1 = s_pot1;
    io->pot2 = s_pot2;
    io->vbat = s_vbat;
}

void car_io_leds(uint8_t mask)
{
    uint32_t on = ((uint32_t)(mask & 0x0Fu)) << 20;
    uint32_t off = ((uint32_t)((uint8_t)~mask & 0x0Fu)) << 20;
    GPIOB->PSOR = on;
    GPIOB->PCOR = off;
}
