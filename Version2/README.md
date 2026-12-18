# Version 2.0 – Spurmodell statt Einzelbild

Branch `v2.0`. Version 1.0 bleibt unverändert (`Kamera/OpenMV/main.py`, Firmware in `K64/`, Branches `simulation` und `main`). 2.0 entsteht hier daneben und ersetzt 1.0 erst, wenn es auf dem Auto besser fährt.

**Stand 15.12.:** Mit der gemessenen Kamera (39 cm hoch, 15 cm vor der Hinterachse) in der Simulation und auf deinen Aufnahmen deutlich ruhiger und genauer als 1.0. **Auf der Kamera ist 2.0 noch nie gelaufen.** Der erste Schritt dort ist der Schattenbetrieb: 1.0 lenkt wie bisher, 2.0 rechnet nur mit und malt sein Modell ins Bild der IDE (siehe „Was du ohne Strecke tun kannst“).

## Warum

1.0 wertet jedes Bild für sich aus, in Pixeln, mit harten Entscheidungen (welche Zeile zählt, welches Fenster, kopieren oder messen). Kippt eine Entscheidung von einem Bild zum nächsten, springt der Wert, und der D-Anteil verstärkt den Sprung. Jeder neue Fehlerfall brauchte eine neue Regel. 2.0 rechnet stattdessen mit wenigen physikalischen Größen:

- Die Spur liegt fest auf dem Boden, 51 cm zwischen den Innenkanten, mit Geraden und Kurven (R 47,5 cm).
- Nur das Auto bewegt sich, und wie (Strecke, Drehung), wissen wir ungefähr.
- Was die Kamera jetzt „fern“ sieht, muss sie später „mitte“ und „nah“ wiedersehen (deine Formel). Passt eine Messung nicht dazu, ist sie wahrscheinlich falsch.

## So funktioniert 2.0

Das **Spurmodell** (`kamera/spurmodell.py`) weiß in jedem Moment:

| Größe | Bedeutung |
|---|---|
| `d` | seitliche Lage der Hinterachse zur Spurmitte (mm, + = Auto rechts der Mitte) |
| `th` | Richtung der Spur gegen die Längsachse des Autos (Grad) |
| Krümmung an Stützstellen alle 25 cm | wie stark die Spur dort biegt (Radius = 1 / Krümmung) |
| Tempo-Faktor | wie weit das angenommene Tempo daneben liegt (1,0 = stimmt), seit 14.12. |
| Unsicherheit (Kovarianz) | wie genau es das alles weiß |

Die Stützstellen liegen **fest am Boden**, wie Markierungen auf der Strecke. Pro Bild (Kalman-Filter):

1. **Vorhersage:** Das Auto ist ein Stück gefahren und hat sich gedreht. Die Spur bleibt liegen; im Auto gesehen rutscht sie nach hinten. Was eben „fern“ war, ist jetzt „mitte“. Der Weg ist angenommenes Tempo × Zeit × Tempo-Faktor. Die Unsicherheit wächst etwas (Tempo nur geschätzt, Lenkung mit Spiel), am fernen Ende kommt unbekannte Spur dazu.
2. **Kanten suchen:** Das Modell rechnet vor, wo die Randlinien in jeder Bildzeile liegen müssen. Gesucht wird nur in einem Fenster darum (`kamera/kantensuche.py`). Wie breit das Fenster ist, hängt davon ab, wie sicher sich das Modell ist. So sieht die Kamera an einer Kreuzung die eigene Spur statt der kreuzenden. Beim Start und wenn das Modell unsicher ist, nimmt sie die Kanten des Scanners von 1.0.

   Auf der Kamera läuft die Suche in den Fenstern als Viper-Funktion. Beim ersten Bild rechnet sie einmal zusätzlich in Python; gibt es einen Unterschied, bleibt sie bei Python.
3. **Vergleichen:** Jede Kante soll 255 mm links oder rechts der Spurmitte liegen. Die Abweichung von der Vorhersage heißt Innovation. Eine Kante zählt nicht, wenn
   - sie weiter weg liegt, als Modell und Messung zusammen erklären können (3 Sigma),
   - ihre Linie quer zur Spur läuft (Rand einer Kreuzung, Seitenarm),
   - oder sie hinter einer Lücke, einem Sprung oder einem Knick liegt und nicht genau zur Vorhersage passt (andere Seite des Ovals, Spur nach einer Kreuzung).

   Hinter der fernsten Kante, die im letzten Bild gepasst hat, ist die Vorhersage nur hochgerechnet. Dort gibt die Prüfung (und das Suchfenster) mehr Spielraum, so viel wie eine unerwartete Kurve R 47,5 cm seitlich ausmacht. Sonst hielt das Modell an einer falschen Hochrechnung fest und warf die echten Kanten weg (seit 14.12.).
