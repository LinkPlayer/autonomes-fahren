/* liest Zeichen von stdin, gibt jede erkannte L-Nachricht als Zahlen aus (Test Python <-> C) */
#include <stdio.h>
#include "Car/camproto.h"
int main(void) {
    CamParser p; CamMsg m; int c;
    camproto_init(&p);
    while ((c = getchar()) != EOF)
        if (camproto_feed(&p, (char)c, &m))
            printf("%u %u %d %d %d %u\n", m.seq, m.flags, m.off[0], m.off[1], m.off[2], m.quality);
    fprintf(stderr, "ok=%u cs=%u fmt=%u long=%u unk=%u\n", (unsigned)p.n_ok, (unsigned)p.n_bad_cs,
            (unsigned)p.n_bad_fmt, (unsigned)p.n_too_long, (unsigned)p.n_unknown);
    return 0;
}
