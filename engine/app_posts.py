"""📱 App designs for 🖼️ Image posts (word_posts.STYLES "app_…"): the words the way the well-known learning apps
show a word list: one clean sans, big words with a quiet meaning under them, one accent colour, white cards or
grouped rows, small familiar controls (speaker, star, progress bar). Original drawings of common patterns, nobody's
logo or mascot.

A design = a function (page, pal, handle, n, of) -> RGBA page, like the others in word_posts (registered in its _DRAW).
Everything stands on baselines (`Tx`: a text image + where its baseline is), sizes are found by `Fit`: ONE size for all
the English, one for all the Arabic, one for all the meanings of a page. Texts go through `_say` (🎬 videos: a text
can be left out or drawn in one flat colour, post(hide= / ink=)). Colours = `_look`: the design's own, a full-page set
(word_posts.PAGE_SETS) or a two- / three-tone set."""
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import core
from . import word_posts as wp
from .core import is_rtl
from .list_designs import (INTER, JAKARTA, LITERATA, NOTO_AR, NUNITO, POPPINS_B, VAZIR, _circle_mask, _colored, _font,
                           _mix, _round_mask, _vis_w)

S = wp.S
WHITE = (255, 255, 255)
ALMARAI = _font("Almarai", "Almarai-Bold.ttf")


# ---------------------------------------------------------------- text on baselines
class Tx:
    """One line of text: w = its visible width, up = its ink above the baseline, im = its picture (30 px margins, cropped
    to the ink), drawn only when it is asked for: finding the sizes that fit only measures."""

    def __init__(self, font, txt, size, col, weight="Bold", ipa=False):
        self.args = font, str(txt), size, col, weight, ipa
        if ipa:
            font, weight = wp.IPA_FONT if os.path.isfile(wp.IPA_FONT) else POPPINS_B, "Bold"
        elif wp._FONT:
            font = wp._FONT.get("ar" if is_rtl(str(txt)) else "en", font)
        self.w, self.up = _measure(font, str(txt), max(12, int(size)), weight)
        self._im = None

    @property
    def im(self):
        if self._im is None:
            font, txt, size, col, weight, ipa = self.args
            self._im = wp._ipa(txt, size, col) if ipa else wp._t(font, txt, size, col, weight)
        return self._im

    @im.setter
    def im(self, im):
        self._im = im

    def put(self, fr, x, base, anchor="l"):
        left = x if anchor == "l" else x - self.w / 2 if anchor == "c" else x - self.w
        fr.alpha_composite(self.im, (int(round(left - 30)), int(round(base - self.up - 30))))


_sizes = {}


def _measure(font, txt, size, weight):
    """(width of the ink, ink above the baseline) of a text as core.text_img draws it."""
    key = (font, txt, size, weight)
    if key not in _sizes:
        if len(_sizes) > 20000:
            _sizes.clear()
        old = core._state["font"]
        core._state["font"] = font
        try:
            sub = core._basic_font(txt)
            if sub:
                core._state["font"] = font = sub
            fixed, runs = core._fit_text(txt)
            box = core._measure.textbbox
            if runs:  # in two fonts
                up = max([-box((0, 0), t, font=f, anchor="ls", **kw)[1]
                          for t, kw, f, _ in core._run_parts(runs, size, weight) if t] or [0])
                _sizes[key] = _vis_w(core.text_img(txt, size, (0, 0, 0), weight, shadow=False)), up
            else:
                t2, kw = core._prep(fixed)
                f = core.get_font(size, weight, font)
                l, _, r, _ = box((0, 0), t2, font=f, **kw)
                _sizes[key] = max(1, r - l), -box((0, 0), t2, font=f, anchor="ls", **kw)[1]
        finally:
            core._state["font"] = old
    return _sizes[key]


def _say(w, part, tx, ink=None):
    """The text as it is drawn now (🎬 videos: hidden / in a flat colour)."""
    tx.im = wp._unsaid(w, part, tx.im, ink)
    return tx


def _caps(font, size, weight="Bold"):
    """The height of the capitals."""
    return Tx(font, "H", size, (0, 0, 0), weight).up


def _one(font, ar_font, txt, size, col, max_w, weight, ar_weight="Bold"):
    """One line no wider than max_w (an Arabic text in the Arabic font)."""
    if is_rtl(txt):
        font, weight = ar_font, ar_weight
    t = Tx(font, txt, size, col, weight)
    while t.w > max_w and size > 22:
        size *= max(0.7, max_w / t.w) * 0.99
        t = Tx(font, txt, size, col, weight)
    return t


def _head(page, fr, x0, x1, y, font, ar_font, size, ink, sub_col, weight="ExtraBold"):
    """The page's title (left) and subtitle (right) on one baseline from y down, the subtitle under the title when they
    do not fit beside each other. Returns the y under them."""
    title, sub = page["title"], page["sub"]
    if not title and not sub:
        return y - 24
    w = x1 - x0
    st = _one(font, ar_font, sub, size * 0.5, sub_col, w, "SemiBold", "SemiBold") if sub else None
    if not title:
        st.put(fr, x0, y + st.up)
        return y + st.up + 8
    t = _one(font, ar_font, title, size, ink, w, weight)
    if st and st.w + 36 + t.w > w:
        t2 = _one(font, ar_font, title, size, ink, w - st.w - 36, weight) if w - st.w - 36 > 0.5 * w else None
        if t2 and t2.w > 0.84 * t.w:
            t = t2
    base = y + _caps(font, size, weight)
    beside = st and st.w + 36 + t.w <= w + 1
    if is_rtl(title):
        t.put(fr, x1, base, "r")
    else:
        t.put(fr, x0, base)
    if st and beside:
        st.put(fr, x0 if is_rtl(title) else x1, base, "l" if is_rtl(title) else "r")
    elif st:
        base += size * 0.24 + st.up
        st.put(fr, x0 if not is_rtl(title) else x1, base, "l" if not is_rtl(title) else "r")
    return base + size * 0.14


