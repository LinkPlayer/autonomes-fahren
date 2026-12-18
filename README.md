# autonomes-fahren – NXP Cup EMEA 2027 · Team HSD

Selbstfahrendes Modellauto (Maßstab 1:10) für den **NXP Cup EMEA 2027** an der Hochschule Düsseldorf.
Das Auto folgt einer weißen Strecke mit schwarzen Randlinien, fährt über Kreuzungen und hält vor einem Hindernis.

> **Archiv-Stand 18.12.2026 (Release `archiv-2026-12-18`): alles vor dem Neuaufbau als Version 3.0.**
> - Kamera 1.0 (`Kamera/OpenMV/main.py`): Zeilen-Scanner, damit ist das Auto bis hier gefahren.
> - Kamera 2.0 (`Version2/`): Spurmodell mit Kalman-Filter, zuletzt auf der Kamera `v2.0.0-alpha.12`.
> - Entwurf 2.1 (`Version2/entwurf_2.1_modell/`): Spurmodell + Sobel ohne 1.0, nie auf der Kamera.
> - K64-Firmware (`K64/`), Simulator und Prüfstand (`Simulation/`, `Version2/pruefstand/`), Notizen (`PROJEKT_NOTIZEN.md`).
>
> Danach wird das Repo als 3.0 neu aufgebaut (Kanten → Mittelpunkte senkrecht zur Linie → Kreisbogen). Was bis hier
> galt, steht in diesem Release und in den älteren Releases (`VERSIONEN.md`).

> **Stand 30.11.2026:** Firmware v0.2 für den K64 und die Linienerkennung für die Kamera sind geschrieben und am PC getestet.
> Neu ist ein **Simulator**: Dort fährt die echte Software auf Oval, Acht und Kurs. Dazu gibt es eine **Auswertung** für aufgenommene Fahrten ([`Simulation/ANLEITUNG_SIMULATION.md`](Simulation/ANLEITUNG_SIMULATION.md)).
> Auf echter Hardware ist noch nichts gelaufen. Der nächste Schritt ist die Inbetriebnahme nach [`K64/ANLEITUNG_K64.md`](K64/ANLEITUNG_K64.md).

## Meilensteine

- [ ] **„0“ fahren:** Strecke erkennen und eine Runde auf dem Oval fahren
- [ ] **„8“ fahren:** Kreuzungen erkennen und geradeaus überqueren
- [ ] beliebige Strecke fahren
- [ ] Hindernis (Würfel) erkennen und davor anhalten
- [ ] Anmeldung zum Wettbewerb (01.10.2026 – 31.01.2027)

## So funktioniert das Auto

```
 OpenMV-Kamera (RT1062, Fisheye)          K64-Board (RDDRONE-CUPK64)
 ┌──────────────────────────────┐  UART   ┌───────────────────────────────┐
 │ Bild 320×240 aufnehmen       │ 115200  │ PD-Lenkregler                 │──▶ Lenkservo (J7)
 │ Spurränder Zeile für Zeile   │ ──────▶ │ Gas mit Rampe, Not-Stopp      │──▶ Fahrtregler (J8)
 │ Versatz der Mitte in 3 Zeilen│  $L,... │ DIP-Schalter, Taster, Potis   │
 │                              │ ◀────── │ Log über J-Link (RTT)         │
 └──────────────────────────────┘  $S,... └───────────────────────────────┘
```

Die **Kamera** wertet nur das Bild aus und schickt pro Bild den Versatz der Streckenmitte.
Der **K64** regelt die Lenkung, steuert den Antrieb und hält das Auto an, wenn die Kamera ausfällt oder keine Linie mehr sieht.
Das Protokoll steht in [`Kamera/Schnittstelle_Kamera_K64.md`](Kamera/Schnittstelle_Kamera_K64.md).

