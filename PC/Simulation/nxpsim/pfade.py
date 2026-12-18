"""Wo liegen Repo und Aufnahmen?"""
import os

SIM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # .../PC/Simulation
REPO = os.path.dirname(os.path.dirname(SIM))                        # .../autonomes-fahren
# Aufnahmen liegen NEBEN dem Repo (z. B. C:\Users\dylan\Auto\Fahrten), damit sie nicht
# versehentlich ins Git kommen. Mit der Umgebungsvariablen NXPSIM_FAHRTEN aenderbar.
FAHRTEN = os.environ.get("NXPSIM_FAHRTEN") or os.path.join(os.path.dirname(REPO), "Fahrten")