def _lines(font, txt, size, col, width, weight="Medium", most=3):
    """The English meaning in as few lines as fit `width`, evened out (None = it needs more than `most`)."""
    greedy, lines = wp._wrap(txt.split(), lambda s, f: Tx(font, s, size, col, weight).w <= width * f)
    if len(lines) > most or any(Tx(font, s, size, col, weight).w > width for s in lines):
        return None
    for f in (0.94, 0.88, 0.82, 0.76, 0.7):
        g = greedy(f)
        if len(lines) < 2 or len(g) != len(lines):
            break
        lines = g
    return lines


def _ar_parts(w, font, size, col, width, weight="Bold", two=True):
    """The Arabic in `width`: one line (several meanings with "،" between them), else one meaning per line, else two even
    lines. None = it does not fit."""
    alts = w.get("alts") or [w["ar"]]
    one = "، ".join(alts)
    if Tx(font, one, size, col, weight).w <= width:
        return [one]
    if not two:
        return None
    if len(alts) == 2 and all(Tx(font, a, size, col, weight).w <= width for a in alts):
        return alts
    toks = one.split()
    best = None
    for i in range(1, len(toks)):
        pair = [" ".join(toks[:i]), " ".join(toks[i:])]
        need = max(Tx(font, p, size, col, weight).w for p in pair)
        if need <= width and (best is None or need < best[0]):
            best = (need, pair)
    return best and best[1]


# ---------------------------------------------------------------- one size for the whole page
class Row:
    """A word measured at a size k: the English block (word, IPA beside or under it, meaning) and the Arabic block. F =
    the design's fonts, colours and sizes at k = 1. ok = it fits `left` (English) and `right` (Arabic)."""

    def __init__(self, w, F, k, left, right):
        self.w, self.ok = w, False
        E, A, P = F["en"] * k, F["ar"] * k, max(F["ipa"] * k, 22)
        D = min(max(F["def"] * k, 27), E * 0.68)
        lines = _lines(F["f_en"], w["en"], E, F["c_en"], left, F["w_en"], 2)  # an idiom may take two
        self.ipa = Tx(None, w["ipa"], P, F["c_sub"], ipa=True) if w.get("ipa") else None
        if lines is None or (self.ipa and self.ipa.w > left):
            return
        self.ens = [Tx(F["f_en"], s, E, F["c_en"], F["w_en"]) for s in lines]
        self.en_w, self.ipa_gap, self.en_pitch = max(t.w for t in self.ens), E * 0.28, E * 1.12
        self.side = bool(self.ipa) and len(self.ens) == 1 and self.en_w + self.ipa_gap + self.ipa.w <= left
        w_def = F.get("w_def", "Medium")
        txt = _lines(F["f_def"], w["def"], D, F["c_sub"], left, w_def, 2 if k > 0.62 else 3) if w.get("def") else []
        ar = _ar_parts(w, F["f_ar"], A, F["c_ar"], right, F["w_ar"])
        if txt is None or ar is None:
            return
        self.ok = True
        self.defs = [Tx(F["f_def"], s, D, F["c_sub"], w_def) for s in txt]
        self.ars = [Tx(F["f_ar"], s, A, F["c_ar"], F["w_ar"]) for s in ar]
        self.cap, self.cap2 = _caps(F["f_en"], E, F["w_en"]), _caps(F["f_def"], D, w_def)
        self.gap, self.pitch = E * 0.17 + D * 0.31, D * 1.22
        self.ar_up, self.ar_pitch = Tx(F["f_ar"], "لا", A, F["c_ar"], F["w_ar"]).up, A * 1.32
        subs = len(self.defs) + (1 if self.ipa and not self.side else 0)
        # heights from the top of the capitals to the last baseline
        self.h_en = self.cap + self.en_pitch * (len(self.ens) - 1)
        self.h_en += self.gap + self.cap2 + self.pitch * (subs - 1) if subs else 0
        self.h_ar = self.ar_up + self.ar_pitch * (len(self.ars) - 1)
        self.tail = A * 0.2  # the Arabic letters under its last baseline (counted when it stands at the bottom)

    def say(self):
        """🎬 Videos: texts left out or in a flat colour."""
        for part, ts in (("def", self.defs), ("en", self.ens), ("ar", self.ars)):
            for t in ts:
                _say(self.w, part, t)
        if self.ipa:
            _say(self.w, "en", self.ipa, "ipa")
        return self

    def put_en(self, fr, x, cy, anchor="l"):
        """The English block with its middle at cy."""
        base = cy - self.h_en / 2 + self.cap
        if self.side:
            x0 = x - (self.en_w + self.ipa_gap + self.ipa.w) / 2 if anchor == "c" else x
            self.ens[0].put(fr, x0, base)
            self.ipa.put(fr, x0 + self.en_w + self.ipa_gap, base)
        else:
            for i, t in enumerate(self.ens):
                t.put(fr, x, base + i * self.en_pitch, anchor)
            base += (len(self.ens) - 1) * self.en_pitch
        base += self.gap + self.cap2
        if self.ipa and not self.side:
            self.ipa.put(fr, x, base, anchor)
            base += self.pitch
        for t in self.defs:
            t.put(fr, x, base, anchor)
            base += self.pitch

    def put_ar(self, fr, x, cy, anchor="r"):
        base = cy - self.h_ar / 2 + self.ar_up
        for t in self.ars:
            t.put(fr, x, base, anchor)
            base += self.ar_pitch


