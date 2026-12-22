# Schnittstelle Kamera ↔ K64

Stand: 22.12.2026 · Version 2.2. Gilt für das Kamera-Programm 3.0 (`Kamera/`), `Kamera/werkzeuge/uart_test.py` und die K64-Firmware ab 3.0 (`Car/camproto.c`).

**Neu in Version 2 (19.12.2026, für 3.0):** ein siebtes Feld `kruemmung` in `$L` (fürs Kurventempo), Einstellwerte von der Kamera an den K64 (`$P`, Antwort `$Q`), ein dreizehntes Feld `werte` in `$S`, Betriebsart 3 heißt jetzt MESSFAHRT (statt MOTORTEST), Stoppgrund 7 = Messfahrt zu Ende. Alles bleibt rückwärts verträglich: Der neue K64 versteht weiter die Kamera 1.0 (6 Felder, kein `$P`). Die Kamera 3.0 schickt das siebte Feld und `$P` erst, wenn im `$S` des K64 das Feld `werte` steht (12 Zahlen statt 11, neue Firmware). Eine alte Firmware würde 7 Felder als Formatfehler verwerfen und anhalten.

**Neu in Version 2.1 (22.12.2026, K64-Firmware 3.1):** vier Einstellwerte mehr in `$P` (`PP`, `DREH`, `VOR`, `TEMPO`) für den zweiten Lenkregler Pure Pursuit. Das Format der Zeilen bleibt gleich. Firmware 3.0 antwortet auf die neuen Namen mit Status 3 (unbekannt) und fährt mit dem PD-Regler weiter. Neu festgelegt ist auch, in welchem Abstand `nah`, `mitte` und `fern` der Kamera 3.0 gemessen sind, denn Pure Pursuit rechnet damit.

**Kamera ab `3.0.0-beta.3` (22.12.2026), Format und K64 unverändert:** Das Gas in Kurven rechnet jetzt die Kamera aus. Sie schickt dem K64 als `GASK` das kleinste Gas (`GAS_LANGSAM`, 62) und als `KRV` 5000. Im Feld `kruemmung` steht dann nicht mehr die Krümmung der Spur, sondern wie weit der K64 zwischen `GAS` (0) und `GASK` (5000) gehen soll. So kann die Kamera in der Fahrt langsamer machen, auch zum Anhalten (`HALT` im Profil). Schneller als `GAS` geht nie. `GAS`, `GASK` und `KRV` im Profil (`einstellungen.py`) bedeuten dasselbe wie vorher. `nah`, `mitte` und `fern` liegen mit `INNEN_L` / `INNEN_R` in Kurven neben der Spurmitte.

