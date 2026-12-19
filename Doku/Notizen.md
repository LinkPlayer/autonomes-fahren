# Notizen (Gedächtnis für Claude und Team)

> Claude liest diese Datei zu Beginn jeder Sitzung und hält sie aktuell. Neu angefangen am 18.12.2026 mit 3.0.
> Alles davor (1.0, 2.0, Entwurf 2.1, die alten `PROJEKT_NOTIZEN.md`) steht im Release **`archiv-2026-12-18`**.

## 1. Rahmen

- **Wettbewerb:** NXP Cup EMEA, Rennen 2027. **Anmeldung bis 31.01.2027.** Regeln kurz: [`Regelwerk.md`](Regelwerk.md).
- **Team:** Dylan (Lenkung, Simulation, Kamera-Programm), mit viel Hilfe von Claude.
- **Auto „Otto“:** Teile und gemessene Werte: [`Hardware.md`](Hardware.md).
- **Repo:** https://github.com/LinkPlayer/autonomes-fahren (öffentlich). Klon bei Dylan: `C:\Users\dylan\Auto\autonomes-fahren`, Aufnahmen daneben in `C:\Users\dylan\Auto\Fahrten`.

## 2. So arbeiten wir

- **Branches:** `main` ist der geprüfte Stand und ändert sich nur über einen Pull Request, den Dylan merged. Gearbeitet wird auf **`v3.0`**. Wer parallel an etwas anderem arbeitet, nimmt einen eigenen Branch.
- **Versionen (SemVer):** 3.0 vor dem ersten Fahren `v3.0.0-alpha.N`, nach den ersten erfolgreichen Fahrten `v3.0.0-beta.N`, dann `v3.0.0`. Danach Fehlerbehebung = PATCH, neue Funktion = MINOR. Jede Version für `main` bekommt einen Eintrag in `versionen.json` (neueste unten); nach Dylans Merge legt die GitHub-Action Tag und Release an.
- Claude kann aus der Sitzung keine Releases oder Tags anlegen und keine Branches auf GitHub löschen (HTTP 403). Das macht Dylan.
- **Testen am Auto:** Beim Flashen den Regler-Stecker (J8) ab. Motortests nur mit Rädern in der Luft. Den Motor startet nur Dylan (DIP1, SW1). Claude flasht nichts ohne Dylans Zustimmung.
- **Fremder Code:** Das Kalibrierwerkzeug „Rapid3r“ und das Sobel-Modul (`sobel.mpy` samt Quelltext) gehören anderen Teams und kommen nicht ins Repo. Das Sobel-Modul dürfen wir benutzen (ausdrücklich geteilt, 18.12.); Dylan oder ein Kollege baut `sobel.mpy` nach der Anleitung des Teams.

## 3. Entscheidungen für 3.0 (18.12.2026)

