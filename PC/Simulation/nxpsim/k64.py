"""Bruecke zur ECHTEN K64-Logik (C-Code aus K64/Firmware/source/Car) ueber ctypes.

    k = K64(now_ms=0)
    k.rx(b"$L,...*CS\\n", now_ms)         # Zeichen von der Kamera kommen an
    aus = k.tick(now_ms, bedienung)       # 10-ms-Takt -> Servo/ESC/LEDs/Zustand
    k.take_tx()  -> b"$S,...\\n"           # Status an die Kamera
    k.take_log() -> ["[3.00] ...", ...]  # dieselben Log-Zeilen wie im RTT Viewer

Die Bibliothek wird automatisch neu gebaut, wenn sich die Firmware geaendert hat und
ein Compiler da ist (Windows: pip install ziglang). Sonst wird die vorhandene benutzt
und gewarnt.
"""
import ctypes
import os
import sys
from dataclasses import dataclass, field

HIER = os.path.dirname(os.path.abspath(__file__))
K64LIB = os.path.normpath(os.path.join(HIER, "..", "k64lib"))
if K64LIB not in sys.path:
    sys.path.insert(0, K64LIB)
import build_k64lib as _bau  # noqa: E402

MODI = {0: "FAHREN", 1: "SERVO-KAL", 2: "LENKTEST", 3: "MESSFAHRT", 255: "?"}
ZUSTAENDE = {0: "STARTPHASE", 1: "BEREIT", 2: "COUNTDOWN", 3: "FAEHRT"}
STOPGRUENDE = {0: "-", 1: "Taster", 2: "DIP1 aus", 3: "Kamera-Timeout", 4: "keine Linie",
               5: "Betriebsart gewechselt", 6: "Ziel", 7: "Messfahrt zu Ende"}


class _SimIn(ctypes.Structure):
    _fields_ = [("dip1", ctypes.c_int32), ("dip2", ctypes.c_int32), ("dip3", ctypes.c_int32),
                ("dip4", ctypes.c_int32), ("sw1", ctypes.c_int32), ("sw2", ctypes.c_int32),
                ("pot1", ctypes.c_float), ("pot2", ctypes.c_float), ("vbat", ctypes.c_float)]


_OUT_FELDER = [("servo_us", "i"), ("esc_us", "i"), ("leds", "i"), ("mode", "i"), ("run", "i"),
               ("stop", "i"), ("refused", "i"), ("steer", "f"), ("err", "f"), ("kp", "f"),
               ("kd", "f"), ("thr", "f"), ("cam_rate_hz", "i"), ("cam_fresh", "i"),
               ("line_ok", "i"), ("n_ok", "i"), ("n_bad_cs", "i"), ("n_bad_fmt", "i"),
               ("n_unknown", "i"), ("seq_gaps", "i"), ("off0", "i"), ("off1", "i"),
               ("off2", "i"), ("flags", "i"), ("quality", "i"), ("p_term", "f"), ("d_term", "f")]


class _SimOut(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int32 if t == "i" else ctypes.c_float) for n, t in _OUT_FELDER]


_CFG_FELDER = [("servo_center", "i"), ("servo_left", "i"), ("servo_right", "i"),
               ("servo_abs_min", "i"), ("servo_abs_max", "i"), ("esc_neutral", "i"),
               ("esc_fwd_sign", "i"), ("esc_fwd_start", "i"), ("esc_fwd_max", "i"),
               ("esc_arm_ms", "i"), ("esc_ramp_per_s", "f"), ("pwm_freq_hz", "i"),
               ("cam_baud", "i"), ("cam_timeout_ms", "i"), ("cam_line_lost_ms", "i"),
               ("kp", "f"), ("kd", "f"), ("d_filter_hz", "f"), ("w_near", "f"), ("w_mid", "f"),
               ("w_far", "f"), ("err_scale", "f"), ("tune_with_pot2", "i"),
               ("start_delay_ms", "i"), ("loop_period_ms", "i"), ("status_period_ms", "i"),
               ("glaett_s", "f"), ("glaett_max_s", "f")]