4. **Verbessern:** Die übrigen Kanten verschieben das Modell (iteriertes Kalman-Update). Dabei passt auch der Tempo-Faktor sich an: Rutschen die Kanten schneller durchs Bild als vorhergesagt, fährt das Auto schneller als angenommen.

   Vorwissen dabei:
   - Die Spur ist eher gerade.
   - Die Krümmung ändert sich glatt (kein Hin und Her).
   - Kein Radius unter 28 cm (engste Kurve R 47,5 cm, die „Welle“ aus dem Regelwerk hat R 32 cm).
5. **Ausgabe:** Punkte auf der Spurmitte im Abstand **26 / 39 / 60 cm** von der Hinterachse, als `nah`/`mitte`/`fern` in Promille wie bei 1.0. Der K64 merkt keinen Unterschied.

**Warum 26/39/60 cm und nicht 30/48/95 cm wie bei 1.0:** Der K64 rechnet `e = 0,5 nah + 0,35 mitte + 0,15 fern` und lenkt mit Kp · e. Mit diesen Abständen lenkt er wie ein „Pure Pursuit“-Regler und fährt Kurven ohne bleibenden Fehler, solange Kp ≈ 1,3 ist. Mit 30/48/95 cm lenkte er in Kurven zu stark und schnitt sie im Mittel 11 cm nach innen; die Werte in `v2.py` erklären die Rechnung. Wird Kp auf dem Auto deutlich anders, passen die Abstände nicht mehr genau.

Aus 1.0 bleibt alles andere:
- Zeilen-Scanner
- Kreuzungs- und Ziellinien-Flag
- Prüfung „neben der Strecke“
- Not-Stopps, Potis, Glättung, Aufnahme, Simulation

## Kamera-Geometrie (gemessen 15.12.)

Gemessen (15.12.): vorderer Mittelpunkt der Linse ca. **39 cm über dem Boden** und ca. **15 cm vor der Hinterachse**. Vorher war beides nur angenommen (36 cm und 9,5 cm). Neigung, Linse und Rollwinkel kommen aus den Aufnahmen. Dort waren sie bisher nur bis auf die Höhe bestimmt, jetzt sind sie festgelegt: Neigung 42,8°, Roll −0,2° (`geometrie/kamera_auto.json`, daraus die Tabelle `kamera/geometrie_tabelle.py`).

Damit liegen die Zeilen von 1.0 weiter vorn als gedacht: nah/mitte/fern **42/62/111 cm** vor der Hinterachse statt 30/48/95 cm. Simulation und Prüfstand rechnen seit 15.12. mit dieser Kamera, alle Zahlen unten auch.

## Ergebnisse (15.12., gemessene Kamera)

**Geschlossener Kreis in der Simulation** (2.0 lenkt, K64-Firmware unverändert, Oval/Kurs/Acht/Beispiel je mit Gas 0,25/0,35/0,45, Kp 2,0 wie in der Firmware). Die Bewegung kommt so ins Modell, wie es auf dem Auto heute schon geht: Servo-Wert aus dem `$S`-Status (10×/s, 0,1 s alt) und ein angenommenes Tempo.

| | 1.0 | 2.0 |
|---|---|---|
| Spur verlassen (12 Fälle) | 5-mal (Acht, Gas 0,25 und 0,35) | **0** |
| Rucke > 100 µs pro Fahrt | 0–36 | **0** |
| Abstand zur Mitte im Mittel | 58–127 mm | **13–26 mm** |
| größter Abstand | 144–777 mm | 37–48 mm |
| Kamerafehler nah / mitte / fern (Median) | 6–73 / 6–132 / 14–386 mm | 1–6 / 2–3 / 3 mm |