- **Neuanfang nach Dylans Weg:** Bild → Sobel → ca. 30 Kanten → je Kante ein Mittelpunkt (255 mm senkrecht zur Linie nach innen) → ein Kreisbogen durch die Mittelpunkte → Zielpunkte → `$L` an den K64. Kein Spurmodell mit Kalman-Filter mehr, keine Mischung mit 1.0. Ablauf im Einzelnen: [`../Kamera/LIESMICH.md`](../Kamera/LIESMICH.md).
- **Aufgabenteilung bleibt:** Die Kamera wertet nur das Bild aus. Der K64 regelt die Lenkung (PD), gibt Gas, macht Not-Stopp und Log. Protokoll `$L`/`$S` und K64-Firmware bleiben unverändert.
- **Gedächtnis in jedem Bild:** Kanten werden in Fenstern um den gemerkten Bogen gesucht. Hinter dem letzten sicheren Punkt geht es gerade weiter.
- **Bewegung des Autos ist nötig** (Dylans Einwand, richtig): Der gemerkte Bogen wird jedes Bild um Weg (angenommenes Tempo) und Drehung (Lenkwinkel aus dem `$S`-Status) zurückgeschoben. Sonst fährt das Auto einen Kreis.
- **Not-Halt:** ca. 40–50 cm ohne passende Kanten → „ungültig“, der K64 hält nach 300 ms. Jedes „ungültig“ hat einen Grund, den man sieht (Terminal, IDE, `bilder.csv`).
- **Kanten müssen zu den Regeln passen:** gleiche Spurbreite, Kurven nicht enger als erlaubt, eine Randlinie knickt nicht.
- **Kreuzungen:** Ein scharfer Knick in einer Randlinie ist das Ende der Linie. Es gibt 45° und 90° (Regelwerk), also auf jeden scharfen Knick achten. Der Bogen endet am Knick, danach geht es gerade weiter in Richtung der Tangente am Knick. Die Ecken auf der anderen Seite sind die Gegenprobe.
- **Wichtigster Testfall (Dylan):** **aus einer Kurve in die Kreuzung** (Acht und viele andere Strecken). Gerade auf eine Kreuzung zu ist der leichtere Fall.
- **Start-/Ziellinie:** Ihre Striche liegen quer in der Spurmitte und dürfen nicht als Randlinie zählen (zu breit, Mittelpunkt weit neben den anderen, mit Gedächtnis außerhalb der Fenster). Später gezielt erkennen (fürs Ziel und den Würfel).
- **Einblick von Anfang an:** Zeichnung und Statuszeile in der IDE, Grund für „ungültig“, Betrachter am PC. Dylan will schnell eingreifen können, wenn das Auto von der Strecke fährt.
- **Simulation bleibt** und soll mit echten Messwerten immer näher ans echte Auto kommen.
- **K64-Werte kommen von der Kamera (19.12., Idee Dylan):** In der Kamera-Datei stehen Kp, Kd, Glättung, Gas und die Belegung der Potis. Die Kamera schickt sie, sobald der erste `$S` da ist (neue Nachricht `$P`). Der K64 prüft jeden Wert gegen Grenzen aus `car_config.h`, übernimmt ihn nur im Stand (nie im Countdown oder während der Fahrt) und bestätigt ihn; die Kamera zeigt das in der IDE. Startet der K64 neu, schickt die Kamera erneut. Gas-Maximum, Servo-Grenzen und Not-Stopp-Zeiten kann die Kamera nicht ändern. Ohne Kamera-Werte (z. B. 1.0) gilt `car_config.h`. Kamera-Teil nur in 3.0.
- **DIP-Schalter und Potis (19.12.):** Was Poti 1 und 2 verstellen, steht in den Kamera-Werten (Mitte = Wert aus der Datei). DIP4 = Potis an/aus (in SERVO-KAL weiter Schwenk-Test); die Glättung wird ein Kamera-Wert. FAHREN und SERVO-KAL bleiben. LENKTEST bleibt vorerst (Schieben mit Aufnahme als erster 3.0-Test), später vielleicht RENNEN (eine Runde, vor dem Würfel halten). MOTORTEST wird MESSFAHRT: Poti 1 = Gas, Poti 2 = Lenkung, fährt eine feste Zeit, dann Gas weg (Tempo je Gaswert, Kurvenradius je Lenkwert für die Simulation). Testprofile: mehrere Wertesätze in der Kamera-Datei, oben steht, welcher gilt; der Name kommt in jede Aufnahme (Dylan: eine andere Gruppe stellt Testfahrten über ihre DIP-Schalter ein, sie hat aber mehr davon).
- **Reihenfolge 3.0 (Vorschlag Claude 19.12., Dylan bestätigt noch):** (1) Messskript für die Kamera (Tempo des Kantenbilds: unser Nachbau, bisherige Kantensuche, `sobel.mpy` sobald gebaut) und K64-Firmware mit `$P`, Potis, DIP4, MESSFAHRT samt Werkzeug zum Senden der Werte, am PC getestet, dann einmal flashen; (2) Kamera 3.0 am PC mit Prüfstand und Betrachter: Kantenbild (umschaltbar), Kanten (Zahl einstellbar), Mittelpunkte und Bogen, Gedächtnis mit Bewegung, Not-Halt, Kreuzungen; (3) Kamera-`main.py` auf der Kamera: erst in der IDE ohne Auto, dann in LENKTEST schieben; (4) FAHREN langsam, dann schneller. Läuft das: `v3.0.0-alpha.1`.
- **Bildrate:** Ziel sind die vollen ca. 47 Bilder pro Sekunde, die die Kamera liefert (Dylan 19.12.: mehr geht nicht und reicht; der Dozent meinte mit 30–50 wohl dasselbe). Dafür muss die Auswertung unter ca. 20 ms bleiben. Untergrenze 30 (Auswertung bis ca. 33 ms).
- **Kantenbild:** Das Sobel-Modul des anderen Teams (`sobel.mpy`) ist Standard, Zeile für Zeile aufgerufen (Dylan 19.12.: Es wurde uns extra dafür gegeben, wir müssen uns nicht zurückhalten). Unser Viper-Nachbau bleibt nur als automatischer Ersatz, falls die Datei auf einer Kamera fehlt (gleiches Ergebnis, langsamer).
- **Kantenzahl** ist einstellbar (Start ca. 30, also ca. 15 Suchzeilen mit je zwei Kanten). Mehr nur, wenn der Prüfstand zeigt, dass es zuverlässiger wird, und die Bildrate reicht (Dylan 19.12.).
- **Sobel nicht einfach übernehmen** (Dylan 19.12.), sondern vergleichen: (a) Tempo auf der Kamera: `sobel.mpy` gegen unseren Nachbau, der Bit für Bit dasselbe rechnet; (b) Ergebnis auf dem Prüfstand: Sobel-Kantenbild gegen unsere bisherige Kantensuche (Helligkeitssprünge entlang einer Linie im Graubild wie 1.0/2.0). Entschieden wird nach den Zahlen.
- **`sobel.mpy` bauen wir selbst** (das andere Team wollen wir nicht noch mehr fragen): Dylan oder ein Teamkollege per WSL (Schritte im Verlauf 19.12. (2)) oder Claude, wenn Paket-Installationen für Claudes Code erlaubt sind (dann wohl erst in einem neuen Chat).
- **Repo neu geordnet** (Branch `v3.0`): `Kamera/`, `K64/`, `PC/` (Simulation, Prüfstand, Betrachter, Kalibrierung), `Doku/`, `CAD/`. Auf GitHub gibt es nur noch `main` und `v3.0`.

