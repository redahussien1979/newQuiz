"""📃 Word list → still image posts: every page of words from the Excel sheet (word_import.read_words / plan) drawn as
one square 1080x1080 PNG (Instagram / Facebook feed post, carousel slide) instead of a video.

A page = dict(title, sub, words=[dict(en, ipa, ar), …]) with 1-6 words. `post(page, style, palette, handle, n, of)`
-> RGB Image; `STYLES` = the designs (one function each, `_draw_<style>`), colours = the Word list's two- / three-tone
sets (list_designs.DUOS). Every design gives all words of a page ONE size (and all meanings one size), like the video
designs: `_common` finds the largest size at which every row fits its box."""
import math
import os
import threading

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .core import ROOT, is_rtl, text_img_in, trim_text
from .list_designs import (ALEXANDRIA, BALOO, DMSANS, DUOS, FREDOKA, INTER, LITERATA, MONTSERRAT,
                           PLEX_B, POPPINS_B, POPPINS_K, RUBIK, TAJAWAL, VAZIR, _circle_mask, _colored, _font,
                           _grad_text, _lum, _mix, _round_mask, _vis_w)
from .word_list import MESSIRI, PATRICK, PLAYFAIR, RUQAA

S = 1080  # square post
IPA_FONT = os.path.join(ROOT, "fonts", "NotoSans-Bold.ttf")
AMIRI = _font("Amiri", "Amiri-Bold.ttf")

# the app's menu: the highlight designs (clean page, clear type, one real-looking mark per word)
# (Brush strokes, "brush", is out of the menu: the user did not like it. post() still draws it for older choices.)
STYLES = [("Highlighter", "highlighter"), ("Swoosh", "swoosh"), ("Washi tape", "tape"),
          ("Soft highlight", "soft"), ("Pencil", "pencil"), ("Document", "document"),
          ("Sky cards", "skycards"), ("Swiss", "swiss"), ("Chat", "chat"),
          ("Torn paper", "torn"), ("Clouds", "clouds"),
          ("Colour match · Pastel", "cm_pastel"), ("Colour match · Watercolour", "cm_watercolour"),
          ("Colour match · Crayon", "cm_crayon"), ("Colour match · Paper tape", "cm_tape"),
          ("Colour match · Ink wash", "cm_inkwash")]
# more designs, kept for later (post() draws them too)
MORE_STYLES = [("Cards", "cards"), ("Flashcard grid", "grid"), ("Table", "table"), ("Notebook", "notebook"),
               ("Minimal", "minimal"), ("Chalkboard", "chalk"), ("Poster", "poster"), ("Glass", "glass"),
               ("Bento", "bento"), ("Dictionary", "dictionary"),
               ("Sticky notes", "sticky"), ("Neo-brutal", "brutal"), ("Aurora", "aurora")]
DEFAULT_STYLE = "highlighter"
DEFAULT_PALETTE = "navy_juice"  # the colours the designs were made with ("own")


# full-page colour sets: page (the paper), ink (English + title), ar (the Arabic), marks (the highlights, the first =
# the main one), inks (a deep colour for each mark: the Colour match Arabic; the first = torn paper / chat bar) and
# strokes (the Brush strokes under white type, without = the inks). Light or bright pages, never dark ones; every text
# colour reads at 4.5 : 1 or more.
PAGE_SETS = {
    "p_aqua": ("Aqua + coral", dict(page="C4ECEE", ink="08343F", ar="B3261A",
        marks=("FFA38C", "FFFFFF", "FFE08A"), inks=("0B6070", "B3321F", "7A4B00"),
        strokes=("0B6070", "B3321F", "274690"))),
    "p_butter": ("Butter yellow + cobalt", dict(page="FFE99A", ink="111E55", ar="1B3FC2",
        marks=("94BBFF", "FFFFFF", "FFB08A"), inks=("1B3FC2", "0B5C57", "A03010"))),
    "p_pink": ("Pink + cherry", dict(page="FFD0DD", ink="3F0A22", ar="BE0F49",
        marks=("FFFFFF", "FFE17A", "DDBBFF"), inks=("B80F49", "7A4300", "6A2AA8"),
        strokes=("B80F49", "6A2AA8", "1F4F7A"))),
    "p_lilac": ("Lilac + lemon", dict(page="DACDFF", ink="26124F", ar="6A1FC9",
        marks=("FFEE5C", "FFFFFF", "FFB8D6"), inks=("5B21B6", "14507A", "A3165C"))),
    "p_sky": ("Sky blue + sunshine", dict(page="C0DDFF", ink="0A2450", ar="0B4BB0",
        marks=("FFDD3D", "FFFFFF", "FFBDA0"), inks=("0B4BB0", "6B4A00", "A3320F"),
        strokes=("0B4BB0", "A3320F", "0E5A5E"))),
    "p_matcha": ("Matcha + rust", dict(page="D0E4AA", ink="17331D", ar="A03508",
        marks=("FFF8DF", "FFD45C", "FFBFA8"), inks=("23602B", "9A3115", "6E4600"),
        strokes=("23602B", "9A3115", "0F5257"))),
    "p_peach": ("Peach + teal", dict(page="FFCBA8", ink="43170B", ar="07575B",
        marks=("FFF6EA", "A8E3DC", "FFDF70"), inks=("07575B", "9C2F0B", "6E4300"),
        strokes=("07575B", "9C2F0B", "5B2A6E"))),
    "p_mint": ("Mint + raspberry", dict(page="BAF0D5", ink="0A3429", ar="A80F47",
        marks=("FFA6C6", "FFFFFF", "FFE27A"), inks=("A80F47", "0B5E47", "6E4A00"),
        strokes=("A80F47", "0B5E47", "1F3F7A"))),
    "p_latte": ("Latte + forest green", dict(page="E8D3BA", ink="3A1C0F", ar="17593A",
        marks=("FFFBF2", "F5BE80", "C2DDB4"), inks=("17593A", "8A3A06", "6B3415"),
        strokes=("17593A", "8A3A06", "3A1C0F"))),
    "p_white": ("Clean white + red", dict(page="FFFFFF", ink="121216", ar="B91414",
        marks=("FFB9AF", "FFE17A", "BBD5FF"), inks=("C81E1E", "7A4D00", "1F4FB8"),
        strokes=("C81E1E", "1F4FB8", "16161A"))),
    "p_sun": ("Sunflower + black", dict(page="FFC928", ink="17130A", ar="A31212",
        marks=("FFFFFF", "FFF3BC", "FFA27C"), inks=("1E1A12", "8F1414", "123F7A"))),
    "p_coral": ("Coral + navy", dict(page="FF9C82", ink="2E0A0C", ar="0A2F73",
        marks=("FFF6E6", "FFDD7A", "FFCBD8"), inks=("0A2F73", "7A0F1C", "5A2E00"),
        strokes=("0A2F73", "7A0F1C", "0E4F52"))),
    "p_turquoise": ("Turquoise + berry", dict(page="52D3CB", ink="06243D", ar="7D0E45",
        marks=("FFFFFF", "FFE15A", "FFBFAD"), inks=("0B2E5E", "7D0E45", "5A3A00"),
        strokes=("0B2E5E", "7D0E45", "3B2A7A"))),
    "p_periwinkle": ("Periwinkle + tangerine", dict(page="AAB9FF", ink="0E1242", ar="7C2500",
        marks=("FFB45E", "FFFFFF", "FFEF80"), inks=("2B2FA8", "7A2A00", "0B4F57"))),
}


def _hex(c):
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _set(name):
    """A full-page set as colours, with the ones made from it: grey (IPA, English meaning), line (rules),
    on_white (the first mark that shows on white) and paper (the page is plain white)."""
    t = {k: _hex(v) if isinstance(v, str) else tuple(_hex(x) for x in v) for k, v in PAGE_SETS[name][1].items()}
    grey = next((g for g in (_mix(t["ink"], t["page"], q) for q in (0.24, 0.18, 0.12, 0.06))
                 if all(_contrast(g, c) >= 4.6 for c in (t["page"], *t["marks"]))), t["ink"])
    white = (255, 255, 255)
    return dict(t, grey=grey, line=_mix(t["ink"], t["page"], 0.8), strokes=t.get("strokes", t["inks"]),
                on_white=next((m for m in t["marks"] if _contrast(m, white) >= 1.15), t["marks"][-1]),  # shows on a card
                paper=t["page"] == white)


def palette_choices():
    """The Colours menu: the designs' own colours first, then the full-page sets (page, text and highlights), then the
    sets that recolour the marks."""
    from .list_designs import DUO_CHOICES
    return [("🎨 Design's own colours", "own")] + [(f"✨ {n}", k) for k, (n, _) in PAGE_SETS.items()] + list(DUO_CHOICES)


# ---------------------------------------------------------------- fonts
def _lib(family, name):
    return _font(family, name)


# ready English + Arabic pairs (all bundled, OFL): every design's English fonts -> the first, Arabic -> the second;
# each design keeps its own weights (Bold / ExtraBold …). The IPA always stays Noto Sans.
FONT_SETS = [
    ("Inter + Vazirmatn (clean, modern)", _lib("Inter", "Inter[opsz,wght].ttf"),
     _lib("Vazirmatn", "Vazirmatn[wght].ttf")),
    ("Poppins + Tajawal (friendly, round)", _lib("Poppins", "Poppins-Bold.ttf"), _lib("Tajawal", "Tajawal-Bold.ttf")),
    ("Montserrat + Almarai (bold, strong)", _lib("Montserrat", "Montserrat[wght].ttf"),
     _lib("Almarai", "Almarai-Bold.ttf")),
    ("DM Sans + IBM Plex Arabic (neat, professional)", _lib("DMSans", "DMSans[opsz,wght].ttf"),
     _lib("IBMPlexSansArabic", "IBMPlexSansArabic-Bold.ttf")),
    ("Plus Jakarta + Alexandria (fresh, stylish)", _lib("PlusJakartaSans", "PlusJakartaSans[wght].ttf"),
     _lib("Alexandria", "Alexandria[wght].ttf")),
    ("Lexend + Changa (easy to read)", _lib("Lexend", "Lexend[wght].ttf"), _lib("Changa", "Changa[wght].ttf")),
    ("Nunito + Baloo (soft, for kids)", _lib("Nunito", "Nunito[wght].ttf"),
     _lib("BalooBhaijaan2", "BalooBhaijaan2[wght].ttf")),
    ("Rubik + Noto Kufi (geometric)", _lib("Rubik", "Rubik[wght].ttf"),
     _lib("NotoKufiArabic", "NotoKufiArabic[wght].ttf")),
    ("Literata + Noto Naskh (book, serif)", _lib("Literata", "Literata[opsz,wght].ttf"),
     _lib("NotoNaskhArabic", "NotoNaskhArabic[wght].ttf")),
    ("Playfair + Amiri (elegant, classic)", _lib("PlayfairDisplay", "PlayfairDisplay[wght].ttf"),
     _lib("Amiri", "Amiri-Bold.ttf")),
]
FONT_CHOICES = [("Design's own fonts", 0)] + [(f"{k}. {name}", k) for k, (name, _, _) in enumerate(FONT_SETS, 1)]
_FONT = {}  # the pair in use while a post is drawn: {"en": path, "ar": path}
_OPT = {}   # other choices while a post is drawn: {"layout": "side" | "stack"}
_LOCK = threading.RLock()  # one post at a time: _FONT / _OPT belong to the post being drawn (live preview + videos)


def _high():
    """The height of the page being drawn: S, or more for a tall video (post(height=)). The designs of the menu lay
    their words out in it; MORE_STYLES are square only."""
    return _OPT.get("height", S)


def _taller(k):
    """The biggest type allowed: a little bigger on a taller page (the width does not grow with it)."""
    return k * (_high() / S) ** 0.5


def _widest_type(fit, wrap, limit):
    """Stacked pages: fit(wrap) -> (…, k) with the English meanings wrapped at `wrap` px. On a taller page longer lines
    may leave room for bigger type: the best of a few widths up to `limit`. -> (*fit, the width it used)."""
    best = (*fit(wrap), wrap)
    for w in np.linspace(wrap, limit, 5)[1:] if _high() > S else ():
        got = (*fit(w), w)
        if got[3] > best[3] * 1.01:
            best = got
    return best


def _hid(w, part):
    """🎬 Videos (post_video.py): is this part of word w still waiting to be said? Part = "en" (word + IPA), "mark"
    (the mark on the word), "def" (English meaning), "ar", "glow" (the tint behind the Arabic, Torn paper). Hidden
    parts keep their room, so nothing else moves."""
    hide = _OPT.get("hide")
    return bool(hide) and (w.get("j"), part) in hide


def _again(make, w, *args, **kw):
    """make(w, …), remembered while the same page is drawn again and again (post(memo=…)): finding the sizes that fit
    takes most of a picture's time and is the same each time."""
    memo = _OPT.get("memo")
    if memo is None:
        return make(w, *args, **kw)
    key = (make, w["j"], frozenset(p for p in ("en", "def", "ar") if _hid(w, p)),
           tuple(_ink(w, p) for p in ("en", "ipa", "def", "ar")), args, tuple(sorted(kw.items())))
    if key not in memo:
        memo[key] = make(w, *args, **kw)
    return memo[key]


def _ink(w, part):
    """🎬 Videos: post(ink={(word index, part): colour}) writes that text ("en", "ipa", "def", "ar") in one flat
    colour, None = leaves only the text out (its mark, glow or bubble stays). "" = as designed."""
    return (_OPT.get("ink") or {}).get((w.get("j"), part), "")


def _unsaid(w, part, im, ink=None):
    """A text image as it is drawn now: as designed, in the flat colour of `_ink` (ink = its name there when it is not
    the part's), or an empty one of the same size while it is hidden."""
    col = _ink(w, ink or part)
    if im is None or (col == "" and not _hid(w, part)):
        return im
    out = Image.new("RGBA", im.size, tuple(col or (0, 0, 0)) + (0,))
    if col and not _hid(w, part):
        out.putalpha(im.getchannel("A"))
    return out


LAYOUTS = [("Side by side (English left · Arabic right)", "side"), ("Stacked (word, then its meaning under it)",
                                                                     "stack")]


def use_fonts(k, en="", ar=""):
    """Pick font set k (1-10) for the next posts (0 / anything else = each design's own fonts); en / ar = any font
    of the app's library (a family name, see font_menus) for that language only, over the set."""
    _FONT.clear()
    try:
        k = int(k or 0)
    except (TypeError, ValueError):
        k = 0
    if 1 <= k <= len(FONT_SETS):
        _, f_en, f_ar = FONT_SETS[k - 1]
        _FONT.update(en=f_en, ar=f_ar)
    for key, name in (("en", en), ("ar", ar)):
        if name:
            from .fonts import resolve
            _FONT[key] = resolve(name)


def font_menus():
    """(English choices, Arabic choices) of every family in the app's font library (bundled, added in the app, the
    user's own folder): ("— from Fonts —", "") first, then the families that write that language."""
    from .fonts import families
    try:
        fams = families()
    except Exception:
        fams = []
    where = {"added": " · added", "folder": " · my folder"}
    en = [("— from Fonts —", "")] + [(f["name"] + where.get(f["source"], ""), f["name"]) for f in fams if f["latin"]]
    ar = [("— from Fonts —", "")] + [(f["name"] + where.get(f["source"], ""), f["name"]) for f in fams if f["arabic"]]
    return en, ar


# ---------------------------------------------------------------- text
def _t(font, txt, size, col, weight="Bold"):
    if _FONT:  # a ready pair / a chosen font replaces the design's fonts: Arabic text gets the Arabic one
        font = _FONT.get("ar" if is_rtl(str(txt)) else "en", font)
    return text_img_in(font, str(txt), max(12, int(size)), tuple(col), weight, shadow=False)


def _ipa(txt, size, col):
    if not os.path.isfile(IPA_FONT):
        return _t(POPPINS_B, txt, size, col)
    return text_img_in(IPA_FONT, str(txt), max(12, int(size)), tuple(col), "Bold", shadow=False)


def _h(im):
    return im.height - 60


def _put(fr, im, x, y, anchor="l"):
    """Paste a text image by the visible box: x = left / centre / right edge (anchor l / c / r), y = vertical centre."""
    vw = _vis_w(im)
    left = x if anchor == "l" else x - vw / 2 if anchor == "c" else x - vw
    fr.alpha_composite(im, (int(round(left - 30)), int(round(y - im.height / 2))))


def _fit_one(make, size, max_w, min_size=18):
    """make(size) -> text image, shrunk until its visible width fits max_w."""
    im = make(size)
    while _vis_w(im) > max_w and size > min_size:
        size = max(min_size, int(size * max(0.6, max_w / max(1, _vis_w(im))) * 0.98))
        im = make(size)
    return im


def _common(words, make_row, k_max=1.0):
    """The largest k (<= k_max) at which make_row(word, k) -> (needed w / box w, needed h / box h) fits for every
    word: one size for the whole page."""
    k = k_max
    for w in words:
        for _ in range(10):
            r = max(make_row(w, k))
            if r <= 1:
                break
            k *= max(0.6, 1 / r) * 0.99
    return k


def _readable(bg):
    return (20, 20, 28) if _lum(bg) > 0.35 else (255, 255, 255)


def _tones(pal):
    ps = _OPT.get("set")
    if ps:
        return ps["inks"][0], ps["marks"][0], ps["ar"]
    t = DUOS.get(pal) or DUOS[DEFAULT_PALETTE]
    return t[0], t[1], (t[2] if len(t) > 2 else t[1])


def _gradient(c0, c1, size=(S, S), angle=0.0):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = math.radians(angle)
    g = (xx / w - 0.5) * math.sin(a) + (yy / h - 0.5) * math.cos(a) + 0.5
    g = np.clip(g, 0, 1)[..., None]
    arr = np.array(c0, np.float32) * (1 - g) + np.array(c1, np.float32) * g
    return Image.fromarray(arr.astype(np.uint8)).convert("RGBA")


def _shadow(fr, mask, x, y, blur=18, alpha=0.28, dy=10):
    sh = Image.new("L", (mask.width + 80, mask.height + 80), 0)
    sh.paste(mask, (40, 40))
    sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * alpha))
    fr.alpha_composite(_colored(sh, (0, 0, 0)), (int(x - 40), int(y - 40 + dy)))


def _card(fr, x, y, w, h, r, col, shadow=True, alpha=1.0):
    m = _round_mask(w, h, r)
    if shadow:
        _shadow(fr, m, x, y)
    fr.alpha_composite(_colored(m, col, alpha), (int(x), int(y)))


def _footer(fr, handle, n, of, col, y=None, font=POPPINS_B):
    y = _high() - 46 if y is None else y
    if handle:
        _put(fr, _t(font, handle, 30, col, "SemiBold"), 60, y)
    if of > 1:
        _put(fr, _t(font, f"{n} / {of}", 30, col, "SemiBold"), S - 60, y, "r")


