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
