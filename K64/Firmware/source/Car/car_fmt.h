/*
 * car_fmt.h - kleine Text-Bausteine ohne printf (laeuft auch ohne Debugger).
 */
#ifndef CAR_FMT_H
#define CAR_FMT_H

#include <stdint.h>

typedef struct
{
    char *buf;
    int len;
    int cap; /* Groesse von buf inkl. abschliessender 0 */
} StrBuf;

void sb_init(StrBuf *b, char *buf, int cap);
void sb_char(StrBuf *b, char c);
void sb_str(StrBuf *b, const char *s);
void sb_int(StrBuf *b, int32_t v);
/* Festkomma: sb_fix(b, 1234, 2) -> "12.34", sb_fix(b, -5, 2) -> "-0.05" */
void sb_fix(StrBuf *b, int32_t v, int decimals);
/* float mit 'decimals' Nachkommastellen (gerundet) */
void sb_float(StrBuf *b, float v, int decimals);
void sb_hex2(StrBuf *b, uint8_t v);

#endif
