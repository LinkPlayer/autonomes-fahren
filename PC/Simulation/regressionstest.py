"""Viele Simulationen ohne Fenster - zeigt, ob eine Aenderung (Firmware, Kamera-Code,
Einstellungen) besser oder schlechter faehrt.

    python regressionstest.py                         Standard: oval/kurs/acht, 3 Gas-Stufen
    python regressionstest.py --strecke oval --gas 0.3 0.5 0.7
    python regressionstest.py --licht normal "alles zusammen"
Ergebnis: Tabelle + batch_ergebnis.csv
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    from nxpsim.batch import main
    sys.exit(main())
