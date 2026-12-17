# Erster Test von 2.0 auf dem Auto – Ablauf

Kurz und der Reihe nach. Wenn ein Schritt nicht passt: aufhören, Terminal-Ausgabe an Claude schicken, mit 1.0 weiterfahren.

**Vorher:** Branch `v2.0` holen. Alte `main.py` von der SD-Karte sichern. Alle `.py`-Dateien aus `Version2/auf_die_kamera` direkt auf die Karte kopieren, nichts umbenennen. Laufwerk auswerfen, Kamera neu starten. Die Board-Firmware bleibt, wie sie ist.

**Zurück zu 1.0, jederzeit:** `kamera_1.py` als `main.py` auf die Karte kopieren (oder die gesicherte alte `main.py`).

## 1. Auf dem Bock (Räder in der Luft, Regler-Stecker ab)

1. Auto so hinstellen, dass die Kamera auf die Strecke schaut. IDE verbinden, `main.py` von der Kamera öffnen, Start. `MODUS = "schatten"` ist eingestellt: 1.0 lenkt, 2.0 rechnet mit.
2. Erste Zeile im Terminal: `Version 2.0, MODUS schatten, Spurmodell mit ulab …`. Steht dort „reines Python (langsam)“, hier aufhören und die Zeile schicken.
3. Mit Bild in der IDE: Die gestrichelten Linien von 2.0 sollen auf den Kanten liegen, die Kreuze auf der Spurmitte. Auto etwas seitlich verschieben und drehen, dann sollen die Linien mitgehen.
4. Bild in der IDE ausschalten (Knopf „Ein“ über dem Bild). Im Terminal ablesen, in Zeilen mit „gezielt“: **Bilder/s** und **Rechenzeit pro Bild**. Ziel: mindestens etwa 20 Bilder/s. Ein paar Zeilen an Claude schicken.

## 2. Fahrt mit 1.0 und Aufnahme

Damit Claude 2.0 auf echten Bildern dieser Strecke nachrechnen kann:

1. `kamera_1.py` als `main.py` auf die Karte, darin `AUFNAHME = 4`.
2. Ohne USB starten und wie gewohnt ein paar Runden mit 1.0 fahren. Während der Aufnahme leuchtet die blaue LED.
3. Danach den Ordner `fahrten/auto_NNN` an Claude schicken. Wieder `AUFNAHME = 0` setzen.

## 3. Erste Fahrt mit 2.0

Nur wenn Schritt 1 gepasst hat (ulab, Linien auf den Kanten, etwa 20 Bilder/s oder mehr).

1. Die 2.0-Dateien wieder auf die Karte, in `main.py` `MODUS = "fahren"` setzen.
2. Mit der Firmware vom 08.12. abends (`POTI_LENKUNG`) ist das Tempo in FAHREN fest und langsam (`FAHR_GAS_FEST_US`). Poti 1 (Kp) in die Mitte stellen, das ist Kp 2,0, dafür sind die Zielpunkte von 2.0 ausgelegt. Poti 2 (Kd) wie zuletzt. Ist noch die ältere Firmware drauf (Poti 1 = Gas): Gas niedrig, wie bei den ersten 1.0-Fahrten.
3. Ohne USB starten, erst eine gerade Strecke, dann Kurven. LEDs: grün = 2.0 sieht die Spur, rot = keine Spur. Bei rot hält der K64 nach 0,3 s an.
4. Läuft es, ein zweites Mal mit Aufnahme fahren. Dafür in `kamera_1.py` `AUFNAHME = 4` setzen, die Datei bleibt unter diesem Namen. Die Aufnahme kostet etwas Rechenzeit.

## Was Claude danach braucht

- Terminal-Ausgabe (kopieren oder Foto) und `kamera_log.txt` von der Karte
- die Aufnahmen `fahrten/auto_NNN`
- kurz in Worten, was passiert ist (wo raus, wo gezuckt, wie schnell)