## 4. Was wir aus 1.0 und 2.0 wissen

- **1.0** (Zeilen-Scanner, bis 18.12. gefahren): fährt die Strecken (ZDD `auto_009`: 107 s), aber unruhig (viele Sprünge und Lenkrucke). 81–86 % seiner Rechenzeit stecken in der Auswertung in Python.
- **2.0** (Spurmodell, Kalman-Filter): nachgerechnet viel ruhiger, aber auf der Kamera zu langsam; ist nie selbst gefahren. Letzter Stand `v2.0.0-alpha.12`.
- **30 statt 60 Kanten** gaben bei 2.0 praktisch dasselbe Ergebnis (für 3.0 messen wir neu).
- **Kantenbild auf der Kamera** (Dylan 19.12., `kanten_tempo.py`, 3 Läufe aus 3 Blickrichtungen, Median, ms pro Bild für 15 / 30 / 60 Suchzeilen): `sobel.mpy` Zeile für Zeile 0,33 / 0,59 / 1,11; `sobel.mpy` als Band am Stück 2,34 / 2,27 / 2,35; unser Viper-Nachbau 1,35 / 2,65 / 5,22 (4,1- bis 4,7-mal langsamer als C); Python 48 (nur 15 Zeilen, 36-mal langsamer als Viper); 1.0-Kantensuche 0,21 / 0,47 / 0,90, findet aber nur die nächste Kante je Seite (ca. 1,7 Kanten pro Zeile statt ca. 6,5 bei Sobel). Alle Sobel-Wege Bit für Bit gleich. Bild holen allein: 21,4 ms (ca. 47 Bilder/s). Die Zeiten hängen nicht von der Blickrichtung ab, nur die Zahl der Kanten (15 Zeilen: 95–113). (Claude Science, Lauf `run_2zmj1d64qr3k9xgmacj19xxhmj`)
- **Bildrate 1.0** (aus den Aufnahmen, mit Aufnahme an): 08.12. 39–45 Bilder/s, 17.12. (`auto_009`) 41,5, 18.12. 43–45. Die Auswertung brauchte im Median 12–16 ms pro Bild. Weil die Kamera das nächste Bild schon aufnimmt, während gerechnet wird, kam 1.0 trotzdem fast auf die vollen ca. 47 Bilder/s. (Korrektur 19.12.: Vorher stand hier, der Rest von ca. 8–9 ms sei Kamera und Aufnahme und für 30 Bilder/s blieben nur ca. 24 ms. Nach Dylans Messung ist das meiste davon Warten auf das nächste Bild.) (Claude Science, Lauf `run_nzzeamq05bgk7kfg961gmrq0vs`)
- **Offizielle Strecke** (weiße Puzzle-Matten, Aufnahmen vom 18.12.: `auto_012`, `auto_1812_001` … `_008`; Claude nannte sie vorher „Mattenstrecke“ und hielt sie für eine Übungsstrecke): Die dunklen „Inseln“ in den Bildern sind die Innenseiten der engen Schleifen (Innenradius ca. 20 cm), die Spitze des Tropfens liegt an der Kreuzung (Foto Dylan 19.12.). 2.0 hängte sich dort mit fester Spurbreite an falsche Kanten. In der Skizze vom 18.12. ging der Bogen durch die Mittelpunkte richtig an der Insel vorbei.
- **Not-Stopps auf der offiziellen Strecke (18.12.):** Das Auto kam in den engen Schleifen nicht herum (lange voll links eingeschlagen), die Erkennung war nicht schuld. Mehr Einschlag geht nicht. Weil das die Wettbewerbsstrecke ist, müssen wir das lösen: mit der MESSFAHRT messen, welchen Radius das Auto bei welchem Tempo schafft, notfalls in engen Kurven langsamer.
- **Kamera:** MicroPython am PC ist ca. 10-mal (ohne IDE-Bild) bis 20-mal (mit) schneller als auf der Kamera. Das Zeichnen für die IDE kostet ca. 14–16 ms, aber nur mit USB.
- **Regler:** Am 08.12. war Kp ≈ 1,3 am ruhigsten (Poti 1).
- **Aus Aufnahmen messbar:** Tempo aus der Bewegung des Bodens, Drehung aus der Drehung des Bildes, Verzögerung (der `$S`-Status kommt ca. 90 ms verspätet an). Nicht drin: direktes Tempo (kein Hall-Sensor), Streckenplan.

