fribidi-0.dll  — GNU FriBiDi 1.0.16 for Windows x64

Why: Pillow's Windows wheels include the RAQM text engine, but it only works when a FriBiDi DLL can be loaded
(https://pillow.readthedocs.io/en/stable/installation/building-from-source.html). With it, Arabic is shaped
correctly: vowel marks (ّ ُ َ ِ) sit on their letters, الله and other words are drawn by the font itself.
engine/__init__.py loads it at start-up; without it the app falls back to arabic-reshaper + python-bidi.

Licence: GNU LGPL 2.1 or later — see FRIBIDI-COPYING.txt. Unmodified source:
https://github.com/fribidi/fribidi/releases/download/v1.0.16/fribidi-1.0.16.tar.xz
Rebuild: tools/build_fribidi.sh (Zig cross-compiler from PyPI, `pip install ziglang`).
