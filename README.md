# autonomes-fahren – NXP Cup EMEA 2027 · Team HSD

Selbstfahrendes Modellauto „Otto“ (Maßstab 1:10) für den **NXP Cup EMEA 2027** an der Hochschule Düsseldorf.
Das Auto folgt einer weißen Strecke mit schwarzen Randlinien, fährt über Kreuzungen und hält vor einem Hindernis.

> **Umbau auf Version 3.0 (seit 18.12.2026).** Alles davor steht im Release **`archiv-2026-12-18`**:
> Kamera 1.0 (damit ist das Auto bis hier gefahren), Kamera 2.0 (Spurmodell, `v2.0.0-alpha.12`), Entwurf 2.1 und die alten Notizen.
> Ältere Stände: [`VERSIONEN.md`](VERSIONEN.md). Gearbeitet wird auf dem Branch `v3.0`.

## Meilensteine

- [x] 3.0 fährt die „8“, auch **aus der Kurve in die Kreuzung** – 22.12. mit `v3.0.0-alpha.7`: 11 Runden je Richtung am Stück, ca. 0,5 m/s
- [x] genauer in der Mitte – 22.12. mit `v3.0.0-beta.1` (Pure Pursuit): im Mittel 1,5 cm daneben, 10,3 s pro Runde (0,58 m/s)
- [x] 1 m/s auf der Acht – 22.12. mit `v3.0.0-beta.2`: 6,1 s pro Runde
- [x] hält von selbst an, Rechtskurven innen – 22.12. mit `v3.0.0-beta.3`: 5,5 s pro Runde
- [x] unter 5 s pro Runde – 23.12. mit `v3.0.0-beta.4` (Gas 190): 4,7 s (1,27 m/s)
- [x] Grenze der Reifen gefunden – 23.12. mit `v3.0.0-beta.5`: Gas 210 sauber mit 4,5 s (1,40 m/s), mit Gas 230 rutscht er in der linken Schleife hinaus
- [ ] schnellste Zeit: auf Geraden schneller als in Kurven (ab `v3.0.0-beta.6`), danach die Ideallinie
- [ ] beliebige offizielle Strecken, auch die engen Schleifen (innen ca. 20 cm Radius)
- [ ] Ziellinie erkennen, vor dem Würfel halten
- [ ] Anmeldung zum Wettbewerb (bis 31.01.2027)

## So funktioniert das Auto

```
 OpenMV-Kamera (RT1062, Fischauge)            K64-Board (RDDRONE-CUPK64)
 ┌──────────────────────────────────┐  UART   ┌───────────────────────────────┐
 │ Bild → Sobel → ca. 30 Kanten     │ 115200  │ Lenkregler (PD, Pure Pursuit) │──▶ Lenkservo (J7)
 │ je Kante ein Mittelpunkt         │ ──────▶ │ Gas mit Rampe, Not-Stopp      │──▶ Fahrtregler (J8)
 │ Bogen durch die Mittelpunkte     │  $L,... │ DIP-Schalter, Taster, Potis   │
 │ Zielpunkte nah / mitte / fern    │ ◀────── │ Log über J-Link (RTT)         │
 └──────────────────────────────────┘  $S,... └───────────────────────────────┘
```

Die **Kamera** wertet nur das Bild aus und schickt pro Bild, wo die Streckenmitte liegt ([`Kamera/LIESMICH.md`](Kamera/LIESMICH.md)).
Der **K64** regelt die Lenkung, steuert den Antrieb und hält das Auto an, wenn die Kamera ausfällt oder keine Linie mehr sieht.
Das Protokoll steht in [`Kamera/Schnittstelle_Kamera_K64.md`](Kamera/Schnittstelle_Kamera_K64.md).

## Ordner

```
├── Kamera/                 alles, was auf der OpenMV-Kamera läuft
│   ├── LIESMICH.md           Ablauf 3.0, Dateien, Profile
│   ├── Schnittstelle_Kamera_K64.md   Protokoll $L / $S und Verkabelung
│   └── werkzeuge/            Scharfstellen, Ausrichten, UART-Tests, Viper-Test
├── K64/                    Firmware für das Hauptboard (zurzeit 3.2)
│   ├── ANLEITUNG_K64.md      installieren, flashen, kalibrieren, erste Fahrt, Fehlersuche
│   └── Firmware/             source/ (Code, Einstellwerte in Car/car_config.h), test/ (PC-Tests)
├── PC/                     alles, was auf dem PC läuft
│   ├── Simulation/           Simulator mit der echten K64-Logik, Auswertung, Regressionstest
│   ├── Pruefstand/           Aufnahmen nachrechnen, Auto vermessen, Regelkreis mit echtem Code
│   ├── Betrachter/           Aufnahmen ansehen (geplant)
│   └── Kalibrierung/         Geometrie der Kamera am Auto, Anleitung Rapid3r
├── Doku/
│   ├── Notizen.md            Gedächtnis: Entscheidungen, Befunde, offene Punkte, Verlauf
│   ├── Hardware.md           Teile und gemessene Werte
│   ├── Ideallinie.md         Konzept: beste Fahrlinie und Vorausschauen (noch nicht umgesetzt)
│   ├── Regelwerk.md          Regeln 2026/27 kurz
│   └── Teststrecke/          gerade Strecke zum Ausdrucken (A4)
├── CAD/                    Kamerahalter (FreeCAD-Makro, Toleranzringe)
├── versionen.json          alle Versionen (daraus entstehen Tags und Releases)
└── VERSIONEN.md            dieselbe Liste zum Lesen
```

