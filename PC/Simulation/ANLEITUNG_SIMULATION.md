# Simulation und Auswertung

Mit dem Simulator kannst du die Software testen, bevor das Auto fertig ist. Danach dient er zum Vergleichen mit echten Fahrten.

| Programm | wofür |
|---|---|
| `simulator.py` | Das Auto fährt auf einer Strecke. Du kannst wie am echten Board eingreifen (DIP, Taster, Potis) und Störungen einschalten. |
| `auswertung.py` | Aufnahmen anschauen und auswerten, aus der Simulation oder vom echten Auto. |
| `strecke_bauen.py` | Strecken-Baukasten: eine eigene Strecke aus Teilen zusammenklicken und im Simulator fahren. |
| `regressionstest.py` | Viele Fahrten ohne Fenster. Am Ende steht eine Tabelle, die zeigt, ob eine Änderung besser oder schlechter fährt. |
| `selbsttest.py` | Prüft, ob alles installiert ist und läuft (ca. 1 Minute). |

**Wichtig:** Im Simulator läuft **dieselbe Software wie auf dem Auto**:

- Der **K64-Teil** wird aus den Firmware-Quellen gebaut, als `k64lib/bin/carsim_win64.dll`. Gebaut werden `Car/car_app.c`, `car_logic.c`, `controller.c` und `camproto.c` mit `car_config.h`.
- Der **Kamera-Teil** ist direkt die `main.py` des Kamera-Programms (bis zum Anschluss von 3.0: 1.0 aus dem Archiv, siehe Abschnitt 0).

Simuliert werden nur die Dinge um die Software herum:

- Strecke und Kamerabild (Fischauge, Licht, Rauschen)
- Fahrzeug (Lenkung mit Spiel, Reifen mit Schlupf)
- Zeitablauf: 30 Bilder/s, Verzögerung der Kamera, UART mit 115200 Baud, Regler alle 10 ms, Servo-Puls alle 20 ms

---

## 0. Stand beim Umbau auf 3.0 (18.12.2026)

- Die Simulation liegt jetzt in `PC/Simulation/` (vorher `Simulation/`). Sonst ist sie unverändert.
- Alles in dieser Anleitung beschreibt die Simulation mit dem **Kamera-Programm 1.0**. Das Programm 3.0 (`Kamera/`) ist noch nicht angeschlossen. Wenn es so weit ist, steht das hier.
- 1.0 liegt nur noch im Release **`archiv-2026-12-18`**. Wer bis dahin simulieren will: auf GitHub unter „Releases“ bei `archiv-2026-12-18` die Datei „Source code (zip)“ laden, entpacken und die Datei `Kamera/OpenMV/main.py` daraus angeben:
  ```
  set NXPSIM_MAIN_PY=C:\pfad\zum\entpackten\archiv\Kamera\OpenMV\main.py
  python selbsttest.py
  ```
  Ohne `NXPSIM_MAIN_PY` meldet die Simulation „Kein Kamera-Programm“.

---

## 1. Einrichten (einmal)

1. In **GitHub Desktop** das Repo `autonomes-fahren` öffnen (Branch `main`, oder den Arbeits-Branch, den du testen willst).
2. Im Explorer den Ordner `C:\Users\dylan\Auto\autonomes-fahren\PC\Simulation` öffnen. Dann oben in die Adresszeile `cmd` tippen und Enter drücken. Es öffnet sich eine Konsole in diesem Ordner.
3. Deine Python-Umgebung (venv) aktivieren und die Pakete prüfen:
   ```
   pip install -r requirements.txt
   python selbsttest.py
   ```
   Am Ende muss **ALLES OK** stehen.

Aufnahmen landen in `C:\Users\dylan\Auto\Fahrten`. Der Ordner liegt **neben** dem Repo, damit die großen Dateien nicht ins Git kommen. Etwa 140 MB pro Minute.

---

## 2. Simulator

```
python simulator.py
python simulator.py --strecke acht --gas 0.4 --licht "alles zusammen"
```

![Simulator](bilder/simulator.png)

**Oben** (von links nach rechts):