Mit der gemessenen Kamera schaut 1.0 viel weiter voraus als gedacht. Es lenkt in Kurven zu früh und zu stark, schneidet sie und fährt in der Acht raus. Das passt dazu, dass ihr auf der Strecke mit kleinerem Kp (ca. 1,3) besser gefahren seid. Auch mit Kp 1,3 fährt 1.0 in der Simulation in der Acht raus (Gas 0,35 und 0,45); 2.0 nicht.

**Schattenbetrieb** (1.0 lenkt, 2.0 rechnet auf denselben Bildern mit, Gas 0,35). Fehler gegen die Wahrheit der Simulation, Median / 95 %. Die Acht fehlt, weil 1.0 dort rausfährt:

| Strecke | 1.0 nah | 2.0 nah | 1.0 mitte | 2.0 mitte | 1.0 fern | 2.0 fern |
|---|---|---|---|---|---|---|
| Oval | 16 / 87 mm | 4 / 12 mm | 9 / 207 mm | 2 / 6 mm | 55 / 60 mm | 4 / 26 mm |
| Kurs | 9 / 64 | 2 / 11 | 18 / 152 | 2 / 6 | 45 / 657 | 3 / 26 |
| Beispiel | 6 / 48 | 2 / 11 | 6 / 47 | 2 / 10 | 14 / 494 | 3 / 12 |

Der Vergleich ist nicht ganz gleich: 1.0 wird mit der Wahrheit in seinen Bildzeilen verglichen, 2.0 mit der in seinen Zielpunkten. Sprünge des Fehlers über 25 mm von Bild zu Bild: 1.0 bis 229 pro Fahrt, 2.0 höchstens 2.

**Wenn etwas anders ist als angenommen** (Simulation, 2.0, Mittel / größter Abstand):
- **Tempo 35 % daneben** (Acht und Kurs, Gas 0,35): mit dem Servo 20–23 / 41–43 mm, mit Gyro 20–24 / 40–42 mm. So gut wie mit richtigem Tempo, weil das Modell den Tempo-Faktor mitschätzt.
- **Kamera 3 cm weiter vorn oder hinten** als 15 cm: 3 cm weiter hinten sogar etwas besser (10–13 / 26–33 mm), 3 cm weiter vorn 26–38 / 54–62 mm. Nie raus.
- **Kamera höher oder tiefer** als 39 cm. Gegen die Tabelle für 39 cm (Acht und Kurs, Gas 0,35 und 0,45):

  | wirkliche Höhe | 37 cm | 38 cm | 39 cm | 40 cm | 41 cm |
  |---|---|---|---|---|---|
  | 2.0 | 5–11 / 22–29 mm | 10–14 / 28–30 mm | 17–23 / 37–43 mm | 24–34 / 50–56 mm | **Acht raus**, Kurs 32–34 / 64–73 mm |

  Ist die Kamera 2 cm höher als eingetragen, fährt das Auto in der Acht raus. Dann liegen alle Kanten in Wahrheit etwas weiter weg, als die Tabelle sagt, und das Modell schätzt in langen Kurven die seitliche Lage falsch: In den Schleifen der Acht fährt das Auto immer weiter außen, auch langsam (Gas 0,25). Mit einer Tabelle für 40 cm ging es auch bei 41 cm schief; mit einer für 41 cm bei wirklich 39 cm einmal auf dem Kurs. Die Höhe sollte also auf etwa 1 cm stimmen.
- **Kp anders** (Poti 1): Die Zielpunkte von 2.0 passen am besten zu Kp 2,0 (Poti in der Mitte). Mit Kp 1,3: 23–28 / 56–178 mm; mit Kp 3,0: 21–46 / 61–71 mm. Nie raus.
- **Weniger Bilder pro Sekunde:** 20 Bilder/s mit 60 ms Verzug genauso gut. 15 Bilder/s mit 80 ms: auf dem Kurs bei Gas 0,45 raus; 1.0 fährt da (mit 55–63 mm im Mittel) nicht raus. → Für 2.0 mindestens ca. 20 Bilder/s.

**Echte Aufnahmen** (`auto_002`–`auto_008`, offen nachgerechnet, Bewegung aus dem Servo und 500 mm/s angenommen):

| | 1.0 | 2.0 |
|---|---|---|
| Sprünge der Werte > 40 mm pro Fahrt | 1–15 | **0** |
| Rucke > 50 µs im nachgerechneten Servo | 10–69 | **0** |
| Kreuzungen `auto_005` (4 Durchfahrten): größter Sprung | 31–81 mm | 14–21 mm |
| `auto_002` (falsch herum um die Insel, nur eine Kante): Bilder „ungültig“ | 20 | 1 |