## Schnellstart

**K64 flashen:** [`K64/ANLEITUNG_K64.md`](K64/ANLEITUNG_K64.md), Abschnitte 2–6. Gebraucht werden MCUXpresso IDE, das SDK `MK64FN1M0xxx12` und die SEGGER J-Link Software.

**Kamera:** Die Werkzeuge in `Kamera/werkzeuge/` in der [OpenMV IDE](https://openmv.io/pages/download) öffnen und starten, z. B. `viper_test.py` (Firmware und Geschwindigkeit) oder `uart_test.py` (Kabel zum K64, K64 in Betriebsart LENKTEST). Das Programm 3.0 kommt so auf die Kamera: [`Kamera/LIESMICH.md`](Kamera/LIESMICH.md).

**Tests am PC** (gcc und Python):
```
cd K64/Firmware/test
gcc -std=c99 -Wall -Wextra -I../source -o test_host test_host.c ../source/Car/camproto.c ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/car_fmt.c ../source/Car/car_app.c -lm
./test_host                                  # 442 Pruefungen ok, 0 Fehler
```
Weitere Tests: [`K64/Firmware/test/LIESMICH.md`](K64/Firmware/test/LIESMICH.md).

**Simulation** (Python mit numpy, OpenCV und matplotlib), im Ordner `PC/Simulation`: [`ANLEITUNG_SIMULATION.md`](PC/Simulation/ANLEITUNG_SIMULATION.md). Bis 3.0 angeschlossen ist, läuft sie mit 1.0 aus dem Archiv (Abschnitt 0 dort).

## Sicherheit

- Auf den Servosteckern **J7/J8 liegt am mittleren Pin die Spannung von J2**. Bei uns sitzt ein Spannungswandler zwischen Akku und Board (7,3 V), damit passt das für den Servo (4,8–8,4 V). **Ohne Wandler** wäre es die Akkuspannung (3S: bis 12,6 V) – dann Servo separat versorgen.
- Der K64 sieht nur die 7,3 V des Wandlers, **nicht den Akku**. Den LiPo über den Tiefentladeschutz des Fahrtreglers oder einen LiPo-Warner überwachen.
- Die rote Ader des Fahrtreglers **nicht** an J8 anschließen.
- Der PULSAR B-30 ist ein Flugregler: **1000 µs = Motor aus**, längere Pulse = vorwärts. 1500 µs wären schon halbes Gas. Kein Rückwärts, keine Bremse.
- Beim Flashen den Regler-Stecker an J8 abziehen. Motortests nur mit **Rädern in der Luft**. **DIP1** ist der Motorschalter.

## Zusammenarbeit

- **Repo nicht in den Dropbox-Ordner klonen**, sondern z. B. nach `C:\Users\<name>\Auto\autonomes-fahren`. Am einfachsten geht das mit [GitHub Desktop](https://desktop.github.com/). Dropbox und Git stören sich gegenseitig.
- `main` ist der geprüfte Stand. Gearbeitet wird auf einem Branch (zurzeit `v3.0`), dann kommt ein Pull Request auf `main`.
- Große Dateien wie Videos, Kalibrierbilder und Aufnahmen gehören nicht ins Repo. Aufnahmen liegen im Ordner `Fahrten` **neben** dem Repo.
- Wer an der Firmware etwas ändert, lässt danach `test_host` laufen. Änderungen am Kamera-Programm werden vorher am PC geprüft (Prüfstand, Simulation).

## Fremdcode und Lizenzen

| Ordner | Herkunft | Lizenz |
|---|---|---|
| `K64/Firmware/source/Interfaces`, `Modules`, `Utils` | Beispielcode der Haute École Arc Ingénierie (Schweiz) für das NXP-Cup-Board, verteilt über das [NXP-Cup-GitBook](https://nxp.gitbook.io/nxp-cup) | BSD-3-Clause (Hinweis im Kopf jeder Datei); in `Utils/def.h` doppelte typedefs entfernt |
| `K64/Firmware/source/RTT` | [SEGGER RTT](https://github.com/SEGGERMicro/RTT) | BSD-1-Clause (`RTT/LICENSE_SEGGER_RTT.md`) |
| alles andere | Team HSD | noch nicht festgelegt |

Nicht im Repo, weil sie anderen Teams gehören: das Kalibrierwerkzeug „Rapid3r“ und das Sobel-Modul (`sobel.mpy`).

## Links

- [NXP Cup GitBook](https://nxp.gitbook.io/nxp-cup): Board-Schaltplan, Beispielcode, Regeln
- [Regelwerk 2026/27 (PDF)](https://www.nxp.com/docs/en/supporting-information/NXP-CUP-RULEBOOK-2027.pdf)
- [OpenMV-Dokumentation](https://docs.openmv.io/)
- [Code der früheren HSD-Teams (Rapid-Cars)](https://github.com/Rapid-Cars)
