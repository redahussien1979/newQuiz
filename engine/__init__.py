"""Video Studio rendering engine."""
import os as _os

# Windows: Pillow's wheels ship the RAQM text engine (right Arabic shaping: vowel marks on their letters, الله, …) but
# it only switches on when a FriBiDi DLL can be loaded. bin/fribidi-0.dll (built from FriBiDi 1.0.16, see
# bin/README.txt) is loaded here, before Pillow's font module, so Pillow finds it already in memory. Without it the
# app falls back to arabic-reshaper + python-bidi (core.HAS_RAQM False), as before.
if _os.name == "nt":
    _bin = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "bin")
    if _os.path.isfile(_os.path.join(_bin, "fribidi-0.dll")):
        _os.environ["PATH"] = _bin + _os.pathsep + _os.environ.get("PATH", "")
        try:
            _os.add_dll_directory(_bin)
            import ctypes as _ctypes
            _ctypes.WinDLL(_os.path.join(_bin, "fribidi-0.dll"))
        except Exception:
            pass