**Grenze dieser Prüfung:** Bei den Aufnahmen fährt das Auto den Weg, den 1.0 gefahren ist. Ob die Werte von 2.0 dort auch *stimmen*, zeigen die Bilder mit eingezeichnetem Modell: Kreuzung und Linkskurve in `auto_005` passen sichtbar. Eine Wahrheit gibt es dort aber nicht.

**Rechnen auf der Kamera:** MicroPython rechnet mit 32-Bit-Zahlen statt 64 wie der PC. Nachgerechnet mit 32 Bit: Die Matrix-Inverse im Kalman-Update bleibt genau genug (Fehler im Median 1 zu 10 Millionen, höchstens 1,5 zu 100 000).

MicroPython hat nur einen Teil des Moduls `math`, `math.hypot` fehlt zum Beispiel. 2.0 hat es bis 15.12. benutzt und wäre auf der Kamera beim ersten Bild abgestürzt. Jetzt steht dort `sqrt(x*x + y*y)`, und `test_main_v2.py` lässt die Kamera-Programme nur noch mit den `math`-Funktionen laufen, die es in MicroPython gibt.

**Durch die neue Geometrie geändert:**
- Die „Welle“ ist jetzt kein Problem mehr: 9 von 9 Läufen mit kleinen Störungen unter 40 mm. Die Kamera sieht weiter voraus und erkennt die Welle früher.
- Kanten hinter einer Kreuzung liegen jetzt weiter voraus, dort ist die Vorhersage unsicherer. Mit der alten Grenze (60 mm) für solche „getrennten“ Kanten wurde 2.0 in der Kreuzung der Beispielstrecke kurz blind, in `auto_002` sogar 0,8 s (der K64 hätte angehalten). Grenze jetzt 100 mm, danach überall wie vorher.

**Noch nicht gut:**
- Die Höhe muss recht genau stimmen (siehe oben).

## Rechenzeit auf der Kamera (17.12.)

Erste Messung auf der echten Kamera (Firmware 5.0.1, MicroPython 1.28, Viper läuft): Die erste 2.0-Fassung brauchte mit Strecke **110–240 ms pro Bild** (je nach Zahl der Kanten), also nur 3–5 Bilder/s. Das Bild in der IDE verdoppelt dabei alle Zeiten ungefähr (1.0: 25–34 ms mit Bild, 10–20 ms ohne). Langsam war nicht die Bildauswertung, sondern die Rechnung des Spurmodells in reinem Python, Kante für Kante.

Jetzt rechnet 2.0 die schweren Teile mit **ulab** (numpy in C, steckt in der OpenMV-Firmware): Kurve abtasten, Kalman-Update für alle Kanten auf einmal, Randlinien, Vorhersage. Dazu sucht 2.0 nur noch in jeder 2. Zeile des Scanners (`ZEILEN_JEDE = 2` in `v2.py`). Am PC unter MicroPython mit ulab und 32-Bit-Kommazahlen braucht 2.0 statt ca. 10,6 ms nur noch ca. 2,6 ms pro Bild, also etwa 4-mal weniger. Simulation und Aufnahmen bleiben praktisch gleich (Abweichung höchstens 0,5 mm). Auf der Kamera erwartet: grob 25–30 ms für 2.0 ohne Bild in der IDE, zusammen mit 1.0 etwa 20–25 Bilder/s. Das muss noch auf der Kamera gemessen werden.

