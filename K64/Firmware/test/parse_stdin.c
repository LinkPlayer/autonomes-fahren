/* liest Zeichen von stdin und gibt jede erkannte Nachricht als Zahlen aus (Test Python <-> C):
     L <seq> <flags> <nah> <mitte> <fern> <qualitaet> <hat_kruemmung> <kruemmung>
     P <name> <wert>   und dahinter die Antwort des K64:  Q <$Q-Zeile>
   Am Ende eine Statuszeile des K64 mit festen Werten:     S <$S-Zeile> */
#include <stdio.h>
#include "Car/camproto.h"
int main(void) {
    CamParser p; CamMsg m; int c, n; char buf[128];
    camproto_init(&p);
    while ((c = getchar()) != EOF)
        if (camproto_feed(&p, (char)c, &m)) {
            if (m.type == 'P') {
                printf("P %s %ld\n", m.name, (long)m.wert);
                n = camproto_format_antwort(buf, (int)sizeof buf, m.name, m.wert, (uint8_t)(m.wert & 3));
                printf("Q %.*s", n, buf);
            } else {
                printf("L %u %u %d %d %d %u %u %d\n", m.seq, m.flags, m.off[0], m.off[1], m.off[2], m.quality,
                       m.has_kr, m.kr);
            }
        }
    n = camproto_format_status(buf, (int)sizeof buf, 79, 3, 2, 7, -84, 1386, 1070, 733, 130, 80, 120, 11);
    printf("S %.*s", n, buf);
    fprintf(stderr, "ok=%u cs=%u fmt=%u long=%u unk=%u\n", (unsigned)p.n_ok, (unsigned)p.n_bad_cs,
            (unsigned)p.n_bad_fmt, (unsigned)p.n_too_long, (unsigned)p.n_unknown);
    return 0;
}