| Ansicht | was du siehst |
|---|---|
| Kamera + Erkennung | Das Bild, das `main.py` bekommt (320 × 240, hier doppelt groß).<br>**Rot** = gefundene Kanten.<br>**Grün** = Mitte pro Zeile.<br>**Orange** = die drei Messzeilen nah/mitte/fern mit dem Wert, den die Kamera an den K64 schickt.<br>**Türkis** = wo die Streckenmitte wirklich ist (gibt es nur in der Simulation). |
| Algorithmus-Sicht | Wo `main.py` Kanten sieht.<br>Rot = Kante nach links, blau = Kante nach rechts.<br>Dunkelgelb = Helligkeitssprung, den die Kontrast-Prüfung verworfen hat.<br>Weiß = Kanten, die benutzt werden. |
| Vogelperspektive | Der Boden von oben, Raster 10 cm. Das weiße Rechteck unten ist das Auto. Rot = Kanten, grün = erkannte Mitte, türkis = wahre Mitte, orange = Entfernung der drei Messzeilen. |
| Karte | Die Strecke von oben. Die Spur ist nach Tempo eingefärbt (blau = langsam, rot = schnell). Hellblau = der Bereich, den die Kamera auswertet. |

**Mitte:**

- **Verläufe** der letzten 12 s:
  - Versatz nah/mitte/fern, dazu die Wahrheit gestrichelt
  - Servo- und Radwinkel: der Unterschied ist das Lenkspiel
  - Tempo von Fahrzeug und Rädern: der Unterschied ist Schlupf
  - Abstand zur Streckenmitte: die roten Linien sind der Rand
- **Zustandsfeld:** K64-Betriebsart, Servo/Fahrtregler in µs, LEDs, Kamera-Nachricht, Fahrzeugwerte, Ereignisse und K64-Log

**Unten**, die Bedienung wie am echten Board:

| Element | Wirkung |
|---|---|
| DIP 1–4 | wie am Board: DIP1 = Motor frei, DIP2/3 = Betriebsart (beide aus = FAHREN), DIP4 = Poti 2 verstellt Kd statt Kp (der andere Wert bleibt erhalten) |
| SW1 / SW2 | Start/Stopp bzw. Stopp. Beim Programmstart wird SW1 einmal automatisch gedrückt, das Auto fährt also nach etwa 4 s los. |
| Poti 1 / Poti 2 | Gas bzw. Faktor für Kp (Mitte = 1,0) |
| Strecke | **Beispiel** (die Beispielstrecke aus dem Regelwerk 2026/27 mit Start-/Ziellinie, Kreuzung, S-Kurven und Welle), Oval („0“), Acht („8“), Kurs, Kreis, Gerade, dazu deine eigenen Strecken |
| Licht / Störungen | dunkle Halle, Sonne mit Schatten, flackerndes Neonlicht, Glanz, Rauschen, Bewegungsunschärfe, Schmutz und Stöße, alles zusammen |
| Lenkspiel, Grip | Spiel der Vorderräder (Grad, gesamt) und Haftung der Reifen. Bei wenig Grip drehen die Räder durch und das Auto schiebt in Kurven. Der maximale Lenkeinschlag ist 35° (deine Messung). Der Servo ist wie am Auto kalibriert (03.12.): ca. 12 µs pro Grad, größere Pulse lenken nach links, die Grenzen der Firmware (1740/980 µs) ergeben ca. 31°. |
| Kamera-Latenz | Zeit von der Belichtung bis die Nachricht beim K64 ist |
| Kamera aus 1 s | Die Kamera schweigt eine Sekunde. Der K64 muss dann anhalten (Not-Stopp-Test). |
| Tempo x1 / x4 | Simulation in Echtzeit, 4× schneller oder in Zeitlupe (0,25×) |
| Aufnahme START/STOPP | schreibt alles in einen neuen Ordner unter `Fahrten` |
| Zur Auswertung | beendet die Aufnahme und öffnet sie im Auswertungsfenster |

### Eigene Strecke bauen

```
python strecke_bauen.py
python strecke_bauen.py strecken\beispiel_s_kurve.json
```

![Strecken-Baukasten](bilder/baukasten.png)

