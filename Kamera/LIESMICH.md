# Kamera-Programm 3.0

Läuft auf der OpenMV Cam RT1062 (Firmware 5.0.1, MicroPython 1.28, Kamera-Modul `csi`, ulab 6.12). Es wertet das Bild aus und schickt pro Bild eine `$L`-Nachricht an den K64, dazu am Anfang die Werte des Profils (`$P`). Protokoll Version 2.2: [`Schnittstelle_Kamera_K64.md`](Schnittstelle_Kamera_K64.md).

**Stand 23.12.2026 (`3.0.0-beta.8`):** Mit `beta.7` (`VOR` 200, früher einlenken) pendelte das Auto: Zwischen den Schleifen lenkte es hin und her, und schneller war es auch nicht (4,6 bis 4,8 s pro Runde, mit `gas_210_innen` aus `beta.6` 4,57 s). `VOR` steht wieder auf 160. Neu in `beta.8`, am K64 (Firmware **3.2**) ändert sich nichts. **Gefahren am 23.12.:** Das Pendeln ist weg. `gas_250_aussen` ist mit 4,46 bis 4,48 s pro Runde knapp das bisher schnellste Profil und bleibt näher an der Mitte als `gas_250_kurve_200`.

- **Links und rechts innen:** `gas_210_beide` (`INNEN_L` und `INNEN_R` 80).
- **Von außen anfahren (Dylans Idee):** `gas_210_aussen`. Nach einer Schleife bleibt das Auto auf der Seite, auf der es herauskommt. Auf der Acht ist das die Außenseite der nächsten Schleife. Siehe [Auf der Seite bleiben](#auf-der-seite-bleiben-seite-im-profil-ab-300-beta8).
- **Dazu mehr Gas auf den Geraden:** `gas_250_aussen` (`GAS` 250, `GASK` 200).

Neu war in `beta.7`: Profile mit `VOR` 200 (`gas_210_frueh`, `gas_210_frueh_innen`, `gas_250_frueh_innen`). Sie pendeln, nicht mehr benutzen.

Neu war in `beta.6`:

- **Spur halten, auch halb neben der Strecke:** Die Kamera nimmt das eigene Auto und den Boden neben der Strecke nicht mehr für eine Randlinie. Siehe [Neben der Mitte](#neben-der-mitte-und-am-rand-der-strecke-ab-300-beta6).
- **Viel Gas auf den Geraden, weniger in den Schleifen:** Profile `gas_250_kurve_190` und `gas_250_kurve_200` (`GASK` = Gas in Kurven). `gas_250_innen` ist weg, so viel Gas halten die Reifen in den Schleifen nicht.
- **Neuer Grund 9** „Spur passt nicht zum letzten Bild“.
- **Tempo bis Gas 230 gemessen** (`TEMPO_TABELLE`), dazu die Haftung der Reifen (`HAFT_QUER`).

Neu war in `beta.5`: Profile `gas_210_innen` und `gas_230_innen`, Tempo bis Gas 190 gemessen.

Neu war in `beta.4` (braucht die **K64-Firmware 3.2**):

- **Mehr Gas:** Profile `gas_170_innen` und `gas_190_innen`. Der K64 erlaubt jetzt bis 250 statt 150.
- **Neue Lenkmitte** (`LENK_VERSATZ_US`): Nach dem Verstellen der Spurstangen fährt das Auto bei ca. 1360 statt 1400 µs geradeaus. Kamera und K64 rechnen mit demselben Wert. Sind die Spurstangen noch wie vorher, muss dort 0 stehen.
- **Fährt nicht mit falschen Werten los:** Lehnt der K64 einen Wert ab (z. B. weil noch die alte Firmware drauf ist), meldet die Kamera „ungültig“ mit Grund 8 „K64 nimmt Werte nicht an“.

Neu war in `beta.3`:

- **Hält von selbst an** (`HALT` im Profil): so viele Meter nach dem Start, vorher wird es langsam. Siehe [Von selbst anhalten](#von-selbst-anhalten-halt-im-profil).
- **Kurven innen fahren** (`INNEN_L`, `INNEN_R` im Profil): kürzerer Weg, also schnellere Runde. Siehe [Kurven innen](#kurven-innen-innen_l-innen_r-im-profil).
- **Kein Hängen beim Losfahren mehr:** Das Log auf der SD-Karte wird erst im Stand geschrieben, die Bilderordner werden vorher angelegt. Bis `beta.2` kam beim ersten Bild manchmal über 150 ms keine Nachricht, und der K64 brach den Countdown ab.
- **Tempo bis Gas 140 gemessen** (`TEMPO_TABELLE`).

Neu war in `beta.1`:

- **Pure Pursuit** als zweiter Lenkregler im K64 (Profile `pp_250`, `pp_250_gas_80`). Dafür muss die **K64-Firmware 3.1** drauf sein. Mit Firmware 3.0 laufen nur die Profile ohne `PP` (z. B. `kp_160`).
- **Einzelne ferne Kantenpunkte zählen nicht mehr** (`FERN_MIN_PUNKTE`): Sie bogen kurz vor der Kreuzung den ganzen Weg. In den alten Aufnahmen springen die Zielpunkte jetzt 177- statt 1362-mal.
- **Schräg eingebaute Kamera ausgeglichen** (`KAMERA_SCHRAEG_GRAD`, 4,5°): Die Kamera schaut etwas nach links neben die Fahrtrichtung. Bis `alpha.7` lagen die Zielpunkte deshalb immer etwas schief zum Auto. Die Kamera dafür **nicht drehen**, das Programm rechnet es heraus.
- **Richtiges Tempo im Gedächtnis** (`TEMPO_TABELLE`): ca. 0,5 m/s bei 1070 µs, bis `alpha.7` standen dort falsch 0,2 m/s.

## So kommt es auf die Kamera

1. Alle `.py`-Dateien aus `Kamera/` (ohne `werkzeuge/`) und `sobel.mpy` (nicht im Repo) in denselben Ordner auf die Kamera kopieren. Steckt eine SD-Karte, auf die Karte.
2. In `einstellungen.py` das Profil wählen (`PROFIL`, Werte für den K64) und die Aufnahme (`AUFNAHME`). Die Testreihe von `3.0.0-beta.8`: erst `gas_210_beide`, dann `gas_210_aussen`, dann `gas_250_aussen`, jede Stufe erst, wenn bei der davor kein Rad auf die Linie kam; alle drei halten nach ca. 5 Runden von selbst an. `AUFNAHME = 4` nimmt jede Fahrt auf (nicht mit IDE).
3. Erst ohne Auto in der OpenMV IDE starten: Im Terminal stehen Version, Profil, der Weg fürs Kantenbild (`sobel.mpy` oder `viper`) und für den Kreisbogen (ulab oder Python), jede Sekunde Bilder/s, wie viele Bilder ok waren und die Gründe der anderen, alle 50 Bilder die Rechenzeit, aufgeteilt in Kantenbild, Suche+Bogen, Gedächtnis und Rest (Zeichnen extra). Holt die IDE das Bild ab, rechnet die Kamera langsamer; für die echte Zeit in der IDE oben rechts „Disable“ anhaken oder mit Aufnahme ohne USB fahren (`bilder.csv`: Spalten `dauer_ms` und `us_kantenbild`, `us_suche_bogen`, `us_gedaechtnis`). Im Bild: weiße Kreuze auf den Kanten, schwarze Kreise = Mittelpunkte, schwarze Linie = Weg der Spurmitte (grau = Gedächtnis), große Kreuze = Zielpunkte, weißer Kreis = Ecke (Knick), weiße Quadrate = Anfang und Ende der Lücke an einer Kreuzung, kurze graue Striche unten = Umriss des eigenen Autos, oben zwei Statuszeilen. Die erste zeigt das Ergebnis („Kreuz“ = fährt gerade durch eine Kreuzung). Die zweite (ab alpha.5) zeigt, wie gesucht wurde (`Fenster` = mit Gedächtnis, `Start` = Startsuche, `Gedaechtnis` = Werte aus dem Gedächtnis, `Start abgel.` = Startsuche gefunden, aber noch nicht geglaubt), ob der `$S`-Status des K64 frisch ist (`frisch`, `alt` = seit 0,5 s keiner, `-` = noch nie einer) und wie viele Bilder in der letzten Sekunde einen Knick hatten oder die Startsuche brauchten. Die zwei Zahlen stehen auch im Terminal hinten an der Sekundenzeile (`Knick 3, Startsuche 1`), wenn sie nicht 0 sind.
4. Dann mit dem K64 (Firmware 3.2) in LENKTEST schieben: Die Statuszeile zeigt `LENKTEST bereit | Werte 17/17`, sobald der K64 die Werte übernommen hat. Im RTT-Log des K64 steht jeder Wert (`Kamera-Wert KP = 130 …`).
5. Läuft das, als `main.py` auf der Karte lassen; die Kamera startet dann ohne PC.

## Ablauf pro Bild (Dylans Weg)

1. **Bild** in Graustufen, 320 × 240.
2. **Kantenbild** mit Sobel, nur in den Suchzeilen. Standard ist das Modul `sobel.mpy` eines anderen Teams (Dylan 19.12.), Zeile für Zeile aufgerufen; fehlt es, rechnet unser Viper-Nachbau Bit für Bit dasselbe, nur langsamer.
3. **Kanten suchen** in 30 Suchzeilen von 230 bis 36 (`ZEILEN_ANZAHL`, je Zeile eine Kante links und rechts):
   - mit Gedächtnis: nur in Fenstern um die gemerkten Randlinien, aber nicht dort, wo das eigene Auto im Bild ist;
   - ohne Gedächtnis (Start, Spur verloren): von der Mitte nach außen;
   - beide Male: Die Seite zur Spur muss heller sein als die Linie, und hinter der Linie darf es nicht heller sein als auf der Spurseite.
4. **Auf den Boden umrechnen:** jede Kante in mm vor dem Auto (Tabelle aus [`../PC/Kalibrierung/`](../PC/Kalibrierung/)).
5. **Mittelpunkte:** Je Kante die Richtung der Linie aus den Nachbarkanten bestimmen, dann 255 mm senkrecht nach innen. Das klappt auch, wenn nur eine Randlinie zu sehen ist, und liegt in Kurven richtig in der Mitte.
6. **Bogen** durch die Mittelpunkte: ein Kreisbogen, auf Geraden gerade, in Kurven gekrümmt. Punkte, die mehr als 40 mm daneben liegen, fliegen raus. Nahe Punkte zählen mehr. Liegen alle Mittelpunkte nah beieinander, ist der Bogen kaum bestimmt und kippt leicht zwischen Links- und Rechtskurve (Lenktest 20.12. an der Einfahrt in die Kreuzung). Dort helfen die Kanten hinter der Kreuzung (siehe [Kreuzungen](#kreuzungen)). `GERADE_ZUG` (Zug zur Geraden bei kurzer Spanne) ist da, aber aus: Es biegt enge Kurven gerade.
7. **Prüfen.** Passt etwas nicht, ist das Bild „ungültig“, **immer mit Grund** (siehe Einblick):
   - genug Punkte, Bogen möglich, Auto nicht neben der Spur oder neben der Strecke;
   - die Kanten passen zu den Regeln: gleiche Spurbreite, Kurven nicht enger als erlaubt, eine Randlinie knickt nicht;
   - **Not-Halt:** Gibt es 45 cm lang (`NOTHALT_MM`) oder 1 s lang keine passenden Kanten, wird es „ungültig“. Der K64 hält dann nach 300 ms an.
8. **Zielpunkte** 26 / 39 / 60 cm von der Hinterachse auf dem Weg der Spurmitte (Bogen, davor und dahinter gerade) → `$L` mit nah / mitte / fern in Promille der halben Spurbreite, dazu die Krümmung des Bogens fürs Kurventempo.

## Gedächtnis und Bewegung

- Gemerkt wird der Weg der Spurmitte des letzten gültigen Bildes (Punkte alle 5 cm bis 1,6 m). Im nächsten Bild sucht die Kamera die Kanten nur in Fenstern um die vorhergesagten Randlinien (±7 cm); findet sie dort nichts Brauchbares, sucht sie wie beim Start.
- **Startsuche prüfen** (ab alpha.5, `START_PRUEFEN`): Liegt der nahe Zielpunkt der Startsuche mehr als `START_ABWEICHUNG_MM` (120 mm) neben dem Gedächtnis, kann das ein Seitenarm oder eine Störung sein. Dann gilt erst das Gedächtnis (im Terminal unter „Gedaechtnis (Startsuche weicht ab)“, in der IDE `Start abgel.`, in `bilder.csv` Grund 6 „Startsuche weicht vom Gedaechtnis ab“ mit `ged` 1), und erst wenn die Startsuche `START_BESTAETIGEN` (3) Bilder hintereinander so abweicht, wird sie geglaubt. Das Gedächtnis reicht wie immer höchstens 45 cm und 1 s. In den alten Aufnahmen kamen so 0,6 % der Bilder vor; in 10 % davon lag die Startsuche über 19 cm daneben.
- Jedes Bild wird der Weg um die Bewegung des Autos zurückgeschoben: der Weg aus dem Gas-Puls, die Drehung aus dem Servo-Puls im `$S`-Status des K64 (beides als Tabelle in `einstellungen.py`, aus den Aufnahmen gemessen). Ohne das blieben die Zielpunkte gleich, der K64 lenkte gleich weiter, und das Auto führe einen Kreis.
- Vor und hinter dem gesehenen Stück geht es gerade weiter (Tangente).
- **Tempo und Einbauwinkel** sind am 22.12. an 22 Runden auf der Acht gemessen ([`../PC/Pruefstand/streckenplan.py`](../PC/Pruefstand/LIESMICH.md)). Nach einem Umbau an Kamera, Lenkung oder Antrieb neu messen. `KAMERA_SCHRAEG_GRAD = 0` und die alte `TEMPO_TABELLE` ergeben die Auswertung von `alpha.7`.

## Neben der Mitte und am Rand der Strecke (ab `3.0.0-beta.6`)

Am 23.12. rutschte das Auto mit Gas 230 zweimal ca. 20 cm nach außen. Dort trieb es schon langsamer hinaus, aber die Kamera verlor die Spur und lenkte falsch weiter. Drei Dinge kamen zusammen, für jedes gibt es jetzt eine Regel:

| Was passierte | Regel | Einstellwert |
|---|---|---|
| Fährt das Auto auf der Randlinie, liegt sie im Bild unter ihm. Der Rand des Autos sah aus wie die Linie, das gab einen falschen Knick. | Im Umriss des eigenen Autos wird nicht gesucht. Eine Linie, die dort durchgeht, gilt nicht als Lücke. | `AUTO_UMRISS` |
| Weit vorne traf das Suchfenster auf dem Boden neben der Strecke einzelne Kanten (Schuh, Fuge, Schatten). Sie bogen den ganzen Weg. | Hinter einer Lücke von 3 Suchzeilen zählen erst 3 Punkte. Ein einzelner Punkt ist keine Ecke mehr, wenn die Linie dahinter weitergeht. | `FERN_LUECKE_ZEILEN`, `FERN_MIN_PUNKTE`, `KNICK_PRUEFEN_MM`, `KNICK_FENSTER` |
| Danach hielt die Kamera die äußere Linie für die innere: Der Boden daneben ist auch heller als die Linie. | Hinter der Linie darf es höchstens etwas heller sein als auf der Spurseite. Sonst liegt die weiße Spur dahinter, und es ist die falsche Seite. | `JENSEITS_PIXEL`, `JENSEITS_HELLER` |

Dazu zwei Sicherungen:

- **Die Spur springt nicht** (`SPRUNG_ZIEL_MM`): Liegt der mittlere Zielpunkt der Fenstersuche mehr als 10 cm neben dem aus dem Gedächtnis, wird neu gesucht (Grund 9 „Spur passt nicht zum letzten Bild“). In 17 431 Bildern echter Fahrten waren es höchstens 8,4 cm. Bleibt es 3 Bilder hintereinander dabei, gilt das neue Ergebnis.
- **Das Gedächtnis kennt die Haftung** (`HAFT_QUER`): Rutscht das Auto, dreht es sich weniger, als der Servo sagt. Ohne diese Grenze dreht sich der gemerkte Weg zu schnell. Sieht die Kamera eine Weile nichts, werden die Suchfenster breiter (`FENSTER_WACHS`).

**Heller Boden:** Ist der Boden neben der Strecke heller als die Spur (zum Beispiel weißer Hallenboden), würde die Regel `JENSEITS_HELLER` jede Linie verwerfen. Sieht die Kamera im Stand 10 Bilder lang beide Linien nur ohne die Regel, schaltet sie sie selbst ab. Im Terminal steht dann „Boden ist heller als die Spur: Regel JENSEITS_HELLER aus“. Von Hand geht es mit `JENSEITS_PIXEL = 0`.

**Umriss des Autos:** Die grauen Striche in der IDE müssen links und rechts außen an den Rädern und am Stoßfänger liegen, auch bei vollem Einschlag. Der Schatten des Autos darf darüber hinausragen: Seine Kante ist andersherum hell und dunkel als die Randlinie auf dieser Seite und zählt nicht (geprüft 23.12.). Wird die Kamera verstellt oder vorne etwas angebaut, `AUTO_UMRISS` anpassen (Bildzeile, ab der es gilt, Spalte links, Spalte rechts).

Geprüft wird das mit [`../PC/Pruefstand/randtest.py`](../PC/Pruefstand/LIESMICH.md): Das Auto fährt absichtlich bis 25 cm neben der Mitte.

## Gas in Kurven (`GAS`, `GASK`, `KRV` im Profil)

`GAS` gilt auf der Geraden, `GASK` in der engsten Kurve (ab der Krümmung `KRV`, dazwischen anteilig). Die Kamera rechnet das aus und schickt dem K64, wie viel weniger Gas er geben soll. Weniger Gas wirkt sofort und bremst kräftig, mehr Gas kommt mit der Rampe des K64 (150 µs pro Sekunde).

- **Warum weniger Gas in Kurven:** Die Reifen halten in der linken Schleife nur ca. 3,5 m/s² quer, in der rechten ca. 4. Bei 45 cm Radius sind das ca. 1,25 bis 1,35 m/s. Mehr Gas macht das Auto dort nicht schneller, es rutscht nur nach außen und fährt einen längeren Weg.
- `gas_250_kurve_190` heißt: 1250 µs auf der Geraden, 1190 µs in den Schleifen.

## Pure Pursuit (ab `3.0.0-beta.1` und K64-Firmware 3.1)

Die Kamera schickt das Gleiche wie immer (nah / mitte / fern). Nur der K64 lenkt anders, wenn im Profil `PP` größer als 0 ist:

1. Er rechnet aus, wo das Auto in 0,16 s (`VOR`) steht. So lange dauert es ungefähr vom Bild, bis das Auto dreht. Dafür merkt er sich, wie er zuletzt gelenkt hat. **Mehr `VOR` heißt früher einlenken, aber mit 200 pendelt es** (gefahren mit `beta.7`): Das Auto dreht schon nach ca. 0,15 s. Der K64 hält dann Lenkbefehle noch für „kommt erst“, die das Auto längst ausgeführt hat, und lenkt zu viel nach. Dazu rückt der Zielpunkt näher heran, weil die Kamera nur Punkte bis 60 cm schickt. So schaukelt sich die Lenkung ca. 4-mal pro Sekunde auf.
2. Von dort sucht er auf der Spurmitte den Punkt, der `PP` mm voraus liegt.
3. Er nimmt den Kreis, der genau dorthin führt, und stellt die Lenkung auf diesen Kreis (Lenkkurve `LENK_KURVE` in `car_config.h`, am Auto gemessen).

Gerechnet wird nicht von der Hinterachse, sondern von einem Punkt 10 cm davor (`DREH`): Das Auto rutscht in den Schleifen seitlich und dreht sich um diesen Punkt. `TEMPO` rechnet die Kamera aus der `TEMPO_TABELLE` aus, wenn es im Profil fehlt. `KP`, `KD` und die Gewichte gelten mit Pure Pursuit nicht.

## Von selbst anhalten (`HALT` im Profil)

Für Testfahrten: `"HALT": 31` hält das Auto ca. 31 m nach dem Start an (zu Hause gut 5 Runden zu 6,04 m). Man muss es also nicht mehr im Fahren fangen.

1. Einen Meter vorher (`HALT_LANGSAM_M`) geht das Gas auf `GAS_LANGSAM` (1062 µs, ca. 0,45 m/s). Das Auto lenkt dabei normal weiter.
2. Dann meldet die Kamera „ungültig“ mit dem Grund „Testfahrt zu Ende“, und der K64 macht nach 0,3 s den Motor aus (im Log „Kamera sieht keine Linie“).
3. Im Stand zählt es wieder von vorn: Mit SW1 startet die nächste Fahrt.

SW1, SW2 und DIP1 halten das Auto weiterhin sofort an. Der Weg kommt aus dem Gas-Puls und der `TEMPO_TABELLE`, er stimmt auf ca. 5 %. **Im Rennen muss `HALT` 0 sein oder im Profil fehlen**, sonst bleibt das Auto unterwegs stehen. Beim Start steht im Terminal eine Warnung, wenn `HALT` an ist.

## Kurven innen (`INNEN_L`, `INNEN_R` im Profil)

Die Zielpunkte rutschen in Kurven so viele mm neben die Spurmitte, zur Innenseite: `"INNEN_R": 80` fährt Rechtskurven 8 cm weiter innen. Das ist kürzer (auf der Acht gerechnet ca. 5 % schnellere Runden).

- Voll gilt es ab der Krümmung `INNEN_KR` (1,5 pro Meter), davor anteilig. Hinüber geht es höchstens mit `INNEN_JE_M` (im Profil, sonst 200 mm je Meter Fahrt), damit die Lenkung nicht zuckt.
- Nur die Zielpunkte für den K64 ändern sich. Bogen, Gedächtnis und Suchfenster bleiben bei der Spurmitte.
- **Links war es bis `beta.6` 0.** Dadurch lenkte das Auto links ca. 15 cm später ein als rechts und trieb weiter nach außen. Mit `INNEN_L` 80 trieb es links 95 bis 121 statt 148 bis 158 mm hinaus (gefahren mit `beta.7`, `gas_210_frueh_innen` gegen `gas_210_frueh`).

### Auf der Seite bleiben (`SEITE` im Profil, ab 3.0.0-beta.8)

Ohne `SEITE` lenkt das Auto nach jeder Schleife zur Mitte zurück und gleich darauf in die nächste Schleife. Mit `"SEITE": 1200` bleibt es nach einer Kurve bis zu 1,2 m auf der Innenseite. Auf der Acht dreht die nächste Schleife andersherum, dort ist das die **Außenseite**: Das Auto fährt sie von außen an und wechselt erst nach innen, wenn die Kamera sie erkennt (ca. 50 cm vorher). Gefahren mit Gas 250 / 200: 4,47 statt 4,64 s pro Runde, höchstens 15 statt 25 cm neben der Mitte.

- Eine Kurve ist es ab der Krümmung `KURVE_KR` (1,0 pro Meter, also Radius 1 m).
- Zwischen zwei Schleifen lagen auf den Aufnahmen höchstens 0,9 m ohne Kurve, deshalb 1,2 m.
- **Nur für die Acht.** Dreht die nächste Kurve in dieselbe Richtung oder folgt gleich eine S-Kurve, ist es die falsche Seite: Auf der Beispielstrecke ist es gerechnet etwas langsamer als `gas_210_beide` und treibt 1 bis 3 cm weiter hinaus. Fürs Rennen muss die Kamera sehen, wohin die nächste Kurve geht ([`Ideallinie.md`](../Doku/Ideallinie.md)).
- Steht das Auto, zielt es wieder auf die Spurmitte.

## Kreuzungen

- **Kreuzung an der Lücke erkennen** (ab `3.0.0-alpha.4`, Dylan 20.12.). Die Suchzeilen laufen waagerecht durchs Bild. Unsere Spurränder kreuzen jede Zeile, die Ränder der Querspur laufen aber fast parallel zu den Zeilen und werden nur zufällig getroffen. Die Ecke sieht die Kamera deshalb nur manchmal (in Dylans Lenktests in 45–89 % der Bilder an der Kreuzung), eine **Lücke in beiden Randlinien** fast immer (95–100 %) und früher. Kreuzung heißt deshalb: Beide Randlinien haben eine Lücke von mindestens `LUECKE_ZEILEN` Suchzeilen, `KREUZUNG_MIN_MM` bis `KREUZUNG_MAX_MM` lang (gemessen im Median 59–60 cm), links und rechts höchstens `KREUZUNG_VERSATZ_MM` versetzt. Neu gesehen gilt sie nur, wenn auf mindestens einer Seite auch zwei Kanten vor der Lücke auf der Geraden durch die Kanten dahinter liegen (sonst z. B. Spurrand vorne und Insel dahinter, Aufnahme 18.12.).
- **Richtung:** Die Lücke sagt, wo die Kreuzung ist, die Gerade durch die Teile davor und dahinter sagt, wohin es geht. Jede Randlinie geht dann als Gerade durch die Kanten kurz vor (`KREUZUNG_VOR_MM`) und kurz hinter der Lücke (`KREUZUNG_NACH_MM`). Die Richtung kommt zuerst aus den Kanten dahinter, denn davor sieht die Kamera mitten in der Kreuzung oft nur die Ränder der Querspur. Kanten weiter als `KREUZUNG_TOL_MM` neben der Geraden zählen nicht (Ecke, Querspur, Kurve). Weiter hinter der Kreuzung zählt nichts, dort beginnt oft schon die nächste Kurve (mit 350 statt 250 mm kippte die Gerade). Beginnt die Lücke näher als `KREUZUNG_GERADE_MM`, ist der Weg eine Gerade statt eines Kreisbogens.
- **Mitten in der Kreuzung:** Bis `KREUZUNG_HALTEN_MS` nach dem letzten Bild mit Lücke gilt die Kreuzung weiter. Fängt eine Randlinie erst weiter als `NAH_FEHLT_MM` vorne an, zählt von ihr nur das gerade Stück hinter der Kreuzung, und der Weg ist eine Gerade. Sieht die Kamera vorne wieder beide Ränder ohne Lücke, ist die Kreuzung vorbei.
- In der IDE: weiße Quadrate = letzte Kante vor und erste Kante hinter der Lücke, in der Statuszeile „Kreuz“. Das Bit „Kreuzung“ an den K64 ist dann gesetzt (der K64 benutzt es nicht).
- **Eine Linie unter dem eigenen Auto** (ab beta.6): Endet eine Randlinie unter dem Auto, zählt das wie eine Lücke, wenn die andere Seite eine passende Lücke hat.
- Ohne Lücke auf beiden Seiten gilt weiter alpha.3: Ein scharfer Knick in einer Randlinie heißt, die Linie endet (Kreuzung oder Seitenarm). Kanten ab der Ecke, die mit dem Stück davor auf einer Geraden liegen, zählen (`WEITER_HINTER_KNICK`); kurze nahe Stücke vor einer großen Lücke zählen nur, wenn sie zum fernen Stück passen (`LUECKE_ZEILEN`). Laut Regelwerk gibt es Kreuzungen mit 45° und 90°, durch beide geht die Spur gerade.
- **Seitenarm nicht mitnehmen** (ab alpha.7): Kanten in der Verlängerung zählen erst ab `WEITER_AB_MM` (35 cm) hinter der Ecke. Direkt hinter der Ecke liegt der Anfang des Seitenarms; der bog den Weg zur Seite, und das Auto ist aus der rechten Schleife kommend fast abgebogen (Fahrten 22.12.). `WEITER_AB_MM = 0` ist wie bis alpha.6.
- **Einzelne ferne Punkte zählen nicht** (ab beta.1, seit beta.6 strenger): Kurz vor der Kreuzung enden die nahen Randlinien an den Ecken. Trifft das Suchfenster dann weit vorne einmal den Rand der Querspur, bestimmte dieser eine Punkt fast allein die Krümmung. Hinter einer Lücke von `FERN_LUECKE_ZEILEN` (3) Suchzeilen braucht eine Randlinie deshalb insgesamt mindestens `FERN_MIN_PUNKTE` (3) Punkte. 0 schaltet das ab.
- **Knick mit Hysterese** (ab alpha.5): Ein Knick liegt oft knapp an der Grenze und kam und ging von Bild zu Bild; dann sprang der Weg. Hatte das letzte Bild auf derselben Seite höchstens `KNICK_HALTEN_MM` (15 cm) daneben einen Knick, reicht jetzt das `KNICK_HALTEN`-Fache (0,7) von `KNICK_GRAD` und `KNICK_JE_M`. `KNICK_HALTEN = 1` schaltet das ab (wie bis alpha.4). In den alten Aufnahmen: Knick-Wechsel 984 → 871, Sprünge der Zielpunkte 1179 → 1146.
- Auf der offiziellen Strecke kommt man oft direkt aus einer engen Schleife (Innenradius ca. 20 cm) in die Kreuzung. Die Innenlinie der Schleife endet dann in einer Spitze an der Kreuzung (der „Tropfen“ in den Bildern).
- Die Striche der Start-/Ziellinie liegen quer in der Spurmitte. Sie dürfen nicht als Randlinie zählen (zu breit, Mittelpunkt weit neben den anderen, mit Gedächtnis außerhalb der Fenster).
- Später vielleicht ein Kreuzungs-Bit an den K64 (Protokoll nur zusammen mit `Schnittstelle_Kamera_K64.md` ändern).

## Einblick

- **OpenMV IDE:** Zeichnung (Kanten, Mittelpunkte, Bogen, Zielpunkte) und eine Statuszeile.
- **Terminal:** Grund für jedes „ungültig“, Rechenzeit.
- **Aufnahme auf der SD-Karte:** Bilder und `bilder.csv` mit dem Grund, damit der Betrachter am PC ([`../PC/Betrachter/`](../PC/Betrachter/)) alles zeigen kann. Dauert das Speichern eines Bildes länger als `AUFNAHME_STAU_MS` (120 ms), steht das in `kamera_log.txt`; aus geht die Aufnahme erst beim `AUFNAHME_STAU_ANZAHL`-ten (2.) Mal oder sofort über `AUFNAHME_STAU_HART_MS` (140 ms), damit eine langsame Karte das Fahren nicht stört (der K64 hält nach 150 ms ohne Kamera an). Bis alpha.4 ging sie schon beim ersten Mal aus. In allen bisherigen Aufnahmen dauerte das Speichern höchstens 42 ms.
- **K64-Status:** Kommt 0,5 s kein `$S` (der K64 sendet alle 100 ms), sind Gas und Lenkung unbekannt und das Gedächtnis bewegt sich nicht mehr. Ab alpha.5 steht das im Terminal und in `kamera_log.txt` („K64-Status fehlt seit 500 ms …“, danach „K64-Status wieder da“).
- **Störungen auf der UART:** Kommen über 300 Zeichen ohne Zeilenende, verwirft die Kamera ab alpha.5 nur alles vor dem letzten `$` (dort kann schon die nächste gute Zeile anfangen), nicht mehr alles.

## Dateien

| Datei | Inhalt |
|---|---|
| `main.py` | Kamera starten, Schleife, UART, LEDs, Aufnahme auf die SD-Karte, Zeichnen in der IDE |
| `kamera_app.py` | alles ohne Hardware: ein Bild auswerten, mit dem K64 reden (`$S`, `$P`, `$Q`), Statuszeile, Zeichnung. Benutzen auch die PC-Tests |
| `einstellungen.py` | alle Einstellwerte: Profile für den K64, Aufnahme, Anzeige, Auswertung |
| `protokoll.py` | Nachrichten an den K64 bauen und seine lesen (`Schnittstelle_Kamera_K64.md`, Version 2.2) |
| `spur.py` | ein Bild auswerten: Kantenbild → Kanten → Bogen, Gedächtnis mit Bewegung, Not-Halt |
| `kantenbild.py` | Kantenbild (Sobel) in den Suchzeilen: `sobel.mpy` oder unser Viper-Nachbau, Bit für Bit gleich |
| `kanten.py` | Kanten suchen: Startsuche wie 1.0, mit Gedächtnis in Fenstern (Viper mit Probe) |
| `bogen.py` | Kette je Randlinie, Knick (Kreuzung), Mittelpunkte, Kreisbogen, Weg der Spurmitte, Zielpunkte, Gründe |
| `boden.py`, `kamera_geometrie.py` | Bildpunkt ↔ Boden in mm, mit dem Einbauwinkel der Kamera (`KAMERA_SCHRAEG_GRAD`). `kamera_geometrie.py` wird aus `PC/Kalibrierung/kamera_auto.json` erzeugt (`PC/Kalibrierung/geometrie_erzeugen.py`), nicht von Hand ändern |
| `viper.py` | Viper-Funktionen übersetzen, mit Ersatz in Python und Startmeldung |

Teile stammen aus 1.0 und dem nie gefahrenen Entwurf 2.1 (Release `archiv-2026-12-18`), alles ist neu geprüft.

Nicht ins Repo: `sobel.mpy` und der Quelltext des anderen Teams (stehen in `.gitignore`).

## Regeln für den Code

- Es muss in MicroPython laufen: keine PC-Bibliotheken wie numpy. ulab ist erlaubt (steckt in der Kamera-Firmware).
- Rechenzeit zählt: Auf der Kamera ist MicroPython ca. 10- bis 20-mal langsamer als am PC, bei Rechnungen mit vielen Kommazahlen eher 30- bis 40-mal (jede neue Kommazahl braucht Speicher). Ziel: mindestens 30 Bilder pro Sekunde (1.0 schaffte mit Aufnahme 39–45). Messen am PC: Zeit und Speicher pro Bild unter MicroPython (`PC/Pruefstand/LIESMICH.md`).
- Viper (Maschinencode) läuft am PC mit 64 Bit, auf der Kamera mit 32 Bit: feste Zahlen unter 2^30, Produkte unter 2^31. Neue Viper-Teile erst mit Startmeldung und Schalter zum Abschalten auf die Kamera, denn eine hängende Viper-Schleife kann die IDE nicht anhalten.
- Zeichenbefehle der Firmware 5: Positionen immer als Tupel, z. B. `draw_line((x0, y0, x1, y1))`.
- Steckt eine SD-Karte, startet die Kamera die Dateien **von der Karte**. Beim Testen aus der IDE also Karte raus oder dort auch die neuen Dateien.
- Jede Änderung zuerst am PC prüfen ([`../PC/Pruefstand/`](../PC/Pruefstand/)).

## Werkzeuge (`werkzeuge/`)

Kleine Skripte für die OpenMV IDE, unverändert aus der Zeit vor 3.0:

| Datei | wofür |
|---|---|
| `scharfstellen.py` | Live-Bild mit Schärfewert zum Scharfstellen des Objektivs |
| `ausrichten.py` | Live-Bild mit Hilfslinien zum Einstellen des Kamerawinkels |
| `uart_test.py` | Verbindung zum K64: schickt einen Sinus-Versatz, zeigt den `$S`-Status |
| `uart_diagnose.py` | Fehlersuche, wenn die UART-Verbindung nicht geht |
| `uart_schleife.py` | Test nur mit der Kamera (P4 mit P5 verbinden) |
| `viper_test.py` | Firmware-Version, Viper, Zeit pro Bild |
| `kanten_tempo.py` | Tempo des Kantenbilds auf der Kamera: `sobel.mpy`, unser Viper-Nachbau, Python und die 1.0-Kantensuche bei 15, 30 und 60 Suchzeilen. Braucht `kantenbild.py`, `viper.py`, `einstellungen.py` und, wenn vorhanden, `sobel.mpy` auf der Kamera |
