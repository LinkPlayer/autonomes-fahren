/*
 * camproto.c - siehe camproto.h
 */
#include "camproto.h"
#include "car_fmt.h"

void camproto_init(CamParser *p)
{
    int i;
    for (i = 0; i < CAMPROTO_MAX_LINE; i++)
    {
        p->line[i] = 0;
    }
    p->len = 0;
    p->active = 0;
    p->n_ok = 0;
    p->n_bad_cs = 0;
    p->n_bad_fmt = 0;
    p->n_too_long = 0;
    p->n_unknown = 0;
}

uint8_t camproto_checksum(const char *s, int n)
{
    uint8_t cs = 0;
    int i;
    for (i = 0; i < n; i++)
    {
        cs ^= (uint8_t)s[i];
    }
    return cs;
}

static int hexval(char c)
{
    if (c >= '0' && c <= '9')
    {
        return c - '0';
    }
    if (c >= 'A' && c <= 'F')
    {
        return c - 'A' + 10;
    }
    if (c >= 'a' && c <= 'f')
    {
        return c - 'a' + 10;
    }
    return -1;
}

/* Liest eine ganze Zahl ab s[*pos] bis zum naechsten ',' oder bis 'end'.
   Erlaubt: optionales '-', 1..6 Ziffern. Danach steht *pos hinter dem ','. */
static int read_int(const char *s, int *pos, int end, int32_t *val)
{
    int i = *pos;
    int neg = 0;
    int digits = 0;
    int32_t v = 0;
    if (i < end && s[i] == '-')
    {
        neg = 1;
        i++;
    }
    while (i < end && s[i] >= '0' && s[i] <= '9')
    {
        if (digits >= 6)
        {
            return -1;
        }
        v = v * 10 + (s[i] - '0');
        digits++;
        i++;
    }
    if (digits == 0)
    {
        return -1;
    }
    if (i < end)
    {
        if (s[i] != ',')
        {
            return -1;
        }
        i++; /* ',' ueberspringen */
    }
    *pos = i;
    *val = neg ? -v : v;
    return 0;
}

static void msg_leeren(CamMsg *out)
{
    int i;
    out->type = 0;
    out->seq = 0;
    out->flags = 0;
    out->off[0] = out->off[1] = out->off[2] = 0;
    out->quality = 0;
    out->kr = 0;
    out->has_kr = 0;
    for (i = 0; i <= CAM_NAME_MAX; i++)
    {
        out->name[i] = 0;
    }
    out->wert = 0;
}

/* $P,<name>,<wert>: Name 1..CAM_NAME_MAX Zeichen A-Z oder 0-9, beginnt mit einem Buchstaben */
static int parse_param(const char *s, int star, CamMsg *out)
{
    int pos = 2, k = 0;
    int32_t v;
    while (pos < star && s[pos] != ',')
    {
        char c = s[pos];
        if (k >= CAM_NAME_MAX || !((c >= 'A' && c <= 'Z') || (k > 0 && c >= '0' && c <= '9')))
        {
            return CAMPROTO_ERR_FMT;
        }
        out->name[k++] = c;
        pos++;
    }
    if (k == 0 || pos >= star) /* kein Name oder kein Wert */
    {
        return CAMPROTO_ERR_FMT;
    }
    out->name[k] = 0;
    pos++; /* ',' */
    if (pos >= star || read_int(s, &pos, star, &v) != 0 || pos != star)
    {
        return CAMPROTO_ERR_FMT;
    }
    out->type = 'P';
    out->wert = v;
    return CAMPROTO_OK;
}