class _SimConfig(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int32 if t == "i" else ctypes.c_float) for n, t in _CFG_FELDER]


@dataclass
class Bedienung:
    """Die Bedienelemente des Boards (wie am echten Auto)."""
    dip: list = field(default_factory=lambda: [False, False, False, False])  # DIP1..DIP4
    sw1: bool = False   # Taster gedrueckt
    sw2: bool = False
    pot1: float = 0.0   # 0..1 (Gas)
    pot2: float = 0.5   # 0..1 (Kp/Kd-Faktor, Mitte = 1.0)
    vbat: float = 7.3   # Volt an J2 (bei uns Spannungswandler zwischen Akku und Board)


_lib = None
INFO = {"pfad": None, "hash_soll": None, "hash_ist": None, "warnung": None, "ersatz": False}


def _lade():
    """Laedt (und baut bei Bedarf) die Bibliothek. Rueckgabe: ctypes-Objekt oder None."""
    global _lib
    if _lib is not None:
        return _lib
    pfad = _bau.lib_pfad()
    soll = _bau.quell_hash()
    INFO["pfad"], INFO["hash_soll"] = pfad, soll
    if _bau.gespeicherter_hash() != soll or not os.path.exists(pfad):
        if _bau.finde_compiler():
            print("K64-Bibliothek passt nicht zur Firmware -> wird neu gebaut ...")
            _bau.bauen(leise=True)
        elif os.path.exists(pfad):
            INFO["warnung"] = ("K64-Bibliothek ist aelter als die Firmware (car_config.h oder "
                               "Car/*.c geaendert) und es ist kein Compiler da. Die Simulation "
                               "benutzt den ALTEN Stand. Abhilfe: pip install ziglang")
            print("WARNUNG:", INFO["warnung"])
    if not os.path.exists(pfad):
        INFO["warnung"] = "K64-Bibliothek fehlt und kann nicht gebaut werden (pip install ziglang)"
        print("WARNUNG:", INFO["warnung"])
        return None
    lib = ctypes.CDLL(pfad)
    lib.sim_version.restype = ctypes.c_int
    lib.sim_src_hash.restype = ctypes.c_char_p
    lib.sim_new.argtypes = [ctypes.c_uint32]
    lib.sim_new.restype = ctypes.c_int
    lib.sim_free.argtypes = [ctypes.c_int]
    lib.sim_reset.argtypes = [ctypes.c_int, ctypes.c_uint32]
    lib.sim_log.argtypes = [ctypes.c_int, ctypes.c_uint32, ctypes.c_char_p]
    lib.sim_rx.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint32]
    lib.sim_tick.argtypes = [ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(_SimIn),
                             ctypes.POINTER(_SimOut)]
    lib.sim_set_override.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_float]
    if hasattr(lib, "sim_set_glaett"):
        lib.sim_set_glaett.argtypes = [ctypes.c_int, ctypes.c_float]
    if hasattr(lib, "sim_set_poti_lenkung"):
        lib.sim_set_poti_lenkung.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.sim_take_tx.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    lib.sim_take_tx.restype = ctypes.c_int
    lib.sim_take_log.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    lib.sim_take_log.restype = ctypes.c_int
    lib.sim_get_config.argtypes = [ctypes.POINTER(_SimConfig)]
    INFO["hash_ist"] = lib.sim_src_hash().decode()
    if INFO["hash_ist"] != soll and not INFO["warnung"]:
        INFO["warnung"] = "K64-Bibliothek passt nicht zur Firmware (Hash %s statt %s)" % (
            INFO["hash_ist"], soll)
        print("WARNUNG:", INFO["warnung"])
    _lib = lib
    return lib


def firmware_config():
    """Die Werte aus car_config.h, so wie sie in der Bibliothek stecken."""
    lib = _lade()
    if lib is None:
        return dict(ERSATZ_CONFIG)
    c = _SimConfig()
    lib.sim_get_config(ctypes.byref(c))
    return {n: getattr(c, n) for n, _ in _CFG_FELDER}


