/*
 * test_host.c - Tests der hardwareunabhaengigen Teile am PC
 *
 *   gcc -std=c99 -Wall -Wextra -I../source -o test_host test_host.c \
 *       ../source/Car/camproto.c ../source/Car/controller.c \
 *       ../source/Car/car_logic.c ../source/Car/car_fmt.c ../source/Car/car_app.c -lm && ./test_host
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "Car/car_config.h"
#include "Car/camproto.h"
#include "Car/controller.h"
#include "Car/car_logic.h"
#include "Car/car_fmt.h"
#include "Car/car_app.h"

static int g_fail = 0, g_ok = 0;
#define CHECK(cond)                                                            \
    do                                                                         \
    {                                                                          \
        if (cond)                                                              \
            g_ok++;                                                            \
        else                                                                   \
        {                                                                      \
            g_fail++;                                                          \
            printf("FEHLER %s:%d: %s\n", __FILE__, __LINE__, #cond);           \
        }                                                                      \
    } while (0)
#define NEAR(a, b, tol) (fabs((double)(a) - (double)(b)) <= (tol))

/* ---- Hilfen ----------------------------------------------------------- */
static int make_L(char *dst, int seq, int flags, int a, int b, int c, int q)
{
    char body[80];
    int n = snprintf(body, sizeof body, "L,%d,%d,%d,%d,%d,%d", seq, flags, a, b, c, q);
    return snprintf(dst, 100, "$%s*%02X\n", body, camproto_checksum(body, n));
}

/* beliebige Zeile ohne '$' mit Pruefsumme und Zeilenende versehen */
static int make_line(char *dst, const char *body)
{
    return snprintf(dst, 100, "$%s*%02X\n", body, camproto_checksum(body, (int)strlen(body)));
}

static int feed_str(CamParser *p, const char *s, CamMsg *m)
{
    int got = 0;
    while (*s)
    {
        got += camproto_feed(p, *s++, m);
    }
    return got;
}

/* ---- car_fmt ---------------------------------------------------------- */
static void test_fmt(void)
{
    char buf[64];
    StrBuf b;
    sb_init(&b, buf, sizeof buf);
    sb_int(&b, -2147483647 - 1);
    CHECK(strcmp(buf, "-2147483648") == 0);
    sb_init(&b, buf, sizeof buf);
    sb_fix(&b, 1234, 2);
    sb_char(&b, ' ');
    sb_fix(&b, -5, 2);
    sb_char(&b, ' ');
    sb_fix(&b, 7, 0);
    sb_char(&b, ' ');
    sb_fix(&b, 100, 3);
    CHECK(strcmp(buf, "12.34 -0.05 7 0.100") == 0);
    sb_init(&b, buf, sizeof buf);
    sb_float(&b, 1.2345f, 2);
    sb_char(&b, ' ');
    sb_float(&b, -0.0049f, 2);
    sb_char(&b, ' ');
    sb_float(&b, -0.006f, 2);
    CHECK(strcmp(buf, "1.23 0.00 -0.01") == 0);
    /* Ueberlauf-Schutz */
    sb_init(&b, buf, 6);
    sb_str(&b, "abcdefghij");
    CHECK(strcmp(buf, "abcde") == 0);
    sb_init(&b, buf, sizeof buf);
    sb_hex2(&b, 0x5A);
    CHECK(strcmp(buf, "5A") == 0);
}

/* ---- camproto --------------------------------------------------------- */
static void test_proto(void)
{
    CamParser p;
    CamMsg m;
    char line[128];
    char st[96];
    int n;

    camproto_init(&p);
    make_L(line, 17, 1, -120, -80, 40, 93);
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.seq == 17 && m.flags == 1 && m.off[0] == -120 && m.off[1] == -80 && m.off[2] == 40 &&
          m.quality == 93);

    /* Beispiel aus der Doku muss stimmen */
    CHECK(feed_str(&p, "$L,17,1,-120,-80,40,93*4E\n", &m) == 1);

    /* CRLF, kleine Hex-Ziffern */
    {
        char body[] = "L,1,3,0,0,0,100";
        snprintf(line, sizeof line, "$%s*%02x\r\n", body, camproto_checksum(body, (int)strlen(body)));
        CHECK(feed_str(&p, line, &m) == 1);
        CHECK(m.flags == 3 && m.quality == 100);
    }

    /* falsche Pruefsumme */
    camproto_init(&p);
    CHECK(feed_str(&p, "$L,17,1,-120,-80,40,93*2C\n", &m) == 0);
    CHECK(p.n_bad_cs == 1);

    /* Muell vor der Nachricht, abgebrochene Nachricht, dann gueltige */
    camproto_init(&p);
    make_L(line, 5, 1, 1, 2, 3, 4);
    CHECK(feed_str(&p, "xx$L,1,1,2", &m) == 0);
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.seq == 5);

    /* Formatfehler */
    camproto_init(&p);
    {
        const char *bad[] = {"L,1,1,2,3,4", "L,1,1,2,3,4,5,6,7", "L,1,1,2,3,4,5,5001", "L,1,1,2,3,4,5,-5001",
                             "L,1,1,2,,4,5", "L,1,1,2,3,4,101",
                             "L,256,1,2,3,4,5", "L,1,1,2001,3,4,5", "L,1,1,-2001,3,4,5",
                             "L,1,1,2,3,4,5x", "L1,1,2,3,4,5", "L,1,1,2,3,4,-5",
                             "L,1,1,1234567,3,4,5", "L,-,1,2,3,4,5", ""};
        int i;
        for (i = 0; i < (int)(sizeof bad / sizeof bad[0]); i++)
        {
            int len = (int)strlen(bad[i]);
            snprintf(line, sizeof line, "$%s*%02X\n", bad[i], camproto_checksum(bad[i], len));
            CHECK(feed_str(&p, line, &m) == 0);
        }
        CHECK(p.n_bad_fmt == (uint32_t)(sizeof bad / sizeof bad[0]));
    }
    /* Grenzwerte gerade noch erlaubt */
    make_L(line, 255, 255, -2000, 2000, 0, 0);
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.off[0] == -2000 && m.off[1] == 2000 && m.seq == 255);

    /* fehlende Pruefsumme */
    camproto_init(&p);
    CHECK(feed_str(&p, "$L,1,1,2,3,4,5\n", &m) == 0);
    CHECK(p.n_bad_fmt == 1);

    /* unbekannter Typ wird still ignoriert */
    {
        char body[] = "D,hallo";
        snprintf(line, sizeof line, "$%s*%02X\n", body, camproto_checksum(body, (int)strlen(body)));
        camproto_init(&p);
        CHECK(feed_str(&p, line, &m) == 0);
        CHECK(p.n_unknown == 1 && p.n_bad_fmt == 0);
    }

    /* zu lange Zeile, danach wieder synchron */
    camproto_init(&p);
    {
        int i;
        camproto_feed(&p, '$', &m);
        for (i = 0; i < 200; i++)
        {
            camproto_feed(&p, '1', &m);
        }
        CHECK(p.n_too_long == 1);
        make_L(line, 9, 1, 0, 0, 0, 50);
        CHECK(feed_str(&p, line, &m) == 1);
    }

    /* zwei Nachrichten direkt hintereinander, auch zeichenweise zerlegt */
    camproto_init(&p);
    {
        char two[256];
        int a = make_L(two, 1, 1, 10, 20, 30, 40);
        make_L(two + a, 2, 1, -10, -20, -30, 50);
        CHECK(feed_str(&p, two, &m) == 2);
        CHECK(m.seq == 2 && m.off[2] == -30);
    }

    /* 3.0: siebtes Feld Kruemmung (1/km); ohne das Feld: 0 */
    camproto_init(&p);
    make_line(line, "L,3,1,10,20,30,40,2222");
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.type == 'L' && m.has_kr == 1 && m.kr == 2222 && m.off[2] == 30 && m.quality == 40);
    make_line(line, "L,4,1,10,20,30,40,-5000");
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.has_kr == 1 && m.kr == -5000);
    make_line(line, "L,5,1,10,20,30,40");
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.has_kr == 0 && m.kr == 0);

    /* 3.0: Einstellwert $P */
    camproto_init(&p);
    make_line(line, "P,KP,130");
    CHECK(feed_str(&p, line, &m) == 1);
    CHECK(m.type == 'P' && strcmp(m.name, "KP") == 0 && m.wert == 130);
    make_line(line, "P,MESS,3000");
    CHECK(feed_str(&p, line, &m) == 1 && strcmp(m.name, "MESS") == 0 && m.wert == 3000);
    make_line(line, "P,P1,-4");
    CHECK(feed_str(&p, line, &m) == 1 && strcmp(m.name, "P1") == 0 && m.wert == -4);
    {
        const char *bad[] = {"P,kp,1", "P,,1", "P,KP", "P,KP,", "P,ZULANGE,1", "P,1A,5", "P,KP,1,2", "P,K-P,1",
                             "P,KP,x"};
        int i;
        camproto_init(&p);
        for (i = 0; i < (int)(sizeof bad / sizeof bad[0]); i++)
        {
            make_line(line, bad[i]);
            CHECK(feed_str(&p, line, &m) == 0);
        }
        CHECK(p.n_bad_fmt == (uint32_t)(sizeof bad / sizeof bad[0]));
    }

    /* Statuszeile: Format und Pruefsumme (seit 3.0 mit Zahl der Kamera-Werte am Ende) */
    n = camproto_format_status(st, sizeof st, 7, 0, 3, 0, -150, 1455, 1560, 1184, 130, 80, 120, 12);
    CHECK(n == (int)strlen(st));
    CHECK(strncmp(st, "$S,7,0,3,0,-150,1455,1560,1184,130,80,120,12*", 45) == 0);
    {
        unsigned cs = 0;
        sscanf(st + 45, "%2X", &cs);
        CHECK(cs == camproto_checksum(st + 1, 43));
        CHECK(st[n - 1] == '\n');
    }
    /* Antwort auf $P */
    n = camproto_format_antwort(st, sizeof st, "GAS", 90, CAMPROTO_Q_GRENZE);
    CHECK(n == (int)strlen(st) && strncmp(st, "$Q,GAS,90,1*", 12) == 0 && st[n - 1] == '\n');
    {
        unsigned cs = 0;
        sscanf(st + 12, "%2X", &cs);
        CHECK(cs == camproto_checksum(st + 1, 10));
    }
}