- Beim Start steht im Terminal, womit gerechnet wird, z. B. `Version 2.0, MODUS schatten, Spurmodell mit ulab 6.x`. Fehlt ulab oder kann es etwas nicht, steht dort `reines Python (langsam)`: 2.0 läuft dann wie vorher, nur langsam.
- Zum Messen das Bild in der IDE ausschalten (Knopf „Ein“ über dem Bild) und die Kamera auf eine Strecke schauen lassen. Ohne Spur rechnet 2.0 fast nichts, die Zeit sagt dann nichts.
- **Erste Aufnahme von der ZDD-Strecke** (`auto_009`, 17.12., 1.0 fährt 107 s): 2.0 nachgerechnet ohne einen Sprung über 25 mm (größter 7 mm) und ohne Rucke im Lenkbefehl; 1.0 hatte 15 Sprünge über 25 mm (größter 49 mm) und 16 Rucke. Die Aufnahme speichert jedes 2. Bild, 2.0 lief dabei also mit ca. 20 Bildern/s: Das reicht auf dieser Strecke. Die vorhergesagten Linien liegen auf den Kanten, die Geometrie passt.
- Auf der Kamera (alpha.7, IDE verbunden): 1.0 22 ms, 2.0 61 ms (Messen 25, Zusammenhang 18, Fenster 7, Boden 5, Randlinien 4), Zeichnen für die IDE 15 ms. Engpass ist die Python-Arbeit je Kante. Seit alpha.8/alpha.9 weniger davon (Zusammenhang mit zwei Zeigern, Suche in jeder 3. Zeile, Fußpunkte nur einmal je Bild).
- Auf der Kamera (alpha.9, IDE-Bild aus, Auto steht): 1.0 18,8 ms, 2.0 46 ms (Messen 22, Suche 13, Zusammenhang 10), dazu Zeichnen 14,5 ms, sobald die IDE verbunden ist (auch mit Bild „Aus“; ohne USB fällt es weg). Beim Fahren kostet 2.0 mehr als im Stand (Vorhersage und Tabellen jedes Bild neu).
- **alpha.10 (17.12.):** Die Kanten laufen als Arrays durch alle Schritte (`SM.Kanten`) statt Kante für Kante in Python. Ganzzahlige Schleifen laufen als **Viper** (Maschinencode): Suchfenster, Zusammenhang, nächster Kurvenpunkt, Werte holen (statt `np.take`). Laufende Summen über die Kurve in Blöcken (ulab-`dot` rechnete jede Null der Dreiecksmatrix mit), 2. Iteration mit den Ableitungen der 1. (`ABLEITUNG_EINMAL`). Am PC unter MicroPython mit ulab, beim Fahren (auto_009): **2.0 = 1,3 × 1.0 statt 2,9 ×**. Auf der Kamera erwartet: ca. 25 ms für 2.0 beim Fahren, mit 1.0 zusammen ca. 22–25 Bilder/s ohne USB. Simulation und Aufnahmen wie alpha.9 (±0,1 mm). Jede Viper-Funktion steht nur einmal als Text im Code: Am PC läuft derselbe Text als Python, auf der Kamera wird beim Laden mit künstlichen Daten verglichen (beim Start steht „Spurmodell mit ulab … und Viper“). Ganze Zahlen runden etwas anders: Suchfenster in ca. 5 % der Fälle 1 Pixel anders, Zusammenhang nur bei Abständen genau an einer Schwelle.
- **alpha.11 (18.12.):** alpha.10 hing auf der Kamera (am PC nicht). alpha.11 meldet beim Start jede Viper-Probe und in den ersten 3 Bildern jeden Schritt im Terminal der IDE. Hängt sie, zeigen die letzten Zeilen, wo. Schalter oben in `spurmodell.py`: `VIPER = False` schaltet alle neuen Viper-Teile ab (gleiches Ergebnis, langsamer), `VIPER_AUS = ("fenster",)` einzelne. Behoben: `zus` ließ sich für den 32-Bit-ARM der Kamera nicht übersetzen (`1 << 30`).
- **Auf der Kamera (alpha.11, 18.12., Auto steht vor einem Stück Matte, IDE mit Bild):** 1.0 21 ms, 2.0 25 ms (Messen 16, Suche 6, Zusammenhang 1,3), Zeichnen für die IDE 14 ms, 15,6 Bilder/s. Ohne IDE geschätzt knapp 20 Bilder/s. Gegen alpha.9: 2.0 von 46 auf 24 ms (gleiche Messung mit kürzerem Stück).
- **alpha.12 (18.12.):** Messen spart die 2. Iteration, wenn die 1. die Kurve an keiner angenommenen Kante um 20 mm oder mehr verschoben hat und danach dieselben Kanten gelten würden (`ITER2_AB_MM` in `spurmodell.py`, 0 = immer zwei). Die Ausgabekurve kommt dann ohne neue Abtastung aus der Kurve der 1. Iteration und ihren Ableitungen (`AUSGABE_LINEAR`). Beim Fahren reicht so in ca. 80–90 % der Bilder eine Iteration, im Stand fast immer. Am PC unter MicroPython mit ulab (auto_009): 2.0 = 1,28 × 1.0 statt 1,35 ×, Messen −23 %. Simulation gleich (±0,2 mm), alle Aufnahmen gleich bis auf die breiten Stellen der Mattenstrecke, an denen 2.0 die Spur ohnehin verliert: dort mal kürzer, mal länger (auto_1812_004 bis 3 s statt 1 s, auto_1812_005 gar nicht mehr). Im Terminal steht alle 50 Bilder „Nur eine Iteration in … % der Bilder mit Spur“.
- `pruefstand/test_micropython.py` lässt den Kamera-Ordner unter echtem MicroPython laufen (am PC gebaut, 32-Bit-Kommazahlen wie die Kamera, wahlweise mit ulab). Bauanleitung steht oben in der Datei.

