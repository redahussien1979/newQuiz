"""🖼️ Quiz Images tab: a still picture of one question and its options (no answer), drawn for reading — big, clear
type on clean cards. Independent of the videos: its own questions (Excel sheet or text) and settings. Design "Premium": soft paper background with two blurred colour
glows, a white question card with a numbered badge, one white card per option with a coloured letter tile.
One text size for the question and ONE size for all its options (the biggest that fits), every element placed by
its ink, the whole block centred between the header and the footer."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import os

from . import core
from .core import text_img
from .strings import S, level_key

_widths = {}


def text_width(txt, size, weight="Black"):
    """core.text_width, remembered (the fitting below measures the same words many times)."""
    k = (core._state["font"], txt, size, weight)
    if k not in _widths:
        if len(_widths) > 200000:
            _widths.clear()
        _widths[k] = core.text_width(txt, size, weight)
    return _widths[k]


def wrap(txt, size, weight, max_w):
    lines, cur = [], ""
    for w in str(txt).split():
        test = (cur + " " + w).strip()
        if cur and text_width(test, size, weight) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = test
    return lines + ([cur] if cur else [])

SS = 3  # shapes are drawn 3x and scaled down: smooth edges

LOOKS = {
    "light": dict(bg=(246, 243, 237), glow1=(124, 108, 255), glow2=(255, 176, 72), card=(255, 255, 255),
                  ink=(24, 27, 52), soft=(112, 116, 140), shadow=(40, 36, 80), chip=(24, 27, 52),
                  chip_ink=(255, 255, 255), dot=(24, 27, 52), dot_off=(214, 209, 200)),
    "dark": dict(bg=(16, 19, 38), glow1=(98, 84, 255), glow2=(255, 140, 64), card=(30, 35, 66),
                 ink=(246, 246, 252), soft=(160, 166, 200), shadow=(0, 0, 0), chip=(255, 255, 255),
                 chip_ink=(16, 19, 38), dot=(255, 255, 255), dot_off=(58, 64, 104)),
}
TILES = [(255, 94, 98), (64, 132, 255), (255, 170, 30), (30, 190, 110)]  # one colour per option
LEVEL_COLS = dict(easy=(30, 190, 110), medium=(255, 170, 30), hard=(255, 94, 98))
CTA = dict(ar="اكتب إجابتك في التعليقات", en="Write your answer in the comments")

W = 1080
SIZES = {"story": (1080, 1920), "facebook": (1080, 1350), "square": (1080, 1080)}
SIZE_CHOICES = [("Story / Reels / Shorts 1080×1920 (9:16)", "story"),
                ("Facebook / Instagram post 1080×1350 (4:5)", "facebook"), ("Square post 1080×1080 (1:1)", "square")]
X0, X1 = 60, W - 60  # cards


def _ink(im):
    """Crop a text image to its ink (exact placement)."""
    return im.crop(im.getchannel("A").getbbox() or (0, 0, 1, 1))


def _line(txt, size, col, weight="Black"):
    """(image cropped left-right to its ink, y of its baseline in it): lines placed on baselines, not on ink, so a
    line with no tall letters or no descenders sits on the same rhythm as the others."""
    im = text_img(txt, size, col, weight, shadow=False)
    box = im.getchannel("A").getbbox() or (0, 0, 1, 1)
    im = im.crop((box[0], 0, box[2], im.height))
    try:
        if core._basic_font(txt) or core._fit_text(txt)[1]:
            raise ValueError  # drawn in more than one font: ink centre instead
        t2, kw = core._prep(core._fit_text(txt)[0])  # the same text text_img draws
        f = core.get_font(core.fit_size(txt, size, weight, None), weight, core._state["font"])
        top = core._measure.textbbox((0, 0), t2, font=f, **kw)[1]
        return im, 30 - top + f.getmetrics()[0]
    except Exception:
        return im, (box[1] + box[3]) // 2 + int(size * 0.3)


FINE = 4


def _fine(txt, size, col, weight="Black"):
    """_line drawn 4x and scaled down: crisp edges, and no hairline where a font's joined letters only touch."""
    n = len(core._tcache)
    im, base = _line(txt, size * FINE, col, weight)
    while len(core._tcache) > n:  # a big picture used once: not kept in memory
        core._tcache.popitem()
    up = -base % FINE  # the baseline on a whole pixel
    big = Image.new("RGBA", (im.width + -im.width % FINE, im.height + up + -(im.height + up) % FINE), col + (0,))
    big.paste(im, (0, up))
    a = big.getchannel("A").resize((big.width // FINE, big.height // FINE), Image.LANCZOS)
    out = Image.new("RGBA", a.size, col + (255,))
    out.putalpha(a)
    return out, (base + up) // FINE


def _clear(lines, size, weight, least):
    """The line pitch at which no letter or dot comes near one of the line below (centred or not: checked column by
    column a few px either way), at least `least`."""
    if len(lines) < 2:
        return least
    prof = []
    for l in lines:
        im, base = _line(l, size, (0, 0, 0), weight)
        a = np.asarray(im.getchannel("A")) > 60
        pad = (W * 2 - a.shape[1]) // 2
        a = np.pad(a, ((0, 0), (pad, W * 2 - a.shape[1] - pad)))
        some = a.any(0)
        top = np.where(some, a.argmax(0) - base, 9999)
        bot = np.where(some, a.shape[0] - 1 - a[::-1].argmax(0) - base, -9999)
        r = max(3, int(size * 0.12))  # room to the sides too
        bot = np.max([np.roll(bot, d) for d in range(-r, r + 1, 2)], 0)
        prof.append((top, bot))
    need = max(int((prof[j][1] - prof[j + 1][0]).max()) for j in range(len(prof) - 1))
    return max(least, need + int(size * 0.13))


def _t(txt, size, col, weight="Black"):
    return _ink(text_img(txt, size, col, weight, shadow=False))


def _rrect(w, h, r, fill):
    big = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], r * SS, fill=255)
    m = big.resize((w, h), Image.LANCZOS)
    im = Image.new("RGBA", (w, h), fill + (255,))
    im.putalpha(m)
    return im


def _circle(d, fill):
    return _rrect(d, d, d // 2, fill)


def _shadow(frame, x, y, w, h, r, col, alpha, blur, dy):
    pad = blur * 3
    sh = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad, pad + w, pad + h], r, fill=col + (alpha,))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    frame.alpha_composite(sh, (int(x - pad), int(y - pad + dy)))


def _card(frame, x, y, w, h, r, lk, light, kind="opt", k=0):
    if light:  # two shadows: a soft wide one + a tight contact one
        _shadow(frame, x, y, w, h, r, lk["shadow"], 46, 34, 22)
        _shadow(frame, x, y, w, h, r, lk["shadow"], 30, 6, 4)
    else:
        _shadow(frame, x, y, w, h, r, lk["shadow"], 140, 30, 18)
    frame.alpha_composite(_rrect(w, h, r, lk["card"]), (int(x), int(y)))
    if not light:  # thin light rim on top of the dark cards
        rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle([0, 0, w - 1, h - 1], r, outline=(255, 255, 255, 26), width=2)
        frame.alpha_composite(rim, (int(x), int(y)))


