"""Teststrecke zum Ausdrucken: ein gerades Stueck NXP-Cup-Strecke aus A4-Blaettern (quer).

Spur 55 cm breit (aussen gemessen), Randlinien 2 cm schwarz, wie im Regelwerk.
Pro Reihe zwei Blaetter (links/rechts), die sich in der Mitte 1 cm ueberlappen.
Die Reihen ueberlappen sich ebenfalls 1 cm. 5 Reihen ergeben ca. 1 m Strecke.

    python teststrecke_a4.py            -> Teststrecke_A4.pdf (Anleitung + 10 Blaetter)
    python teststrecke_a4.py --reihen 4

Am PC getestet (03.12.): Mit dieser Anordnung erkennt main.py die Spur in der Simulation
richtig (gueltig, keine Kreuzung, Vorzeichen stimmen), auch mit 5-12 mm Luecken in den
Linien an den Blattraendern. Das Papier muss schon unter dem Auto anfangen.
Braucht reportlab (pip install reportlab).
"""
import argparse
import os

from reportlab.lib.colors import Color, black, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

# ------------------------------------------------------------------ Masse (mm)
SPUR = 550.0          # Spurbreite aussen (Regelwerk: 55 cm)
LINIE = 20.0          # Randlinie (Regelwerk: 2 cm)
UEBER_MITTE = 10.0    # Ueberlappung der beiden Blaetter einer Reihe
UEBER_REIHE = 10.0    # Ueberlappung der Reihen
BLATT_B, BLATT_H = 297.0, 210.0   # A4 quer
RAND_AUSSEN = (2 * BLATT_B - UEBER_MITTE - SPUR) / 2.0   # = 17 mm Papier aussen neben der Linie
LINIE_Y0, LINIE_Y1 = 2.0, BLATT_H - 2.0                  # den Rest schneidet der Drucker ab

GRAU = Color(0.55, 0.55, 0.55)
HELLGRAU = Color(0.8, 0.8, 0.8)


def schrift():
    """DejaVu fuer Pfeile und Umlaute, sonst Helvetica."""
    for pfad in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "C:/Windows/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"):
        if os.path.exists(pfad):
            pdfmetrics.registerFont(TTFont("Text", pfad))
            fett = pfad.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf").replace("arial.ttf", "arialbd.ttf")
            pdfmetrics.registerFont(TTFont("TextFett", fett if os.path.exists(fett) else pfad))
            return "Text", "TextFett", True
    return "Helvetica", "Helvetica-Bold", False


def blatt(c, reihe, reihen, seite, f, ff):
    """Ein Streckenblatt. Unten (y = 0) ist die Kante zum Auto hin, oben geht es weiter."""
    links = seite == "links"
    # Randlinie
    x0 = RAND_AUSSEN if links else BLATT_B - RAND_AUSSEN - LINIE
    c.setFillColor(black)
    c.rect(x0 * mm, LINIE_Y0 * mm, LINIE * mm, (LINIE_Y1 - LINIE_Y0) * mm, stroke=0, fill=1)

    # Beschriftung im Aussenrand (ausserhalb der Linie, die Kamera wertet dort nichts aus)
    xr = RAND_AUSSEN / 2.0 if links else BLATT_B - RAND_AUSSEN / 2.0
    c.saveState()
    c.translate(xr * mm, BLATT_H / 2.0 * mm)
    c.rotate(90)
    c.setFillColor(GRAU)
    c.setFont(ff, 9)
    c.drawCentredString(0, -1.2 * mm, "Reihe %d  \u00b7  %s  \u00b7  \u2191 Fahrtrichtung \u2191" % (reihe, seite))
    c.restoreState()

    # Strich im Aussenrand: bis hierhin kommt die naechste Reihe (1 cm Ueberlappung)
    if reihe < reihen:
        y = (BLATT_H - UEBER_REIHE) * mm
        xa, xb = (5.0, RAND_AUSSEN - 1.0) if links else (BLATT_B - RAND_AUSSEN + 1.0, BLATT_B - 5.0)
        c.setStrokeColor(black)
        c.setLineWidth(0.5 * mm)
        c.line(xa * mm, y, xb * mm, y)

    # Rechtes Blatt: Striche, bis wohin das linke Blatt darauf kommt (wird beim Legen verdeckt)
    if not links:
        c.setStrokeColor(GRAU)
        c.setLineWidth(0.3 * mm)
        for ya, yb in ((14.0, 26.0), (BLATT_H - UEBER_REIHE - 26.0, BLATT_H - UEBER_REIHE - 14.0)):
            c.line(UEBER_MITTE * mm, ya * mm, UEBER_MITTE * mm, yb * mm)
        c.saveState()
        c.translate(UEBER_MITTE / 2.0 * mm, BLATT_H / 2.0 * mm)
        c.rotate(90)
        c.setFillColor(HELLGRAU)
        c.setFont(f, 6)
        c.drawCentredString(0, -0.8 * mm, "linkes Blatt hier darauf legen, Kante an die Striche")
        c.restoreState()