## Auf die Kamera bringen

Alles, was auf die SD-Karte gehört, liegt fertig umbenannt in **`Version2/auf_die_kamera`** (dort steht auch eine `LIESMICH.txt`):
1. Alte `main.py` von der SD-Karte sichern.
2. Alle `.py`-Dateien aus `auf_die_kamera` direkt auf die SD-Karte kopieren (nicht in einen Unterordner).
3. `MODUS` oben in `main.py`: `"schatten"` (1.0 lenkt, 2.0 rechnet mit) oder `"fahren"` (2.0 lenkt).
4. LEDs wie bei 1.0: grün = Spur, rot = keine Spur. Blinkt beim Start die blaue LED 5-mal, konnte 2.0 nicht geladen werden (Datei fehlt?). Fehler stehen im Terminal der IDE und in `kamera_log.txt` auf der Karte.
5. Aufnahme für die Auswertung: in `kamera_1.py` `AUFNAHME = 4` (jede Fahrt), ohne USB starten. Die blaue LED leuchtet dann dauerhaft, die Bilder landen in `fahrten/auto_NNN` auf der Karte.

Den Ordner erzeugt `python Version2/auf_die_kamera_bauen.py` aus den Quellen. `test_main_v2.py` prüft, dass er aktuell ist, und testet ihn so, wie er auf der Karte liegt, auch mit fehlender `v2.py` und mit einem Fehler in 2.0 während der Fahrt.

Kalibrieren (Klebeband-Test oder Matte): **`Version2/KALIBRIEREN.md`**.

Ablauf für den ersten Test auf dem Auto (Bock, Aufnahme mit 1.0, erste Fahrt mit 2.0): **`Version2/ERSTER_TEST_2_0.md`**.

## Was du ohne Strecke tun kannst

1. **Kamerahöhe genauer bestimmen** (wichtigster Punkt): Bisher gilt „ca. 39 cm“, und 2 cm Fehler nach oben reichen in der Simulation schon für einen Ausrutscher in der Acht (siehe oben). Am genauesten geht es mit der Kamera selbst, `kamera/hoehe_pruefen.py`:
   - Auto auf ebenen, hellen Boden, Räder gerade, Regler-Stecker ab.
   - Zwei Streifen schwarzes Klebeband (mindestens 4 cm breit, ca. 40 cm lang, z. B. zwei Streifen nebeneinander) quer und mittig vor das Auto legen, parallel zur Hinterachse. Abstand von der Hinterachse bis zur **nahen** Kante des Bands: z. B. 50 cm und 100 cm, genau messen und oben im Skript bei `BAND_MM` eintragen.
   - Skript in der IDE starten. Im Terminal steht dann z. B. „… passt zu Höhe 396 mm, Linse 147 mm vor der Hinterachse“. Diese Zeile an mich schicken, dann rechne ich die Geometrie damit neu (ein paar Minuten: `geometrie/kalibrierung_aus_aufnahmen.py --hoehe … --abstand …` und `geometrie/tabelle_erzeugen.py`).
   - Getestet mit künstlichen Bildern (`pruefstand/test_hoehe_pruefen.py`) für 37–41 cm Höhe und 13–17 cm Abstand: Höhe auf ca. ±5 mm, Abstand auf ca. ±1 cm genau.

   Noch genauer wäre die Kalibrierung auf der Matte (Rapid3r, siehe `Kamera/Kalibrierung/`), weil sie auch Neigung und Rollwinkel misst.