1. Teile anklicken: **Gerade** 0,75 m, **Kreuzungsteil** (zählt wie eine Gerade), **Kurve links/rechts** 45°, **Welle** 1,5 m, halbe Gerade. Jedes neue Teil wird am roten Pfeil angesetzt. Die Zahlen sind die Teil-Nummern. „Rückgängig“ nimmt das letzte Teil weg. Mit „Vorlage: Beispiel 2027“ lädst du die Strecke aus dem Regelwerk als Ausgangspunkt.
2. Für eine Runde müssen die Kurven zusammen **+360° oder −360°** ergeben, bei einer Acht 0°. Das steht rechts unter „Kurven zusammen“.
3. **Schließen** passt die Längen der Geraden an, bis das Ende genau auf den Start trifft. Wird dabei eine Gerade um mehr als 3 cm geändert, kommt ein Hinweis, weil es so ein Teil vielleicht nicht gibt.
4. **Kreuzungen** entstehen von selbst, wenn sich die Strecke kreuzt (wie bei der Acht).
5. Rechts einen **Namen** eingeben, dann **Speichern**. Die Strecke landet in `PC\Simulation\strecken\<Name>.json` und erscheint im Simulator in der Strecken-Auswahl. **Im Simulator fahren** öffnet sie direkt.

Die Maße der Teile habe ich im Bild der Beispielstrecke im Regelwerk ausgemessen (Maßstab: Spurbreite 55 cm; das Ergebnis passt zu „7 m × 4 m“):

- Gerade 75 cm, quadratisches Kreuzungsteil 75 cm
- Kurve 45° mit Mittellinien-Radius ca. 47,5 cm (innen ca. 20 cm, außen ca. 75 cm)
- Welle 1,5 m mit ±4,5 cm seitlichem Ausschlag
- Start-/Ziellinie: zwei Querstriche in der Spurmitte mit einer Lücke dazwischen

Sobald die echten Teile gemessen sind, ändert man die Werte an **einer** Stelle: oben in `nxpsim/strecke.py`.

---

## 3. Auswertung

```
python auswertung.py                          (neueste Fahrt)
python auswertung.py C:\Users\dylan\Auto\Fahrten\2026-11-30_230035_sim_oval
python auswertung.py --import C:\pfad\video.mp4
python auswertung.py --liste
```

![Auswertung](bilder/auswertung.png)

Die Ansichten sind dieselben wie im Simulator. Die Verläufe zeigen hier die ganze Fahrt, die weiße Linie ist der aktuelle Zeitpunkt. Rote senkrechte Linien sind Ereignisse: Start, Stopp, Runde, Kreuzung erkannt, Linie verloren.

| Bedienung | Wirkung |
|---|---|
| Schieberegler, `< 1`, `1 >`, `\|<`, `>\|` | Bild wählen |
| Abspielen | in Echtzeit abspielen |
| `< Ereignis`, `Ereignis >` | zum vorigen/nächsten Ereignis springen |
| **Tempo aus Kamerabild** | Rechnet Geschwindigkeit und Drehrate aus der Bewegung des Bodens zwischen zwei Bildern (Vogelperspektive), **ohne Hall-Sensor und ohne Gyro**. Ergebnis: hellblaue Linie im Tempo-Verlauf. Bei Aufnahmen vom echten Auto entsteht daraus auch der gefahrene Weg (Karte). In der Simulation stimmt das auf etwa 0,02 m/s genau. Voraussetzung: Der Boden hat etwas Struktur (Teppich, Fugen), und die Kamera ist kalibriert. |
| **Kamera-Parameter testen** | Gib z. B. `SCHWELLE=40 KONTRAST=60` ein und drücke **Neu auswerten**. Dann läuft `main.py` mit diesen Werten über alle Bilder. Die neuen Werte erscheinen gepunktet im Versatz-Verlauf, darunter steht, wie viele Bilder sich ändern. Bei Simulations-Aufnahmen steht auch, ob der Fehler gegen die Wahrheit kleiner wird. Mögliche Namen: `X_MITTE`, `Y_START`, `Y_ENDE`, `SCHRITT`, `SCHWELLE`, `KONTRAST`, `MIN_BREITE`, `HALB_MAX`, `Y_NAH`, `Y_MITTE`, `Y_FERN`. |
| **Streckenkarte** | Setzt die Vogelperspektiven aller Bilder entlang des geschätzten Wegs zu einer Karte zusammen. Gespeichert wird sie als `streckenkarte.png` im Fahrt-Ordner. Die Karte zeigt, ob Kalibrierung und Tempo-Schätzung stimmen: Die Geraden müssen gerade sein, und die Strecke muss sich fast schließen. Außerdem kann man daran die echten Teile ausmessen. Es gibt keinen Schleifenschluss; kleine Fehler summieren sich deshalb über die Runde. |
| Bild speichern | Bildschirmfoto in den Fahrt-Ordner |

