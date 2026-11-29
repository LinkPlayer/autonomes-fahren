/*
 * cam_uart.c - siehe cam_uart.h
 *
 * UART4 haengt beim K64 am Bustakt (50 MHz).
 * Baudrate = Bustakt / (16 * (SBR + BRFA/32)); 115200 -> SBR 27, BRFA 4 (Fehler < 0,01 %).
 */
#include "cam_uart.h"
#include "MK64F12.h"
#include "Utils/def.h"

#define RX_SIZE 512u /* Zweierpotenz */
#define TX_SIZE 512u

static volatile uint8_t s_rx[RX_SIZE];
static volatile uint32_t s_rx_head = 0, s_rx_tail = 0;
static volatile uint8_t s_tx[TX_SIZE];
static volatile uint32_t s_tx_head = 0, s_tx_tail = 0;
static volatile CamUartStats s_st;

void cam_uart_init(uint32_t baud)
{
    uint32_t div32, sbr, brfa;

    SIM->SCGC1 |= SIM_SCGC1_UART4_MASK;
    SIM->SCGC5 |= SIM_SCGC5_PORTC_MASK;
    PORTC->PCR[14] = PORT_PCR_MUX(3) | PORT_PCR_PE_MASK | PORT_PCR_PS_MASK; /* RX mit Pull-up */
    PORTC->PCR[15] = PORT_PCR_MUX(3) | PORT_PCR_DSE_MASK;                   /* TX */

    UART4->C2 = 0; /* Sender/Empfaenger aus, waehrend eingestellt wird */

    /* div32 = 32 * Takt / (16 * baud) = 2 * Takt / baud, gerundet */
    div32 = (2u * (uint32_t)PERIPHERAL_BUS_CLOCK + baud / 2u) / baud;
    sbr = div32 >> 5;
    brfa = div32 & 0x1Fu;
    UART4->BDH = (uint8_t)UART_BDH_SBR(sbr >> 8); /* 1 Stoppbit */
    UART4->BDL = (uint8_t)UART_BDL_SBR(sbr & 0xFFu);
    UART4->C4 = (uint8_t)UART_C4_BRFA(brfa);
    UART4->C1 = 0; /* 8 Datenbits, keine Paritaet */
    UART4->C3 = 0;
    UART4->PFIFO = 0;
    UART4->CFIFO = UART_CFIFO_RXFLUSH_MASK | UART_CFIFO_TXFLUSH_MASK;
    (void)UART4->S1; /* evtl. alte Flags loeschen */
    (void)UART4->D;

    s_rx_head = s_rx_tail = 0;
    s_tx_head = s_tx_tail = 0;

    NVIC_SetPriority(UART4_RX_TX_IRQn, 2);
    NVIC_ClearPendingIRQ(UART4_RX_TX_IRQn);
    NVIC_EnableIRQ(UART4_RX_TX_IRQn);

    UART4->C2 = UART_C2_TE_MASK | UART_C2_RE_MASK | UART_C2_RIE_MASK;
}

void UART4_RX_TX_IRQHandler(void)
{
    uint8_t s1 = UART4->S1;

    if (s1 & (UART_S1_RDRF_MASK | UART_S1_OR_MASK | UART_S1_NF_MASK | UART_S1_FE_MASK |
              UART_S1_PF_MASK))
    {
        uint8_t d = UART4->D; /* S1 gelesen + D gelesen -> Flags geloescht */
        if (s1 & UART_S1_OR_MASK)
        {
            s_st.overrun++;
        }
        if (s1 & UART_S1_NF_MASK)
        {
            s_st.noise++;
        }
        if (s1 & UART_S1_FE_MASK)
        {
            s_st.framing++;
        }
        else if (s1 & UART_S1_RDRF_MASK)
        {
            uint32_t h = s_rx_head;
            uint32_t n = (h + 1u) & (RX_SIZE - 1u);
            if (n != s_rx_tail)
            {
                s_rx[h] = d;
                s_rx_head = n;
                s_st.rx_bytes++;
            }
            else
            {
                s_st.rx_full++;
            }
        }
    }

    if ((UART4->C2 & UART_C2_TIE_MASK) && (s1 & UART_S1_TDRE_MASK))
    {
        uint32_t t = s_tx_tail;
        if (t != s_tx_head)
        {
            UART4->D = s_tx[t];
            s_tx_tail = (t + 1u) & (TX_SIZE - 1u);
        }
        else
        {
            UART4->C2 &= (uint8_t)~UART_C2_TIE_MASK; /* nichts mehr zu senden */
        }
    }
}

int cam_uart_getc(void)
{
    uint32_t t = s_rx_tail;
    uint8_t c;
    if (t == s_rx_head)
    {
        return -1;
    }
    c = s_rx[t];
    s_rx_tail = (t + 1u) & (RX_SIZE - 1u);
    return (int)c;
}

int cam_uart_write(const char *s, int n)
{
    uint32_t h = s_tx_head;
    uint32_t used = (h - s_tx_tail) & (TX_SIZE - 1u);
    uint32_t space = (TX_SIZE - 1u) - used;
    uint32_t primask;
    int i;

    if (n <= 0)
    {
        return 0;
    }
    if ((uint32_t)n > space)
    {
        s_st.tx_dropped++;
        return 0;
    }
    for (i = 0; i < n; i++)
    {
        s_tx[h] = (uint8_t)s[i];
        h = (h + 1u) & (TX_SIZE - 1u);
    }
    s_tx_head = h;

    primask = __get_PRIMASK();
    __disable_irq();
    UART4->C2 |= UART_C2_TIE_MASK; /* Senden im Interrupt anstossen */
    __set_PRIMASK(primask);
    return n;
}

void cam_uart_stats(CamUartStats *st)
{
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    st->overrun = s_st.overrun;
    st->framing = s_st.framing;
    st->noise = s_st.noise;
    st->rx_full = s_st.rx_full;
    st->tx_dropped = s_st.tx_dropped;
    st->rx_bytes = s_st.rx_bytes;
    __set_PRIMASK(primask);
}