/* ---- Regler ------------------------------------------------------------ */
static void test_pd(void)
{
    PdCtrl c;
    float u;
    int i;
    pd_init(&c, 1.0f, 0.0f, 8.0f);
    u = pd_update(&c, 0.3f, 0.02f);
    CHECK(NEAR(u, 0.3f, 1e-6));
    u = pd_update(&c, 5.0f, 0.02f);
    CHECK(NEAR(u, 1.0f, 1e-6)); /* begrenzt */
    u = pd_update(&c, -5.0f, 0.02f);
    CHECK(NEAR(u, -1.0f, 1e-6));

    /* D-Anteil: erster Aufruf ohne Ableitung, Sprung danach daempft */
    pd_init(&c, 0.0f, 0.1f, 1000.0f); /* hohe Grenzfrequenz = fast ungefiltert */
    u = pd_update(&c, 0.0f, 0.02f);
    CHECK(NEAR(u, 0.0f, 1e-6));
    u = pd_update(&c, 0.1f, 0.02f); /* de/dt = 5/s -> 0.5 * (fast 1) */
    CHECK(u > 0.45f && u <= 0.5f);

    /* Filter: Ableitung einer Rampe konvergiert gegen die Steigung */
    pd_init(&c, 0.0f, 1.0f, 8.0f);
    for (i = 0; i < 100; i++)
    {
        u = pd_update(&c, 0.002f * (float)i, 0.02f); /* Steigung 0.1/s */
    }
    CHECK(NEAR(c.d_filt, 0.1f, 1e-3));

    /* dt-Begrenzung: dt=0 darf nicht durch 0 teilen */
    pd_init(&c, 0.0f, 1.0f, 8.0f);
    pd_update(&c, 0.0f, 0.02f);
    u = pd_update(&c, 0.01f, 0.0f);
    CHECK(u == u && u <= 1.0f && u >= -1.0f);

    /* Reset */
    pd_reset(&c);
    CHECK(c.has_prev == 0 && c.d_filt == 0.0f);
}

/* ---- Abbildungen ------------------------------------------------------- */
static void test_maps(void)
{
    CamMsg m;
    memset(&m, 0, sizeof m);
    m.type = 'L';
    m.flags = 1;
    m.quality = 100;
    CHECK(logic_steer_to_us(0.0f) == SERVO_CENTER_US);
    CHECK(logic_steer_to_us(1.0f) == SERVO_RIGHT_US);
    CHECK(logic_steer_to_us(-1.0f) == SERVO_LEFT_US);
    CHECK(logic_steer_to_us(5.0f) == SERVO_RIGHT_US);
    CHECK(logic_steer_to_us(NAN) == SERVO_CENTER_US);
    /* halber Ausschlag; +-1 us wegen Rundung (Mitte + Grenze kann ungerade sein) */
    CHECK(abs((int)logic_steer_to_us(0.5f) - (SERVO_CENTER_US + SERVO_RIGHT_US) / 2) <= 1);

    CHECK(logic_thr_to_us(0.0f) == ESC_NEUTRAL_US);
    CHECK(logic_thr_to_us(-1.0f) == ESC_NEUTRAL_US);
    CHECK(logic_thr_to_us(NAN) == ESC_NEUTRAL_US);
    CHECK(logic_thr_to_us(1.0f) == ESC_NEUTRAL_US + ESC_FWD_SIGN * ESC_FWD_MAX_US);
    CHECK(logic_thr_to_us(9.0f) == ESC_NEUTRAL_US + ESC_FWD_SIGN * ESC_FWD_MAX_US);
    CHECK(logic_thr_to_us(0.0001f) == ESC_NEUTRAL_US + ESC_FWD_SIGN * ESC_FWD_START_US);

    m.off[0] = 1000;
    m.off[1] = 1000;
    m.off[2] = 1000;
    CHECK(NEAR(logic_cam_error(&m), 1.0f, 1e-5));
    m.off[0] = -500;
    m.off[1] = 0;
    m.off[2] = 0;
    CHECK(NEAR(logic_cam_error(&m), -500.0f * CTRL_W_NEAR * CTRL_ERR_SCALE, 1e-5));

    CHECK(NEAR(logic_tune_factor(0.0f), 0.5f, 1e-6));
    CHECK(NEAR(logic_tune_factor(0.5f), 1.0f, 1e-6));
    CHECK(NEAR(logic_tune_factor(1.0f), 2.0f, 1e-6));
    CHECK(logic_pot_deadzone(0.02f) == 0.0f);
    CHECK(NEAR(logic_pot_deadzone(1.0f), 1.0f, 1e-6));

    CHECK(logic_mode_from_dip(false, false) == MODE_FAHREN);
    CHECK(logic_mode_from_dip(true, false) == MODE_SERVO_KAL);
    CHECK(logic_mode_from_dip(false, true) == MODE_LENKTEST);
    CHECK(logic_mode_from_dip(true, true) == MODE_MESSFAHRT);
    CHECK(strcmp(logic_mode_name(MODE_MESSFAHRT), "MESSFAHRT") == 0);
    CHECK(strcmp(logic_stop_name(STOP_MESS_ENDE), "Messfahrt zu Ende") == 0);
}

/* ---- Taster ------------------------------------------------------------ */
static void test_button(void)
{
    Button b = {0};
    uint32_t t = 0;
    int presses = 0, repeats = 0, i;
    /* Prellen: kurz an/aus darf nichts ausloesen */
    button_update(&b, true, t += 10);
    button_update(&b, false, t += 10);
    button_update(&b, true, t += 10);
    button_update(&b, true, t += 10);
    CHECK(!b.state);
    button_update(&b, true, t += 10);
    CHECK(b.state && b.pressed);
    /* 2 s festhalten: Wiederholung ab 500 ms alle 100 ms */
    for (i = 0; i < 200; i++)
    {
        button_update(&b, true, t += 10);
        presses += b.pressed;
        repeats += b.repeat;
    }
    CHECK(presses == 0);
    CHECK(repeats >= 14 && repeats <= 16);
    for (i = 0; i < 5; i++)
    {
        button_update(&b, false, t += 10);
    }
    CHECK(!b.state);
}

/* ---- Zustandsautomat --------------------------------------------------- */
typedef struct
{
    Logic L;
    LogicIn in;
    LogicOut out;
} Sim;

static void sim_init(Sim *s)
{
    memset(s, 0, sizeof *s);
    logic_init(&s->L, 0);
    s->in.mode = MODE_FAHREN;
    s->in.cam_fresh = true;
    s->in.line_ok = true;
}

/* n Schritte zu 10 ms; Tastendruck nur im ersten Schritt */
static void sim_run(Sim *s, int n)
{
    int i;
    for (i = 0; i < n; i++)
    {
        s->in.now_ms += 10;
        logic_step(&s->L, &s->in, &s->out);
        s->in.sw1_pressed = false;
        s->in.sw2_pressed = false;
        s->in.sw1_repeat = false;
        s->in.sw2_repeat = false;
        /* Sicherheits-Invariante: ausser beim Fahren immer NEUTRAL */
        if (s->L.run != RUN_DRIVING && s->out.esc_us != ESC_NEUTRAL_US)
        {
            g_fail++;
            printf("FEHLER: Gas ohne FAEHRT (t=%u)\n", (unsigned)s->in.now_ms);
        }
        /* nie ueber die Grenze */
        if (s->out.esc_us > ESC_NEUTRAL_US + ESC_FWD_MAX_US ||
            s->out.esc_us < ESC_NEUTRAL_US - ESC_FWD_MAX_US)
        {
            g_fail++;
            printf("FEHLER: ESC ausserhalb der Grenzen\n");
        }
    }
}

