# Kalibrierung

| Datei | Inhalt |
|---|---|
| `kamera_auto.json` | **Geometrie der Kamera am Auto (gilt, Stand 15.12.2026).** Linse ca. 39 cm über dem Boden und ca. 15 cm vor der Hinterachse (Lineal, Dylan). Neigung 42,8°, Roll −0,2°, Linse aus den Aufnahmen `auto_002` bis `auto_008` geschätzt. Erzeugt mit `kalibrierung_aus_aufnahmen.py` (Release `archiv-2026-12-18`, Ordner `Version2/geometrie/`). |
| `ANLEITUNG_WINDOWS.md` | Kalibrierung mit dem Werkzeug „Rapid3r“: Stufe 1 Linse am Monitor, Stufe 2 Einbaulage auf der Matte. Rapid3r gehört einem anderen Team und kommt nicht ins Repo. |
| `ANALYSE.md` | Prüfung von Rapid3r mit künstlichen Bildern |
| `selbsttest_bilder.py`, `umbenennen.py`, `beispiel_pose_preview.jpg` | Hilfen dazu |

Kommt zurück, sobald 3.0 es braucht (aus `Version2/geometrie/` und `Version2/kamera/` im Archiv):

- die Tabelle Bildpunkt → Boden für die Kamera erzeugen (`tabelle_erzeugen.py`);
- die Kamerahöhe mit zwei Klebebändern quer vor dem Auto prüfen (`hoehe_pruefen.py`, Anleitung `Version2/KALIBRIEREN.md`);
- die Geometrie aus Aufnahmen schätzen (`kalibrierung_aus_aufnahmen.py`).

Wichtig:
- Die Höhe sollte auf ca. ½ cm stimmen. In der Simulation fuhr 2.0 in der Acht raus, wenn die Kamera 2 cm höher war als eingetragen; 1–2 cm tiefer schadete nicht.
- Nach jeder Änderung an Mast, Halter, Winkel oder Objektiv neu messen. Das Objektiv ist auf ca. 50 cm scharf gestellt; danach nicht mehr daran drehen.
- Ergebnisse von Rapid3r (`lens.json`, `pose.json`) kommen nach `Ergebnisse/<Datum>_<Aufbau>/` in diesem Ordner.