![Streckenkarte aus dem Kamerabild](bilder/streckenkarte.png)

*Streckenkarte einer simulierten Runde auf der Beispielstrecke. Sie ist nur aus dem Kamerabild zusammengesetzt, ohne Gyro und ohne Hall-Sensor.*

### Aufnahmen vom echten Auto

- **Aufnahme auf der SD-Karte der Kamera (seit 03.12.):** Mit `AUFNAHME` ≠ 0 legt `main.py` auf der Karte `fahrten/auto_001`, `auto_002` … an, direkt in diesem Format (Bilder als JPG, seit 08.12. in Unterordnern `t000`, `t001` …; `AUFNAHME = 4` nur während der Fahrt). Standardmäßig ist die Aufnahme aus. Den Ordner mit dem Kartenleser auf den PC kopieren und öffnen: `python auswertung.py E:\fahrten\auto_001`. Anleitung zur Aufnahme: `K64/ANLEITUNG_K64.md`, Abschnitt 9.
  - Jedes Bild wird mit der aktuellen `main.py` und den aufgezeichneten Parametern (`meta.json`) nachgerechnet. Am Anfang einer Aufnahme und nach Pausen können die Werte um ein paar Promille von den aufgezeichneten abweichen, weil die Kamera vorher schon eine Spurbreite gelernt hatte.
  - Der Lenk-Verlauf zeigt den Lenkbefehl des K64 aus seinen `$S`-Zeilen (10× pro Sekunde). Servo-Puls, Zustand und der Fehler `e` stehen im Textfeld.
  - In `bilder.csv` stehen außerdem `dauer_ms` (Rechenzeit der Kamera für das Bild) und `schreib_ms` (wie lange das Speichern des vorigen Bilds gedauert hat).
- **Video:** ein Video des Kamerabilds, z. B. mit der Aufnahme-Funktion der OpenMV IDE. Dann `python auswertung.py --import video.mp4`.
  - Vorher in `main.py` `DEBUG_ZEICHNEN = False` setzen. Sonst sind die gemalten Kantenpunkte im Video und stören die Auswertung.
  - Ein Ordner mit Einzelbildern (jpg/png) geht auch. Liegt eine `log.csv` der Kamera daneben, werden auch die gesendeten Werte übernommen.

### Format einer Fahrt (`nxp-fahrt/1`)

| Datei | Inhalt |
|---|---|
| `meta.json` | Quelle, Strecke, Kamera, Fahrzeug, Licht, Firmware-Einstellungen |
| `bilder.u8` | alle Kamerabilder roh hintereinander (je 320 × 240 Byte). Verlustfrei, damit `main.py` in der Auswertung exakt dieselben Pixel sieht. |
| `bilder.csv` | pro Bild: Zeit, Nachricht `$L`, Werte. Bei Simulation zusätzlich die Wahrheit und die Position. |
| `takt.csv` | alle 10 ms: K64 (Servo, Fahrtregler, Zustand, Regler) und Fahrzeug (Position, Tempo, Schlupf) |
| `k64_log.txt` | K64-Log wie im RTT Viewer |
| `ergebnis.json` | Zusammenfassung: Runden, Abweichung, Ereignisse |

---

## 4. Regressionstest

```
python regressionstest.py
python regressionstest.py --strecke oval --gas 0.3 0.5 0.7
python regressionstest.py --licht normal "alles zusammen" verrauscht
```

Am besten **vor und nach** jeder Änderung an `main.py`, `car_config.h` oder der Firmware laufen lassen und die Tabellen vergleichen. Die Spalten:

