/*
 * car_fmt.c - siehe car_fmt.h
 */
#include "car_fmt.h"

void sb_init(StrBuf *b, char *buf, int cap)
{
    b->buf = buf;
    b->len = 0;
    b->cap = cap;
    if (cap > 0)
    {
        buf[0] = 0;
    }
}

void sb_char(StrBuf *b, char c)
{
    if (b->len + 1 < b->cap)
    {
        b->buf[b->len++] = c;
        b->buf[b->len] = 0;
    }
}

void sb_str(StrBuf *b, const char *s)
{
    while (*s)
    {
        sb_char(b, *s++);
    }
}

static void sb_uint(StrBuf *b, uint32_t u)
{
    char tmp[10];
    int n = 0;
    do
    {
        tmp[n++] = (char)('0' + (u % 10u));
        u /= 10u;
    } while (u != 0u && n < (int)sizeof(tmp));
    while (n > 0)
    {
        sb_char(b, tmp[--n]);
    }
}

void sb_int(StrBuf *b, int32_t v)
{
    if (v < 0)
    {
        sb_char(b, '-');
        sb_uint(b, (uint32_t)(-(v + 1)) + 1u); /* auch fuer INT32_MIN korrekt */
    }
    else
    {
        sb_uint(b, (uint32_t)v);
    }
}

void sb_fix(StrBuf *b, int32_t v, int decimals)
{
    uint32_t div = 1u;
    uint32_t u, ip, fp;
    char tmp[9];
    int k;
    if (decimals < 0)
    {
        decimals = 0;
    }
    if (decimals > 9)
    {
        decimals = 9;
    }
    for (k = 0; k < decimals; k++)
    {
        div *= 10u;
    }
    if (v < 0)
    {
        sb_char(b, '-');
        u = (uint32_t)(-(v + 1)) + 1u; /* auch fuer INT32_MIN korrekt */
    }
    else
    {
        u = (uint32_t)v;
    }
    ip = u / div;
    fp = u % div;
    sb_uint(b, ip);
    if (decimals > 0)
    {
        sb_char(b, '.');
        for (k = decimals - 1; k >= 0; k--) /* genau 'decimals' Ziffern, mit fuehrenden Nullen */
        {
            tmp[k] = (char)('0' + (fp % 10u));
            fp /= 10u;
        }
        for (k = 0; k < decimals; k++)
        {
            sb_char(b, tmp[k]);
        }
    }
}

void sb_float(StrBuf *b, float v, int decimals)
{
    float scale = 1.0f;
    int i;
    int32_t iv;
    for (i = 0; i < decimals; i++)
    {
        scale *= 10.0f;
    }
    v *= scale;
    if (v > 2.0e9f)
    {
        v = 2.0e9f;
    }
    if (v < -2.0e9f)
    {
        v = -2.0e9f;
    }
    iv = (int32_t)(v >= 0.0f ? v + 0.5f : v - 0.5f);
    sb_fix(b, iv, decimals);
}

void sb_hex2(StrBuf *b, uint8_t v)
{
    static const char hx[] = "0123456789ABCDEF";
    sb_char(b, hx[(v >> 4) & 0x0Fu]);
    sb_char(b, hx[v & 0x0Fu]);
}