class Fit:
    """The biggest rows that fit: rows, k (their size), left (the width of the English side), two = the Arabic under the
    English (`air` px between them) instead of beside it, h = the height of the tallest row. Rows are equally high; when
    one long idiom would make the whole page small, they are as high as their own text (flex)."""

    def __init__(self, words, F, width, height, gap=44, split=(0.5, 0.56, 0.62, 0.45), k_max=1.5, layout=None, air=34,
                 ar_width=None, colours=None, flex=True):
        memo = wp._OPT.get("memo")
        key = ("app", tuple(w["en"] for w in words), width, height, gap, k_max)
        layout = layout or ("two" if wp._OPT.get("layout") == "stack" else "auto")
        found = memo.get(key) if memo is not None else None
        self.height, self.air_k, n = height, air, len(words)

        def rows(k, left, two):
            right = ar_width or width if two else width - gap - left
            return [Row(w, dict(F, c_ar=colours[j % len(colours)]) if colours else F, k, left, right)
                    for j, w in enumerate(words)]

        def best(two, free, k0):
            k = k0
            while k > 0.3:
                for part in (1,) if two else split:
                    left = width if two else (width - gap) * part
                    rs = rows(k, left, two)
                    if all(r.ok for r in rs):
                        hs = [self._high(r, k, two) for r in rs]
                        if sum(max(h, 0.6 * height) for h in hs) <= n * height if free else max(hs) <= height:
                            return k, left, two, free
                k *= 0.97
            return 0.3, width if two else (width - gap) * split[0], two, free

        if not found:
            k0 = wp._taller(k_max * {1: 1.5, 2: 1.15}.get(n, 1))
            found = best(layout == "two", False, k0)
            if layout == "auto" and n <= 3:
                other = best(True, False, k0)
                found = other if other[0] > 1.15 * found[0] else found
            if flex and n > 1 and found[0] < 0.8:
                other = best(found[2], True, k0)
                found = other if other[0] > 1.06 * found[0] else found
            if memo is not None:
                memo[key] = found
        self.k, self.left, self.two, self.flex = found
        self.air = air * self.k
        self.rows = rows(self.k, self.left, self.two)
        for r in self.rows:
            if not r.ok:  # too long even at the smallest size: let it run a little wide rather than fail
                r.__init__(r.w, F, self.k, 4 * S, 4 * S)
            r.say()
        self.h = max(self.high(r) for r in self.rows)

    def _high(self, r, k, two):
        return r.h_en + self.air_k * k + r.h_ar + r.tail if two else max(r.h_en, r.h_ar)

    def place(self, top, bot, rh, gap=0, spare=130):
        """[(y, height)] of the rows between top and bot: rh = the height of a row, at most its text + `spare`."""
        n = len(self.rows)
        if self.flex:
            pad = min(rh - self.height, spare)
            hs = [max(self.high(r), 0.6 * self.height) for r in self.rows]
            pad += max(0, min(spare - pad, (bot - top - gap * (n - 1) - sum(hs)) / n - pad))
            hs = [h + pad for h in hs]
        else:
            hs = [min(rh, self.h + _tall(spare))] * n
        y = top + (bot - top - sum(hs) - gap * (n - 1)) / 2
        out = []
        for h in hs:
            out.append((y, h))
            y += h + gap
        return out

    def high(self, r):
        return self._high(r, self.k, self.two)

    def put(self, fr, r, x0, x1, cy):
        """A row between x0 and x1: the English from the left, the Arabic at the right edge or under it."""
        if self.two:
            self.put_two(fr, r, x0, cy - self.high(r) / 2)
        else:
            r.put_en(fr, x0, cy)
            r.put_ar(fr, x1, cy)

    def put_two(self, fr, r, x, top, anchor="l"):
        """The Arabic under the English, from `top` down."""
        r.put_en(fr, x, top + r.h_en / 2, anchor)
        r.put_ar(fr, x, top + r.h_en + self.air + r.h_ar / 2, anchor)


def _room(rh, least=33, share=0.25, most=84):
    """The height a row may fill: its padding is `share` of it, `least` to `most` px in all."""
    return rh - min(most, max(least, rh * share))


def _full(page):
    """A square page with 5 or 6 words: a smaller head, the room goes to the words."""
    return len(page["words"]) > 4 and wp._high() < 1200


def _tall(px, words=()):
    """A row's greatest height (on a taller page: more; a page's only word: more still)."""
    return px * (1.5 if len(words) == 1 else 1) * wp._high() / S


# ---------------------------------------------------------------- shapes
def _panel(fr, x, y, w, h, r, col=WHITE, shadow=0.10, tint=(24, 28, 50), blur=26, dy=12, line=None, lw=2):
    """A card: a soft wide shadow and a close one (the way real interfaces light a card), then the card and, if wanted,
    its hairline."""
    m = _round_mask(w, h, r)
    if shadow:
        pad = blur * 3
        for b, a, d in ((blur, shadow, dy), (3, shadow * 0.55, 2)):
            big = Image.new("L", (int(w) + 2 * pad, int(h) + 2 * pad), 0)
            big.paste(m, (pad, pad))
            x0, y0 = int(x - pad), int(y - pad + d)
            sh = _colored(big.filter(ImageFilter.GaussianBlur(b)), tint, a)
            fr.alpha_composite(sh.crop((max(0, -x0), max(0, -y0), sh.width, sh.height)), (max(0, x0), max(0, y0)))
    if line:
        fr.alpha_composite(_colored(m, line), (int(x), int(y)))
        m2 = _round_mask(w - 2 * lw, h - 2 * lw, max(1, r - lw))
        fr.alpha_composite(_colored(m2, col), (int(x + lw), int(y + lw)))
    else:
        fr.alpha_composite(_colored(m, col), (int(x), int(y)))


def _disc(fr, cx, cy, d, col):
    fr.alpha_composite(_colored(_circle_mask(int(d)), col), (int(round(cx - d / 2)), int(round(cy - d / 2))))


