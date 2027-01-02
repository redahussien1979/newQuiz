"""Shared drawing, text, theme and encoding helpers used by every template."""
import math
import os
import re
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FONT = os.path.join(ROOT, "fonts", "Cairo.ttf")
W, H = 1080, 1920  # vertical Shorts / Reels / TikTok

# Arabic shaping: Pillow's RAQM engine when available, otherwise arabic-reshaper + python-bidi.
HAS_RAQM = features.check("raqm") and os.environ.get("VS_FORCE_BASIC") != "1"
_reshape = _bidi = None
if not HAS_RAQM:
    try:
        import arabic_reshaper
        try:  # keep the vowel marks (ُ ّ …): the default reshaper deletes them
            # word ligatures off (الله, ﷺ …): a font without those glyphs showed them as loose letters (no alef)
            _cfg = {"delete_harakat": False}
            _cfg.update({name: False for name, _ in getattr(arabic_reshaper, "ligatures").LIGATURES
                         if any(w in name for w in ("ALLAH", "SALLA", "JALLA", "BISMILLAH", "AKBAR", "ALAYHE",
                                                    "MOHAMMAD", "RASOUL", "SALAM", "WASALLAM"))})
            _reshape = arabic_reshaper.ArabicReshaper(configuration=_cfg).reshape
        except Exception:
            _reshape = arabic_reshaper.reshape
        try:
            from bidi.algorithm import get_display as _bidi
        except ImportError:
            from bidi import get_display as _bidi
    except ImportError:
        pass

# ---------------------------------------------------------------- colors
COLORS = {
    "white": (245, 245, 250), "grey": (150, 160, 185), "sand": (226, 184, 102),
    "gold": (245, 197, 66), "blue": (90, 169, 255), "green": (80, 210, 140),
    "pink": (255, 110, 160), "red": (255, 90, 90), "purple": (170, 130, 255),
    "orange": (255, 150, 60), "cyan": (70, 220, 230),
}
COLOR_NAMES = list(COLORS)
WHITE, GREY = COLORS["white"], COLORS["grey"]


def to_rgb(c, default="white"):
    if c is None or (isinstance(c, str) and not c.strip()):
        return COLORS[default]
    if isinstance(c, (tuple, list)):
        return tuple(int(v) for v in c[:3])
    c = str(c).strip().lower()
    if c in COLORS:
        return COLORS[c]
    if re.fullmatch(r"#?[0-9a-f]{6}", c):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    nums = re.findall(r"[\d.]+", c)  # rgb(...) / rgba(...)
    if c.startswith("rgb") and len(nums) >= 3:
        return tuple(int(float(v)) for v in nums[:3])
    return COLORS[default]


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


