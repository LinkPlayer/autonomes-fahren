# Hinweise für Claude

- Zuerst `PROJEKT_NOTIZEN.md` lesen: Entscheidungen, Hardware, offene Punkte. Neue Entscheidungen dort und im Abschnitt „Verlauf“ nachtragen.
- Antworten und Doku auf Deutsch, Dylan duzen, einfache Sprache.
- Einstellwerte der Firmware nur in `K64/Firmware/source/Car/car_config.h`.
- Nach Änderungen an `car_logic.c`, `controller.c` oder `camproto.c` die PC-Tests laufen lassen (`K64/Firmware/test/LIESMICH.md`).
- Kein `printf` in der Firmware (hängt ohne Debugger), Log über `log_line()` / RTT.
- Protokoll Kamera ↔ K64 nur zusammen mit `Kamera/Schnittstelle_Kamera_K64.md` ändern, beide Seiten gleichzeitig.
- Sicherheit: Fahrtregler-Neutral 1500 µs, Not-Stopp-Logik nicht abschwächen, J7/J8 führen Akkuspannung.
- Das Kalibrierwerkzeug „Rapid3r“ gehört einem anderen Team und kommt nicht ins Repo.
