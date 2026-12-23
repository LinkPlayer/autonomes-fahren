# Hardware (Stand 23.12.2026)

Gemessene und geklärte Werte. Wie man das Board flasht, kalibriert und bedient: [`../K64/ANLEITUNG_K64.md`](../K64/ANLEITUNG_K64.md).

## Teile

| Bereich | Teil | Werte und Hinweise |
|---|---|---|
| Chassis | Carten M210R (NBA101), 1:10, M-Chassis, Allrad | Radstand 210 mm, Spur vorn 145 / hinten 141 mm (Radmitte), Rad 53 × 25 mm |
| Lenkservo | AGF-RC B45BHL V2, digital, 0,065 s/60°, 18 kg, 4,8–8,4 V | an **J7** (Servo1), 50 Hz. Kalibriert 03.12.: Mitte **1355 µs**, Grenzen **1740 µs links / 980 µs rechts**, knapp vor den mechanischen Anschlägen (1780 / 930). **Größere Pulse = links.** |
| Lenkung | | max. Einschlag ca. **35° je Seite** (Geodreieck, 30.11.), ca. 12 µs pro Grad (geschätzt). Spiel ca. 3 mm am Reifen (ca. 6° gesamt), Dylan findet die Lenkung „sehr locker“. **Gemessen beim Fahren (22.12., 22 Runden bei ca. 0,5 m/s):** geradeaus fährt das Auto bei ca. **1400 µs** (nicht 1355). Kurvenradius der Bahn: 1060 µs 0,43 m rechts, 1200 µs 0,93 m rechts, 1560 µs 0,95 m links, 1680 µs 0,53 m links. **Voll links (1740 µs): ca. 0,43–0,44 m Radius** (22.12. abends, je Fahrt 8–14 s voll links), die Schleifen der Strecke haben 0,45 m: Links fährt das Auto also fast am Anschlag, rechts ist noch Luft. Bei mehr Tempo wird der Kreis etwas größer (1,0 m/s: 0,45 m). Voll rechts (980 µs): ca. 0,37 m. **Warum links weniger geht (Dylans Videos, 22.12.):** Die Lenkung in der Mitte (unter der Carbonplatte) geht nach beiden Seiten gleich weit, aber die **linke Spurstange war 2–3 mm länger als die rechte**. Die Räder zeigten deshalb schon in Mittelstellung ca. 3° nach rechts. Abhilfe: links 1 Umdrehung kürzer, rechts 1 länger (M3-Spannschrauben, ca. 1 mm bzw. 40 µs je Umdrehung; außen Linksgewinde, innen Rechtsgewinde, aus dem Video gemessen; Ersatzteil Carten NBA208), dann geradeaus bei ca. 1360 µs und links ca. 0,40–0,43 m (erwartet). **Verstellt am 22.12. abends**, aus dem Video: Stangen fast gleich lang (Unterschied 0,5 statt 2,4 mm), geradeaus bei ca. 1353 µs, voll links 29°, voll rechts 33° (vorher 25° / 37°). **Beim Fahren gemessen (23.12., `auto_027` … `auto_029`):** geradeaus bei 1360 µs, voll links 0,42 m Radius (bei 1,1 m/s; 0,43 m bei 1,25 m/s), voll rechts 0,42 m (1,0 m/s), 0,43 m (1,15 m/s), 0,44–0,45 m (1,35 m/s). Beide Seiten sind jetzt also fast gleich, und mit Gas 190 ist rechts der volle Einschlag gerade so eng wie die Schleifen. In 5 von 17 Fahrten standen die Räder bei gleichem Puls 2–3° weiter rechts (auch im Kamerabild zu sehen), dann reichte voll links nur für 0,48–0,51 m. Verdacht: der lose Balancer-Stecker des Akkus, der unter der linken Spurstange lag, zusammen mit dem Spiel. |
| Antrieb | Pichler Boost 18S + **Pulsar B-30** | an **J8** (Servo2). **Flugregler:** 1000 µs = Motor aus, längere Pulse = Gas vorwärts, kein Rückwärts, keine Bremse. Er wird nur scharf, wenn er beim Einschalten 1000 µs sieht. Räder drehen ab ca. 1060 µs (in der Luft, 04.12.), gefahren am 18.12. mit 1063–1103 µs. **Tempo** (22.12., im Mittel über eine Runde): **1070 µs 0,52 m/s, 1080 µs 0,585, 1100 µs 0,725, 1120 µs 0,87, 1140 µs 1,0, 1150 µs 1,07 m/s**, am 23.12. 1150 µs 1,06, 1170 µs 1,16, 1190 µs 1,26, 1210 µs 1,40, 1230 µs 1,47 m/s (je nach Ladung des Akkus ein paar Prozent mehr oder weniger). **Anhalten (22.12., 6 Fahrten):** Gas von 1140/1150 auf 1062 µs, dann aus: vom Langsamwerden bis zum Stand 1,1–1,2 m; nach „Motor aus“ steht das Auto bei ca. 0,45 m/s nach ca. 0,15 s, also nach wenigen Zentimetern (geschätzt 3–5 cm). **Rote Ader nicht an J8.** BEC des Reglers: 5,15 V. |
| Akku | LiPo 3S, 3000 mAh, XT60 | Zwischen Akku und Board sitzt ein **Spannungswandler (7,3 V)**. Der K64 misst nur diese 7,3 V, nicht den Akku. Akkuspannung am Display des Wandlers ablesen (3S nicht unter ca. 9 V). |
| Hauptboard | RDDRONE-CUPK64 (NXP Cup MainBoard V2.0 HE-ARC, K64F, Cortex-M4) | Flashen nur mit **J-Link EDU mini an J13** (USB kann nicht flashen). **J7/J8 Pin 2 führen die Spannung von J2** (über 1 Ω): bei uns 7,3 V vom Wandler, ohne Wandler die volle Akkuspannung. Kein 5-V-Ausgang: J1/J4/J5/J6 = 3,3 V, J9/J10 = geschaltete Akkuspannung (nie für die Kamera). Kein Not-Aus-Schalter, nur ein Kippschalter für die Versorgung. |
| Kamera | OpenMV Cam RT1062, OV5640, Ultra-Weitwinkel M12 1,7 mm | Firmware **5.0.1** (MicroPython 1.28, Kamera-Modul `csi`, ulab 6.12 mit 4 Dimensionen). UART1: **P4 = TX → J12 Pin 4**, **P5 = RX ← J12 Pin 5**, GND an J12 Pin 1. Versorgung über USB oder VIN (5 V), nie beides gleichzeitig. SD-Karte Lexar 32 GB (Start nach 4,6 s). |
| Kameramast | Carbon-Vierkantrohr 8 × 8 / 7 × 7 mm, 329 mm lang | gemessen 8,02 / 6,92 mm |
| auf dem Board | Gyro **U27 FXAS21002C** (I2C0, 0x20), Beschleunigung/Kompass **U5 FXOS8700CQ** (I2C0, 0x1E) | beide bestückt, in der Firmware noch nicht benutzt. Welche Pins: im Schaltplan nachsehen (Dylan), nicht durch Ausprobieren. |
| später | 2× Hall SS443R (Tempo), VL53L1X ToF (Würfel), IMU SEN0142, PIM453 | Hall wird erst spät montiert. Bis dahin Tempo aus dem Kamerabild. |
| Bedienung | Potis, DIP-Schalter, Taster, I2C-Display, NeoPixel, HC-06 | HC-06 (Funk) nur beim Testen, im Rennen ist Funk verboten |