def _icon(name, size, col, k=6):
    """A small interface icon, drawn big and scaled down (even strokes, round ends)."""
    s = int(size * k)
    im = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(im)
    lw = max(1, int(s * 0.1))

    def line(pts, w=lw):
        pts = [(x * s, y * s) for x, y in pts]
        d.line(pts, fill=255, width=w, joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)

    def arc(cx, cy, r, a, b, w=lw):
        line([(cx + r * math.cos(math.radians(t)), cy + r * math.sin(math.radians(t)))
              for t in [a + (b - a) * i / 40 for i in range(41)]], w)

    if name == "speaker":
        body = [(.08, .38), (.24, .38), (.46, .18), (.46, .82), (.24, .62), (.08, .62)]
        d.polygon([(x * s, y * s) for x, y in body], fill=255)
        line(body + [body[0]], int(s * 0.07))
        arc(.48, .5, .18, -48, 48)
        arc(.48, .5, .37, -48, 48)
    elif name == "star":
        pts = [(.5 + r * math.cos(math.radians(-90 + 36 * i)), .53 + r * math.sin(math.radians(-90 + 36 * i)))
               for i, r in enumerate([.42, .19] * 5)]
        d.polygon([(x * s, y * s) for x, y in pts], fill=255)
        line(pts + [pts[0]], int(s * 0.07))
    elif name == "search":
        d.ellipse([.12 * s, .12 * s, .68 * s, .68 * s], outline=255, width=lw)
        line([(.64, .64), (.87, .87)], int(lw * 1.1))
    elif name == "play":
        pts = [(.32, .2), (.8, .5), (.32, .8)]
        d.polygon([(x * s, y * s) for x, y in pts], fill=255)
        line(pts + [pts[0]], int(s * 0.09))
    elif name == "close":
        line([(.2, .2), (.8, .8)], int(lw * 1.25))
        line([(.8, .2), (.2, .8)], int(lw * 1.25))
    elif name == "swap":
        line([(.14, .35), (.84, .35)])
        line([(.66, .18), (.84, .35), (.66, .52)])
        line([(.86, .68), (.16, .68)])
        line([(.34, .51), (.16, .68), (.34, .85)])
    elif name == "book":
        for a, b in ((.1, .48), (.52, .9)):
            d.rounded_rectangle([a * s, .2 * s, b * s, .8 * s], .07 * s, outline=255, width=lw)
        line([(.5, .24), (.5, .84)])
    return _colored(im.resize((int(size), int(size)), Image.LANCZOS), col)


def _put_icon(fr, name, cx, cy, size, col):
    im = _icon(name, size, col)
    fr.alpha_composite(im, (int(round(cx - im.width / 2)), int(round(cy - im.height / 2))))


def _speaker(fr, cx, cy, d, fill, col):
    _disc(fr, cx, cy, d, fill)
    _put_icon(fr, "speaker", cx + d * 0.01, cy, d * 0.5, col)


def _foot(fr, handle, n, of, col, x=64, font=INTER):
    """The handle bottom left and the page number bottom right, on one baseline."""
    base = wp._high() - 40
    if handle:
        Tx(font, handle, 27, col, "SemiBold").put(fr, x, base)
    if of > 1:
        Tx(font, f"{n} / {of}", 27, col, "SemiBold").put(fr, S - x, base, "r")


# ---------------------------------------------------------------- colours
def _readable(col, *on, least=4.6):
    """The colour, made darker until it can be read on every background of `on`."""
    for i in range(24):
        if min(wp._contrast(col, bg) for bg in on) >= least:
            break
        col = _mix(col, (0, 0, 0), 0.06)
    return col


def _look(pal, **own):
    """page, ink, sub (quiet text), ar (the Arabic), acc (buttons) with on_acc, soft (a light tint of it), line
    (hairlines), tiles (light colours for cards) with deep (a strong colour for each)."""
    ps = wp._OPT.get("set")
    o = {k: wp._hex(v) if isinstance(v, str) else tuple(wp._hex(x) for x in v) for k, v in own.items()}
    if ps:
        page = (246, 246, 249) if ps["paper"] else ps["page"]
        o.update(page=page, ink=ps["ink"], sub=_mix(ps["ink"], WHITE, 0.3), ar=ps["ar"], acc=ps["ar"],
                 soft=_mix(ps["on_white"], WHITE, 0.55), line=_mix(ps["ink"], WHITE, 0.88),
                 tiles=tuple(_mix(m, WHITE, 0.0 if m != WHITE else 0) for m in ps["marks"]), deep=ps["inks"],
                 sub_page=ps["grey"])
    elif wp._OPT.get("recolour") or pal in wp.MONO_SETS:
        if wp._OPT.get("recolour"):  # base + accent(s): the base writes, a light accent colours pages, tiles, buttons
            dk, ac, ac2 = wp._tones(pal)
            vivid = next((x for x in (ac2, ac) if wp._contrast(x, WHITE) >= 3.4), None)
            ar = vivid or dk
            tiles, deep = [_mix(x, WHITE, 0.55) for x in dict.fromkeys((ac, ac2))], [vivid or dk, dk]
            o.update(page=_mix(ac, WHITE, 0.84), soft=_mix(ac, WHITE, 0.25 if not vivid else 0.7))
            tiles += [_mix(dk, WHITE, 0.86)]
        else:
            dk, sky, _, ar = wp._page_tones(pal)
            tiles, deep = [_mix(sky, WHITE, 0.6)], [ar]
            o.update(page=_mix(ar, WHITE, 0.91), soft=_mix(ar, WHITE, 0.84))
        ink = _mix(dk, (0, 0, 0), 0.5) if ar == dk else dk
        o.update(ink=ink, sub=_mix(ink, WHITE, 0.3), ar=ar, acc=ar, line=_mix(dk, WHITE, 0.88), tiles=tuple(tiles),
                 deep=tuple(deep))
        o["sub_page"] = o["sub"]
    o.setdefault("sub_page", o["sub"])
    o["ink"], o["ar"] = _readable(o["ink"], WHITE, o["page"]), _readable(o["ar"], WHITE, o["page"])
    o["sub"] = _readable(o["sub"], WHITE)
    o["sub_page"] = _readable(o["sub_page"], o["page"])
    o["on_acc"] = WHITE if wp._contrast(o["acc"], WHITE) >= 3 else o["ink"]
    if o["on_acc"] == WHITE:
        o["acc"] = _readable(o["acc"], WHITE, least=4.5)
    return o


def _blank(col):
    return Image.new("RGBA", (S, wp._high()), tuple(col) + (255,))