def _badge(lay, x, y, d, i, lk):
    """The question number on the card's top edge: a coloured disc in a ring of the card colour."""
    col = lk.get("accent", TILES[i % 4])
    _shadow(lay, x, y, d, d, d // 2, col, 90, 14, 8)
    ring = _circle(d, lk["card"])
    ring.alpha_composite(_circle(d - 16, col), (8, 8))
    num = _t(str(i + 1), int(d * 0.5), lk.get("badge_ink", (255, 255, 255)))
    ring.alpha_composite(num, ((d - num.width) // 2, (d - num.height) // 2))
    lay.alpha_composite(ring, (x, y))


def _tile(lay, x, y, s, k, letter, lk):
    """The option's letter on a rounded square in the option's colour."""
    lay.alpha_composite(_rrect(s, s, int(s * 0.29), lk.get("tiles", TILES)[k]), (x, y))
    let = _t(letter, int(s * 0.58), lk.get("tile_ink", (255, 255, 255)))
    lay.alpha_composite(let, (x + (s - let.width) // 2, y + (s - let.height) // 2))


def _background(lk, light, H):
    bg = Image.new("RGBA", (W, H), lk["bg"] + (255,))
    small = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))  # glows drawn at 1/4 size, blurred, scaled up
    d = ImageDraw.Draw(small)
    a = 70 if light else 95
    d.ellipse([150, -70, 340, 150], fill=lk["glow1"] + (a,))
    d.ellipse([-90, H // 4 - 150, 120, H // 4 + 40], fill=lk["glow2"] + (a - 10,))
    small = small.filter(ImageFilter.GaussianBlur(38))
    bg.alpha_composite(small.resize((W, H), Image.BICUBIC))
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # faint dot grid
    dd = ImageDraw.Draw(dots)
    col = (lk["ink"] + (16,)) if light else (255, 255, 255, 14)
    for yy in range(30, H, 44):
        for xx in range(30 + (22 if (yy // 44) % 2 else 0), W, 44):
            dd.ellipse([xx - 2, yy - 2, xx + 2, yy + 2], fill=col)
    bg.alpha_composite(dots)
    return bg


def _balanced(txt, size, weight, max_w, n_lines):
    """Lines of even width: the narrowest wrap width that still needs no more than n_lines (None if it can't)."""
    if len(wrap(txt, size, weight, max_w)) > n_lines:
        return None
    lo, hi = max(text_width(w, size, weight) for w in (txt.split() or [txt])), max_w
    while hi - lo > 4:
        mid = (lo + hi) / 2
        if len(wrap(txt, size, weight, mid)) <= n_lines:
            hi = mid
        else:
            lo = mid
    return wrap(txt, size, weight, hi)


LEAD_AR, LEAD_EN = 1.42, 1.22  # line pitch / size: Arabic needs room for its dots and tall letters, English does not


def _lead(txt):
    return LEAD_AR if core.is_rtl(txt) else LEAD_EN


def _fit_question(txt, max_w, top=88, max_h=10 ** 6, lead=None):
    """Size and lines of the question: for 1 to 8 lines the biggest size that fits the width (lines balanced) and
    the height max_h, then the best of them — fewer lines win unless they cost a lot of size. English (and other
    left-to-right text) pays more for each extra line: 2-3 wide, even lines read cleaner than a narrow column."""
    rtl = core.is_rtl(txt)
    lead = lead or _lead(txt)
    cost = 0.15 if rtl else 0.2  # size given up per extra line (up to 3 lines)
    best = None
    for n_lines in range(1, 9):
        for size in range(top, 27, -2):
            pitch = int(size * lead)
            if pitch * (n_lines - 1) + size * 1.35 > max_h:
                continue
            if text_width(txt, size, "Black") > n_lines * max_w:  # cannot fit in n_lines: smaller
                continue
            lines = _balanced(txt, size, "Black", max_w, n_lines)
            if lines and all(text_width(l, size, "Black") <= max_w for l in lines):
                n_l = len(lines)  # 2-3 lines cost some size; past 3 only a little more (long questions)
                score = size * (1 - cost * min(n_l - 1, 2)) - (1.5 if rtl else 3) * max(0, n_l - 3)
                if best is None or score > best[0]:
                    best = (score, size, lines)
                break
    if not rtl and best:  # English: the fewest lines that keep >= 82 % of the biggest size (wide, even lines)
        fits = []
        for n_lines in range(1, 9):
            for size in range(top, 27, -2):
                if int(size * lead) * (n_lines - 1) + size * 1.35 > max_h:
                    continue
                if text_width(txt, size, "Black") > n_lines * max_w:
                    continue
                lines = _balanced(txt, size, "Black", max_w, n_lines)
                if lines and len(lines) == n_lines and all(text_width(l, size, "Black") <= max_w for l in lines):
                    fits.append((size, lines))
                    break
        if fits:
            biggest = max(sz for sz, _ in fits)
            size, lines = next((sz, ls) for sz, ls in fits if sz >= 0.82 * biggest)
            return size, lines, int(size * lead)
    _, size, lines = best or (0, 28, wrap(txt, 28, "Black", max_w))
    return size, lines, int(size * lead)


def _opt_lines(o, sz, max_w):
    """An option on one line, or on two balanced lines when it is too long."""
    if text_width(o, sz, "Bold") <= max_w:
        return [o]
    return _balanced(o, sz, "Bold", max_w, 2)


def _fit_options(opts, max_w, top=70):
    """ONE size for every option: the biggest at which each fits on one line, or — when that is much bigger — with
    the long ones on two balanced lines."""
    one = next((sz for sz in range(top, 21, -2) if all(text_width(o, sz, "Bold") <= max_w for o in opts)), 22)
    for sz in range(top, one, -2):
        ls = [_opt_lines(o, sz, max_w) for o in opts]
        if all(ls) and all(text_width(l, sz, "Bold") <= max_w for x in ls for l in x) and sz >= one * 1.2:
            return sz, ls
    return one, [[o] for o in opts]


HEADER_PARTS = [("Question number (Question 1 of 5)", "count"), ("Difficulty", "level"), ("Progress bars", "progress")]


_metrics = {}


def _tall(rtl):
    """Height of a tall letter (alef / H) of the chosen font, for size 1: text is centred and sized by it, so every
    font sits right in the cards."""
    key = (core._state["font"], bool(rtl))
    if key not in _metrics:
        b = core.text_bbox("ا" if rtl else "H", 200, "Bold")
        _metrics[key] = max(0.4, min(1.0, (b[3] - b[1]) / 200))
    return _metrics[key]


def own_font_file(look):
    """The design's own font (LOOKS key `font`), or None: it is drawn in the app's font."""
    fam = LOOKS.get(look, {}).get("font")
    return core._family_file(fam) if fam else None


def draw_question(q, i, n, lang="ar", handle="", look="light", size="story", header=("count", "level", "progress"),
                  cta=None, own_font=True, zoom=None, sharp=False):
    """_draw_question; own_font = no font chosen in the app: the design is drawn in its own font (LOOKS key `font`);
    zoom = zoom_text's settings (dict): a tiny text laid on the finished picture, which stays as it is; sharp = the
    same picture with its longest side at SHARP px."""
    old = core._state["font"]
    if own_font:
        core._state["font"] = own_font_file(look) or old
    try:
        im = _draw_question(q, i, n, lang, handle, look, size, header, cta)
        zoom = zoom_for(q, zoom)
        if zoom:
            return zoom_text(im, sharp=sharp, **zoom)
        return enlarge(im) if sharp else im
    finally:
        core._state["font"] = old
        if len(core._tcache) > 200:  # hundreds of questions: the remembered text pictures would fill the memory
            core._tcache.clear()


SHARP = 2048  # px, the longest side Facebook keeps: a bigger picture is shrunk to it, a smaller one is not enlarged


def enlarge(im):
    """The finished picture with its longest side at SHARP px, its edges crisp."""
    k = SHARP / max(im.size)
    big = im.convert("RGB").resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    return big.filter(ImageFilter.UnsharpMask(1, 60, 10))  # edges only: paper grain stays as it is


ZOOM_AT = (0.046, 0.29)  # the text's middle (share of the width / height): the empty margin beside the question
ZOOM_SIZES = (5, 14, 7)  # px: smallest / largest / usual; 6-7 px still reads after JPEG when zoomed in


def zoom_for(q, zoom):
    """The zoom text's settings for question q (None = no text): with expl=True its own explanation, else — or when it
    has none — the text typed for every picture."""
    zoom = dict(zoom or {})
    own = str(q.get("expl") or "").strip() if zoom.pop("expl", False) else ""
    zoom["text"] = own or str(zoom.get("text") or "").strip()
    return zoom if zoom["text"] else None


def zoom_text(im, text, at=ZOOM_AT, angle=90, size=ZOOM_SIZES[2], font=None, sharp=False):
    """A text too small to notice, read by zooming in. at = its middle, angle = its direction (90 = reads upwards).
    In the picture's font (font = its file, None = the chosen one), letters as tall as Cairo's at this size, in a tone of
    what is behind it. It moves up to 80 px from `at` to the calmest spot, so it never lands on letters, a frame or a
    pattern. Nothing else in the picture changes. sharp = on the enlarged picture: the same text at the same place,
    drawn with all the pixels it has there, so it stays readable after Facebook's compression."""
    a = np.radians(angle)
    room = min(im.width * 0.92 / max(abs(np.cos(a)), 1e-6), im.height * 0.88 / max(abs(np.sin(a)), 1e-6))
    masks, seen, old = [], set(), core._state["font"]
    try:
        rtl, font = core.is_rtl(str(text)), font or old
        core._state["font"] = core.DEFAULT_FONT
        size *= _tall(rtl)
        core._state["font"] = font
        core._state["font"] = core._font_for("ا" if rtl else "H")  # Cairo for Arabic in a font without it
        size /= _tall(rtl)
        core._state["font"] = font
        big8, big4 = round(size * 8), round(size * 4)
        for share in (1, 0.62, 0.42, 0.28):  # a long text: one long line, or more and shorter ones
            lines = []
            for part in str(text or "").splitlines():  # measured big: tiny sizes round the widths
                part = core._spell_symbols(part)
                n = len(wrap(part, big8, "Bold", room * share * 8))
                if n:  # an empty line is left out; several lines are made even
                    lines += _balanced(part, big8, "Bold", room * share * 8, n) if n > 1 else [part]
            if lines and tuple(lines) not in seen:
                seen.add(tuple(lines))
                rows = [_line(l, big4, (0, 0, 0), "Bold") for l in lines]  # drawn 4x, turned, then scaled down
                pitch = int(big4 * 1.7)
                big = Image.new("L", (max(r.width for r, _ in rows) + 16, pitch * (len(rows) + 1)), 0)
                for j, (r, base) in enumerate(rows):
                    big.paste(r.getchannel("A"), ((big.width - r.width) // 2, pitch * (j + 1) - base), r.getchannel("A"))
                big = big.crop(big.getbbox()).rotate(angle, Image.BICUBIC, expand=True)
                small = big.resize((max(1, round(big.width / 4)), max(1, round(big.height / 4))), Image.LANCZOS)
                masks.append((len(lines), np.asarray(small, np.float32) / 255, big))
    finally:
        core._state["font"] = old
    if not masks:
        return enlarge(im) if sharp else im

    px = np.asarray(im.convert("RGB"), np.float32)
    lum = px @ np.array((0.299, 0.587, 0.114), np.float32)
    sums = [np.pad(v.astype(np.float64).cumsum(0).cumsum(1), ((1, 0), (1, 0))) for v in (lum, lum ** 2)]
    H_, W_ = lum.shape
    m = 5  # px kept free around the text and at the page's edge
    best = None
    for n_lines, mk, big in masks:
        h, w = mk.shape
        x0, y0 = at[0] * W_ - w / 2, at[1] * H_ - h / 2
        x0, y0 = min(max(x0, m), max(m, W_ - w - m)), min(max(y0, m), max(m, H_ - h - m))
        for dy in range(-80, 81, 4):
            for dx in range(-80, 81, 2):
                x, y = int(x0 + dx), int(y0 + dy)
                if x < m or y < m or x + w > W_ - m or y + h > H_ - m:
                    continue
                l, t, r, b = x - m, y - m, x + w + m, y + h + m
                n = (r - l) * (b - t)
                mean, sq = ((s[b, r] - s[t, r] - s[b, l] + s[t, l]) / n for s in sums)
                busy = max(0.0, sq - mean ** 2) ** 0.5
                cost = max(busy, 5) + 0.05 * (dx * dx + dy * dy) ** 0.5 + 0.5 * n_lines  # paper grain counts as calm
                if best is None or cost < best[0]:
                    best = (cost, x, y, mk, big)
    if best is None:  # longer than the page: from its corner
        best = (0, int(x0), int(y0), mk, big)
    _, x, y, mask, big = best
    full = mask.shape
    mask = mask[:H_ - y, :W_ - x]
    box = (x, y, x + mask.shape[1], y + mask.shape[0])
    near = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(14)).crop(box), np.float32)
    if near.max() - near.min() < 60:  # one tone, unless the text runs from a dark part into a light one
        near[:] = near.mean()
    ink = np.where(near > 105, 0, 255).astype(np.float32)
    part, out = px[y:box[3], x:box[2]], im.convert("RGB")
    if sharp:
        out = enlarge(im)
        k = out.height / H_
        mask = np.asarray(big.resize((round(full[1] * k), round(full[0] * k)), Image.LANCZOS), np.float32) / 255
        x, y = round(x * k), round(y * k)
        mask = mask[:out.height - y, :out.width - x]
        part = np.asarray(out.crop((x, y, x + mask.shape[1], y + mask.shape[0])), np.float32)
        ink = np.asarray(Image.fromarray(ink).resize(mask.shape[::-1], Image.NEAREST))
    part = part + (ink[..., None] - part) * (mask * 0.42)[..., None]
    out.paste(Image.fromarray(np.clip(part, 0, 255).astype(np.uint8)), (x, y))
    return out


def _draw_question(q, i, n, lang, handle, look, size, header, cta):
    """One picture of question i (0-based) of n with its options, no answer. size = "story" 1080x1920,
    "facebook" 1080x1350 (4:5 feed post) or "square" 1080x1080. Long text: the question wraps to as many as 8
    balanced lines, long options to 2, and both shrink together until the whole block fits the page.
    header = the top parts to show (HEADER_PARTS keys); a part left out gives its room to the question block.
    lang "auto" = Arabic when the question has Arabic letters; cta = the bottom line (None = the default one)."""
    # ﷺ … the chosen font cannot draw: written out in words first, so they wrap and fit like the other words
    q = dict(q, q=core._spell_symbols(q["q"]), opts=[core._spell_symbols(o) for o in q["opts"]])
    if lang == "auto":
        lang = "ar" if core.is_rtl(q["q"]) else "en"
    cta = CTA.get(lang, CTA["en"]) if cta is None else str(cta).strip()
    H = SIZES.get(size, SIZES["story"])[1]
    tall = H >= 1600
    lk = LOOKS.get(look, LOOKS["light"])
    light = look != "dark" and not lk.get("dark")
    rtl = lang == "ar"
    if "page" in lk:  # the designs of quiz_full: the text fills the picture
        return quiz_full.draw(q, i, n, S(lang), lk, H, rtl, header, cta, handle)
    lk = dict(lk, rtl=rtl)
    X0, X1 = lk.get("x0", 60), W - lk.get("x0", 60)  # cards
    own = "pads" in lk  # the designs of quiz_looks: own spacing, text measured in the chosen font
    line, mid_k = (_fine, _tall(rtl) / 2) if own else (_line, 0.36)  # mid_k = middle of a line over its baseline
    L = S(lang)
    frame = lk.get("bg_fn", _background)(lk, light, H)

    # ---- header (each part optional): "Question i of n" chip + difficulty pill on one row, progress bars under it
    header = set(header or ())
    y_chip, ch, fs = (130, 84, 42) if tall else (54, 70, 36)
    pick = lambda v: v[0 if tall else 2 if H < 1200 else 1] if isinstance(v, tuple) else v  # (Story, 4:5, square)
    down = pick(lk.get("head_dy", 0)) if header else 0  # the header, clear of a page frame
    y_chip += down
    row = []
    if "count" in header:
        chip_t, cb = line(L["question"].format(i=i + 1, n=n), fs, lk["chip_ink"], "Bold")
        cw = chip_t.width + 70
        chip = _rrect(cw, ch, ch // 2, lk["chip"])
        chip.alpha_composite(chip_t, ((cw - chip_t.width) // 2, ch // 2 + int(fs * mid_k) - cb))
        row.append((chip, False))
    if "level" in header and q.get("level"):
        col = LEVEL_COLS[q["level"]]
        ls_ = fs  # the difficulty word: as big as the chip's text
        lt, lb = line(L["levels"][q["level"]], ls_, lk.get("pill_ink", lk["ink"]), "Bold")
        dot = 18
        lw = lt.width + dot + 70
        pill = _rrect(lw, ch, ch // 2, lk.get("pill", lk["card"]))
        dx = (lw - 28 - dot) if rtl else 28
        ImageDraw.Draw(pill).ellipse([dx, (ch - dot) // 2, dx + dot, (ch + dot) // 2], fill=col + (255,))
        pill.alpha_composite(lt, (26 if rtl else 28 + dot + 14, ch // 2 + int(ls_ * mid_k) - lb))
        row.append((pill, True))
    if rtl:
        row = row[::-1]  # drawn left to right: the chip (read first) on the right
    gap_r = 18
    x = (W - sum(im.width for im, _ in row) - gap_r * (len(row) - 1)) // 2
    for im, shadow in row:
        if shadow:
            _shadow(frame, x, y_chip, im.width, ch, ch // 2, lk["shadow"], 28 if light else 90, 12, 6)
        frame.alpha_composite(im, (x, y_chip))
        x += im.width + gap_r
    y_end = y_chip + ch if row else (y_chip - (40 if tall else 30))  # bottom of the header so far
    if "progress" in header:
        y_bars = y_end + (30 if tall else 20) if row else y_chip
        gap, dw = 14, 52
        if n * dw + (n - 1) * gap <= W - 2 * X0 - 160:  # one bar per question
            x = (W - (n * dw + (n - 1) * gap)) // 2
            for k in range(n):
                kk = (n - 1 - k) if rtl else k
                on = kk <= i
                bar = _rrect(dw, 10, 5, (lk.get("accent", TILES[i % 4]) if kk == i else lk["dot"]) if on else lk["dot_off"])
                frame.alpha_composite(bar, (x + k * (dw + gap), y_bars))
        else:  # too many questions for bars: one slim line, filled up to this question (from the right in Arabic)
            lw = 600
            x = (W - lw) // 2
            frame.alpha_composite(_rrect(lw, 10, 5, lk["dot_off"]), (x, y_bars))
            fw = max(10, round(lw * (i + 1) / n))
            frame.alpha_composite(_rrect(fw, 10, 5, lk.get("accent", TILES[i % 4])), (x + lw - fw if rtl else x, y_bars))
        y_end = y_bars + 10
    y_bars = y_end - 10  # the block below starts from here

    # ---- room for the question block: under the bars (+ half the number badge), above the footer
    square = H < 1200
    badge = 116 if tall else 96
    b_in = lk.get("badge_in")  # the number stands over the question, not on its card's edge
    TOP = y_bars + 10 + (90 if tall else 34) + (0 if b_in else badge // 2) + max(0, lk.get("top_pad", 0) - down)
    BOT = H - (250 if tall else 100 if square else 150) - lk.get("foot_lift", 0) - lk.get("below", 0)
    if own:  # the footer measured first: it ends `foot` px over the page's edge, the options end clear of it
        f_parts = [_ink(_fine(t, sz, c, "Bold")[0]) for t, sz, c in (
            (cta, 46 if tall else 38, lk["soft"]), (handle, 34 if tall else 30, lk.get("foot_ink", lk["ink"]))) if t]
        f_end = lk["foot"] + 56 if tall else int(lk["foot"] * 0.85) if square else lk["foot"]
        f_gap = 24 if tall else 16
        f_h = min(1, len(f_parts)) * 40 if square else sum(im.height for im in f_parts) + f_gap * (len(f_parts) - 1)
        BOT = H - f_end - f_h - (64 if tall else 30 if square else 42) - lk.get("below", 0)
        BOT = min(BOT, H - pick(lk.get("clear", 0)))
    avail = BOT - TOP

    pad_top, pad_bot = (100, 80) if tall else (76, 54) if not square else (68, 44)  # the number badge sits in the top padding
    gap_q, gap_o = (64, 30) if tall else (36, 18)
    q_top, o_top, o_min = (88, 70, 150) if tall else (76, 60, 116 if not square else 104)
    q_side = 60  # room beside the question's lines
    if own:  # the design's own spacing (4:5 values): more air on a Story, less on a square
        ks = 1.3 if tall else 0.8 if square else 1
        pad_top, pad_bot, gap_q, gap_o = (int(v * ks) for v in lk["pads"])
        b_gap = int(lk.get("badge_gap", 30) * ks)
        pad_top += badge + b_gap if b_in else 0
        q_side = lk.get("q_side", 60)
        k = max(0.94, min(1.3, 0.71 / _tall(rtl))) * lk.get("type", 1) * 1.16  # fonts with small letters: bigger type
        q_top, o_top = int(q_top * k), int(o_top * k)
    tile_max = 104 if tall else 84
    full_w = X1 - X0 - tile_max - 110  # text room in a full-width option card
    half_w = (X1 - X0 - gap_o) // 2 - tile_max - 90  # in a 2 x 2 grid card (square pictures)
    inset_o, tail = lk.get("opt_inset", 0), lk.get("tail", 0)  # options in from the edges / room under the last one
    full_w, half_w = full_w - 2 * inset_o - lk.get("opt_end", 0), half_w - inset_o - lk.get("opt_end", 0) // 2
    avail -= tail
    if lk.get("pointy"):  # bars with pointed ends: less room for the text
        full_w, half_w = full_w - 70, half_w - 70
    grid = square and len(q["opts"]) == 4 and all(text_width(o, 40, "Bold") <= half_w for o in q["opts"])
    # notes: 2 x 2 cards with the letter over the text (3 options: the last one full width); long options = rows
    note_w = (X1 - X0 - gap_o) // 2
    n_min = 34 if not square else 30
    notes = bool(lk.get("notes")) and all(_opt_lines(o, n_min, note_w - 72) for o in q["opts"])
    grid = grid and not notes
    lk["grid_on"] = grid
    n_let = 100 if tall else 68 if square else 76  # the letter, the room over it / under it / under the text
    n_pad = (40, 26, 38) if tall else (22, 10, 22) if square else (30, 18, 30)

    def options(o_size):
        if notes:
            sz = next((z for z in range(o_size, n_min, -2) if all(_opt_lines(o, z, note_w - 72) for o in q["opts"])),
                      n_min)
            ls = [_opt_lines(o, sz, note_w - 72) for o in q["opts"]]
            op = int(sz * (LEAD_AR if any(core.is_rtl(o) for o in q["opts"]) else LEAD_EN))
            op = max(_clear(x, sz, "Bold", op) for x in ls)
            h = n_pad[0] + n_let + n_pad[1] + op * max(len(x) for x in ls) + n_pad[2]
            rows_ = (len(ls) + 1) // 2
            return sz, ls, op, [h] * len(ls), h * rows_ + gap_o * (rows_ - 1)
        os_, ls = _fit_options(q["opts"], half_w if grid else full_w, o_size)
        op = int(os_ * (LEAD_AR if any(core.is_rtl(o) for o in q["opts"]) else LEAD_EN))
        if own:
            op = max(_clear(x, os_, "Bold", op) for x in ls)
        hs = [max(int(o_min * os_ / o_top), os_ + (64 if tall else 46) + op * (len(x) - 1)) for x in ls]
        hs = [max(hs)] * len(hs)  # every option card the same height
        if grid:  # two rows of two
            total = hs[0] * 2 + gap_o
        else:
            total = sum(hs) + gap_o * (len(hs) - 1)
        return os_, ls, op, hs, total

    # every option size from the biggest down: the question gets the height left; keep the pair where the
    # smaller of (question size, 1.25 x option size) is biggest — big type for both, the question a bit bigger
    def search(lead=None):
        best = None
        for o_size in range(o_top, 21, -2):
            os_, ls, op, hs, total = options(o_size)
            rest = avail - pad_top - pad_bot - gap_q - total
            if rest < 30:
                continue
            qs_, ql, qp = _fit_question(q["q"], X1 - X0 - 2 * q_side, q_top, rest, lead)
            est = qp * (len(ql) - 1) + qs_ * 1.35
            if est > rest:
                continue
            score = min(qs_, 1.25 * os_) + 0.01 * os_
            if qs_ < 1.1 * os_ and not core.is_rtl(q["q"]):  # English: the question clearly bigger than its options
                score -= 100
            if best is None or score > best[0]:
                best = (score, o_size, qs_, ql, qp)
        if best is None:  # nothing fits: smallest of both, the block is scaled down below
            best = (0, 22) + _fit_question(q["q"], X1 - X0 - 2 * q_side, 28, 10 ** 6, lead)
        return best

    best = search()
    for _ in range(3 if own else 0):  # lines too close in this font: a wider pitch, fitted again
        _, _, qs, qlines, pitch = best
        need = _clear(qlines, qs, "Black", pitch)
        if need <= pitch:
            break
        best = search((need + 1) / qs)
    _, o_size, qs, qlines, pitch = best
    os_, olines, opitch, opt_h, opt_total = options(o_size)
    grow = 0
    if lk.get("fill"):  # part of the free height goes into the option cards, not into empty page
        free = avail - (pad_top + pad_bot + gap_q + opt_total + pitch * (len(qlines) - 1) + int(qs * 1.1))
        rows_ = (len(opt_h) + 1) // 2 if notes or grid else len(opt_h)
        grow = max(0, min(int(free * lk["fill"]) // rows_, int(opt_h[0] * 0.3)))
        opt_h = [h + grow for h in opt_h]
        opt_total += grow * rows_

    qlay = Image.new("RGBA", (W, pitch * len(qlines) + 4 * qs), (0, 0, 0, 0))
    for k, txt in enumerate(qlines):
        li, base = line(txt, qs, lk["ink"])
        qlay.alpha_composite(li, ((W - li.width) // 2, 2 * qs + k * pitch - base))
    box = qlay.getchannel("A").getbbox()
    qlay = qlay.crop((0, box[1], W, box[3]))
    q_h = pad_top + qlay.height + pad_bot
    block = q_h + gap_q + opt_total + tail
    avail += tail

    # ---- the block (question card, badge, options) on its own layer: scaled down if it is still too tall
    m = 80  # room for the shadows and the badge
    lay = Image.new("RGBA", (W, block + 2 * m), (0, 0, 0, 0))
    y = m
    hook = lambda name, default: lk.get(name, default)  # a design may replace a drawing step
    if lk.get("sheet_fn"):  # one sheet under the question and its options (Golden Ticket)
        lk["sheet_fn"](lay, X0, y, X1 - X0, block, q_h + gap_q // 2, lk)
    hook("card_fn", _card)(lay, X0, y, X1 - X0, q_h, 56, lk, light, "q")
    by = y + pad_top - badge - b_gap if b_in else y - badge // 2
    hook("badge_fn", _badge)(lay, W // 2 - badge // 2, by, badge, i, lk)
    lay.alpha_composite(qlay, (0, y + pad_top))
    y += q_h + gap_q

    # ---- options: a column of full-width cards, or a 2 x 2 grid (square pictures with short options)
    X0, X1 = X0 + inset_o, X1 - inset_o
    cw_ = (X1 - X0 - gap_o) // 2 if grid else X1 - X0
    for k, (ls, h) in enumerate(zip(olines, opt_h)):
        if notes:
            wide = k % 2 == 0 and k == len(olines) - 1  # an odd last option: full width
            nw = X1 - X0 if wide else note_w
            nx = X0 if wide or (k % 2 == 1) == rtl else X0 + note_w + gap_o
            m_ = 60  # drawn on its own layer: a note leans a little
            one = Image.new("RGBA", (nw + 2 * m_, h + 2 * m_), (0, 0, 0, 0))
            hook("card_fn", _card)(one, m_, m_, nw, h, 44, lk, light, "opt", k)
            body = n_let + n_pad[1] + opitch * (len(ls) - 1) + int(os_ * 2 * mid_k)  # letter + text, centred
            ly = m_ + (h - body) // 2 - int(os_ * 0.06)
            hook("tile_fn", _tile)(one, m_ + (nw - n_let) // 2, ly, n_let, k, L["letters"][k], lk)
            for j, txt in enumerate(ls):
                li, base = line(txt, os_, lk.get("opt_ink", lk["ink"]), "Bold")
                bl = ly + n_let + n_pad[1] + int(os_ * 2 * mid_k) + j * opitch
                one.alpha_composite(li, (m_ + (nw - li.width) // 2, bl - base))
            one = one.rotate(lk["notes"][k] * (0.5 if wide else 1), Image.BICUBIC)
            lay.alpha_composite(one, (nx - m_, y + (k // 2) * (h + gap_o) - m_))
            continue
        if grid:  # reading order: first card on the right in Arabic
            col_k = (1 - k % 2) if rtl else k % 2
            cx0, cy0 = X0 + col_k * (cw_ + gap_o), y + (0 if k < 2 else opt_h[0] + gap_o)
        else:
            cx0, cy0 = X0, y
        hook("card_fn", _card)(lay, cx0, cy0, cw_, h, min(40, h // 3), lk, light, "opt", k)
        tile = min(tile_max, h - 36)
        inset = 24 + (int(h * 0.3) if lk.get("pointy") else 0)  # bars with pointed ends: the tile clears the point
        tx = (cx0 + cw_ - inset - tile) if rtl else (cx0 + inset)
        hook("tile_fn", _tile)(lay, tx, cy0 + (h - tile) // 2, tile, k, L["letters"][k], lk)
        n_l = len(ls)
        for j, txt in enumerate(ls):
            li, base = line(txt, os_, lk["opt_inks"][k] if "opt_inks" in lk else lk.get("opt_ink", lk["ink"]), "Bold")
            bl = cy0 + h // 2 + int((j - (n_l - 1) / 2) * opitch) + int(os_ * mid_k)  # baseline
            lx = (tx - 36 - li.width) if rtl else (tx + tile + 36)
            lay.alpha_composite(li, (lx, bl - base))
        if not grid:
            y += h + gap_o

    if block > avail:  # still too tall (a huge question): the whole block a little smaller, centred
        k = avail / block
        lay = lay.resize((int(W * k), int(lay.height * k)), Image.LANCZOS)
        frame.alpha_composite(lay, ((W - lay.width) // 2, int(TOP - m * k)))
    else:
        free = avail - block
        frame.alpha_composite(lay, (0, TOP + free // 2 + min(30, free // 2) - m))

    if lk.get("over_fn"):  # a frame / border drawn over the page (Islamic)
        lk["over_fn"](frame, lk, H)

    if own and not square:
        fy = H - f_end - f_h
        for im in f_parts:
            frame.alpha_composite(im, ((W - im.width) // 2, fy))
            fy += im.height + f_gap
        return frame.convert("RGB")
    # ---- footer: call to answer + handle (square: on one line); `foot_lift` keeps it clear of a page frame
    lift = f_end - 40 if own else lk.get("foot_lift", 0)
    if square:
        parts = [line(cta, 36, lk["soft"], "Bold")] if cta else []
        if handle:
            parts.append(line(handle, 30, lk.get("foot_ink", lk["ink"]), "Bold"))
        if rtl:
            parts = parts[::-1]  # drawn left to right: the Arabic call on the right, read first
        sep = 44
        x = (W - sum(im.width for im, _ in parts) - sep * (len(parts) - 1)) // 2
        for k, (im, base) in enumerate(parts):
            frame.alpha_composite(im, (x, H - 50 - lift - base))
            x += im.width
            if k < len(parts) - 1:
                ImageDraw.Draw(frame).ellipse([x + sep // 2 - 4, H - 66 - lift, x + sep // 2 + 4, H - 58 - lift],
                                              fill=lk["soft"] + (255,))
                x += sep
        return frame.convert("RGB")
    ct = _t(cta, 46 if tall else 38, lk["soft"], "Bold") if cta else None
    ht = _t(handle, 34 if tall else 30, lk.get("foot_ink", lk["ink"]), "Bold") if handle else None
    if ct and ht:
        fy = H - (200 if tall else 112) - lift
        frame.alpha_composite(ct, ((W - ct.width) // 2, fy))
        frame.alpha_composite(ht, ((W - ht.width) // 2, fy + ct.height + (24 if tall else 16)))
    elif ct or ht:
        one = ct or ht
        frame.alpha_composite(one, ((W - one.width) // 2, H - (150 if tall else 80) - lift - one.height // 2))
    return frame.convert("RGB")


# ---------------------------------------------------------------- more designs (each = a LOOKS entry + hooks)
import math as _m


def _outline(w, h, r, col, width, alpha=255):
    """A rounded-rectangle outline, drawn 3x and scaled down."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle([width * SS // 2, width * SS // 2, w * SS - 1 - width * SS // 2,
                                           h * SS - 1 - width * SS // 2], r * SS, outline=col + (alpha,),
                                          width=width * SS)
    return big.resize((w, h), Image.LANCZOS)


def _ring(d, col, width, fill=None):
    big = Image.new("RGBA", (d * SS, d * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse([width * SS // 2, width * SS // 2, d * SS - 1 - width * SS // 2,
                                 d * SS - 1 - width * SS // 2], fill=(fill + (255,)) if fill else None,
                                outline=col + (255,), width=width * SS)
    return big.resize((d, d), Image.LANCZOS)


def _gradient(H, top, bottom):
    g = Image.linear_gradient("L").resize((W, H))
    return Image.composite(Image.new("RGBA", (W, H), bottom + (255,)), Image.new("RGBA", (W, H), top + (255,)), g)


def _letter_in(lay, x, y, s, letter, col, k=0.56):
    let = _t(letter, int(s * k), col)
    lay.alpha_composite(let, (x + (s - let.width) // 2, y + (s - let.height) // 2))


# ---- Islamic: emerald and gold, star lattice, double gold frame
GOLD, GOLD_HI = (212, 175, 95), (240, 214, 150)


def _star8(d, col, alpha=255, width=0):
    """An eight-pointed star (two squares, one turned 45°)."""
    big = Image.new("RGBA", (d * SS, d * SS), (0, 0, 0, 0))
    dr = ImageDraw.Draw(big)
    c, r = d * SS / 2, d * SS / 2 * 0.98
    for a0 in (0, 45):
        pts = [(c + r * _m.cos(_m.radians(a0 + 45 + 90 * j)), c + r * _m.sin(_m.radians(a0 + 45 + 90 * j)))
               for j in range(4)]
        if width:
            dr.polygon(pts, outline=col + (alpha,), width=width * SS)
        else:
            dr.polygon(pts, fill=col + (alpha,))
    return big.resize((d, d), Image.LANCZOS)


def _isl_bg(lk, light, H):
    bg = _gradient(H, (10, 66, 54), (3, 30, 27))
    pat = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    st = _star8(64, GOLD, 26, width=2)
    for yy in range(-32, H, 96):
        for xx in range(-32 + (48 if (yy // 96) % 2 else 0), W, 96):
            pat.alpha_composite(st, (xx, yy))
    bg.alpha_composite(pat)
    glow = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))  # soft light in the middle
    ImageDraw.Draw(glow).ellipse([40, H // 16, W // 4 - 40, H // 4 - H // 16], fill=(40, 140, 110, 70))
    bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(30)).resize((W, H), Image.BICUBIC))
    return bg


def _isl_frame(frame, lk, H):
    for inset, width, alpha in ((22, 3, 230), (34, 1, 150)):
        frame.alpha_composite(_outline(W - 2 * inset, H - 2 * inset, 18, GOLD, width, alpha), (inset, inset))
    s = _star8(34, GOLD)
    for x, y in ((22, 22), (W - 22, 22), (22, H - 22), (W - 22, H - 22)):
        frame.alpha_composite(s, (x - 17, y - 17))


def _isl_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    _shadow(lay, x, y, w, h, r, (0, 0, 0), 120, 22, 12)
    lay.alpha_composite(_rrect(w, h, r, (8, 58, 48) if kind == "q" else (7, 50, 42)), (int(x), int(y)))
    lay.alpha_composite(_outline(w, h, r, GOLD, 3 if kind == "q" else 2), (int(x), int(y)))
    if kind == "q":
        lay.alpha_composite(_outline(w - 24, h - 24, max(4, r - 10), GOLD, 1, 110), (int(x) + 12, int(y) + 12))


def _isl_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_star8(s, GOLD), (x, y))
    _letter_in(lay, x, y, s, letter, (6, 44, 38), 0.46)


def _isl_badge(lay, x, y, d, i, lk):
    _shadow(lay, x, y, d, d, d // 2, (0, 0, 0), 140, 12, 6)
    lay.alpha_composite(_star8(d, GOLD), (x, y))
    _letter_in(lay, x, y, d, str(i + 1), (6, 44, 38), 0.42)


# ---- Game show: stage with light rays, gold-edged bars with pointed ends
GS_GOLD = (247, 200, 70)


def _gs_bg(lk, light, H):
    bg = _gradient(H, (34, 22, 96), (6, 6, 28))
    rays = Image.new("RGBA", (W // 2, H // 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(rays)
    cx, cy, R = W // 4, -40, H
    for k in range(0, 360, 12):
        a0, a1 = _m.radians(k), _m.radians(k + 6)
        d.polygon([(cx, cy), (cx + R * _m.cos(a0), cy + R * _m.sin(a0)), (cx + R * _m.cos(a1), cy + R * _m.sin(a1))],
                  fill=(120, 110, 255, 22))
    bg.alpha_composite(rays.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BICUBIC))
    spot = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    ImageDraw.Draw(spot).ellipse([30, -60, W // 4 - 30, H // 8], fill=(150, 120, 255, 90))
    bg.alpha_composite(spot.filter(ImageFilter.GaussianBlur(28)).resize((W, H), Image.BICUBIC))
    return bg


def _hex_bar(w, h, fill, edge, width):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    p = h * SS * 0.42
    m = width * SS
    pts = [(p, m), (w * SS - p, m), (w * SS - m, h * SS / 2), (w * SS - p, h * SS - m), (p, h * SS - m),
           (m, h * SS / 2)]
    d.polygon(pts, fill=fill + (255,))
    d.line(pts + [pts[0]], fill=edge + (255,), width=width * SS, joint="curve")
    return big.resize((w, h), Image.LANCZOS)


def _gs_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    glow = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([40, 40, w + 40, h + 40], 24, fill=GS_GOLD + (60 if kind == "q" else 30,))
    lay.alpha_composite(glow.filter(ImageFilter.GaussianBlur(16)), (int(x) - 40, int(y) - 40))
    if kind == "q":
        lay.alpha_composite(_rrect(w, h, 26, (16, 20, 72)), (int(x), int(y)))
        lay.alpha_composite(_outline(w, h, 26, GS_GOLD, 4), (int(x), int(y)))
    else:
        lay.alpha_composite(_hex_bar(w, h, (14, 18, 64), GS_GOLD, 3), (int(x), int(y)))


def _gs_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_ring(s, GS_GOLD, max(3, s // 20), (24, 26, 86)), (x, y))
    _letter_in(lay, x, y, s, letter, GS_GOLD, 0.5)


def _gs_badge(lay, x, y, d, i, lk):
    _shadow(lay, x, y, d, d, d // 2, GS_GOLD, 120, 16, 0)
    coin = _circle(d, (196, 140, 30))
    coin.alpha_composite(_circle(d - 12, GS_GOLD), (6, 6))
    coin.alpha_composite(_ring(d - 26, (196, 140, 30), 2), (13, 13))
    lay.alpha_composite(coin, (x, y))
    _letter_in(lay, x, y, d, str(i + 1), (40, 26, 6), 0.46)


# ---- Editorial: white page, hairlines, one accent colour
ED_ACCENT, ED_INK = (29, 78, 216), (18, 20, 30)


def _ed_bg(lk, light, H):
    bg = Image.new("RGBA", (W, H), (252, 251, 248, 255))
    ImageDraw.Draw(bg).rectangle([0, 0, W, 12], fill=ED_ACCENT + (255,))
    return bg


def _ed_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "q":  # no box: a short accent rule under the question
        lay.alpha_composite(_rrect(140, 8, 4, ED_ACCENT), (int(x + w / 2 - 70), int(y + h - 12)))
    else:
        lay.alpha_composite(_rrect(w, h, 14, (255, 255, 255)), (int(x), int(y)))
        lay.alpha_composite(_outline(w, h, 14, (214, 216, 224), 2), (int(x), int(y)))


def _ed_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_ring(s, ED_ACCENT, max(3, s // 26)), (x, y))
    _letter_in(lay, x, y, s, letter, ED_ACCENT, 0.48)


def _ed_badge(lay, x, y, d, i, lk):
    lay.alpha_composite(_circle(d, ED_ACCENT), (x, y))
    _letter_in(lay, x, y, d, str(i + 1), (255, 255, 255), 0.46)


# ---- Corporate navy: solid navy page, white cards, gold tiles
CN_NAVY, CN_GOLD = (14, 30, 68), (238, 182, 52)


def _cn_bg(lk, light, H):
    bg = _gradient(H, (20, 40, 88), (10, 22, 52))
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lines)
    for k in range(-H, W, 46):
        d.line([(k, H), (k + H, 0)], fill=(255, 255, 255, 9), width=2)
    bg.alpha_composite(lines)
    return bg


def _cn_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    _shadow(lay, x, y, w, h, r, (0, 0, 0), 110, 26, 14)
    lay.alpha_composite(_rrect(w, h, min(r, 28), (255, 255, 255)), (int(x), int(y)))
    if kind == "q":
        lay.alpha_composite(_rrect(w, 10, 5, CN_GOLD), (int(x), int(y + h - 10)))


def _cn_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_rrect(s, s, int(s * 0.22), CN_NAVY), (x, y))
    _letter_in(lay, x, y, s, letter, CN_GOLD, 0.54)


def _cn_badge(lay, x, y, d, i, lk):
    _shadow(lay, x, y, d, d, d // 2, (0, 0, 0), 120, 12, 6)
    lay.alpha_composite(_circle(d, CN_GOLD), (x, y))
    _letter_in(lay, x, y, d, str(i + 1), CN_NAVY, 0.46)


# ---- Bold Band: magazine look — the question on a full-width colour band, white answer rows
BAND, BAND_DEEP, BAND_INK = (232, 69, 60), (188, 44, 38), (20, 22, 32)


def _band_bg(lk, light, H):
    bg = Image.new("RGBA", (W, H), (247, 246, 243, 255))
    d = ImageDraw.Draw(bg)
    d.rectangle([0, 0, W, 10], fill=BAND + (255,))
    return bg


def _band_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "q":  # bleeds to both edges of the page
        band = _gradient(int(h), BAND, BAND_DEEP).resize((W, int(h)))
        lay.alpha_composite(band, (0, int(y)))
        ImageDraw.Draw(lay).rectangle([0, int(y + h) - 8, W, int(y + h)], fill=BAND_INK + (255,))
    else:
        _shadow(lay, x, y, w, h, 8, (30, 30, 40), 34, 10, 6)
        lay.alpha_composite(_rrect(w, h, 8, (255, 255, 255)), (int(x), int(y)))


def _band_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_rrect(s, s, 6, BAND_INK), (x, y))
    _letter_in(lay, x, y, s, letter, (255, 255, 255), 0.54)


def _band_badge(lay, x, y, d, i, lk):
    lay.alpha_composite(_rrect(d, d, 8, BAND_INK), (x, y))
    _letter_in(lay, x, y, d, str(i + 1), (255, 255, 255), 0.5)


# ---- Mesh: soft multicolour mesh gradient (product-site look), crisp white cards
MESH_INK, MESH_ACC = (22, 24, 48), (99, 76, 255)


def _mesh_bg(lk, light, H):
    small = Image.new("RGBA", (W // 6, H // 6), (246, 240, 255, 255))
    d = ImageDraw.Draw(small)
    w, h = W // 6, H // 6
    for (cx, cy, r, col) in ((0.15, 0.08, 0.75, (255, 190, 160)), (0.95, 0.15, 0.7, (168, 150, 255)),
                             (0.05, 0.75, 0.7, (150, 210, 255)), (0.9, 0.9, 0.75, (255, 170, 210))):
        d.ellipse([w * cx - w * r / 2, h * cy - w * r / 2, w * cx + w * r / 2, h * cy + w * r / 2], fill=col + (255,))
    return small.filter(ImageFilter.GaussianBlur(22)).resize((W, H), Image.BICUBIC)


def _mesh_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    _shadow(lay, x, y, w, h, r, (60, 40, 120), 50 if kind == "q" else 34, 30, 16)
    lay.alpha_composite(_rrect(w, h, r, (255, 255, 255)), (int(x), int(y)))


def _mesh_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_circle(s, MESH_INK), (x, y))
    _letter_in(lay, x, y, s, letter, (255, 255, 255), 0.5)


def _mesh_badge(lay, x, y, d, i, lk):
    _shadow(lay, x, y, d, d, d // 2, MESH_ACC, 110, 14, 8)
    lay.alpha_composite(_circle(d, (255, 255, 255)), (x, y))
    lay.alpha_composite(_circle(d - 14, MESH_ACC), (x + 7, y + 7))
    _letter_in(lay, x, y, d, str(i + 1), (255, 255, 255), 0.46)


# ---- Quiz app: coloured 3D buttons (pressed-key depth), like the big quiz apps
APP_BG, APP_INK = (245, 246, 250), (24, 26, 44)
APP_COLS = [(229, 72, 77), (36, 120, 240), (245, 166, 35), (39, 174, 96)]


def _shade(c, k=0.72):
    return tuple(int(v * k) for v in c)


def _app_bg(lk, light, H):
    bg = Image.new("RGBA", (W, H), APP_BG + (255,))
    d = ImageDraw.Draw(bg)
    for yy in range(28, H, 56):
        for xx in range(28, W, 56):
            d.ellipse([xx - 2, yy - 2, xx + 2, yy + 2], fill=(200, 204, 218, 255))
    return bg


def _app_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    depth = 12 if kind == "q" else 10
    face, edge = ((255, 255, 255), (214, 218, 230)) if kind == "q" else (APP_COLS[k], _shade(APP_COLS[k]))
    lay.alpha_composite(_rrect(w, h, min(r, 30), edge), (int(x), int(y) + depth))
    lay.alpha_composite(_rrect(w, h, min(r, 30), face), (int(x), int(y)))


def _app_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_circle(s, (255, 255, 255)), (x, y))
    _letter_in(lay, x, y, s, letter, _shade(APP_COLS[k], 0.85), 0.5)


def _app_badge(lay, x, y, d, i, lk):
    lay.alpha_composite(_circle(d, (88, 70, 230)), (x, y + 8))
    lay.alpha_composite(_circle(d, (124, 104, 255)), (x, y))
    _letter_in(lay, x, y, d, str(i + 1), (255, 255, 255), 0.46)


# ---- Luxury: warm sand paper, deep green ink, fine gold rules
SAND, LUX_INK, LUX_GOLD = (241, 234, 221), (22, 52, 44), (176, 141, 70)


def _lux_bg(lk, light, H):
    bg = Image.new("RGBA", (W, H), SAND + (255,))
    small = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    ImageDraw.Draw(small).ellipse([-40, -40, W // 4 + 40, H // 4 + 40], outline=(120, 90, 40, 40), width=30)
    bg.alpha_composite(small.filter(ImageFilter.GaussianBlur(20)).resize((W, H), Image.BICUBIC))  # soft vignette
    ImageDraw.Draw(bg).rectangle([24, 24, W - 24, H - 24], outline=LUX_GOLD + (200,), width=2)
    return bg


def _lux_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "q":
        lay.alpha_composite(_rrect(w, h, 4, (250, 246, 238)), (int(x), int(y)))
        lay.alpha_composite(_outline(w, h, 4, LUX_GOLD, 2), (int(x), int(y)))
        lay.alpha_composite(_outline(w - 20, h - 20, 2, LUX_GOLD, 1, 150), (int(x) + 10, int(y) + 10))
    else:
        lay.alpha_composite(_rrect(w, h, 4, (250, 246, 238)), (int(x), int(y)))
        lay.alpha_composite(_outline(w, h, 4, (205, 190, 160), 2), (int(x), int(y)))


def _lux_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_circle(s, LUX_INK), (x, y))
    lay.alpha_composite(_ring(s - 10, LUX_GOLD, 2), (x + 5, y + 5))
    _letter_in(lay, x, y, s, letter, (240, 222, 180), 0.46)


def _lux_badge(lay, x, y, d, i, lk):
    lay.alpha_composite(_circle(d, LUX_INK), (x, y))
    lay.alpha_composite(_ring(d - 12, LUX_GOLD, 2), (x + 6, y + 6))
    _letter_in(lay, x, y, d, str(i + 1), (240, 222, 180), 0.42)


LOOKS.update({
    "islamic": dict(bg=(5, 40, 34), ink=(250, 240, 212), soft=(206, 196, 150), shadow=(0, 0, 0), card=(8, 58, 48),
                    chip=GOLD, chip_ink=(6, 44, 38), pill=(8, 58, 48), pill_ink=(250, 240, 212), dot=GOLD,
                    dot_off=(30, 84, 70), accent=GOLD_HI, bg_fn=_isl_bg, over_fn=_isl_frame, card_fn=_isl_card,
                    tile_fn=_isl_tile, badge_fn=_isl_badge, dark=True, foot_lift=26),
    "gameshow": dict(bg=(12, 10, 40), ink=(255, 255, 255), soft=(190, 186, 230), shadow=(0, 0, 0), card=(16, 20, 72),
                     chip=GS_GOLD, chip_ink=(30, 20, 6), pill=(20, 24, 80), pill_ink=(255, 255, 255), dot=GS_GOLD,
                     dot_off=(56, 54, 120), accent=GS_GOLD, bg_fn=_gs_bg, card_fn=_gs_card, tile_fn=_gs_tile,
                     badge_fn=_gs_badge, dark=True, pointy=True),
    "editorial": dict(bg=(252, 251, 248), ink=ED_INK, soft=(120, 124, 138), shadow=(30, 30, 40), card=(255, 255, 255),
                      chip=ED_INK, chip_ink=(255, 255, 255), pill=(240, 242, 248), dot=ED_INK, dot_off=(222, 224, 230),
                      accent=ED_ACCENT, bg_fn=_ed_bg, card_fn=_ed_card, tile_fn=_ed_tile, badge_fn=_ed_badge),
    "navy": dict(bg=(14, 30, 68), ink=CN_NAVY, foot_ink=(255, 255, 255), soft=(176, 190, 220), shadow=(0, 0, 0),
                 card=(255, 255, 255), chip=CN_GOLD, chip_ink=CN_NAVY, pill=(255, 255, 255), pill_ink=CN_NAVY,
                 dot=CN_GOLD, dot_off=(52, 72, 120), accent=CN_GOLD, bg_fn=_cn_bg, card_fn=_cn_card, tile_fn=_cn_tile,
                 badge_fn=_cn_badge, dark=True),
    "band": dict(bg=(247, 246, 243), ink=(255, 255, 255), opt_ink=BAND_INK, foot_ink=BAND_INK, soft=(110, 112, 124),
                 shadow=(30, 30, 40), card=(255, 255, 255), chip=BAND_INK, chip_ink=(255, 255, 255), pill=(255, 255, 255),
                 pill_ink=BAND_INK, dot=BAND_INK, dot_off=(220, 220, 226), accent=BAND, bg_fn=_band_bg,
                 card_fn=_band_card, tile_fn=_band_tile, badge_fn=_band_badge),
    "mesh": dict(bg=(246, 240, 255), ink=MESH_INK, soft=(90, 84, 120), shadow=(60, 40, 120), card=(255, 255, 255),
                 chip=MESH_INK, chip_ink=(255, 255, 255), pill=(255, 255, 255), dot=MESH_INK,
                 dot_off=(255, 255, 255), accent=MESH_ACC, bg_fn=_mesh_bg, card_fn=_mesh_card, tile_fn=_mesh_tile,
                 badge_fn=_mesh_badge),
    "app": dict(bg=APP_BG, ink=APP_INK, opt_ink=(255, 255, 255), foot_ink=APP_INK, soft=(120, 124, 142),
                shadow=(30, 30, 50), card=(255, 255, 255), chip=(124, 104, 255), chip_ink=(255, 255, 255),
                pill=(255, 255, 255), dot=(124, 104, 255), dot_off=(214, 218, 230), accent=(124, 104, 255),
                bg_fn=_app_bg, card_fn=_app_card, tile_fn=_app_tile, badge_fn=_app_badge, below=12),
    "luxury": dict(bg=SAND, ink=LUX_INK, soft=(130, 112, 80), shadow=(80, 60, 30), card=(250, 246, 238),
                   chip=LUX_INK, chip_ink=(240, 222, 180), pill=(250, 246, 238), pill_ink=LUX_INK, dot=LUX_INK,
                   dot_off=(214, 202, 178), accent=LUX_GOLD, bg_fn=_lux_bg, card_fn=_lux_card, tile_fn=_lux_tile,
                   badge_fn=_lux_badge, foot_lift=26),
})


from . import quiz_looks  # noqa: E402  more designs (built with the helpers above)
LOOKS.update(quiz_looks.LOOKS)
from . import quiz_full  # noqa: E402  designs whose text fills the picture
LOOKS.update(quiz_full.LOOKS)


# ---------------------------------------------------------------- questions in, pictures out
EXAMPLE = ("كم عدد عظام جسم الإنسان البالغ؟\n186\n206\n226\n306\n! easy\n\n"
           "ما أكبر كوكب في المجموعة الشمسية؟\nزحل\nنبتون\nالمشتري\n! medium\n\n"
           "في أي مدينة تأسست جامعة القرويين؟\nالقيروان\nبغداد\nالقاهرة\nفاس\n! medium\n\n"
           "ما الفلز السائل في درجة حرارة الغرفة؟\nالزئبق\nالرصاص\nالصوديوم\n! hard\n\n"
           "كم يستغرق ضوء الشمس ليصل إلى الأرض؟\nنحو 30 ثانية\nنحو 8 دقائق\nنحو ساعة\nنحو يوم كامل\n! easy")


def parse_text(text):
    """Questions typed in the tab: blocks split by an empty line — question line, then 2-4 option lines, optional
    '! easy|medium|hard' (or سهل / متوسط / صعب). A '*' (correct mark) is allowed and ignored: no answer is shown; a
    '>' explanation line is kept for the zoom text only. Returns (items, problems)."""
    items, problems = [], []
    blocks = [b for b in str(text or "").replace("\r", "").split("\n\n") if b.strip()]
    for n, block in enumerate(blocks, 1):
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        level = None
        for l in lines:
            if l.startswith("!"):
                try:
                    level = level_key(l[1:])
                except ValueError as e:
                    problems.append(f"Question {n}: {e} — shown without a difficulty")
        expl = " ".join(l.lstrip(">» ").strip() for l in lines if l.startswith((">", "»")))
        lines = [l for l in lines if not l.startswith((">", "»", "!"))]
        opts = [o.strip("*").strip() for o in lines[1:]]
        opts = [o for o in opts if o]
        if not lines or len(opts) < 2:
            problems.append(f"Question {n}: write the question, then 2-4 options on separate lines — skipped")
            continue
        if len(opts) > 4:
            problems.append(f"Question {n}: only the first 4 options are used")
        items.append(dict(q=lines[0], opts=opts[:4], level=level, expl=expl))
    return items, problems


def make_images(items, out_dir, progress=None, looks=("light",), **opts):
    """One PNG per question (q01.png …, numbered across all the questions; sharp=True: JPG, what Facebook makes of every
    picture), drawn by draw_question(**opts); the designs in `looks` take turns, so each gets the same number of
    pictures. Returns the file paths in order."""
    os.makedirs(out_dir, exist_ok=True)
    n = len(items)
    digits = max(2, len(str(n)))
    paths = []
    ext, how = ("jpg", dict(quality=95, subsampling=0)) if opts.get("sharp") else ("png", {})
    for i, q in enumerate(items):
        core.check_stop()
        path = os.path.join(out_dir, f"q{i + 1:0{digits}d}.{ext}")
        draw_question(q, i, n, look=looks[i % len(looks)], **opts).save(path, **how)
        paths.append(path)
        if progress:
            progress((i + 1) / n)
    return paths