def _header(fr, page, y, col_t, col_s, font_t, font_s, size_t=74, size_s=36, max_w=S - 140, weight_t="Bold"):
    """Title (+ subtitle) centred from y; returns the y under them."""
    if page.get("title"):
        im = _fit_one(lambda s: _t(font_t, page["title"], s, col_t, weight_t), size_t, max_w)
        _put(fr, im, S / 2, y + _h(im) / 2, "c")
        y += _h(im) + 22
    if page.get("sub"):
        im = _fit_one(lambda s: _t(font_s, page["sub"], s, col_s, "SemiBold"), size_s, max_w)
        _put(fr, im, S / 2, y + _h(im) / 2, "c")
        y += _h(im) + 18
    return y


def _rows(top, bottom, n, gap):
    """(y of each row, row height) splitting top..bottom into n rows with gaps."""
    rh = (bottom - top - gap * (n - 1)) / n
    return [top + i * (rh + gap) for i in range(n)], rh


DEF_WRAP = 600   # px (x k): the width an English meaning wraps at
DEF_SIZE = 0.55  # its size against the word's
DEF_MIN = 30     # px: its smallest size (while the page is not too crowded)
_ONE_WEIGHT = {PATRICK}  # fonts with a single weight


def _wrap(words, fits):
    """Greedy lines of `words` that fit, then evened out: the narrowest width with the same number of lines."""
    def greedy(limit):
        lines, cur = [], []
        for wd in words:
            if cur and not fits(" ".join(cur + [wd]), limit):
                lines.append(" ".join(cur))
                cur = [wd]
            else:
                cur.append(wd)
        return lines + ([" ".join(cur)] if cur else [])
    return greedy, greedy(1.0)


def _join(parts, gap, align):
    """One text image (30 px margin, like text_img) of text images stacked with `gap`, aligned l / c / r."""
    w = max(_vis_w(p) for p in parts)
    h = sum(_h(p) for p in parts) + gap * (len(parts) - 1)
    out = Image.new("RGBA", (int(w) + 60, int(h) + 60), (0, 0, 0, 0))
    y = 30
    for p in parts:
        x = 30 if align == "l" else 30 + (w - _vis_w(p)) / 2 if align == "c" else 30 + w - _vis_w(p)
        out.alpha_composite(p, (int(round(x - 30)), int(round(y - 30))))
        y += _h(p) + gap
    return out


def _beside(a, b, gap):
    """Two text images on one line, bottoms level (the word and its IPA)."""
    h = max(_h(a), _h(b))
    out = Image.new("RGBA", (_vis_w(a) + gap + _vis_w(b) + 60, int(h) + 60), (0, 0, 0, 0))
    out.alpha_composite(a, (0, int(h - _h(a))))
    out.alpha_composite(b, (_vis_w(a) + gap, int(h - _h(b) - 2)))
    return out


def _pad_below(im, px):
    """A text image with `px` of empty room added under its letters (for a mark drawn under the word)."""
    if px <= 0:
        return im
    out = Image.new("RGBA", (im.width, im.height + int(px)), (0, 0, 0, 0))
    out.alpha_composite(im, (0, 0))
    return out


def _pad_above(im, px):
    """A text image with `px` of empty room added over its letters."""
    if px <= 0:
        return im
    out = Image.new("RGBA", (im.width, im.height + int(px)), (0, 0, 0, 0))
    out.alpha_composite(im, (0, int(px)))
    return out


def _entry(w, *args, **kw):
    return _again(_entry_img, w, *args, **kw)


def _entry_img(w, k, f_en, c_en, c_ipa, en=64, ipa=34, w_en="Bold", align="l", wrap=None, f_def=None, head_gap=0):
    """(word image, IPA image or None). A word / idiom with an English meaning (`def`) becomes ONE block: the word
    with its IPA beside it, then the meaning wrapped in a few even lines (the IPA is then None). `wrap` = the width
    the design has for it (px); without it the meaning wraps at DEF_WRAP x k. head_gap = extra room under the word
    line (px) before what comes under it (IPA / meaning), for a mark drawn under the word."""
    e = _unsaid(w, "en", _t(f_en, w["en"], en * k, c_en, w_en))
    i = _unsaid(w, "en", _ipa(w["ipa"], ipa * k, c_ipa), "ipa") if w.get("ipa") else None
    if not w.get("def"):
        return (_pad_below(e, head_gap) if i is not None else e), i
    # readable on a phone (DEF_MIN), unless the page is crowded; always clearly smaller than the word itself
    size = min(max(en * k * DEF_SIZE, _taller(DEF_MIN) * min(1.0, k / 0.55)), en * k * 0.75)
    f_def = f_def or f_en  # a script word font gets a plain font for its meaning
    weight = "Regular" if f_def in _ONE_WEIGHT else "Medium"
    limit = wrap or DEF_WRAP * k

    def img(s):
        return _t(f_def, s, size, c_ipa, weight)

    greedy, lines = _wrap(w["def"].split(), lambda s, f: _vis_w(img(s)) <= limit * f)
    for f in (0.95, 0.9, 0.85, 0.8, 0.75, 0.7):  # even lines: as narrow as possible with no extra line
        narrower = greedy(f)
        if len(lines) < 2 or len(narrower) != len(lines):
            break
        lines = narrower
    head = e
    if i is not None:
        head = _beside(e, i, int(14 * k)) if _vis_w(e) + _vis_w(i) <= limit * 1.1 else _join([e, i], 6, align)
    return _join([_pad_below(head, head_gap)] + [_unsaid(w, "def", img(s)) for s in lines], int(max(6, 12 * k)),
                 align), None


_GAP = "    "  # the room left between two meanings for the bar


def _bar_line(parts, size, col, font, weight, bar):
    """Meanings on one line, sharing one baseline, a short bar between them (the first meaning on the right)."""
    if len(parts) < 2:
        return _t(font, parts[0] if parts else "", size, col, weight)
    line = _t(font, _GAP.join(parts), size, col, weight)
    widths = [_vis_w(_t(font, a, size, col, weight)) for a in parts]
    gap = max(8.0, (_vis_w(line) - sum(widths)) / (len(parts) - 1))
    out = line.copy()
    d = ImageDraw.Draw(out)
    bw, bh = max(3.0, size * 0.09), _h(line) * 0.78
    cy = out.height / 2
    x = 30 + _vis_w(line)  # right edge of the letters
    for wd in widths[:-1]:
        x -= wd + gap / 2  # the middle of the gap after this meaning (right to left)
        d.rounded_rectangle([x - bw / 2, cy - bh / 2, x + bw / 2, cy + bh / 2], bw / 2,
                            fill=tuple(bar or _mix(col, (255, 255, 255), 0.45)) + (255,))
        x -= gap / 2
    return out


_BAR = object()  # a bar between two meanings, while a meaning is wrapped


def _ar_img(w, *args, **kw):
    return _again(_ar_lines, w, *args, **kw)


def _ar_lines(w, *args, **kw):
    """_meanings, empty while the Arabic is hidden (🎬 videos)."""
    return _unsaid(w, "ar", _meanings(w, *args, **kw))


def _meanings(w, size, col, font, weight="Bold", bar=None, max_w=None, align="c"):
    """The Arabic meaning. Several meanings (the sheet's "متين | مُعمّر | دائم" -> w["alts"]) are written on one
    line with a short bar in `bar` (default: the text colour, lighter) between them, the first one on the right.
    With max_w, a line too wide breaks into two centred lines: between two meanings when that fits (one meaning per
    line), else between two words as evenly as possible (never next to a bar): big type on two lines instead of
    small type on one."""
    alts = w.get("alts") or [w["ar"]]
    one = _bar_line(alts, size, col, font, weight, bar)
    if not max_w or _vis_w(one) <= max_w:
        return one
    toks = []
    for j, a in enumerate(alts):
        if j:
            toks.append(_BAR)
        toks += a.split()

    def segs(ts):  # tokens -> the meanings of one line
        out, cur = [], []
        for t in ts:
            if t is _BAR:
                out.append(" ".join(cur))
                cur = []
            else:
                cur.append(t)
        return out + [" ".join(cur)]

    def split(i, at_bar):
        a_, b_ = (toks[:i], toks[i + 1:]) if at_bar else (toks[:i], toks[i:])
        l1, l2 = (_bar_line(segs(a_), size, col, font, weight, bar), _bar_line(segs(b_), size, col, font, weight, bar))
        return max(_vis_w(l1), _vis_w(l2)), l1, l2

    # 1st choice: break between two meanings (they then sit on their own lines, the bar is not needed)
    bars = [split(i, True) for i, t in enumerate(toks) if t is _BAR]
    best = min(bars, key=lambda b: b[0]) if bars else None
    if best is None or best[0] > max_w * 1.3:  # else between two words (never next to a bar), as even as possible
        words = [split(i, False) for i in range(1, len(toks)) if toks[i] is not _BAR and toks[i - 1] is not _BAR]
        if words:
            best = min(words + ([best] if best else []), key=lambda b: b[0])
    if best is None or best[0] >= _vis_w(one):
        return one
    return _join([best[1], best[2]], int(size * 0.06), align)  # the two lines of one meaning sit close


def _row_texts(w, k, f_en, f_ar, c_en, c_ipa, c_ar, en=64, ipa=34, ar=58, w_en="Bold", w_ar="Bold", align="l",
               wrap=None, f_def=None, head_gap=0):
    if _high() > S and wrap is None:  # a taller page: one longer line leaves room for bigger type
        wrap = max(DEF_WRAP * k, 640)
    e, i = _entry(w, k, f_en, c_en, c_ipa, en, ipa, w_en, align, wrap, f_def, head_gap)
    a = _ar_img(w, ar * k, c_ar, f_ar, w_ar)
    return e, i, a


def _side_by_side(fr, e, i, a, xl, xr, cy, gap=8):
    """English (+ IPA under it) on the left, Arabic on the right, centred on cy."""
    if i is not None:
        hh = _h(e) + gap + _h(i)
        _put(fr, e, xl, cy - hh / 2 + _h(e) / 2)
        _put(fr, i, xl, cy + hh / 2 - _h(i) / 2)
    else:
        _put(fr, e, xl, cy)
    _put(fr, a, xr, cy, "r")


def _sbs_need(e, i, a, box_w, box_h, gap=8, mid=40):
    w = _vis_w(e) if i is None else max(_vis_w(e), _vis_w(i))
    h = max(_h(e) + (gap + _h(i) if i is not None else 0), _h(a))
    return (w + mid + _vis_w(a)) / box_w, h / box_h


TWO_GAIN = 1.12  # a page goes to two lines per row when that makes its type at least this much bigger


def _two_need(e, i, a, box_w, box_h, gap=8, gap2=12):
    """Two lines per row: the English (+ IPA) on top, the Arabic under it, each with the whole row width."""
    w = max(_vis_w(e), _vis_w(i) if i is not None else 0, _vis_w(a))
    h = _h(e) + (gap + _h(i) if i is not None else 0) + gap2 + _h(a)
    return w / box_w, h / box_h


def _two_lines(fr, e, i, a, xl, xr, cy, gap=8, gap2=12):
    """English (+ IPA) on the left, the Arabic under it on the right; the block centred on cy. With the Stacked
    arrangement every line is centred between xl and xr instead (the word, then its meaning under it)."""
    hh = _h(e) + (gap + _h(i) if i is not None else 0) + gap2 + _h(a)
    y = cy - hh / 2
    mid = _OPT.get("layout") == "stack"
    xe, xa, ae, aa = ((xl + xr) / 2, (xl + xr) / 2, "c", "c") if mid else (xl, xr, "l", "r")
    _put(fr, e, xe, y + _h(e) / 2, ae)
    y += _h(e)
    if i is not None:
        _put(fr, i, xe, y + gap + _h(i) / 2, ae)
        y += gap + _h(i)
    _put(fr, a, xa, y + gap2 + _h(a) / 2, aa)


def _row_fit(words, make, box_w, box_h, k_max=1.15):
    """(k, two_lines) for a page of rows: side by side (English left, Arabic right) when that keeps the type big,
    else two lines per row, so one long idiom or a few Arabic meanings do not shrink the whole page. The Stacked
    arrangement always takes two lines."""
    k_max = _taller(k_max)
    k_side = _common(words, lambda w, k: _sbs_need(*make(w, k), box_w, box_h), k_max)
    k_two = _common(words, lambda w, k: _two_need(*make(w, k), box_w, box_h), k_max)
    if _OPT.get("layout") == "stack" or k_two > k_side * TWO_GAIN:
        return k_two, True
    return k_side, False


# ---------------------------------------------------------------- designs
def _draw_cards(page, pal, handle, n, of):
    """Deep base colour, white rounded cards, an accent number badge; English left, Arabic right."""
    dk, ac, ac2 = _tones(pal)
    fr = _gradient(_mix(dk, (0, 0, 0), -0.0), _mix(dk, (0, 0, 0), 0.35), angle=20)
    d = ImageDraw.Draw(fr)
    for r_, a_ in ((420, 18), (260, 14)):  # soft rings in a corner
        d.ellipse([S - r_, -r_ * 0.6, S + r_, r_ * 1.4], outline=_mix(dk, ac, 0.18), width=a_)
    y = _header(fr, page, 70, ac, (235, 235, 245), POPPINS_K, PLEX_B, weight_t="Black")
    words = page["words"]
    ys, rh = _rows(max(y + 20, 200 if page.get("title") else 80), S - 100, len(words), 18)
    rh = min(rh, 200)
    total = len(words) * rh + 18 * (len(words) - 1)
    top = (max(y + 20, 200 if page.get("title") else 80) + S - 100) / 2 - total / 2
    badge = min(78, rh * 0.62)
    xl, xr = 60 + 30 + badge + 28, S - 60 - 36
    k = _common(words, lambda w, k: _sbs_need(*_row_texts(w, k, POPPINS_B, PLEX_B, dk, (120, 120, 140), dk),
                                              xr - xl, rh * 0.78), k_max=1.15)
    for j, w in enumerate(words):
        yy = top + j * (rh + 18)
        _card(fr, 60, yy, S - 120, rh, min(36, rh / 2.6), (255, 255, 255))
        bm = _circle_mask(badge)
        fr.alpha_composite(_colored(bm, ac), (int(60 + 30), int(yy + rh / 2 - badge / 2)))
        _put(fr, _t(POPPINS_K, str(j + 1), badge * 0.5, _readable(ac), "Black"), 60 + 30 + badge / 2, yy + rh / 2,
             "c")
        _side_by_side(fr, *_row_texts(w, k, POPPINS_B, PLEX_B, dk, (120, 120, 140), dk), xl, xr, yy + rh / 2)
    _footer(fr, handle, n, of, _mix((255, 255, 255), dk, 0.25))
    return fr


def _grid_shape(n):
    return {1: (1, 1), 2: (1, 2), 3: (1, 3), 4: (2, 2)}.get(n, (2, 3))


def _draw_grid(page, pal, handle, n, of):
    """Flashcards in a grid (2 x 3 for 5-6 words): the word, its IPA, a line, the meaning."""
    dk, ac, ac2 = _tones(pal)
    fr = Image.new("RGBA", (S, S), _mix(ac, (255, 255, 255), 0.55) + (255,))
    d = ImageDraw.Draw(fr)
    for x in range(-S, S, 46):  # light diagonal stripes
        d.line([(x, S), (x + S, 0)], fill=_mix(ac, (255, 255, 255), 0.42), width=14)
    y = _header(fr, page, 64, dk, _mix(dk, (255, 255, 255), 0.25), POPPINS_K, PLEX_B, weight_t="Black")
    words = page["words"]
    cols, rows = _grid_shape(len(words))
    top, bot, m, g = max(y + 16, 70), S - 96, 60, 26
    cw = (S - 2 * m - g * (cols - 1)) / cols
    ch = min((bot - top - g * (rows - 1)) / rows, cw * 1.05)
    top = (top + bot) / 2 - (ch * rows + g * (rows - 1)) / 2

    def need(w, k):
        e, i, a = _row_texts(w, k, POPPINS_B, PLEX_B, dk, (110, 110, 130), dk, en=70, ipa=34, ar=62, align="c",
                             wrap=cw - 50)
        h = _h(e) + 14 + (_h(i) + 14 if i is not None else 0) + 30 + _h(a)
        return max(_vis_w(e), _vis_w(i) if i is not None else 0, _vis_w(a)) / (cw - 50), h / (ch - 60)

    k = _common(words, need, k_max=1.4)
    for j, w in enumerate(words):
        r, c = divmod(j, cols)
        x0, y0 = m + c * (cw + g), top + r * (ch + g)
        _card(fr, x0, y0, cw, ch, 30, (255, 255, 255))
        strip = _round_mask(cw, ch, 30)  # the card's own top edge in the base colour
        strip.paste(0, (0, 16, strip.width, strip.height))
        fr.alpha_composite(_colored(strip, dk), (int(x0), int(y0)))
        e, i, a = _row_texts(w, k, POPPINS_B, PLEX_B, dk, (110, 110, 130), dk, en=70, ipa=34, ar=62, align="c",
                             wrap=cw - 50)
        parts = [e] + ([i] if i is not None else []) + ["line", a]
        hh = _h(e) + 14 + (_h(i) + 14 if i is not None else 0) + 30 + _h(a)
        yy, cx = y0 + ch / 2 - hh / 2 + 6, x0 + cw / 2
        for p in parts:
            if p == "line":
                d.rounded_rectangle([cx - 36, yy + 8, cx + 36, yy + 14], 3, fill=ac2 if ac2 != ac else ac)
                yy += 30
                continue
            _put(fr, p, cx, yy + _h(p) / 2, "c")
            yy += _h(p) + 14
    _footer(fr, handle, n, of, dk)
    return fr


def _draw_table(page, pal, handle, n, of):
    """A clean two-column table: header band English | العربية, striped rows."""
    dk, ac, ac2 = _tones(pal)
    fr = Image.new("RGBA", (S, S), (246, 246, 250, 255))
    d = ImageDraw.Draw(fr)
    d.rectangle([0, 0, S, 250 if page.get("title") else 0], fill=dk)
    y = _header(fr, page, 64, (255, 255, 255), ac, POPPINS_K, PLEX_B, weight_t="Black") if page.get("title") else 40
    words = page["words"]
    x0, x1 = 60, S - 60
    top = max(y, 250) + 40 if page.get("title") else 60
    head = 76
    _card(fr, x0, top, x1 - x0, S - 110 - top, 26, (255, 255, 255))
    d.rounded_rectangle([x0, top, x1, top + head], 26, fill=ac)
    d.rectangle([x0, top + head - 26, x1, top + head], fill=ac)
    hc = _readable(ac)
    _put(fr, _t(POPPINS_B, "English", 34, hc), x0 + 40, top + head / 2)
    _put(fr, _t(PLEX_B, "العربية", 36, hc), x1 - 40, top + head / 2, "r")
    ys, rh = _rows(top + head, S - 110, len(words), 0)
    mid = (x0 + x1) / 2
    k = _common(words, lambda w, k: (
        lambda e, i, a: (max(_vis_w(e) + (_vis_w(i) + 18 if i is not None else 0), 1) / (mid - x0 - 60),
                         _vis_w(a) / (x1 - mid - 60), max(_h(e), _h(a)) / (rh * (0.84 if w.get("def") else 0.62))))(
        *_row_texts(w, k, POPPINS_B, PLEX_B, dk, (120, 120, 140), dk, en=56, ipa=32, ar=54,
                     wrap=mid - x0 - 60)), k_max=1.2)
    for j, (yy, w) in enumerate(zip(ys, words)):
        if j % 2:
            d.rectangle([x0, yy, x1, yy + rh], fill=_mix(ac, (255, 255, 255), 0.82))
        if j:
            d.line([(x0 + 24, yy), (x1 - 24, yy)], fill=(225, 225, 232), width=2)
        e, i, a = _row_texts(w, k, POPPINS_B, PLEX_B, dk, (120, 120, 140), dk, en=56, ipa=32, ar=54,
                     wrap=mid - x0 - 60)
        _put(fr, e, x0 + 40, yy + rh / 2)
        if i is not None:
            _put(fr, i, x0 + 40 + _vis_w(e) + 18, yy + rh / 2 + (_h(e) - _h(i)) / 2 - 2)
        _put(fr, a, x1 - 40, yy + rh / 2, "r")
    d.line([(mid, top + head + 16), (mid, S - 126)], fill=(225, 225, 232), width=2)
    _footer(fr, handle, n, of, dk)
    return fr