| Spalte | Bedeutung |
|---|---|
| Rd, t/Rd | Runden und Zeit pro Runde |
| e_mit, e_max | mittlerer und größter Abstand der Fahrzeugmitte zur Streckenmitte (mm) |
| raus | wie oft die Spur verlassen wurde (muss 0 sein) |
| F_nah, F_mit, F_fern | Fehler der Kamera gegen die Wahrheit (Promille, Median während der Fahrt) |
| F95mi | 95 % der Bilder haben bei „mitte“ weniger Fehler als dieser Wert |
| Kreuz | Bilder mit Kreuzungs-Meldung. Auf Oval und Kurs sollten es (fast) 0 sein, auf der Acht gibt es einige pro Überfahrt der Kreuzung. |
| ungl | Bilder ohne gültige Linie |

Eine andere `main.py` testen, z. B. eine alte Version zum Vergleich:

```
set NXPSIM_MAIN_PY=C:\pfad\main_alt.py
python regressionstest.py
set NXPSIM_MAIN_PY=
```

---

## 5. Wenn du Firmware oder Kamera-Code änderst

- **`main.py` geändert:** Der Simulator benutzt die Datei direkt. Du musst nichts bauen.
- **`car_config.h` oder `Car/*.c` geändert:** Die DLL muss neu gebaut werden. Das passiert beim nächsten Start automatisch, wenn ein C-Compiler da ist. Den bekommst du einmalig mit:
  ```
  pip install ziglang
  ```
  Ohne Compiler warnt der Simulator, dass er den **alten** Stand der Firmware benutzt.
- Die DLL im Repo baut Claude unter Linux mit `python k64lib/build_k64lib.py --windows-cross`. Sie hat keine Abhängigkeiten.

---

## 6. Was die Simulation bisher gefunden hat (30.11.2026)