static void test_logic(void)
{
    Sim s;

    /* Startphase: 3 s NEUTRAL, Start wird ignoriert */
    sim_init(&s);
    s.in.motor_enable = true;
    s.in.pot1 = 1.0f;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_ARMING);
    s.in.sw1_pressed = true;
    sim_run(&s, 100);
    CHECK(s.L.run == RUN_ARMING);
    CHECK(s.out.esc_us == ESC_NEUTRAL_US);
    sim_run(&s, 250);
    CHECK(s.L.run == RUN_READY);
    /* FAHREN im Stand: Raeder gerade, auch wenn die Kamera Lenken verlangt (04.12.) */
    s.in.steer_cmd = 1.0f;
    sim_run(&s, 5);
    CHECK(s.out.servo_us == SERVO_CENTER_US);

    /* Start -> Countdown -> Fahrt, Rampe */
    s.in.sw1_pressed = true;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_COUNTDOWN);
    sim_run(&s, START_DELAY_MS / 10 - 2);
    CHECK(s.L.run == RUN_COUNTDOWN);
    CHECK(s.out.esc_us == ESC_NEUTRAL_US);
    CHECK(s.out.servo_us == SERVO_CENTER_US);
    sim_run(&s, 2);
    CHECK(s.L.run == RUN_DRIVING);
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_RIGHT_US);   /* beim Fahren folgt die Lenkung der Kamera */
    s.in.steer_cmd = 0.0f;
    sim_run(&s, 10); /* 100 ms Rampe -> Gas ~0.08 */
    CHECK(s.out.thr > 0.05f && s.out.thr < 0.12f);
    sim_run(&s, 200); /* nach 2 s voll: Poti 1 ganz rechts = POTI_GAS_MAX_US, nicht ESC_FWD_MAX_US */
    CHECK(NEAR(s.out.thr, logic_pot_gas(1.0f), 1e-6));
    CHECK(s.out.esc_us == ESC_NEUTRAL_US + ESC_FWD_SIGN * POTI_GAS_MAX_US);
    CHECK(s.out.leds & 0x08u);
    /* Gas runter wirkt sofort */
    s.in.pot1 = 0.0f;
    sim_run(&s, 1);
    CHECK(s.out.esc_us == ESC_NEUTRAL_US && s.L.run == RUN_DRIVING);
    s.in.pot1 = 1.0f;

    /* Kamera-Timeout -> Stopp, bleibt gestoppt, auch wenn Kamera wiederkommt */
    s.in.cam_fresh = false;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY && s.L.stop == STOP_CAM_TIMEOUT);
    s.in.cam_fresh = true;
    sim_run(&s, 100);
    CHECK(s.L.run == RUN_READY && s.out.esc_us == ESC_NEUTRAL_US);

    /* Start ohne Linie wird abgelehnt */
    s.in.line_ok = false;
    s.in.sw1_pressed = true;
    s.in.now_ms += 10;
    logic_step(&s.L, &s.in, &s.out);
    s.in.sw1_pressed = false;
    CHECK(s.L.run == RUN_READY && s.out.refused == STOP_LINE_LOST);
    s.in.line_ok = true;

    /* Linie verloren waehrend der Fahrt */
    s.in.sw1_pressed = true;
    sim_run(&s, START_DELAY_MS / 10 + 5);
    CHECK(s.L.run == RUN_DRIVING);
    s.in.line_ok = false;
    sim_run(&s, 1);
    CHECK(s.L.stop == STOP_LINE_LOST && s.L.run == RUN_READY);
    s.in.line_ok = true;
    sim_run(&s, START_SPERRE_MS / 10);

    /* DIP1 aus waehrend Countdown */
    s.in.sw1_pressed = true;
    sim_run(&s, 10);
    CHECK(s.L.run == RUN_COUNTDOWN);
    s.in.motor_enable = false;
    sim_run(&s, 1);
    CHECK(s.L.stop == STOP_MOTOR_OFF);
    sim_run(&s, START_SPERRE_MS / 10);
    /* Start mit DIP1 aus wird abgelehnt */
    s.in.sw1_pressed = true;
    s.in.now_ms += 10;
    logic_step(&s.L, &s.in, &s.out);
    s.in.sw1_pressed = false;
    CHECK(s.out.refused == STOP_MOTOR_OFF && s.L.run == RUN_READY);
    s.in.motor_enable = true;

    /* Taster SW2 stoppt */
    s.in.sw1_pressed = true;
    sim_run(&s, START_DELAY_MS / 10 + 5);
    CHECK(s.L.run == RUN_DRIVING);
    s.in.sw2_pressed = true;
    sim_run(&s, 1);
    CHECK(s.L.stop == STOP_BUTTON);

    /* Nach einem Stopp START_SPERRE_MS lang kein neuer Start (zweimal SW1 zum Anhalten, 22.12.) */
    sim_run(&s, 10);
    s.in.sw1_pressed = true;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY && s.L.stop == STOP_BUTTON && s.out.refused == STOP_NONE);
    sim_run(&s, START_SPERRE_MS / 10 - 13);
    s.in.sw1_pressed = true;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY);
    sim_run(&s, 2);
    s.in.sw1_pressed = true;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_COUNTDOWN);
    s.in.sw1_pressed = true;                   /* SW1 stoppt auch im Countdown, gleich danach wieder gesperrt */
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY && s.L.stop == STOP_BUTTON);
    s.in.sw1_pressed = true;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY);
    sim_run(&s, START_SPERRE_MS / 10);

    /* Betriebsart wechseln waehrend der Fahrt -> Stopp */
    s.in.sw1_pressed = true;
    sim_run(&s, START_DELAY_MS / 10 + 5);
    CHECK(s.L.run == RUN_DRIVING);
    s.in.mode = MODE_LENKTEST;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY && s.L.stop == STOP_MODE_CHANGE);
    /* LENKTEST: Start-Taster tut nichts, Servo folgt Kamera */
    s.in.sw1_pressed = true;
    s.in.steer_cmd = 1.0f;
    sim_run(&s, 200);
    CHECK(s.L.run == RUN_READY && s.out.esc_us == ESC_NEUTRAL_US);
    CHECK(s.out.servo_us == SERVO_RIGHT_US);
    /* ohne Kamera: Servo in die Mitte */
    s.in.cam_fresh = false;
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_CENTER_US);
    s.in.cam_fresh = true;

    /* SERVO-KAL: Schritte, Grenzen */
    s.in.mode = MODE_SERVO_KAL;
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_CENTER_US);
    s.in.sw1_pressed = true;
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_CENTER_US + SERVO_KAL_STEP_US);
    {
        int i;
        for (i = 0; i < 300; i++)
        {
            s.in.sw2_repeat = true;
            sim_run(&s, 1);
        }
        CHECK(s.out.servo_us == SERVO_ABS_MIN_US);
    }
    /* Schwenk-Test */
    s.in.dip4 = true;
    s.in.mode = MODE_FAHREN; /* Wechsel erzwingt Neustart des Schwenks */
    sim_run(&s, 1);
    s.in.mode = MODE_SERVO_KAL;
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_LEFT_US);
    sim_run(&s, 150);
    CHECK(s.out.servo_us == SERVO_CENTER_US);
    sim_run(&s, 150);
    CHECK(s.out.servo_us == SERVO_RIGHT_US);
    s.in.dip4 = false;

    /* MESSFAHRT (frueher MOTORTEST): braucht keine Kamera; ohne Zeitgrenze und Lenkwert wie MOTORTEST */
    s.in.mode = MODE_MESSFAHRT;
    s.in.cam_fresh = false;
    s.in.line_ok = false;
    s.in.pot1 = 0.5f;
    sim_run(&s, 1);
    s.in.sw1_pressed = true;
    sim_run(&s, START_DELAY_MS / 10 + 200);
    CHECK(s.L.run == RUN_DRIVING);
    CHECK(s.out.servo_us == SERVO_CENTER_US);
    CHECK(s.out.esc_us == logic_thr_to_us(logic_pot_gas(0.5f)));
    s.in.pot1 = 1.0f;                          /* ganz rechts: nie mehr als POTI_GAS_MAX_US */
    sim_run(&s, 200);
    CHECK(s.out.esc_us == ESC_NEUTRAL_US + ESC_FWD_SIGN * POTI_GAS_MAX_US);
    s.in.motor_enable = false;
    sim_run(&s, 1);
    CHECK(s.L.run == RUN_READY && s.out.esc_us == ESC_NEUTRAL_US);
    s.in.pot1 = 0.5f;
    sim_run(&s, START_SPERRE_MS / 10);
    /* MESSFAHRT mit Lenkwert und Zeitgrenze: lenkt schon im Stand, faehrt genau mess_ms lang */
    s.in.motor_enable = true;
    s.in.mess_lenkung = -1.0f;
    s.in.mess_ms = 800;
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_LEFT_US);
    s.in.sw1_pressed = true;
    sim_run(&s, START_DELAY_MS / 10 + 1);
    CHECK(s.L.run == RUN_DRIVING && s.out.esc_us != ESC_NEUTRAL_US);
    sim_run(&s, 78);
    CHECK(s.L.run == RUN_DRIVING);
    sim_run(&s, 3);
    CHECK(s.L.run == RUN_READY && s.L.stop == STOP_MESS_ENDE && s.out.esc_us == ESC_NEUTRAL_US);
    CHECK(s.out.servo_us == SERVO_LEFT_US);
    s.in.mess_lenkung = 0.0f;
    s.in.mess_ms = 0;
    /* Gas direkt vorgegeben (3.0, FAHREN): gas_thr statt Poti 1 */
    s.in.mode = MODE_FAHREN;
    s.in.cam_fresh = true;
    s.in.line_ok = true;
    s.in.gas_direkt = true;
    s.in.gas_thr = 1.0f;
    s.in.pot1 = 0.0f;
    sim_run(&s, 1);
    s.in.sw1_pressed = true;
    sim_run(&s, START_DELAY_MS / 10 + 200);
    CHECK(s.L.run == RUN_DRIVING && s.out.esc_us == logic_thr_to_us(1.0f));
    CHECK(s.out.esc_us == ESC_NEUTRAL_US + ESC_FWD_SIGN * ESC_FWD_MAX_US);
    s.in.gas_thr = 0.25f;               /* runter sofort */
    sim_run(&s, 1);
    CHECK(s.out.esc_us == logic_thr_to_us(0.25f));
    {                                   /* hoch hoechstens ESC_RAMP_US_PER_S: 0,4 s nach dem Sprung auf Vollgas */
        int vorher = s.out.esc_us;
        s.in.gas_thr = 1.0f;
        sim_run(&s, 40);
        CHECK(abs(s.out.esc_us - vorher - (int)(0.4f * ESC_RAMP_US_PER_S)) <= 2);
    }
    s.in.gas_direkt = false;
}