# ---------------------------------------------------------------- 1. Word list: one grouped list, like a phone's settings
def draw_list(page, pal, handle, n, of):
    c = _look(pal, page="F2F3F8", ink="0F1222", sub="5F6575", ar="1D4ED8", acc="2563EB", soft="E4ECFE", line="E6E8EF")
    fr = _blank(c["page"])
    m = 44
    full = _full(page)
    y = _head(page, fr, m + 12, S - m - 12, 44 if full else 58, INTER, NOTO_AR, 64 if full else 76,
              c["ink"], c["sub_page"])
    words = page["words"]
    top, bot = y + (24 if full else 32), wp._high() - (82 if full else 92)
    rh = min((bot - top) / len(words), _tall(300, words))
    pad, btn = 34, min(80, rh * 0.56)
    x0, x1 = m + pad + btn + 26, S - m - pad - 4
    F = dict(f_en=INTER, w_en="Bold", c_en=c["ink"], f_def=INTER, c_sub=c["sub"], f_ar=NOTO_AR, w_ar="Bold",
             c_ar=c["ar"], en=56, ipa=27, ar=52, **{"def": 31})
    fit = Fit(words, F, x1 - x0, _room(rh))
    at = fit.place(top, bot, rh)
    _panel(fr, m, at[0][0], S - 2 * m, sum(h for _, h in at), 44, tint=c["ink"])
    d = ImageDraw.Draw(fr)
    for j, (r, (yy, h)) in enumerate(zip(fit.rows, at)):
        cy = yy + h / 2
        if j:
            d.rectangle([x0, round(yy) - 1, S - m - 1, round(yy)], fill=c["line"])
        _speaker(fr, m + pad + btn / 2, cy, btn, c["soft"], c["acc"])
        fit.put(fr, r, x0, x1, cy)
    _foot(fr, handle, n, of, c["sub_page"], m + 12)
    return fr


# ---------------------------------------------------------------- 2. Study cards: term | meaning, a card each
def draw_cards(page, pal, handle, n, of):
    c = _look(pal, page="F4F4FB", ink="1B1B3A", sub="5C5E76", ar="4338CA", acc="4F46E5", soft="E9E8FD", line="E1E1F0")
    fr = _blank(c["page"])
    m = 44
    full = _full(page)
    y = _head(page, fr, m + 8, S - m - 8, 44 if full else 58, JAKARTA, ALMARAI, 62 if full else 72,
              c["ink"], c["sub_page"])
    words = page["words"]
    gap = 12 if full else 22
    top, bot = y + (24 if full else 32), wp._high() - (82 if full else 92)
    rh = min((bot - top - gap * (len(words) - 1)) / len(words), _tall(310, words))
    F = dict(f_en=JAKARTA, w_en="Bold", c_en=c["ink"], f_def=JAKARTA, c_sub=c["sub"], f_ar=ALMARAI, w_ar="Bold",
             c_ar=c["ar"], en=56, ipa=27, ar=54, **{"def": 30})
    xl, xr = m + 36, S - m - 36 - 52
    fit = Fit(words, F, xr - xl, _room(rh), gap=56, split=(0.5, 0.56, 0.62, 0.45), air=72)
    d = ImageDraw.Draw(fr)
    mid = xl + fit.left + 28
    for r, (yy, rh) in zip(fit.rows, fit.place(top, bot, rh, gap)):
        cy = yy + rh / 2
        _panel(fr, m, yy, S - 2 * m, rh, 30, shadow=0.07, tint=c["ink"], blur=20, dy=8, line=c["line"])
        o = min(36, rh * 0.21)
        if fit.two:
            fit.put(fr, r, xl, xr, cy)
            yl = cy - fit.high(r) / 2 + r.h_en + fit.air * 0.52
            d.rectangle([xl, yl - 1, xr - 20, yl], fill=c["line"])
        else:
            d.rectangle([mid - 1, yy + rh * 0.2, mid, yy + rh * 0.8], fill=c["line"])
            r.put_en(fr, xl, cy)
            r.put_ar(fr, (mid + 28 + xr) / 2, cy, "c")
        _put_icon(fr, "star", S - m - 46, cy - o, 40, (250, 184, 20))
        _put_icon(fr, "speaker", S - m - 46, cy + o, 40, c["acc"])
    _foot(fr, handle, n, of, c["sub_page"], m + 8, JAKARTA)
    return fr


# ---------------------------------------------------------------- 3. Lesson: chunky tiles, a progress bar
def _chunk(fr, x, y, w, h, r, col, edge, lip=9, lw=4):
    """A game-like tile: a border of `edge` that is thicker at the bottom, as if it could be pressed."""
    fr.alpha_composite(_colored(_round_mask(w, h, r), edge), (int(x), int(y)))
    fr.alpha_composite(_colored(_round_mask(w - 2 * lw, h - lw - lip, r - lw), col), (int(x + lw), int(y + lw)))


def draw_lesson(page, pal, handle, n, of):
    c = _look(pal, page="FFFFFF", ink="2B2C40", sub="6A6C82", ar="6430DB", acc="7C4DFF", soft="EDE6FF", line="E4E4EE",
              tiles=("EDE6FF", "DDF4FF", "FFE9D6", "DDF7EA", "FFE1EC", "FFF3C9"),
              deep=("7C4DFF", "1687D9", "E8710A", "12915A", "DB2E6E", "A87900"))
    fr, few = _blank(c["page"]), not _full(page)
    edge = _mix(c["ink"], c["page"], 0.86)
    m, y = 48, 52 if few else 40
    _put_icon(fr, "close", m + 18, y + 15, 42, c["sub_page"])
    x0, x1 = m + 62, S - m - (100 if of > 1 else 0)
    fr.alpha_composite(_colored(_round_mask(x1 - x0, 30, 15), edge), (x0, y))
    fill = max(60, (x1 - x0) * n / max(1, of))
    fr.alpha_composite(_colored(_round_mask(fill, 30, 15), c["acc"]), (x0, y))
    fr.alpha_composite(_colored(_round_mask(fill - 32, 8, 4), WHITE, 0.35), (x0 + 16, y + 7))
    if of > 1:
        Tx(NUNITO, f"{n}/{of}", 38, c["ink"], "Black").put(fr, S - m, y + 28, "r")
    if page["title"] or page["sub"]:
        y = _head(page, fr, m, S - m, y + 30 + (40 if few else 26), NUNITO, VAZIR, 66 if few else 58, c["ink"],
                  c["sub_page"], "Black")
    else:
        y += 30
    words = page["words"]
    gap = 20 if few else 12
    top, bot = y + (28 if few else 22), wp._high() - (82 if handle else 44)
    rh = min((bot - top - gap * (len(words) - 1)) / len(words), _tall(310, words))
    F = dict(f_en=NUNITO, w_en="Black", c_en=c["ink"], f_def=NUNITO, w_def="Bold", c_sub=c["sub"], f_ar=VAZIR,
             w_ar="Bold", c_ar=c["ar"], en=60, ipa=27, ar=58, **{"def": 32})
    b = min(94, rh * 0.6)
    xl, xr = m + 22 + b + 26, S - m - 32
    fit = Fit(words, F, xr - xl, _room(rh - 12, 26, 0.22))
    for j, (r, (yy, rh)) in enumerate(zip(fit.rows, fit.place(top, bot, rh, gap))):
        cy = yy + (rh - 5) / 2
        _chunk(fr, m, yy, S - 2 * m, rh, 30, WHITE, edge)
        dp = c["deep"][j % len(c["deep"])]
        _chunk(fr, m + 22, cy - b / 2, b, b, 22, dp, _mix(dp, (0, 0, 0), 0.22), 7, 0)
        _put_icon(fr, "speaker", m + 22 + b / 2, cy - 3, b * 0.54, WHITE)
        fit.put(fr, r, xl, xr, cy)
    if handle:
        Tx(NUNITO, handle, 29, c["sub_page"], "ExtraBold").put(fr, S / 2, wp._high() - 38, "c")
    return fr