# ---------------------------------------------------------------- themes
THEMES = {
    "Night Sky": dict(top=(8, 12, 30), mid=(18, 28, 60), bot=(5, 7, 18), card=(18, 26, 48), stars=True),
    "Desert Night": dict(top=(26, 14, 8), mid=(62, 36, 18), bot=(12, 7, 4), card=(42, 26, 16), stars=True),
    "Emerald": dict(top=(4, 22, 18), mid=(10, 52, 42), bot=(3, 12, 10), card=(10, 38, 32), stars=True),
    "Deep Purple": dict(top=(14, 8, 30), mid=(42, 22, 72), bot=(8, 5, 18), card=(30, 20, 52), stars=True),
    "Charcoal": dict(top=(14, 14, 16), mid=(32, 32, 36), bot=(8, 8, 9), card=(30, 30, 34), stars=False),
    # glow = (colour, centre x, centre y, radius x, radius y, strength): a soft light behind the content
    "Royal Blue": dict(top=(5, 9, 34), mid=(18, 34, 104), bot=(4, 6, 22), card=(16, 28, 78), stars=True,
                       glow=((70, 120, 255), 540, 700, 620, 760, 0.30)),
    "Ocean": dict(top=(3, 18, 32), mid=(6, 50, 76), bot=(2, 10, 20), card=(8, 36, 58), stars=False,
                  glow=((40, 200, 220), 540, 1350, 760, 700, 0.22)),
    "Midnight Gold": dict(top=(10, 9, 8), mid=(30, 25, 16), bot=(5, 5, 6), card=(30, 26, 19), stars=True,
                          glow=((255, 190, 90), 540, 560, 640, 700, 0.20)),
    "Crimson": dict(top=(24, 5, 9), mid=(68, 14, 24), bot=(11, 3, 5), card=(48, 14, 22), stars=False,
                    glow=((255, 70, 90), 540, 760, 640, 820, 0.18)),
    "Slate": dict(top=(14, 19, 27), mid=(36, 46, 60), bot=(7, 10, 14), card=(30, 38, 50), stars=False),
    "Aurora": dict(top=(3, 12, 22), mid=(10, 42, 56), bot=(5, 6, 20), card=(12, 32, 44), stars=True,
                   glow=((60, 230, 170), 300, 420, 700, 520, 0.24)),
    "Rose Wine": dict(top=(22, 5, 16), mid=(64, 18, 46), bot=(10, 3, 8), card=(44, 15, 34), stars=False,
                      glow=((255, 110, 170), 760, 600, 620, 720, 0.18)),
    "Cyber Night": dict(top=(7, 4, 20), mid=(28, 10, 58), bot=(3, 2, 10), card=(24, 12, 46), stars=True,
                        glow=((240, 60, 220), 540, 1450, 820, 620, 0.22)),
}
THEME_NAMES = list(THEMES)


def get_theme(name):
    return THEMES.get(name or "Night Sky", THEMES["Night Sky"])


_bg_cache = {}


def make_bg(theme):
    key = (theme["top"], theme["mid"], theme["bot"], theme.get("glow"))
    if key in _bg_cache:
        return _bg_cache[key].copy()
    y = np.linspace(0, 1, H)[:, None]
    top, mid, bot = (np.array(theme[k], float) for k in ("top", "mid", "bot"))
    col = np.where(y < 0.55, top + (mid - top) * (y / 0.55), mid + (bot - mid) * ((y - 0.55) / 0.45))
    arr = np.repeat(col[:, None, :], W, axis=1)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - 540) / 700.0) ** 2 + ((yy - 1000) / 1150.0) ** 2)
    arr = arr * np.clip(1.15 - 0.55 * r ** 2, 0.35, 1.1)[..., None]
    if theme.get("glow"):
        gc, gx, gy, rx, ry, k = theme["glow"]
        g = np.exp(-(((xx - gx) / rx) ** 2 + ((yy - gy) / ry) ** 2) * 2.2)
        arr = arr + g[..., None] * np.array(gc, float) * k
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
    _bg_cache[key] = img
    return img.copy()


class Stars:
    def __init__(self, n=170, seed=7):
        rng = np.random.default_rng(seed)
        self.s = [(rng.uniform(0, W * 3), rng.uniform(0, H), rng.uniform(1, 3.2),
                   rng.uniform(0.15, 0.9), rng.uniform(0, 6.28)) for _ in range(n)]

    def draw(self, d, t, shift):
        for x0, y0, r, b, ph in self.s:
            x = (x0 - shift * 0.35 * r) % (W * 3) - W
            if 0 <= x <= W:
                c = int(255 * b * (0.7 + 0.3 * math.sin(t * 2 + ph)))
                d.ellipse([x - r / 2, y0 - r / 2, x + r / 2, y0 + r / 2], fill=(c, c, min(255, c + 20), 255))


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, a, b):
    return clamp((t - a) / (b - a)) if b > a else float(t >= b)


def ease_io(x):
    x = clamp(x)
    return 4 * x * x * x if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out_back(x):
    x = clamp(x)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def nice_step(x):
    if x <= 0:
        return 1.0
    k = 10 ** math.floor(math.log10(x))
    for m in (1, 2, 5, 10):
        if m * k >= x:
            return m * k
    return 10 * k