| Bereich | Teil |
|---|---|
| Chassis | Carten M210R, 1:10 M-Chassis, Radstand 210 mm |
| Steuerung | NXP Cup MainBoard V2.0 HE-ARC (RDDRONE-CUPK64, MK64FN1M0VLL12), J-Link EDU mini |
| Kamera | OpenMV Cam RT1062 + Ultra-Weitwinkel-Objektiv, auf Carbon-Vierkantrohr 8 × 8 mm |
| Lenkung | AGF-RC B45BHL V2 (digital, 4,8–8,4 V) |
| Antrieb | Pichler Boost 18S + Pichler PULSAR B-30 (Flugregler: 1000 µs = aus, nur vorwärts) |
| Akku | LiPo 3S |

## Ordnerstruktur

```
├── K64/                        Firmware für das Hauptboard
│   ├── ANLEITUNG_K64.md          installieren, flashen, kalibrieren, erste Fahrt, Fehlersuche
│   └── Firmware/
│       ├── source/               Quellcode → in den Ordner "source" des MCUXpresso-Projekts kopieren
│       │   ├── car_main.c          Hauptprogramm (100-Hz-Schleife)
│       │   ├── Car/                eigene Module; alle Einstellwerte in Car/car_config.h
│       │   ├── RTT/                SEGGER RTT (Log über J-Link)
│       │   └── Interfaces/ Modules/ Utils/   Treiber aus dem HE-ARC-Beispielcode
│       └── test/                 Tests am PC (Logik, Protokoll, Regler, Regelkreis-Simulation)
├── Kamera/
│   ├── Schnittstelle_Kamera_K64.md   Verkabelung und Protokoll
│   ├── Alter_Code_Analyse.md         Was die früheren HSD-Teams gebaut haben (Rapid-Cars)
│   ├── OpenMV/                   Skripte für die Kamera
│   │   ├── main.py                 Linienerkennung → Versatz an den K64
│   │   ├── uart_test.py            Verbindungstest ohne Bildverarbeitung
│   │   ├── viper_test.py           prüft Firmware-Version und Geschwindigkeit
│   │   └── pc_test/                main.py am PC mit künstlichen Fisheye-Bildern testen
│   └── Kalibrierung/             Anleitung (Windows), Prüfbericht und Hilfsskripte zur Kamerakalibrierung
├── CAD/                        Kamerahalter für das Vierkantrohr (FreeCAD-Makro, Testringe, Schnittbild)
├── Simulation/                 Simulator und Auswertung (echte K64-Logik + echtes main.py)
│   ├── ANLEITUNG_SIMULATION.md   Bedienung, Befunde, Grenzen
│   ├── simulator.py              Auto auf der Strecke, virtuelles Board, Licht und Störungen
│   ├── auswertung.py             Aufnahmen ansehen: Kamera, Kanten, Vogelperspektive, Karte, Tempo aus dem Bild
│   ├── strecke_bauen.py          Strecken-Baukasten (Teile anklicken, speichern, fahren)
│   ├── regressionstest.py        viele Fahrten ohne Fenster → Tabelle
│   ├── nxpsim/                   die Module dazu
│   └── k64lib/                   K64-Logik als DLL (wird aus den Firmware-Quellen gebaut)
└── PROJEKT_NOTIZEN.md          Projektgedächtnis: Entscheidungen, Hardware, Regeln, To-dos, Verlauf
```

## Schnellstart

**K64 flashen:** [`K64/ANLEITUNG_K64.md`](K64/ANLEITUNG_K64.md), Abschnitte 2–6. Gebraucht werden MCUXpresso IDE, das SDK `MK64FN1M0xxx12` und die SEGGER J-Link Software.