# ---------------------------------------------------------------- 4. Translate: two panes, English | Arabic
def draw_translate(page, pal, handle, n, of):
    c = _look(pal, page="EDF3F4", ink="0E2A33", sub="52686F", ar="0B6E6E", acc="0E7C7B", soft="DDF0EF", line="DFE8EA")
    fr = _blank(c["page"])
    m = 44
    full = _full(page)
    y = _head(page, fr, m + 8, S - m - 8, 44 if full else 58, INTER, NOTO_AR, 62 if full else 74,
              c["ink"], c["sub_page"])
    words = page["words"]
    gap = 12 if full else 22
    top, bot = y + (24 if full else 32), wp._high() - (82 if full else 92)
    rh = min((bot - top - gap * (len(words) - 1)) / len(words), _tall(330, words))
    F = dict(f_en=INTER, w_en="Bold", c_en=c["ink"], f_def=INTER, c_sub=c["sub"], f_ar=NOTO_AR, w_ar="Bold",
             c_ar=c["on_acc"], en=56, ipa=26, ar=54, **{"def": 30})
    W = S - 2 * m
    b = min(72, rh * 0.48)
    between = b + 44  # the button and the room around it
    fit = Fit(words, F, W - 72, _room(rh), gap=between, split=(0.52, 0.56, 0.48, 0.6, 0.44), air=92)
    mid = m + 36 + fit.left + between / 2
    icon = c["acc"] if wp._contrast(c["acc"], c["soft"]) > 2.5 else c["ink"]
    for r, (yy, rh) in zip(fit.rows, fit.place(top, bot, rh, gap)):
        cy = yy + rh / 2
        _panel(fr, m, yy, W, rh, 34, shadow=0.10, tint=c["ink"], blur=22, dy=10)
        full = _round_mask(W, rh, 34)
        side = Image.new("L", full.size, 0)
        if fit.two:  # one over the other
            cut = cy - fit.high(r) / 2 + r.h_en + fit.air / 2
            side.paste(255, (0, int(cut - yy), full.width, full.height))
            bx, by = S - m - 36 - b / 2, cut
        else:
            side.paste(255, (int(mid - m), 0, full.width, full.height))
            bx, by = mid, cy
        fr.alpha_composite(_colored(ImageChops.multiply(full, side), c["acc"]), (int(m), int(yy)))
        _disc(fr, bx, by, b + 12, WHITE)
        _disc(fr, bx, by, b, c["soft"])
        _put_icon(fr, "swap", bx, by, b * 0.52, icon)
        if fit.two:
            fit.put(fr, r, m + 36, S - m - 36, cy)
        else:
            r.put_en(fr, m + 36, cy)
            r.put_ar(fr, (mid + b / 2 + 6 + S - m) / 2, cy, "c")
    _foot(fr, handle, n, of, c["sub_page"], m + 8)
    return fr


# ---------------------------------------------------------------- 5. Playlist: a cover, a play button, numbered rows
def draw_playlist(page, pal, handle, n, of):
    c = _look(pal, page="FFF7F4", ink="1E1420", sub="6E616B", ar="C2254B", acc="DB2B55", soft="FFE0E6", line="EEE1E1")
    fr = _blank(c["page"])
    m, y = 56, 40 if _full(page) else 50
    words = page["words"]
    if page["title"] or page["sub"]:
        cv = 136 if _full(page) else 190
        a, b_ = c["acc"], _mix(c["acc"], *((WHITE, 0.3) if c.get("tiles") else ((255, 170, 90), 0.55)))
        if wp._contrast(WHITE, a) < 2.6:  # a light colour: its darker shade
            a, b_ = _mix(a, c["ink"], 0.45), _mix(a, c["ink"], 0.15)
        _panel(fr, m, y, cv, cv, 30, a, 0.22, c["ink"], 20, 12)
        fr.paste(wp._gradient(a, b_, (cv, cv), 45).convert("RGBA"), (m, y), _round_mask(cv, cv, 30))
        aa = Tx(INTER, "Aa", cv * 0.54, WHITE, "ExtraBold")
        aa.put(fr, m + cv / 2, y + cv / 2 + aa.up / 2, "c")
        xt, room = m + cv + 34, S - m - (m + cv + 34) - 128
        big = cv * 0.38
        lines = []
        if page["title"]:
            lines = [_one(INTER, NOTO_AR, page["title"], big, c["ink"], room, "ExtraBold")]
            if Tx(INTER, page["title"], big, c["ink"], "ExtraBold").w > 1.35 * room and " " in page["title"]:
                f, two = NOTO_AR if is_rtl(page["title"]) else INTER, None  # a long title: two lines
                big *= 0.76
                while two is None and big > 24:
                    big *= 0.96
                    two = _lines(f, page["title"], big, c["ink"], room, "ExtraBold", 2)
                lines = [Tx(f, x, big, c["ink"], "ExtraBold") for x in two or []] or lines
        cap = _caps(INTER, big, "ExtraBold") if lines else 0
        steps = [big * 1.16] * (len(lines) - 1)
        if page["sub"]:
            lines.append(_one(INTER, NOTO_AR, page["sub"], cv * 0.185, c["sub_page"], room, "SemiBold", "SemiBold"))
            steps += [big * (0.82 if len(lines) == 2 else 0.9)] if len(lines) > 1 else []
            cap = cap or lines[0].up
        base = y + cv / 2 - (cap + sum(steps)) / 2 + cap
        for t, step in zip(lines, steps + [0]):
            t.put(fr, xt, base)
            base += step
        _panel(fr, S - m - 100, y + cv / 2 - 50, 100, 100, 50, c["acc"], 0.2, c["ink"], 16, 8)
        _put_icon(fr, "play", S - m - 48, y + cv / 2, 52, c["on_acc"])
        y += cv
    top, bot = y + (20 if _full(page) else 30), wp._high() - (80 if _full(page) else 92)
    rh = min((bot - top) / len(words), _tall(290, words))
    F = dict(f_en=INTER, w_en="Bold", c_en=c["ink"], f_def=INTER, c_sub=c["sub_page"], f_ar=NOTO_AR, w_ar="Bold",
             c_ar=c["ar"], en=56, ipa=26, ar=52, **{"def": 30})
    xl = m + 74
    fit = Fit(words, F, S - m - xl, _room(rh))
    d = ImageDraw.Draw(fr)
    for j, (r, (yy, h)) in enumerate(zip(fit.rows, fit.place(top, bot, rh, 0, 120))):
        cy = yy + h / 2
        if j:
            d.rectangle([xl, round(yy) - 1, S - m, round(yy)], fill=_mix(c["ink"], c["page"], 0.86))
        t = Tx(INTER, str(j + 1), 44, c["acc"] if wp._contrast(c["acc"], c["page"]) > 3 else c["ink"], "Bold")
        t.put(fr, m + 22, cy + _caps(INTER, 44, "Bold") / 2, "c")
        fit.put(fr, r, xl, S - m, cy)
    _foot(fr, handle, n, of, c["sub_page"], m)
    return fr