| Befund | Änderung |
|---|---|
| **Rauschen** und Glanz erzeugten Fehlkanten. Einzelne Ausreißer lagen bei über 300 Promille. | `main.py`: Kontrast-Prüfung (`KONTRAST`) und Median über mehrere Zeilen. Ausreißer: von 107 auf 0. |
| In **Kurven** wurde fast immer eine **Kreuzung** gemeldet: auf dem Oval in 270 von 750 Bildern. | Kreuzung heißt jetzt: mindestens 7 ausgewertete Zeilen ganz ohne Kanten (`LUECKE_MIN`), danach geht die Spur passend weiter. Auf Oval und Kurs: 0, auch bei starkem Rauschen kaum noch. |
| In **engen Kurven** sprang „fern“ auf die Gegenseite der Kurve. | Jede Kante muss zur Zeile darunter passen. Fehlt eine Kante (die Innenkante verlässt das Bild), wird die Mitte aus der anderen Kante geschätzt, aber nur nahe der letzten guten Zeile (`HALB_MAX`). |
| **Hintergrund (04.12., echtes Bild):** Hinter dem Ende der Papierstrecke hielt die Auswertung Türrahmen und Kisten für die Spur. Fährt das Auto aufs Papierende zu, sprang „fern“ auf bis zu ±460, dazu falsche Kreuzungen. Grund: Nach einer Lücke wuchs die Toleranz der Stetigkeitsprüfung immer weiter (4 + Abstand in Zeilen), und eine einzelne Kante reichte. | Nach einer Lücke geht es nur mit **beiden** Kanten weiter, höchstens 12 Pixel neben der geraden Fortsetzung (`NEUSTART_TOL`) und mit passender Breite (`NEUSTART_BREITE`). „fern“ bleibt dann ruhig (fällt auf „mitte“ zurück). Oval und Kurs unverändert, Acht fährt gleich gut, meldet aber kaum noch Kreuzungen (die kamen vorher oft durch Zufall zustande). |
| In Kurven waren die Werte **zu klein**, weil die Zeile die Spur schräg schneidet und dadurch breiter misst. | Bezug ist die Spurbreite, die `main.py` auf Geraden **lernt**. |
| **Echte Acht (08.12., Aufnahme):** An der X-förmigen Kreuzung folgte die Kette einer Randlinie in den Seitenarm; das Auto bog ab oder schlingerte. | **Kreuzungsmodus** in `main.py`: Enden die Randlinien beidseits mitten im Bild (oder knickt die letzte nach außen ab), sucht die Kamera den geraden Arm gegenüber und hält `nah`. Regressionstest: Fahrwerte gleich, „Kreuz“ jetzt an den echten Kreuzungen (Acht ca. 60, Regelwerk-Strecke ca. 70–85 Bilder je Lauf), nicht an der Ziellinie. |
| Mit den genaueren Kamerawerten war **Kp = 1,2 zu schwach**: auf der Acht ist das Auto bei Gas 0,25 und 0,35 rausgeflogen. | `car_config.h`: **Kp = 2,0**. Bester Wert im Raster 1,6 / 2,0 / 2,5 mit Kd 0,08 / 0,15. Mit Poti 2 bleibt 1,0 bis 4,0 einstellbar. |
| Der **Servo steht in den 0,6-m-Kurven am Anschlag** (−25°), schon bei 0,9 m/s. | Noch offen: echten Lenkeinschlag des M210R messen. Die engen Kurven begrenzen das Tempo. |
| Die Kamera **unterschätzt Kurven** in der Ferne immer noch um etwa 25–30 %. Ursache: Fischauge und schräge Zeilen. | Noch offen: Auswertung auf dem Boden statt in Pixeln, sobald die Kamera kalibriert ist. Danach Kp neu bestimmen, weil die Werte dann größer werden. |
| Auf der **Beispielstrecke** ist das Auto an der **Kreuzung** in den Querarm abgebogen. Die gebogenen Randlinien der Kreuzung wurden für die Spur gehalten. | Kanten werden jetzt mit ihrer Steigung weitergeführt und müssen dort liegen, wo die Kante von unten hinkommt. In der Kreuzung fährt das Auto so geradeaus. |
| Die echten Kurven sind **enger** (R ≈ 0,47 m). Mit 25° Lenkeinschlag hat das Auto bis zu 22 cm neben der Mitte gelegen. | Mit deinen gemessenen 35° sind es höchstens 9–13 cm. Der Servo-Bereich muss beim Kalibrieren den vollen Einschlag erreichen. |
| **Start-/Ziellinie** fehlte. | `main.py` erkennt die gestrichelte Querlinie im Nahbereich und setzt Flag-Bit 2. Der K64 zählt die Überfahrten und loggt die Zeit dazwischen (`Start-/Ziellinie Nr. 2 (seit der letzten 22.02 s)`). Auf der Beispielstrecke wurde jede echte Überfahrt erkannt, ohne Fehlmeldung. |

Vorher/nachher bei Gas 0,25–0,45, jeweils 25 s, noch mit den alten Annahmen für die Teile (R = 0,6 m, Gerade 1 m):

| | vorher (alte Auswertung, Kp 1,2) | jetzt |
|---|---|---|
| Oval: Abstand Mitte (mittel/max) | 36–40 / 81–87 mm | 15–16 / 47–54 mm |
| Acht: Abstand Mitte (mittel/max) | 42–46 / 130–151 mm | 22–23 / 59–67 mm |
| Kurs: Abstand Mitte (mittel/max) | 38–46 / 87–182 mm | 32–40 / 93–99 mm |
| falsche Kreuzungen auf Oval/Kurs (Bilder) | 267–279 / 199–234 | 0 / 0 |

Mit den Maßen aus dem Regelwerk (R = 0,475 m, Gerade 0,75 m) und 35° Lenkeinschlag (Regressionstest, 32 s):

| Strecke | Abstand Mitte mittel/max | Spur verlassen | Start-/Ziellinie (gezählt/wirklich) |
|---|---|---|---|
| Beispiel 2027, Gas 0,25 / 0,35 / 0,45 | 41–44 / 132–133 mm | 0 | 1/1, 2/2, 2/2 |
| Oval | 32–34 / 87–101 mm | 0 | – |
| Kurs | 43–49 / 120–130 mm | 0 | – |
| Acht (sehr eng: Schleifen 270° direkt an der Kreuzung) | 37–50 / 132–480 mm | bei Gas 0,45: 2 | – |