def _draw_notebook(page, pal, handle, n, of):
    """A sheet of lined paper: red margin, hand-written words, a highlighter stroke on the title."""
    dk, ac, ac2 = _tones(pal)
    fr = Image.new("RGBA", (S, S), (253, 251, 243, 255))
    d = ImageDraw.Draw(fr)
    line = (190, 210, 235)
    for yy in range(120, S, 64):
        d.line([(0, yy), (S, yy)], fill=line, width=2)
    d.line([(118, 0), (118, S)], fill=(232, 120, 120), width=3)
    for yy in (180, S / 2, S - 180):  # punched holes
        d.ellipse([34, yy - 18, 70, yy + 18], fill=(225, 222, 212))
    ink, red = (30, 50, 110), (190, 40, 40)
    y = 60
    if page.get("title"):
        t = _fit_one(lambda s: _t(PATRICK, page["title"], s, ink, "Regular"), 88, S - 260)
        hl = Image.new("L", (_vis_w(t) + 40, int(_h(t) * 0.55)), 0)
        ImageDraw.Draw(hl).rounded_rectangle([0, 0, hl.width - 1, hl.height - 1], 18, fill=255)
        fr.alpha_composite(_colored(hl, ac, 0.75), (int(S / 2 + 30 - hl.width / 2), int(y + _h(t) * 0.45)))
        _put(fr, t, S / 2 + 30, y + _h(t) / 2, "c")
        y += _h(t) + 18
    if page.get("sub"):
        st = _fit_one(lambda s: _t(PATRICK, page["sub"], s, (90, 90, 110), "Regular"), 44, S - 260)
        _put(fr, st, S / 2 + 30, y + _h(st) / 2, "c")
        y += _h(st) + 16
    words = page["words"]
    xl, xr = 150, S - 70
    ys, rh = _rows(y + 24, S - 100, len(words), 10)
    rh = min(rh, 190)
    top = (y + 24 + S - 100) / 2 - (rh * len(words) + 10 * (len(words) - 1)) / 2
    k = _common(words, lambda w, k: _sbs_need(*_row_texts(w, k, PATRICK, RUQAA, ink, red, red, en=78, ipa=32,
                                                          ar=66, w_en="Regular"), xr - xl - 60, rh * 0.85),
                k_max=1.1)
    for j, w in enumerate(words):
        cy = top + j * (rh + 10) + rh / 2
        num = _t(PATRICK, f"{j + 1}.", 52 * min(1, k + 0.1), (150, 150, 165), "Regular")
        _put(fr, num, xl, cy)
        e, i, a = _row_texts(w, k, PATRICK, RUQAA, ink, (110, 110, 130), red, en=78, ipa=32, ar=66, w_en="Regular")
        _side_by_side(fr, e, i, a, xl + 60, xr, cy)
        dash = xl + 60 + max(_vis_w(e), _vis_w(i) if i is not None else 0) + 26
        if dash < xr - _vis_w(a) - 40:
            for xx in range(int(dash), int(xr - _vis_w(a) - 26), 22):
                d.line([(xx, cy), (xx + 10, cy)], fill=(170, 170, 185), width=3)
    _footer(fr, handle, n, of, (110, 110, 130), font=PATRICK)
    return fr


def _draw_minimal(page, pal, handle, n, of):
    """Cream page, elegant serif words, thin rules, the meaning in a calm Arabic face."""
    dk, ac, ac2 = _tones(pal)
    bg = (247, 243, 236)
    fr = Image.new("RGBA", (S, S), bg + (255,))
    d = ImageDraw.Draw(fr)
    d.rectangle([28, 28, S - 28, S - 28], outline=_mix(dk, bg, 0.7), width=2)
    ink = _mix(dk, (0, 0, 0), 0.25) if _lum(dk) > 0.08 else dk
    y = 80
    if page.get("title"):
        t = _fit_one(lambda s: _t(PLAYFAIR, page["title"], s, ink, "Bold"), 80, S - 200)
        _put(fr, t, S / 2, y + _h(t) / 2, "c")
        y += _h(t) + 22
    if page.get("sub"):
        st = _fit_one(lambda s: _t(MESSIRI, page["sub"], s, _mix(ink, bg, 0.4), "Medium"), 38, S - 200)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 16
    if page.get("title") or page.get("sub"):
        d.line([(S / 2 - 50, y + 6), (S / 2 + 50, y + 6)], fill=ac if _lum(ac) < 0.6 else _mix(ac, dk, 0.5),
               width=4)
        y += 30
    words = page["words"]
    xl, xr = 100, S - 100
    ys, rh = _rows(y + 10, S - 110, len(words), 0)
    k = _common(words, lambda w, k: _sbs_need(*_row_texts(w, k, PLAYFAIR, MESSIRI, ink, _mix(ink, bg, 0.5), ink,
                                                          en=62, ipa=30, ar=56, w_ar="SemiBold"), xr - xl,
                                              rh * 0.72), k_max=1.15)
    for j, (yy, w) in enumerate(zip(ys, words)):
        if j:
            d.line([(xl, yy), (xr, yy)], fill=_mix(ink, bg, 0.82), width=2)
        _side_by_side(fr, *_row_texts(w, k, PLAYFAIR, MESSIRI, ink, _mix(ink, bg, 0.5), ink, en=62, ipa=30,
                                      ar=56, w_ar="SemiBold"), xl, xr, yy + rh / 2)
    _footer(fr, handle, n, of, _mix(ink, bg, 0.45), y=S - 66, font=PLAYFAIR)
    return fr


def _chalk(im, seed=3):
    """Chalk texture: holes in the letters."""
    a = np.array(im.split()[3], np.float32)
    rng = np.random.default_rng(seed)
    a *= np.clip(rng.normal(0.88, 0.22, a.shape), 0.25, 1.0)
    out = im.copy()
    out.putalpha(Image.fromarray(a.astype(np.uint8)))
    return out


def _draw_chalk(page, pal, handle, n, of):
    """A green chalkboard in a wooden frame; white chalk words, yellow Arabic, chalk tick boxes."""
    board, chalk, yel = (38, 66, 54), (246, 246, 238), (255, 222, 110)
    rng = np.random.default_rng(7)
    arr = np.full((S, S, 3), board, np.float32) + rng.normal(0, 5, (S, S, 1))
    fr = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
    smudge = Image.new("L", (S, S), 0)
    ds = ImageDraw.Draw(smudge)
    for _ in range(9):
        x, y, r = rng.integers(0, S), rng.integers(0, S), rng.integers(120, 300)
        ds.ellipse([x - r, y - r * 0.4, x + r, y + r * 0.4], fill=int(rng.integers(10, 26)))
    fr.alpha_composite(_colored(smudge.filter(ImageFilter.GaussianBlur(40)), (255, 255, 255)))
    d = ImageDraw.Draw(fr)
    d.rectangle([0, 0, S - 1, S - 1], outline=(120, 80, 44), width=26)
    d.rectangle([26, 26, S - 27, S - 27], outline=(84, 54, 28), width=4)
    y = 70
    if page.get("title"):
        t = _chalk(_fit_one(lambda s: _t(PATRICK, page["title"], s, chalk, "Regular"), 92, S - 200))
        _put(fr, t, S / 2, y + _h(t) / 2, "c")
        y += _h(t) + 4
        d.line([(S / 2 - _vis_w(t) / 2, y), (S / 2 + _vis_w(t) / 2, y + 4)], fill=yel, width=5)
        y += 22
    if page.get("sub"):
        st = _chalk(_fit_one(lambda s: _t(PATRICK, page["sub"], s, (210, 220, 210), "Regular"), 44, S - 200))
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 14
    words = page["words"]
    xl, xr = 120, S - 90
    ys, rh = _rows(y + 16, S - 100, len(words), 8)
    rh = min(rh, 190)
    top = (y + 16 + S - 100) / 2 - (rh * len(words) + 8 * (len(words) - 1)) / 2
    k = _common(words, lambda w, k: _sbs_need(*_row_texts(w, k, PATRICK, RUQAA, chalk, (190, 205, 195), yel,
                                                          en=80, ipa=32, ar=68, w_en="Regular"), xr - xl,
                                              rh * 0.85), k_max=1.1)
    for j, w in enumerate(words):
        cy = top + j * (rh + 8) + rh / 2
        bx = 66
        d.rectangle([bx, cy - 16, bx + 32, cy + 16], outline=(220, 225, 215), width=3)
        d.line([(bx + 6, cy), (bx + 14, cy + 10), (bx + 34, cy - 18)], fill=(160, 240, 170), width=5)
        e, i, a = _row_texts(w, k, PATRICK, RUQAA, chalk, (190, 205, 195), yel, en=80, ipa=32, ar=68,
                             w_en="Regular")
        _side_by_side(fr, _chalk(e, j), _chalk(i, j + 9) if i is not None else None, _chalk(a, j + 3), xl, xr, cy)
    _footer(fr, handle, n, of, (200, 210, 200), y=S - 62, font=PATRICK)
    return fr