# ---------------------------------------------------------------- fonts & text
_state = {"font": DEFAULT_FONT}
_fonts, _tcache = {}, {}
ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")


def set_font(value):
    """value = a font family name from the library (engine/fonts.py), a .ttf/.otf path, or empty for Cairo."""
    if value and os.path.isfile(str(value)):
        path = str(value)
    elif value:
        from .fonts import resolve
        path = resolve(value)
    else:
        path = DEFAULT_FONT
    if path != _state["font"]:
        _state["font"] = path
        _fonts.clear()
        _tcache.clear()


# for each weight the app asks for: the styles / variable instances that can stand in, best first
_WEIGHT_PREF = {"Black": ["Black", "Heavy", "ExtraBold", "UltraBold", "Bold"],
                "Bold": ["Bold", "SemiBold", "DemiBold", "ExtraBold", "Black", "Medium"],
                "SemiBold": ["SemiBold", "DemiBold", "Medium", "Bold", "Regular"],
                "Medium": ["Medium", "Regular", "SemiBold", "Book"],
                "Regular": ["Regular", "Book", "Normal", "Medium"]}
_WEIGHT_NUM = {"Black": 900, "Bold": 700, "SemiBold": 600, "Medium": 500, "Regular": 400}


def _weight_file(path, weight):
    """The file of path's family that best matches a weight (static families ship one file per weight)."""
    if path == DEFAULT_FONT:
        return path
    try:
        from .fonts import family_files
        files = family_files(path)
    except Exception:
        files = {}
    if len(files) > 1:
        for w in _WEIGHT_PREF.get(weight, [weight]):
            hit = files.get(w.lower())
            if hit:
                return hit
    return path


def _set_weight(f, weight):
    """Variable fonts: the named instance closest to the weight, else the weight axis itself."""
    try:
        names = [n.decode() if isinstance(n, bytes) else n for n in f.get_variation_names()]
    except Exception:
        return  # static font
    for w in _WEIGHT_PREF.get(weight, [weight]):
        if w in names:
            try:
                f.set_variation_by_name(w)
                return
            except Exception:
                break
    try:
        axes = f.get_variation_axes()
        vals = []
        for a in axes:
            nm = a.get("name", b"")
            nm = nm.decode() if isinstance(nm, bytes) else str(nm)
            if nm.lower().startswith("weight") or nm == "wght":
                vals.append(max(a["minimum"], min(a["maximum"], _WEIGHT_NUM.get(weight, a["default"]))))
            else:
                vals.append(a["default"])
        f.set_variation_by_axes(vals)
    except Exception:
        pass


def get_font(size, weight="Black", path=None):
    path = path or _state["font"]
    k = (path, size, weight)
    if k not in _fonts:
        eng = ImageFont.Layout.RAQM if HAS_RAQM else ImageFont.Layout.BASIC
        f = ImageFont.truetype(_weight_file(path, weight), size, layout_engine=eng)
        _set_weight(f, weight)
        _fonts[k] = f
    return _fonts[k]


_SKIP = set(" \t\n\r\u200b\u200c\u200d\u200e\u200f\u061c\u2066\u2067\u2068\u2069\ufeff")
_covered = {}


def _covers(path, ch):
    key = (path, ch)
    if key not in _covered:
        cmap = _font_cmap(path)
        _covered[key] = (ord(ch) in cmap) if cmap is not None else _pil_has(path, ch)
    return _covered[key]


# in Arabic text, characters a font often lacks -> the Arabic form it usually has (used only when that is so)
_SUBST = {**{str(d): chr(0x660 + d) for d in range(10)}, "?": "؟", ",": "،", ";": "؛", "%": "٪"}