/* ---- car_app: kompletter K64-Ablauf ohne Hardware ----------------------- */
static char g_log[8192];
static int g_log_n = 0;
static void test_log_fn(void *ctx, uint32_t now_ms, const char *text)
{
    int n = (int)strlen(text);
    (void)ctx;
    (void)now_ms;
    if (g_log_n + n + 2 < (int)sizeof g_log)
    {
        memcpy(g_log + g_log_n, text, (size_t)n);
        g_log_n += n;
        g_log[g_log_n++] = '\n';
        g_log[g_log_n] = 0;
    }
}

static void app_send(CarApp *a, uint32_t now, int seq, int flags, int off)
{
    char line[100];
    int i, n = make_L(line, seq & 255, flags, off, off, off, 90);
    for (i = 0; i < n; i++)
    {
        car_app_rx_char(a, line[i], now);
    }
}

/* Start-/Ziellinie: steigende Flanke zaehlen, Sperrzeit, Rundenzeit im Log */
static void test_ziel(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t;
    int seq = 0;

    memset(&io, 0, sizeof io);
    io.vbat = 11.5f;
    io.pot2 = 0.5f;
    g_log_n = 0;
    g_log[0] = 0;
    car_app_init(&a, 0, test_log_fn, NULL);
    for (t = 10; t <= 9000; t += 10)
    {
        if (t % 30 == 0)
        {
            int f = 1;
            if ((t >= 1000 && t < 1300) || (t >= 1600 && t < 1700) || (t >= 6000 && t < 6200))
            {
                f |= 4; /* Linie im Nahbereich */
            }
            app_send(&a, t, seq++, f, 0);
        }
        car_app_tick(&a, t, &io, &out);
    }
    /* 1000 ms: gezaehlt; 1600 ms: innerhalb der Sperrzeit -> nicht; 6000 ms: gezaehlt */
    CHECK(a.ziel_anzahl == 2);
    CHECK(strstr(g_log, "Start-/Ziellinie Nr. 1") != NULL);
    /* Nachrichten kommen alle 30 ms: erste Linie bei 1020 ms, zweite bei 6000 ms */
    CHECK(strstr(g_log, "Start-/Ziellinie Nr. 2 (seit der letzten 4.98 s)") != NULL);
    CHECK(out.esc_us == ESC_NEUTRAL_US); /* nur zaehlen, keine Fahrt ausgeloest */
}

static void test_app(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t;
    int seq = 0, n_status = 0, i;

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f; /* Wandler-Spannung an J2 */
    io.pot2 = 0.5f;
    g_log_n = 0;
    g_log[0] = 0;
    car_app_init(&a, 0, test_log_fn, NULL);

    /* LENKTEST (DIP3): Kamera meldet Mitte rechts -> Servo nach rechts */
    io.dip[2] = true;
    for (t = 10; t <= 1000; t += 10)
    {
        if (t % 30 == 0)
        {
            app_send(&a, t, seq++, 1, 500);
        }
        car_app_tick(&a, t, &io, &out);
        n_status += out.status_len > 0;
        if (out.status_len > 0)
        {
            CHECK(strncmp(out.status, "$S,", 3) == 0 && out.status[out.status_len - 1] == '\n');
        }
    }
    CHECK(a.mode == MODE_LENKTEST);
    CHECK(a.steer > 0.3f);
    /* lenkt nach rechts: Richtung haengt vom Einbau ab (RIGHT kann kleiner als CENTER sein) */
    CHECK((SERVO_RIGHT_US > SERVO_CENTER_US) ? (out.servo_us > SERVO_CENTER_US)
                                             : (out.servo_us < SERVO_CENTER_US));
    CHECK(out.esc_us == ESC_NEUTRAL_US);
    CHECK(n_status >= 9 && n_status <= 11); /* 10 pro Sekunde */
    CHECK(a.cam_seq_gaps == 0 && a.parser.n_ok == (uint32_t)seq);
    CHECK(strstr(g_log, "Betriebsart: LENKTEST") != NULL);
    CHECK(strstr(g_log, "LENKTEST STARTPHASE | Kamera") != NULL);

    /* FAHREN: Startphase abwarten, SW1, losfahren, dann faellt die Kamera aus */
    io.dip[2] = false;
    io.dip[0] = true; /* Motor frei */
    io.pot1 = 0.5f;
    for (; t <= 4000; t += 10)
    {
        if (t % 30 == 0)
        {
            app_send(&a, t, seq++, 1, 0);
        }
        car_app_tick(&a, t, &io, &out);
    }
    CHECK(a.logic.run == RUN_READY);
    CHECK(strstr(g_log, "Startphase vorbei") != NULL);
    io.sw1 = true; /* Taster 50 ms gedrueckt */
    for (i = 0; i < 5; i++, t += 10)
    {
        if (t % 30 == 0)
        {
            app_send(&a, t, seq++, 1, 0);
        }
        car_app_tick(&a, t, &io, &out);
    }
    io.sw1 = false;
    for (; t <= 6500; t += 10)
    {
        if (t % 30 == 0)
        {
            app_send(&a, t, seq++, 1, 0);
        }
        car_app_tick(&a, t, &io, &out);
    }
    CHECK(a.logic.run == RUN_DRIVING);
    CHECK(out.esc_us != ESC_NEUTRAL_US);
    CHECK(strstr(g_log, "FAEHRT") != NULL);
    /* Kamera schweigt: nach spaetestens CAM_TIMEOUT_MS + 10 ms Not-Stopp */
    for (i = 0; i < (CAM_TIMEOUT_MS / 10) + 2; i++, t += 10)
    {
        car_app_tick(&a, t, &io, &out);
    }
    CHECK(a.logic.run == RUN_READY && a.logic.stop == STOP_CAM_TIMEOUT);
    CHECK(out.esc_us == ESC_NEUTRAL_US);
    CHECK(strstr(g_log, "STOPP: keine Nachrichten von der Kamera") != NULL);

    /* Ueberschreiben von Kp/Kd (nur Simulation) */
    a.kp_override = 0.7f;
    a.kd_override = 0.0f;
    car_app_tick(&a, t, &io, &out);
    CHECK(a.pd.kp == 0.7f && a.pd.kd == 0.0f);

    /* Grenzen wie car_pwm.c */
    CHECK(car_app_clamp_servo(100) == SERVO_ABS_MIN_US);
    CHECK(car_app_clamp_servo(5000) == SERVO_ABS_MAX_US);
    CHECK(car_app_clamp_esc(3000) == ESC_NEUTRAL_US + ESC_FWD_MAX_US);
    CHECK(car_app_clamp_esc(0) == ESC_NEUTRAL_US - ESC_FWD_MAX_US);
}

