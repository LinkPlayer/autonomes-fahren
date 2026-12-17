"""Startet das Kameraprogramm unter MicroPython am PC: micropython lauf.py ORDNER ART BILDER N STATUS AUS [ide]

ORDNER: Dateien wie auf der SD-Karte (main.py = 2.0, kamera_1.py = 1.0, ...) plus die Ersatzmodule dieses Ordners.
ART "1.0": nur kamera_1.run(), sonst "import main" (2.0, MODUS steht in der Datei).
"""
import sys

ordner, art, bilder, n, status, aus = sys.argv[1:7]
ide = len(sys.argv) > 7 and sys.argv[7] == "ide"
sys.path.insert(0, ordner)
import gc   # noqa: E402
import uhr  # noqa: E402  (laedt die echte Uhr, bevor sie ersetzt wird)

uhr.IDE = ide
uhr.start(bilder, int(n), status, aus)


class Zeit:
    """Simulierte Uhr wie in test_main_v2.py: pro Bild BILD_MS."""
    @staticmethod
    def ticks_us():
        return uhr.t_us

    @staticmethod
    def ticks_ms():
        return uhr.t_us // 1000

    @staticmethod
    def ticks_diff(a, b):
        return a - b

    @staticmethod
    def ticks_add(a, b):
        return a + b

    @staticmethod
    def sleep_ms(ms):
        pass

    @staticmethod
    def sleep(s):
        pass

    @staticmethod
    def time():
        return uhr.t_us // 1000000


sys.modules["time"] = Zeit()
gc.collect()
frei_vorher = gc.mem_free()
try:
    if art == "1.0":
        import kamera_1
        kamera_1.run()
    else:
        import main  # noqa: F401
except uhr.Ende:
    uhr.notiz("ENDE")
except Exception as e:
    import io
    s = io.StringIO()
    sys.print_exception(e, s)
    uhr.notiz("FEHLER " + s.getvalue().replace("\n", " | "))
    sys.print_exception(e)
gc.collect()
uhr.notiz("SPEICHER frei_vorher %d frei_nachher %d" % (frei_vorher, gc.mem_free()))
uhr.schliessen()