def anleitung(c, reihen, f, ff, pfeile):
    W, H = BLATT_B, BLATT_H
    pf = "\u2192" if pfeile else "->"
    c.setFillColor(black)
    c.setFont(ff, 16)
    c.drawString(15 * mm, (H - 18) * mm, "Teststrecke zum Ausdrucken \u2013 gerade, 55 cm breit")
    c.setFont(f, 9.5)
    c.drawString(15 * mm, (H - 25) * mm,
                 "Für den Richtungstest (LENKTEST) und zum Einstellen von X_MITTE. "
                 "%d Blätter A4 quer, ergibt ca. %.0f cm Strecke." % (2 * reihen,
                                                                     (reihen * (BLATT_H - UEBER_REIHE) + UEBER_REIHE) / 10.0))

    abschnitte = [
        ("Drucken", [
            "Seiten 2\u2013%d drucken, Größe: \u201eTatsächliche Größe\u201c bzw. 100 %%" % (2 * reihen + 1),
            "(nicht \u201eAn Seite anpassen\u201c). Kontrolle: Der Balken unten ist 10 cm lang,",
            "die schwarzen Linien sind 2 cm breit. Ein paar Millimeter Abweichung sind egal.",
        ]),
        ("Legen (Bild rechts)", [
            "1. Pro Reihe zuerst das rechte Blatt hinlegen. Das linke Blatt darauf, seine Kante",
            "   an die grauen Striche am linken Rand des rechten Blatts (1 cm Überlappung).",
            "   Dann sind die Linien außen 55 cm auseinander.",
            "2. Reihe 1 liegt am Auto. Reihe 2 ca. 1 cm über Reihe 1 legen (schwarzer Strich",
            "   außen am Rand), dann Reihe 3 usw.",
            "3. Zwischen den Linien darf nirgends Boden durchschauen. Kleine weiße Lücken in",
            "   den Linien an den Blatträndern sind in Ordnung.",
            "4. Festkleben nur außen neben den Linien. Glänzendes Klebeband zwischen den",
            "   Linien kann die Kamera stören. Licht von oben, keine harten Schatten.",
        ]),
        ("Auto hinstellen", [
            "Hinterräder auf den Anfang von Reihe 1: Das Papier muss schon unter dem Auto",
            "anfangen. Mittig: links und rechts gleich weit vom Rad zur Linie (je ca. 17 cm).",
        ]),
        ("Testen (Kamera mit main.py, K64 auf LENKTEST, Fahrtregler ab)", [
            "Auto zur rechten Linie schieben oder nach rechts drehen %s Räder lenken nach links," % pf,
            "von hinten gesehen (zurück zur Mitte). Zur linken Linie: nach rechts.",
            "Auto genau mittig und gerade: nah/mitte/fern der $L-Zeile zwischen \u221250 und +50.",
            "Sonst X_MITTE in main.py ändern (1 Pixel \u2248 10): positiv %s größer, negativ %s kleiner." % (pf, pf),
            "Werden die Zahlen nach fern hin deutlich größer, ist die Kamera verdreht.",
        ]),
    ]
    y = H - 36
    for titel, zeilen in abschnitte:
        c.setFont(ff, 10.5)
        c.drawString(15 * mm, y * mm, titel)
        y -= 5.2
        c.setFont(f, 9)
        for z in zeilen:
            c.drawString(17 * mm, y * mm, z)
            y -= 4.4
        y -= 2.5

    # Kontrollbalken 10 cm
    yb = 14.0
    c.setFillColor(black)
    c.rect(15 * mm, yb * mm, 100 * mm, 3 * mm, stroke=0, fill=1)
    c.setStrokeColor(black)
    c.setLineWidth(0.3 * mm)
    for i in range(11):
        h = 3.0 if i % 5 == 0 else 1.8
        c.line((15 + 10 * i) * mm, (yb - h) * mm, (15 + 10 * i) * mm, yb * mm)
    c.setFont(f, 8.5)
    c.drawString(118 * mm, (yb + 0.3) * mm, "genau 10 cm, wenn richtig gedruckt")

    # Legeplan rechts (verkleinert)
    s = 0.105                       # Massstab des Bildes
    breite = 2 * BLATT_B - UEBER_MITTE
    laenge = reihen * (BLATT_H - UEBER_REIHE) + UEBER_REIHE
    x_mitte = W - 15 - breite * s / 2.0
    y_unten = 32.0
    xl = x_mitte - breite * s / 2.0
    c.setLineWidth(0.25 * mm)
    for r in range(reihen):
        yr = y_unten + r * (BLATT_H - UEBER_REIHE) * s
        for seite in ("rechts", "links"):    # rechts zuerst, links liegt oben
            xs = xl + (BLATT_B - UEBER_MITTE) * s if seite == "rechts" else xl
            c.setFillColor(white)
            c.setStrokeColor(GRAU)
            c.rect(xs * mm, yr * mm, BLATT_B * s * mm, BLATT_H * s * mm, stroke=1, fill=1)
            x0 = xs + (RAND_AUSSEN if seite == "links" else BLATT_B - RAND_AUSSEN - LINIE) * s
            c.setFillColor(black)
            c.rect(x0 * mm, (yr + LINIE_Y0 * s) * mm, LINIE * s * mm, (LINIE_Y1 - LINIE_Y0) * s * mm,
                   stroke=0, fill=1)
        c.setFillColor(GRAU)
        c.setFont(f, 7)
        c.drawRightString((xl - 1.5) * mm, (yr + BLATT_H * s / 2.0 - 1) * mm, "Reihe %d" % (r + 1))
    # Auto (Draufsicht, grob): Hinterachse am Anfang von Reihe 1
    rad, spur_v, laenge_auto, breite_auto = 210.0, 145.0, 380.0, 190.0
    ha = y_unten
    c.setFillColor(Color(0.2, 0.35, 0.75))
    c.setStrokeColor(Color(0.2, 0.35, 0.75))
    c.rect((x_mitte - breite_auto * s / 2) * mm, (ha - 80 * s) * mm, breite_auto * s * mm,
           laenge_auto * s * mm, stroke=1, fill=0)
    for ya in (ha, ha + rad * s):
        for sx in (-1, 1):
            c.rect((x_mitte + sx * spur_v * s / 2 - 12 * s) * mm, (ya - 26 * s) * mm, 25 * s * mm, 53 * s * mm,
                   stroke=0, fill=1)
    c.setFont(f, 7)
    c.drawCentredString(x_mitte * mm, (ha - 80 * s - 4) * mm, "Auto: Hinterräder am Anfang von Reihe 1")
    # Pfeil Fahrtrichtung
    c.setStrokeColor(black)
    c.setFillColor(black)
    xp = xl + breite * s + 4
    c.setLineWidth(0.4 * mm)
    c.line(xp * mm, (y_unten + 10) * mm, xp * mm, (y_unten + laenge * s - 8) * mm)
    p = c.beginPath()
    p.moveTo((xp - 1.6) * mm, (y_unten + laenge * s - 10) * mm)
    p.lineTo((xp + 1.6) * mm, (y_unten + laenge * s - 10) * mm)
    p.lineTo(xp * mm, (y_unten + laenge * s - 6) * mm)
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.saveState()
    c.translate((xp + 2.8) * mm, (y_unten + laenge * s / 2) * mm)
    c.rotate(90)
    c.setFont(f, 7)
    c.drawCentredString(0, 0, "Fahrtrichtung")
    c.restoreState()
    # Masslinie 55 cm
    xa = xl + RAND_AUSSEN * s
    xb = xa + SPUR * s
    yt = y_unten + laenge * s + 3
    c.setLineWidth(0.25 * mm)
    c.line(xa * mm, yt * mm, xb * mm, yt * mm)
    c.line(xa * mm, (yt - 1.2) * mm, xa * mm, (yt + 1.2) * mm)
    c.line(xb * mm, (yt - 1.2) * mm, xb * mm, (yt + 1.2) * mm)
    c.setFont(f, 7.5)
    c.drawCentredString(((xa + xb) / 2) * mm, (yt + 1.5) * mm, "55 cm (außen)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reihen", type=int, default=5)
    ap.add_argument("--ausgabe", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                      "Teststrecke_A4.pdf"))
    a = ap.parse_args()
    f, ff, pfeile = schrift()
    c = canvas.Canvas(a.ausgabe, pagesize=landscape(A4))
    c.setTitle("NXP Cup Teststrecke A4 (gerade, 55 cm)")
    c.setAuthor("autonomes-fahren")
    anleitung(c, a.reihen, f, ff, pfeile)
    c.showPage()
    for r in range(1, a.reihen + 1):
        for seite in ("links", "rechts"):
            blatt(c, r, a.reihen, seite, f, ff)
            c.showPage()
    c.save()
    print("geschrieben:", a.ausgabe, "(%d Seiten)" % (1 + 2 * a.reihen))


if __name__ == "__main__":
    main()