def _fit_text(txt):
    """(text, runs) for the chosen font. In Arabic text, characters the font lacks are swapped for their Arabic form
    when the font has it (0-9 -> ٠-٩, ? -> ؟ …). runs is None when one font writes everything, else
    [(segment, font path)]: only the characters the font still cannot write are drawn in Cairo."""
    txt = _spell_symbols(txt)  # first: ﷺ … the font cannot draw become words in the chosen font, not in Cairo
    path = _state["font"]
    if path == DEFAULT_FONT:
        return txt, None
    if not HAS_RAQM and is_rtl(txt):  # pre-shaped text: mixing fonts would break the joining; all or nothing
        return txt, (None if _font_for(txt) == path else [(txt, DEFAULT_FONT)])
    if is_rtl(txt):
        txt = "".join(_SUBST[c] if c in _SUBST and not _covers(path, c) and _covers(path, _SUBST[c]) else c
                      for c in txt)
    flags = [ch in _SKIP or _covers(path, ch) for ch in txt]
    if all(flags):
        return txt, None
    runs, cur, cur_ok = [], "", None
    for ch, ok in zip(txt, flags):
        if ch in _SKIP:  # spaces stay with the run they follow
            cur += ch
            continue
        if cur_ok is None or ok == cur_ok:
            cur, cur_ok = cur + ch, ok if cur_ok is None else cur_ok
        else:
            runs.append((cur, path if cur_ok else DEFAULT_FONT))
            cur, cur_ok = ch, ok
    if cur:
        runs.append((cur, path if cur_ok in (True, None) else DEFAULT_FONT))
    return txt, runs


def text_img_in(path, txt, size, color, weight="Black", shadow=False, max_w=None):
    """text_img() as it would look with font file `path` chosen (caches are per font, so nothing is reset)."""
    old = _state["font"]
    _state["font"] = path
    try:
        return text_img(txt, size, color, weight, shadow=shadow, max_w=max_w)
    finally:
        _state["font"] = old


def missing_chars(path, txt):
    """Characters of txt that font file `path` cannot write even after the Arabic swaps (they are drawn in Cairo)."""
    old = _state["font"]
    _state["font"] = path
    try:
        fixed, _ = _fit_text(txt)
        return sorted({c for c in fixed if c not in _SKIP and not _covers(path, c)})
    finally:
        _state["font"] = old


def _run_parts(runs, size, weight):
    """[(shaped text or None for spaces, kw, font, width)] in reading order; spaces are their own pieces so they
    land on the right side of each run in both directions."""
    sp = get_font(size, weight, _state["font"])
    sp_w = _measure.textlength(" ", font=sp)
    parts = []
    for seg, p in runs:
        core_txt = seg.strip(" ")
        lead, trail = len(seg) - len(seg.lstrip(" ")), len(seg) - len(seg.rstrip(" "))
        if lead:
            parts.append((None, {}, sp, sp_w * lead))
        if core_txt:
            t2, kw = _prep(core_txt)
            f = get_font(size, weight, p)
            parts.append((t2, kw, f, _measure.textlength(t2, font=f, **kw)))
        if trail:
            parts.append((None, {}, sp, sp_w * trail))
    return parts


def _font_for(txt):
    """The chosen font, or Cairo when the chosen font cannot write every character of txt (e.g. English words in an
    Arabic-only font, or Quran marks). Without RAQM the reshaped letter forms are what must exist in the font."""
    path = _state["font"]
    if path == DEFAULT_FONT:
        return path
    txt = _spell_symbols(txt)
    chk = _prep(txt)[0] if not HAS_RAQM and is_rtl(txt) else txt
    cmap = _font_cmap(path)
    for ch in set(chk):
        if ch in _SKIP:
            continue
        key = (path, ch)
        if key not in _covered:
            _covered[key] = (ord(ch) in cmap) if cmap is not None else _pil_has(path, ch)
        if not _covered[key]:
            return DEFAULT_FONT
    return path


def _pil_has(path, ch):
    """Without fontTools: a missing letter draws the same box as a character no font has."""
    try:
        f = ImageFont.truetype(path, 32, layout_engine=ImageFont.Layout.BASIC)
        return f.getmask(ch).tobytes() != f.getmask("\uffff").tobytes()
    except Exception:
        return True


