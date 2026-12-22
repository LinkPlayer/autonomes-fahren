/*
 * camproto.h - Protokoll Kamera <-> K64 (Textzeilen ueber UART, 115200 Baud, 8N1)
 *
 * Kamera -> K64 (jedes Bild eine Zeile):
 *     $L,<seq>,<flags>,<nah>,<mitte>,<fern>,<qualitaet>[,<kruemmung>]*<CS>\n
 *       seq        0..255, zaehlt hoch (Luecken = verlorene Nachrichten)
 *       flags      Bit 0 (1) = Linie gueltig, Bit 1 (2) = Kreuzung, Bit 2 (4) = Ziel
 *       nah/mitte/fern  Versatz der Streckenmitte in drei Bildzeilen,
 *                  in Promille der halben Spurbreite: -2000..2000, + = Mitte liegt rechts
 *                  (Kamera 3.0: im Abstand KAM_ZIEL_MM von der Hinterachse, Promille von KAM_HALB_MM)
 *       qualitaet  0..100 (Anteil der Bildzeilen mit beiden Raendern)
 *       kruemmung  (seit 3.0, darf fehlen) Kruemmung voraus in 1/km, + = Rechtskurve, -5000..5000
 *       CS         XOR aller Zeichen zwischen '$' und '*', zwei Hex-Ziffern (z.B. 5A)
 *     Beispiel: $L,17,1,-120,-80,40,93*4E
 *
 * Kamera -> K64 (seit 3.0, Einstellwerte aus Kamera/einstellungen.py):
 *     $P,<name>,<wert>*<CS>\n          z. B. $P,KP,130*..   (Namen und Grenzen: car_app.c, car_config.h)
 *
 * K64 -> Kamera (10x pro Sekunde, zur Anzeige / Aufzeichnung):
 *     $S,<seq>,<modus>,<zustand>,<stopgrund>,<lenkung>,<servo_us>,<esc_us>,<ubat_cV>,
 *        <kp_x100>,<kd_ms>,<glaett_ms>,<werte>*<CS>\n
 *   und als Antwort auf $P:
 *     $Q,<name>,<wert>,<status>*<CS>\n   status 0 uebernommen, 1 Grenze, 2 nicht im Stand, 3 unbekannt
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
#define CAM_KR_LIMIT      5000   /* Kruemmung in 1/km */
#define CAM_NAME_MAX      6      /* Laenge eines Namens in $P */

typedef struct
{
    char type;          /* 'L' (Linie) oder 'P' (Einstellwert) */
    uint8_t seq;
    uint8_t flags;      /* CAM_FLAG_... */
    int16_t off[3];     /* nah, mitte, fern (Promille der halben Spurbreite) */
    uint8_t quality;    /* 0..100 */
    int16_t kr;         /* Kruemmung voraus in 1/km (+ = rechts), 0 wenn nicht geschickt */
    uint8_t has_kr;     /* 1 = Kamera hat das Feld geschickt (3.0) */
    char name[CAM_NAME_MAX + 1]; /* nur 'P': Name, z. B. "KP" */
    int32_t wert;       /* nur 'P': Wert */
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
   L- oder P-Nachricht fertig ist (steht dann in *out, out->type sagt welche), sonst 0. */
int camproto_feed(CamParser *p, char c, CamMsg *out);

/* Eine Zeile ohne '$' und ohne Zeilenende auswerten. */
int camproto_parse_line(const char *s, int n, CamMsg *out);

/* XOR-Pruefsumme ueber n Zeichen */
uint8_t camproto_checksum(const char *s, int n);

/* Statuszeile K64 -> Kamera bauen. Gibt die Laenge zurueck (ohne 0).
   kp_x100 = Kp * 100, kd_ms = Kd in Millisekunden, glaett_ms = Lenk-Glaettung in Millisekunden
   (seit 08.12., fuer die Aufnahmen der Kamera), werte = Zahl der von der Kamera uebernommenen
   Einstellwerte (seit 3.0) */
int camproto_format_status(char *dst, int cap, uint8_t seq, uint8_t mode, uint8_t run,
                           uint8_t stop_reason, int16_t steer_permille, uint16_t servo_us,
                           uint16_t esc_us, uint16_t ubat_centivolt, uint16_t kp_x100,
                           uint16_t kd_ms, uint16_t glaett_ms, uint16_t werte);

/* Antwort auf $P bauen: $Q,<name>,<wert>,<status>*CS. Gibt die Laenge zurueck (ohne 0). */
#define CAMPROTO_Q_OK       0
#define CAMPROTO_Q_GRENZE   1
#define CAMPROTO_Q_FAEHRT   2
#define CAMPROTO_Q_NAME     3
int camproto_format_antwort(char *dst, int cap, const char *name, int32_t wert, uint8_t status);

#endif
