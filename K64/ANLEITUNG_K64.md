# K64 programmieren, flashen, in Betrieb nehmen

Stand: 29.11.2026 · Firmware v0.1 · Board: NXP Cup MainBoard V2.0 HE-ARC (RDDRONE-CUPK64, MK64FN1M0VLL12)

**Aufgabenteilung:** Die Kamera (OpenMV) erkennt die Strecke und schickt 30–60 Mal pro Sekunde den Versatz der Streckenmitte. Der K64 macht daraus mit dem PD-Regler den Lenkbefehl, steuert Servo und Fahrtregler und hält das Auto bei Problemen an (Not-Stopp).

```
Kamera ──UART 115200──▶ K64 ──PWM──▶ Servo (J7)
 $L,... Versatz           PD-Regler ─▶ Fahrtregler (J8)
        ◀── $S,... Status  DIP/Taster/Potis/LEDs, Log über J-Link (RTT)
```

Was im Ordner `K64` liegt:

| Pfad | Inhalt |
|---|---|
| `Firmware/source/` | kompletter Quellcode → wird in das MCUXpresso-Projekt kopiert |
| `Firmware/source/Car/car_config.h` | **alle Einstellwerte** (Servo, Fahrtregler, Regler) |
| `Firmware/test/` | Tests am PC (für morgen nicht nötig) |

---

## 1. Sicherheit – vor dem ersten Einschalten

1. **Servo-Spannung.** Laut Schaltplan liegt auf J7 und J8 am **mittleren Pin (Pin 2) die Spannung von J2** (über 1 Ω). Bei uns hängt an J2 ein Spannungswandler mit **7,3 V** (gemessen 01.12.) → der Servo (4,8–8,4 V) kann direkt an J7. Ohne Wandler wäre es die Akkuspannung (3S bis 12,6 V) – zu viel für den Servo.
   **Messen:** Board an den Akku, Multimeter zwischen J7 Pin 1 (Masse) und Pin 2.
   Liegt dort mehr als 8,4 V, darf das rote Servokabel nicht auf Pin 2. Stattdessen:
   - Plus vom BEC des Fahrtreglers nehmen (BEC-Spannung des PULSAR B-30 in dessen Anleitung prüfen, 6–7,4 V passen),
   - oder einen eigenen BEC/Spannungsregler (6–7,4 V, ≥ 3 A) nehmen.
   An J7 kommen dann nur Signal (Pin 3) und Masse (Pin 1).
   Für Tests am Tisch geht auch ein **Labornetzteil mit 7,5 V an J2** (Strombegrenzung ca. 1 A): Dann liegen an J7 auch nur 7,5 V.
2. **Fahrtregler an J8:** nur Signal (Pin 3) und Masse (Pin 1). Die **rote Ader nicht** anschließen. Sie ist der BEC-Ausgang des Reglers (5,15 V gemessen), und auf J8 Pin 2 liegen schon die 7,3 V des Boards. Die rote Ader kann stattdessen die Kamera versorgen (VIN).
3. **Der Fahrtregler ist ein Flugregler (geklärt 03.12.).** So steht es in der Anleitung des PULSAR B:
   - **1000 µs = Motor aus.** Nur wenn er das beim Einschalten sieht, wird er scharf: Er piept einmal pro Akkuzelle (3S: 3×), dann „Beep – Beep“. Danach ist er still.
   - Längere Pulse = Gas, **nur vorwärts**. Kein Rückwärts, keine Bremse: Bei einem Stopp rollt das Auto aus.
   - Sieht er beim Einschalten mehr als „Gas 0“, **piept er immer weiter** (rhythmisch, ca. 2× pro Sekunde) und bleibt aus. So war es am 03.12. mit der alten Firmware (1500 µs).

   Die Firmware sendet nach dem Einschalten 3 s lang nur 1000 µs, mehr nur in der MESSFAHRT (bis 18.12. MOTORTEST) und beim Fahren. **Gefahr:** Ist der Regler scharf und startet dann ein Programm, das 1500 µs sendet (alte Firmware, fremdes Testprogramm), läuft der Motor mit halbem Gas los. **Deshalb beim Flashen den Fahrtregler-Stecker von J8 abziehen.**
   Den Gasweg des Reglers **nicht neu einlernen**: Dafür müsste er beim Einschalten Vollgas sehen. Er läuft auch so (Teamtest `Antrieb.c`: scharf mit 1000 µs, dreht ab ca. +60–70 µs). Hat der Regler ein dünnes Zusatzkabel (Umkehrkabel), das nirgends einstecken.
4. **Erste Motortests nur mit Rädern in der Luft** (Auto aufbocken).
5. **DIP1 ist der Motorschalter.** Solange DIP1 aus ist, gibt die Firmware nie Gas.

## 2. Software installieren (einmalig, ca. 45 min, große Downloads)

1. Kostenloses **NXP-Konto** anlegen (nxp.com).
2. **MCUXpresso IDE** (Windows) von nxp.com herunterladen und installieren. Treiber-Abfragen bestätigen.
3. **SEGGER J-Link Software and Documentation Pack** von segger.com/downloads/jlink installieren. Darin sind J-Link Commander, J-Link RTT Viewer und die Treiber.
4. **SDK für den K64** in der MCUXpresso IDE:
   - Im Quickstart-Panel (unten links) bzw. in der Ansicht *Installed SDKs* auf **Download and Install SDKs** klicken.
   - Nach `FRDM-K64F` bzw. `MK64FN1M0xxx12` suchen und installieren.
   - Alternative: mcuxpresso.nxp.com → SDK Builder → `MK64FN1M0xxx12` → Toolchain **MCUXpresso IDE** → ZIP laden → in die Ansicht *Installed SDKs* ziehen.

## 3. J-Link anschließen und testen (ca. 10 min)

1. J-Link EDU mini mit dem 10-poligen Flachkabel an **J13** (Pin 1 = 3,3 V, 2 = SWDIO, 4 = SWCLK, 10 = Reset).
   - Pin 1 am Board (Markierung im Aufdruck) muss zu Pin 1 am Kabel passen (farbiger Streifen bzw. Dreieck).
2. **Board einschalten.** Der J-Link versorgt das Board nicht, er misst nur die 3,3 V an Pin 1. Der USB-Anschluss des Boards kann **nicht** programmieren.
3. **J-Link Commander** starten und eingeben:
   ```
   connect
   MK64FN1M0XXX12      (Gerät)
   S                   (SWD)
   4000                (kHz)
   ```
   Erwartet wird `Found SW-DP with ID 0x2BA01477` und `Cortex-M4 identified`. Dann `exit`.
   - Bei `VTref = 0.000V` hat das Board keinen Strom, oder das Kabel steckt falsch herum.
   - Bei `VTref` um 2,8 V und `Communication error while accessing MDM-AP` steckt das Kabel verdreht, oft am J-Link selbst. Dort sieht man die Richtung nicht (so am 02.12.). Ist die richtige Richtung gefunden, Stecker und Buchse mit Edding markieren.
   - Bei „Device is secured … unlock?“ mit Ja bestätigen. Das löscht den Flash, ist aber unkritisch.