def is_rtl(txt):
    return bool(ARABIC_RE.search(txt or ""))


_cmaps = {}


def _font_cmap(path=None):
    path = path or _state["font"]
    if path not in _cmaps:
        try:
            from fontTools.ttLib import TTFont
            _cmaps[path] = set(TTFont(path, lazy=True).getBestCmap())
        except Exception:
            _cmaps[path] = None
    return _cmaps[path]


def _fix_missing_forms(txt):
    """Many fonts (e.g. Cairo) lack isolated presentation forms; fall back to the base letter."""
    cmap = _font_cmap()
    if not cmap:
        return txt
    import unicodedata
    out = []
    for ch in txt:
        if ch in "\n" or ord(ch) in cmap or not (0xFB50 <= ord(ch) <= 0xFEFF):
            out.append(ch)
            continue
        dec = unicodedata.decomposition(ch).split()
        base = "".join(chr(int(h, 16)) for h in dec if not h.startswith("<") and h != "0020")
        out.append(base[::-1] if len(base) > 1 else (base or ch))
    return "".join(out)


# Religious symbols that are one character each (ﷺ …): written out in words when the font has no glyph for them,
# instead of an empty box (RAQM) or loose letters (no RAQM).
_SYMBOLS = {"\ufdfa": "صلى الله عليه وسلم", "\ufdfb": "جل جلاله", "\ufdfd": "بسم الله الرحمن الرحيم",
            "\ufdf2": "الله", "\ufdf3": "أكبر", "\ufdf4": "محمد", "\ufdf5": "صلعم", "\ufdf6": "رسول",
            "\ufdf7": "عليه", "\ufdf8": "وسلم", "\ufdf9": "صلى", "\ufdfc": "ريال"}


def _spell_symbols(txt):
    if not any(ch in _SYMBOLS for ch in txt):
        return txt
    cmap = _font_cmap() or set()
    return "".join(_SYMBOLS[ch] if ch in _SYMBOLS and ord(ch) not in cmap else ch for ch in txt)


def _prep(txt):
    txt = _spell_symbols(txt)
    rtl = is_rtl(txt)
    if HAS_RAQM:
        return txt, ({"direction": "rtl", "language": "ar"} if rtl else {"direction": "ltr"})
    if rtl and _reshape and _bidi:
        return _fix_missing_forms(_bidi(_reshape(txt))), {}
    return txt, {}


_measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))


# Without RAQM (Pillow without libraqm, e.g. on many Windows installs) Arabic is joined with the presentation forms
# inside the font. A few fonts have none, so their Arabic would come out as separate letters: their Arabic is then
# drawn with the nearest-looking font that has them (with RAQM nothing changes).
_BASIC_SUBS = {"ArefRuqaa": "Amiri", "BalooBhaijaan2": "Lemonada", "Marhey": "Lemonada", "ReadexPro": "Alexandria",
               "ReemKufi": "NotoKufiArabic"}
_BASIC_FALLBACK = "IBMPlexSansArabic"
_joins_cache = {}


def _joins(path):
    """True when the font has the joined Arabic forms (initial / medial / final), or can't be checked."""
    if path not in _joins_cache:
        cmap = _font_cmap(path)
        forms = (0xFE92, 0xFEE4, 0xFEDF, 0xFEA8, 0xFEB4, 0xFECC)  # beh, meem, lam, khah, seen, ain
        _joins_cache[path] = cmap is None or sum(cp in cmap for cp in forms) >= 5
    return _joins_cache[path]


def _family_file(family):
    """A file of a bundled family (fonts/library/<family>), the variable or Bold one if there is a choice."""
    d = os.path.join(ROOT, "fonts", "library", family)
    try:
        files = sorted(f for f in os.listdir(d) if f.lower().endswith((".ttf", ".otf")))
    except OSError:
        return None
    best = [f for f in files if "[" in f] or [f for f in files if "Bold" in f] or files
    return os.path.join(d, best[0]) if best else None