class K64:
    """Ein simulierter K64 mit der echten Firmware-Logik."""

    def __init__(self, now_ms=0):
        self.lib = _lade()
        if self.lib is None:
            raise RuntimeError(INFO["warnung"])
        self.h = self.lib.sim_new(now_ms)
        if self.h < 0:
            raise RuntimeError("zu viele K64-Instanzen gleichzeitig (max. 8)")
        self._in = _SimIn()
        self._out = _SimOut()
        self._buf = ctypes.create_string_buffer(65536)

    def reset(self, now_ms=0):
        self.lib.sim_reset(self.h, now_ms)

    def log(self, now_ms, text):
        self.lib.sim_log(self.h, now_ms, text.encode("latin-1", "replace"))

    def rx(self, daten, now_ms):
        if daten:
            self.lib.sim_rx(self.h, daten, len(daten), now_ms)

    def tick(self, now_ms, bed):
        i = self._in
        i.dip1, i.dip2, i.dip3, i.dip4 = (1 if d else 0 for d in bed.dip)
        i.sw1, i.sw2 = int(bed.sw1), int(bed.sw2)
        i.pot1, i.pot2, i.vbat = bed.pot1, bed.pot2, bed.vbat
        self.lib.sim_tick(self.h, now_ms, ctypes.byref(i), ctypes.byref(self._out))
        o = self._out
        return {n: getattr(o, n) for n, _ in _OUT_FELDER}

    def set_override(self, kp=-1.0, kd=-1.0):
        """Kp/Kd fest vorgeben (fuer Parameterstudien). -1 = Firmware-Verhalten."""
        self.lib.sim_set_override(self.h, float(kp), float(kd))

    def set_glaett(self, s_voll=-1.0):
        """Lenk-Glaettung fest vorgeben: Sekunden von gerade bis voll eingeschlagen, 0 = aus,
        -1 = Firmware-Verhalten (LENK_GLAETT_S bzw. Poti 2 mit DIP4)."""
        if hasattr(self.lib, "sim_set_glaett"):
            self.lib.sim_set_glaett(self.h, float(s_voll))

    def set_poti_lenkung(self, an=True):
        """True: K64 wie auf dem Auto seit 3.0 (Werte von der Kamera mit $P, Potis nach P1/P2 mit DIP4, Gas aus den
        Werten mit Kurventempo). False (Standard der Simulation): Poti 1 = Gas, Poti 2 = Kp."""
        if not hasattr(self.lib, "sim_set_poti_lenkung"):
            raise RuntimeError("K64-Bibliothek zu alt (ohne sim_set_poti_lenkung), neu bauen")
        self.lib.sim_set_poti_lenkung(self.h, 1 if an else 0)

    def take_tx(self):
        n = self.lib.sim_take_tx(self.h, self._buf, len(self._buf))
        return self._buf.raw[:n]

    def take_log(self):
        n = self.lib.sim_take_log(self.h, self._buf, len(self._buf))
        if n <= 0:
            return []
        return self._buf.raw[:n].decode("latin-1").splitlines()

    def close(self):
        if self.h >= 0:
            self.lib.sim_free(self.h)
            self.h = -1

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


# Falls die Bibliothek fehlt: nur damit Oberflaechen etwas anzeigen koennen
ERSATZ_CONFIG = {"servo_center": 1355, "servo_left": 1740, "servo_right": 980,
                 "servo_abs_min": 800, "servo_abs_max": 2200, "esc_neutral": 1000,
                 "esc_fwd_sign": 1, "esc_fwd_start": 60, "esc_fwd_max": 250, "esc_arm_ms": 3000,
                 "esc_ramp_per_s": 0.79, "pwm_freq_hz": 50, "cam_baud": 115200,
                 "cam_timeout_ms": 150, "cam_line_lost_ms": 300, "kp": 2.0, "kd": 0.08,
                 "d_filter_hz": 8.0, "w_near": 0.5, "w_mid": 0.35, "w_far": 0.15,
                 "err_scale": 0.001, "tune_with_pot2": 1, "start_delay_ms": 1000,
                 "loop_period_ms": 10, "status_period_ms": 100, "glaett_s": 0.0, "glaett_max_s": 0.4}