/* ---- Lenk-Glaettung (Idee Dylan 04.12.) ------------------------------- */
static void test_glaett(void)
{
    Sim s;
    int i;
    float voll = (float)(SERVO_LEFT_US - SERVO_CENTER_US);
    float rechts = (float)(SERVO_CENTER_US - SERVO_RIGHT_US);
    float schritt;
    if (voll < 0.0f) voll = -voll;
    if (rechts < 0.0f) rechts = -rechts;
    if (rechts > voll) voll = rechts;

    /* aus: LENKTEST folgt sofort */
    sim_init(&s);
    s.in.mode = MODE_LENKTEST;
    s.in.steer_cmd = 1.0f;
    s.in.glaett_s = 0.0f;
    sim_run(&s, 2);
    CHECK(s.out.servo_us == SERVO_RIGHT_US);

    /* 0.2 s von gerade bis voll: je 10 ms hoechstens voll * 0.01 / 0.2 us */
    sim_init(&s);
    s.in.mode = MODE_LENKTEST;
    s.in.steer_cmd = 0.0f;
    s.in.glaett_s = 0.2f;
    sim_run(&s, 3);
    CHECK(s.out.servo_us == SERVO_CENTER_US);
    s.in.steer_cmd = 1.0f;                       /* Sprung nach voll rechts */
    schritt = voll * 0.01f / 0.2f;
    {
        int vorher = s.out.servo_us;
        int ok = 1;
        for (i = 0; i < 10; i++)
        {
            int d;
            sim_run(&s, 1);
            d = vorher - (int)s.out.servo_us;    /* rechts = kleinerer Puls */
            if (d < 0 || (float)d > schritt + 1.0f) ok = 0;
            vorher = s.out.servo_us;
        }
        CHECK(ok);
        /* nach 0.1 s etwa die Haelfte des Wegs bis voll rechts */
        CHECK(s.out.servo_us < SERVO_CENTER_US && s.out.servo_us > SERVO_RIGHT_US);
        CHECK((float)(SERVO_CENTER_US - s.out.servo_us) <= 10.0f * schritt + 1.0f);
    }
    sim_run(&s, 30);                             /* nach insgesamt 0.4 s: angekommen */
    CHECK(s.out.servo_us == SERVO_RIGHT_US);
    s.in.steer_cmd = 0.02f;                      /* kleine Korrektur kommt sofort an */
    sim_run(&s, 30);
    CHECK(s.out.servo_us == logic_steer_to_us(0.02f));

    /* Poti 2 -> Glaettung: Linksanschlag aus, Rechtsanschlag LENK_GLAETT_MAX_S */
    CHECK(logic_glaett_from_pot(0.0f) == 0.0f);
    CHECK(logic_glaett_from_pot(0.02f) == 0.0f);
    CHECK(fabsf(logic_glaett_from_pot(1.0f) - LENK_GLAETT_MAX_S) < 1e-6f);
    CHECK(fabsf(logic_glaett_from_pot(0.5f) - 0.5f * LENK_GLAETT_MAX_S) < 1e-6f);

    /* SERVO-KAL: keine Glaettung (Schwenktest muss sofort folgen) */
    sim_init(&s);
    s.in.mode = MODE_SERVO_KAL;
    s.in.dip4 = true;
    s.in.glaett_s = 0.4f;
    sim_run(&s, 1);
    CHECK(s.out.servo_us == SERVO_LEFT_US);
}

/* Poti 2 / DIP4 im CarApp: DIP4 aus -> Kp, DIP4 an -> Kd (bzw. Glaettung), der andere Wert bleibt */
static void tick_n(CarApp *a, uint32_t *t, CarInputs *io, CarAppOut *out, int n)
{
    int i;
    for (i = 0; i < n; i++)
    {
        *t += 10;
        car_app_tick(a, *t, io, out);
    }
}

static void test_app_poti2(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t = 0;

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f;
    io.pot2 = 0.5f;
    car_app_init(&a, 0, test_log_fn, NULL);
    a.poti_lenkung = false;                      /* alte Belegung (POTI_LENKUNG 0, Simulation) */
    io.dip[2] = true;                            /* LENKTEST */
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - CTRL_KP) < 1e-4f && fabsf(a.kd - CTRL_KD) < 1e-6f);
    io.pot2 = 1.0f;                              /* DIP4 aus: Kp x 2 */
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - 2.0f * CTRL_KP) < 1e-4f);
    CHECK(fabsf(a.kd - CTRL_KD) < 1e-6f);
    CHECK(a.glaett_s == LENK_GLAETT_S);
    io.dip[3] = true;                            /* DIP4 an */
    io.pot2 = 0.0f;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - 2.0f * CTRL_KP) < 1e-4f);  /* Kp bleibt */
#if CTRL_POT2_DIP4 == 2
    CHECK(a.glaett_s == 0.0f);
    io.pot2 = 0.5f;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.glaett_s - 0.5f * LENK_GLAETT_MAX_S) < 1e-4f);
#else
    CHECK(fabsf(a.kd - 0.5f * CTRL_KD) < 1e-6f);  /* Linksanschlag: Kd x 0.5 */
    io.pot2 = 1.0f;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kd - 2.0f * CTRL_KD) < 1e-6f);
    CHECK(a.glaett_s == LENK_GLAETT_S);
#endif
    io.dip[3] = false;                           /* zurueck: Poti 2 wieder Kp, Kd bleibt */
    io.pot2 = 0.5f;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - CTRL_KP) < 1e-4f);
#if CTRL_POT2_DIP4 != 2
    CHECK(fabsf(a.kd - 2.0f * CTRL_KD) < 1e-6f);
#endif
    /* auch in FAHREN wirken die gemerkten Werte */
    io.dip[2] = false;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - CTRL_KP) < 1e-4f);
#if CTRL_POT2_DIP4 != 2
    CHECK(fabsf(a.kd - 2.0f * CTRL_KD) < 1e-6f);
#endif
}

/* Potis seit 3.0: DIP4 an = Potis verstellen P1/P2 (ohne Kamera: Kp und Kd), DIP4 aus = ohne Wirkung */
static void send_n(CarApp *a, uint32_t *t, CarInputs *io, CarAppOut *out, int *seq, uint32_t bis)
{
    for (; *t <= bis; *t += 10)
    {
        if (*t % 30 == 0)
        {
            app_send(a, *t, (*seq)++, 1, 0);
        }
        car_app_tick(a, *t, io, out);
    }
}

static void test_app_poti_lenkung(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t = 0;
    int seq = 0;

    CHECK(fabsf(logic_kd_factor(0.0f)) < 1e-6f && fabsf(logic_kd_factor(0.5f) - 1.0f) < 1e-6f &&
          fabsf(logic_kd_factor(1.0f) - 2.0f) < 1e-6f);
    CHECK(logic_thr_to_us(logic_pot_gas(logic_gas_fest_pot())) == ESC_NEUTRAL_US + FAHR_GAS_FEST_US);

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f;
    io.pot1 = 1.0f;
    io.pot2 = 0.0f;
    car_app_init(&a, 0, test_log_fn, NULL);
    a.poti_lenkung = true;
    io.dip[2] = true;                            /* LENKTEST, DIP4 aus: Potis ohne Wirkung */
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - CTRL_KP) < 1e-4f && fabsf(a.kd - CTRL_KD) < 1e-6f && a.glaett_s == LENK_GLAETT_S);
    io.dip[3] = true;                            /* DIP4 an: Poti 1 = Kp, Poti 2 = Kd */
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - 2.0f * CTRL_KP) < 1e-4f && a.kd == 0.0f);
    io.pot1 = 0.0f;
    io.pot2 = 1.0f;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - 0.5f * CTRL_KP) < 1e-4f && fabsf(a.kd - 2.0f * CTRL_KD) < 1e-6f);
    CHECK(a.pd.kp == a.kp && a.pd.kd == a.kd && a.glaett_s == LENK_GLAETT_S);
    io.dip[3] = false;
    tick_n(&a, &t, &io, &out, 5);
    CHECK(fabsf(a.kp - CTRL_KP) < 1e-4f && fabsf(a.kd - CTRL_KD) < 1e-6f);

    /* FAHREN: Gas aus den Werten (FAHR_GAS_FEST_US), egal wo Poti 1 steht */
    io.dip[2] = false;
    io.dip[0] = true;
    io.dip[3] = true;
    io.pot1 = 0.9f;
    io.pot2 = 0.5f;
    send_n(&a, &t, &io, &out, &seq, t + 3500);
    CHECK(a.logic.run == RUN_READY);
    io.sw1 = true;
    send_n(&a, &t, &io, &out, &seq, t + 50);
    io.sw1 = false;
    send_n(&a, &t, &io, &out, &seq, t + 2500);
    CHECK(a.logic.run == RUN_DRIVING);
    CHECK(out.esc_us == ESC_NEUTRAL_US + FAHR_GAS_FEST_US);
    CHECK(fabsf(a.kp - 1.8f * CTRL_KP) < 1e-3f);  /* Poti 1 bei 0.9 -> Kp x 1.8 */
    io.pot1 = 0.0f;                               /* Linksanschlag: Gas bleibt trotzdem */
    send_n(&a, &t, &io, &out, &seq, t + 200);
    CHECK(a.logic.run == RUN_DRIVING && out.esc_us == ESC_NEUTRAL_US + FAHR_GAS_FEST_US);
    /* Status an die Kamera enthaelt Kp, Kd, Glaettung und die Zahl der Kamera-Werte (hier 0) */
    {
        int i, ok = 0;
        for (i = 0; i < 20 && !ok; i++)
        {
            t += 10;
            car_app_tick(&a, t, &io, &out);
            if (out.status_len > 0)
            {
                char erwartet[40];
                int n = snprintf(erwartet, sizeof erwartet, ",%d,%d,%d,0*", (int)(a.kp * 100.0f + 0.5f),
                                 (int)(a.kd * 1000.0f + 0.5f), (int)(a.glaett_s * 1000.0f + 0.5f));
                ok = (n > 0 && strstr(out.status, erwartet) != NULL);
            }
        }
        CHECK(ok);
    }
}