## Fahrverhalten (gemessen 22. und 23.12.)

- **Haftung der Reifen (23.12. abends, Gas 150 bis 230):** quer höchstens ca. **3,3–3,7 m/s² in Linkskurven, 3,8–4,2 m/s² in Rechtskurven** (Zimmerboden, Streckenteile zu Hause). In den Schleifen (45 cm Radius) sind das **ca. 1,25 m/s links und 1,35 m/s rechts**. Ist er schneller, rutscht er über die Vorderräder nach außen, auch bei vollem Einschlag; so kam er mit Gas 230 zweimal von der Strecke ab. Bei vollem Einschlag fährt er **links und rechts gleich enge Kreise** (Gas 210: 46 cm Radius, 23.12.), rechts dabei etwas schneller. Neue oder saubere Reifen und ein anderer Boden ändern den Wert: dann neu messen (`HAFT_QUER` in `Kamera/einstellungen.py`, `vorn_…` / `hinten_…` in `PC/Pruefstand/regelkreis.py`).
- **Schräglauf:** In den Schleifen steht das Auto ca. 10° schräg zur Fahrtrichtung (bis 1,07 m/s 12–16°). Es dreht sich deshalb nicht um die Hinterachse, sondern um einen Punkt ca. 10 cm davor.
- **Tempo folgt dem Gas in ca. 0,24 s** (23.12.), dazu kommt beim Gasgeben die Rampe der Firmware.
- **Verzögerung:** Vom Bild, bis das Auto wirklich dreht, vergehen ca. **0,16 s** (Kamera rechnet, UART, Servo, Reifen). Bei 0,5 m/s fährt es in der Zeit ca. 8 cm.
- **Bremsen durch weniger Gas** (23.12., 6 Fahrten): Fällt das Gas von 1150–1190 auf 1062 µs, wird es in 0,3 s von 1,2 auf 0,5 m/s langsamer, das sind 2,5–3 m/s². Der Regler hat keine eigene Bremse, vermutlich bremst der Motor mit. Anfahren mit bis zu 2,4 m/s², begrenzt durch die Gas-Rampe der Firmware.
- **Einschlag beim Fahren** (23.12., Räder in den Kamerabildern gemessen, gegen Geradeausfahrt): voll links ca. 35°, voll rechts ca. 31°. Im Stand stehen die Räder schon ein paar Grad nach links, deshalb sieht der Ausschlag nach links dort kleiner aus (28° gegen 38°).
- Gemessen aus den Aufnahmen `auto_017` bis `auto_034` mit `PC/Pruefstand/streckenplan.py`. Nach Umbauten an Lenkung, Antrieb oder Reifen neu messen.