Mit allen Licht-Vorlagen (dunkle Halle, Sonne mit Schatten, Neonlicht, Glanz, Rauschen, Schmutz, alles zusammen) blieb das Auto mit den alten Teilmaßen auf allen drei Strecken in der Spur. Einzige Ausnahme ist die **Acht mit starker Bewegungsunschärfe**: An der Einmündung zur Kreuzung verliert die Kamera die Linie, und der K64 hält richtig an („STOPP: Kamera sieht keine Linie“).

---

## 7. Grenzen der Simulation

- **Fahrzeugwerte sind geschätzt:** Masse, Reifen, Lenkgeschwindigkeit, wie der Fahrtregler Gas umsetzt. Sobald das Auto fährt, vergleichen wir Aufnahmen und passen das Modell an (`nxpsim/fahrzeug.py`, `FahrzeugParameter`).
- **Kamera:** Bis die Kalibrierung mit Rapid3r fertig ist, wird eine Standardkamera benutzt: 36,5 cm hoch, 32° nach unten geneigt. Mit `--kalibrierung pose.json` wird die echte Einbaulage verwendet. Die `lens.json` muss dann im selben Ordner liegen.
- **Streckenteile:** aus dem Bild im Regelwerk ausgemessen (siehe oben), nicht an echten Teilen. Bitte nachmessen.
- **Lenkeinschlag:** 35° je Seite, mit Geodreieck geschätzt. Die Anschläge des Servos liegen bei 1780/930 µs (03.12.). Der Simulator rechnet deshalb mit ca. 12 µs pro Grad; die Grenzen der Firmware (1740/980 µs) ergeben ca. 31°. Wenn ihr den Winkel an den Grenzen nachmesst, `servo_us_pro_grad` in `nxpsim/fahrzeug.py` anpassen.
- **Noch nicht drin:** Würfel/Hindernis (und damit das Anhalten nach der Ziellinie), Nutzung von Gyro und Hall-Sensor in der Firmware. Das Modell liefert die Sensorwerte aber schon (`takt.csv`: `gyro_gps`, `hall_pulse`).

---

## 8. Dateien

| Datei | Inhalt |
|---|---|
| `simulator.py`, `auswertung.py`, `strecke_bauen.py`, `regressionstest.py`, `selbsttest.py` | Startprogramme |
| `strecken/` | eigene Strecken (JSON), z. B. `beispiel_s_kurve.json` |
| `k64lib/sim_api.c`, `k64lib/build_k64lib.py` | K64-Logik als Bibliothek (DLL/SO) mit Quell-Prüfsumme |
| `nxpsim/k64.py` | Anbindung der Bibliothek an Python |
| `nxpsim/kamera_algo.py` | lädt die `main.py` aus `NXPSIM_MAIN_PY` (bis 3.0 angeschlossen ist: 1.0 aus dem Archiv) und ruft dieselben Funktionen auf wie die Kamera |
| `nxpsim/strecke.py` | Streckenvorlagen aus Regelwerk-Teilen, Weltbild zum Rendern |
| `nxpsim/kamera_modell.py` | Fischauge-Modell (gleiches Format wie Rapid3r: `lens.json`, `pose.json`) |
| `nxpsim/render.py` | Kamerabild mit Licht, Schatten, Glanz, Flackern, Unschärfe, Rauschen, Belichtungsautomatik |
| `nxpsim/fahrzeug.py` | Einspurmodell mit Reifenschlupf, Allrad, Lenkspiel, Servo-Geschwindigkeit, Sensoren |
| `nxpsim/simulation.py` | der Zeitablauf (1-ms-Schritte) und die Aufnahme |
| `nxpsim/wahrheit.py` | die Wahrheit: wo die Streckenmitte wirklich im Bild liegt |
| `nxpsim/analyse.py` | Geschwindigkeit aus dem Bild, Ereignisse aus dem Log |
| `nxpsim/ansicht.py`, `nxpsim/oberflaeche.py` | Ansichten und Fenster (matplotlib) |
| `nxpsim/streckeneditor.py` | Strecken-Baukasten |
| `nxpsim/batch.py` | Regressionstest |
| `sim_pid.py` | die alte Mini-Simulation P/PD/PID |