def _draw_poster(page, pal, handle, n, of):
    """Bold and loud: a big title block in the accent, the words as stacked pills, meanings in accent bubbles."""
    dk, ac, ac2 = _tones(pal)
    fr = Image.new("RGBA", (S, S), dk + (255,))
    d = ImageDraw.Draw(fr)
    for r in range(0, S + 60, 60):  # dot grid
        for c in range(0, S + 60, 60):
            d.ellipse([c - 3, r - 3, c + 3, r + 3], fill=_mix(dk, (255, 255, 255), 0.08))
    y = 56
    if page.get("title"):
        t = _fit_one(lambda s: _t(POPPINS_K, page["title"].upper(), s, dk, "Black"), 82, S - 200)
        bw, bh = _vis_w(t) + 70, _h(t) + 44
        blk = _round_mask(bw, bh, 18)
        _shadow(fr, blk, S / 2 - bw / 2, y, blur=2, alpha=0.9, dy=10)
        fr.alpha_composite(_colored(blk, ac), (int(S / 2 - bw / 2), int(y)))
        _put(fr, t, S / 2, y + bh / 2, "c")
        y += bh + 22
    if page.get("sub"):
        st = _fit_one(lambda s: _t(TAJAWAL, page["sub"], s, (255, 255, 255), "Bold"), 40, S - 200)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 12
    words = page["words"]
    x0, x1 = 60, S - 60
    ys, rh = _rows(y + 18, S - 96, len(words), 16)
    rh = min(rh, 170)
    top = (y + 18 + S - 96) / 2 - (rh * len(words) + 16 * (len(words) - 1)) / 2
    split = x0 + (x1 - x0) * 0.6

    def texts(w, k):
        return _row_texts(w, k, MONTSERRAT, ALEXANDRIA, (255, 255, 255), _mix(ac, (255, 255, 255), 0.4),
                          _readable(ac2), en=62, ipa=30, ar=56, w_en="ExtraBold", w_ar="Bold")

    k = _common(words, lambda w, k: (lambda e, i, a: (
        (max(_vis_w(e), _vis_w(i) if i is not None else 0)) / (split - x0 - 60), _vis_w(a) / (x1 - split - 50),
        (_h(e) + (_h(i) + 6 if i is not None else 0)) / (rh * 0.84)))(*texts(w, k)), k_max=1.2)
    for j, w in enumerate(words):
        yy = top + j * (rh + 16)
        pill = _round_mask(x1 - x0, rh, rh / 2)
        fr.alpha_composite(_colored(pill, _mix(dk, (255, 255, 255), 0.12)), (x0, int(yy)))
        bub = _round_mask(x1 - split, rh - 20, (rh - 20) / 2)
        fr.alpha_composite(_colored(bub, ac2), (int(split - 10), int(yy + 10)))
        e, i, a = texts(w, k)
        if i is not None:
            hh = _h(e) + 6 + _h(i)
            _put(fr, e, x0 + 44, yy + rh / 2 - hh / 2 + _h(e) / 2)
            _put(fr, i, x0 + 44, yy + rh / 2 + hh / 2 - _h(i) / 2)
        else:
            _put(fr, e, x0 + 44, yy + rh / 2)
        _put(fr, a, (split - 10 + x1) / 2, yy + rh / 2, "c")
    _footer(fr, handle, n, of, _mix((255, 255, 255), dk, 0.3))
    return fr


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _blob_bg(base, blobs, blur=110):
    """A base colour with big soft colour blobs [(x, y, r, colour, strength)] (drawn at 1/4 size: fast and smooth)."""
    q = 4
    im = Image.new("RGBA", (S // q, S // q), tuple(base) + (255,))
    for x, y, r, col, k in blobs:
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).ellipse([(x - r) / q, (y - r) / q, (x + r) / q, (y + r) / q], fill=int(255 * k))
        im.alpha_composite(_colored(m.filter(ImageFilter.GaussianBlur(blur / q)), col))
    return im.resize((S, S), Image.BICUBIC)


def _grain(im, sigma=6, seed=11):
    arr = np.array(im.convert("RGB"), np.float32)
    arr += np.random.default_rng(seed).normal(0, sigma, arr.shape[:2] + (1,))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")


def _hard_shadow(fr, mask, x, y, d=10, col=(0, 0, 0)):
    fr.alpha_composite(_colored(mask, col), (int(x + d), int(y + d)))


def _box(fr, x, y, w, h, r, fill, border=5, shadow=10):
    """Neo-brutal box: flat fill, thick black border, hard offset shadow."""
    m = _round_mask(w, h, r)
    if shadow:
        _hard_shadow(fr, m, x, y, shadow)
    fr.alpha_composite(_colored(m, (0, 0, 0)), (int(x), int(y)))
    fr.alpha_composite(_colored(_round_mask(w - 2 * border, h - 2 * border, max(1, r - border)), fill),
                       (int(x + border), int(y + border)))


def _stack(fr, parts, cx, top, gap, anchor="c"):
    """Text images one under the other from `top` (x = left / centre / right per anchor)."""
    y = top
    for p in parts:
        _put(fr, p, cx, y + _h(p) / 2, anchor)
        y += _h(p) + gap
    return y


def _draw_glass(page, pal, handle, n, of):
    """iOS-style glass: a soft colour mesh, frosted rounded panes with a fine light edge, white type."""
    dk, ac, ac2 = _tones(pal)
    fr = _blob_bg(_mix(dk, (0, 0, 0), 0.25), [(120, 120, 460, _mix(dk, (255, 255, 255), 0.4), 0.9),
                                              (1020, 360, 300, ac, 0.45), (960, 1060, 420, ac2, 0.35),
                                              (160, 980, 420, _mix(dk, (255, 255, 255), 0.22), 0.9)])
    fr = _grain(fr, 3)
    soft = fr.filter(ImageFilter.GaussianBlur(26))
    white = (255, 255, 255)
    y = _header(fr, page, 70, white, _mix(white, ac, 0.35), INTER, VAZIR, weight_t="ExtraBold")
    words = page["words"]
    top0 = max(y + 22, 80)
    ys, rh = _rows(top0, S - 100, len(words), 16)
    rh = min(rh, 190)
    top = (top0 + S - 100) / 2 - (rh * len(words) + 16 * (len(words) - 1)) / 2
    xl, xr = 60 + 100, S - 60 - 40
    ipa_c = _mix(white, dk, 0.3)
    k = _common(words, lambda w, k: _sbs_need(*_row_texts(w, k, INTER, VAZIR, white, ipa_c, white, w_en="SemiBold"),
                                              xr - xl, rh * 0.74), k_max=1.15)
    for j, w in enumerate(words):
        yy = int(top + j * (rh + 16))
        m = _round_mask(S - 120, rh, min(40, rh / 2.4))
        _shadow(fr, m, 60, yy, blur=24, alpha=0.22, dy=12)
        pane = soft.crop((60, yy, S - 60, yy + int(rh)))
        pane.alpha_composite(Image.new("RGBA", pane.size, _mix(dk, (0, 0, 0), 0.2) + (70,)))
        pane.alpha_composite(Image.new("RGBA", pane.size, (255, 255, 255, 34)))
        pane.putalpha(m)
        fr.alpha_composite(pane, (60, yy))
        fr.alpha_composite(_colored(_round_mask(S - 120, rh, min(40, rh / 2.4), outline=2), white, 0.45), (60, yy))
        d = min(64, rh * 0.5)
        fr.alpha_composite(_colored(_circle_mask(d), white, 0.22), (int(60 + 30), int(yy + rh / 2 - d / 2)))
        _put(fr, _t(INTER, str(j + 1), d * 0.46, white, "Bold"), 60 + 30 + d / 2, yy + rh / 2, "c")
        _side_by_side(fr, *_row_texts(w, k, INTER, VAZIR, white, ipa_c, white, w_en="SemiBold"), xl, xr,
                      yy + rh / 2)
    _footer(fr, handle, n, of, _mix(white, dk, 0.25), font=INTER)
    return fr


def _bento_tiles(n, top, bottom, m=60, g=18):
    """Tile rectangles (x, y, w, h) for n words: rows of two with alternating wide / narrow tiles, an odd last one
    full width."""
    rows = (n + 1) // 2
    th = (bottom - top - g * (rows - 1)) / rows
    out, inner = [], S - 2 * m - g
    for r in range(rows):
        y = top + r * (th + g)
        if r == rows - 1 and n % 2:
            out.append((m, y, S - 2 * m, th))
            continue
        a = 0.58 if r % 2 == 0 else 0.42
        out += [(m, y, inner * a, th), (m + inner * a + g, y, inner * (1 - a), th)]
    return out


def _draw_bento(page, pal, handle, n, of):
    """Apple-keynote bento grid: a title tile and word tiles of mixed widths and colours."""
    dk, ac, ac2 = _tones(pal)
    bg = (240, 240, 244)
    fr = Image.new("RGBA", (S, S), bg + (255,))
    words = page["words"]
    top = 60
    if page.get("title") or page.get("sub"):
        th = 170 if page.get("sub") and page.get("title") else 130
        _card(fr, 60, top, S - 120, th, 34, dk, shadow=False)
        y = top + 34
        if page.get("title"):
            t = _fit_one(lambda s: _t(INTER, page["title"], s, ac, "ExtraBold"), 70, S - 220)
            _put(fr, t, 100, y + _h(t) / 2)
            y += _h(t) + 18
        if page.get("sub"):
            st = _fit_one(lambda s: _t(VAZIR, page["sub"], s, (255, 255, 255), "Medium"), 36, S - 220)
            _put(fr, st, 100, y + _h(st) / 2)
        top += th + 18
    tiles = _bento_tiles(len(words), top, S - 96)
    fills = [(255, 255, 255), ac, _mix(dk, (255, 255, 255), 0.12), _mix(ac2 if ac2 != ac else ac, (255, 255, 255),
                                                                          0.7)]
    order = [0, 1, 2, 3, 3, 0] if len(words) > 3 else [0, 1, 2]

    def texts(w, k, fill, tw):
        c = _readable(fill)
        sub = _mix(c, fill, 0.45)
        return _row_texts(w, k, INTER, VAZIR, c, sub, c, en=66, ipa=32, ar=60, w_en="Bold", wrap=tw - 64), sub

    def need(item, k):
        (w, (x, y, tw, th), fill) = item
        (e, i, a), _ = texts(w, k, fill, tw)
        h = 40 + _h(e) + (8 + _h(i) if i is not None else 0) + 24 + _h(a)
        return max(_vis_w(e), _vis_w(i) if i is not None else 0, _vis_w(a)) / (tw - 64), h / (th - 40)

    items = [(w, tiles[j], fills[order[j % len(order)]]) for j, w in enumerate(words)]
    k = _common(items, need, k_max=1.3)
    for j, (w, (x, y, tw, th), fill) in enumerate(items):
        _card(fr, x, y, tw, th, 30, fill, shadow=fill == (255, 255, 255))
        (e, i, a), sub = texts(w, k, fill, tw)
        _put(fr, _t(INTER, f"{j + 1:02d}", 24, sub, "SemiBold"), x + 32, y + 36)
        _stack(fr, [e] + ([i] if i is not None else []), x + 32, y + 62, 8, "l")
        _put(fr, a, x + tw - 32, y + th - 28 - _h(a) / 2, "r")
    _footer(fr, handle, n, of, _mix(dk, bg, 0.3), font=INTER)
    return fr


def _draw_swiss(page, pal, handle, n, of):
    """International typographic style: off-white, a strict grid, huge flush-left title, big numbers, one accent."""
    dk, ac, ac2 = _tones(pal)
    ps = _OPT.get("set") or {}
    bg, ink = ps.get("page", (243, 241, 236)), ps.get("ink", (17, 17, 17))
    red = next((c for c in (ac2, ac) if _contrast(c, bg) >= 3), None)
    if red is None:  # a light set: its accent deepened towards navy (still the set's colour), else ink
        red = _page_tones(pal)[3] if pal in MONO_SETS else dk
    fr = Image.new("RGBA", (S, _high()), bg + (255,))
    d = ImageDraw.Draw(fr)
    words = page["words"]
    _put(fr, _t(INTER, "VOCABULARY", 22, ink, "Bold"), 60, 66)
    _put(fr, _t(INTER, f"{len(words):02d} WORDS", 22, ink, "Bold"), S - 60, 66, "r")
    d.line([(60, 90), (S - 60, 90)], fill=ink, width=2)
    y = 116
    if page.get("title"):
        t = _fit_one(lambda s: _t(INTER, page["title"], s, ink, "Black"), 112, S - 120)
        _put(fr, t, 60, y + _h(t) / 2)
        y += _h(t) + 18
    if page.get("sub"):
        st = _fit_one(lambda s: _t(VAZIR, page["sub"], s, red, "Bold"), 38, S - 120)
        _put(fr, st, 60, y + _h(st) / 2)
        y += _h(st) + 14
    d.rectangle([60, y + 8, S - 60, y + 14], fill=ink)
    top = y + 14
    ys, rh = _rows(top, _high() - 100, len(words), 0)
    xl, xr = 170, S - 60
    grey = ps.get("grey", (120, 120, 120))
    def make(w, k):
        return _row_texts(w, k, INTER, VAZIR, ink, grey, ps.get("ar", ink), w_en="Bold", w_ar="Bold")

    k, two = _row_fit(words, make, xr - xl, rh * 0.72)
    for j, (yy, w) in enumerate(zip(ys, words)):
        if j:
            d.line([(60, yy), (S - 60, yy)], fill=ps.get("line", (190, 188, 182)), width=2)
        num = _t(INTER, f"{j + 1:02d}", min(56, rh * 0.42), red, "Black")
        _put(fr, num, 60, yy + rh / 2)
        (_two_lines if two else _side_by_side)(fr, *make(w, k), xl, xr, yy + rh / 2)
    d.line([(60, _high() - 92), (S - 60, _high() - 92)], fill=ink, width=2)
    _footer(fr, handle, n, of, ink, y=_high() - 60, font=INTER)
    return fr


def _draw_dictionary(page, pal, handle, n, of):
    """A bilingual dictionary page: guide words in the header, a double rule, entries (headword, IPA, meaning), a
    thumb-index tab with the first letter."""
    dk, ac, ac2 = _tones(pal)
    bg, ink, grey = (251, 248, 240), (28, 26, 24), (125, 118, 108)
    fr = Image.new("RGBA", (S, S), bg + (255,))
    d = ImageDraw.Draw(fr)
    words = page["words"]
    letter = (words[0]["en"][:1] or "A").upper()
    d.rounded_rectangle([S - 70, 300, S + 40, 430], 18, fill=dk)  # thumb tab
    _put(fr, _t(LITERATA, letter, 64, (255, 255, 255), "Bold"), S - 38, 365, "c")
    _put(fr, _t(LITERATA, words[0]["en"], 28, ink, "Bold"), 70, 70)
    if len(words) > 1:
        _put(fr, _t(LITERATA, words[-1]["en"], 28, ink, "Bold"), S - 70, 70, "r")
    y = 64
    if page.get("title"):
        t = _fit_one(lambda s: _t(LITERATA, page["title"], s, ink, "SemiBold"), 44, S - 520)
        _put(fr, t, S / 2, y + 6, "c")
    y = 108
    d.line([(70, y), (S - 70, y)], fill=ink, width=3)
    d.line([(70, y + 8), (S - 70, y + 8)], fill=ink, width=1)
    y += 30
    if page.get("sub"):
        st = _fit_one(lambda s: _t(AMIRI, page["sub"], s, dk, "Bold"), 40, S - 200)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 14
    xl, xr = 90, S - 110
    ys, rh = _rows(y + 6, S - 100, len(words), 0)

    def texts(w, k):
        e, i = _entry(w, k, LITERATA, ink, grey, en=58, ipa=32, wrap=xr - xl - 40)
        a = _t(AMIRI, w["ar"], 64 * k, dk, "Bold")
        return e, i, a

    k = _common(words, lambda w, k: (lambda e, i, a: (
        (_vis_w(e) + (_vis_w(i) + 20 if i is not None else 0)) / (xr - xl - 40), _vis_w(a) / (xr - xl - 120),
        (_h(e) + 10 + _h(a)) / (rh * 0.86)))(*texts(w, k)), k_max=1.1)
    for j, (yy, w) in enumerate(zip(ys, words)):
        e, i, a = texts(w, k)
        hh = _h(e) + 10 + _h(a)
        y0 = yy + rh / 2 - hh / 2
        _put(fr, e, xl, y0 + _h(e) / 2)
        if i is not None:
            _put(fr, i, xl + _vis_w(e) + 20, y0 + _h(e) - _h(i) / 2 - 2)
        sense = _t(LITERATA, f"{j + 1}.", 30 * k + 4, grey, "SemiBold")
        ya = y0 + _h(e) + 10 + _h(a) / 2
        _put(fr, sense, xl + 34, ya)
        _put(fr, a, xl + 34 + _vis_w(sense) + 16, ya)  # "1. meaning", as in a bilingual dictionary
        if j < len(words) - 1:
            for xx in range(xl, xr, 14):
                d.ellipse([xx, yy + rh - 2, xx + 3, yy + rh + 1], fill=(205, 198, 186))
    _footer(fr, handle, n, of, grey, y=S - 56, font=LITERATA)
    return fr


def _tail(d, x, y, col, right):
    s = 1 if right else -1
    d.polygon([(x, y), (x + s * 22, y), (x, y + 22)], fill=col)


def _draw_chat(page, pal, handle, n, of):
    """A messaging-app screen: the title as the chat name, each word asked in a bubble, the meaning answered."""
    dk, ac, ac2 = _tones(pal)
    ps = _OPT.get("set") or {}
    bg = ps.get("page", _mix(dk, (255, 255, 255), 0.9))
    fr = Image.new("RGBA", (S, _high()), bg + (255,))
    d = ImageDraw.Draw(fr)
    for r in range(150, _high(), 70):  # wallpaper doodles
        for c in range((r // 70) % 2 * 35, S, 70):
            d.ellipse([c - 4, r - 4, c + 4, r + 4], outline=_mix(dk, bg, 0.82), width=2)
    d.rectangle([0, 0, S, 130], fill=dk)
    av = 78
    fr.alpha_composite(_colored(_circle_mask(av), ac), (52, 26))
    name = page.get("title") or "Vocabulary"
    _put(fr, _t(INTER, name[:1].upper(), 40, _readable(ac), "ExtraBold"), 52 + av / 2, 65, "c")
    nm = _fit_one(lambda s: _t(INTER, name, s, (255, 255, 255), "Bold"), 38, S - 330)
    stx = page.get("sub") or "online"
    st = _fit_one(lambda s: _t(VAZIR, stx, s, _mix(ac, (255, 255, 255), 0.3), "Medium"), 26, S - 330)
    _put(fr, nm, 152, 50)
    _put(fr, st, 152, 92)
    words = page["words"]
    me = ac if _lum(ac) > 0.35 else _mix(ac, (255, 255, 255), 0.6)
    me_ink = ps.get("ink") or _readable(me)
    ask = (240, 241, 245) if ps.get("paper") else (255, 255, 255)  # the questions' bubbles
    top, bot, gap, pad = 158, _high() - 92, 12, 18

    def bubbles(k):
        out = []
        for w in words:
            e, i = _entry(w, k, INTER, ps.get("ink", (25, 25, 30)), ps.get("grey", (110, 110, 120)), en=48, ipa=27,
                          w_en="SemiBold", wrap=S * 0.5)
            a = _unsaid(w, "ar", _t(VAZIR, w["ar"], 46 * k, me_ink, "Bold"))
            lw = max(_vis_w(e), _vis_w(i) if i is not None else 0) + 2 * pad + 10
            lh = _h(e) + (_h(i) + 6 if i is not None else 0) + 2 * pad
            rw, rh = _vis_w(a) + 2 * pad + 96, _h(a) + 2 * pad
            out.append((e, i, a, lw, lh, rw, rh))
        return out

    # the answer comes in a little lower than the question (a chat, but each word takes ~1.5 bubbles of height);
    # a long word + answer that cannot share the width: the answer comes under the question (bigger type)
    def beside(b):
        return b[3] + b[5] + 30 <= S - 120

    def row_h(b):
        return (max(b[4], b[4] * 0.5 + b[6]) if beside(b) else b[4] + 10 + b[6]) + gap

    k = 1.35
    for _ in range(40):
        bs = bubbles(k)
        hh = sum(row_h(b) for b in bs) - gap
        if hh <= bot - top and all(max(b[3], b[5]) <= S - 120 for b in bs):
            break
        k *= 0.96
    y = top + max(0, (bot - top - hh) / 2)
    for j, b in enumerate(bs):
        e, i, a, lw, lh, rw, rh = b
        if not _hid(words[j], "en"):
            _card(fr, 60, y, lw, lh, 24, ask, shadow=False)
            _tail(d, 60, y, ask, False)
            _stack(fr, [e] + ([i] if i is not None else []), 60 + pad + 4, y + pad, 6, "l")
        x, yr = S - 60 - rw, y + (lh * 0.5 if beside(b) else lh + 10)
        if _hid(words[j], "ar"):
            y += row_h(b)
            continue
        _card(fr, x, yr, rw, rh, 24, me, shadow=False)
        _tail(d, S - 60, yr, me, True)
        _put(fr, a, S - 60 - pad - 4, yr + rh / 2, "r")
        tc = _mix(me_ink, me, 0.45)
        _put(fr, _t(INTER, f"10:{j * 3 + 2:02d}", 18, tc, "Medium"), x + pad, yr + rh - 20)
        tx, ty = x + pad + 52, yr + rh - 20
        for o in (0, 8):  # read ticks
            d.line([(tx + o, ty), (tx + o + 4, ty + 5), (tx + o + 12, ty - 6)], fill=tc, width=3)
        y += row_h(b)
    _footer(fr, handle, n, of, ps.get("grey", _mix(dk, bg, 0.35)), font=INTER)
    return fr


_NOTE_COLS = [(255, 233, 120), (255, 186, 196), (170, 222, 255), (186, 240, 196), (220, 200, 255), (255, 206, 150)]
_TILT = [-3.0, 2.2, -1.6, 2.8, -2.4, 1.4]


def _draw_sticky(page, pal, handle, n, of):
    """Sticky notes taped to a deep wall, a little tilted; the title on a paper strip."""
    dk, ac, ac2 = _tones(pal)
    fr = _grain(_gradient(_mix(dk, (255, 255, 255), 0.06), _mix(dk, (0, 0, 0), 0.3), angle=30), 4)
    words = page["words"]
    y = 50
    if page.get("title") or page.get("sub"):
        parts = []
        if page.get("title"):
            parts.append(_fit_one(lambda s: _t(FREDOKA, page["title"], s, (30, 30, 36), "Bold"), 66, S - 300))
        if page.get("sub"):
            parts.append(_fit_one(lambda s: _t(BALOO, page["sub"], s, dk, "Bold"), 36, S - 300))
        bw = max(_vis_w(p) for p in parts) + 90
        bh = sum(_h(p) for p in parts) + 12 * (len(parts) - 1) + 50
        strip = Image.new("RGBA", (int(bw), int(bh)), (252, 250, 244, 255))
        _stack(strip, parts, bw / 2, 25, 12)
        rot = strip.rotate(-1.5, Image.BICUBIC, expand=True)
        _shadow(fr, rot.split()[3], S / 2 - rot.width / 2, y, blur=10, alpha=0.4, dy=8)
        fr.alpha_composite(rot, (int(S / 2 - rot.width / 2), int(y)))
        tape = Image.new("RGBA", (130, 40), (255, 255, 255, 120)).rotate(-6, Image.BICUBIC, expand=True)
        fr.alpha_composite(tape, (int(S / 2 - 65), int(y - 14)))
        y += rot.height + 20
    cols, rows = _grid_shape(len(words))
    top, bot, m, g = max(y, 60), S - 90, 70, 36
    side = min((S - 2 * m - g * (cols - 1)) / cols, (bot - top - g * (rows - 1)) / rows)
    gx = (S - (side * cols + g * (cols - 1))) / 2
    top = (top + bot) / 2 - (side * rows + g * (rows - 1)) / 2
    ink = (34, 34, 40)

    def texts(w, k):
        e, i = _entry(w, k, FREDOKA, ink, (80, 80, 90), en=64, ipa=30, w_en="SemiBold", align="c",
                      wrap=side - 50)
        a = _t(BALOO, w["ar"], 60 * k, dk, "Bold")
        return e, i, a

    def need(w, k):
        e, i, a = texts(w, k)
        h = _h(e) + (10 + _h(i) if i is not None else 0) + 26 + _h(a)
        return max(_vis_w(e), _vis_w(i) if i is not None else 0, _vis_w(a)) / (side - 50), h / (side - 70)

    k = _common(words, need, k_max=1.5)
    palette = [_mix(ac, (255, 255, 255), 0.35)] + _NOTE_COLS
    for j, w in enumerate(words):
        r, c = divmod(j, cols)
        note = Image.new("RGBA", (int(side), int(side)), palette[j % len(palette)] + (255,))
        nd = ImageDraw.Draw(note)
        nd.polygon([(side, side - 40), (side, side), (side - 40, side)], fill=_mix(palette[j % len(palette)],
                                                                                   (0, 0, 0), 0.12))
        e, i, a = texts(w, k)
        hh = _h(e) + (10 + _h(i) if i is not None else 0) + 26 + _h(a)
        _stack(note, [e] + ([i] if i is not None else []), side / 2, side / 2 - hh / 2, 10)
        _put(note, a, side / 2, side / 2 + hh / 2 - _h(a) / 2, "c")
        rot = note.rotate(_TILT[j % len(_TILT)], Image.BICUBIC, expand=True)
        cx, cy = gx + c * (side + g) + side / 2, top + r * (side + g) + side / 2
        _shadow(fr, rot.split()[3], cx - rot.width / 2, cy - rot.height / 2, blur=12, alpha=0.45, dy=12)
        fr.alpha_composite(rot, (int(cx - rot.width / 2), int(cy - rot.height / 2)))
        tape = Image.new("RGBA", (110, 34), (255, 255, 255, 110)).rotate(_TILT[j % len(_TILT)] * 2, Image.BICUBIC,
                                                                          expand=True)
        fr.alpha_composite(tape, (int(cx - tape.width / 2), int(cy - side / 2 - 18)))
    _footer(fr, handle, n, of, _mix((255, 255, 255), dk, 0.25), font=FREDOKA)
    return fr


def _draw_brutal(page, pal, handle, n, of):
    """Neo-brutalism: a flat bright background, thick black outlines, hard offset shadows, chunky type."""
    dk, ac, ac2 = _tones(pal)
    bg = ac if _lum(ac) > 0.3 else _mix(ac, (255, 255, 255), 0.5)
    tag = ac2 if ac2 != ac and _contrast(ac2, bg) > 1.3 else (255, 255, 255)
    black = (0, 0, 0)
    fr = Image.new("RGBA", (S, S), bg + (255,))
    d = ImageDraw.Draw(fr)
    for r in range(0, S, 36):
        for c in range(0, S, 36):
            d.point([(c, r), (c + 1, r), (c, r + 1), (c + 1, r + 1)], fill=_mix(bg, black, 0.25))
    y = 54
    if page.get("title"):
        t = _fit_one(lambda s: _t(RUBIK, page["title"].upper(), s, (255, 255, 255), "Black"), 76, S - 240)
        bw, bh = _vis_w(t) + 70, _h(t) + 46
        blk = Image.new("RGBA", (int(bw) + 20, int(bh) + 20), (0, 0, 0, 0))
        _box(blk, 0, 0, bw, bh, 14, black, border=0, shadow=0)
        _put(blk, t, bw / 2, bh / 2, "c")
        rot = blk.rotate(1.6, Image.BICUBIC, expand=True)
        fr.alpha_composite(_colored(rot.split()[3], tag), (int(S / 2 - rot.width / 2 + 10), int(y + 10)))
        fr.alpha_composite(rot, (int(S / 2 - rot.width / 2), int(y)))
        y += rot.height + 12
    if page.get("sub"):
        st = _fit_one(lambda s: _t(TAJAWAL, page["sub"], s, black, "Bold"), 40, S - 200)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 10
    words = page["words"]
    top0 = y + 18
    ys, rh = _rows(top0, S - 100, len(words), 20)
    rh = min(rh, 170)
    top = (top0 + S - 100) / 2 - (rh * len(words) + 20 * (len(words) - 1)) / 2
    x0, x1 = 56, S - 66
    sq = min(76, rh - 40)
    xl = x0 + 26 + sq + 26

    def texts(w, k):
        return _row_texts(w, k, RUBIK, TAJAWAL, black, (70, 70, 70), _readable(tag), en=60, ipa=30, ar=52,
                          w_en="ExtraBold", w_ar="Black")

    k = _common(words, lambda w, k: (lambda e, i, a: (
        (max(_vis_w(e), _vis_w(i) if i is not None else 0) + _vis_w(a) + 100) / (x1 - xl - 30),
        max(_h(e) + (_h(i) + 6 if i is not None else 0), _h(a) + 36) / (rh * 0.86)))(*texts(w, k)), k_max=1.2)
    for j, w in enumerate(words):
        yy = top + j * (rh + 20)
        _box(fr, x0, yy, x1 - x0, rh, 18, (255, 255, 255))
        _box(fr, x0 + 26, yy + rh / 2 - sq / 2, sq, sq, 10, black, border=0, shadow=0)
        _put(fr, _t(RUBIK, str(j + 1), sq * 0.55, bg, "Black"), x0 + 26 + sq / 2, yy + rh / 2, "c")
        e, i, a = texts(w, k)
        if i is not None:
            hh = _h(e) + 6 + _h(i)
            _put(fr, e, xl, yy + rh / 2 - hh / 2 + _h(e) / 2)
            _put(fr, i, xl, yy + rh / 2 + hh / 2 - _h(i) / 2)
        else:
            _put(fr, e, xl, yy + rh / 2)
        pw, ph = _vis_w(a) + 52, _h(a) + 30
        _box(fr, x1 - 24 - pw, yy + rh / 2 - ph / 2, pw, ph, ph / 2, tag, border=4, shadow=5)
        _put(fr, a, x1 - 24 - pw / 2, yy + rh / 2, "c")
    _footer(fr, handle, n, of, black, font=RUBIK)
    return fr


def _draw_aurora(page, pal, handle, n, of):
    """Dark mode with an aurora glow and film grain: gradient title, quiet rows, meanings in gradient ink."""
    dk, ac, ac2 = _tones(pal)
    base = _mix(dk, (0, 0, 0), 0.72)
    c2 = ac2 if ac2 != ac else _mix(ac, (255, 255, 255), 0.55)
    fr = _blob_bg(base, [(200, -60, 520, ac, 0.55), (900, 60, 420, c2, 0.45), (540, 1180, 520,
                                                                                _mix(dk, (255, 255, 255), 0.25), 0.7)],
                  blur=170)
    fr = _grain(fr, 7)
    white = (250, 250, 252)
    y = 74
    if page.get("title"):
        t = _fit_one(lambda s: _t(DMSANS, page["title"], s, white, "Bold"), 92, S - 140)
        _put(fr, _grad_text(t, ac, c2), S / 2, y + _h(t) / 2, "c")
        y += _h(t) + 18
    if page.get("sub"):
        st = _fit_one(lambda s: _t(VAZIR, page["sub"], s, _mix(white, base, 0.35), "Medium"), 36, S - 140)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 14
    words = page["words"]
    top0 = y + 24
    ys, rh = _rows(top0, S - 100, len(words), 0)
    xl, xr = 150, S - 80
    dim = _mix(white, base, 0.5)
    k = _common(words, lambda w, k: _sbs_need(*_row_texts(w, k, DMSANS, VAZIR, white, dim, white, w_en="SemiBold"),
                                              xr - xl, rh * 0.72), k_max=1.15)
    line = Image.new("RGBA", (S - 160, 2), (255, 255, 255, 30))
    for j, (yy, w) in enumerate(zip(ys, words)):
        if j:
            fr.alpha_composite(line, (80, int(yy)))
        _put(fr, _t(DMSANS, f"{j + 1:02d}", 30, dim, "Medium"), 80, yy + rh / 2)
        e, i, a = _row_texts(w, k, DMSANS, VAZIR, white, dim, white, w_en="SemiBold")
        _side_by_side(fr, e, i, _grad_text(a, c2, ac), xl, xr, yy + rh / 2)
    _footer(fr, handle, n, of, dim, font=DMSANS)
    return fr


# ---------------------------------------------------------------- hand-made marks (highlighter, red pen, brush)
RED_PEN = (205, 32, 38)
MARKER = (255, 222, 40)


def _smooth_noise(n, rng, scale, octaves=((24, 1.0), (7, 0.35))):
    """1-D value noise of length n (a bump every `period` samples), amplitude about `scale`."""
    out = np.zeros(n, np.float32)
    for period, amp in octaves:
        k = max(2, n // period + 2)
        pts = rng.uniform(-1, 1, k)
        out += np.interp(np.arange(n) / max(1, period), np.arange(k), pts) * amp
    return out * scale


def _multiply(fr, mark, x, y):
    """Lay a transparent mark on the frame like ink on paper (multiply): what is under it stays visible."""
    x, y = int(round(x)), int(round(y))
    box = (max(0, x), max(0, y), min(S, x + mark.width), min(fr.height, y + mark.height))
    if box[2] <= box[0] or box[3] <= box[1]:
        return
    m = mark.crop((box[0] - x, box[1] - y, box[2] - x, box[3] - y))
    base = np.array(fr.crop(box).convert("RGB"), np.float32)
    rgb = np.array(m.convert("RGB"), np.float32)
    a = np.array(m.split()[3], np.float32)[..., None] / 255
    ps = _OPT.get("set")  # a coloured page: the mark keeps its own colour (and the paper's grain)
    if ps:
        a = np.minimum(1, a * 1.2)
    out = base * (1 - a) + (base / np.maximum(ps["page"], 1) * rgb if ps else base * rgb / 255) * a
    fr.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).convert("RGBA"), box[:2])


def _marker_band(w, h, col=MARKER, seed=1):
    """One pass of a chisel-tip highlighter: even ink, straight edges with a faint wobble, square-ish ends a little
    darker where the pen paused, a very slight tilt."""
    rng = np.random.default_rng(seed)
    pad = 6
    W_, H_ = int(w) + 2 * pad, int(h) + 2 * pad
    yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
    top = pad + _smooth_noise(W_, rng, 1.2, ((90, 1.0),))
    bot = pad + h + _smooth_noise(W_, rng, 1.2, ((90, 1.0),))
    left, right = pad + rng.uniform(0, 3), pad + w - rng.uniform(0, 3)
    tilt = (yy - H_ / 2) * 0.18  # chisel tip: the ends slant a little
    inside = (yy >= top[None, :]) & (yy <= bot[None, :]) & (xx >= left + tilt) & (xx <= right + tilt)
    ink = np.full((H_, W_), 0.8, np.float32)
    ink += 0.18 * np.exp(-((xx - left) / 9) ** 2) + 0.14 * np.exp(-((xx - right) / 9) ** 2)  # pen paused
    ink += 0.04 * np.repeat(rng.uniform(-1, 1, (H_, 1)), W_, axis=1)  # faint lengthwise streaks
    a = Image.fromarray((inside * np.clip(ink, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    im = _colored(a, col)
    return im.rotate(rng.uniform(-0.8, 0.8), Image.BICUBIC, expand=True), pad


def _pen_circle(w, h, col=RED_PEN, width=5.0, seed=2):
    """A quick hand-drawn loop around a w x h box: a smooth ellipse a little more than one turn, starting and
    ending thin, the second pass slightly wider."""
    rng = np.random.default_rng(seed)
    pad = int(width * 2 + 16)
    W_, H_ = int(w + 2 * pad), int(h + 2 * pad)
    s = 4
    big = Image.new("L", (W_ * s, H_ * s), 0)
    d = ImageDraw.Draw(big)
    a0 = math.radians(rng.uniform(195, 225))
    tilt = math.radians(rng.uniform(-4, 2))
    n = 220
    prev = None
    for j in range(n):
        t = j / (n - 1)
        a = a0 + t * 2.15 * math.pi
        grow = 1 + 0.07 * t
        rx, ry = w / 2 * grow, h / 2 * grow
        px, py = rx * math.cos(a), ry * math.sin(a)
        x = W_ / 2 + px * math.cos(tilt) - py * math.sin(tilt) + 4 * t
        y = H_ / 2 + px * math.sin(tilt) + py * math.cos(tilt) - 2 * t
        wd = width * (0.35 + 0.65 * min(1, t / 0.12, (1 - t) / 0.18))  # thin start and lifted end
        if prev:
            d.line([(prev[0] * s, prev[1] * s), (x * s, y * s)], fill=255, width=max(1, int(wd * s)))
            r = wd * s / 2
            d.ellipse([x * s - r, y * s - r, x * s + r, y * s + r], fill=255)
        prev = (x, y)
    m = big.resize((W_, H_), Image.LANCZOS)
    return _colored(m, col, 0.93), pad


def _page_col(own):
    """The page's colour: the full-page set's, or the design's own."""
    return _OPT["set"]["page"] if _OPT.get("set") else own


def _paper(col=(251, 249, 244), seed=4):
    rng = np.random.default_rng(seed)
    col = _page_col(col)
    arr = np.full((_high(), S, 3), col, np.float32) + rng.normal(0, 1.6, (_high(), S, 1))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")


def _strong(dk, ac, ac2, bg, need=3.0):
    """A colour from the set that shows clearly on bg: a second accent or accent, else the accent deepened."""
    for c in (ac2, ac):
        if _contrast(c, bg) >= need:
            return c
    for t in np.linspace(0.1, 1, 10):
        c = _mix(ac, dk, t)
        if _contrast(c, bg) >= need:
            return c
    return dk


def _marked_page(page, handle, n, of, look):
    """The page all highlight designs share: clean background, a crisp title, numbered rows with the English word
    (+ IPA / English meaning) on the left and the Arabic on the right, thin rules. `look` gives the colours, the
    background and the mark: mark(fr, word_image, x, y_top, j) draws on / behind the English word whose visible box
    starts at (x, y_top); behind=True = drawn before the text. The title's last word gets the same mark (or
    look["title_mark"])."""
    ps = _OPT.get("set")
    if ps:
        look = dict(look, ink=ps["ink"], grey=ps["grey"], ar_ink=ps["ar"], rule=ps["line"])
    fr = look["bg"]()
    ink, grey, ar_ink = look["ink"], look["grey"], look.get("ar_ink", look["ink"])
    f_en, f_ar = look.get("f_en", INTER), look.get("f_ar", VAZIR)
    behind = look.get("behind", True)
    y = 70
    if page.get("title"):
        parts = page["title"].split()
        t = _fit_one(lambda s_: _t(f_en, page["title"], s_, ink, "ExtraBold"), 92, S - 220)
        x0 = S / 2 - _vis_w(t) / 2
        last = t if len(parts) < 2 else _t(f_en, parts[-1], _font_px(t, page["title"], f_en, "ExtraBold"), ink,
                                            "ExtraBold")
        lx = x0 + _vis_w(t) - _vis_w(last)
        mark = look.get("title_mark", look["mark"])
        if behind:
            mark(fr, last, lx, y, 99)
        _put(fr, t, S / 2, y + _h(t) / 2, "c")
        if not behind:
            mark(fr, last, lx, y, 99)
        y += _h(t) + 30
    if page.get("sub"):
        st = _fit_one(lambda s_: _t(f_ar, page["sub"], s_, grey, "Medium"), 36, S - 240)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 16
    words = page["words"]
    xl, xr = 140, S - 80
    top0 = y + 24
    ys, rh = _rows(top0, _high() - 96, len(words), 0)
    rh = min(rh, 190 * _high() / S)
    top = (top0 + _high() - 96) / 2 - rh * len(words) / 2

    d = ImageDraw.Draw(fr)
    if _OPT.get("layout") == "stack":  # centred: the word, its IPA / English meaning, then the Arabic under it
        return _stacked_rows(fr, d, page, words, look, handle, n, of, top0)

    under = look.get("under", 0)

    def en_of(w, k):
        return _entry(w, k, f_en, ink, grey, 66, 32, "Bold", "l", (xr - xl) * 0.56, None, under * k)

    def ar_of(w, k, room=None):  # Arabic letters look smaller: a bigger base size; too long -> 2 lines
        return _ar_img(w, 66 * k, ar_ink, f_ar, "Bold", max_w=room, align="r")

    ke, ka, room = _two_sizes(words, en_of, ar_of, xr - xl - 20, rh)
    # long idioms / several meanings would make side by side small: the Stacked arrangement when it is clearly bigger
    fit = _stack_fit(words, look, top0)
    if 72 * fit[3] > 66 * min(ke, ka) * TWO_GAIN:
        return _stacked_rows(fr, d, page, words, look, handle, n, of, top0, fit)
    for j, w in enumerate(words):
        cy = top + j * rh + rh / 2
        (e, i), a = en_of(w, ke), ar_of(w, ka, room)
        word = _t(f_en, w["en"], 66 * ke, ink, "Bold")
        ytop = cy - (_h(e) + (8 + _h(i) if i is not None else 0)) / 2
        if look.get("under") and i is None and not w.get("def"):  # nothing under the word: it sits at the centre
            ytop = cy - _h(e) / 2
        if behind and not _hid(w, "mark"):
            look["mark"](fr, word, xl, ytop, j)
        _side_by_side(fr, e, i, a, xl, xr, cy)
        if not behind and not _hid(w, "mark"):
            look["mark"](fr, word, xl, ytop, j)
        _put(fr, _t(INTER, f"{j + 1:02d}", 26, grey, "SemiBold"), 70, cy)
        if j:
            d.line([(70, cy - rh / 2), (S - 70, cy - rh / 2)], fill=look.get("rule", (232, 230, 224)), width=2)
    _footer(fr, handle, n, of, grey, font=INTER)
    return fr


def _shrink(ratio, k_max):
    """The largest k <= k_max with ratio(k) <= 1 (ratio grows with k)."""
    k = k_max
    for _ in range(16):
        r = ratio(k)
        if r <= 1:
            break
        k *= max(0.7, 1 / r) * 0.995
    return k


WRAP_BELOW = 0.62  # side by side: the Arabic wraps onto 2 lines only when on 1 line it would be smaller than this


def _two_sizes(words, en_of, ar_of, width, rh, k_max=1.3):
    """Side by side: ONE size for every English entry and ONE (its own) for every Arabic meaning, so a long meaning
    does not shrink the words. The English takes what it needs (at most ~60 % of the row), the Arabic the rest; if
    the Arabic would end up much smaller than the English, the English gives way a little."""
    def en_w(k):
        return max(max(_vis_w(e), _vis_w(i) if i is not None else 0) for e, i in (en_of(w, k) for w in words))

    def en_h(k):
        return max(_h(e) + (8 + _h(i) if i is not None else 0) for e, i in (en_of(w, k) for w in words))

    ke0 = _shrink(lambda k: max(en_w(k) / (width * 0.62), en_h(k) / (rh * 0.8)), k_max)

    def fit(room_of, h_share, keep):
        ke = ke0
        for _ in range(8):
            room = max(60, width - en_w(ke) - 44)
            r = room_of(room)
            ka = _shrink(lambda k: max(max(_vis_w(ar_of(w, k, r)) for w in words) / room,
                                       max(_h(ar_of(w, k, r)) for w in words) / (rh * h_share)), ke * 1.05)
            if ka >= ke * keep:
                return ke, ka, r, True
            ke *= 0.95
        return ke, ka, r, False

    # every meaning on one line (exactly as before), unless that makes the Arabic really small (long meanings)
    ke, ka, room, ok = fit(lambda room: None, 0.62, 0.9)
    if ka >= ke0 * WRAP_BELOW:
        return ke, ka, None
    # a long meaning would shrink the whole post: it wraps onto 2 lines (ar_of(w, k, room)) instead
    return fit(lambda room: room, 0.86, 0.82)[:3]


def _fit_stack(words, make_en, make_ar, avail_w, avail_h, gap_in, gap_out, k_max=1.4):
    """Stacked: the English parts of every word (make_en(w, k) -> images, top to bottom) at ONE size, every Arabic
    meaning (make_ar(w, k)) at its own ONE size, each as big as the width allows; then both scaled down together
    until all the groups (gap_in inside a group, gap_out between groups) fit avail_h.
    -> (groups, group heights, total height, gaps scale)."""
    ke = _shrink(lambda k: max(_vis_w(p) for w in words for p in make_en(w, k) if p is not None) / avail_w, k_max)
    ka = _shrink(lambda k: max(_vis_w(make_ar(w, k)) for w in words) / avail_w, ke * 1.05)

    def measure(f):  # the Arabic only shrinks with the height when it is bigger than the English (no double cut)
        kaf = min(ka, ke * 1.05 * f)
        groups = [[p for p in make_en(w, ke * f) if p is not None] + [make_ar(w, kaf)] for w in words]
        g = ke * f
        hs = [sum(_h(p) for p in grp) + gap_in * g * (len(grp) - 1) for grp in groups]
        return groups, hs, sum(hs) + gap_out * g * (len(groups) - 1)

    f = 1.0
    for _ in range(14):
        groups, hs, total = measure(f)
        if total <= avail_h:
            break
        f *= max(0.7, avail_h / total) * 0.995
    return groups, hs, total, ke * f


_STACK_WRAP = 620  # a centred English meaning reads best in two balanced lines, not one long one


def _stack_fit(words, look, top0):
    """The Stacked arrangement measured: (groups, group heights, total height, k, the width the English meanings wrap
    at) for the room under top0."""
    ink, grey, ar_ink = look["ink"], look["grey"], look.get("ar_ink", look["ink"])
    f_en, f_ar = look.get("f_en", INTER), look.get("f_ar", VAZIR)
    under = look.get("under", 0)
    air = 8 if _high() > S else 0  # a taller page: a little more room between the marked word and its meaning

    def make_en(w, k, wrap):
        e, i = _entry(w, k, f_en, ink, grey, 72, 32, "Bold", "c", wrap, None, (under + air) * k)
        if under and i is None and not w.get("def"):  # a mark under a lone word needs its room too
            e = _pad_below(e, under * k)
        return [e, i]

    def make_ar(w, k):
        return _ar_img(w, 70 * k, ar_ink, f_ar, "Bold", max_w=(S - 220) * 0.94)

    room0, room1 = top0 + 6, _high() - 104
    return _widest_type(lambda wrap: _fit_stack(words, lambda w, k: make_en(w, k, wrap), make_ar, S - 220, room1 - room0,
                                                10, 54, k_max=_taller(1.3)), _STACK_WRAP, S - 220)


def _stacked_rows(fr, d, page, words, look, handle, n, of, top0, fit=None):
    """The Stacked arrangement of _marked_page: every word centred with its meaning tight under it, the groups
    evenly spaced and the block centred in the room left under the title; the mark on the word, a short rule
    half-way between two groups. fit = _stack_fit(...) when already measured."""
    ink, grey = look["ink"], look["grey"]
    f_en = look.get("f_en", INTER)
    behind = look.get("behind", True)
    gap_in, gap_out = 10, 54
    room0, room1 = top0 + 6, _high() - 104
    groups, hs, total, k, wrap = fit or _stack_fit(words, look, top0)
    y = room0 + (room1 - room0 - total) / 2
    for j, (w, g, gh) in enumerate(zip(words, groups, hs)):
        if j:  # a short rule half-way between the groups
            ry = y - gap_out * k / 2
            d.rounded_rectangle([S / 2 - 34, ry - 1.5, S / 2 + 34, ry + 1.5], 2, fill=look.get("rule", (222, 220, 212)))
        word = _t(f_en, w["en"], 72 * k, ink, "Bold")
        line_w = _vis_w(word)
        if w.get("def") and w.get("ipa"):  # _entry put the IPA beside the word: the word starts further left
            ipa_im = _ipa(w["ipa"], 32 * k, grey)
            if _vis_w(word) + _vis_w(ipa_im) <= wrap * 1.1:
                line_w += int(14 * k) + _vis_w(ipa_im)
        if behind and not _hid(w, "mark"):
            look["mark"](fr, word, S / 2 - line_w / 2, y, j)
        yy = y
        for p in g:
            _put(fr, p, S / 2, yy + _h(p) / 2, "c")
            if p is g[0] and not behind and not _hid(w, "mark"):
                look["mark"](fr, word, S / 2 - line_w / 2, y, j)
            yy += _h(p) + gap_in * k
        y += gh + gap_out * k
    _footer(fr, handle, n, of, grey, font=INTER)
    return fr


_INK, _GREY = (20, 20, 24), (105, 105, 112)
OWN = "own"  # the palette "🎨 Design's own colours": every design exactly as designed


def _set_colors(pal):
    """The colours a chosen set gives a design that has its own colours, or None for "own" colours.
    -> dict(dk, ac, ac2, deep = a set colour that reads on white (words, bars), tint = a light accent (glow,
    tape, soft highlight), marker = a highlighter-light accent, inks = 3 deep colours for white type,
    pens = 3 strong colours for pencil / tape)."""
    if not _OPT.get("recolour"):
        return None
    dk, ac, ac2 = _tones(pal)
    white = (255, 255, 255)
    ps = _OPT.get("set")
    if ps:
        return dict(dk=dk, ac=ac, ac2=ac2, deep=ps["ar"], tint=_mix(ps["page"], white, 0.6), marker=ac,
                    tints=ps["marks"], inks=ps["inks"], pens=ps["marks"])

    def deep_on_white(c, need=4.0):
        for t in np.linspace(0, 1, 11):
            x = _mix(c, dk if _lum(dk) < _lum(c) else (0, 0, 0), t)
            if _contrast(x, white) >= need:
                return x
        return dk

    # the set's accent, darkened just enough to read on white (a vivid colour, not the dull base)
    deep = next((c for c in (ac2, ac) if _contrast(c, white) >= 3.5), None) or deep_on_white(ac2 if ac2 != ac else ac,
                                                                                              3.5)
    marker = ac if _lum(ac) > 0.45 else _mix(ac, white, 0.55)
    tints = [_mix(c, white, 0.72) for c in (ac, ac2, dk)]
    return dict(dk=dk, ac=ac, ac2=ac2, deep=deep, tint=_mix(ac, white, 0.8), marker=marker, tints=tints,
                inks=[deep_on_white(c, 3.0) for c in (dk, ac, ac2)],
                pens=[deep_on_white(c, 1.6) for c in (ac, ac2, dk)])


def _draw_highlighter(page, pal, handle, n, of):
    """Clean paper, crisp dark type, one highlighter stroke behind each word and a single red-pen loop on the title."""
    dk, ac, ac2 = _tones(pal)
    marker = ac if (_lum(ac) > 0.45 and _contrast(ac, _INK) > 7) else MARKER  # a light accent works as a marker
    sc = _set_colors(pal)
    pen = RED_PEN
    if sc:
        marker, pen = sc["marker"], sc["deep"]

    def mark(fr, word, x, y, j):
        band, pad = _marker_band(_vis_w(word) + 24, _h(word) * 0.62, marker, seed=20 + j)
        _multiply(fr, band, x - 12 - pad, y + _h(word) * 0.46 - pad)  # behind the lower part of the letters

    def title_mark(fr, word, x, y, j):
        pass

    def title_circle(fr, word, x, y, j):
        circ, pad = _pen_circle(_vis_w(word) + 30, _h(word) + 30, pen, 5.5, seed=4)
        fr.alpha_composite(circ, (int(x - 15 - pad), int(y - 15 - pad)))

    single = len((page.get("title") or "").split()) < 2
    look = dict(bg=_paper, ink=_INK, grey=_GREY, mark=mark, behind=True)
    fr = _marked_page(page, handle, n, of, dict(look, title_mark=mark if single else title_mark))
    if not single and page.get("title"):  # the loop goes over the title's last word, on top of the letters
        t = _fit_one(lambda s_: _t(INTER, page["title"], s_, _INK, "ExtraBold"), 92, S - 220)
        last = _t(INTER, page["title"].split()[-1], _font_px(t, page["title"], INTER, "ExtraBold"), _INK,
                  "ExtraBold")
        title_circle(fr, last, S / 2 + _vis_w(t) / 2 - _vis_w(last), 70, 0)
    return fr


def _swoosh(w, h, col, seed=1, width=None):
    """A brush-pen swoosh: thin start, full belly, flicked-up thin end, a gentle curve."""
    rng = np.random.default_rng(seed)
    width = width or max(6.0, h * 0.3)
    pad = int(width * 2 + 10)
    W_, H_ = int(w + 2 * pad), int(h + 2 * pad)
    s = 4
    big = Image.new("L", (W_ * s, H_ * s), 0)
    d = ImageDraw.Draw(big)
    bow = rng.uniform(0.25, 0.45) * h
    prev = None
    for j in range(161):
        t = j / 160
        x = pad + t * w
        y = pad + h * 0.7 + bow * math.sin(math.pi * t) * 0.5 - (t ** 3) * h * 0.55  # dips, then flicks up
        wd = width * (0.25 + 0.75 * math.sin(math.pi * min(1, t * 1.05)) ** 0.7)
        if prev:
            d.line([(prev[0] * s, prev[1] * s), (x * s, y * s)], fill=255, width=max(1, int(wd * s)))
            r = wd * s / 2
            d.ellipse([x * s - r, y * s - r, x * s + r, y * s + r], fill=255)
        prev = (x, y)
    return _colored(big.resize((W_, H_), Image.LANCZOS), col, 0.9), pad


def _draw_swoosh(page, pal, handle, n, of):
    """A brush-pen swoosh under every word, in the set's accent: the landing-page way to stress a word."""
    dk, ac, ac2 = _tones(pal)
    col = _strong(dk, ac, ac2, _page_col((251, 249, 244)), 2.2)

    def mark(fr, word, x, y, j):
        h = _h(word)
        sw, pad = _swoosh(_vis_w(word) + 14, h * 0.3, col, seed=30 + j, width=max(5, h * 0.16))
        fr.alpha_composite(sw, (int(x - 6 - pad), int(y + h * 0.82 - pad)))

    return _marked_page(page, handle, n, of, dict(bg=_paper, ink=_INK, grey=_GREY, mark=mark, behind=False,
                                                  under=22))


_TAPES = [(255, 204, 128), (160, 214, 255), (255, 176, 196), (178, 232, 190), (214, 196, 255), (255, 232, 140)]


def _tape(w, h, col, seed=1):
    """A strip of washi tape: see-through paper with a fine diagonal pattern and torn, zig-zag ends, a little
    tilted."""
    rng = np.random.default_rng(seed)
    w, h = int(w), int(h)
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    teeth = max(4, h // 7)
    left = [(rng.uniform(0, 7), y) for y in np.linspace(0, h, teeth)]
    right = [(w - rng.uniform(0, 7), y) for y in np.linspace(h, 0, teeth)]
    d.polygon(left + right, fill=200)
    pat = Image.new("L", (w, h), 0)
    dp = ImageDraw.Draw(pat)
    for x in range(-h, w, 14):
        dp.line([(x, h), (x + h, 0)], fill=40, width=5)
    a = np.clip(np.array(m, np.float32) + np.array(pat, np.float32) * (np.array(m) > 0), 0, 255)
    a *= 0.92 + 0.08 * rng.uniform(0, 1, (h, w))
    im = _colored(Image.fromarray(a.astype(np.uint8)), col)
    return im.rotate(rng.uniform(-2.2, 2.2), Image.BICUBIC, expand=True)


MONO_SETS = {"sky_page"}  # one-colour sets: the rainbow designs use this one colour for every word


def _mono(pal):
    """(sky, deep sky) of a one-colour set, else None (the design keeps its own colour per word)."""
    if pal not in MONO_SETS:
        return None
    ink, sky, line, deep = _page_tones(pal)
    return sky, deep


def _draw_tape(page, pal, handle, n, of):
    """Each word on its own strip of pastel washi tape: the bullet-journal look."""
    def mark(fr, word, x, y, j):
        mono, sc = _mono(pal), _set_colors(pal)
        col = (_mix(mono[0], (255, 255, 255), 0.3) if mono else
               sc["pens"][j % 3 if j != 99 else 0] if _OPT.get("set") else
               _mix(sc["pens"][j % 3 if j != 99 else 0], (255, 255, 255), 0.45) if sc else
               _TAPES[j % len(_TAPES)] if j != 99 else _TAPES[0])
        tp = _tape(_vis_w(word) + 40, _h(word) + 14, col, seed=50 + j)
        sh = _colored(tp.split()[3].filter(ImageFilter.GaussianBlur(3)), (0, 0, 0), 0.12)
        cx, cy = x + _vis_w(word) / 2, y + _h(word) / 2 - 2
        fr.alpha_composite(sh, (int(cx - tp.width / 2 + 1), int(cy - tp.height / 2 + 3)))
        fr.alpha_composite(tp, (int(cx - tp.width / 2), int(cy - tp.height / 2)))

    return _marked_page(page, handle, n, of, dict(bg=_paper, ink=_INK, grey=_GREY, mark=mark, behind=True))


_SOFT = [(255, 236, 153), (204, 229, 255), (255, 214, 224), (210, 241, 214), (232, 220, 255), (255, 222, 196)]


def _draw_soft(page, pal, handle, n, of):
    """App-style text highlight (notes / docs apps): a soft rounded pastel tint behind every word, a different tint
    each."""
    def mark(fr, word, x, y, j):
        mono, sc = _mono(pal), _set_colors(pal)
        col = (_mix(mono[0], (255, 255, 255), 0.6) if mono else sc["tints"][j % 3 if j != 99 else 0] if sc else
               _SOFT[j % len(_SOFT)] if j != 99 else _SOFT[1])
        w_, h_ = _vis_w(word) + 28, _h(word) + 18
        fr.alpha_composite(_colored(_round_mask(w_, h_, min(16, h_ / 3)), col), (int(x - 14), int(y - 9)))

    return _marked_page(page, handle, n, of, dict(
        bg=lambda: Image.new("RGBA", (S, _high()), _page_col((255, 255, 255)) + (255,)),
                                                  ink=_INK, grey=_GREY, mark=mark, behind=True,
                                                  rule=(238, 238, 242)))


def _hatch(w, h, col, seed=1):
    """Coloured-pencil shading: quick parallel diagonal strokes with paper grain, ragged at both ends."""
    rng = np.random.default_rng(seed)
    w, h = int(w), int(h)
    s = 2
    big = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(big)
    step = 4
    for x in range(-h, w + h, step):
        x0 = x + rng.uniform(-1.5, 1.5)
        y0 = h - rng.uniform(0, h * 0.12)
        y1 = rng.uniform(0, h * 0.12)
        d.line([(x0 * s, y0 * s), ((x0 + h * 0.55) * s, y1 * s)], fill=int(rng.uniform(205, 255)),
               width=int(rng.uniform(2, 3.2) * s))
    a = np.array(big.resize((w, h), Image.LANCZOS), np.float32)
    a *= np.clip(rng.normal(0.95, 0.18, (h, w)), 0.35, 1)  # pencil grain
    xx = np.arange(w)[None, :]
    a *= np.clip(np.minimum(xx, w - xx) / 10, 0, 1)  # soft, uneven ends
    return _colored(Image.fromarray(a.astype(np.uint8)), col)


def _draw_pencil(page, pal, handle, n, of):
    """Coloured-pencil shading behind each word, like a student marking a textbook."""
    dk, ac, ac2 = _tones(pal)
    cols = [_strong(dk, ac, ac2, (251, 249, 244), 1.5), (255, 96, 96), (70, 168, 255), (70, 196, 110),
            (255, 160, 40), (170, 110, 255)]

    def mark(fr, word, x, y, j):
        mono, sc = _mono(pal), _set_colors(pal)
        col = mono[0] if mono else sc["pens"][j % 3 if j != 99 else 0] if sc else cols[j % len(cols)] if j != 99 else cols[0]
        hc = _hatch(_vis_w(word) + 24, _h(word) * 0.72, col, seed=70 + j)
        for _ in range(2 if _OPT.get("set") else 1):  # a light pencil on a coloured page: gone over twice
            _multiply(fr, hc, x - 12, y + _h(word) * 0.4)

    return _marked_page(page, handle, n, of, dict(bg=_paper, ink=_INK, grey=_GREY, mark=mark, behind=True))


def _font_px(im, txt, font=PLAYFAIR, weight="Bold"):
    """The font size a fitted text image was drawn at (its height against the same text drawn at 100 px)."""
    ref = _t(font, txt, 100, (0, 0, 0), weight)
    return max(12, int(round(100 * _h(im) / max(1, _h(ref)))))


# deep watercolours: white bold type stays readable on all of them
_WATER = [(214, 100, 0), (206, 46, 92), (84, 66, 60), (0, 108, 196), (0, 128, 94), (104, 64, 196)]


def _brush_stroke(w, h, col, seed=1):
    """One flat-brush watercolour stroke from left to right. Every bristle is a lengthwise track with its own ink
    load: the stroke starts with a full, slightly rounded dab, the bristles run out one by one towards the end
    (dry brush), the edges wobble gently and pool a little darker, the wash is a little uneven."""
    rng = np.random.default_rng(seed)
    w, h = int(w), int(h)
    rows = np.arange(h, dtype=np.float32)
    v = (rows - h / 2) / (h / 2)  # -1 top .. 1 bottom
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # the stroke body: centre line bends slightly, thickness breathes
    centre = h / 2 + _smooth_noise(w, rng, h * 0.03, ((w // 2 or 1, 1.0),))
    half = h * 0.44 + _smooth_noise(w, rng, h * 0.025, ((w // 3 or 1, 1.0), (40, 0.4)))
    body = np.abs(yy - centre[None, :]) <= half[None, :]
    # bristles: a start a little rounded (the dab), an end where each bristle runs dry at its own place
    load = np.clip(rng.normal(1.0, 0.12, h), 0.55, 1.15)
    load = np.convolve(load, np.ones(3) / 3, "same")  # neighbouring bristles carry similar ink
    start = w * 0.03 * (v ** 2) + np.abs(_smooth_noise(h, rng, w * 0.022, ((6, 1.0), (2, 0.5))))
    dry = w * (0.80 + 0.12 * load + 0.05 * (1 - v ** 2)) + _smooth_noise(h, rng, w * 0.02, ((4, 1.0),))
    fade_len = w * (0.05 + 0.08 * rng.uniform(0, 1, h))
    ink = np.clip((dry[:, None] - xx) / fade_len[:, None], 0, 1) * (xx >= start[:, None])
    ink *= load[:, None]
    # dry-brush texture: towards the end the paper shows through between bristles
    tail = np.clip((xx - w * 0.7) / (w * 0.3), 0, 1)
    ink *= 1 - tail * (rng.uniform(0, 1, (h, 1)) < 0.25) * 0.8
    a = np.clip(ink * body, 0, 1)
    am = Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    a = np.array(am, np.float32) / 255
    edge = np.clip(a - np.array(am.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255, 0, 1)
    wash = 1 + 0.06 * _smooth_noise(w, rng, 1.0, ((180, 1.0),))[None, :]
    rgb = np.array(col, np.float32)[None, None, :] * (wash[..., None] * (1 - 0.3 * edge[..., None]))
    alpha = np.clip(a * 0.97, 0, 1)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha[..., None] * 255]).astype(np.uint8), "RGBA")


def _draw_brush(page, pal, handle, n, of):
    """Watercolour brush strokes on a clean light page, one deep colour per word, bold white type."""
    dk, ac, ac2 = _tones(pal)
    ps = _OPT.get("set") or {}
    dk = ps.get("ink", dk)
    soft = ps.get("grey", _mix(dk, (255, 255, 255), 0.35))
    fr = Image.new("RGBA", (S, _high()), _page_col((250, 250, 248)) + (255,))
    y = 54
    if page.get("title"):
        t = _fit_one(lambda s_: _t(POPPINS_K, page["title"], s_, dk, "Black"), 80, S - 180)
        _put(fr, t, S / 2, y + _h(t) / 2, "c")
        y += _h(t) + 16
    if page.get("sub"):
        st = _fit_one(lambda s_: _t(ALEXANDRIA, page["sub"], s_, soft, "SemiBold"), 36,
                      S - 200)
        _put(fr, st, S / 2, y + _h(st) / 2, "c")
        y += _h(st) + 12
    words = page["words"]
    top0 = y + 18
    gap = 16
    ys, rh = _rows(top0, _high() - 92, len(words), gap)
    rh = min(rh, 170 * _high() / S)
    top = (top0 + _high() - 92) / 2 - (rh * len(words) + gap * (len(words) - 1)) / 2
    x0, x1 = 40, S - 40
    xl, xr = x0 + 56, x1 - 120  # the dry end on the right needs more room
    white = (255, 255, 255)

    def texts(w, k):
        return _row_texts(w, k, POPPINS_B, ALEXANDRIA, white, (255, 255, 255), white, en=62, ipa=30, ar=58,
                          w_en="Bold", w_ar="Bold", f_def=MONTSERRAT)

    k, two = _row_fit(words, texts, xr - xl, rh * 0.72)
    for j, w in enumerate(words):
        yy = top + j * (rh + gap)
        mono, sc = _mono(pal), _set_colors(pal)  # a set: its deep shades, so the white type stays readable
        col = mono[1] if mono else ps["strokes"][j % 3] if ps else sc["inks"][j % 3] if sc else _WATER[j % len(_WATER)]
        if not _hid(w, "mark"):
            fr.alpha_composite(_brush_stroke(x1 - x0, rh, col, seed=100 + j), (int(x0), int(yy)))
        (_two_lines if two else _side_by_side)(fr, *texts(w, k), xl, xr, yy + rh / 2)
    _footer(fr, handle, n, of, soft, font=ALEXANDRIA)
    return fr


# ---------------------------------------------------------------- page-icon designs (sky blue · line grey · ink)
def _page_tones(pal):
    """(ink, sky, line grey, deep sky for small accents) from a set; the sky_page set gives the icon's own colours."""
    ps = _OPT.get("set")
    if ps:
        return ps["ink"], ps["on_white"], ps["line"], ps["ar"]
    dk, ac, ac2 = _tones(pal)
    sky = ac if _lum(ac) > 0.3 else _mix(ac, (255, 255, 255), 0.45)
    line = ac2 if ac2 != ac else (183, 196, 204)
    ink = (26, 26, 28)
    deep = sky
    for t in np.linspace(0.1, 0.8, 8):  # a darker sky for numbers / Arabic accents that must read on white
        deep = _mix(sky, (8, 62, 128), t)  # towards navy, not black: it stays a clear blue
        if _contrast(deep, (255, 255, 255)) >= 4.5:
            break
    return ink, sky, line, deep


def _doc_shape(w, h, sky, edge=10, band=0.16, r=22):
    """The page icon as an image: a white sheet with a sky outline and, at the bottom, a sky band that runs a little
    past the right edge and rolls up under the sheet on the left (the curl)."""
    s = 3
    W_, H_ = int(w + 40), int(h)
    big = Image.new("RGBA", (W_ * s, H_ * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bh = h * band
    x0, y0, x1, y1 = edge / 2, edge / 2, w - edge / 2, h - bh * 0.55
    d.rounded_rectangle([x0 * s, y0 * s, x1 * s, y1 * s], r * s, fill=(255, 255, 255, 255), outline=sky + (255,),
                        width=int(edge * s))
    # the band: from a little right of the left edge to past the right edge
    bx0, by0, bx1, by1 = x0 + bh * 0.55, h - bh, w + 30, h - 2
    d.rounded_rectangle([bx0 * s, by0 * s, bx1 * s, by1 * s], int(bh * 0.42 * s), fill=sky + (255,))
    # the curl: the left edge runs down into the band and turns right along its bottom
    cr = bh * 0.55
    d.rectangle([x0 * s - edge * s / 2, (y1 - r) * s, x0 * s + edge * s / 2, (by1 - cr) * s], fill=sky + (255,))
    d.pieslice([(x0 - edge / 2) * s, (by1 - 2 * cr) * s, (x0 - edge / 2 + 2 * cr) * s, by1 * s], 90, 180,
               fill=sky + (255,))
    return big.resize((W_, H_), Image.LANCZOS)


def _draw_document(page, pal, handle, n, of):
    """The words written on one big page, drawn like the page icon: sky outline, grey ruled lines between the rows,
    the curled sky band at the bottom with the handle on it."""
    ink, sky, line, deep = _page_tones(pal)
    ps = _OPT.get("set") or {}
    grey, ar = ps.get("grey", (110, 116, 124)), ps.get("ar", ink)
    fr = Image.new("RGBA", (S, _high()), _page_col(_mix(sky, (255, 255, 255), 0.88)) + (255,))
    pw, ph, px, py = 900, _high() - 90, 70, 34
    band = 0.11 * 990 / ph
    doc = _doc_shape(pw, ph, sky, band=band)
    _shadow(fr, doc.split()[3], px, py, blur=22, alpha=0.12, dy=10)
    fr.alpha_composite(doc, (px, py))
    band_top = py + ph - ph * band
    y = py + 60
    if page.get("title"):
        t = _fit_one(lambda s_: _t(INTER, page["title"], s_, ink, "ExtraBold"), 78, pw - 140)
        _put(fr, t, px + pw / 2, y + _h(t) / 2, "c")
        y += _h(t) + 18
    if page.get("sub"):
        st = _fit_one(lambda s_: _t(VAZIR, page["sub"], s_, grey, "Medium"), 34, pw - 140)
        _put(fr, st, px + pw / 2, y + _h(st) / 2, "c")
        y += _h(st) + 10
    d = ImageDraw.Draw(fr)
    words = page["words"]
    xl, xr = px + 120, px + pw - 64
    top0 = y + 26
    ys, rh = _rows(top0, band_top - 24, len(words), 0)

    def make(w, k):
        return _row_texts(w, k, INTER, VAZIR, ink, grey, ar, en=60, ipa=30, ar=56)

    k, two = _row_fit(words, make, xr - xl, rh * 0.74)
    for j, (yy, w) in enumerate(zip(ys, words)):
        cy = yy + rh / 2
        if j:  # the icon's thick grey lines
            d.rounded_rectangle([px + 56, yy - 4, px + pw - 56 - (120 if j == len(words) - 1 else 0), yy + 4], 4,
                                fill=line)
        nd = 46
        fr.alpha_composite(_colored(_circle_mask(nd), sky), (int(px + 56), int(cy - nd / 2)))
        _put(fr, _t(INTER, str(j + 1), 24, ink, "Bold"), px + 56 + nd / 2, cy, "c")
        (_two_lines if two else _side_by_side)(fr, *make(w, k), xl, xr, cy)
    by = py + ph - ph * band * 0.5
    if handle:
        _put(fr, _t(INTER, handle, 30, ink, "Bold"), px + 140, by)
    if of > 1:
        _put(fr, _t(INTER, f"{n} / {of}", 30, ink, "Bold"), px + pw - 20, by, "r")
    return fr


def _draw_skycards(page, pal, handle, n, of):
    """Light sky rows with a sky tab and the icon's grey lines as a quiet texture under the title."""
    ink, sky, line, deep = _page_tones(pal)
    ps = _OPT.get("set") or {}
    fr = Image.new("RGBA", (S, _high()), _page_col((255, 255, 255)) + (255,))
    d = ImageDraw.Draw(fr)
    y = 64
    if page.get("title"):
        t = _fit_one(lambda s_: _t(INTER, page["title"], s_, ink, "ExtraBold"), 84, S - 200)
        _put(fr, t, 60, y + _h(t) / 2)
        y += _h(t) + 16
    for k_, wd in enumerate((300, 300, 190)):  # three grey lines, the last shorter: the icon's text lines
        d.rounded_rectangle([60, y + k_ * 22, 60 + wd, y + k_ * 22 + 9], 5, fill=line)
    if page.get("sub"):
        st = _fit_one(lambda s_: _t(VAZIR, page["sub"], s_, ink, "Bold"), 38, S - 480)
        _put(fr, st, S - 60, y + 28, "r")
    y += 3 * 22 + 10
    words = page["words"]
    top0, gap = y + 18, 16
    ys, rh = _rows(top0, _high() - 96, len(words), gap)
    rh = min(rh, 180 * _high() / S)
    top = (top0 + _high() - 96) / 2 - (rh * len(words) + gap * (len(words) - 1)) / 2
    tint = _mix(sky, (255, 255, 255), 0.8) if not ps or ps["paper"] else _mix(ps["page"], (255, 255, 255), 0.72)
    xl, xr = 60 + 50, S - 60 - 36
    def make(w, k):
        return _row_texts(w, k, INTER, VAZIR, ink, ps.get("grey", (96, 104, 114)), ps.get("ar", ink), en=60, ipa=30,
                          ar=56)

    k, two = _row_fit(words, make, xr - xl, rh * 0.76)
    for j, w in enumerate(words):
        yy = top + j * (rh + gap)
        fr.alpha_composite(_colored(_round_mask(S - 120, rh, 22), tint), (60, int(yy)))
        fr.alpha_composite(_colored(_round_mask(14, rh - 30, 7), sky), (60 + 18, int(yy + 15)))
        (_two_lines if two else _side_by_side)(fr, *make(w, k), xl, xr, yy + rh / 2)
    _footer(fr, handle, n, of, ps.get("grey", (110, 116, 124)), font=INTER)
    return fr


# ---------------------------------------------------------------- torn paper (stacked: word over meaning, centred)
TORN = (22, 182, 214)        # the blue of the torn paper
TORN_RED = (206, 24, 32)     # the Arabic meanings
GLOW = (222, 246, 250)       # the soft pill behind each line


def _torn_band(h, col, seed=1):
    """A strip of torn coloured paper (S wide, its torn edge at about h): rough multi-scale edge, the white paper
    fibres showing along the tear, a faint texture. Returned with room under it for the tear."""
    rng = np.random.default_rng(seed)
    H_ = int(h + 40)
    xs = np.arange(S)
    edge = h + _smooth_noise(S, rng, 1.0, ((160, 16.0), (40, 6.0), (9, 2.2), (3, 0.8)))
    fib = edge + 3 + np.abs(_smooth_noise(S, rng, 1.0, ((22, 6.0), (5, 2.0))))
    yy = np.arange(H_)[:, None].astype(np.float32)
    paper = (yy <= edge[None, :]).astype(np.float32)
    fibre = ((yy > edge[None, :]) & (yy <= fib[None, :])).astype(np.float32)
    tex = 1 + 0.035 * rng.normal(0, 1, (H_, S)) + 0.04 * _smooth_noise(S, rng, 1.0, ((300, 1.0),))[None, :]
    rgb = np.array(col, np.float32)[None, None, :] * tex[..., None]
    rgb = rgb * paper[..., None] + np.array((248, 250, 251), np.float32) * fibre[..., None]
    alpha = np.clip(paper + fibre, 0, 1)
    del xs
    im = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha[..., None] * 255]).astype(np.uint8), "RGBA")
    return im


def _glow_pill(fr, cx, cy, w, h, col=GLOW, alpha=0.92):
    """A soft rounded tint behind a line of text (its edges blurred)."""
    m = _round_mask(w, h, min(18, h / 3))
    pad = 14
    big = Image.new("L", (int(w) + 2 * pad, int(h) + 2 * pad), 0)
    big.paste(m, (pad, pad))
    fr.alpha_composite(_colored(big.filter(ImageFilter.GaussianBlur(5)), col, alpha),
                       (int(cx - w / 2 - pad), int(cy - h / 2 - pad)))


def _poster(page, handle, n, of, L):
    """The centred poster layout of Torn paper / Clouds: L["bg"](has_title, has_sub) -> (frame, room top, room
    bottom, title y); every word centred with its meaning tight under it (the English parts at one size, the Arabic
    at its own, long meanings on two lines), the groups evenly spaced, the block centred in the room.
    L: title / sub colours + font, en (font, weight, colour, base size, glow or None), ar (font, weight, colour, base
    size, glow or None, bar colour), handle colour and place ("band" = bottom corners, "under" = centred under the
    words, the page number bottom right)."""
    has_t, has_s = bool(page.get("title")), bool(page.get("sub"))
    fr, room0, room1, ty = L["bg"](has_t, has_s)
    if has_t:
        t = _fit_one(lambda s_: _t(L["t_font"], page["title"], s_, L["t_col"], L["t_weight"]), 60, S - 160)
        _put(fr, t, S / 2, ty + _h(t) / 2, "c")
        ty += _h(t) + 12
    if has_s:
        st = _fit_one(lambda s_: _t(TAJAWAL, page["sub"], s_, L["s_col"], "Bold"), 34, S - 160)
        _put(fr, st, S / 2, ty + _h(st) / 2, "c")
    words = page["words"]
    en_font, en_weight, en_col, en_size, en_glow = L["en"]
    ar_font, ar_weight, ar_col, ar_size, ar_glow, bar = L["ar"]
    avail_w = S - 200
    hl = "glow" if L.get("mark") else _OPT.get("hl") or "glow"  # a design with its own mark ignores the menu
    accent = L.get("accent", en_col)
    if hl == "pill":  # a solid label: the word in white on the colour
        en_col = (255, 255, 255)
    # room above / under the word for its mark, so it never touches the line before or after
    room_t, room = {"swoosh": (0, 22), "underline": (0, 18), "circle": (18, 18), "pill": (16, 16),
                    "box": (16, 16), "brush": (8, 8)}.get(hl, (0, 0))

    def make_en(w, k, wrap):
        e, i = _entry(w, k, en_font, en_col, L.get("sub_ink", (96, 100, 108)), en=en_size, ipa=30,
                      w_en=en_weight, align="c", wrap=wrap, head_gap=room * k)
        if room and i is None and not w.get("def"):
            e = _pad_below(e, room * k)
        if room_t:
            e = _pad_above(e, room_t * k)
        return [e, i]

    def word_box(w, k, top):
        """(word image, left x, top) of the English word inside its centred block."""
        word = _t(en_font, w["en"], en_size * k, en_col, en_weight)
        line_w = _vis_w(word)
        if w.get("def") and w.get("ipa"):  # _entry put the IPA beside the word
            ipa_im = _ipa(w["ipa"], 30 * k, (0, 0, 0))
            if _vis_w(word) + _vis_w(ipa_im) <= wrap * 1.1:
                line_w += int(14 * k) + _vis_w(ipa_im)
        return word, S / 2 - line_w / 2, top

    def make_ar(w, k):
        col = L["ar_col"](w) if L.get("ar_col") else ar_col  # Colour match: the Arabic in its word's colour
        return _ar_img(w, ar_size * k, col, ar_font, ar_weight, bar, max_w=avail_w * 0.94)

    under = L.get("handle_at") == "under" and handle
    room1 -= 50 if under else 0
    gap_in, gap_out, px, py = L.get("gaps", (12, 58, 22, 9))  # px / py = the glow's padding around the letters
    groups, hs, total, k, wrap = _widest_type(
        lambda wr: _fit_stack(words, lambda w, k: make_en(w, k, wr), make_ar, avail_w, room1 - room0 - 2 * py, gap_in,
                              gap_out, k_max=_taller(1.3)), 640, avail_w * 0.94)
    y = room0 + (room1 - room0 - total) / 2
    for j, (w, g, gh) in enumerate(zip(words, groups, hs)):
        yy = y
        word, wx, wy = word_box(w, k, y + room_t * k)
        if hl != "glow" and not _hid(w, "mark"):
            _word_mark(fr, hl, word, wx, wy, j, accent, L, behind=True)
        for p in g:
            glow = (en_glow if hl == "glow" else None) if p is g[0] else ar_glow if p is g[-1] else None
            if _hid(w, "mark" if p is g[0] else "glow" if p is g[-1] else "def"):
                pass  # not said yet: its mark / glow waits with it
            elif p is g[0] and L.get("mark"):  # the design's own mark behind the word
                L["mark"](fr, S / 2, yy + _h(p) / 2, _vis_w(p) + 2 * px, _h(p) + 2 * py, j)
            elif glow:  # not behind the IPA / English meaning
                _glow_pill(fr, S / 2, yy + _h(p) / 2, _vis_w(p) + 2 * px, _h(p) + 2 * py, glow)
            _put(fr, p, S / 2, yy + _h(p) / 2, "c")
            yy += _h(p) + gap_in * k
        if hl != "glow" and not _hid(w, "mark"):
            _word_mark(fr, hl, word, wx, wy, j, accent, L, behind=False)
        y += gh + gap_out * k
    hc = L["h_col"]
    if under:  # the handle centred under the words, like a signature
        _put(fr, _t(L.get("h_font", INTER), handle, 30, hc, "Bold"), S / 2, y - gap_out * k + 46, "c")
    elif handle:
        _put(fr, _t(INTER, handle, 28, hc, "Bold"), 60, _high() - 36)
    if of > 1:
        _put(fr, _t(INTER, f"{n} / {of}", 28, L.get("n_col", hc), "Bold"), S - 60, _high() - 36, "r")
    return fr


# word highlights of the poster designs (Clouds / Torn paper): post(..., hl=key)
WORD_HIGHLIGHTS = [("Soft glow", "glow"), ("Marker", "marker"), ("Watercolour brush", "brush"),
                   ("Solid label", "pill"), ("Swoosh underline", "swoosh"), ("Underline bar", "underline"),
                   ("Outline box", "box"), ("Pen circle", "circle"), ("None", "none")]


def _word_mark(fr, hl, word, x, y, j, accent, L, behind):
    """One highlight on the English word whose letters start at (x, y): drawn behind the text (behind=True) or over
    it, depending on the kind."""
    w, h = _vis_w(word), _h(word)
    back = hl in ("marker", "brush", "pill")
    if back != behind or hl in ("glow", "none"):
        return
    if hl == "marker":
        band, pad = _marker_band(w + 26, h * 0.6, L.get("marker", MARKER), seed=20 + j)
        _multiply(fr, band, x - 13 - pad, y + h * 0.48 - pad)
    elif hl == "brush":  # a light watercolour stroke: the dark letters stay readable on it
        st = _brush_stroke(w + 110, h * 1.35, L.get("wash", _mix(accent, (255, 255, 255), 0.55)), seed=70 + j)
        _multiply(fr, st, x - 44, y - h * 0.18)
    elif hl == "pill":
        pw, ph = w + 54, h + 30
        m = _round_mask(pw, ph, ph / 2)
        _shadow(fr, m, x - 27, y - 15, blur=10, alpha=0.18, dy=6)
        fr.alpha_composite(_colored(m, L.get("pill", accent)), (int(x - 27), int(y - 15)))
    elif hl == "swoosh":
        sw, pad = _swoosh(w + 14, h * 0.3, accent, seed=30 + j, width=max(5, h * 0.17))
        fr.alpha_composite(sw, (int(x - 7 - pad), int(y + h * 0.84 - pad)))
    elif hl == "underline":
        t = max(5.0, h * 0.11)
        ImageDraw.Draw(fr).rounded_rectangle([x, y + h + 8, x + w, y + h + 8 + t], t / 2, fill=accent)
    elif hl == "box":
        ImageDraw.Draw(fr).rounded_rectangle([x - 20, y - 14, x + w + 20, y + h + 14], 14, outline=accent, width=4)
    elif hl == "circle":
        circ, pad = _pen_circle(w + 34, h + 30, L.get("pen", RED_PEN), 5.0, seed=4 + j)
        fr.alpha_composite(circ, (int(x - 17 - pad), int(y - 15 - pad)))


def _poster_set(ps):
    """What a full-page set changes in every poster: the quiet text and the marks of the Word highlight menu."""
    return dict(sub_ink=ps["grey"], marker=ps["marks"][0], wash=ps["marks"][0]) if ps else {}


def _draw_torn(page, pal, handle, n, of):
    """Torn blue paper at the top and bottom, light paper in between; every word centred with its meaning tight
    under it: the English in a strong serif, the Arabic big and red, each line on a soft glow; several meanings
    split by blue bars."""
    blue = _page_tones(pal)[1] if pal in MONO_SETS else TORN
    sc = _set_colors(pal) if pal not in MONO_SETS else None
    red, glow = TORN_RED, GLOW
    ps = _OPT.get("set") or {}
    if sc:  # paper in the set's base colour, meanings in its accent, glow a light accent
        blue, red, glow = sc["dk"], sc["deep"], sc["tint"]

    def bg(has_t, has_s):
        rng = np.random.default_rng(3)
        yy, xx = np.mgrid[0:_high(), 0:S].astype(np.float32)
        v = np.clip(((xx - S / 2) / (S * 0.7)) ** 2 + ((yy - _high() / 2) / (_high() * 0.6)) ** 2, 0, 1)
        base = np.array(_page_col((245, 247, 249)), np.float32) * (1 - 0.06 * v[..., None])
        base = base + rng.normal(0, 1.2, (_high(), S, 1))
        fr = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
        top_h = 150 if has_t and has_s else 112 if has_t or has_s else 64
        bot_h = 78
        top = _torn_band(top_h, blue, seed=11)
        bot = _torn_band(bot_h, blue, seed=12).transpose(Image.FLIP_TOP_BOTTOM)
        for band, y0 in ((top, 0), (bot, _high() - bot.height)):
            sh = _colored(band.split()[3].filter(ImageFilter.GaussianBlur(7)), (0, 0, 0), 0.3)
            fr.alpha_composite(sh, (0, y0 + (6 if y0 == 0 else -6)))
            fr.alpha_composite(band, (0, y0))
        return fr, top_h + 50, _high() - bot_h - 50, 24

    white = (255, 255, 255)
    return _poster(page, handle, n, of, dict(
        bg=bg, t_font=LITERATA, t_weight="ExtraBold", t_col=white, s_col=white,
        en=(LITERATA, "ExtraBold", ps.get("ink", (24, 22, 20)), 80, glow), ar=(TAJAWAL, "Black", red, 82, glow,
                                                               _mix(blue, (0, 0, 0), 0.08)),
        h_col=white, accent=_mix(blue, (0, 0, 0), 0.25), pen=red, **_poster_set(ps)))


CLOUD_SKY = (222, 237, 250)   # the sky around the page
CLOUD_RED = (220, 30, 38)     # the English words and the bars
CLOUD_GLOW = (255, 229, 224)  # the soft pink behind the English


def _cloud_band(h, col, seed=1, down=True):
    """A strip of sky with a puffy cloud edge (overlapping round bumps of different sizes) at about h."""
    rng = np.random.default_rng(seed)
    H_ = int(h + 90)
    s = 2
    m = Image.new("L", (S * s, H_ * s), 0)
    d = ImageDraw.Draw(m)
    d.rectangle([0, 0, S * s, h * s], fill=255)
    x = -40.0
    while x < S + 60:
        r = rng.uniform(34, 70)
        cy = h + rng.uniform(-6, 14) - r * 0.35
        d.ellipse([(x - r) * s, (cy - r) * s, (x + r) * s, (cy + r) * s], fill=255)
        x += r * rng.uniform(0.95, 1.35)
    m = m.resize((S, H_), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
    im = _colored(m, col)
    return im if down else im.transpose(Image.FLIP_TOP_BOTTOM)


def _draw_clouds(page, pal, handle, n, of):
    """A white page framed by soft sky clouds; every English word big and red on a soft pink glow, its meaning in
    heavy black Arabic under it, several meanings split by red bars; the handle centred under the words."""
    sky = _mix(_page_tones(pal)[1], (255, 255, 255), 0.72) if pal in MONO_SETS else CLOUD_SKY
    sc = _set_colors(pal) if pal not in MONO_SETS else None
    word, glow, pen = CLOUD_RED, CLOUD_GLOW, (30, 110, 200)
    if sc:  # sky = a light shade of the base, words + bars = the set's accent (or base) that reads on white
        sky, word, glow, pen = _mix(sc["ac"], (255, 255, 255), 0.7), sc["deep"], sc["tint"], sc["dk"]
    ps = _OPT.get("set") or {}
    if ps:
        sky = _mix(ps["on_white"], (255, 255, 255), 0.55) if ps["paper"] else ps["page"]
        glow = _mix(ps["on_white"], (255, 255, 255), 0.45)

    def bg(has_t, has_s):
        fr = Image.new("RGBA", (S, _high()), (255, 255, 255, 255))
        top_h = 150 if has_t and has_s else 118 if has_t or has_s else 70
        bot_h = 74
        side = Image.new("L", (S, _high()), 0)  # a thin soft sky frame on the sides
        ImageDraw.Draw(side).rectangle([0, 0, S, _high()], fill=255)
        ImageDraw.Draw(side).rounded_rectangle([30, 0, S - 30, _high()], 40, fill=0)
        fr.alpha_composite(_colored(side.filter(ImageFilter.GaussianBlur(14)), sky))
        for band, y0 in ((_cloud_band(top_h, sky, 21), 0), (_cloud_band(bot_h, sky, 22, down=False), None)):
            y0 = 0 if y0 == 0 else _high() - band.height
            glow = _colored(band.split()[3].filter(ImageFilter.GaussianBlur(10)), _mix(sky, (0, 0, 0), 0.06), 0.5)
            fr.alpha_composite(glow, (0, y0))
            fr.alpha_composite(band, (0, y0))
        return fr, top_h + 64, _high() - bot_h - 60, 28

    ink = ps.get("ink", (18, 18, 20))
    return _poster(page, handle, n, of, dict(
        bg=bg, t_font=POPPINS_B, t_weight="Bold", t_col=word, s_col=ink,
        en=(POPPINS_B, "Bold", word, 84, glow), ar=(TAJAWAL, "Black", ink, 80, None, word),
        h_col=ps.get("grey", (70, 70, 78)), h_font=POPPINS_B, handle_at="under", accent=word,
        pen=pen, **{"sub_ink": (110, 110, 118), "wash": _mix(sky, (120, 180, 235), 0.45), **_poster_set(ps),
           **({"wash": glow, "marker": glow} if ps else {})}))  # the coloured word needs a light mark


# ---------------------------------------------------------------- Colour match designs: every word its own colour,
# its Arabic meaning in a deep shade of that same colour (the pair reads as one), warm paper, no rules
_CM_TINTS = [(255, 214, 120), (150, 200, 255), (255, 160, 185), (150, 225, 170), (200, 175, 255), (255, 186, 140)]
_CM_INKS = [(150, 98, 0), (22, 84, 176), (184, 30, 74), (20, 116, 58), (100, 56, 186), (176, 70, 24)]
_CM_PASTEL = [(255, 230, 120), (186, 218, 255), (255, 196, 210), (186, 236, 196), (222, 206, 255), (255, 210, 170)]
_CM_TILT = [-1.3, 1.0, -0.8, 1.2, -1.0, 0.9]


def _crayon(w, h, col, seed=1):
    """A waxy crayon fill: wobbly top and bottom edges, grainy streaks along the stroke."""
    rng = np.random.default_rng(seed)
    w, h = int(w), int(h)
    yy = np.mgrid[0:h, 0:w][0].astype(np.float32)
    top = 4 + _smooth_noise(w, rng, 4)[None, :]
    bot = h - 4 + _smooth_noise(w, rng, 4)[None, :]
    inside = ((yy > top) & (yy < bot)).astype(np.float32)
    g = rng.uniform(0, 1, (h // 2 + 2, w // 6 + 2))
    g = np.array(Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), np.float32) / 255
    tex = np.clip(0.35 + 0.55 * g + 0.35 * rng.uniform(0, 1, (h, w)), 0, 1)
    tex = (tex > 0.55) * 0.85 + 0.15 * tex
    a = Image.fromarray((inside * tex * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    return _colored(a, col)


def _ink_wash(w, h, col, seed=1):
    """A loose watercolour puddle: a soft rounded slab, paler inside, the pigment pooled darker at the rim.
    -> (image, pad)."""
    rng = np.random.default_rng(seed)
    pad = 24
    W_, H_ = int(w + 2 * pad), int(h + 2 * pad)
    m = Image.new("L", (W_, H_), 0)
    n_ = 64
    ang = np.linspace(0, 2 * np.pi, n_, endpoint=False)
    rr = 1 + _smooth_noise(n_ + 8, rng, 0.06, ((8, 1.0), (3, 0.4)))[:n_]
    e = 2 / 4.5  # superellipse
    ImageDraw.Draw(m).polygon([(W_ / 2 + (w / 2 + 4) * r * np.sign(np.cos(t)) * abs(np.cos(t)) ** e,
                                H_ / 2 + (h / 2 + 2) * r * np.sign(np.sin(t)) * abs(np.sin(t)) ** e)
                               for t, r in zip(ang, rr)], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(2.2))
    a = np.array(m, np.float32) / 255
    edge = np.clip(a - np.array(m.filter(ImageFilter.GaussianBlur(9)), np.float32) / 255, 0, 1) * 1.8
    blot = np.array(Image.fromarray((rng.uniform(0, 1, (H_ // 10 + 2, W_ // 10 + 2)) * 255).astype(np.uint8))
                    .resize((W_, H_), Image.BICUBIC), np.float32) / 255
    alpha = np.clip(a * (0.55 + 0.25 * blot) + edge * 0.5, 0, 1)
    return _colored(Image.fromarray((alpha * 255).astype(np.uint8)), col), pad


def _tilted_pill(fr, x0, y0, w, h, col, j):
    """A pastel pill leaning a little, a soft shadow in a deeper shade of its own colour, a faint shine on top."""
    w, h, p = int(w), int(h), 50
    lay = Image.new("RGBA", (w + 2 * p, h + 2 * p), (0, 0, 0, 0))
    m = Image.new("L", lay.size, 0)
    r = h * 0.32
    ImageDraw.Draw(m).rounded_rectangle([p, p, p + w, p + h], r, fill=255)
    sh = Image.new("L", lay.size, 0)
    sh.paste(m.crop((0, 0, lay.width, lay.height - 6)), (0, 6))
    lay.alpha_composite(_colored(sh.filter(ImageFilter.GaussianBlur(12)), _mix(col, (0, 0, 0), 0.35), 0.32))
    lay.alpha_composite(_colored(m, col))
    hi = Image.new("L", lay.size, 0)
    ImageDraw.Draw(hi).rounded_rectangle([p + 3, p + 2, p + w - 3, p + h * 0.45], r, fill=255)
    hi = Image.composite(hi, Image.new("L", lay.size, 0), m)
    lay.alpha_composite(_colored(hi.filter(ImageFilter.GaussianBlur(4)), (255, 255, 255), 0.28))
    t = _CM_TILT[j % len(_CM_TILT)]
    lim = math.degrees(math.asin(min(1, 10 / max(w, 1))))  # the ends move at most ~5 px up / down
    lay = lay.rotate(math.copysign(min(abs(t), lim), t), resample=Image.BICUBIC)
    fr.alpha_composite(lay, (int(x0 - p), int(y0 - p)))


def _colour_match(page, pal, handle, n, of, kind):
    """The Colour match designs (kind = pastel / watercolour / crayon / tape / inkwash): warm paper, every word
    centred on its own colour mark, its Arabic meaning under it in a deep shade of the same colour."""
    sc = _set_colors(pal)
    if sc:  # a colour set: its strong colours (lightened for the marks), its deep colours for the Arabic
        cols = sc["pens"] if _OPT.get("set") else [_mix(c, (255, 255, 255), 0.45) for c in sc["pens"]]
        inks = sc["inks"]
    else:
        cols, inks = (_CM_PASTEL if kind == "pastel" else _CM_TINTS), _CM_INKS
    words = page["words"]

    def ar_col(w):
        return inks[next((i for i, x in enumerate(words) if x["en"] == w["en"]), 0) % len(inks)]

    def mark(fr, cx, cy, w, h, j):  # (cx, cy) = the word's centre, w x h = the box around its letters
        c = cols[j % len(cols)]
        x0, y0 = cx - w / 2, cy - h / 2
        if kind == "pastel":
            _tilted_pill(fr, x0, y0, w, h, c, j)
        elif kind == "watercolour":
            _multiply(fr, _brush_stroke(w + 40, h * 1.05, c, seed=70 + j), x0 - 20, y0 - h * 0.02)
        elif kind == "crayon":
            cr = _crayon(w + 24, h * 0.98, c, 50 + j).rotate([-1.0, 0.8, -0.6, 1.0, -0.8][j % 5], Image.BICUBIC,
                                                             expand=True)
            _multiply(fr, cr, cx - cr.width / 2, cy - cr.height / 2)
        elif kind == "tape":
            tp = _tape(w + 30, h * 1.02, c, seed=90 + j)
            sh = _colored(tp.split()[3].filter(ImageFilter.GaussianBlur(5)), _mix(c, (0, 0, 0), 0.4), 0.25)
            fr.alpha_composite(sh, (int(cx - tp.width / 2), int(cy - tp.height / 2 + 4)))
            _multiply(fr, tp, cx - tp.width / 2, cy - tp.height / 2)
        else:  # inkwash
            bl, pad = _ink_wash(w + 20, h, c, 11 + j)
            _multiply(fr, bl, x0 - 10 - pad, y0 - pad)

    def bg(has_t, has_s):
        fr = _grain(Image.new("RGBA", (S, _high()), _page_col((252, 251, 248)) + (255,)), 2.2)
        return fr, 110 + 60 * has_t + 40 * has_s, _high() - 100, 70

    ps = _OPT.get("set") or {}
    ink = ps.get("ink", (18, 18, 26))
    gaps = {"pastel": (18, 74, 26, 11), "watercolour": (16, 74, 26, 12), "crayon": (16, 74, 24, 11),
            "tape": (18, 74, 26, 12), "inkwash": (18, 74, 30, 12)}[kind]
    return _poster(page, handle, n, of, dict(
        bg=bg, t_font=ALEXANDRIA, t_weight="Bold", t_col=ink, s_col=ink, en=(ALEXANDRIA, "Bold", ink, 82, None),
        ar=(TAJAWAL, "Black", ink, 80, None, ink), h_col=ps.get("grey", (90, 90, 100)), n_col=ps.get("grey", (110, 110, 120)),
        accent=ink,
        handle_at="under", mark=mark, ar_col=ar_col, gaps=gaps,
        **_poster_set(ps)))


def _draw_cm_pastel(page, pal, handle, n, of):
    return _colour_match(page, pal, handle, n, of, "pastel")


def _draw_cm_watercolour(page, pal, handle, n, of):
    return _colour_match(page, pal, handle, n, of, "watercolour")


def _draw_cm_crayon(page, pal, handle, n, of):
    return _colour_match(page, pal, handle, n, of, "crayon")


def _draw_cm_tape(page, pal, handle, n, of):
    return _colour_match(page, pal, handle, n, of, "tape")


def _draw_cm_inkwash(page, pal, handle, n, of):
    return _colour_match(page, pal, handle, n, of, "inkwash")


_DRAW = {"cards": _draw_cards, "grid": _draw_grid, "table": _draw_table, "notebook": _draw_notebook,
         "minimal": _draw_minimal, "chalk": _draw_chalk, "poster": _draw_poster, "glass": _draw_glass,
         "bento": _draw_bento, "swiss": _draw_swiss, "dictionary": _draw_dictionary, "chat": _draw_chat,
         "sticky": _draw_sticky, "brutal": _draw_brutal, "aurora": _draw_aurora,
         "highlighter": _draw_highlighter, "brush": _draw_brush, "swoosh": _draw_swoosh, "tape": _draw_tape,
         "soft": _draw_soft, "pencil": _draw_pencil, "document": _draw_document,
         "skycards": _draw_skycards, "torn": _draw_torn,
         "clouds": _draw_clouds, "cm_pastel": _draw_cm_pastel, "cm_watercolour": _draw_cm_watercolour,
         "cm_crayon": _draw_cm_crayon, "cm_tape": _draw_cm_tape, "cm_inkwash": _draw_cm_inkwash}


def post(page, style=DEFAULT_STYLE, palette="own", handle="", n=1, of=1, fonts=0, layout="side",
         en_font="", ar_font="", hl="glow", hide=None, memo=None, ink=None, height=S):
    """One page of words as a square RGB image (height = a taller one for the videos, laid out anew: the designs of the
    menu only). (fonts = a FONT_SETS number, 0 = the design's own; layout = "side" /
    "stack" for the highlight designs; en_font / ar_font = any library font for that language, over `fonts`;
    hl = a WORD_HIGHLIGHTS key for the poster designs; hide = {(word index, part)} left out, see _hid;
    ink = {(word index, part): colour or None}, see _ink; memo = a dict kept between drawings of this very page, see _again)."""
    words = [dict(j=j, en=w["en"], ar=w["ar"], ipa=w.get("ipa", ""), **({"def": w["def"]} if w.get("def") else {}),
                  **({"alts": list(w["alts"])} if len(w.get("alts") or []) > 1 else {}))
             for j, w in enumerate(page.get("words", []))][:6]
    if not words:
        raise ValueError("a post needs at least one word")
    pg = dict(title=page.get("title", ""), sub=page.get("sub", ""), words=words)
    fn = _DRAW.get(style, _DRAW[DEFAULT_STYLE])
    with _LOCK:
        use_fonts(fonts, en_font, ar_font)
        own = palette in (OWN, "", None) or palette not in DUOS and palette not in PAGE_SETS
        _OPT.update(recolour=not own and palette not in MONO_SETS, set=_set(palette) if palette in PAGE_SETS else None,
                    layout=layout if layout in dict((v, v) for _, v in LAYOUTS) else "side",
                    hl=hl if hl in dict((v, v) for _, v in WORD_HIGHLIGHTS) else "glow",
                    hide=hide, memo=memo, ink=ink, height=S if style in [v for _, v in MORE_STYLES] else int(height))
        try:
            return fn(pg, DEFAULT_PALETTE if own else palette, handle or "", n, of).convert("RGB")
        finally:
            use_fonts(0)
            _OPT.clear()
            trim_text(600)  # many posts in a row: the memory stays level


# ---------------------------------------------------------------- a whole sheet -> posts
POST_MAX = 6  # words on one post


def pages(words, per=4, title="", subtitle=""):
    """The sheet's words (word_import.read_words) cut in order into posts of `per` words. A post takes the sheet's
    Title / Subtitle in effect at its first word, else the ones typed in the app; {n} = the post number."""
    per = max(1, min(POST_MAX, int(per or 4)))
    out = []
    for k in range(0, len(words), per):
        chunk = words[k:k + per]
        n = str(len(out) + 1)
        t = chunk[0].get("title") or title or ""
        st = (chunk[0].get("sub") if chunk[0].get("title") else "") or subtitle or ""
        out.append(dict(title=t.replace("{n}", n), sub=st.replace("{n}", n),
                        words=[dict(en=w["en"], ar=w["ar"], ipa=w.get("ipa", ""),
                                    **({"def": w["def"]} if w.get("def") else {}),
                                    **({"alts": w["alts"]} if w.get("alts") else {})) for w in chunk]))
    return out


def make_posts(pgs, out_dir, style=DEFAULT_STYLE, palette="own", handle="", progress=None,
               stop=None, fonts=0, layout="side", en_font="", ar_font="", hl="glow"):
    """Every page as post_NN.png in out_dir + all of them in one .zip -> (png paths, zip path)."""
    import zipfile
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for k, pg in enumerate(pgs, 1):
        if stop:
            stop()
        path = os.path.join(out_dir, f"post_{k:02d}.png")
        post(pg, style, palette, handle, k, len(pgs), fonts, layout, en_font, ar_font, hl).save(path,
                                                                                               optimize=True)
        paths.append(path)
        if progress:
            progress(k / len(pgs), f"Post {k} of {len(pgs)}")
    zpath = os.path.join(out_dir, "posts.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p_ in paths:
            z.write(p_, os.path.basename(p_))
    return paths, zpath


# ---------------------------------------------------------------- the 📱 app designs (they use the helpers above)
from . import app_posts  # noqa: E402

_DRAW.update(app_posts.DRAW)
STYLES[:0] = app_posts.STYLES