## 5. Offene Punkte

- [x] Die alten Branches `projektstruktur-und-stand`, `simulation`, `v2.0` sind auf GitHub gelöscht (18.12. abends; alle steckten komplett in `main`).
- [x] Aufbau angesehen und nach `main` gemergt (Dylan, PR #20, 18.12. abends).
- [x] Zusammenfassung vom 19.12. gelesen (Dylan), Rückfragen beantwortet (Verlauf 19.12. (2)).
- [ ] **Dylan:** Reihenfolge 3.0 bestätigen (Abschnitt 3), dann geht es los.
- [x] `sobel.mpy` selbst gebaut (Claude, 19.12., `PC/Pruefstand/sobel_bauen.sh`) und geprüft (Verlauf 19.12. (3)). Die Datei ging an Dylan, nicht ins Repo.
- [x] `kanten_tempo.py` auf der Kamera gelaufen (Dylan, 19.12., 3 Blickrichtungen), Ergebnis in Abschnitt 4.
- [ ] **Dylan (wohl 20.12.):** offizielle Teile nachmessen; Geraden hat er keine, also ohne die (Länge der Geraden, Radien der Kurve innen/außen an der Linie, Kreuzungsteil, Linienbreite, Spurbreite zwischen den Linien). Damit baut die Simulation die Strecken genau nach.
- [ ] Vergleich Kantenbild (Abschnitt 3): Tempo auf der Kamera gemessen (19.12.). Offen: Ergebnis auf dem Prüfstand gegen die bisherige Kantensuche (kommt mit `kanten.py`) und die Zeilenzahl (entscheidet sich an den Kosten pro Kante nach dem Kantenbild).
- [ ] 3.0 bauen nach der Reihenfolge in Abschnitt 3: Kantenbild, Kantensuche, Mittelpunkte und Bogen, Gedächtnis mit Bewegung, Not-Halt mit Grund, Kreuzungen (Knick, aus der Kurve), Zeichnung und Statuszeile.
- [ ] Prüfstand und Betrachter für 3.0, Vergleich mit 1.0 und `v2.0.0-alpha.12`.
- [ ] Simulation an 3.0 anschließen; danach den `kreuztest` der K64-Tests auf 3.0 umstellen und den Kamera-Teil der K64-Anleitung (Abschnitt 9) neu schreiben.
- [ ] Aus den Aufnahmen für die Simulation messen: Tempo je Gaswert, Drehrate je Servowert, Verzögerungen.
- [ ] Messfahrten (Strecke ist jetzt da, s. Verlauf 19.12.): gerade mit festem Gaswert stoppen; Kreis mit festem Servowert.
- [ ] Aufnahmen auf der Strecke zu Hause, vor allem aus der Kurve in die Kreuzung (1.0 in LENKTEST schieben, Aufnahme an).
- [ ] Strecke zu Hause in der Simulation nachbauen (Foto von Dylan 19.12.; privates Foto, nicht im Repo).
- [ ] Kamerahöhe auf ca. ½ cm bestimmen (`PC/Kalibrierung/LIESMICH.md`).
- [ ] Lenkeinschlag links bei 1740 µs nachmessen; Lenkspiel finden und verringern.
- [ ] Gyro U27 nutzen (vorher Pins im Schaltplan nachsehen, Dylan).
- [ ] Ziellinie erkennen, danach langsamer werden und vor dem Würfel halten (ToF).
- [x] Geklärt (Foto 19.12.): Die „Mattenstrecke“ vom 18.12. ist die offizielle Strecke. 3.0 muss die engen Schleifen können.
- [ ] Beim nächsten Firmware-Umbau: Kommentare in `car_app.h` und `car_main.c` nennen noch `Simulation/` statt `PC/Simulation/`. Nur zusammen mit einer neuen Windows-DLL ändern (die DLL prüft die Quellen).

## 6. Verlauf

- **19.12.2026 (5): Entscheidungen vor dem Bau.** Dylan: Sobel-Modul des Teams benutzen; Ziel ca. 47 Bilder/s (mehr liefert die Kamera nicht). Frage von Dylan: Gibt es noch etwas zu klären, bevor der Bau von 3.0 losgeht?
- **19.12.2026 (4): Kantenbild auf der Kamera gemessen.** Dylan hat `kanten_tempo.py` dreimal laufen lassen (3 Blickrichtungen). Ergebnis und Folgerungen in Abschnitt 3 und 4: `sobel.mpy` Zeile für Zeile ist am schnellsten (C ca. 4,5-mal schneller als unser Viper), das Kantenbild ist mit beiden billig (bei 30 Zeilen 3 % bzw. 13 % von 20 ms). Teuer wird erst, was pro Kante danach kommt; daran entscheidet sich die Zeilenzahl. Dylan misst die Kurven- und Kreuzungsteile wohl am 20.12. aus (Geraden hat er nicht).
- **19.12.2026 (3): `sobel.mpy` selbst gebaut, Kantenbild 3.0 und Messskript.**
  - Dylan hat für Claudes Code den Netzwerkzugriff erlaubt (Paket-Installationen gehen jetzt). Dylan: Die Puzzle-Teile sind offizielle Wettbewerbsteile, die Maße stimmen.
  - `sobel.mpy` aus dem Quelltext des Teams gebaut: `arm-none-eabi-gcc` 13.2 (Ubuntu), MicroPython v1.28.0 (mpy 6.3), `ARCH=armv7emsp` wie beim Team (SHA-256 `04a3040b…e287`, 1763 Byte). Vorher den Quelltext gelesen: nur die Sobel-Rechnung, Histogramm, Schwelle und Bit-Packen, mit Prüfung der Puffergrößen. Mit `PC/Pruefstand/sobel_bauen.sh` kommt dieselbe Datei heraus.
  - Neu in `Kamera/`: `kantenbild.py` (Sobel in den Suchzeilen: `sobel.mpy` Zeile für Zeile oder am Stück, unser Viper-Nachbau, numpy am PC, Python; Probe beim Start), `viper.py` (Viper mit Ersatz und Startmeldung), `einstellungen.py` (Viper-Schalter, Sobel-Schwelle 200 und -Weg). Messskript `werkzeuge/kanten_tempo.py`.
  - `PC/Pruefstand/test_kantenbild.py` BESTANDEN: Python und numpy gegen eine einfache 3×3-Rechnung (künstliche und 4 echte Bilder); MicroPython 1.28 und 1.26.1 am PC (Viper, Python, `sobel.mpy` x64); MicroPython 1.28 im nachgebildeten Cortex-M7 (qemu `mps2-an500`) mit der ARM-`sobel.mpy` und Viper in 32 Bit; `mpy-cross -march=armv7emsp`. Das Messskript läuft im nachgebildeten Cortex-M7 fehlerfrei durch (Zeiten dort sagen nichts).
  - Aufgefallen: Die x64-Fassung von `sobel.mpy` mit `-O2` stürzt am PC beim Laden ab, mit `-Os` geht sie. Die ARM-Fassung (`-O2`, wie beim Team) läuft im nachgebildeten Cortex-M7.
  - 1.0 hat übrigens 97 Zeilen abgesucht (jede 2. Zeile von 230 bis 36). Die Suche selbst (Viper) war billig (6–10 % der Rechenzeit), teuer war die Weiterverarbeitung in Python.
- **19.12.2026 (2): Rückfragen von Dylan, Foto der Strecke.**
  - Kantenzahl: Die 30 waren nur ein Vorschlag. Einstellbar machen und auf dem Prüfstand testen; mehr, wenn es zuverlässiger wird und die Bildrate reicht.
  - Sobel: nicht einfach übernehmen, weil ein anderes Team es empfiehlt. Vergleich wie in Abschnitt 3.
  - `sobel.mpy` selbst bauen, z. B. unter Windows mit WSL (Ubuntu): `sudo apt install gcc-arm-none-eabi build-essential git python3 python3-pyelftools`; `git clone --depth 1 --branch v1.28.0 https://github.com/micropython/micropython.git ~/micropython`; `make -C ~/micropython/mpy-cross`; im Ordner mit den Dateien des Teams `make MPY_DIR=~/micropython ARCH=armv7emsp`. In Claudes Sitzung fehlen `arm-none-eabi-gcc` und `pyelftools`, Installieren ist dort gesperrt.
  - „Mattenstrecke“ war Claudes eigener Name für die Strecke vom 18.12. Dylans Foto (Teilstück der Acht, zu Hause aufgebaut) zeigt: Das ist die offizielle Strecke aus weißen Puzzle-Matten. Die „Tropfen“ sind die Innenseiten der engen Schleifen.
  - Bildrate: Der Dozent empfiehlt mindestens 30–50 Bilder/s, Ziel mindestens 30. 1.0 lief mit 39–45 (Abschnitt 4).
  - In den Notizen stand kurz eine andere Reihenfolge als in Claudes Zusammenfassung (K64-Firmware zuletzt statt zuerst). Angeglichen an die Zusammenfassung, als Vorschlag.
- **19.12.2026: Offizielle Strecke zu Hause, Idee „Werte von der Kamera“.** Dylan hat einen offiziellen Streckenabschnitt zu Hause: eine unvollständige Acht (4 von 12 Kurventeilen fehlen), genug zum Testen. Idee Dylan: Die Kamera schickt dem K64 nach dem Verbindungsaufbau Einstellwerte (Kp, Kd usw.), damit man seltener flashen muss. Außerdem die DIP-Betriebsarten und Potis neu überlegen (LENKTEST und einfacher Gastest später kaum noch nötig). Vorschlag Claude: ja, mit Regeln: Grenzen und Not-Stopp bleiben in der Firmware, Übernahme nur im Stand, der K64 bestätigt, ohne Kamera-Werte gilt `car_config.h`. Dylan (13:26): klingt gut; eine andere Gruppe stellt Testfahrten über ihre DIP-Schalter ein (sie hat mehr davon). Beschlossen wie in Abschnitt 3; die Reihenfolge ist noch ein Vorschlag. Claude hat alles für Dylan noch einmal zusammengefasst.
- **18.12.2026 abends: Neuanfang als 3.0.** Ein anderes Team hat uns sein Sobel-Modul gegeben. Dylan hat seinen Weg beschrieben (Kanten → Mittelpunkte → Bogen), wir haben ihn an vier Bildern skizziert und die Punkte in Abschnitt 3 besprochen. Das alte Repo ist mit dem Release `archiv-2026-12-18` abgeschlossen (enthält auch den nie gefahrenen Entwurf 2.1). Auf dem Branch `v3.0` neue Ordnerstruktur und diese neuen, kurzen Notizen, noch ohne neuen Code. Verschoben, sonst unverändert: Simulation nach `PC/Simulation/` (nur Pfade angepasst; ohne Kamera-Programm meldet sie das klar), Kalibrierung nach `PC/Kalibrierung/`, Kamera-Werkzeuge nach `Kamera/werkzeuge/`, Teststrecke nach `Doku/Teststrecke/`. Geprüft: K64-Tests 194 ok, Kreuztest mit 1.0 aus dem Archiv gleich, Selbsttest der Simulation mit 1.0 aus dem Archiv ok (ohne Fenster).