def _basic_font(txt):
    """The font to draw txt with instead of the chosen one: only without RAQM, for Arabic text, when the chosen
    font has no joined forms. None = keep the chosen font."""
    if HAS_RAQM or not is_rtl(txt):
        return None
    path = _state["font"]
    if not path or _joins(path):
        return None
    for fam in (_BASIC_SUBS.get(os.path.basename(os.path.dirname(path))), _BASIC_FALLBACK):
        sub = _family_file(fam) if fam else None
        if sub and _joins(sub):
            return sub
    return None


def text_bbox(txt, size, weight="Black"):
    sub = _basic_font(txt)
    if sub:
        old = _state["font"]
        _state["font"] = sub
        try:
            return text_bbox(txt, size, weight)
        finally:
            _state["font"] = old
    txt, runs = _fit_text(txt)
    if runs:  # mixed fonts: the runs side by side
        parts = _run_parts(runs, size, weight)
        asc = max(p[2].getmetrics()[0] for p in parts)
        desc = max(p[2].getmetrics()[1] for p in parts)
        return 0, -asc, int(round(sum(p[3] for p in parts))), desc
    t2, kw = _prep(txt)
    return _measure.textbbox((0, 0), t2, font=get_font(size, weight, _state["font"]), **kw)


def text_width(txt, size, weight="Black"):
    l, _, r, _ = text_bbox(txt, size, weight)
    return r - l


def fit_size(txt, size, weight, max_w):
    while max_w and size > 18 and text_width(txt, size, weight) > max_w:
        size = int(size * 0.93)
    return size


def text_img(txt, size, color, weight="Black", shadow=True, max_w=None):
    """Render one line of text to a transparent RGBA image (cached)."""
    sub = _basic_font(txt)
    if sub:  # no RAQM and a font without joined Arabic forms: its nearest-looking font that has them
        return text_img_in(sub, txt, size, color, weight, shadow, max_w)
    color = to_rgb(color)
    size = fit_size(txt, size, weight, max_w)
    k = (_state["font"], txt, size, color, weight, shadow)
    im = _tcache.get(k)
    if im is not None:
        return im
    txt2, runs = _fit_text(txt)
    if runs:
        im = _tcache[k] = _mixed_img(txt2, runs, size, color, weight, shadow)
        return im
    t2, kw = _prep(txt2)
    f = get_font(size, weight, _state["font"])
    l, t_, r, b = _measure.textbbox((0, 0), t2, font=f, **kw)
    pad = 30
    im = Image.new("RGBA", (max(1, r - l) + pad * 2, max(1, b - t_) + pad * 2), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l, pad - t_ + 6), t2, font=f, fill=(0, 0, 0, 190), **kw)
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(im).text((pad - l, pad - t_), t2, font=f, fill=color + (255,), **kw)
    _tcache[k] = im
    return im


def trim_text(keep):
    """Forget the oldest text images beyond `keep`."""
    for k in list(_tcache)[:max(0, len(_tcache) - keep)]:
        _tcache.pop(k, None)


def _mixed_img(txt, runs, size, color, weight, shadow):
    """One line drawn in more than one font (runs side by side on a common baseline, in reading order)."""
    parts = _run_parts(runs, size, weight)
    asc = max(p[2].getmetrics()[0] for p in parts)
    desc = max(p[2].getmetrics()[1] for p in parts)
    total = sum(p[3] for p in parts)
    pad = 30
    im = Image.new("RGBA", (int(total) + 2 * pad + 4, asc + desc + 2 * pad), (0, 0, 0, 0))
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rtl = is_rtl(txt)
    x = pad + total if rtl else pad
    for t2, kw, f, w in parts:
        if rtl:
            x -= w
        if t2:
            d.text((x, pad + asc), t2, font=f, fill=color + (255,), anchor="ls", **kw)
        if not rtl:
            x += w
    box = lay.getchannel("A").getbbox() or (0, 0, 1, 1)  # crop to the ink like a one-font line
    lay = lay.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(lay.width, box[2] + pad),
                    min(lay.height, box[3] + pad)))
    out = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 190), (0, 6), lay.getchannel("A"))
        out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(8)))
    return Image.alpha_composite(out, lay)


