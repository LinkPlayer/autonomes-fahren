"""Ersatz fuer omv beim Test unter MicroPython am PC. Nicht auf die Kamera kopieren."""
import uhr


def debug_mode():
    return uhr.IDE


def version_string():
    return "Test"
