/*
 * cam_uart.h - UART4 zur Kamera (Stecker J12: Pin 1 GND, Pin 4 RX = PTC14, Pin 5 TX = PTC15)
 *
 * Empfang und Senden laufen im Interrupt ueber Ringpuffer, die Hauptschleife wird nie
 * blockiert. Deshalb wird Interfaces/iUart.c (HE-ARC) in diesem Projekt nicht benutzt
 * (es definiert denselben Interrupt-Handler UART4_RX_TX_IRQHandler).
 */
#ifndef CAM_UART_H
#define CAM_UART_H

#include <stdint.h>

void cam_uart_init(uint32_t baud);
int cam_uart_getc(void);                   /* naechstes Zeichen oder -1 */
int cam_uart_write(const char *s, int n);  /* ganz oder gar nicht; Rueckgabe n oder 0 */

typedef struct
{
    uint32_t overrun;   /* Zeichen kam, bevor das vorige abgeholt war */
    uint32_t framing;   /* Stoppbit falsch (falsche Baudrate? Kabel?) */
    uint32_t noise;     /* Stoerung erkannt */
    uint32_t rx_full;   /* Empfangspuffer voll (Hauptschleife zu langsam) */
    uint32_t tx_dropped;
    uint32_t rx_bytes;
} CamUartStats;

void cam_uart_stats(CamUartStats *st);

#endif