## Kamera am Auto

- **Einbaulage (15.12., Lineal):** vorderer Mittelpunkt der Linse ca. **39 cm über dem Boden**, ca. **15 cm vor der Hinterachse**. Aus den Aufnahmen: Neigung 42,8°, Roll −0,2°. Datei: [`../PC/Kalibrierung/kamera_auto.json`](../PC/Kalibrierung/kamera_auto.json).
- **Die Kamera schaut etwas nach links** (gemessen 22.12. auf der Acht): Geradeaus fährt das Auto ca. **4,5° rechts** neben der Blickrichtung der Kamera. Das Kamera-Programm rechnet es heraus (`KAMERA_SCHRAEG_GRAD`). **Kamera nicht drehen;** wird sie neu befestigt, den Winkel neu messen (`PC/Pruefstand/streckenplan.py`).
- Die Kamera sieht ca. 0,3 bis 1,5 m vor sich. **In engen Kurven weniger** (gemessen 23.12., entlang der Spur): links ca. 0,9 m, rechts ca. 1,3 m. Das Programm nutzt davon ca. 0,7 m ([`Ideallinie.md`](Ideallinie.md)).
- **Belichtung ca. 20 ms** (22.12. abends bei Zimmerlicht, aus der Unschärfe der Kanten geschätzt; die Kamera stellt sie selbst ein).
- **Scharf gestellt auf ca. 50 cm.** Danach nicht mehr am Objektiv drehen, sonst stimmt die Linse nicht mehr. Unsere RT1062 hat keine Madenschraube: Objektiv mit Konterring M12 × 0,5 oder einem Tropfen Nagellack sichern.
- **Reihenfolge beim Einschalten:** erst die Kamera (USB), dann den K64. Ausschalten umgekehrt. Sonst versorgt der K64 die Kamera über die Datenleitung mit.

## Notfall: Kamera startet nicht mehr

Die RT1062 hat keinen DFU-Bootloader. So geht es (01.12. so gerettet):

1. IDE schließen, Kamera abziehen, alle Kabel zum Auto abziehen.
2. Jumper SBL ↔ 3,3 V stecken, dann erst einstecken.
3. In der IDE verbinden → „RT1062 SBL“.
4. Wenn es hakt: mehrmals neu anstecken, andere Datenkabel probieren.

## Sicherheit

- Der Pulsar B-30 ist ein Flugregler: **1000 µs = aus**. 1500 µs wären schon halbes Gas, nie als Stillstand nehmen.
- Beim Flashen den **Regler-Stecker an J8 abziehen** (ein anderes Programm könnte 1500 µs ausgeben).
- Motortests nur mit **Rädern in der Luft**. **DIP1** ist die Motorfreigabe.
- Der K64 hält an (Not-Stopp), wenn 150 ms keine gültige Kamera-Nachricht kommt oder 300 ms keine Linie gemeldet wird, außerdem bei Taster, DIP1 aus und Moduswechsel.