/* ---- 3.0: Einstellwerte von der Kamera ($P / $Q) ----------------------- */
static void app_zeile(CarApp *a, uint32_t now, const char *body)
{
    char line[100];
    int i, n = make_line(line, body);
    for (i = 0; i < n; i++)
    {
        car_app_rx_char(a, line[i], now);
    }
}

/* naechste Ausgabe mit einer $Q-Zeile suchen und den Text dahinter zurueckgeben */
static const char *naechste_antwort(CarApp *a, uint32_t *t, CarInputs *io, CarAppOut *out)
{
    int i;
    for (i = 0; i < 3; i++)
    {
        *t += 10;
        car_app_tick(a, *t, io, out);
        if (out->status_len > 0)
        {
            out->status[out->status_len < CAR_APP_STATUS_MAX ? out->status_len : CAR_APP_STATUS_MAX - 1] = 0;
            if (strstr(out->status, "$Q,") != NULL)
            {
                return strstr(out->status, "$Q,");
            }
        }
    }
    return "";
}

static void test_kamera_werte(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t = 0;
    int32_t lo, hi;
    int seq = 0;
    const char *q;

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f;
    io.pot1 = 0.5f;
    io.pot2 = 0.5f;
    g_log_n = 0;
    g_log[0] = 0;
    car_app_init(&a, 0, test_log_fn, NULL);
    a.poti_lenkung = true;
    CHECK(a.par[PAR_KP] == (int32_t)(CTRL_KP * 100.0f + 0.5f) && a.par[PAR_GAS] == FAHR_GAS_FEST_US);
    CHECK(a.par[PAR_MESS] == MESSFAHRT_MS && a.par[PAR_P1] == POTI1_STANDARD);
    CHECK(strcmp(car_app_par_name(PAR_GASK), "GASK") == 0);
    car_app_par_grenzen(PAR_GAS, &lo, &hi);
    CHECK(lo == ESC_FWD_START_US + 1 && hi == ESC_FWD_MAX_US);

    /* im Stand (Startphase): uebernommen, Antwort $Q mit Status 0 */
    app_zeile(&a, t, "P,KP,150");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,KP,150,0*", 12) == 0);
    CHECK(a.par[PAR_KP] == 150 && fabsf(a.kp - 1.5f) < 1e-5f);
    CHECK(car_app_par_anzahl_kamera(&a) == 1);
    CHECK(strstr(g_log, "Kamera-Wert KP = 150 (vorher 200 aus car_config.h)") != NULL);
    /* ausserhalb der Grenzen: bleibt, Status 1 */
    app_zeile(&a, t, "P,GAS,400");
    q = naechste_antwort(&a, &t, &io, &out);
    {
        char erwartet[24];
        snprintf(erwartet, sizeof erwartet, "$Q,GAS,%d,1*", FAHR_GAS_FEST_US);
        CHECK(strncmp(q, erwartet, strlen(erwartet)) == 0);
    }
    CHECK(a.par[PAR_GAS] == FAHR_GAS_FEST_US);
    /* unbekannter Name: Status 3 */
    app_zeile(&a, t, "P,XYZ,1");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,XYZ,0,3*", 11) == 0);
    /* mehrere auf einmal: alle Antworten kommen */
    app_zeile(&a, t, "P,KD,40");
    app_zeile(&a, t, "P,GL,100");
    app_zeile(&a, t, "P,WN,100");
    app_zeile(&a, t, "P,WM,0");
    app_zeile(&a, t, "P,WF,0");
    t += 10;
    car_app_tick(&a, t, &io, &out);
    out.status[out.status_len] = 0;
    CHECK(strstr(out.status, "$Q,KD,40,0*") && strstr(out.status, "$Q,GL,100,0*") &&
          strstr(out.status, "$Q,WN,100,0*") && strstr(out.status, "$Q,WF,0,0*"));
    CHECK(fabsf(a.kd - 0.04f) < 1e-6f && fabsf(a.glaett_s - 0.1f) < 1e-6f);
    CHECK(car_app_par_anzahl_kamera(&a) == 6);
    /* Gewichte von der Kamera: nur noch "nah" zaehlt */
    io.dip[2] = true;                    /* LENKTEST */
    {
        char body[60];
        snprintf(body, sizeof body, "L,%d,1,600,0,0,90", seq++);
        app_zeile(&a, t, body);
        CHECK(fabsf(a.err - 0.6f) < 1e-5f);
    }
    io.dip[2] = false;
    /* $S meldet die Zahl der Kamera-Werte */
    {
        int i, ok = 0;
        for (i = 0; i < 20 && !ok; i++)
        {
            t += 10;
            car_app_tick(&a, t, &io, &out);
            if (out.status_len > 0 && strncmp(out.status, "$S,", 3) == 0)
            {
                out.status[out.status_len] = 0;
                ok = strstr(out.status, ",6*") != NULL;
            }
        }
        CHECK(ok);
    }
    /* waehrend der Fahrt nicht: Status 2, Wert bleibt */
    io.dip[0] = true;
    send_n(&a, &t, &io, &out, &seq, t + 3500);
    io.sw1 = true;
    send_n(&a, &t, &io, &out, &seq, t + 50);
    io.sw1 = false;
    send_n(&a, &t, &io, &out, &seq, t + 1500);
    CHECK(a.logic.run == RUN_DRIVING);
    app_zeile(&a, t, "P,KP,300");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,KP,150,2*", 12) == 0);
    CHECK(a.par[PAR_KP] == 150);
    CHECK(strstr(g_log, "nicht uebernommen, das Auto faehrt") != NULL);
}

/* ---- 3.0: Kurventempo ------------------------------------------------ */
static void test_kurventempo(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t = 0, ende;
    int seq = 0;
    char body[60];
    int kr = 0;

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f;
    io.pot1 = 0.5f;
    io.pot2 = 0.5f;
    io.dip[0] = true;
    car_app_init(&a, 0, test_log_fn, NULL);
    a.poti_lenkung = true;
    app_zeile(&a, t, "P,GAS,100");
    app_zeile(&a, t, "P,GASK,70");
    app_zeile(&a, t, "P,KRV,2000");
    /* fahren mit Kruemmung im 7. Feld */
    for (ende = t + 3500; t <= ende; t += 10)
    {
        if (t % 30 == 0)
        {
            snprintf(body, sizeof body, "L,%d,1,0,0,0,90,%d", (seq++) & 255, kr);
            app_zeile(&a, t, body);
        }
        car_app_tick(&a, t, &io, &out);
    }
    io.sw1 = true;
    tick_n(&a, &t, &io, &out, 5);
    io.sw1 = false;
#define FAHRE_BIS(ms)                                                                  \
    for (ende = t + (ms); t <= ende; t += 10)                                          \
    {                                                                                  \
        if (t % 30 == 0)                                                               \
        {                                                                              \
            snprintf(body, sizeof body, "L,%d,1,0,0,0,90,%d", (seq++) & 255, kr);      \
            app_zeile(&a, t, body);                                                    \
        }                                                                              \
        car_app_tick(&a, t, &io, &out);                                                \
    }
    FAHRE_BIS(3000);
    CHECK(a.logic.run == RUN_DRIVING && out.esc_us == ESC_NEUTRAL_US + 100);
    kr = -1000;                         /* halbe Kurve (links): Gas 85, sofort */
    FAHRE_BIS(60);
    CHECK(fabsf(a.gas_us - 85.0f) < 0.01f && out.esc_us == ESC_NEUTRAL_US + 85);
    kr = 4000;                          /* enger als KRV: GASK */
    FAHRE_BIS(60);
    CHECK(out.esc_us == ESC_NEUTRAL_US + 70);
    kr = 0;                             /* wieder gerade: Gas steigt mit der Rampe */
    FAHRE_BIS(60);
    CHECK(out.esc_us > ESC_NEUTRAL_US + 70 && out.esc_us < ESC_NEUTRAL_US + 100);
    FAHRE_BIS(2000);
    CHECK(out.esc_us == ESC_NEUTRAL_US + 100);
    /* Kamera ohne 7. Feld (1.0): Kruemmung 0 */
    snprintf(body, sizeof body, "L,%d,1,0,0,0,90", (seq++) & 255);
    app_zeile(&a, t, body);
    CHECK(a.kr == 0);
    /* Poti verstellt GAS (P1 = 4) mit DIP4 an: Linksanschlag halb */
    app_zeile(&a, t, "P,P1,4");         /* faehrt: nicht uebernommen */
    CHECK(a.par[PAR_P1] == POTI1_STANDARD);
#undef FAHRE_BIS
}

