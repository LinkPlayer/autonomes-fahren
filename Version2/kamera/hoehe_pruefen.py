# hoehe_pruefen.py - Kamerahoehe und Abstand zur Hinterachse mit zwei Klebebaendern pruefen (OpenMV IDE)
#
# Wozu: Die Geometrie von 2.0 haengt stark an der Kamerahoehe. In der Simulation faehrt 2.0 in der Acht raus, wenn
# die Kamera 2 cm hoeher ist als eingetragen. Aus den Aufnahmen allein laesst sich die Hoehe nicht bestimmen (eine
# gerade Spur sieht bei 38 cm und 40 cm Hoehe gleich aus, nur mit anderer Neigung). Zwei Baender in bekanntem
# Abstand legen sie fest, genauer als ein Lineal an der Linse.
#
# So geht es:
#   1. Auto auf ebenen, hellen Boden stellen, Raeder gerade. Regler-Stecker ab.
#   2. Zwei Streifen schwarzes Klebeband (mindestens 4 cm breit, ca. 40 cm lang, z. B. zwei Streifen nebeneinander)
#      quer vor das Auto legen, parallel zur
#      Hinterachse, mittig vor dem Auto. Abstand jeweils von der Hinterachse (Mitte der Radnabe, senkrecht auf den
#      Boden) bis zur NAHEN Kante des Bands (die Kante, die zum Auto zeigt). Vorschlag: 50 cm und 100 cm.
#   3. Die beiden Abstaende unten bei BAND_MM eintragen, das Skript in der IDE starten.
#   4. Im Terminal steht alle paar Sekunden: in welchen Bildzeilen die Kanten liegen und welche Hoehe und welcher
#      Abstand Linse - Hinterachse dazu passen. Die Linien im Bild zeigen, welche Kanten gefunden wurden (sie sollen
#      genau auf den nahen Kanten der Baender liegen).
#   5. Die Zeile mit "passt zu" an Claude schicken. Dann wird die Geometrie mit diesen Werten neu gerechnet.
#
# Die Tabelle unten (Bodenabstand je Bildzeile fuer mehrere Kamerahoehen) kommt aus den Aufnahmen vom 08.12.
# (Version2/geometrie/kalibrierung_aus_aufnahmen.py) und wird von Version2/geometrie/hoehe_pruefen_tabelle.py
# erzeugt. Wurde die Kamera seitdem verstellt (Halter, Neigung, Objektiv gedreht), stimmt sie nicht mehr.

import time

BAND_MM = (500.0, 1000.0)   # Hinterachse bis zur nahen Kante von Band 1 und Band 2, in mm (selbst messen!)
X_MITTE = 148               # Bildspalte der Fahrzeugmitte (wie in main.py)
SPALTEN = 20                # so viele Spalten links und rechts von X_MITTE werden gemittelt (Baender ca. 40 cm lang)
V_UNTEN = 160               # unterste benutzte Zeile (darunter sieht die Kamera das eigene Auto)
V_OBEN = 40                 # oberste benutzte Zeile
BILDER = 30                 # ueber so viele Bilder mitteln
BILD_DREHEN = False         # wie in main.py

