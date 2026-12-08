/*
 * camproto.h - Protokoll Kamera <-> K64 (Textzeilen ueber UART, 115200 Baud, 8N1)
 *
 * Kamera -> K64 (jedes Bild eine Zeile):
 *     $L,<seq>,<flags>,<nah>,<mitte>,<fern>,<qualitaet>*<CS>\n
 *       seq        0..255, zaehlt hoch (Luecken = verlorene Nachrichten)
 *       flags      Bit 0 (1) = Linie gueltig, Bit 1 (2) = Kreuzung, Bit 2 (4) = Ziel
 *       nah/mitte/fern  Versatz der Streckenmitte in drei Bildzeilen,
 *                  in Promille der halben Spurbreite: -2000..2000, + = Mitte liegt rechts
 *       qualitaet  0..100 (Anteil der Bildzeilen mit beiden Raendern)
 *       CS         XOR aller Zeichen zwischen '$' und '*', zwei Hex-Ziffern (z.B. 5A)
 *     Beispiel: $L,17,1,-120,-80,40,93*4E
 *
 * K64 -> Kamera (10x pro Sekunde, zur Anzeige / Aufzeichnung):
 *     $S,<seq>,<modus>,<zustand>,<stopgrund>,<lenkung>,<servo_us>,<esc_us>,<ubat_cV>*<CS>\n
 *
 * Volle Beschreibung: Kamera/Schnittstelle_Kamera_K64.md
 */
#ifndef CAMPROTO_H
#define CAMPROTO_H

#include <stdint.h>

#define CAMPROTO_MAX_LINE 96

#define CAM_FLAG_VALID    0x01u
#define CAM_FLAG_CROSSING 0x02u
#define CAM_FLAG_FINISH   0x04u

#define CAM_OFF_LIMIT     2000

typedef struct
{
    char type;          /* 'L' */
    uint8_t seq;
    uint8_t flags;      /* CAM_FLAG_... */
    int16_t off[3];     /* nah, mitte, fern (Promille der halben Spurbreite) */
    uint8_t quality;    /* 0..100 */
} CamMsg;

typedef struct
{
    char line[CAMPROTO_MAX_LINE];
    uint8_t len;
    uint8_t active;         /* '$' gesehen, sammle Zeichen */
    uint32_t n_ok;          /* gueltige Nachrichten */
    uint32_t n_bad_cs;      /* Pruefsumme falsch (Stoerung auf der Leitung?) */
    uint32_t n_bad_fmt;     /* Format falsch */
    uint32_t n_too_long;    /* Zeile zu lang (fehlendes Zeilenende?) */
    uint32_t n_unknown;     /* unbekannter Nachrichtentyp (wird ignoriert) */
} CamParser;

/* Ergebnis von camproto_parse_line */
#define CAMPROTO_OK          0
#define CAMPROTO_ERR_CS     -1
#define CAMPROTO_ERR_FMT    -2
#define CAMPROTO_UNKNOWN    -3

void camproto_init(CamParser *p);

/* Ein empfangenes Zeichen verarbeiten. Gibt 1 zurueck, wenn damit eine gueltige
   L-Nachricht fertig ist (steht dann in *out), sonst 0. */
int camproto_feed(CamParser *p, char c, CamMsg *out);

/* Eine Zeile ohne '$' und ohne Zeilenende auswerten. */
int camproto_parse_line(const char *s, int n, CamMsg *out);

/* XOR-Pruefsumme ueber n Zeichen */
uint8_t camproto_checksum(const char *s, int n);

/* Statuszeile K64 -> Kamera bauen. Gibt die Laenge zurueck (ohne 0).
   kp_x100 = Kp * 100, kd_ms = Kd in Millisekunden, glaett_ms = Lenk-Glaettung in Millisekunden
   (seit 08.12., fuer die Aufnahmen der Kamera) */
int camproto_format_status(char *dst, int cap, uint8_t seq, uint8_t mode, uint8_t run,
                           uint8_t stop_reason, int16_t steer_permille, uint16_t servo_us,
                           uint16_t esc_us, uint16_t ubat_centivolt, uint16_t kp_x100,
                           uint16_t kd_ms, uint16_t glaett_ms);

#endif