**Neu in Version 2.2 (22.12.2026, K64-Firmware 3.2, Kamera ab `3.0.0-beta.4`):** ein Einstellwert mehr in `$P`: `LV` (Lenkmitte verschoben, z. B. nach dem Verstellen der Spurstangen). `GAS` und `GASK` gehen jetzt bis 250 (`ESC_FWD_MAX_US`, bis 3.1: 150). Das Format der Zeilen bleibt gleich. Ältere Firmware antwortet auf `LV` mit Status 3 und auf `GAS` über 150 mit Status 1. Lehnt der K64 einen Wert ab, den das Profil braucht, meldet die Kamera nur noch „ungültig“ (Grund 8): Das Auto fährt dann nicht los, statt mit einem falschen Wert zu fahren.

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
$L,<seq>,<flags>,<nah>,<mitte>,<fern>,<qualitaet>[,<kruemmung>]*<CS>\n
```

| Feld | Bereich | Bedeutung |
|---|---|---|
| `seq` | 0..255 | zählt pro Bild hoch. Lücken = verlorene Nachrichten, der K64 zählt sie |
| `flags` | 0..255 | Bit 0 (1) = Linie gültig · Bit 1 (2) = Kreuzung erkannt · Bit 2 (4) = Start-/Ziellinie im Nahbereich (ca. 19–42 cm vor der Hinterachse). „Gültig“ ist seit 04.12. auch dann 0, wenn die Kamera die Randlinie von außen sieht (Auto neben der Strecke, `AUSSEN_PRUEFEN` in `main.py`) oder länger als `KETTE_MAX_BILDER` Bilder nur eine einzelne Linie hatte. Das Format bleibt gleich. |
| `nah`, `mitte`, `fern` | −2000..2000 | Versatz der **Streckenmitte** in drei Bildzeilen, in **Promille der halben Spurbreite**. **+ = Mitte liegt rechts** vom Auto. 1000 = Fahrzeugmitte steht genau über dem Rand. Bezug ist die Breite, die die Spur in dieser Zeile auf einer **Geraden** hat. Die Kamera lernt sie auf geraden Stücken, vorher nimmt sie die gemessene Breite. |
| (Kamera 3.0) | | Bei 3.0 sind `nah`, `mitte`, `fern` drei Punkte der Spurmitte im Abstand **260 / 390 / 600 mm von der Hinterachse** (Luftlinie, `ZIEL_MM`), Querlage in Promille von **255 mm** (`HALB_MM`). Dieselben Zahlen stehen im K64 in `car_config.h` (`KAM_ZIEL_MM`, `KAM_HALB_MM`). **Immer nur zusammen ändern.** |
| `qualitaet` | 0..100 | Anteil der Bildzeilen, in denen beide Ränder gefunden wurden (3.0: Anteil der Suchzeilen mit beiden Kanten) |
| `kruemmung` | −5000..5000 | **neu (Version 2), darf fehlen.** Krümmung der Spur voraus in **1/km** (= 1000 / Radius in m), **+ = Rechtskurve**, 0 = gerade. 2222 = Radius 0,45 m. Der K64 benutzt das Feld nur fürs Gas (siehe `$P`, `GAS`/`GASK`/`KRV`). Kamera ab `3.0.0-beta.3`: 0 = Gas `GAS` … 5000 = Gas `GASK`, von der Kamera ausgerechnet. Fehlt das Feld, gilt 0. |

Kreuzung (Bit 1), **Kamera 3.0** (ab `3.0.0-alpha.4`, 20.12.): Das Bit ist gesetzt, wenn die Kamera in diesem Bild gerade durch eine Kreuzung fährt oder eine Ecke (Knick) in einer Randlinie sieht. Kreuzung heißt: Beide Randlinien haben im gleichen Abstand eine Lücke, so lang wie eine Kreuzung, oder die Kamera hat vor höchstens 1 s eine gesehen und sieht nah keine Kante mehr (mitten drin). Sie fährt dann selbst gerade durch (Gerade durch die Kanten vor und hinter der Lücke, Werte `KREUZUNG_...` in `einstellungen.py`). Der K64 benutzt das Bit nicht. Das Format bleibt gleich.

Kreuzung (Bit 1), **Kamera 1.0**: Seit 08.12. ist das Bit gesetzt, solange die Kamera im **Kreuzungsmodus** fährt. Sie schaltet ihn ein, wenn auf beiden Seiten eine fast gerade Randlinie mitten im Bild endet (Insel zu Ende, Ecke der Kreuzung) oder wenn die letzte einzelne Randlinie nach außen in einen Seitenarm abknickt. Im Modus folgt die Kamera keiner einzelnen Linie mehr. Sie sucht den geraden Arm gegenüber (beide Ränder, so breit wie die Spur) und schickt dessen Lage als `fern` bzw. `mitte`. Fehlt `nah`, weil das Auto mitten in der Kreuzung steht, schickt sie den letzten `nah`-Wert weiter (höchstens `KREUZUNG_BILDER` = 25 Bilder, ca. 0,5 s). Der Modus endet `KREUZUNG_BILDER` Bilder nach dem letzten Anzeichen oder sobald vor dem Auto wieder eine normale Spur ohne Öffnung liegt. Dazu kommt wie bisher: Mindestens `LUECKE_MIN` (= 7) Zeilen in Folge ganz ohne Kante, und darüber geht die Spur passend weiter (beide Ränder höchstens 4 + `NEUSTART_TOL` = 12 Pixel neben der geraden Fortsetzung, Breite höchstens `NEUSTART_BREITE` = 20 % daneben). Der K64 benutzt das Bit nicht; das Geradeausfahren macht die Kamera selbst über die Werte. Das Format bleibt gleich.

Start-/Ziellinie (Bit 2): In den Zeilen `Y_START` bis `ZIEL_BIS` ist ein schmales Band quer über der Spur innen dunkel (mindestens 3 von 7 Messpunkten unter 50 % von Weiß, 1–8 Zeilen hoch, darunter und darüber frei). Der K64 zählt jede steigende Flanke einmal (danach `ZIEL_SPERRE_MS` Pause) und loggt `Start-/Ziellinie Nr. n (seit der letzten x s)`. Er fährt dabei weiter; Anhalten vor dem Würfel kommt später.
| `CS` | 2 Hex-Ziffern | XOR aller Zeichen **zwischen** `$` und `*` |

Beispiel: `$L,17,1,-120,-80,40,93*4E`

Die drei Zeilen sind in `main.py` einstellbar: `Y_NAH`, `Y_MITTE`, `Y_FERN` = 210 / 160 / 120. Mit der Einbaulage aus dem Kalibrier-Selbsttest entspricht das etwa 25 / 42 / 66 cm vor der Hinterachse.
Fehlt eine Zeile, schickt die Kamera den Wert der nächstnäheren.

## K64 → Kamera: `$S` (Status), 10 Mal pro Sekunde

```
$S,<seq>,<modus>,<zustand>,<stopgrund>,<lenkung>,<servo_us>,<esc_us>,<ubat_cV>,<kp_x100>,<kd_ms>,<glaett_ms>*<CS>\n
```

```
$S,<seq>,<modus>,<zustand>,<stopgrund>,<lenkung>,<servo_us>,<esc_us>,<ubat_cV>,<kp_x100>,<kd_ms>,<glaett_ms>,<werte>*<CS>\n
```
(die Zeile darüber ist Version 1, ohne `werte`)

Beispiel: `$S,79,0,3,0,-84,1386,1070,733,130,80,0,12*7A` (Prüfsumme hier nur als Platzhalter)

| Feld | Bedeutung |
|---|---|
| `modus` | 0 FAHREN, 1 SERVO-KAL, 2 LENKTEST, 3 MESSFAHRT (bis 18.12.: MOTORTEST) |
| `zustand` | 0 Startphase, 1 bereit, 2 Countdown, 3 fährt |
| `stopgrund` | 0 –, 1 Taster, 2 DIP1 aus, 3 Kamera-Timeout, 4 keine Linie, 5 Betriebsart gewechselt, 6 Ziel, 7 Messfahrt zu Ende |
| `lenkung` | Lenkbefehl in Promille, −1000 (voll links) .. 1000 (voll rechts) |
| `servo_us`, `esc_us` | aktuelle Pulsbreiten |
| `ubat_cV` | Akkuspannung in 1/100 V (1184 = 11,84 V) |
| `kp_x100`, `kd_ms`, `glaett_ms` | seit 08.12.: eingestellter Kp × 100 (130 = 1,30), Kd in ms (80 = 0,08 s), Lenk-Glättung in ms (0 = aus), so wie gerade gefahren wird (mit Poti). Damit steht in jeder Aufnahme, mit welchen Werten gefahren wurde. Ältere Firmware schickt die drei Felder nicht. |
| `werte` | **neu (Version 2):** wie viele Einstellwerte der K64 von der Kamera übernommen hat (0 = alle aus `car_config.h`). Fällt die Zahl auf 0, hat der K64 neu gestartet: Die Kamera schickt ihre Werte noch einmal. |

Die Kamera zeigt die letzte `$S`-Zeile im OpenMV-Terminal an und schreibt sie bei der Aufnahme zu jedem Bild in `bilder.csv`. Gebraucht werden nur `modus` und `zustand` (wann aufgenommen wird); weitere Felder am Ende stören die Kamera nicht.

## Kamera → K64: `$P` (Einstellwert), neu in Version 2

```
$P,<name>,<wert>*<CS>\n
```

Die Kamera schickt ihre Werte aus `Kamera/einstellungen.py`, sobald sie den ersten `$S` mit dem Feld `werte` sieht, und noch einmal, wenn `werte` auf 0 fällt. Der K64 prüft jeden Wert gegen Grenzen aus `car_config.h` und übernimmt ihn **nur im Stand** (Startphase oder bereit, nie im Countdown oder während der Fahrt). Gas-Maximum, Servo-Grenzen und Not-Stopp-Zeiten kann die Kamera nicht ändern. Ohne `$P` gelten die Werte aus `car_config.h`.

| `name` | Bedeutung | Einheit | Grenzen (`car_config.h`) |
|---|---|---|---|
| `KP` | Kp des Lenkreglers × 100 | – | 0..1000 |
| `KD` | Kd des Lenkreglers | ms | 0..500 |
| `GL` | Lenk-Glättung: Zeit von gerade bis voll eingeschlagen, 0 = aus | ms | 0..250 |
| `GAS` | Gas auf der Geraden, Abstand zu `ESC_NEUTRAL_US` | µs | 61..250 (`ESC_FWD_START_US` + 1..`ESC_FWD_MAX_US`; bis 3.1: 150) |
| `GASK` | Gas in der engsten Kurve (gilt höchstens so viel wie `GAS`) | µs | 60..250 |
| `KRV` | Krümmung, ab der `GASK` gilt; dazwischen linear | 1/km | 100..5000 |
| `WN`, `WM`, `WF` | Gewichte von nah / mitte / fern × 100 (der K64 teilt durch die Summe) | – | je 0..100 |
| `P1`, `P2` | was Poti 1 / Poti 2 in FAHREN und LENKTEST verstellt, wenn DIP4 an ist: 0 nichts, 1 `KP`, 2 `KD`, 3 `GL`, 4 `GAS`, 5 `GASK` | – | 0..5 |
| `MESS` | Dauer der MESSFAHRT | ms | 500..10000 |
| `PP` | **neu (2.1):** Lenkregler: 0 = PD (`KP`, `KD`, `WN`, `WM`, `WF`), sonst Pure Pursuit mit Zielpunkt so weit vor dem Drehpunkt des Autos | mm | 0 oder 150..600 |
| `DREH` | **neu (2.1):** Drehpunkt des Autos vor der Hinterachse (nur Pure Pursuit) | mm | 0..200 |
| `VOR` | **neu (2.1):** Zeit vom Bild, bis das Auto dreht; so weit rechnet Pure Pursuit voraus | ms | 0..300 |
| `TEMPO` | **neu (2.1):** Tempo des Autos bei `GAS` (nur Pure Pursuit, fürs Vorausrechnen) | mm/s | 0..3000 |
| `LV` | **neu (2.2):** Lenkmitte: Um so viele µs liegt die ganze Lenkkurve (`LENK_KURVE`) bei größeren Servo-Pulsen als gemessen (nur Pure Pursuit). −40 = geradeaus bei 1360 statt 1400 µs. Die Servo-Grenzen ändern sich nicht | µs | −80..80 |

Poti-Stellung (DIP4 an): `KP`, `GAS`, `GASK`: Linksanschlag 0,5 ×, Mitte 1 × (Wert aus der Datei), Rechtsanschlag 2 ×. `KD`, `GL`: Linksanschlag 0, Mitte 1 ×, Rechtsanschlag 2 ×. Gas mit Poti höchstens `POTI_GAS_MAX_US` (150) oder so viel, wie im Profil steht. DIP4 aus: Potis ohne Wirkung.

Gas in FAHREN: `GAS − (GAS − GASK) · min(1, |kruemmung| / KRV)`. Steigt es, dann höchstens um `ESC_RAMP_US_PER_S` (150 µs pro Sekunde, bis 3.1: 72); sinkt es, sofort.

## K64 → Kamera: `$Q` (Antwort auf `$P`), neu in Version 2

```
$Q,<name>,<wert>,<status>*<CS>\n
```

`wert` ist der Wert, der jetzt gilt. `status`: 0 übernommen, 1 außerhalb der Grenzen (nicht übernommen), 2 nicht im Stand (nicht übernommen, die Kamera schickt ihn später noch einmal), 3 unbekannter Name.

## Verhalten des K64

| Situation | Reaktion |
|---|---|
| Zeile mit falscher Prüfsumme oder falschem Format | verworfen, wird gezählt (Log alle 5 s) |
| unbekannter Typ (z. B. `$D,...`) | still ignoriert → später erweiterbar |
| `$P` | prüfen, im Stand übernehmen, mit `$Q` antworten, ins Log schreiben |
| `flags` Bit 0 = 0 (keine Linie) | letzte Lenkung halten. Nach 300 ms ohne gültige Linie Not-Stopp |
| 150 ms gar keine Nachricht | Not-Stopp |
| neue gültige Nachricht | Lenkregler rechnet neu: PD mit dem Zeitabstand zur vorigen Nachricht, oder Pure Pursuit (`PP` > 0) |

Mit `PP` > 0 rechnet statt des PD-Reglers **Pure Pursuit** (`controller.c`, `pp_lenken`): (1) Aus den eigenen Servo-Pulsen der letzten `VOR` ms und dem Tempo ausrechnen, wo der Drehpunkt des Autos steht, wenn die neue Lenkung wirkt. (2) Die drei Punkte der Kamera von dort aus sehen, dazwischen eine Parabel. (3) Kreis vom Drehpunkt zum Punkt des Wegs im Abstand `PP`: Krümmung = 2 · quer / Abstand². (4) Servo-Puls dazu aus der gemessenen Lenkkurve (`LENK_KURVE`). Das Tempo kommt aus `TEMPO` und dem Gas, das der Fahrtregler gerade bekommt (Motor aus = 0, dann wird nichts vorausgerechnet). Not-Stopps, Servo-Grenzen und `GL` gelten wie beim PD-Regler.

PD-Regler, Fehler aus den drei Werten: `e = (WN·nah + WM·mitte + WF·fern) / (WN + WM + WF) / 1000`. Ohne `$P` gelten die Gewichte aus `car_config.h` (zurzeit 0,5 / 0,35 / 0,15).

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

- `K64/Firmware/test/test_host.c`: Prüfungen des Parsers (auch `$P`, `$Q`, 7 Felder), der Logik, der beiden Lenkregler und von `car_app.c` (Kamera-Werte, Kurventempo, MESSFAHRT, Pure Pursuit).
- `PC/Simulation/`: Simulator mit echtem `main.py` und echter K64-Logik (siehe `PC/Simulation/ANLEITUNG_SIMULATION.md`).
- `PC/Pruefstand/regelkreis.py`: die ganze Kette im Kreis, echter Kamera-Code und echter K64-Code mit einem Auto, das sich wie unseres verhält (seit 22.12.).
- `K64/Firmware/test/kreuztest.py`: Nachrichten mit dem Python-Code der Kamera (`Kamera/protokoll.py`) bauen und mit dem C-Parser lesen. Ergebnis gleich.
- Kamera allein: `uart_schleife.py` (P4 und P5 verbunden, die Kamera liest ihre eigenen Zeilen zurück).
- Am Auto: `uart_test.py` (Kamera sendet einen Sinus, der Servo pendelt).

## Später

- `$D`: Debug-Werte der Kamera.