2. **Schattenbetrieb auf der Kamera** (Rechenzeit und erster Blick aufs Modell):
   - Auto auf die Papierstrecke stellen. Räder in der Luft, Regler-Stecker ab.
   - Dateien aus `Version2/auf_die_kamera` auf die SD-Karte kopieren (siehe „Auf die Kamera bringen“). `MODUS = "schatten"` ist voreingestellt: 1.0 lenkt, 2.0 rechnet nur mit.
   - Mit der IDE starten. Im Terminal stehen jede Sekunde die Bilder/s und alle 50 Bilder die Rechenzeit von 1.0 und 2.0, dazu Lage, Richtung und Tempo-Faktor.
   - Im Bild der IDE malt 2.0 die erwarteten Randlinien gestrichelt und die drei Zielpunkte als Kreuze. Die Striche sollen auf den Randlinien liegen. Liegen sie oben im Bild deutlich daneben, stimmt die Geometrie nicht (Höhe!).
   - Schick mir die Terminal-Ausgabe und ein Bildschirmfoto. Mit 1.0 allein schafft die Kamera ca. 45 Bilder/s, 2.0 braucht mindestens ca. 20.
   - Ist die Kamera zu langsam, gibt es einen schnellen Hebel: `ITER = 1` in `spurmodell.py` (eine statt zwei Iterationen). Das spart ca. 25 % der Rechenzeit von 2.0 (am 14.12. mit der alten Geometrie geprüft: fast gleich gut). Nicht zusätzlich `KANTEN_MAX` senken: mit 40 Kanten und einer Iteration fuhr das Auto an der Welle einmal raus.
3. **Tempo grob messen** bei der festen Gas-Stellung (`FAHR_GAS_FEST_US` 70 = 1070 µs): Zeit für 3 m Gerade. Den Wert in `main_v2.py` bei `TEMPO_MM_S` eintragen. Das Modell gleicht bis ca. 35 % Fehler selbst aus, ein guter Startwert hilft trotzdem.
4. **Schaltplan des Boards ansehen:** An welchen Pins hängen Gyro U27 (FXAS21002C) und U5 (FXOS8700CQ)? Laut K64-Datenblatt kommen für I2C0 u. a. PTB2/PTB3, PTD8/PTD9 und PTE24/PTE25 in Frage; PTB0/PTB1 sind bei uns Analog-Eingänge (Strom der H-Brücke). Erst mit den Pins schreibe ich den Treiber. Die Pins nicht durch Ausprobieren suchen.
5. Danach mit Strecke:
   - zuerst Schattenbetrieb mit Aufnahme fahren (1.0 lenkt). Dann kann ich 2.0 auf echten Bildern mit echter Bewegung nachrechnen.
   - dann LENKTEST mit 2.0 (`MODUS = "fahren"`), dann langsam fahren. **Poti 1 dabei in die Mitte (Kp 2,0)**: Dazu passen die Zielpunkte von 2.0 am besten. Im `$S`-Status, den die Kamera im Terminal zeigt, steht Kp × 100 an 10. Stelle (also 200). Schneidet 2.0 die Kurven (fährt innen), Kp etwas kleiner; trägt es nach außen, etwas größer.

## Prüfen (am PC)

```
cd Version2/pruefstand
python test_spurmodell.py                     # Modell mit künstlichen Kanten (Gerade, Kurve, S, Kreuzung)
python test_main_v2.py --aufnahme <auto_005>  # Kamera-Programm mit Ersatz-Modulen: 1.0, schatten, fahren
python test_micropython.py --micropython <micropython mit ulab>   # Kamera-Ordner unter echtem MicroPython (32 Bit)
python test_hoehe_pruefen.py                  # hoehe_pruefen.py mit künstlichen Bildern zweier Klebebänder
python pruefe.py --programm ../kamera/programm_v2.py --sim --bewegung k64 --vergleich basis_1_0.json
python pruefe.py --programm ../kamera/programm_v2.py --aufnahmen <Ordner mit auto_NNN>
cd ../werkzeug
python schatten_sim.py --strecke acht --bewegung k64   # 1.0 fährt, 2.0 rechnet mit, Fehler gegen die Wahrheit
python modell_ansehen.py --strecke acht --bilder 200-236   # Modell, Kanten und Wahrheit von oben als Bilder
```