# --- TABELLE ANFANG (erzeugt von Version2/geometrie/hoehe_pruefen_tabelle.py, nicht von Hand aendern) ---
HOEHEN = (340.0, 350.0, 360.0, 370.0, 380.0, 390.0, 400.0, 410.0, 420.0, 430.0)
ZEILE_0 = 36
ZEILE_SCHRITT = 2
ABSTAND = (
    (  # 340 mm
        1253, 1186, 1126, 1071, 1021, 974, 932, 892, 856, 822, 790, 760, 732, 706, 681, 658,
        635, 614, 594, 575, 557, 540, 523, 507, 492, 478, 464, 450, 437, 425, 413, 401,
        390, 379, 368, 358, 348, 338, 329, 320, 311, 302, 294, 285, 277, 269, 262, 254,
        247, 239, 232, 225, 218, 212, 205, 199, 192, 186, 180, 174, 168, 162, 156, 150,
        144, 139, 133, 128, 122, 117, 111, 106, 101, 96, 90, 85, 80, 80, 80, 80,
        80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80,
        80, 80,
    ),
    (  # 350 mm
        1291, 1224, 1163, 1107, 1056, 1010, 967, 927, 890, 855, 823, 792, 764, 737, 712, 688,
        666, 644, 624, 605, 586, 568, 552, 535, 520, 505, 491, 477, 464, 451, 439, 427,
        415, 404, 393, 383, 372, 362, 353, 343, 334, 325, 317, 308, 300, 292, 284, 276,
        269, 261, 254, 247, 240, 233, 226, 220, 213, 207, 200, 194, 188, 182, 176, 170,
        164, 158, 153, 147, 141, 136, 130, 125, 120, 114, 109, 104, 99, 93, 88, 83,
        80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80,
        80, 80,
    ),
    (  # 360 mm
        1333, 1265, 1203, 1147, 1096, 1048, 1005, 964, 926, 891, 858, 828, 799, 772, 746, 722,
        699, 677, 656, 636, 617, 599, 582, 566, 550, 534, 520, 506, 492, 479, 466, 454,
        442, 431, 420, 409, 399, 389, 379, 369, 360, 351, 342, 333, 325, 316, 308, 300,
        292, 285, 277, 270, 263, 256, 249, 242, 235, 229, 222, 216, 210, 203, 197, 191,
        185, 179, 174, 168, 162, 157, 151, 145, 140, 135, 129, 124, 119, 113, 108, 103,
        98, 92, 87, 82, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80,
        80, 80,
    ),
    (  # 370 mm
        1376, 1307, 1245, 1188, 1137, 1089, 1044, 1003, 965, 929, 896, 865, 835, 808, 782, 757,
        733, 711, 690, 670, 650, 632, 614, 597, 581, 566, 551, 536, 522, 509, 496, 484,
        471, 460, 448, 437, 427, 416, 406, 396, 387, 377, 368, 359, 350, 342, 334, 326,
        318, 310, 302, 295, 287, 280, 273, 266, 259, 252, 246, 239, 233, 226, 220, 214,
        208, 202, 196, 190, 184, 178, 173, 167, 161, 156, 150, 145, 140, 134, 129, 123,
        118, 113, 108, 102, 97, 92, 87, 82, 80, 80, 80, 80, 80, 80, 80, 80,
        80, 80,
    ),
    (  # 380 mm
        1418, 1350, 1287, 1230, 1178, 1130, 1085, 1044, 1005, 969, 935, 903, 873, 845, 819, 793,
        769, 747, 725, 704, 685, 666, 648, 631, 614, 598, 583, 568, 554, 540, 527, 514,
        502, 490, 478, 467, 456, 445, 435, 424, 415, 405, 396, 386, 378, 369, 360, 352,
        344, 336, 328, 320, 313, 305, 298, 291, 284, 277, 270, 263, 257, 250, 244, 238,
        231, 225, 219, 213, 207, 201, 195, 189, 184, 178, 172, 167, 161, 156, 150, 145,
        139, 134, 129, 123, 118, 113, 108, 102, 97, 92, 87, 81, 80, 80, 80, 80,
        80, 80,
    ),
    (  # 390 mm
        1441, 1374, 1313, 1257, 1206, 1158, 1114, 1072, 1034, 998, 964, 932, 903, 874, 848, 822,
        798, 775, 753, 733, 713, 694, 675, 658, 641, 625, 609, 594, 580, 566, 553, 540,
        527, 515, 503, 491, 480, 469, 459, 448, 438, 428, 419, 410, 400, 392, 383, 374,
        366, 358, 350, 342, 334, 327, 319, 312, 305, 298, 291, 284, 277, 270, 264, 257,
        251, 245, 238, 232, 226, 220, 214, 208, 202, 197, 191, 185, 180, 174, 168, 163,
        157, 152, 147, 141, 136, 130, 125, 120, 114, 109, 104, 98, 93, 88, 83, 80,
        80, 80,
    ),
    (  # 400 mm
        1471, 1405, 1344, 1289, 1238, 1190, 1146, 1105, 1067, 1031, 997, 965, 935, 907, 880, 854,
        830, 807, 785, 764, 744, 724, 706, 688, 671, 655, 639, 623, 609, 595, 581, 568,
        555, 542, 530, 518, 507, 496, 485, 474, 464, 454, 444, 435, 425, 416, 407, 399,
        390, 382, 374, 366, 358, 350, 342, 335, 328, 320, 313, 306, 299, 292, 286, 279,
        273, 266, 260, 254, 247, 241, 235, 229, 223, 217, 211, 206, 200, 194, 188, 183,
        177, 172, 166, 161, 155, 150, 144, 139, 133, 128, 123, 117, 112, 106, 101, 96,
        90, 85,
    ),
    (  # 410 mm
        1521, 1455, 1394, 1338, 1286, 1238, 1194, 1152, 1113, 1077, 1042, 1010, 979, 950, 923, 897,
        872, 848, 826, 804, 784, 764, 745, 727, 709, 692, 676, 660, 645, 631, 617, 603,
        590, 577, 564, 552, 541, 529, 518, 507, 497, 486, 476, 466, 457, 448, 438, 429,
        421, 412, 404, 395, 387, 379, 371, 364, 356, 349, 341, 334, 327, 320, 313, 306,
        300, 293, 287, 280, 274, 267, 261, 255, 249, 243, 237, 231, 225, 219, 213, 207,
        202, 196, 190, 185, 179, 174, 168, 162, 157, 151, 146, 140, 135, 129, 124, 118,
        113, 107,
    ),
    (  # 420 mm
        1534, 1470, 1411, 1357, 1306, 1259, 1216, 1175, 1136, 1100, 1066, 1034, 1004, 975, 948, 922,
        897, 873, 851, 829, 809, 789, 770, 751, 734, 717, 700, 685, 669, 655, 640, 627,
        613, 600, 588, 575, 563, 552, 540, 529, 519, 508, 498, 488, 478, 469, 460, 450,
        441, 433, 424, 416, 407, 399, 391, 384, 376, 368, 361, 353, 346, 339, 332, 325,
        318, 312, 305, 298, 292, 286, 279, 273, 267, 260, 254, 248, 242, 236, 230, 225,
        219, 213, 207, 202, 196, 190, 185, 179, 173, 168, 162, 157, 151, 146, 140, 134,
        129, 123,
    ),
    (  # 430 mm
        1598, 1533, 1473, 1418, 1367, 1319, 1274, 1232, 1193, 1156, 1121, 1088, 1057, 1028, 1000, 973,
        948, 923, 900, 878, 857, 836, 817, 798, 780, 762, 745, 729, 713, 698, 683, 669,
        655, 642, 629, 616, 604, 592, 580, 569, 558, 547, 536, 526, 516, 506, 496, 487,
        478, 469, 460, 451, 443, 434, 426, 418, 410, 402, 395, 387, 380, 372, 365, 358,
        351, 344, 337, 330, 323, 317, 310, 304, 297, 291, 285, 279, 272, 266, 260, 254,
        248, 242, 236, 230, 225, 219, 213, 207, 201, 196, 190, 184, 179, 173, 167, 162,
        156, 150,
    ),
)
TABELLE_ABSTAND_MM = 150.0      # Lage der Linse in der Tabelle von 2.0 (kamera_auto.json)
TABELLE_HOEHE_MM = 390.0
# --- TABELLE ENDE ---


