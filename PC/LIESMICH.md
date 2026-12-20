# Programme für den PC

| Ordner | wofür | Stand 18.12.2026 |
|---|---|---|
| [`Simulation/`](Simulation/ANLEITUNG_SIMULATION.md) | Simulator (echte K64-Logik als Bibliothek), Auswertung, Strecken-Baukasten, Regressionstest | läuft; das Kamera-Programm 3.0 ist noch nicht angeschlossen (Anleitung, Abschnitt 0) |
| [`Pruefstand/`](Pruefstand/LIESMICH.md) | Kamera-Programm am PC auf echten Aufnahmen und in der Simulation laufen lassen, mit alten Versionen vergleichen, Tests unter MicroPython | geplant |
| [`Betrachter/`](Betrachter/LIESMICH.md) | Aufnahmen ansehen: Kamerabild, Sicht von oben, Zeitleiste, Grund für „ungültig“ | geplant |
| [`Kalibrierung/`](Kalibrierung/LIESMICH.md) | Geometrie der Kamera am Auto, Anleitung für die Kalibrierung mit Rapid3r | Geometrie gilt |

- Python mit numpy, OpenCV und matplotlib (`Simulation/requirements.txt`).
- Aufnahmen liegen **neben** dem Repo (`C:\Users\dylan\Auto\Fahrten`), nicht im Git. Sie sind zu groß.
- Die Simulation soll mit echten Messwerten immer näher ans echte Auto kommen: Lenkwinkel je Servowert, Tempo je Gaswert, Verzögerung, echte Strecken wie die offizielle Acht, Licht und Rauschen aus den Aufnahmen.