/* Mit dem Poti (P1 = 4, DIP4 an) nie mehr Gas als POTI_GAS_MAX_US, ausser die Kamera verlangt selbst mehr (3.2) */
static void test_poti_gas(void)
{
    const int gas[3] = {90, 140, 200}, soll[3] = {POTI_GAS_MAX_US, POTI_GAS_MAX_US, 200};
    int i;
    for (i = 0; i < 3; i++)
    {
        CarApp a;
        CarInputs io;
        CarAppOut out;
        uint32_t t = 0;
        int seq = 0;
        char body[60];
        memset(&io, 0, sizeof io);
        io.vbat = 7.3f;
        io.pot1 = 1.0f;                 /* Rechtsanschlag: doppeltes Gas */
        io.pot2 = 0.5f;
        io.dip[0] = true;
        io.dip[3] = true;
        car_app_init(&a, 0, test_log_fn, NULL);
        a.poti_lenkung = true;
        snprintf(body, sizeof body, "P,GAS,%d", gas[i]);
        app_zeile(&a, t, body);
        snprintf(body, sizeof body, "P,GASK,%d", gas[i]);
        app_zeile(&a, t, body);
        app_zeile(&a, t, "P,P1,4");
        send_n(&a, &t, &io, &out, &seq, t + 3500);
        io.sw1 = true;
        send_n(&a, &t, &io, &out, &seq, t + 50);
        io.sw1 = false;
        send_n(&a, &t, &io, &out, &seq, t + 4000);
        CHECK(a.logic.run == RUN_DRIVING && out.esc_us == ESC_NEUTRAL_US + soll[i]);
    }
}

/* ---- 3.0: MESSFAHRT ueber car_app ---------------------------------------- */
static void test_messfahrt(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t = 0;
    int i;

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f;
    io.pot1 = 0.5f;
    io.pot2 = 1.0f;                     /* Rechtsanschlag: voll rechts */
    io.dip[0] = true;
    io.dip[1] = true;
    io.dip[2] = true;                   /* DIP2 + DIP3: MESSFAHRT */
    g_log_n = 0;
    g_log[0] = 0;
    car_app_init(&a, 0, test_log_fn, NULL);
    a.poti_lenkung = true;
    app_zeile(&a, t, "P,MESS,1000");
    tick_n(&a, &t, &io, &out, 350);
    CHECK(a.mode == MODE_MESSFAHRT && a.par[PAR_MESS] == 1000);
    CHECK(out.servo_us == SERVO_RIGHT_US);
    io.pot2 = 0.51f;                    /* nahe der Mitte: genau gerade */
    tick_n(&a, &t, &io, &out, 1);
    CHECK(out.servo_us == SERVO_CENTER_US);
    io.pot2 = 0.0f;
    io.sw1 = true;
    tick_n(&a, &t, &io, &out, 5);
    io.sw1 = false;
    tick_n(&a, &t, &io, &out, START_DELAY_MS / 10 + 2);
    CHECK(a.logic.run == RUN_DRIVING && out.servo_us == SERVO_LEFT_US && out.esc_us != ESC_NEUTRAL_US);
    CHECK(strstr(g_log, "MESSFAHRT: Servo") != NULL);
    for (i = 0; i < 100 && a.logic.run == RUN_DRIVING; i++)
    {
        tick_n(&a, &t, &io, &out, 1);
    }
    CHECK(i >= 95 && i <= 100);         /* ca. 1000 ms */
    CHECK(a.logic.stop == STOP_MESS_ENDE && out.esc_us == ESC_NEUTRAL_US);
    CHECK(strstr(g_log, "STOPP: Messfahrt zu Ende") != NULL);
}

/* ---- Lenkkurve und Pure Pursuit (seit 3.1) ----------------------------- */
static void test_lenkkurve(void)
{
    int us, vorher_ok = 1;
    float vorher = 1.0e9f;
    CHECK(NEAR(lenk_kruemmung(1060.0f), 2310.0f, 0.5));
    CHECK(NEAR(lenk_puls(2310.0f), 1060.0f, 0.1));
    for (us = SERVO_RIGHT_US; us <= SERVO_LEFT_US; us += 7)
    {
        float kr = lenk_kruemmung((float)us);
        CHECK(NEAR(lenk_puls(kr), us, 0.5)); /* hin und zurueck */
        if (kr >= vorher)
        {
            vorher_ok = 0; /* groesserer Puls = weiter links = kleinere Kruemmung */
        }
        vorher = kr;
    }
    CHECK(vorher_ok);
    /* ausserhalb: die Enden, auch bei Unsinn */
    {
        const float re = lenk_puls(99999.0f), li = lenk_puls(-99999.0f);
        CHECK(NEAR(lenk_kruemmung(500.0f), lenk_kruemmung(re), 0.1) && NEAR(lenk_kruemmung(3000.0f), lenk_kruemmung(li), 0.1));
        /* die Kurve reicht so weit ueber die Servo-Grenzen hinaus, dass LV sie ganz verschieben kann */
        CHECK(re <= (float)(SERVO_RIGHT_US - LENK_VERSATZ_MAX_US) && li >= (float)(SERVO_LEFT_US + LENK_VERSATZ_MAX_US));
        CHECK(lenk_puls(NAN) >= re && lenk_puls(NAN) <= li);
    }
    CHECK(fabsf(lenk_kruemmung(NAN)) < 5000.0f);
}

/* Kreis mit Kruemmung kr (1/km) durch den Drehpunkt (0, dreh), dort in Fahrtrichtung: Werte der Kamera
   (Promille) in den drei Abstaenden von der Hinterachse */
static void kreis_werte(double kr, double dreh, int16_t off[3])
{
    const float ziel[3] = KAM_ZIEL_MM;
    int i;
    for (i = 0; i < 3; i++)
    {
        double L = ziel[i], lo = 0.0, hi = 1500.0, x = 0.0;
        int k;
        for (k = 0; k < 60; k++) /* Bogenlaenge, bei der der Abstand zur Hinterachse L ist */
        {
            double m = 0.5 * (lo + hi), a = m * kr * 1e-6, y;
            x = (fabs(a) < 1e-9) ? 0.0 : (1.0 - cos(a)) / (kr * 1e-6);
            y = dreh + ((fabs(a) < 1e-9) ? m : sin(a) / (kr * 1e-6));
            if (sqrt(x * x + y * y) < L)
                lo = m;
            else
                hi = m;
        }
        off[i] = (int16_t)lround(x / KAM_HALB_MM * 1000.0);
    }
}

static float u_zu_kr(float u) /* Lenkbefehl -> Kruemmung ueber den Servo-Puls */
{
    return lenk_kruemmung((float)logic_steer_to_us(u));
}