**Kamera:** Skript in der [OpenMV IDE](https://openmv.io/pages/download) öffnen und starten:
1. `Kamera/OpenMV/viper_test.py` – Firmware und Geschwindigkeit prüfen
2. `uart_test.py` – Kabel zum K64 testen (K64 in Betriebsart LENKTEST)
3. `main.py` – Linienerkennung; zum Schluss als `main.py` auf die Kamera kopieren

**Tests am PC** (gcc und Python mit numpy und OpenCV):
```
cd K64/Firmware/test
gcc -std=c99 -Wall -I../source -o test_host test_host.c ../source/Car/camproto.c ../source/Car/controller.c ../source/Car/car_logic.c ../source/Car/car_fmt.c ../source/Car/car_app.c -lm
./test_host                                  # 152 Pruefungen ok, 0 Fehler
python ../../../Kamera/OpenMV/pc_test/strecke_sim.py
```
Weitere Tests: [`K64/Firmware/test/LIESMICH.md`](K64/Firmware/test/LIESMICH.md).

**Simulation** (Python mit numpy, OpenCV und matplotlib), im Ordner `Simulation`:
```
python selbsttest.py        # prüft die Installation
python simulator.py         # Auto fährt, Board-Bedienung im Fenster
python auswertung.py        # Aufnahmen ansehen
python strecke_bauen.py     # eigene Strecke aus Teilen bauen
```

**Kamerakalibrierung:** [`Kamera/Kalibrierung/ANLEITUNG_WINDOWS.md`](Kamera/Kalibrierung/ANLEITUNG_WINDOWS.md).
Das Kalibrierwerkzeug „Rapid3r“ stammt von einem anderen Team und ist **nicht** in diesem Repo; es liegt im Team-Dropbox-Ordner.

## Sicherheit

- Auf den Servosteckern **J7/J8 liegt am mittleren Pin die Spannung von J2**. Bei uns sitzt ein Spannungswandler zwischen Akku und Board (7,3 V), damit passt das für den Servo (4,8–8,4 V). **Ohne Wandler** wäre es die Akkuspannung (3S: bis 12,6 V) – dann Servo separat versorgen.
- Der K64 sieht nur die 7,3 V des Wandlers, **nicht den Akku**. Den LiPo über den Tiefentladeschutz des Fahrtreglers oder einen LiPo-Warner überwachen.
- Die rote Ader des Fahrtreglers **nicht** an J8 anschließen.
- Der PULSAR B-30 ist ein Flugregler: **1000 µs = Motor aus**, längere Pulse = vorwärts. 1500 µs wären schon halbes Gas. Kein Rückwärts, keine Bremse.
- Erste Motortests nur mit **Rädern in der Luft**. **DIP1** ist der Motorschalter.

## Zusammenarbeit

- **Repo nicht in den Dropbox-Ordner klonen**, sondern z. B. nach `C:\Users\<name>\Projekte\autonomes-fahren`. Am einfachsten geht das mit [GitHub Desktop](https://desktop.github.com/). Dropbox und Git stören sich gegenseitig.
- Pro Thema ein eigener Branch (z. B. `kamera-kreuzung`, `k64-ultraschall`), dann ein Pull Request auf `main`.
- Große Dateien wie Videos, Kalibrierbilder und Aufzeichnungen gehören nicht ins Repo, sondern in die Dropbox. Der Simulator speichert Fahrten deshalb im Ordner `Fahrten` **neben** dem Repo. Die Ergebnisse der Kalibrierung (`lens.json`, `pose.json`) kommen ins Repo.
- Wer an der Firmware oder an `main.py` etwas ändert, lässt danach `test_host` und `python Simulation/regressionstest.py` laufen und vergleicht die Tabelle mit vorher.

## Fremdcode und Lizenzen

| Ordner | Herkunft | Lizenz |
|---|---|---|
| `K64/Firmware/source/Interfaces`, `Modules`, `Utils` | Beispielcode der Haute École Arc Ingénierie (Schweiz) für das NXP-Cup-Board, verteilt über das [NXP-Cup-GitBook](https://nxp.gitbook.io/nxp-cup) | BSD-3-Clause (Hinweis im Kopf jeder Datei); in `Utils/def.h` doppelte typedefs entfernt |
| `K64/Firmware/source/RTT` | [SEGGER RTT](https://github.com/SEGGERMicro/RTT) | BSD-1-Clause (`RTT/LICENSE_SEGGER_RTT.md`) |
| alles andere | Team HSD | noch nicht festgelegt |

## Links

- [NXP Cup GitBook](https://nxp.gitbook.io/nxp-cup): Board-Schaltplan, Beispielcode, Regeln
- [OpenMV-Dokumentation](https://docs.openmv.io/)
- [Code der früheren HSD-Teams (Rapid-Cars)](https://github.com/Rapid-Cars)
