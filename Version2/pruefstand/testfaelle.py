"""Testfaelle fuer den Pruefstand: echte Aufnahmen (offen nachgerechnet) und Simulationsszenarien.

Jede Stelle, an der 1.0 gescheitert ist und eine eigene Regel bekam, steht hier als Brennpunkt.
2.0 muss sie ohne eigene Regel schaffen. Die Aufnahmen liegen auf Dylans Laptop unter
C:\\Users\\dylan\\Auto\\Karte\\auto_NNN (im Repo sind sie zu gross).

Bildnummern = idx in bilder.csv (gespeichertes Bild; die Kamera speichert jedes 2. Bild).
"""

AUFNAHMEN = {
    "auto_002": "Acht, 08.12. vormittags, main_aufnahme vom 04.12. (ohne KANTE_FEST): erste Kreuzung knapp, zweite biegt rechts ab",
    "auto_003": "Acht, 08.12. mittags, erster Kreuzungsmodus: mehrere Runden, aber 'Anfaelle' (nah springt auf +1000)",
    "auto_004": "eigene Strecke mit 90-Grad-Kreuzung, 08.12. nachmittags: haelt jedes Mal auf der Kreuzung an, Kp ca. 3,4",
    "auto_005": "dieselbe Strecke, 08.12. abends: faehrt durch, zuckt oft, extrem an der Kreuzung, Kp ca. 1,9",
    "auto_006": "dieselbe Strecke, Kp ca. 1,3: am ruhigsten",
    "auto_007": "dieselbe Strecke, Kp ca. 1,45, nur 12 s",
    "auto_008": "dieselbe Strecke, Kp ca. 1,0: zuckt wieder mehr",
    "auto_009": "ZDD-Strecke 17.12., 1.0 faehrt (Firmware vom 08.12.), 107 s ohne Not-Stopp, Aufnahme ab Countdown",
    "auto_012": "Mattenstrecke (weisse Puzzlematten auf grauem Teppich, Rand dunkel, Breite wechselt stark), hochgeladen "
                "18.12., 1.0 faehrt: zwei Laeufe (72 s, 52 s), beide enden neben der Strecke mit Not-Stopp 'keine Linie'",
    # 18.12.2026, Mattenstrecke, 1.0 (auf der Karte auto_001 ... auto_007, hier umbenannt wegen gleicher Namen)
    "auto_1812_001": "18.12. Matten, 1.0, ESC 1063, 36 s, Not-Stopp 'keine Linie'",
    "auto_1812_002": "18.12. Matten, 1.0, ESC 1063, 157 s, Not-Stopp 'keine Linie'",
    "auto_1812_003": "18.12. Matten, 1.0, ESC 1063, 152 s und 7 s, beide Not-Stopp 'keine Linie'",
    "auto_1812_004": "18.12. Matten, 1.0, ESC 1063, 26 s und 100 s, Taster",
    "auto_1812_005": "18.12. Matten, 1.0, ESC 1079, 87 s, Taster",
    "auto_1812_006": "18.12. Matten, 1.0, ESC 1092, 10 s und 2 s, Taster",
    "auto_1812_007": "18.12. Matten, 1.0, ESC 1103, 83 s, Not-Stopp 'keine Linie': Lenkung abgegangen (Dylan), "
                     "am Ende ca. 3 s Vollanschlag links ohne Wirkung",
    "auto_1812_008": "18.12., andere Strecke als 001-007 (auf der Karte wieder auto_008), 1.0, ESC 1103, 84 s, "
                     "Aufnahme endet mitten in der Fahrt",
}

# (aufnahme, von, bis, art, was 1.0 dort falsch gemacht hat)
BRENNPUNKTE = [
    ("auto_005", 170, 215, "kreuzung", "90-Grad-Kreuzung 1: Einfahrt nah +250 (ferne Kante des Seitenarms), Ausfahrt voll rechts, dann voll links (Kette an fremder Kante)"),
    ("auto_005", 598, 634, "kreuzung", "90-Grad-Kreuzung 2: wie 1"),
    ("auto_005", 1030, 1070, "kreuzung", "90-Grad-Kreuzung 3: Einfahrt-Ruck auch nach dem Fix vom 08.12. noch da"),
    ("auto_005", 1450, 1485, "kreuzung", "90-Grad-Kreuzung 4"),
    ("auto_005", 368, 382, "kurve", "Linkskurve: mitte springt um ein Drittel (zwei Spurbreiten gemischt), jede Runde"),
    ("auto_005", 795, 808, "kurve", "Linkskurve, naechste Runde"),
    ("auto_005", 1166, 1178, "kurve", "Linkskurve"),
    ("auto_005", 1650, 1661, "kurve", "Linkskurve"),
    ("auto_005", 104, 116, "fern", "fern taucht wieder auf: Sprung ca. 700 -> 1450"),
    ("auto_005", 966, 976, "fern", "fern taucht wieder auf"),
    ("auto_005", 1118, 1128, "fern", "fern in der Linkskurve: -650 -> -1800"),
    ("auto_005", 86, 96, "nah", "Rechtskurve, wenige Zeilen: nah kippt von -100 auf +250"),
    ("auto_005", 946, 956, "nah", "wie oben, naechste Runde"),
    ("auto_004", 280, 300, "kreuzung", "Halt auf der Kreuzung (0,3 s ohne Spur -> Not-Stopp 4)"),
    ("auto_004", 545, 565, "kreuzung", "Halt auf der Kreuzung"),
    ("auto_004", 855, 870, "kreuzung", "Halt auf der Kreuzung"),
    ("auto_004", 116, 126, "fern", "Rechtskurve: Kette endet knapp unter fern, Sprung 400 -> 1400"),
    ("auto_004", 226, 238, "fern", "wie oben"),
    ("auto_006", 486, 500, "kreuzung", "Ausfahrt: falscher Arm am Bildrand als Vorhersage (Zwischenstand 08.12. -> ungueltig)"),
]

# Simulation: Strecken x Tempo, mit der echten Kamerageometrie und den Einstellungen des Autos
SIM_STRECKEN = ("oval", "kurs", "acht", "beispiel")
SIM_GAS = (0.25, 0.35, 0.45)
SIM_DAUER_S = 30.0