# ---------------------------------------------------------------- 6. Dictionary: a search field, serif headwords
def draw_dictionary(page, pal, handle, n, of):
    c = _look(pal, page="FFFFFF", ink="1A1A1A", sub="5A5E63", ar="B3261E", acc="B3261E", soft="FBE9E7", line="E3E5E8")
    fr = _blank(c["page"])
    m, y = 52, 36 if _full(page) else 46
    if page["title"] or page["sub"]:
        h, W = 92 if _full(page) else 100, S - 2 * m - 98 - 44
        t = _one(INTER, NOTO_AR, page["title"], 48, c["ink"], W, "SemiBold") if page["title"] else None
        sub = _one(INTER, NOTO_AR, page["sub"], 35, c["sub"], W, "SemiBold", "SemiBold") if page["sub"] else None
        under = bool(t and sub) and t.w + 30 + sub.w > W  # a long title: the subtitle on a second line
        h += 34 if under else 0
        _panel(fr, m, y, S - 2 * m, h, min(50, h / 2), WHITE, 0.10, c["ink"], 18, 6, line=c["line"])
        _put_icon(fr, "search", m + 54, y + h / 2, 46, c["acc"] if wp._contrast(c["acc"], WHITE) > 2.5 else c["ink"])
        if t:
            t.put(fr, m + 98, y + h / 2 + (-4 if under else _caps(INTER, 48, "SemiBold") / 2))
        if sub:
            sub.put(fr, m + 98 if under or not t else S - m - 44, y + h / 2 + (44 if under else 13),
                    "l" if under or not t else "r")
        y += h
    words = page["words"]
    top, bot = y + 18, wp._high() - (80 if _full(page) else 92)
    rh = min((bot - top) / len(words), _tall(300, words))
    F = dict(f_en=LITERATA, w_en="Bold", c_en=c["ink"], f_def=INTER, w_def="Medium", c_sub=c["sub_page"], f_ar=NOTO_AR,
             w_ar="Bold", c_ar=c["ar"], en=62, ipa=27, ar=54, **{"def": 31})
    xl = m + 30
    fit = Fit(words, F, S - m - xl, _room(rh))
    d = ImageDraw.Draw(fr)
    for j, (r, (yy, h)) in enumerate(zip(fit.rows, fit.place(top, bot, rh, 0, 120))):
        cy = yy + h / 2
        if j:
            d.rectangle([m, round(yy) - 1, S - m, round(yy)], fill=_mix(c["ink"], c["page"], 0.87))
        h = fit.high(r) + 10
        d.rounded_rectangle([m, cy - h / 2, m + 7, cy + h / 2], 3, fill=c["acc"])
        fit.put(fr, r, xl, S - m, cy)
    _foot(fr, handle, n, of, c["sub_page"], m)
    return fr