def wrap(txt, size, weight, max_w):
    lines = []
    for para in _spell_symbols(str(txt)).split("\n"):  # a written-out ﷺ wraps word by word
        cur = ""
        for w in para.split():
            test = (cur + " " + w).strip()
            if cur and text_width(test, size, weight) > max_w:
                lines.append(cur)
                cur = w
            else:
                cur = test
        if cur:
            lines.append(cur)
    return lines


def ellipsize(txt, size, weight, max_w):
    if text_width(txt, size, weight) <= max_w:
        return txt
    words = txt.split()
    while len(words) > 1 and text_width(" ".join(words) + "…", size, weight) > max_w:
        words.pop()
    return " ".join(words) + "…"


def parse_lines(text, default_colors):
    """'[gold] some text' sets a line color; otherwise colors cycle through default_colors."""
    out = []
    for i, line in enumerate(l for l in str(text or "").splitlines() if l.strip()):
        m = re.match(r"^\s*\[([^\]]+)\]\s*(.*)$", line)
        if m:
            out.append((m.group(2).strip(), to_rgb(m.group(1))))
        else:
            out.append((line.strip(), to_rgb(default_colors[i % len(default_colors)])))
    return out


# ---------------------------------------------------------------- compositing
def fade(im, a):
    if a >= 0.999:
        return im
    im = im.copy()
    lut = [int(v * a) for v in range(256)]
    im.putalpha(im.getchannel("A").point(lut))
    return im


def composite(frame, im, x, y):
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(frame.width, x + im.width), min(frame.height, y + im.height)
    if x1 <= x0 or y1 <= y0:
        return
    frame.alpha_composite(im.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


def paste(frame, im, cx, cy, scale=1.0, alpha=1.0, anchor="c"):
    if alpha <= 0.01 or scale <= 0.01:
        return
    if abs(scale - 1) > 0.01:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    im = fade(im, alpha)
    x = cx - im.width / 2 if anchor == "c" else (cx if anchor == "l" else cx - im.width)
    composite(frame, im, int(round(x)), int(round(cy - im.height / 2)))


def draw_scene(frame, t, scene):
    """scene = dict(t_in, t_out, lines=[(text, size, color, y)], shake=bool)."""
    t_in, t_out = scene["t_in"], scene["t_out"]
    if not (t_in - 0.01 <= t <= t_out + 0.25):
        return
    for i, (txt, size, col, y) in enumerate(scene["lines"]):
        if not txt:
            continue
        p = prog(t, t_in + i * 0.12, t_in + i * 0.12 + 0.35)
        out = 1 - prog(t, t_out, t_out + 0.22)
        dx = 0
        if scene.get("shake") and i == 0 and t < t_in + 0.5:
            dx = math.sin(t * 90) * 14 * (1 - prog(t, t_in + 0.05, t_in + 0.5))
        img = text_img(txt, size, col, max_w=scene.get("max_w", 960))
        paste(frame, img, 540 + dx, y, 0.75 + 0.25 * ease_out_back(p), min(p * 1.4, 1) * out)


def stack_lines(parsed, y0, big, small, limit=3):
    """Lay out parsed (text, color) lines from y0, shrinking when there are many."""
    parsed = parsed[:limit + 1]
    size = big if len(parsed) <= 2 else small
    pitch = int(size * 1.28)
    return [(txt, size, col, y0 + i * pitch) for i, (txt, col) in enumerate(parsed)]


def draw_ending(frame, t, t0, intro, qlines, cta, handle, accent):
    if t < t0:
        return
    a = ease_io(prog(t, t0, t0 + 0.5))
    frame.alpha_composite(Image.new("RGBA", (W, H), (4, 6, 16, int(215 * a))))
    y = 640
    items = []
    if intro:
        items.append((intro, 56, GREY, y, t0 + 0.2))
        y += 130
    n = len(qlines)
    size, pitch = (96, 115) if n <= 2 else (80, 98)
    for i, (txt, col) in enumerate(qlines):
        items.append((txt, size, col, y + i * pitch, t0 + 0.35 + 0.15 * i))
    last = y + (n - 1) * pitch if n else y - 130
    arrow_y = last + 205
    if cta:
        items.append((cta, 52, WHITE, arrow_y + 160, t0 + 1.0))
    if handle:
        items.append((handle, 46, GREY, arrow_y + 330, t0 + 1.3))
    for txt, sz, col, yy, ti in items:
        p = prog(t, ti, ti + 0.35)
        paste(frame, text_img(txt, sz, col, max_w=960), 540, yy, 0.8 + 0.2 * ease_out_back(p), min(1, p * 1.5))
    p = prog(t, t0 + 0.8, t0 + 1.1)
    if p > 0 and (n or cta):
        ay = arrow_y + math.sin(t * 5) * 14
        d = ImageDraw.Draw(frame)
        c = to_rgb(accent) + (int(255 * p),)
        d.line([(540, ay - 55), (540, ay + 30)], fill=c, width=12)
        d.polygon([(502, ay + 15), (578, ay + 15), (540, ay + 62)], fill=c)


def global_fade(frame, t, dur, fade_in=True):
    if (fade_in and t < 0.12) or t > dur - 0.25:
        k = prog(t, 0, 0.12) if t < 0.12 else 1 - prog(t, dur - 0.25, dur)
        frame.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - k)))))