static void test_pure_pursuit(void)
{
    PpCtrl p;
    PpWerte w = {250.0f, 100.0f, 160.0f, 0.0f};
    int16_t off[3] = {0, 0, 0};
    int i, kr;
    float u;

    /* steht, Spur gerade voraus: der Puls, bei dem das Auto wirklich geradeaus faehrt */
    pp_reset(&p, (float)SERVO_CENTER_US);
    u = pp_lenken(&p, off, &w);
    CHECK(fabsf(p.kr_soll) < 1.0f);
    CHECK(NEAR(logic_steer_to_us(u), lenk_puls(0.0f), 1.0));

    /* Spur liegt rechts -> nach rechts, links -> nach links, gleich stark (Kruemmung) */
    off[0] = off[1] = off[2] = 200;
    u = pp_lenken(&p, off, &w);
    kr = (int)p.kr_soll;
    CHECK(kr > 0 && u > 0.0f);
    off[0] = off[1] = off[2] = -200;
    u = pp_lenken(&p, off, &w);
    CHECK(NEAR(p.kr_soll, -kr, 2.0) && u < 0.0f);

    /* Der Weg ist ein Kreis durch den Drehpunkt: genau diese Kruemmung kommt heraus (steht und faehrt) */
    for (i = 0; i < 2; i++)
    {
        for (kr = -2000; kr <= 2000; kr += 500)
        {
            w.tempo_mm_s = i ? 540.0f : 0.0f;
            kreis_werte(kr, w.dreh_mm, off);
            pp_reset(&p, lenk_puls((float)kr)); /* faehrt schon die ganze Zeit auf diesem Kreis */
            u = pp_lenken(&p, off, &w);
            CHECK(NEAR(p.kr_soll, kr, 60.0));
            CHECK(NEAR(u_zu_kr(u), kr, 65.0));
        }
    }

    /* Vorausrechnen: Weg gerade, aber das Auto lenkt gerade noch rechts. Es muss gegenlenken, und zwar
       mehr, je schneller es faehrt. Ohne Vorausrechnen (0 ms) wuerde es geradeaus lenken. */
    off[0] = off[1] = off[2] = 0;
    pp_reset(&p, lenk_puls(2000.0f));
    w.voraus_ms = 0.0f;
    w.tempo_mm_s = 540.0f;
    (void)pp_lenken(&p, off, &w);
    CHECK(fabsf(p.kr_soll) < 1.0f);
    w.voraus_ms = 160.0f;
    (void)pp_lenken(&p, off, &w);
    CHECK(p.kr_soll < -200.0f);
    {
        float langsam = p.kr_soll;
        w.tempo_mm_s = 1080.0f;
        (void)pp_lenken(&p, off, &w);
        CHECK(p.kr_soll < langsam);
    }
    /* Ringspeicher: nur die letzten 160 ms zaehlen. 40 Takte rechts, dann 16 Takte gerade -> geradeaus */
    w.tempo_mm_s = 540.0f;
    for (i = 0; i < 40; i++)
        pp_takt(&p, lenk_puls(2000.0f));
    for (i = 0; i < 16; i++)
        pp_takt(&p, lenk_puls(0.0f));
    (void)pp_lenken(&p, off, &w);
    CHECK(fabsf(p.kr_soll) < 1.0f);
    pp_takt(&p, lenk_puls(2000.0f)); /* ein neuer Takt rechts zaehlt sofort */
    (void)pp_lenken(&p, off, &w);
    CHECK(p.kr_soll < -5.0f);

    /* Lenkmitte verschoben (LV): gleiche Kruemmung, Puls um LV daneben; voll links bleibt voll links */
    {
        const float lv[3] = {-40.0f, 0.0f, 80.0f};
        for (i = 0; i < 3; i++)
        {
            int k;
            for (kr = -2000; kr <= 2000; kr += 500)
            {
                w.tempo_mm_s = 540.0f;
                kreis_werte(kr, w.dreh_mm, off);
                pp_reset(&p, 1355.0f);
                p.versatz_us = lv[i];
                for (k = 0; k < PP_SPEICHER; k++) /* faehrt schon die ganze Zeit auf diesem Kreis */
                    pp_takt(&p, lenk_puls((float)kr) + lv[i]);
                u = pp_lenken(&p, off, &w);
                CHECK(NEAR(p.kr_soll, kr, 60.0));
                if (lenk_puls((float)kr) + lv[i] < (float)SERVO_LEFT_US - 15.0f)
                    CHECK(NEAR(logic_steer_to_us(u), lenk_puls(p.kr_soll) + lv[i], 1.0));
            }
        }
        off[0] = off[1] = off[2] = -2000;
        p.versatz_us = -40.0f;
        CHECK(logic_steer_to_us(pp_lenken(&p, off, &w)) == SERVO_LEFT_US);
    }

    /* Unsinnige Werte: immer eine endliche Lenkung in -1..1 */
    {
        const int16_t v[7] = {-2000, -1021, -999, 0, 999, 1021, 2000};
        int a, b, c, ok = 1;
        for (a = 0; a < 7; a++)
            for (b = 0; b < 7; b++)
                for (c = 0; c < 7; c++)
                    for (i = 0; i < 4; i++)
                    {
                        const PpWerte ww[4] = {{150.0f, 0.0f, 300.0f, 3000.0f},
                                               {600.0f, 200.0f, 300.0f, 3000.0f},
                                               {250.0f, 100.0f, 160.0f, 540.0f},
                                               {250.0f, 100.0f, 0.0f, 0.0f}};
                        off[0] = v[a];
                        off[1] = v[b];
                        off[2] = v[c];
                        pp_reset(&p, (a & 1) ? 980.0f : 1740.0f);
                        u = pp_lenken(&p, off, &ww[i]);
                        if (!(u >= -1.0f && u <= 1.0f))
                            ok = 0;
                    }
        CHECK(ok);
    }
}

/* Pure Pursuit in car_app.c: einschalten mit $P, faehrt, Tempo aus dem Gas, zurueck auf PD */
static void test_app_pp(void)
{
    CarApp a;
    CarInputs io;
    CarAppOut out;
    uint32_t t = 0;
    int seq = 0;
    const char *q;

    memset(&io, 0, sizeof io);
    io.vbat = 7.3f;
    io.pot1 = 0.5f;
    io.pot2 = 0.5f;
    g_log_n = 0;
    g_log[0] = 0;
    car_app_init(&a, 0, test_log_fn, NULL);
    a.poti_lenkung = true;
    CHECK(a.par[PAR_PP] == 0 && PP_ZIEL_MM == 0); /* ohne Kamera-Werte: PD wie bisher */
    CHECK(strcmp(car_app_par_name(PAR_TEMPO), "TEMPO") == 0);

    /* Grenzen: 0 oder 150..600 */
    app_zeile(&a, t, "P,PP,100");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,PP,0,1*", 10) == 0);
    app_zeile(&a, t, "P,PP,601");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,PP,0,1*", 10) == 0);
    app_zeile(&a, t, "P,PP,250");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,PP,250,0*", 12) == 0);
    app_zeile(&a, t, "P,DREH,100");
    app_zeile(&a, t, "P,VOR,160");
    app_zeile(&a, t, "P,TEMPO,540");
    t += 10;
    car_app_tick(&a, t, &io, &out);
    out.status[out.status_len] = 0;
    CHECK(strstr(out.status, "$Q,DREH,100,0*") && strstr(out.status, "$Q,VOR,160,0*") &&
          strstr(out.status, "$Q,TEMPO,540,0*"));
    CHECK(car_app_par_anzahl_kamera(&a) == 4);
    /* Lenkmitte (LV, seit 3.2): Grenzen, negative Werte */
    CHECK(a.par[PAR_LV] == LENK_VERSATZ_US && strcmp(car_app_par_name(PAR_LV), "LV") == 0);
    app_zeile(&a, t, "P,LV,-81");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,LV,0,1*", 10) == 0);
    app_zeile(&a, t, "P,LV,-40");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,LV,-40,0*", 12) == 0);
    io.dip[2] = true;                            /* LENKTEST: Spur gerade -> 40 us kleinerer Puls */
    {
        char body[60];
        snprintf(body, sizeof body, "L,%d,1,0,0,0,90", seq++);
        app_zeile(&a, t, body);
        t += 10;
        car_app_tick(&a, t, &io, &out);
        CHECK(NEAR(out.servo_us, lenk_puls(0.0f) - 40.0f, 1.0));
    }
    io.dip[2] = false;
    app_zeile(&a, t, "P,LV,0");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,LV,0,0*", 10) == 0);

    /* LENKTEST (Motor aus): Spur gerade -> der Geradeaus-Puls, kein Vorausrechnen */
    io.dip[2] = true;
    {
        char body[60];
        snprintf(body, sizeof body, "L,%d,1,0,0,0,90", seq++);
        app_zeile(&a, t, body);
        t += 10;
        car_app_tick(&a, t, &io, &out);
        CHECK(NEAR(out.servo_us, lenk_puls(0.0f), 1.0));
        CHECK(a.pd.has_prev == 0); /* der PD-Regler ruht */
    }
    io.dip[2] = false;

    /* FAHREN: Start, Gas an, Spur gerade -> geradeaus */
    io.dip[0] = true;
    send_n(&a, &t, &io, &out, &seq, t + 3500);
    io.sw1 = true;
    send_n(&a, &t, &io, &out, &seq, t + 50);
    io.sw1 = false;
    send_n(&a, &t, &io, &out, &seq, t + 1500);
    CHECK(a.logic.run == RUN_DRIVING);
    CHECK(NEAR(out.esc_us, ESC_NEUTRAL_US + FAHR_GAS_FEST_US, 1.0));
    /* waehrend der Fahrt nicht umschaltbar */
    app_zeile(&a, t, "P,PP,0");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,PP,250,2*", 12) == 0);
    CHECK(a.par[PAR_PP] == 250);
    /* genau das, was pp_lenken mit dem vollen Tempo rechnet */
    {
        PpCtrl kopie = a.pp;
        const int16_t off[3] = {120, 180, 260};
        const PpWerte w = {250.0f, 100.0f, 160.0f, 540.0f};
        char body[60];
        float u = pp_lenken(&kopie, off, &w);
        snprintf(body, sizeof body, "L,%d,1,120,180,260,90", seq++);
        app_zeile(&a, t, body);
        CHECK(NEAR(a.steer, u, 0.02));
        CHECK(a.steer > 0.0f);
        t += 10;
        car_app_tick(&a, t, &io, &out);
        CHECK(out.servo_us == logic_steer_to_us(a.steer));
    }
    /* Not-Stopp wie immer: Kamera schweigt */
    tick_n(&a, &t, &io, &out, 30);
    CHECK(a.logic.run == RUN_READY && a.logic.stop == STOP_CAM_TIMEOUT && out.esc_us == ESC_NEUTRAL_US);
    /* im Stand zurueck auf PD: rechnet wieder wie frueher */
    app_zeile(&a, t, "P,PP,0");
    q = naechste_antwort(&a, &t, &io, &out);
    CHECK(strncmp(q, "$Q,PP,0,0*", 10) == 0);
    {
        char body[60];
        snprintf(body, sizeof body, "L,%d,1,100,100,100,90", seq++);
        app_zeile(&a, t, body);
        CHECK(NEAR(a.steer, a.kp * 0.1f, 1e-4));
    }
}

int main(void)
{
    test_fmt();
    test_proto();
    test_pd();
    test_maps();
    test_button();
    test_logic();
    test_app();
    test_ziel();
    test_glaett();
    test_app_poti2();
    test_app_poti_lenkung();
    test_kamera_werte();
    test_kurventempo();
    test_poti_gas();
    test_messfahrt();
    test_lenkkurve();
    test_pure_pursuit();
    test_app_pp();
    printf("%d Pruefungen ok, %d Fehler\n", g_ok, g_fail);
    return g_fail ? 1 : 0;
}
