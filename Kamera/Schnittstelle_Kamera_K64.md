# Schnittstelle Kamera ↔ K64

Stand: 29.11.2026 · Version 1. Gilt für `Kamera/OpenMV/main.py`, `uart_test.py` und die K64-Firmware v0.1 (`Car/camproto.c`).

## Verkabelung

| Kamera (OpenMV Cam RT1062) | K64-Board, Stecker J12 | |
|---|---|---|
| P4 = UART1 TX | Pin 4 = UART4 RX (PTC14) | Kamera → K64 |
| P5 = UART1 RX | Pin 5 = UART4 TX (PTC15) | K64 → Kamera |
| GND | Pin 1 = GND | **unbedingt verbinden** |

- Pegel 3,3 V auf beiden Seiten, kein Pegelwandler nötig.
- J12 Pins 2, 3, 6 sind nicht belegt. J12 liefert keinen Strom.
- J12 ist für ein FTDI-Kabel TTL-232R-3V3 belegt. Damit kann man vom PC aus die Kamera spielen: Zeilen von Hand oder per Skript senden.
- Leitung kurz halten und nicht neben Motor- und Akkukabeln verlegen.

## Einstellungen

UART, **115200 Baud, 8 Datenbits, keine Parität, 1 Stoppbit**. Textzeilen, Ende mit `\n` (ein `\r` davor ist erlaubt).

## Kamera → K64: `$L` (Linie), eine Zeile pro Bild

```
$L,<seq>,<flags>,<nah>,<mitte>,<fern>,<qualitaet>*<CS>\n
```

| Feld | Bereich | Bedeutung |
|---|---|---|
| `seq` | 0..255 | zählt pro Bild hoch. Lücken = verlorene Nachrichten, der K64 zählt sie |
| `flags` | 0..255 | Bit 0 (1) = Linie gültig · Bit 1 (2) = Kreuzung erkannt · Bit 2 (4) = Start-/Ziellinie im Nahbereich (ca. 19–42 cm vor der Hinterachse). „Gültig“ ist seit 04.12. auch dann 0, wenn die Kamera die Randlinie von außen sieht (Auto neben der Strecke, `AUSSEN_PRUEFEN` in `main.py`) oder länger als `KETTE_MAX_BILDER` Bilder nur eine einzelne Linie hatte. Das Format bleibt gleich. |
| `nah`, `mitte`, `fern` | −2000..2000 | Versatz der **Streckenmitte** in drei Bildzeilen, in **Promille der halben Spurbreite**. **+ = Mitte liegt rechts** vom Auto. 1000 = Fahrzeugmitte steht genau über dem Rand. Bezug ist die Breite, die die Spur in dieser Zeile auf einer **Geraden** hat. Die Kamera lernt sie auf geraden Stücken, vorher nimmt sie die gemessene Breite. |
| `qualitaet` | 0..100 | Anteil der Bildzeilen, in denen beide Ränder gefunden wurden |

Kreuzung (Bit 1): Mindestens `LUECKE_MIN` (= 7) ausgewertete Zeilen in Folge haben gar keine Kante, und darüber geht die Spur passend weiter. In Kurven fehlt dagegen nur eine Kante; das zählt nicht als Kreuzung. Seit 04.12. heißt „passend“: beide Ränder höchstens 4 + `NEUSTART_TOL` (= 12) Pixel neben der geraden Fortsetzung und die Breite höchstens `NEUSTART_BREITE` (= 20 %) daneben. Vorher wuchs die Toleranz mit der Lücke auf über 100 Pixel; dann galten auch Türrahmen hinter dem Spurende als Kreuzung. In der Simulation (Acht) kommt das Bit seitdem kaum noch. Der K64 benutzt es noch nicht; für den Meilenstein „8“ muss die Kreuzungserkennung neu gemacht werden.

Start-/Ziellinie (Bit 2): In den Zeilen `Y_START` bis `ZIEL_BIS` ist ein schmales Band quer über der Spur innen dunkel (mindestens 3 von 7 Messpunkten unter 50 % von Weiß, 1–8 Zeilen hoch, darunter und darüber frei). Der K64 zählt jede steigende Flanke einmal (danach `ZIEL_SPERRE_MS` Pause) und loggt `Start-/Ziellinie Nr. n (seit der letzten x s)`. Er fährt dabei weiter; Anhalten vor dem Würfel kommt später.
| `CS` | 2 Hex-Ziffern | XOR aller Zeichen **zwischen** `$` und `*` |