def g_von(k, v):
    """Bodenabstand (mm ab dem Punkt unter der Linse) in Bildzeile v (Bruchteile erlaubt) fuer Hoehe HOEHEN[k]."""
    zeile = ABSTAND[k]
    x = (v - ZEILE_0) / ZEILE_SCHRITT
    j = int(x)
    if j < 0:
        j = 0
    if j > len(zeile) - 2:
        j = len(zeile) - 2
    f = x - j
    return zeile[j] + f * (zeile[j + 1] - zeile[j])


def schaetzen(v1, v2):
    """Hoehe und Abstand Linse - Hinterachse, bei denen die Kanten in den Zeilen v1 (nah) und v2 (fern) genau
    BAND_MM entfernt sind. Der Abstand zwischen den Baendern haengt nur an der Hoehe, die Lage dann am Abstand."""
    soll = BAND_MM[1] - BAND_MM[0]
    deltas = [g_von(k, v2) - g_von(k, v1) for k in range(len(HOEHEN))]
    for k in range(len(HOEHEN) - 1):
        a, b = deltas[k], deltas[k + 1]
        if a != b and (a - soll) * (b - soll) <= 0.0:
            t = (soll - a) / (b - a)
            h = HOEHEN[k] + t * (HOEHEN[k + 1] - HOEHEN[k])
            g1 = g_von(k, v1) + t * (g_von(k + 1, v1) - g_von(k, v1))
            return h, BAND_MM[0] - g1
    return None


def profil(buf, w):
    """Mittlere Helligkeit je Zeile um X_MITTE, von V_UNTEN nach oben."""
    p = []
    n = 2 * SPALTEN + 1
    for v in range(V_UNTEN, V_OBEN - 1, -1):
        s = 0
        i0 = v * w + X_MITTE - SPALTEN
        for i in range(i0, i0 + n):
            s += buf[i]
        p.append(s / n)
    return p


