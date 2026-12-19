"""Geometrie der Kamera am Auto (erzeugt von PC/Kalibrierung/geometrie_erzeugen.py, nicht von Hand aendern).

Kalibrierung: kamera_auto.json (2026-12-15)
Erzeugt: 2026-12-19
Koordinaten am Boden: x quer (+ rechts), y vor der Hinterachse, z nach oben, alles in mm.
Kamera: X_kamera = R (X_auto - C); Fischauge wie OpenCV: th = atan(r), th_d = th (1 + k1 th^2 + ...).
"""

BREITE, HOEHE = 320, 240
F = (178.473576, 178.473576)
MITTE = (139.406812, 119.500000)
K = (-0.119585821, 0.000000000, 0.000000000, 0.000000000)
C = (0.000, 150.000, 390.000)
R = (0.999994857, 0.002179328, 0.002353015, 0.003207202, -0.679507012, -0.733662003, 0.000000000, 0.733665776, -0.679510507)