int camproto_parse_line(const char *s, int n, CamMsg *out)
{
    int star = -1;
    int i, pos, n_felder;
    int h1, h2;
    int32_t v[7];

    msg_leeren(out);
    /* Pruefsumme: genau "*HH" am Ende */
    for (i = n - 1; i >= 0; i--)
    {
        if (s[i] == '*')
        {
            star = i;
            break;
        }
    }
    if (star < 0 || star + 3 != n)
    {
        return CAMPROTO_ERR_FMT;
    }
    h1 = hexval(s[star + 1]);
    h2 = hexval(s[star + 2]);
    if (h1 < 0 || h2 < 0)
    {
        return CAMPROTO_ERR_FMT;
    }
    if (camproto_checksum(s, star) != (uint8_t)((h1 << 4) | h2))
    {
        return CAMPROTO_ERR_CS;
    }

    /* Typ: ein Buchstabe, dann ',' */
    if (star < 2 || s[1] != ',')
    {
        return CAMPROTO_ERR_FMT;
    }
    if (s[0] == 'P')
    {
        return parse_param(s, star, out);
    }
    if (s[0] != 'L')
    {
        return CAMPROTO_UNKNOWN; /* andere Typen (spaeter z.B. 'D') still ignorieren */
    }

    /* 6 Felder (bis 2.0) oder 7 Felder (3.0: mit Kruemmung) */
    pos = 2;
    n_felder = 0;
    while (n_felder < 7 && pos < star)
    {
        if (read_int(s, &pos, star, &v[n_felder]) != 0)
        {
            return CAMPROTO_ERR_FMT;
        }
        n_felder++;
    }
    if (pos != star || n_felder < 6) /* zu viele oder zu wenige Felder */
    {
        return CAMPROTO_ERR_FMT;
    }
    if (v[0] < 0 || v[0] > 255 || v[1] < 0 || v[1] > 255 || v[5] < 0 || v[5] > 100)
    {
        return CAMPROTO_ERR_FMT;
    }
    for (i = 2; i <= 4; i++)
    {
        if (v[i] < -CAM_OFF_LIMIT || v[i] > CAM_OFF_LIMIT)
        {
            return CAMPROTO_ERR_FMT;
        }
    }
    if (n_felder == 7 && (v[6] < -CAM_KR_LIMIT || v[6] > CAM_KR_LIMIT))
    {
        return CAMPROTO_ERR_FMT;
    }
    out->type = 'L';
    out->seq = (uint8_t)v[0];
    out->flags = (uint8_t)v[1];
    out->off[0] = (int16_t)v[2];
    out->off[1] = (int16_t)v[3];
    out->off[2] = (int16_t)v[4];
    out->quality = (uint8_t)v[5];
    if (n_felder == 7)
    {
        out->kr = (int16_t)v[6];
        out->has_kr = 1;
    }
    return CAMPROTO_OK;
}

int camproto_feed(CamParser *p, char c, CamMsg *out)
{
    int r;
    if (c == '$')
    {
        p->active = 1; /* Neuanfang, auch mitten in einer kaputten Zeile */
        p->len = 0;
        return 0;
    }
    if (!p->active)
    {
        return 0;
    }
    if (c == '\n' || c == '\r')
    {
        p->active = 0;
        r = camproto_parse_line(p->line, p->len, out);
        if (r == CAMPROTO_OK)
        {
            p->n_ok++;
            return 1;
        }
        if (r == CAMPROTO_ERR_CS)
        {
            p->n_bad_cs++;
        }
        else if (r == CAMPROTO_UNKNOWN)
        {
            p->n_unknown++;
        }
        else
        {
            p->n_bad_fmt++;
        }
        return 0;
    }
    if (p->len >= CAMPROTO_MAX_LINE)
    {
        p->active = 0;
        p->n_too_long++;
        return 0;
    }
    p->line[p->len++] = c;
    return 0;
}

int camproto_format_status(char *dst, int cap, uint8_t seq, uint8_t mode, uint8_t run,
                           uint8_t stop_reason, int16_t steer_permille, uint16_t servo_us,
                           uint16_t esc_us, uint16_t ubat_centivolt, uint16_t kp_x100,
                           uint16_t kd_ms, uint16_t glaett_ms, uint16_t werte)
{
    StrBuf b;
    uint8_t cs;
    sb_init(&b, dst, cap);
    sb_str(&b, "$S,");
    sb_int(&b, seq);
    sb_char(&b, ',');
    sb_int(&b, mode);
    sb_char(&b, ',');
    sb_int(&b, run);
    sb_char(&b, ',');
    sb_int(&b, stop_reason);
    sb_char(&b, ',');
    sb_int(&b, steer_permille);
    sb_char(&b, ',');
    sb_int(&b, servo_us);
    sb_char(&b, ',');
    sb_int(&b, esc_us);
    sb_char(&b, ',');
    sb_int(&b, ubat_centivolt);
    sb_char(&b, ',');
    sb_int(&b, kp_x100);
    sb_char(&b, ',');
    sb_int(&b, kd_ms);
    sb_char(&b, ',');
    sb_int(&b, glaett_ms);
    sb_char(&b, ',');
    sb_int(&b, werte);
    cs = camproto_checksum(b.buf + 1, b.len - 1);
    sb_char(&b, '*');
    sb_hex2(&b, cs);
    sb_char(&b, '\n');
    return b.len;
}

int camproto_format_antwort(char *dst, int cap, const char *name, int32_t wert, uint8_t status)
{
    StrBuf b;
    uint8_t cs;
    sb_init(&b, dst, cap);
    sb_str(&b, "$Q,");
    sb_str(&b, name);
    sb_char(&b, ',');
    sb_int(&b, wert);
    sb_char(&b, ',');
    sb_int(&b, status);
    cs = camproto_checksum(b.buf + 1, b.len - 1);
    sb_char(&b, '*');
    sb_hex2(&b, cs);
    sb_char(&b, '\n');
    return b.len;
}