Beispiel: `$L,17,1,-120,-80,40,93*4E`

Die drei Zeilen sind in `main.py` einstellbar: `Y_NAH`, `Y_MITTE`, `Y_FERN` = 210 / 160 / 120. Mit der Einbaulage aus dem Kalibrier-Selbsttest entspricht das etwa 25 / 42 / 66 cm vor der Hinterachse.
Fehlt eine Zeile, schickt die Kamera den Wert der nächstnäheren.

## K64 → Kamera: `$S` (Status), 10 Mal pro Sekunde

```
$S,<seq>,<modus>,<zustand>,<stopgrund>,<lenkung>,<servo_us>,<esc_us>,<ubat_cV>*<CS>\n
```

| Feld | Bedeutung |
|---|---|
| `modus` | 0 FAHREN, 1 SERVO-KAL, 2 LENKTEST, 3 MOTORTEST |
| `zustand` | 0 Startphase, 1 bereit, 2 Countdown, 3 fährt |
| `stopgrund` | 0 –, 1 Taster, 2 DIP1 aus, 3 Kamera-Timeout, 4 keine Linie, 5 Betriebsart gewechselt, 6 Ziel |
| `lenkung` | Lenkbefehl in Promille, −1000 (voll links) .. 1000 (voll rechts) |
| `servo_us`, `esc_us` | aktuelle Pulsbreiten |
| `ubat_cV` | Akkuspannung in 1/100 V (1184 = 11,84 V) |

Die Kamera zeigt die letzte `$S`-Zeile im OpenMV-Terminal an. Später kann sie die Zeile mit den Bildern aufzeichnen (Fahrtenschreiber).

## Verhalten des K64

| Situation | Reaktion |
|---|---|
| Zeile mit falscher Prüfsumme oder falschem Format | verworfen, wird gezählt (Log alle 5 s) |
| unbekannter Typ (z. B. `$D,...`) | still ignoriert → später erweiterbar |
| `flags` Bit 0 = 0 (keine Linie) | letzte Lenkung halten. Nach 300 ms ohne gültige Linie Not-Stopp |
| 150 ms gar keine Nachricht | Not-Stopp |
| neue gültige Nachricht | PD-Regler rechnet mit dem Zeitabstand zur vorigen Nachricht |

Fehler aus den drei Werten: `e = (0,2·nah + 0,5·mitte + 0,3·fern) / 1000`, Gewichte in `car_config.h`.

## Prüfsumme in Code

Python (Kamera):
```python
def nachricht_L(seq, flags, nah, mitte, fern, qualitaet):
    s = "L,%d,%d,%d,%d,%d,%d" % (seq & 255, flags, nah, mitte, fern, qualitaet)
    cs = 0
    for ch in s:
        cs ^= ord(ch)
    return "$%s*%02X\n" % (s, cs)
```

C (K64): `camproto_checksum()` in `Car/camproto.c`.

## Tests

- `K64/Firmware/test/test_host.c`: 148 Prüfungen des Parsers, der Logik, des Reglers und von `car_app.c`.
- `Simulation/`: Simulator mit echtem `main.py` und echter K64-Logik (siehe `Simulation/ANLEITUNG_SIMULATION.md`).
- `K64/Firmware/test/kreuztest.py`: 5000 Nachrichten mit dem Python-Code der Kamera bauen und mit dem C-Parser lesen. Ergebnis gleich.
- Kamera allein: `uart_schleife.py` (P4 und P5 verbunden, die Kamera liest ihre eigenen Zeilen zurück).
- Am Auto: `uart_test.py` (Kamera sendet einen Sinus, der Servo pendelt).

## Später (Version 2)

- `$M`: Versatz in **mm** in festen Entfernungen, sobald die Kalibrier-Tabelle Pixel → mm fertig ist. Der K64 ignoriert `$M` bis dahin.
- `$D`: Debug-Werte der Kamera.