# ---------------------------------------------------------------- 7. Daily words: calm, centred, a serif and much air
def draw_daily(page, pal, handle, n, of):
    c = _look(pal, page="F6F1E7", ink="1D2B24", sub="5C665F", ar="1F6B4C", acc="1F6B4C", soft="E3EBDD", line="DDD5C4")
    fr = _blank(c["page"])
    y = 40 if _full(page) else 52
    if page["title"] or page["sub"]:  # one pill with both (a long title: the subtitle under it)
        h, W = 84, S - 2 * 52 - 88
        ts = [_one(INTER, NOTO_AR, x, z, c["on_acc"], W, "SemiBold", "SemiBold")
              for x, z in ((page["title"], 40), (page["sub"], 36)) if x]
        under = len(ts) == 2 and ts[0].w + 52 + ts[1].w > W
        if under:
            ts = ts[:1]
        w = sum(t.w for t in ts) + 52 * (len(ts) - 1)
        x = S / 2 - w / 2
        _panel(fr, x - 44, y, w + 88, h, h / 2, c["acc"], 0)
        for i, t in enumerate(ts):
            if i:
                _panel(fr, x - 27, y + 24, 2, h - 48, 1, _mix(c["on_acc"], c["acc"], 0.5), 0)
            t.put(fr, x, y + h / 2 + 14)
            x += t.w + 52
        if under:
            st = _one(INTER, NOTO_AR, page["sub"], 35, c["sub_page"], W, "SemiBold", "SemiBold")
            st.put(fr, S / 2, y + h + 46, "c")
            y += 54
        y += h
    words = page["words"]
    num = len(words)
    top, bot = y + 24, wp._high() - (78 if _full(page) else 88)
    F = dict(f_en=LITERATA, w_en="Bold", c_en=c["ink"], f_def=INTER, w_def="Medium", c_sub=c["sub_page"], f_ar=NOTO_AR,
             w_ar="Bold", c_ar=c["ar"], en=72, ipa=29, ar=60, **{"def": 33})
    best = None
    for cols in (1, 2) if num > 3 else (1,):
        lines = -(-num // cols)
        rh, cw = (bot - top) / lines, (S - 2 * 52) / cols
        fit = Fit(words, F, cw - (70 if cols > 1 else 40), _room(rh, 52, 0.2), layout="two", air=32, flex=False)
        if best is None or fit.k > 1.08 * best[0].k:
            best = fit, cols, lines, rh, cw
    fit, cols, lines, rh, cw = best
    rh = min(rh, fit.h + _tall(150))
    y0 = top + (bot - top - rh * lines) / 2
    d = ImageDraw.Draw(fr)
    rule = _mix(c["acc"], c["page"], 0.62)
    for j, r in enumerate(fit.rows):
        alone = cols == 2 and num % 2 and j == num - 1
        cx = S / 2 if cols == 1 or alone else 52 + cw * (j % cols + 0.5)
        cy = y0 + rh * (j // cols + 0.5)
        if j >= cols:
            yl = round(y0 + rh * (j // cols))
            half = cw / 2 - 40 if cols > 1 else 46
            d.rectangle([cx - half, yl - 1, cx + half, yl], fill=rule)
        if cols > 1 and j % 2:
            d.rectangle([S / 2 - 1, cy - rh / 2 + 28, S / 2, cy + rh / 2 - 28], fill=rule)
        pair = fit.rows[j // cols * cols:(j // cols + 1) * cols]  # two words side by side start on one line
        fit.put_two(fr, r, cx, cy - max(fit.high(x) for x in pair) / 2, "c")
    _foot(fr, handle, n, of, c["sub_page"], 56)
    return fr


# ---------------------------------------------------------------- 8. Flashcards: a grid of coloured cards
def draw_grid(page, pal, handle, n, of):
    c = _look(pal, page="FFFFFF", ink="191B2A", sub="4E5268", ar="191B2A", acc="4F46E5", soft="E9E8FD", line="E6E8EF",
              tiles=("DCE7FF", "FFE3D3", "D6F3E3", "FFEFB8", "EADFFF", "FFDCE6"),
              deep=("1D4ED8", "B93A08", "0B6B40", "7A5600", "6D28D9", "B01049"))
    ps = wp._OPT.get("set")
    fr = _blank(c["page"])
    m = 44
    full = _full(page)
    y = _head(page, fr, m + 8, S - m - 8, 44 if full else 58, JAKARTA, ALMARAI, 62 if full else 72,
              c["ink"], c["sub_page"])
    words = page["words"]
    num, gap = len(words), 16 if full else 20
    tiles = c["tiles"] = [_mix(t, WHITE, 0.6) if ps and wp._contrast(t, c["page"]) < 1.08 else t for t in c["tiles"]]
    deep = [_readable(c["deep"][j % len(c["deep"])], tiles[j % len(tiles)]) for j in range(num)]
    c["ink"], c["sub"] = _readable(c["ink"], *tiles), _readable(c["sub"], *tiles)
    cols = 1 if num <= 2 or (num == 3 and wp._high() < 1200) else 2
    lines = -(-num // cols)
    top, bot = y + (24 if full else 32), wp._high() - (82 if full else 88)
    ch = (bot - top - gap * (lines - 1)) / lines
    cw = (S - 2 * m - gap * (cols - 1)) / cols
    F = dict(f_en=JAKARTA, w_en="ExtraBold", c_en=c["ink"], f_def=JAKARTA, c_sub=c["sub"], f_ar=ALMARAI,
             w_ar="ExtraBold", c_ar=c["ar"], en=56, ipa=26, ar=54, **{"def": 30})
    pad, b = 32, 60
    # the speaker stands left of the Arabic
    fit = Fit(words, F, cw - 2 * pad, ch - 2 * pad - 8, layout="two", air=40, k_max=1.5, ar_width=cw - 2 * pad - b - 14,
              colours=deep, flex=False)
    for j in range(num):
        last = cols == 2 and num % 2 and j == num - 1
        x = m + (j % cols) * (cw + gap)
        w_ = S - 2 * m if last else cw
        yy = top + (j // cols) * (ch + gap)
        tile, dp = tiles[j % len(tiles)], deep[j]
        _panel(fr, x, yy, w_, ch, 36, tile, 0.06 if ps else 0, c["ink"], 18, 8)
        r = fit.rows[j]
        if last:  # a card as wide as the page
            r = Row(words[j], dict(F, c_ar=dp), fit.k, w_ - 2 * pad, w_ - 2 * pad - b - 14).say()
        _speaker(fr, x + pad + b / 2, yy + ch - pad - b / 2, b, WHITE, dp)
        r.put_en(fr, x + pad, yy + pad + 6 + r.h_en / 2)
        r.put_ar(fr, x + w_ - pad, yy + ch - pad - r.tail - r.h_ar / 2)
    _foot(fr, handle, n, of, c["sub_page"], m + 8, JAKARTA)
    return fr


STYLES = [("📱 Word list", "app_list"), ("📱 Study cards", "app_cards"), ("📱 Lesson", "app_lesson"),
          ("📱 Translate", "app_translate"), ("📱 Playlist", "app_playlist"), ("📱 Dictionary", "app_dictionary"),
          ("📱 Daily words", "app_daily"), ("📱 Flashcards", "app_grid")]
DRAW = {"app_list": draw_list, "app_cards": draw_cards, "app_lesson": draw_lesson, "app_translate": draw_translate,
        "app_playlist": draw_playlist, "app_dictionary": draw_dictionary, "app_daily": draw_daily, "app_grid": draw_grid}