def draw_safe_zone(frame):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rectangle([0, int(H * 0.8), W, H], fill=(255, 40, 40, 70))
    d.rectangle([930, 900, W, int(H * 0.8)], fill=(255, 40, 40, 70))
    d.rectangle([0, 0, W, 160], fill=(255, 40, 40, 45))
    frame.alpha_composite(ov)
    return frame


# ---------------------------------------------------------------- encoding
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    p = shutil.which("ffmpeg")
    if p:
        return p
    raise RuntimeError("FFmpeg not found. Run: pip install imageio-ffmpeg")


class RenderStopped(Exception):
    """The user pressed ⏹ Stop: the render ends at the next frame (workers and FFmpeg closed, no half file left)."""


_stop_check = None


def set_stop_check(fn):
    """fn() -> True when the job running in this thread should stop (set by the app: per browser session)."""
    global _stop_check
    _stop_check = fn


def check_stop():
    if _stop_check is not None and _stop_check():
        raise RenderStopped("Rendering stopped.")


def _abort(ff, source, *paths):
    """Close FFmpeg, the frame workers (source generator) and remove the unfinished files."""
    try:
        ff.kill()
        ff.wait()
    except Exception:
        pass
    if hasattr(source, "close"):
        source.close()
    for p in paths:
        try:
            if p and os.path.exists(p):
                os.remove(p)
        except OSError:
            pass


def encode(render, n_frames, fps, wav_path, out_path, progress=None, frames=None):
    """Pipe frames into FFmpeg. `frames` (optional) is an iterable of raw RGB frame bytes in order;
    without it each frame is made with render(t)."""
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-i", wav_path,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    source = frames if frames is not None else (render(i / fps).tobytes() for i in range(n_frames))
    try:
        for i, raw in enumerate(source):
            ff.stdin.write(raw)
            if i % 10 == 0:
                check_stop()
                if progress:
                    progress(i / n_frames)
        ff.stdin.close()
    except BrokenPipeError:
        pass
    except BaseException:  # ⏹ Stop (or any error): nothing keeps running, no half-written video stays
        _abort(ff, source, out_path)
        raise
    err = ff.stderr.read().decode(errors="ignore")
    if ff.wait() != 0:
        raise RuntimeError("FFmpeg failed: " + err[-800:])