## 4. Projekt anlegen (ca. 10 min)

1. MCUXpresso IDE starten. Workspace z. B. `C:\Users\dylan\mcux_ws`, **nicht im Dropbox-Ordner** (Build-Dateien und Dropbox vertragen sich schlecht).
2. *File → New → Project → C/C++ → New C/C++ Project* (oder Quickstart → *Create a new C/C++ project*).
3. SDK-MCU **MK64FN1M0xxx12**, Board **frdmk64f** wählen → *Next*.
4. Projektname `nxpcup_k64`, Typ **C Project** (nicht C++), sonst Standard → *Next*.
   Unter *Advanced*: Floating Point **FPv4-SP (Hard ABI)** (Standard). Falls angeboten, Library `Redlib (nohost-nf)` oder `NewlibNano (nohost)` wählen → *Finish*.
5. Im Projekt-Explorer unter `source` die erzeugte Datei **`nxpcup_k64.c` löschen**. Das ist das Beispiel-`main`, wir haben ein eigenes.
6. Den **Inhalt** von `K64\Firmware\source\` in den Ordner `source` des Projekts kopieren: `car_main.c` und die Ordner `Car`, `RTT`, `Interfaces`, `Modules`, `Utils`. Entweder direkt in den Projekt-Explorer ziehen („Copy files“) oder im Windows-Explorer kopieren und dann in der IDE *Rechtsklick → Refresh*.
7. **Bauen** (Hammer-Symbol). Erwartet: 0 Fehler. Einzelne Warnungen aus den HE-ARC-Dateien (`Interfaces/`, `Modules/`) sind normal.

Zwei Regeln für eigenen Code:
- `BOARD_InitBootClocks()` **nicht** aufrufen. Das FRDM-Board hat eine andere Taktquelle; den Takt stellt `mCpu_Setup()` ein (100 MHz aus dem 8-MHz-Quarz).
- **Kein `printf`.** Ohne Debugger bleibt das Programm daran hängen. Zum Loggen gibt es `log_line()` über RTT (Abschnitt 6).

## 5. Flashen und starten

1. Quickstart → **Debug**. Beim ersten Mal die Probe **SEGGER J-Link** auswählen.
   Wird keine gefunden: *Window → Preferences → MCUXpresso IDE → Debug Options → SEGGER J-Link options* und dort den Pfad zu `JLinkGDBServerCL.exe` eintragen.
2. Das Programm wird geflasht und hält am Anfang von `main` an → **Resume (F8)**.
3. Ohne Debugger laufen lassen: Debug-Sitzung beenden (rotes Quadrat) und das Board einmal aus- und wieder einschalten. Das Programm bleibt im Flash.

**Neue Firmware einspielen** (das Projekt gibt es schon):
1. **Regler-Stecker von J8 abziehen**, Räder in die Luft.
2. Im Windows-Explorer im Ordner `source` des Projekts den Ordner `Car` und die Datei `car_main.c` durch die neuen ersetzen. In der IDE Rechtsklick auf das Projekt → *Refresh*.
3. Bauen (Hammer), erwartet: 0 Fehler. Dann *Debug* und *Resume* (F8) wie oben.
4. Prüfen, ob die neue Version läuft: Im RTT Viewer steht beim Start `==== NXP Cup K64 Firmware 3.2 (2026-12-22) ====`.
5. Debug-Sitzung beenden, Board aus, Regler-Stecker wieder an J8.

## 6. Erster Test – nur das Board, nichts angesteckt

- **LED1** blinkt 3 s schnell (Startphase), danach langsam. Dann läuft das Programm.
- **Live-Log:** *J-Link RTT Viewer* starten → USB, Gerät `MK64FN1M0XXX12`, SWD, 4000 kHz, RTT Control Block *Auto Detection* → OK. Das geht auch, während das Auto ohne Debugger läuft. Im Log steht z. B.:
  ```
  [3.00] Startphase vorbei, Fahrtregler bereit
  [3.20] FAHREN BEREIT | Kamera fehlt | e=0.000 u=0.000 | Servo 1355 ESC 1000 | P1=0.00 P2=0.50 Kp=2.00 Kd=0.080 | Ub=7.3V
  ```
- Jetzt die Bedienelemente durchprobieren:
  - **DIP-Schalter** umlegen → im Log erscheint `Betriebsart: …`.
  - **Potis** drehen → `P1`/`P2` ändern sich.
  - **SW1** in FAHREN drücken → `Start nicht moeglich: …`. Das ist ohne Kamera richtig so.
- `Ub` sollte ungefähr der Akku- bzw. Netzteilspannung entsprechen.

## 7. Servo kalibrieren – Betriebsart SERVO-KAL (DIP2 an, DIP3 aus)

Voraussetzung: Die Servo-Versorgung ist geklärt (Abschnitt 1). Dafür braucht man keine Strecke und keine Kamera, nur RTT Viewer, ein Lineal und ein Geodreieck.

**Vorbereitung**
- Den Fahrtregler braucht man hier nicht: Stecker von J8 abziehen.
- Auto auf eine Kiste stellen, sodass die Räder frei hängen. Finger weg vom Lenkgestänge, der Servo ist stark und schnell.
- Servo an J7 (= **Servo1**, im Schaltplan „Steering Servo“): Signal (weiß/gelb/orange) an Pin 3, Masse (schwarz/braun) an Pin 1.
- DIP-Schalter **vor dem Einschalten**: DIP1 aus, DIP2 an, DIP3 aus, **DIP4 aus**. Beim Einschalten geht der Servo auf `SERVO_CENTER_US` (kalibriert am 03.12.: 1355 µs).
- **SW1 = +10 µs, SW2 = −10 µs.** Festhalten wiederholt den Schritt: nach 0,5 s 10 Schritte pro Sekunde. Jeder Wert steht im Log (`Servo = 1530 us`). Der Bereich ist auf 800–2200 µs begrenzt. Ein Wechsel der Betriebsart setzt den Wert auf `SERVO_CENTER_US` zurück.

**Ablauf.** Immer von **hinten** schauen, mit Blick in Fahrtrichtung.
1. **Richtung:** SW2 ein paarmal tippen. Lenken die Räder nach links, gilt „kleinere Zahl = links“. Sonst ist es umgekehrt.
2. **Anschläge:**
   - Weiter tippen, bis sich das Rad nicht mehr bewegt oder der Servo laut brummt.
   - Dann 2 Schritte (20 µs) zurück. Der Servo muss jetzt ruhig sein, leises Fiepen ist normal.
   - Mit SW1 genauso zur anderen Seite.
   - Nie lange am Anschlag brummen lassen: Der Servo zieht dann viel Strom und wird heiß.
   - Optional den Lenkwinkel an beiden Enden mit dem Geodreieck messen. Es sollten mindestens 25° sein, so viel brauchen die engen Kurven.
3. **Mitte:**
   - Ein Lineal außen flach an Hinter- und Vorderrad derselben Seite legen.
   - Sind die Abstände zur vorderen und zur hinteren Felgenkante des Vorderrads gleich, steht das Rad gerade.
   - Wegen des Lenkspiels einmal von links (Wert A) und einmal von rechts (Wert B) herantippen. Mitte = (A + B) / 2.
   - 10 µs genau reicht. Das macht auf der Geraden knapp 1 cm Versatz (bei Kp 2).
   - **Bei viel Spiel** (so bei Otto): Mitte = Mitte zwischen den beiden Anschlägen. Am Anschlag drückt der Servo das Spiel auf beiden Seiten gleich weit zur Seite, deshalb hebt es sich dort auf. Das setzt gleich weite Anschläge voraus, was bei dieser Bauart normal ist.
4. **Gleich starke Ausschläge:** Für beide Seiten ungefähr den gleichen Abstand zur Mitte nehmen; 10–20 µs Unterschied sind egal.
   Otto (03.12.): Anschläge 1780 µs (links) und 930 µs (rechts), also größere Zahl = links. Mitte (1780 + 930) / 2 = 1355. Ruhig ist der Servo bei 1740 und 980 (385 und 375 µs von der Mitte, je ca. 31°).
5. **Eintragen:** Werte in `Car/car_config.h` eintragen, neu bauen und flashen. Gilt „größere Zahl = links“, kommt die größere Zahl zu `SERVO_LEFT_US`.
6. **Schwenk-Test:**
   - Erst DIP4 an, dann DIP2 an. War DIP2 schon an: aus und wieder an.
   - Dann beginnt der Schwenk immer links: links – Mitte – rechts – Mitte, je 1,5 s.
   - Die Räder müssen zuerst nach **links** gehen. Sonst `SERVO_LEFT_US` und `SERVO_RIGHT_US` tauschen und neu flashen.
   - An den Enden darf nichts brummen. Danach DIP4 wieder aus. Zum Hinhören müssen die Vorderräder frei hängen: Auf dem Boden reiben die Reifen, dann kann der Servo bei vollem Einschlag auch ohne Anschlag leise surren.
   - **Geht die Lenkung leicht?** In der Mitte müssen die Räder gleich stehen, egal ob sie von links oder von rechts kommen (Otto am 22.12.: 1–2° Unterschied, das ist normal). Stehen sie deutlich verschieden oder surrt der Servo auch in der Mitte, hängt die Lenkung: Mutter vorne am Lenkschieber zu fest (sie sitzt mit einem Kunststoff-Gleitring zusammen) oder ein Kabel im Weg. Fehlt diese Mutter, hat die Lenkung zu viel Spiel (so bis 22.12.).
   - **Nur mit kalibrierten Werten.** Ungeprüfte Grenzen fahren den Servo gegen den Anschlag, z. B. der alte Stand 1220/1820.
7. **Spurstangen (22.12.):** Fährt das Auto nicht in der Mitte der Servo-Grenzen geradeaus, fehlt auf einer Seite Einschlag. Bei Otto war die linke Spurstange 2–3 mm länger als die rechte: geradeaus bei ca. 1400 statt 1360 µs, links nur 45 cm Radius, rechts 37 cm.
   - Akku ab. Nur die beiden hinteren Stangen (Achsschenkel zur Lenkung), nicht die kurzen davor (die sind für den Sturz).
   - Den **Sechskant in der Mitte** drehen und die schwarzen Kugelpfannen dabei festhalten. Er ist keine Mutter, sondern fest mit der Stange verbunden: Außen (Radseite, an der kleinen Rille neben dem Sechskant zu erkennen) hat die Stange Linksgewinde, innen Rechtsgewinde. Deshalb schrauben sich beide Enden gleichzeitig hinein oder heraus. Dem Bild nach passt ein 5,5er-Schlüssel.
   - **Richtung:** Dreht man den Sechskant oben herum nach hinten, wird die linke Stange kürzer und die rechte länger. Die Räder zeigen dann weiter nach links. Probe: Wird eine Stange kürzer, ist auf beiden Seiten weniger Gewinde zu sehen.
   - **Wie weit:** Eine Umdrehung (6 Flächen) ändert die Länge um ca. 1 mm (M3, 2 × 0,5 mm) und verschiebt die Lenkung um ca. 40 µs (ca. 3°). Beide Stangen gleich weit drehen, eine kürzer und eine länger, so bleibt die Vorspur gleich.
   - Die Servo-Grenzen (980 / 1740) bleiben, denn der Anschlag sitzt innen an der Lenkung. Danach trotzdem den Schwenk-Test machen: An keinem Ende darf der Servo brummen.
   - In `Kamera/einstellungen.py` `LENK_VERSATZ_US` eintragen (hier −40), sonst rechnen Kamera und K64 mit der alten Mitte. Genau messen: ein paar Runden aufnehmen, `PC/Pruefstand/streckenplan.py`.
   - Kein Kabel und kein Stecker darf an die Spurstangen kommen (der Balancer-Stecker des Akkus lag am 22.12. lose darunter).

Ohne RTT Viewer: im Debugger pausieren und `g_car.out.servo_us` ansehen.

## 8. Fahrtregler einrichten – Betriebsart MESSFAHRT (DIP2 an, DIP3 an, bis 18.12. MOTORTEST). Räder in der Luft!

Der Regler ist ein Flugregler: 1000 µs = aus, mehr = vorwärts (Abschnitt 1, Punkt 3).

1. Fahrtregler an J8 (= **Servo2**, im Schaltplan „Spare Servo“): Signal an Pin 3, Masse an Pin 1, **rote Ader nicht anschließen**.
2. Auto aufbocken, **Poti 1 ganz zurück**, DIP1 aus. Einschalten → 3 s Startphase (LED1 schnell).
   Der Regler meldet sich: ein Piep pro Akkuzelle, dann „Beep – Beep“. Danach ist er still und scharf.
   **Piept er immer weiter** (rhythmisch), sieht er nicht „Gas 0“. Im Log muss `ESC 1000` stehen. Steht dort `ESC 1500`, läuft noch die alte Firmware. Steht dort 1000: Stecker an J8 prüfen (Signal auf Pin 3, Masse auf Pin 1, beide nötig).
3. **DIP1 an** → **SW1**. LED3 blinkt 1 s, danach leuchtet LED4.
4. Poti 1 **langsam** aufdrehen. In jeder Log-Zeile steht hinter `Servo 1355` der Wert für den Fahrtregler, z. B. `ESC 1060`. Bis P1 = 0,03 steht dort 1000 (aus), danach 1060 bis 1150 (`POTI_GAS_MAX_US`):
   - Den Abstand zu 1000, ab dem sich das Rad dreht, als `ESC_FWD_START_US` eintragen. **Ergebnis 04.12.:** Das Rad dreht schon beim kleinsten Wert 1060 (in der Luft) → 60 passt.
   - Dreht das Rad **rückwärts**: Akku ab, dann zwei der drei Motorkabel tauschen. `ESC_FWD_SIGN` bleibt `+1` (kürzere Pulse sind beim Flugregler nur „aus“).
   - `ESC_FWD_MAX_US` (bis Firmware 3.1: 150, seit 3.2: 250) ist das meiste Gas, das die Kamera verlangen darf. Mit einem Poti geht höchstens `POTI_GAS_MAX_US` (150).
5. **Stopp:** SW1 oder SW2 drücken, oder DIP1 aus. Der Motor geht sofort aus, das Auto rollt aus (keine Bremse).
6. **Seit 3.0 (19.12.):** Die MESSFAHRT hört nach `MESSFAHRT_MS` (3 s, Kamera-Wert `MESS` bis 10 s) von selbst auf, Stoppgrund „Messfahrt zu Ende“. Zum Weitermachen wieder SW1. Poti 2 lenkt (Mitte = gerade, Linksanschlag = voll links, Rechtsanschlag = voll rechts), auch schon im Stand. Auf dem Boden misst man damit Tempo je Gaswert und Kurvenradius je Lenkwert (Kamera mit `AUFNAHME = 4` nimmt mit auf). Nur mit genug Platz!

Hat euer bisheriges Testprogramm schon funktionierende Werte, übernehmt die.

## 9. Kamera anschließen

| Kamera (OpenMV RT1062) | K64-Board J12 |
|---|---|
| P4 (UART1 TX) | Pin 4 (RX, PTC14) |
| P5 (UART1 RX) | Pin 5 (TX, PTC15) |
| GND | Pin 1 (GND) |

Beide Seiten arbeiten mit 3,3 V. **Masse muss verbunden sein.** J12 liefert keinen Strom für die Kamera; sie braucht ihre eigene Versorgung (USB oder VIN, nie beides gleichzeitig).

- **Pins an der Kamera:** Die Beschriftung (P4, P5, GND …) steht **neben** dem Pin, nicht direkt daran. Man verrutscht leicht um einen Pin. Mit dem Pinout-Bild von OpenMV vergleichen, P4/P5 liegen dort ganz außen (so am 02.12. verwechselt). Kamera-GND kann auch an jede andere Masse des Boards, z. B. J7 Pin 1.
- **Pin 1 von J12 finden:** Durchgangsprüfer zwischen den Pins von J12 und Masse (z. B. J7 Pin 1). Der Pin mit Durchgang ist Pin 1 (GND), von dort weiterzählen.
  Gegenprobe bei eingeschaltetem Board und laufender Firmware: Spannung jedes J12-Pins gegen Masse messen. Von Pin 1 aus ergibt das 0 V (GND) – nichts – nichts – **3,3 V** – **3,3 V** – nichts. Pin 4 (K64 empfängt, Pull-up) ist der 3,3-V-Pin näher an GND, Pin 5 (K64 sendet) der andere. Zeigt kein Pin 3,3 V, stimmt am Board oder an der Firmware etwas nicht.
- **Reihenfolge:** Erst die Kamera einschalten (USB), dann den K64. Ausschalten umgekehrt: erst den K64, dann die Kamera abziehen. Sonst versorgt der K64 die ausgeschaltete Kamera über die Datenleitung mit.
- **Servo** erst nach dem Kalibrieren (Abschnitt 7) anstecken. Vorher lenkt der Test bis an die ungeprüften Anschläge. Ob die Verbindung steht, zeigen auch ohne Servo LED2, das RTT-Log und die `$S`-Zeilen.

0. **Kamera allein:** Nur P4 und P5 der Kamera mit einem Kabel verbinden, `Kamera/werkzeuge/uart_schleife.py` starten. Im Terminal muss jede Sekunde `-> ok` stehen. Dann das Kabel wieder abziehen.
1. **Verbindungstest:** Kamera an J12 anschließen, `Kamera/werkzeuge/uart_test.py` in der OpenMV IDE starten, den K64 auf **LENKTEST** (DIP2 aus, DIP3 an, DIP1 aus). Erwartet:
   - LED2 leuchtet. Alle 10 s meldet der Test 2 s lang „keine Linie“, dann blinkt LED2.
   - Das RTT-Log zeigt `Kamera 30Hz Linie …`.
   - Im OpenMV-Terminal stehen die `$S,…`-Zeilen vom K64 (statt `(nichts empfangen)`).
   - Mit angestecktem, kalibriertem Servo: Der Servo pendelt.
   - LED2 bleibt aus: Richtung Kamera → K64 fehlt (P4 → J12 Pin 4, GND, Baudrate). LED2 an, aber `(nichts empfangen)`: Richtung K64 → Kamera fehlt (J12 Pin 5 → P5).
   > **Umbau 3.0 (18.12.2026):** Die Schritte 2–6 beschreiben das Kamera-Programm 1.0. Es liegt nur noch im Release `archiv-2026-12-18`. Für 3.0 gilt `Kamera/LIESMICH.md`; dieser Teil wird neu geschrieben, sobald 3.0 auf der Kamera läuft.
2. **Linienerkennung:** `main.py` (1.0) starten und das Auto in LENKTEST von Hand über die Strecke schieben. Die Räder müssen in die Kurve lenken.
   Ohne Strecke geht es auch mit zwei Streifen schwarzem Klebeband auf hellem Boden oder weißem Papier, außen gemessen ca. 55 cm auseinander. Oder mit der **Teststrecke zum Ausdrucken**: `Doku/Teststrecke/Teststrecke_A4.pdf` (10 Blätter A4 quer, ca. 1 m gerade Strecke, Anleitung auf Seite 1). Die Hinterräder stehen dabei schon auf dem Papier. Das Auto mittig stellen und dann zur rechten Linie schieben oder nach rechts drehen. Die Räder müssen nach links lenken, also zurück zur Mitte.
   Lenken sie **falsch herum**, liegt es an einem von zwei Dingen:
   - Die Kamera hängt kopfüber → in `main.py` `BILD_DREHEN = True` setzen.
   - Links und rechts sind am Servo vertauscht → Schwenk-Test (Abschnitt 7).
3. **Mitte einstellen:** Auto genau mittig und gerade auf ein gerades Stück stellen. Im OpenMV-Terminal die drei Zahlen der `$L`-Zeile ansehen. Weichen sie deutlich von 0 ab (mehr als ±50), `X_MITTE` in `main.py` anpassen: ein Pixel ändert die Werte um etwa 10–20. Sind die Werte negativ, `X_MITTE` kleiner machen; sind sie positiv, größer.
   Ist `X_MITTE` falsch, lenkt das Auto immer zu einer Seite. So war es am 03.12.: Mit 160 statt ca. 150 lenkte es ca. 9° nach links. Werden die Zahlen von nah nach fern deutlich größer oder kleiner, ist die Kamera verdreht. Dann die Kamera drehen, statt nur `X_MITTE` zu ändern. `X_MITTE` gilt nur für das echte Auto, die Simulation benutzt ihren eigenen Wert.
4. **Bildrate prüfen:** Das Terminal zeigt `Bilder/s`. Unter 20 Bildern/s `SCHRITT = 4` setzen. Steht beim Start „Viper nicht verfuegbar“, läuft die langsame Python-Version; das sagt auch `viper_test.py`.
5. Wenn alles passt, `main.py` als `main.py` auf das Laufwerk der Kamera kopieren. Dann startet sie ohne PC.
6. **Aufnahme auf die SD-Karte (seit 04.12. als einzelne JPG-Bilder):** Standardmäßig aus (`AUFNAHME = 0`).
   - `AUFNAHME = 4` (so ist `main_aufnahme.py` seit 08.12. eingestellt): nimmt nur während der Fahrt auf, also wenn der K64 in FAHREN ist, ab dem Countdown bis 2 s nach dem Halt. Stehen, Hochheben und Wegtragen kommen nicht mehr in die Aufnahme. Braucht den K64-Status (siehe unten).
   - `AUFNAHME = 3`: nimmt auf, solange die Kamera die Linie sieht, und 2 s danach. Zum Ausschalten das Auto hochheben, warten bis die blaue Kamera-LED aus ist, dann ausschalten. Gut für Tests im Stand. `AUFNAHME = 2` nimmt immer auf. `AUFNAHME = 1` nur, solange der K64 in FAHREN oder LENKTEST ist (und 2 s danach); dafür muss die Kamera die Statuszeilen vom K64 bekommen (Terminal zeigt `K64: $S,…`, nicht `K64: -`). `K64: -` ist normal, solange nur die Kamera am USB hängt und das Board aus ist.
   - Seit 04.12. nachmittags: Die Aufnahme beginnt frühestens 2 s nach dem Start (`AUFNAHME_START_MS`). Dauert das Speichern eines Bildes länger als 120 ms (`AUFNAHME_STAU_MS`), schaltet sie sich ab, damit eine langsame Karte nie das Fahren stört (der K64 hält nach 150 ms ohne Kamera an). Fehlt die Karte unter `/sdcard`, versucht die Kamera einmal, sie selbst einzuhängen. Auf der Karte entsteht `kamera_log.txt` mit Start, Karte, Anlege- und Speicherzeiten und dem Grund, warum die Aufnahme ausging.
   - Gespeichert wird jedes 2. Bild (`AUFNAHME_JEDES = 2`, ca. 23 Bilder/s) als `b00000.jpg`, `b00001.jpg` …, dazu `bilder.csv` mit allen Werten und `meta.json`. Pro Einschalten ein Ordner: `fahrten/auto_001`, `auto_002` … Seit 08.12. liegen die Bilder in Unterordnern `t000`, `t001` … mit je 250 Bildern (`AUFNAHME_ORDNER_BILDER`). Grund: Mit vielen Dateien in einem Ordner wurde das Speichern immer langsamer (12 ms am Anfang, 29 ms nach 1400 Bildern), und die Kamera fiel von 43 auf 33 Bilder/s. `auswertung.py` liest beide Formen.
   - **Wichtig:** Steckt eine SD-Karte, startet die Kamera die `main.py` **von der Karte**. Also: Karte einstecken, USB an, `main.py` mit `AUFNAHME = 2` über *Tools → Save open script to OpenMV Cam* speichern (landet dann auf der Karte). Ohne `main.py` auf der Karte läuft gar nichts.
   - Nur ohne USB: Ist die IDE verbunden, nimmt die Kamera nicht auf. Die blaue LED der Kamera leuchtet, solange aufgenommen wird.
   - Ausschalten: nach der Fahrt 3 s warten (die Kamera sichert alle 2 s).
   - Auslesen: Karte in den Kartenleser, den Ordner `fahrten/auto_…` auf den PC kopieren, `python PC/Simulation/auswertung.py <Ordner>`. Die Simulation liest die JPG-Bilder direkt. Zum Weitergeben (z. B. an Claude) den Ordner vorher zippen (Rechtsklick → Senden an → ZIP-komprimierter Ordner): eine Datei statt Hunderter Bilder.
   - Bremst die Karte (Bildrate im Terminal unter ca. 25), `AUFNAHME_JEDES = 3`. Alte Art (alles roh in `bilder.u8`): `AUFNAHME_JPG = 0`.
   - **Am 03./04.12. kam keine Aufnahme zustande**, und das Auto war nach dem Einschalten ca. 30–50 s „tot“. Ursache war die alte Karte. Mit der neuen Lexar 32 GB (08.12.) startet die Kamera nach 4,6 s. Ein Bild zu speichern dauert im Mittel 15 ms (höchstens 28 ms), die Kamera schafft dabei weiter 45 Bilder/s. Das sind etwa 0,25 MB pro Sekunde (10–12 kB pro Bild). Die Karte kann deshalb auch beim normalen Fahren stecken bleiben. Wird der Strom während des Schreibens abgeschaltet, kann das Dateisystem der Karte kaputtgehen: vor dem Ausschalten das Auto hochheben und 3 s warten.
   - Weniger Bilder (`AUFNAHME_JEDES = 4`) reichen für einen groben Überblick (wo biegt das Auto falsch ab?). Für die Fehlersuche bei 2 bleiben: Viele Ausreißer dauern nur ein einziges gespeichertes Bild (08.12.: 5 in 16 s Fahrt).

## 10. Erste Fahrt („eine 0“)

1. Auto auf die Strecke, Kamera an. K64 auf **FAHREN** (DIP2 aus, DIP3 aus). **Firmware 3.0:** Kp, Kd, Glättung, Gas, Kurventempo, Gewichte und die Poti-Belegung kommen aus dem Profil der Kamera (`Kamera/einstellungen.py`, `PROFIL`). Die Kamera schickt sie, sobald der K64 sich meldet; der K64 übernimmt sie nur im Stand und nur innerhalb seiner Grenzen (`car_config.h`) und schreibt jeden Wert ins Log (`Kamera-Wert KP = 130 …`). Ohne Kamera-Werte gilt `car_config.h`. **DIP4 aus** = genau diese Werte, Potis ohne Wirkung. **DIP4 an** = Poti 1 und 2 verstellen, was im Profil unter `P1`/`P2` steht (Standard: Poti 1 = Kp, Poti 2 = Kd), Mitte = Wert aus dem Profil. Die Räder stehen in FAHREN gerade, bis das Auto fährt (seit 04.12.).
2. **LED2** muss dauerhaft leuchten (Linie erkannt).
3. DIP1 an (LED3 leuchtet) → **SW1** → 1 s Countdown → LED4 an.
4. Das Auto fährt nach dem Countdown von selbst mit dem Gas aus dem Profil los (`GAS` = 70 → `ESC 1070`, so fuhr es am 08.–22.12., ca. 0,5 m/s). **Kurventempo (3.0):** Die Kamera schickt die Krümmung voraus mit; in Kurven nimmt der K64 weniger Gas, bis `GASK` bei der Krümmung `KRV` (dazwischen gleichmäßig). Danach steigt es wieder langsam (`ESC_RAMP_US_PER_S`, 150 µs pro Sekunde). Seit der Kamera `3.0.0-beta.3` rechnet die Kamera das aus und schickt nur noch, wie viel Gas weg soll; im Log stehen deshalb immer `GASK = 62` und `KRV = 5000`, und `kr` ist der Gasabzug (0 = volles Gas, 5000 = 1062 µs). Läuft der Motor auf dem Boden nicht an: SW2, im Profil `GAS` um 5 erhöhen, Kamera neu starten (sie schickt die Werte im Stand). Nicht lange ganz unten stehen lassen: Läuft der Motor 2 s nicht an, schaltet der Regler ab (Anlaufschutz).
5. **Anhalten:** **SW2** oder SW1 drücken (seit Firmware 3.2 startet SW1 nach einem Stopp erst nach 1 s wieder), DIP1 aus, oder das Auto hochheben (Linie weg → Stopp nach spätestens 1,3 s: bis zu 1 s Gedächtnis der Kamera, dann 0,3 s). **Von selbst:** Mit `HALT` im Profil (Kamera ab `3.0.0-beta.3`) wird das Auto nach so vielen Metern langsam und hält an; im Log steht dann `STOPP: Kamera sieht keine Linie`. Im Rennen muss `HALT` 0 sein oder fehlen.
6. **Einstellen (3.0):**
   - **DIP4 an**, Standard-Belegung: **Poti 1 = Kp** (Linksanschlag 0,5 × · Mitte 1 × = Wert aus dem Profil · Rechtsanschlag 2 ×), **Poti 2 = Kd** (Linksanschlag 0 · Mitte 1 × · Rechtsanschlag 2 ×). Im Profil lässt sich das umstellen (`P1`, `P2`: 1 Kp, 2 Kd, 3 Glättung, 4 Gas, 5 Gas in Kurven, 0 nichts); Gas und Glättung verstellen die Potis genauso, Gas aber höchstens bis 150 oder so weit, wie im Profil steht.
   - Die gerade geltenden Werte stehen im Log (`Kp=… Kd=… Glaett=… Gas=… kr=…`) und in jeder Aufnahme der Kamera: In `bilder.csv` endet die `$S`-Zeile mit Kp × 100, Kd in ms, Glättung in ms und der Zahl der Kamera-Werte (z. B. `…,130,80,0,12*4E`).
   - **Gute Werte ins Profil übernehmen** (`Kamera/einstellungen.py`), nicht mehr in `car_config.h`. Dann muss der K64 nicht neu geflasht werden. Mehrere Profile nebeneinander sind möglich, oben steht, welches gilt.
   - Pendelt das Auto: Kp etwas zurück, oder Kd etwas auf. Kd nicht zu hoch: Der D-Anteil reagiert auf jeden Sprung der Kamera-Werte und macht die Lenkung dann ruckig (Simulation 04.12.: Kd 0,32 mit Flackern 2× so ruckig wie Kd 0,08). Zuckt es ohne zu pendeln: Kd etwas zurück. Am 08.12. war Kp ≈ 1,3 am ruhigsten.
   - Pendelt es erst bei mehr Tempo: Das ist normal, weil das Auto während der Verzögerung von Kamera und Servo weiter fährt. Kp etwas zurück.
   - **Lenkung ruckig:** Glättung `GL` im Profil (Zeit von gerade bis voll eingeschlagen in ms, 0 = aus; 120 war am 04.12. gut). Ab ca. 200 kommt das Auto bei mehr Tempo nicht mehr sicher um die Kurve, ab 260 gar nicht.
   - Schneidet es Kurven nicht und trägt nach außen: Kp erhöhen.
   - Schneidet es enge Kurven innen (Räder über der inneren Linie): mehr Gewicht auf „nah“ (`WN`/`WM`/`WF` im Profil, Standard 50 / 35 / 15).
   - Alte Belegung (Poti 1 = Gas, Poti 2 = Kp, mit DIP4 an Kd): `POTI_LENKUNG 0` in `car_config.h`, nur noch für die Simulation.
7. **Pure Pursuit (Firmware 3.1):** ein zweiter Lenkregler. Er gilt, wenn im Profil der Kamera `PP` größer als 0 ist (z. B. Profil `pp_250`); im Log steht dann `PP=250mm` statt `Kp=… Kd=…`. Er zielt auf einen Punkt der Spurmitte, `PP` mm vor dem Auto, und stellt die Lenkung auf den Kreis dorthin. Ohne Kamera-Werte oder mit `PP` = 0 lenkt wie immer der PD-Regler.
   - Kleineres `PP` = genauer in der Mitte, aber unruhiger; größeres `PP` = ruhiger, schneidet Kurven eher. Getestet am PC: 200 bis 300. Erlaubt sind 150 bis 600.
   - `KP`, `KD` und die Gewichte haben mit Pure Pursuit keine Wirkung. Stimmt etwas nicht, liegt es an den gemessenen Werten: Lenkkurve (`LENK_KURVE` in `car_config.h`), `DREH`, `VOR`, Tempo. Nach einem Umbau an Lenkung, Reifen oder Antrieb neu messen (`PC/Pruefstand/streckenplan.py`).
   - **Lenkmitte (`LV`, Firmware 3.2):** Verschiebt die ganze Lenkkurve um so viele µs, z. B. −40 nach dem Verstellen der Spurstangen (Abschnitt 7, Punkt 7). Der Wert steht in `Kamera/einstellungen.py` (`LENK_VERSATZ_US`).

Simulation mit dieser Firmware (`test/sim_regelkreis.c`): Auf dem Oval mit Kurvenradius 0,5–0,8 m bleibt das Auto bei 1–2 m/s mit den Startwerten innerhalb von ±6 cm.

## 11. Spickzettel

| DIP | aus | an |
|---|---|---|
| 1 | Motor gesperrt | Motor freigegeben |
| 2+3 | siehe Betriebsarten | |
| 4 | FAHREN, LENKTEST: Potis ohne Wirkung · SERVO-KAL: Taster | FAHREN, LENKTEST: Potis an (was `P1`/`P2` im Profil sagen, Standard Poti 1 = Kp, Poti 2 = Kd) · SERVO-KAL: Schwenk-Test |

| DIP2 | DIP3 | Betriebsart | Kurz |
|---|---|---|---|
| aus | aus | **FAHREN** | Kamera lenkt, SW1 = Start, Werte aus dem Profil der Kamera (sonst `car_config.h`), weniger Gas in Kurven |
| an | aus | **SERVO-KAL** | SW1/SW2 = Servo ±10 µs |
| aus | an | **LENKTEST** | Kamera lenkt, Motor immer aus |
| an | an | **MESSFAHRT** | Poti 1 = Gas, Poti 2 = Lenkung, SW1 = Start, fährt 3 s (`MESS`), dann aus (bis 18.12. MOTORTEST: geradeaus, ohne Zeitgrenze) |

| LED | an | blinkt | aus |
|---|---|---|---|
| 1 (gelb) | – | langsam: läuft · schnell: Startphase (3 s) | Programm hängt / kein Strom |
| 2 (rot) | Linie erkannt | Kamera sendet, aber keine Linie | keine Nachrichten von der Kamera |
| 3 (blau) | Motor freigegeben | schnell: Countdown | Motor gesperrt / Betriebsart ohne Motor |
| 4 (orange) | fährt | wurde gestoppt (Grund im Log) | bereit |

Farben laut Dylan (04.12.). Bleibt LED2 nach dem Einschalten lange aus (am 04.12. fast 50 s), steckt meist eine langsame oder beschädigte SD-Karte in der Kamera: Ohne Karte ging es deutlich schneller.

**Not-Stopp in der Software** (Motor sofort Neutral, bleibt aus bis zum nächsten SW1). Einen echten Not-Aus-Schalter hat das Auto nicht; der Kippschalter der Stromversorgung ist das harte Aus:
- SW1 oder SW2
- DIP1 aus
- 150 ms keine Kamera-Nachricht
- 300 ms keine Linie (dazu zählt seit 04.12. auch: Die Kamera sieht die Randlinie von außen, das Auto steht also neben der Strecke)
- Betriebsart gewechselt
- Hängt die Hauptschleife, startet der **Watchdog** den K64 nach 0,2 s neu. Danach folgen wieder 3 s Neutral.

## 12. Fehlersuche

| Problem | Ursache / Abhilfe |
|---|---|
| J-Link findet nichts | Board ohne Strom, Kabel verdreht (VTref ≈ 2,8 V + „Communication error … MDM-AP“: Stecker am J-Link umdrehen), falsches Gerät gewählt (`MK64FN1M0XXX12`) |
| Debug startet, aber „No source available“ | Nur angehalten: *Resume* drücken |
| Läuft mit Debugger, ohne aber nicht | `printf` im Code? (hängt ohne Debugger) → durch `log_line()` ersetzen |
| LED1 blinkt dauernd schnell / Log: „Neustart kam vom Watchdog“ | Hauptschleife hängt (z. B. Endlosschleife im eigenen Code) |
| LED2 bleibt aus | TX/RX vertauscht, Masse fehlt, Kamera-Skript läuft nicht, falsche Baudrate |
| Log: viele `Pruefsumme-falsch` | Störungen: Kabel kürzer/verdrillt, weg von Motor- und Akkuleitungen |
| Fahrtregler piept immer weiter, fährt nicht | sieht nicht „Gas 0“ (1000 µs) → im Log muss `ESC 1000` stehen (sonst alte Firmware); Stecker an J8 prüfen (Signal Pin 3, Masse Pin 1) |
| Servo zittert | Versorgung zu schwach (BEC), Masse schlecht, Kabel zu nah am Motor |
| Räder lenken falsch herum | `SERVO_LEFT_US`/`SERVO_RIGHT_US` vertauscht oder `BILD_DREHEN` (Abschnitt 9) |
| Auto fährt neben der Strecke weiter (an der Wand entlang, durch den Flur) | `main.py` von vor dem 04.12. 14 Uhr: Die „Kette“ nahm die Randlinie auch von außen. Neue `main.py` mit `AUSSEN_PRUEFEN = True` nehmen. Test: Auto neben die Strecke stellen → Kamera-LED rot, Terminal `innen/aussen` z. B. `0/12` |
| Auto hält auf der Strecke an, Terminal zeigt viele „aussen“ | Umgebung heller als die Spur (z. B. Papierstrecke auf weißen Fliesen) → `AUSSEN_PRUEFEN = False` |
| Auto biegt an einer Kreuzung ab oder schlingert hindurch (Acht) | `main.py` von vor dem 08.12.: Sie folgte an X-Kreuzungen einer einzelnen Randlinie in den Seitenarm. Neue `main.py` mit Kreuzungsmodus nehmen. Test mit USB vor der Kreuzung: Im IDE-Bild steht ein weißer Rahmen um den geraden Arm gegenüber. Biegt es trotzdem ab: mit `main_aufnahme.py` aufnehmen und die Bilder der Kreuzung ansehen |
| Lenkung schlägt kurz voll aus und gleich zurück („Anfall“), vor allem beim Verlassen der Kreuzung | `main.py` von vor dem 08.12. 13 Uhr: Eine einzelne fremde Kante (z. B. die Teppichecke rechts neben der Kreuzung) wurde als „Kette“ genommen → `nah` sprang auf ca. +1000. In Schleifen fehlten manchmal 1 Bild lang `mitte`/`fern`. Neue `main.py` nehmen |
| Lenkung zuckt oft kurz (einzelne Rucke), an der 90-Grad-Kreuzung extrem (voll rechts, dann voll links) | `main.py` von vor dem 08.12. abends: In Kurven sprang `mitte` um ein Drittel (zwei verschiedene Spurbreiten gemischt), `fern` sprang beim Wiederauftauchen um bis zu 1000, an der Kreuzung galt die ferne Kante des Seitenarms als Randlinie, und hinter der Kreuzung folgte die Kette einer fremden Kante. Neue `main.py` nehmen. Danach: Kd (Poti 2) etwas zurück; als Notpflaster DIP4 an (Glättung) |
| Auto hält jedes Mal mitten auf der Kreuzung an (LED: Linie weg), fährt nach Neustart normal weiter | `main.py` vom 08.12. 13 Uhr: Der Kreuzungsmodus endete zu früh, danach sah die Kamera 0,3 s keine Spur. Neue `main.py` nehmen. Hält es dann noch an: in `main.py` `KREUZUNG_BLIND` erhöhen (12 Bilder ≈ 0,27 s „blind geradeaus“; größer heißt auch: länger ohne Spur, bevor der K64 anhält) |
| Welche `main.py` läuft eigentlich? | Steckt eine SD-Karte, läuft die `main.py` **von der Karte**, nicht die aus dem internen Speicher (08.12.: Auf der Karte lag noch die Datei vom 04.12. 14:25, ohne die Flacker-Abhilfe von 14:30). Nach jedem Update die Datei auf der Karte mit der vom Laptop vergleichen (Größe/Datum) |
| Lenkung zappelt, wenn man das Auto hochhebt | Firmware von vor dem 04.12.: Lenkte in FAHREN auch im Stand. Neue `car_logic.c` flashen |
| Build-Fehler „multiple definition of UART4_RX_TX_IRQHandler“ | Die HE-ARC-Datei `Interfaces/iUart.c` wurde mitkopiert → löschen (unsere `Car/cam_uart.c` ersetzt sie) |
| Build-Fehler „multiple definition of main“ | erzeugte `source/nxpcup_k64.c` noch da → löschen |

## 13. Aufbau der Firmware

| Datei | Aufgabe | am PC testbar |
|---|---|---|
| `car_main.c` | Start, 100-Hz-Schleife, Kamera-Nachrichten → Regler, Log | – |
| `Car/car_config.h` | **alle Einstellwerte** | – |
| `Car/car_logic.c` | Betriebsarten, Start/Stopp, Rampe, LEDs, Umrechnungen | ja |
| `Car/controller.c` | die zwei Lenkregler: PD mit gefiltertem D-Anteil, Pure Pursuit mit Vorausrechnen (3.1) | ja |
| `Car/camproto.c` | Protokoll Kamera ↔ K64 (Zeilen lesen/bauen, Prüfsumme) | ja |
| `Car/car_fmt.c` | Text ohne `printf` | ja |
| `Car/car_pwm.c` | FTM2: Servo (J7) und Fahrtregler (J8), 50 Hz | – |
| `Car/cam_uart.c` | UART4 (J12) mit Interrupt und Ringpuffern | – |
| `Car/car_io.c` | DIP, Taster, Potis, LEDs, Akkuspannung | – |
| `Car/car_time.c` | 1-ms-Takt (SysTick), Watchdog | – |
| `RTT/` | SEGGER RTT (Log über J-Link) | – |
| `Interfaces/`, `Modules/`, `Utils/` | HE-ARC-Treiber (Takt, Pins, ADC, DIP, LEDs), unverändert bis auf `def.h` | – |

**Geprüft am 22.12. (3.2):** alles übersetzt ohne Warnungen in unseren Dateien und linkt (24 KB Flash, 4 KB RAM); 511 PC-Tests bestanden; mit der alten Gas-Rampe fährt die Simulation in allen 12 Läufen genauso wie mit 3.1. Neu: mehr Gas (bis 250), Lenkmitte verschieben (`LV`), schnellere Gas-Rampe, 1 s Startsperre nach einem Stopp.

**Geprüft am 22.12. (3.1):** alles übersetzt ohne Warnungen und linkt (24 KB Flash, 4 KB RAM); 442 PC-Tests bestanden; mit dem PD-Regler fährt die Simulation genauso wie mit 3.0 (alle 12 Läufe gleich).

**Geprüft am 29.11.:**
- Alles übersetzt ohne Warnungen für Cortex-M4 (clang, strenge Warnungen) und linkt (14 KB Flash, 3,5 KB RAM).
- 152 PC-Tests für Logik, Protokoll, Regler und Ablauf (`car_app.c`, auch Start-/Ziellinie) bestanden.
- In der Simulation (`PC/Simulation/`) fährt dieselbe Logik mit dem echten Kamera-Code die Beispielstrecke aus dem Regelwerk, Oval und Kurs ohne Spurverlust (Kp 2,0).
- Neu im Log: `Start-/Ziellinie Nr. n (seit der letzten x s)`, sobald die Kamera die Linie meldet (Flag-Bit 2). Das ist die Rundenzeit.
- Kreuztest mit 5000 Nachrichten: Python-Code der Kamera ↔ C-Parser gleich.
- Regelkreis-Simulation siehe Abschnitt 10.
- **Auf echter Hardware (02.12.):** Die Firmware läuft auf dem Board. Die UART zur Kamera ist fehlerfrei (30 Nachrichten/s, 0 Fehler, 0 Lücken). Im LENKTEST folgt der Servo dem Testsignal von `uart_test.py`. Noch offen: DIP-Schalter prüfen.
- **Fahrtregler (03.12.):** Der PULSAR B-30 ist ein Flugregler. Mit 1500 µs piepte er nur und wurde nicht scharf. Die Firmware sendet jetzt 1000 µs als „aus“. **Motortest bestanden (04.12.):** Der Regler wird scharf, die Räder drehen ab `ESC 1060` (in der Luft). Die UART zur Kamera bleibt auch bei laufendem Motor fehlerfrei.
- **Servo kalibriert (03.12.):** 1355 / 1740 (links) / 980 (rechts), größere Pulse lenken nach links. Der Schwenk-Test läuft ohne Brummen. Noch offen: Richtung von hinten bestätigen (das Video war von vorne gefilmt), Lenkspiel verringern (die Mitte nach links/rechts unterscheidet sich um ca. 3–4°).

## 14. Nächste Schritte

- Kamera-Kalibrierung → Versatz in mm statt Pixeln, `X_MITTE` genau bestimmen.
- Meilenstein „8“: Seit 08.12. fährt die Kamera an Kreuzungen selbst geradeaus (Kreuzungsmodus, sucht den geraden Arm gegenüber). Noch auf der Strecke testen; das Kreuzungs-Bit könnte der K64 später zum Langsamerfahren nutzen.
- In Kurven langsamer fahren (Gas abhängig vom Lenkwinkel), Bremsen über den Fahrtregler.
- Ultraschall für den Würfel (Stopp vor dem Hindernis).
- Fahrtenschreiber: Kamera speichert Bilder + K64-Status → Auswertung am PC.
