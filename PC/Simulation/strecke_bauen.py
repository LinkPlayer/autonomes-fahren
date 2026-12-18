"""Strecken-Baukasten: Strecke aus Teilen (Gerade, Kurve links/rechts) zusammenklicken,
schliessen, speichern und im Simulator fahren.

    python strecke_bauen.py                       neue Strecke
    python strecke_bauen.py strecken\\meine.json   gespeicherte Strecke bearbeiten

Gespeichert wird in PC\\Simulation\\strecken\\<Name>.json. Der Simulator zeigt diese Strecken in
der Auswahl links unten, oder: python simulator.py --strecke meine_strecke
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import matplotlib.pyplot as plt
    from nxpsim.streckeneditor import StreckenEditor
    ed = StreckenEditor(sys.argv[1] if len(sys.argv) > 1 else None)
    plt.show()