def kanten(p):
    """Zeilen (mit Bruchteil) der nahen Kante jedes dunklen Bands, von unten nach oben. Ein Band ist eine Folge von
    Zeilen, die deutlich dunkler als der Boden sind; die Kante liegt im Schwerpunkt des Helligkeitsabfalls davor (so
    stoert es nicht, wenn ein fernes, schmales Band unscharf und grau aussieht)."""
    hell = sorted(p)[int(0.8 * len(p))]
    erg = []
    i = 1
    while i < len(p):
        if p[i] < 0.85 * hell <= p[i - 1]:
            j = i
            m = p[i]
            while j < len(p) and p[j] < 0.85 * hell:
                if p[j] < m:
                    m = p[j]
                j += 1
            if m < 0.7 * hell:                          # tief genug: echtes Band, kein Rauschen
                # Schwerpunkt des Helligkeitsabfalls am Bandanfang: unabhaengig davon, wo die Kante zwischen zwei
                # Zeilen liegt (lineares Einsetzen zwischen zwei Zeilen haengt davon ab)
                k_min = i
                while k_min + 1 < j and p[k_min + 1] <= p[k_min]:
                    k_min += 1
                summe = gewicht = 0.0
                for k in range(max(1, i - 3), k_min + 1):
                    dk = p[k - 1] - p[k]
                    if dk > 0.0:
                        summe += (k - 0.5) * dk
                        gewicht += dk
                if gewicht > 0.0:
                    erg.append(V_UNTEN - summe / gewicht)
            i = j
        i += 1
    return erg


def median(a):
    b = sorted(a)
    n = len(b)
    return b[n // 2] if n % 2 else 0.5 * (b[n // 2 - 1] + b[n // 2])


def auswerten(z1, z2):
    """Text fuer das Terminal aus den Zeilen der beiden Kanten."""
    t = "Kanten in Zeile %.1f und %.1f." % (z1, z2)
    k_tab = None
    for k in range(len(HOEHEN)):
        if HOEHEN[k] == TABELLE_HOEHE_MM:
            k_tab = k
    if k_tab is not None:
        t += " Die Tabelle von 2.0 (%.0f mm hoch, %.0f mm vor der Hinterachse) sagt %.0f und %.0f mm, eingetragen sind %.0f und %.0f mm." % (
            TABELLE_HOEHE_MM, TABELLE_ABSTAND_MM, g_von(k_tab, z1) + TABELLE_ABSTAND_MM,
            g_von(k_tab, z2) + TABELLE_ABSTAND_MM, BAND_MM[0], BAND_MM[1])
    e = schaetzen(z1, z2)
    if e is None:
        t += " Keine Hoehe zwischen %.0f und %.0f mm passt (Baender richtig gemessen? Kamera verstellt?)" % (
            HOEHEN[0], HOEHEN[-1])
    else:
        t += " -> passt zu Hoehe %.0f mm, Linse %.0f mm vor der Hinterachse." % e
    return t


def kamera_start():
    try:
        import csi
        cam = csi.CSI()
        cam.reset()
        cam.pixformat(csi.GRAYSCALE)
        cam.framesize(csi.QVGA)
        if BILD_DREHEN:
            cam.vflip(True)
            cam.hmirror(True)
        cam.snapshot(time=1000)
        return cam.snapshot
    except ImportError:
        import sensor
        sensor.reset()
        sensor.set_pixformat(sensor.GRAYSCALE)
        sensor.set_framesize(sensor.QVGA)
        if BILD_DREHEN:
            sensor.set_vflip(True)
            sensor.set_hmirror(True)
        sensor.skip_frames(time=1000)
        return sensor.snapshot


def run(bilder_max=None):
    bild = kamera_start()
    z1s, z2s = [], []
    n = 0
    while bilder_max is None or n < bilder_max:
        n += 1
        img = bild()
        w = img.width()
        k = kanten(profil(img.bytearray(), w))
        for v in k[:2]:
            img.draw_line((X_MITTE - 40, int(v + 0.5), X_MITTE + 40, int(v + 0.5)), color=255, thickness=1)
        img.draw_line((X_MITTE - SPALTEN, V_UNTEN, X_MITTE + SPALTEN, V_UNTEN), color=255, thickness=1)
        img.draw_line((X_MITTE - SPALTEN, V_OBEN, X_MITTE + SPALTEN, V_OBEN), color=255, thickness=1)
        if len(k) >= 2:
            z1s.append(k[0])
            z2s.append(k[1])
        if n % BILDER == 0:
            if len(z1s) >= BILDER // 2:
                print(auswerten(median(z1s), median(z2s)))
            else:
                print("Nur in %d von %d Bildern zwei Kanten gefunden: Baender mittig vor das Auto, Licht gleichmaessig?"
                      % (len(z1s), BILDER))
            z1s, z2s = [], []
        time.sleep_ms(10)


if __name__ == "__main__":
    run()