`--bewegung`:
- `wahr`: genau
- `sensor`: Gyro der Simulation + wahres Tempo
- `gyro`: Gyro der Simulation + angenommenes Tempo (wie mit Gyro-Treiber auf dem Auto)
- `k64`: Servo-Wert + angenommenes Tempo, wie heute auf dem Auto
- `ohne`

Ohne Bewegung wird es deutlich schlechter (Acht: mitte 95 % 90 mm statt 5 mm).

`test_main_v2.py` prüft auch, dass im Schattenbetrieb genau die Werte von 1.0 zum K64 gehen, und speichert ein Beispielbild mit eingezeichnetem Modell.

## Ordner

- `auf_die_kamera/`: fertig für die SD-Karte (erzeugt von `auf_die_kamera_bauen.py`)
- `KALIBRIEREN.md`: Kurzanleitung Kalibrierung (Klebeband, Matte)
- `kamera/`:
  - `spurmodell.py`: Kalman-Filter
  - `kantensuche.py`: gezielte Kantensuche (Viper und Python)
  - `boden.py`: Pixel ↔ Boden
  - `geometrie_tabelle.py`: Tabelle, erzeugt
  - `v2.py`: Kern, läuft auch auf der Kamera; zeichnet das Modell ins Bild
  - `main_v2.py`: Kamera, Entwurf (Schattenbetrieb oder fahren)
  - `hoehe_pruefen.py`: Kamera, Höhe und Abstand mit zwei Klebebändern bestimmen
  - `programm_v2.py`: Hülle für PC und Simulation
- `geometrie/`: Kalibrierung aus den Aufnahmen mit gemessener Höhe und gemessenem Abstand (`kamera_auto.json`), `tabelle_erzeugen.py`
- `pruefstand/`:
  - Testfälle und `pruefe.py`
  - `test_spurmodell.py`
  - `test_main_v2.py`
- `werkzeug/`:
  - Aufnahmen lesen
  - Schattenbetrieb
  - Ansichten (`modell_ansehen.py`, `kette_ansehen.py`)

## Wie wir hingekommen sind (aus den Entwürfen gelernt)

1. **Entwurf 1, Spurgedächtnis x(y)** (Commit 0ca9f67): Die Spur war als „Querlage für jeden Abstand“ gespeichert. In engen Kurven dreht die Spur nach 48 cm schon um 60°, das geht so nicht. Ergebnis: schlechter als 1.0.
2. **Entwurf 2, Kette entlang der Spur** (d158c6e):
   - Auf dem Oval besser als 1.0.
   - An der Kreuzung der Acht gescheitert: Lücken in den Kanten, und die Kanten der kreuzenden Spur zogen die Kette weg.
3. **Entwurf 3, Spurmodell mit Kalman-Filter** (102a048, 66582bd): Die Vorhersage überbrückt Lücken. Die gezielte Kantensuche und die Prüfungen (Richtung, Knick, Verbindung) halten die kreuzende Spur fern.

   Unterwegs gelernte Fehler:
   - **Stützstellen** zuerst mit dem Auto mitgeschoben und dabei gemittelt: Das Modell wurde dadurch fälschlich immer sicherer. Jetzt liegen sie am Boden fest.
   - **Zu selbstsicher:** Benachbarte Kanten haben ähnliche Fehler. Jetzt zählt jedes Bild höchstens wie 30 unabhängige Kanten, und für die Prüfung gibt es einen festen Grundfehler.
   - **Überschwingen** der Krümmung hinter einer Kurve: In der Kreuzung (keine Kanten) drehte sich das Modell dadurch weg. Jetzt gibt es Vorwissen „glatt“.
   - **Tempo falsch angenommen** (14.12.): Mit 35 % Fehler passte die Vorhersage nicht mehr zu den Kanten. Jetzt schätzt das Modell den Tempo-Faktor mit.
   - **Grenze für die Krümmung** (14.12.): Ein Fehler im Code prüfte nur die letzte Stützstelle und machte danach das Vorwissen „glatt“ ca. 280-mal so stark. Aufgefallen ist es, weil kleine Änderungen an der Kantensuche den größten Abstand auf der Beispielstrecke zwischen 39 und 102 mm springen ließen. Behoben; die Ergebnisse oben sind mit der Korrektur.
