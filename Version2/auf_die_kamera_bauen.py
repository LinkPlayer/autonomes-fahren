"""Baut den Ordner Version2/auf_die_kamera: alle Dateien fuer die Kamera, fertig umbenannt. Den Inhalt des Ordners
(nicht den Ordner selbst) auf die SD-Karte der Kamera kopieren.

Nach jeder Aenderung an einer der Quellen neu bauen: python Version2/auf_die_kamera_bauen.py
Pruefen, ob der Ordner aktuell ist (macht auch test_main_v2.py): python Version2/auf_die_kamera_bauen.py --pruefen
"""
import os
import shutil
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
ZIEL = os.path.join(HIER, "auf_die_kamera")
KAMERA_2 = os.path.join(HIER, "kamera")

# (Quelle, Name auf der Kamera)
DATEIEN = [
    (os.path.join(KAMERA_2, "main_v2.py"), "main.py"),
    (os.path.join(REPO, "Kamera", "OpenMV", "main.py"), "kamera_1.py"),
    (os.path.join(KAMERA_2, "v2.py"), "v2.py"),
    (os.path.join(KAMERA_2, "spurmodell.py"), "spurmodell.py"),
    (os.path.join(KAMERA_2, "kantensuche.py"), "kantensuche.py"),
    (os.path.join(KAMERA_2, "boden.py"), "boden.py"),
    (os.path.join(KAMERA_2, "geometrie_tabelle.py"), "geometrie_tabelle.py"),
    (os.path.join(KAMERA_2, "hoehe_pruefen.py"), "hoehe_pruefen.py"),
]

LIESMICH = """Version 2.0 fuer die Kamera (OpenMV RT1062)
==========================================

Erzeugt von Version2/auf_die_kamera_bauen.py, nicht von Hand aendern (ausser MODUS und AUFNAHME, siehe unten).

Kopieren
--------
1. Vorher die alte main.py von der SD-Karte sichern (z. B. auf dem PC als main_1_0_alt.py).
2. ALLE .py-Dateien aus diesem Ordner direkt auf die SD-Karte kopieren (nicht in einen Unterordner),
   vorhandene Dateien ersetzen. Die Kamera startet main.py, und die braucht alle anderen Dateien daneben.
3. SD-Karte am PC "auswerfen", dann erst abziehen.

  main.py               2.0 (Version2/kamera/main_v2.py)
  kamera_1.py           1.0 (Kamera/OpenMV/main.py), wird von main.py benutzt
  v2.py, spurmodell.py, kantensuche.py, boden.py, geometrie_tabelle.py   das Spurmodell von 2.0
  hoehe_pruefen.py      Werkzeug: Kamerahoehe mit zwei Klebebaendern bestimmen (nur aus der IDE starten)

Einstellen
----------
- main.py, ganz oben: MODUS = "schatten" (1.0 lenkt, 2.0 rechnet nur mit, zum Ausprobieren) oder "fahren" (2.0 lenkt).
- kamera_1.py: AUFNAHME = 4 nimmt jede Fahrt auf (K64 in FAHREN, ab dem Countdown bis 2 s nach dem Halt),
  1 = in FAHREN und LENKTEST. Aufgenommen wird nur ohne USB/IDE, dabei leuchtet die blaue LED dauerhaft.
  Die Bilder landen auf der SD-Karte im Ordner fahrten/auto_001, auto_002 ...; daran kann 1.0 und 2.0 am PC
  nachgerechnet werden (Simulation/auswertung.py, Version2/pruefstand/pruefe.py --aufnahmen ...).
  Am besten eine frisch formatierte, schnelle Karte. Fuer normale Fahrten wieder AUFNAHME = 0.

LEDs
----
- gruen = Spur gefunden, rot = keine Spur (wie bei 1.0). Leuchtet keine von beiden, laeuft das Programm nicht:
  mit der IDE verbinden und ins Terminal schauen.
- blaue LED dauerhaft an: Aufnahme laeuft (nur mit AUFNAHME > 0).
- blaue LED blinkt beim Start 5-mal schnell: 2.0 konnte nicht geladen werden (Datei fehlt?). Dann laeuft 1.0 allein
  ("schatten") bzw. die Kamera meldet "ungueltig" und das Auto faehrt nicht ("fahren").
- Fehler waehrend der Fahrt: 2.0 schaltet sich ab. "schatten": 1.0 lenkt weiter. "fahren": rote LED, der K64 haelt an.
  Der Fehler steht im Terminal der IDE und in kamera_log.txt auf der SD-Karte.

Zurueck zu 1.0
--------------
kamera_1.py als main.py auf die Karte kopieren (oder die gesicherte alte main.py zurueck).
"""


def gleich(a, b):
    try:
        return open(a, "rb").read() == open(b, "rb").read()
    except OSError:
        return False


def veraltet():
    """Namen der Dateien im Ordner, die nicht zur Quelle passen (leer = aktuell)."""
    erg = [name for quelle, name in DATEIEN if not gleich(quelle, os.path.join(ZIEL, name))]
    try:
        if open(os.path.join(ZIEL, "LIESMICH.txt"), encoding="utf-8").read() != LIESMICH:
            erg.append("LIESMICH.txt")
    except OSError:
        erg.append("LIESMICH.txt")
    return erg


def bauen():
    os.makedirs(ZIEL, exist_ok=True)
    for quelle, name in DATEIEN:
        shutil.copyfile(quelle, os.path.join(ZIEL, name))
    with open(os.path.join(ZIEL, "LIESMICH.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(LIESMICH)
    bekannt = set(n for _q, n in DATEIEN) | {"LIESMICH.txt"}
    fremd = [n for n in os.listdir(ZIEL) if n not in bekannt]
    for n in fremd:
        pfad = os.path.join(ZIEL, n)
        if os.path.isdir(pfad):
            shutil.rmtree(pfad)          # z. B. __pycache__ vom Testen
        else:
            os.remove(pfad)
    print("%s: %d Dateien%s" % (ZIEL, len(DATEIEN) + 1, (", entfernt: " + ", ".join(fremd)) if fremd else ""))


if __name__ == "__main__":
    if "--pruefen" in sys.argv:
        v = veraltet()
        print("aktuell" if not v else "VERALTET: " + ", ".join(v))
        sys.exit(1 if v else 0)
    bauen()
