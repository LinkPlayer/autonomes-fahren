"""Einstellwerte des Kamera-Programms 3.0 an einer Stelle.

Noch im Aufbau (19.12.2026): bisher nur, was das Kantenbild und das Messskript brauchen. Spaeter kommen hier dazu:
Suchzeilen, Bogen, Not-Halt, Aufnahme und die Werte fuer den K64 (Doku/Notizen.md, 19.12.).
"""

# --- Viper (Maschinencode) -----------------------------------------------------------------------------------------
# Haengt eine Viper-Schleife auf der Kamera, kann die IDE sie nicht anhalten. Dann hier abschalten.
VIPER = True          # False: alles in Python (gleiches Ergebnis, viel langsamer)
VIPER_AUS = ()        # einzelne Viper-Funktionen abschalten, z. B. ("sobel",)
MELDEN = True         # beim Start ins Terminal schreiben, welcher Weg gewaehlt wurde

# --- Kantenbild (Sobel) --------------------------------------------------------------------------------------------
# Kante, wenn |gx| + |gy| >= SOBEL_SCHWELLE (0 ... 2040). Ein Helligkeitssprung von d Graustufen quer zur Zeile gibt
# g = 4 d, Schwelle 200 heisst also: Sprung ab 50 Graustufen.
SOBEL_SCHWELLE = 200
# Weg fuers Kantenbild: None = automatisch (sobel.mpy, wenn es da ist und die Probe besteht, sonst Viper).
# Zum Vergleichen fest einstellbar: "sobel.mpy", "viper", "python" (am PC auch "numpy").
SOBEL_WEG = None

# --- Suchzeilen und Kanten ------------------------------------------------------------------------------------------
Y_UNTEN = 230         # unterste Suchzeile (Bildzeile, direkt vor dem Auto)
Y_OBEN = 36           # oberste Suchzeile (weit voraus, wie 1.0)
ZEILEN_ANZAHL = 30    # so viele Suchzeilen, gleichmaessig verteilt (Doku/Notizen.md: einstellbar, Pruefstand entscheidet)
X_AUTO = 148          # Bildspalte der Fahrzeugmitte unten im Bild (von 1.0: Mitte von Stossstange und Vorderraedern)
AUTO_OBEN = 165       # ab dieser Bildzeile ist unten das eigene Auto im Bild ...
AUTO_L, AUTO_R = 95, 212   # ... zwischen diesen Spalten (dort nicht suchen, wie 1.0)
KANTE_HELLER = 40     # Spurseite muss heller sein als die Linienseite (Summe von je 2 Pixeln, also im Mittel 20 Graustufen)
FENSTER_MM = 70       # mit Gedaechtnis: so weit (quer, mm) links und rechts der Vorhersage suchen

# --- Mittelpunkte und Bogen -----------------------------------------------------------------------------------------
HALB_MM = 255.0       # halbe Spurbreite: Innenkante der Linie bis Spurmitte (51 cm zwischen den Innenkanten)
SPRUNG_MM = 60.0      # Kette einer Randlinie: Nachbarpunkt hoechstens (SPRUNG_MM + SPRUNG_JE_M * y) je Zeile weiter
SPRUNG_JE_M = 150.0
MIN_PUNKTE = 5        # weniger Mittelpunkte: ungueltig
AUSREISSER_MM = 40.0  # Mittelpunkte weiter weg vom Bogen fliegen raus
NAH_GEWICHT_M = 0.8   # Gewicht eines Mittelpunkts: 1 / (1 + (y / NAH_GEWICHT_M)^2), nahe Punkte zaehlen mehr
ZIEL_MM = (260.0, 390.0, 600.0)   # Zielpunkte nah / mitte / fern: Abstand von der Hinterachse
R_MIN_M = 0.30        # engere Kurve (Radius der Spurmitte) ist nicht moeglich: ungueltig (offiziell ca. 0,47 m)
KNICK_GRAD = 30.0     # Knick in einer Randlinie (Kreuzung): Richtung aendert sich um mehr als so viel ...
KNICK_JE_M = 12.0     # ... und schneller als so viel pro Meter (1/m). Engste offizielle Linie: ca. 5 pro Meter.

# --- Gedaechtnis, Bewegung, Not-Halt --------------------------------------------------------------------------------
# Bewegung des Autos zwischen zwei Bildern (fuer das Gedaechtnis). Gemessen aus der Bewegung des Bodens in den
# Aufnahmen vom 17./18.12. (Median, PC/Simulation/nxpsim/analyse.py); genauer spaeter mit der MESSFAHRT.
# Nach Umbauten an Lenkung oder Antrieb neu messen.
TEMPO_TABELLE = ((1000, 0.0), (1030, 0.0), (1063, 170.0), (1103, 360.0))   # Gas-Puls (us) -> Tempo (mm/s)
LENK_TABELLE = ((980, 3.21), (1111, 1.78), (1201, 1.03), (1269, 0.56), (1320, 0.17), (1355, 0.05), (1440, 0.0),
                (1505, -0.59), (1596, -1.41), (1740, -2.50))           # Servo-Puls (us) -> Kruemmung (1/m, + rechts)
SERVO_VERZUG_MS = 80  # die Drehung folgt dem Servo-Wert im $S-Status ca. so viel spaeter
GEDAECHTNIS_MS = 1000 # Gedaechtnis gilt hoechstens so lange ohne passende Kanten (auch im Stand)
NOTHALT_MM = 450.0    # so weit ohne passende Kanten (nur Gedaechtnis) -> ungueltig, der K64 haelt nach 300 ms
VORHERSAGE_MM = 1600.0    # so weit voraus merken (dahinter gerade weiter, wenn nichts gesehen)
