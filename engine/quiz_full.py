"""Quiz Images designs where the text fills the picture: the question is a block of big type flush to both margins, the
answers fill the rest, the same margin all round. `layout` finds the sizes, each design draws its own page and ink."""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import core
from .core import text_width
from .quiz_cards import W, _balanced, _circle, _fine, _letter_in, _rrect, _t, _tall
from .quiz_looks import _col, _disc, _fibre, _flat, _grain, _img, _mix, _noise, _put, _rr, _shape, _soft, _wash

WHITE = (255, 255, 255)
REF = 200  # texts are measured once at this size
GROW_MAX = 1.34, 1.55  # a line that nothing else can fill is set at most this much bigger: Arabic, English


# ---------------------------------------------------------------- the type
def _gap(size):
    return 0.27 * size


JOINS = set("بتثجحخسشصضطظعغفقكلمنهيئ")  # joined to the next letter: a kashida may follow
ARTICLES = ("ال", "وال", "فال", "بال", "كال", "لل", "ولل")  # never stretched after these


def _kashida_at(w):
    """Where a word may be stretched: before its last joined-on letter (not inside لا / الله); None = nowhere."""
    if len(w) < 4 or not core.is_rtl(w) or "لله" in w:
        return None
    for j in range(len(w) - 2, 0, -1):
        if w[j] in JOINS and "\u0621" <= w[j + 1] <= "\u064a" and not (w[j] == "ل" and w[j + 1] in "اأإآ") \
                and w[:j + 1] not in ARTICLES:
            return j + 1
    return None


def _stretch(txt, size, weight, room):
    """Kashidas added one by one, the longest words first, at most 3 a word, while the line stays inside `room`."""
    words = txt.split(" ")
    at = {k: _kashida_at(w) for k, w in enumerate(words)}
    order = sorted((k for k in at if at[k]), key=lambda k: -len(words[k]))
    count = dict.fromkeys(order, 0)
    line = txt
    for _ in range(3):
        for k in order:
            count[k] += 1
            new = " ".join(w[:at[j]] + "ـ" * count[j] + w[at[j]:] if count.get(j) else w
                           for j, w in enumerate(words))
            if text_width(new, size, weight) > room:
                count[k] -= 1
            else:
                line = new
    return line


class _Measure:
    """Widths of any run of words, measured once."""

    def __init__(self, txt, weight):
        self.words, self.weight, self.memo = txt.split(), weight, {}
        self.kash = [1 if _kashida_at(w) else 0 for w in self.words]

    def __call__(self, a, b, size):
        if (a, b) not in self.memo:
            self.memo[a, b] = text_width(" ".join(self.words[a:b]), REF, self.weight)
        return self.memo[a, b] * size / REF


def _break(ms, size, width, first, grow, loose, most):
    """Line breaks that make every line as full as possible: a line may grow by `grow` and its spaces by `loose` x
    their width; what is still missing costs a lot. first = room of the first line. Returns (cost, [(a, b) …])."""
    n = len(ms.words)
    best = [(0, None)] + [None] * n
    for b in range(1, n + 1):
        for a in range(b - 1, -1, -1):
            room = first if a == 0 else width
            nat = ms(a, b, size)
            if nat > room:
                break
            if best[a] is None:
                continue
            more = (b - a - 1) * _gap(size) * loose + 0.22 * size * sum(ms.kash[a:b])  # wider spaces, kashidas
            need = (room - more) / nat  # how much bigger the letters must then be
            c = ((room - nat) / room / 0.16) ** 2 * 0.4
            if need > grow:
                c += 0.3 + ((need - grow) / (most - grow)) ** 2 * 1.6 + (14 + (need - most) * 20 if need > most else 0)
            if best[b] is None or best[a][0] + c < best[b][0]:
                best[b] = (best[a][0] + c, a)
    if best[n] is None:
        return None
    lines, b = [], n
    while b:
        a = best[b][1]
        lines.append((a, b))
        b = a
    return best[n][0] / len(lines), lines[::-1]


def _spaces(a, txt, size, weight, x0):
    """Where the line's mask can be cut between its words: empty columns only, so no letter is ever cut."""
    on = (np.asarray(a) > 24).any(0)
    edges = np.flatnonzero(np.diff(np.concatenate(([1], on.astype(np.int8), [1]))))
    free = [(int(s), int(e)) for s, e in zip(edges[::2], edges[1::2])]
    words = txt.split(" ")
    if any(core.is_rtl(w) for w in words) and any(c.isascii() and c.isalnum() for c in txt):
        free = sorted(free, key=lambda f: f[0] - f[1])[:len(words) - 1]  # numbers in Arabic: simply the widest gaps
        return sorted((s + e) // 2 for s, e in free if e - s > size * 0.12)
    rtl, full, cuts = core.is_rtl(txt), text_width(txt, size, weight), []
    for k in range(1, len(words)):  # each space from the width of the words before it
        w = text_width(" ".join(words[:k]), size, weight)
        g = text_width(" ".join(words[:k]) + " " + words[k], size, weight) - w - text_width(words[k], size, weight)
        m = (full - w - g / 2 if rtl else w + g / 2) - x0
        near = [(e - s, s, e) for s, e in free if s - size * 0.16 <= m <= e + size * 0.16]
        if near:
            _, s, e = max(near)
            cuts.append((s + e) // 2)
    return sorted(set(cuts))


def _set_line(txt, size, room, grow, loose, most, weight="Black"):
    """The line's letters as an L mask exactly `room` wide (when it can be): a little bigger, kashidas, then wider
    spaces; a line still short grows up to `most` (and a little over). Returns (mask, baseline)."""
    n, nat = len(txt.split()) - 1, max(1, text_width(txt, size, weight))

    def ink(t, z):
        im, base = _fine(t, z, (0, 0, 0), weight)
        a = im.getchannel("A")
        box = a.getbbox()
        return a.crop((box[0], 0, box[2], a.height)), base, box[0]

    while True:
        t, z = txt, int(size * max(1.0, min(grow, room / nat)))
        if room - text_width(t, z, weight) > max(4, n * z * 0.10) and core.is_rtl(t):
            t = _stretch(t, z, weight, room - n * z * 0.03)
        a, base, x0 = ink(t, z)
        if a.width < room and (not n or grow >= most) and z * room / a.width <= size * (most + 0.12):
            z = int(z * room / a.width)  # the letters' own ink reaches both ends
            a, base, x0 = ink(t, z)
        while a.width > room and z > 12:
            z -= 1
            a, base, x0 = ink(t, z)
        extra, free = room - a.width, n * _gap(z) * loose * 1.3
        if extra <= free + 3 or grow >= most + 0.12:
            break
        grow += 0.03
    cuts = _spaces(a, t, z, weight, x0) if n and extra >= 2 else []
    if not cuts:
        return a, base
    extra = min(extra, int(free))
    out = Image.new("L", (a.width + extra, a.height), 0)
    for k, (l, r) in enumerate(zip([0] + cuts, cuts + [a.width])):
        out.paste(a.crop((l, 0, r, a.height)), (l + round(extra * k / len(cuts)), 0))
    return out, base


def _apart(up, low, air):
    """The distance between two baselines at which no letter or dot of the upper line comes near one of the lower."""
    (m1, x1, b1), (m2, x2, b2) = up, low
    bot, top = np.full(W + 80, -9999), np.full(W + 80, 9999)
    a = np.asarray(m1) > 60
    some = a.any(0)
    bot[x1 + 40:x1 + 40 + a.shape[1]] = np.where(some, a.shape[0] - 1 - a[::-1].argmax(0) - b1, -9999)
    a = np.asarray(m2) > 60
    some = a.any(0)
    top[x2 + 40:x2 + 40 + a.shape[1]] = np.where(some, a.argmax(0) - b2, 9999)
    r = max(3, int(air))
    bot = np.max([np.roll(bot, d) for d in range(-r, r + 1, 2)], 0)
    return int((bot - top).max()) + int(air)


def _lead_o(opts, cap):
    """Line pitch of a two-line answer: fonts with short letters sit closer."""
    return (1.34 if any(core.is_rtl(o) for o in opts) else 1.14) * max(0.84, min(1.05, cap / 0.71))


@lru_cache(maxsize=512)
def _reach(txt, cap, font):
    """How far a text's ink goes from the middle of its letters, up or down (share of the size)."""
    im, base = _fine(txt, 100, (0, 0, 0), "Bold")
    box = im.getchannel("A").getbbox() or (0, base, 1, base)
    return max(base - box[1] - cap * 50, box[3] - base + cap * 50) / 100


def _opt_fit(opts, w, h, top, cap, lo=26, most=2):
    """The biggest size at which every answer fits w x h on one line or two (`most`); (size, lines per answer)."""
    lead, half = _lead_o(opts, cap), max(_reach(o, cap, str(core._state["font"])) for o in opts)
    for sz in range(int(top), lo - 1, -2):
        ls = []
        for o in opts:
            l = [o] if text_width(o, sz, "Bold") <= w else None
            for k in range(2, most + 1):
                l = l or _balanced(o, sz, "Bold", w, k)
            if not l or max(text_width(x, sz, "Bold") for x in l) > w or ((len(l) - 1) * lead + 2 * half) * sz > h:
                break
            ls.append(l)
        else:
            return sz, ls
    return None


def layout(q, lk, H, rtl, head, foot, number, long=False):
    """Sizes and places of everything. head / foot = heights kept for the header and the footer; long = a text that
    does not fit at the usual sizes: smaller type, answers on up to 4 lines. None = it does not fit."""
    tall, square = H >= 1600, H <= 1200
    mx, mt, mb = lk["margin"]
    if not foot:  # no bottom line: the design's own room under the answers
        mb += lk.get("bare", 0)
    if tall:
        mt, mb = mt + 80, mb + 110  # clear of the Story's own buttons
    if square:
        mt, mb = int(mt * 0.9), int(mb * 0.9)
    x0, x1, y0, y1 = mx, W - mx, mt + head, H - mb - foot
    grow, loose, most = lk.get("grow", 1.07), lk.get("loose", 0.9), GROW_MAX[not rtl]
    if not rtl:  # no kashida in English: the lines may differ a little more in size
        grow, loose = max(grow, 1.14), max(loose, 0.9)
    gq = lk.get("gap", 44) * (1.25 if tall else 0.8 if square else 1)
    gc = lk.get("cells", 20)  # between rows of answers
    gx = lk.get("gx", gc)  # between their two columns
    opts, ms = q["opts"], _Measure(q["q"], "Black")
    cap, n, pad = _tall(rtl), len(opts), lk.get("pad", (30, 24))
    plain = lk["cell"] is _nothing and lk["page"] is not _cw_page  # no box drawn round an answer
    chip = lk.get("chip", 24)  # between an answer and its letter
    poster = lk.get("poster")  # every line its own size and distance
    air = (0.19 if poster else 0.23) if rtl else 0.13  # Arabic: a dot must never look like the next line's
    s_max = 330 if tall else 250 if square else 300

    def indent(s):  # the first line starts after the number
        return int(s * 0.98) + int(s * 0.30) if number else 0

    def fit(cw, ch, cols, s, lo=26):
        """The answers in cells of cw x ch: ((size, lines per answer) or None, size of the letters A B C D)."""
        let = min(ch * 0.62, 84 if cols == 2 else 96)
        tw, th = cw - 2 * pad[0] - let - chip, ch * (0.92 if plain else 0.86)
        top = max(40, min(s * 0.92, 150))
        return _opt_fit(opts, tw, th, top, cap, *((10, 4) if long else (lo,))) if tw > 60 else None, let

    def search(lead, more):
        best, s = None, s_max
        while s >= (12 if long else 32):
            r = _break(ms, s, x1 - x0, x1 - x0 - indent(s), grow, loose, most)
            if r:
                cost, lines = r
                qh = (s * cap + (len(lines) - 1) * s * lead + s * 0.36) * more
                ho = y1 - y0 - qh - gq
                for cols in ((2, 1) if n > 1 else (1,)):
                    rows = math.ceil(n / cols)
                    cw, ch = (x1 - x0 - gx * (cols - 1)) / cols, (ho - gc * (rows - 1)) / rows
                    if ch < (26 if long else 58):
                        continue
                    f, let = fit(cw, ch, cols, s)
                    if not f:
                        continue
                    share, os_ = ho / (y1 - y0), f[0]
                    score = s ** 0.62 * os_ ** 0.38 * math.exp(-0.14 * cost)
                    score *= 1 - min(0.5, max(0, share - 0.46)) * 1.3  # the question fills its half at least
                    score *= min(1, os_ / s / 0.55) ** 1.1 * min(1, os_ / 44) ** 0.8  # no tiny answers
                    score *= min(1, share / 0.27) ** 1.4  # a fair part of the picture for the answers
                    score *= min(1, os_ * 3.2 / ch) ** 0.35  # no small answers in big empty cells
                    if cols == 1 and n == 4:
                        score *= 0.90  # short answers side by side fill the picture better
                    if best is None or score > best[0]:
                        best = (score, s, lines, cols, rows, f, let)
            s = int(s * 0.975) if s > 80 else s - 1
        return best

    def place(best):
        """The question's lines set for real: (mask, x, baseline in the mask) each, and the pitches between them."""
        s, lines = best[1], best[2]
        out = []
        for j, (a, b) in enumerate(lines):
            d = indent(s) if j == 0 else 0
            l, r = (x0, x1 - d) if rtl else (x0 + d, x1)
            m, base = _set_line(" ".join(ms.words[a:b]), s, r - l, grow, loose, most)
            x = r - m.width if rtl else l
            if r - l - m.width > 8:  # could not be filled: centred
                x = (l + r - m.width) // 2
            out.append((m, x, base))
        gaps = [_apart(u, v, s * air) for u, v in zip(out, out[1:])]
        least = int(s * lead0 * (0.92 if poster else 1))
        gaps = [max(g_, least) for g_ in gaps]
        return out, gaps if poster else [max(gaps)] * len(gaps) if gaps else []

    lead0 = (lk.get("lead", 1.30) if rtl else 1.10) * max(0.84, min(1.05, cap / 0.71))
    lead, more = lead0, 1
    for _ in range(6):  # sizes from an estimated height, then again with the real one
        best = search(lead, more)
        if best is None:
            return None
        s = best[1]
        lines, gaps = place(best)
        top_ink = lines[0][2] - lines[0][0].getbbox()[1]
        low_ink = max(0, lines[-1][0].getbbox()[3] - lines[-1][2])
        real, qh = sum(gaps) / len(gaps) / s if gaps else lead, top_ink + sum(gaps) + low_ink
        if qh <= (s * cap + len(gaps) * s * lead + s * 0.36) * more * 1.02:
            break
        lead = max(lead, real)
        more = max(more, qh / (s * cap + len(gaps) * s * lead + s * 0.36))
    _, s, _, cols, rows, (os_, ols), let = best
    tag = int(s * 0.98) if number else 0
    ho = y1 - y0 - qh - gq
    limit = rows * os_ * lk.get("cell_max", 2.7) + gc * (rows - 1)
    if ho > limit and gaps:  # very short answers: air goes between the question's lines first
        more = int(min((ho - limit) / len(gaps), sum(gaps) / len(gaps) * 0.16))
        gaps = [v + more for v in gaps]
        qh += more * len(gaps)
    base = y0 + top_ink
    placed = [(m, x, base + sum(gaps[:j]), b) for j, (m, x, b) in enumerate(lines)]
    cy = base - s * cap / 2
    badge = (int(x1 - tag if rtl else x0), int(cy - tag / 2), tag) if number else None
    yo = y0 + qh + gq
    ch = (y1 - yo - gc * (rows - 1)) / rows
    cw = (x1 - x0 - gx * (cols - 1)) / cols
    f, let2 = fit(cw, ch, cols, s, 18)  # again, in the final cells
    if f:
        (os_, ols), let = f, let2
    cells = []
    for k in range(n):
        wide = cols == 2 and k == n - 1 and k % 2 == 0
        c = k % cols
        cx = x0 if wide or cols == 1 or (c == 1) == rtl else x0 + cw + gx
        cells.append((cx, yo + (k // cols) * (ch + gc), x1 - x0 if wide else cw, ch))
    return dict(H=H, x0=x0, x1=x1, y0=y0, y1=y1, s=s, cap=cap, lines=placed, top=y0 - head, badge=badge, yo=yo,
                qy=y0 + qh, cells=cells, os=os_, ols=ols, let=int(let), cols=cols, rows=rows, rtl=rtl, gc=gc, pad=pad,
                tall=tall, square=square, chip=chip, foot=foot)


# ---------------------------------------------------------------- one picture
def draw(q, i, n, L, lk, H, rtl, header, cta, handle):
    hd = [p for p in ("count", "level") if p in header and (p == "count" or q.get("level"))]
    prog = "progress" in header
    head = (64 if hd else 0) + (24 if prog else 0) + (24 if hd or prog else 0)
    foot = 62 if cta or handle else 0
    g = layout(q, lk, H, rtl, head, foot, "count" not in hd)
    if g is None:
        g = layout(q, dict(lk, gap=lk.get("gap", 44) * 0.7), H, rtl, head, foot, "count" not in hd, True)
    if g is None:
        raise ValueError(f"Question {i + 1} is too long for a picture: shorten it or its options.")
    page = lk["page"](g)
    lay = Image.new("RGBA", page.size, (0, 0, 0, 0))
    paint = lk["paint"]
    # header row: the count where reading starts, the difficulty at the other end, the progress line under them
    yh = g["top"]
    if hd:
        for p in hd:
            t = L["question"].format(i=i + 1, n=n) if p == "count" else L["levels"][q["level"]]
            im, b = _fine(t, 36, (0, 0, 0), "Bold")
            a = im.getchannel("A")
            paint(lay, a, g["x1"] - a.width if (p == "count") == rtl else g["x0"], yh + 34 - b, "head", 0, g)
    if prog:
        yp = yh + (64 if hd else 0)
        w = g["x1"] - g["x0"]
        d = ImageDraw.Draw(lay)
        d.rounded_rectangle([g["x0"], yp, g["x1"], yp + 5], 3, fill=lk["soft"] + (90,))
        k = w * (i + 1) / n
        d.rounded_rectangle([g["x1"] - k, yp, g["x1"], yp + 5] if rtl else [g["x0"], yp, g["x0"] + k, yp + 5], 3,
                            fill=lk["accent"] + (255,))
    # question
    if lk.get("under"):
        lk["under"](page, lay, g)
    if g["badge"]:
        lk["badge"](lay, *g["badge"], i, g)
    for j, (m, x, y, b) in enumerate(g["lines"]):
        paint(lay, m, x, y - b, "q", j, g)
    # answers
    lead = _lead_o(q["opts"], g["cap"])
    for k, (x, y, w, h) in enumerate(g["cells"]):
        lk["cell"](lay, x, y, w, h, k, g)
        s, let = g["os"], g["let"]
        ls = g["ols"][k]
        mid = y + h / 2
        lx, ly = (x + w - g["pad"][0] - let if rtl else x + g["pad"][0]), mid - let / 2
        lk["letter"](lay, int(lx), int(ly), let, k, L["letters"][k], g)
        for j, t in enumerate(ls):
            im, b = _fine(t, s, (0, 0, 0), "Bold")
            a = im.getchannel("A")
            bx = a.getbbox()
            a = a.crop((bx[0], 0, bx[2], a.height))
            ox = lx - g["chip"] - a.width if rtl else lx + let + g["chip"]
            yb = mid + (j - (len(ls) - 1) / 2) * s * lead + s * g["cap"] / 2
            paint(lay, a, int(ox), int(yb) - b, "opt", k, g)
    page.alpha_composite(lay)
    # footer: the call where reading starts, the handle at the other end, a hairline between them
    if foot:
        yb = g["y1"] + foot - 6
        size = 34
        while size > 20 and sum(text_width(t, size, "Bold") for t in (cta, handle) if t) > g["x1"] - g["x0"] - 40:
            size -= 1
        ims = [_fine(t, size, (0, 0, 0), "Bold") for t in (cta, handle) if t]
        end = Image.new("RGBA", page.size, (0, 0, 0, 0))
        line = lk["soft"] + (130 if lk.get("rules", True) else 0,)
        d = ImageDraw.Draw(end)
        if len(ims) == 1:
            a, b = ims[0][0].getchannel("A"), ims[0][1]
            x = (W - a.width) // 2
            paint(end, a, x, yb - b, "foot", 0, g)
            d.rectangle([g["x0"], yb - 13, x - 24, yb - 12], fill=line)
            d.rectangle([x + a.width + 24, yb - 13, g["x1"], yb - 12], fill=line)
        else:
            (a, ab), (c, cb) = [(im.getchannel("A"), b) for im, b in ims]
            ax, cx = (g["x1"] - a.width, g["x0"]) if rtl else (g["x0"], g["x1"] - c.width)
            paint(end, a, ax, yb - ab, "foot", 0, g)
            paint(end, c, cx, yb - cb, "foot", 1, g)
            l, r = (cx + c.width, ax) if rtl else (ax + a.width, cx)
            if r - l > 80:
                d.rectangle([l + 24, yb - 13, r - 24, yb - 12], fill=line)
        page.alpha_composite(end)
    return page.convert("RGB")


def _solid(q, opt, head=None, foot=None):
    """Plain ink: colours for the question, the answers (one or a list), the header and the footer."""
    def paint(lay, m, x, y, kind, k, g):
        c = {"q": q, "opt": opt, "head": head or q, "foot": foot or head or q}[kind]
        c = c[k % len(c)] if isinstance(c, list) else c
        _put(lay, _col(m, c), x, y)
    return paint


def _nothing(*a):
    pass


# ---------------------------------------------------------------- Colour Blocks
CB = [(238, 92, 78), (38, 104, 214), (245, 178, 40), (24, 150, 104)]
CB_INK, CB_PAGE = (22, 24, 34), (252, 247, 236)
CB_TXT = [WHITE, WHITE, CB_INK, WHITE]


def _cb_page(g):
    im = Image.new("RGBA", (W, g["H"]), CB_PAGE + (255,))
    d = ImageDraw.Draw(im)
    top = int(g["yo"] - 14)
    for k, (x, y, w, h) in enumerate(g["cells"]):  # each answer's block runs to the page's edges
        r = k // g["cols"]
        l = 0 if x <= g["x0"] + 1 else W // 2
        rr = W if x + w >= g["x1"] - 1 else W // 2
        y0 = top if r == 0 else int(y - g["gc"] / 2)
        y1 = (g["y1"] + 14 if g["foot"] or g["tall"] else g["H"]) if r == g["rows"] - 1 else int(y + h + g["gc"] / 2)
        d.rectangle([l, y0, rr, int(y1)], fill=CB[k] + (255,))
    if g["foot"] or g["tall"]:
        d.rectangle([0, int(g["y1"] + 14), W, g["H"]], fill=CB_INK + (255,))
    return im


def _cb_letter(lay, x, y, s, k, letter, g):
    lay.alpha_composite(_circle(s, CB_TXT[k]), (x, y))
    _letter_in(lay, x, y, s, letter, CB[k] if k != 2 else CB[2], 0.52)


def _cb_badge(lay, x, y, s, i, g):
    lay.alpha_composite(_circle(s, CB[0]), (x, y))
    _num(lay, x, y, s, i, WHITE)


def _num(lay, x, y, s, i, col, k=0.54, room=0.62):
    w = _t(str(i + 1), int(s * k), col).width
    _letter_in(lay, x, y, s, str(i + 1), col, k * min(1, room * s / w))


# ---------------------------------------------------------------- Front Page: newsprint, headline, column rules
FP_PAGE, FP_INK, FP_RED = (240, 234, 220), (26, 24, 24), (178, 28, 32)


@lru_cache(maxsize=4)
def _newsprint(H):
    n = _noise(W, H, 300, 21, 4)
    a = _flat(W, H, FP_PAGE) * (0.965 + 0.06 * n)[..., None] + _fibre(W, 1920)[:H] * 2.4
    return _img(a)


def _fp_page(g):
    im = _newsprint(g["H"]).copy()
    d = ImageDraw.Draw(im)
    ink = FP_INK + (255,)
    for y in (g["top"] - 50, g["y1"] + 12):
        d.rectangle([g["x0"], y, g["x1"], y + 5], fill=ink)
        d.rectangle([g["x0"], y + 10, g["x1"], y + 11], fill=ink)
    y = (g["qy"] + g["yo"]) / 2
    d.rectangle([g["x0"], y - 4, g["x1"], y - 3], fill=ink)
    d.rectangle([g["x0"], y + 1, g["x1"], y + 4], fill=ink)
    for k, (x, yy, w, h) in enumerate(g["cells"]):
        if k // g["cols"] and (g["cols"] == 1 or k % 2 == 0):
            d.rectangle([g["x0"], yy - g["gc"] / 2, g["x1"], yy - g["gc"] / 2 + 1], fill=ink)
    if g["cols"] == 2:
        last = [c for c in g["cells"] if c[2] < g["x1"] - g["x0"] - 2]
        d.rectangle([W // 2 - 1, g["yo"] + 6, W // 2, max(c[1] + c[3] for c in last) - 6], fill=ink)
    return im


@lru_cache(maxsize=2)
def _wear(seed, wear):
    """Printing ink: slightly uneven, with tiny specks where the paper shows."""
    n = _noise(W, 1920, 3, seed, 2) * 0.7 + _noise(W, 1920, 60, seed + 1, 3) * 0.3
    return Image.fromarray((np.clip(1.0 - np.clip(n - 0.55, 0, 1) * wear * 10, 0.70, 1) * 255).astype(np.uint8))


def _press(cols, seed=5, wear=0.16):
    """Ink printed on paper."""
    def paint(lay, m, x, y, kind, k, g):
        c = cols[kind]
        c = c[k % len(c)] if isinstance(c, list) else c
        x, y = int(x), int(y)
        t = Image.new("L", m.size, 255)
        t.paste(_wear(seed, wear).crop((max(0, x), max(0, y), max(0, x) + m.width, max(0, y) + m.height)))
        _put(lay, _col(ImageChops.multiply(m, t), c), x, y)
    return paint


def _fp_letter(lay, x, y, s, k, letter, g):
    lay.alpha_composite(_rrect(s, s, 4, FP_RED), (x, y))
    _letter_in(lay, x, y, s, letter, (250, 244, 232), 0.54)


def _fp_badge(lay, x, y, s, i, g):
    lay.alpha_composite(_rrect(s, s, 4, FP_RED), (x, y))
    _num(lay, x, y, s, i, (250, 244, 232), 0.58)


# ---------------------------------------------------------------- Highlighter: every line under a marker stroke
HL_Y, HL = (255, 232, 62), [(255, 158, 178), (134, 208, 255), (255, 196, 102), (150, 230, 152)]
HL_INK, HL_PAGE = (24, 26, 40), (254, 253, 249)


def _marker(w, h, col, seed):
    """A felt-tip stroke: straight, slightly rough edges, darker where it starts and stops, faint streaks."""
    w, h = int(w), int(h)
    p = 10
    yy, xx = np.mgrid[0:h + 2 * p, 0:w + 2 * p].astype(np.float32)
    rng = np.random.default_rng(seed)
    slope = (xx / w - 0.5) * rng.uniform(-5, 5)
    top = p + slope + (_noise(w + 2 * p, 1, 60, seed, 2)[0] - 0.5) * 7
    low = h + p + slope + (_noise(w + 2 * p, 1, 70, seed + 1, 2)[0] - 0.5) * 7
    side = (_noise(1, h + 2 * p, 9, seed + 2, 2)[:, :1] - 0.5) * 12
    m = np.clip(yy - top, 0, 1) * np.clip(low - yy, 0, 1)
    m *= np.clip(xx - p - side, 0, 1) * np.clip(w + p + side - xx, 0, 1)
    at = np.arange(0, h + 2 * p + 4, 4)
    streak = np.interp(np.arange(h + 2 * p), at, rng.random(len(at)))
    a = 0.86 + 0.14 * streak[:, None]
    ends = np.exp(-np.clip(np.minimum(xx - p, w + p - xx), 0, None) / 9)
    a = np.clip(a + ends * 0.14, 0, 1) * m
    c = np.array(col, np.float32)[None, None] * (1 - 0.07 * ends[..., None])
    return Image.fromarray(np.dstack([np.clip(c, 0, 255), a * 255]).astype(np.uint8)), p


_marker_c = lru_cache(maxsize=48)(_marker)


def _hl_page(g):
    a = _flat(W, g["H"], HL_PAGE) + _fibre(W, 1920)[:g["H"]] * 1.3
    im = _img(a)
    d = ImageDraw.Draw(im)
    for y in range(36, g["H"], 36):  # a dotted notebook page
        for x in range(36, W, 36):
            d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], fill=(206, 212, 224, 255))
    for j, (m, x, y, b) in enumerate(g["lines"]):
        s = g["s"]
        h = s * 0.62
        l, r = x - 16, x + m.width + 16
        im2, p = _marker_c(int(r - l), int(h), HL_Y, 10 + j)
        _put(im, im2, l - p, y - s * g["cap"] * 0.5 - h * 0.40 - p + s * 0.06)
    return im


def _hl_cell(lay, x, y, w, h, k, g):
    im, p = _marker_c(int(w), int(h), HL[k], 60 + k)
    _put(lay, im, x - p, y - p)


def _hl_letter(lay, x, y, s, k, letter, g):
    lay.alpha_composite(_circle(s, HL_INK), (x, y))
    _letter_in(lay, x, y, s, letter, WHITE, 0.52)


def _hl_badge(lay, x, y, s, i, g):
    lay.alpha_composite(_circle(s, HL_INK), (x, y))
    _num(lay, x, y, s, i, HL_Y)


# ---------------------------------------------------------------- Chalkboard: slate, wooden frame, dusty chalk
CH_COL = [(255, 176, 170), (164, 214, 255), (255, 226, 130), (176, 236, 176)]
CH_WHITE, CH_FR = (246, 246, 238), 34


@lru_cache(maxsize=4)
def _slate(H):
    a = _flat(W, H, (38, 66, 58))
    n = _noise(W, H, 420, 5, 4)
    sm = _noise(W, H, 160, 9, 4)
    a = a * (0.84 + 0.30 * n)[..., None] + (np.clip(sm - 0.5, 0, 1) * 46)[..., None]  # wiped chalk
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    wipe = np.sin((xx * 0.5 + yy) / 13 + 6 * n) * np.clip(sm - 0.42, 0, 1) * 9
    a += wipe[..., None]
    f = CH_FR
    im = _grain(a, 3)
    # the frame: four mitred boards of oak
    g = np.asarray(Image.fromarray(_noise(W, 40, 8, 3, 3)).resize((W, H), Image.BICUBIC))
    gv = np.asarray(Image.fromarray(_noise(40, H, 8, 4, 3)).resize((W, H), Image.BICUBIC))
    wood = np.array((158, 104, 58), np.float32)
    side = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy))
    horiz = np.minimum(yy, H - 1 - yy) <= np.minimum(xx, W - 1 - xx)
    tex = np.where(horiz, np.sin(yy * 0.9 + g * 12), np.sin(xx * 0.9 + gv * 12)) * 7
    bev = np.clip(side / f, 0, 1)
    wd = wood[None, None] * (0.78 + 0.34 * np.sin(bev * math.pi))[..., None] + tex[..., None]
    b = np.asarray(im.convert("RGB"), np.float32)
    ins = _soft((side < f).astype(np.float32), 9)
    b *= (1 - 0.55 * ins)[..., None]
    b = np.where((side < f)[..., None], wd, b)
    return _grain(b, 2)


def _ch_page(g):
    im = _slate(g["H"]).copy()
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    y = (g["qy"] + g["yo"]) / 2
    _chalk_line(lay, g["x0"], y, g["x1"], y, CH_WHITE, 5, 1)
    im.alpha_composite(lay)
    return im


@lru_cache(maxsize=2)
def _dust(seed=2):
    n = _noise(W, 1920, 4, seed, 2) * 0.7 + _noise(W, 1920, 26, seed + 3, 2) * 0.3
    return Image.fromarray((np.clip(1.24 - np.clip(n - 0.36, 0, 1) * 1.5, 0.46, 1) * 255).astype(np.uint8))


def _chalk(lay, m, x, y, col):
    x, y = int(x), int(y)
    t = Image.new("L", m.size, 255)
    t.paste(_dust().crop((max(0, x), max(0, y), max(0, x) + m.width, max(0, y) + m.height)))
    halo = m.filter(ImageFilter.GaussianBlur(5))
    _put(lay, _col(halo, col, 0.13), x, y)
    _put(lay, _col(ImageChops.multiply(m, t), col), x, y)


def _chalk_line(lay, x0, y0, x1, y1, col, w, seed):
    p = 14
    W_, H_ = int(abs(x1 - x0)) + 2 * p, int(abs(y1 - y0)) + 2 * p
    rng = np.random.default_rng(seed)
    n = 24
    pts = [(p + (W_ - 2 * p) * t / n + (rng.normal(0, 1.1) if H_ > W_ else 0),
            p + (H_ - 2 * p) * t / n + (rng.normal(0, 1.1) if W_ >= H_ else 0)) for t in range(n + 1)]
    m = _shape(W_, H_, lambda d, s: d.line([(a * s, b * s) for a, b in pts], fill=255, width=int(w * s), joint="curve"))
    _chalk(lay, m, min(x0, x1) - p, min(y0, y1) - p, col)


def _ch_paint(lay, m, x, y, kind, k, g):
    _chalk(lay, m, x, y, CH_COL[k] if kind == "opt" else CH_WHITE)


def _ch_cell(lay, x, y, w, h, k, g):
    if k == 0 and g["cols"] == 2:
        last = [c for c in g["cells"] if c[2] < g["x1"] - g["x0"] - 2]
        _chalk_line(lay, W / 2, g["yo"], W / 2, max(c[1] + c[3] for c in last), CH_WHITE, 4, 7)
    if k // g["cols"] and (g["cols"] == 1 or k % 2 == 0):
        _chalk_line(lay, g["x0"], y - g["gc"] / 2, g["x1"], y - g["gc"] / 2, CH_WHITE, 4, 8 + k)


def _chalk_ring(lay, x, y, s, col, seed):
    def ring(d, q):
        c, pts = s * q / 2, []
        for j in range(72):
            a = j / 63 * 2 * math.pi - 1.1
            rr = c * (0.90 + 0.03 * math.sin(a * 2 + seed) + 0.03 * j / 63) - 2 * q
            pts.append((c + rr * math.cos(a), c + rr * math.sin(a)))
        d.line(pts, fill=255, width=int(max(3.5, s * 0.055) * q), joint="curve")
    _chalk(lay, _shape(s, s, ring), x, y, col)


def _ch_letter(lay, x, y, s, k, letter, g):
    _chalk_ring(lay, x, y, s, CH_COL[k], k)
    a = _t(letter, int(s * 0.48), WHITE).getchannel("A")
    _chalk(lay, a, x + (s - a.width) // 2, y + (s - a.height) // 2, CH_COL[k])


def _ch_badge(lay, x, y, s, i, g):
    _chalk_ring(lay, x, y, s, CH_COL[2], 5)
    k = 0.52
    a = _t(str(i + 1), int(s * k), WHITE).getchannel("A")
    if a.width > s * 0.6:
        a = _t(str(i + 1), int(s * k * s * 0.6 / a.width), WHITE).getchannel("A")
    _chalk(lay, a, x + (s - a.width) // 2, y + (s - a.height) // 2, CH_COL[2])


# ---------------------------------------------------------------- Stone: letters cut into limestone
ST, ST_INK, ST_RED = (226, 209, 178), (66, 40, 20), (142, 44, 28)


@lru_cache(maxsize=4)
def _stone(H):
    n = _noise(W, H, 360, 61, 5)
    bed = _noise(W // 6, H, 70, 62, 4)
    bed = np.asarray(Image.fromarray(bed).resize((W, H), Image.BICUBIC))  # long flat layers
    a = _flat(W, H, ST) * (0.86 + 0.17 * n + 0.13 * bed)[..., None]
    fine = _noise(W, H, 7, 63, 3)
    gy, gx = np.gradient(fine)
    a += ((gx + gy) * 90)[..., None]
    rng = np.random.default_rng(4)
    pit = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(pit)
    for _ in range(420):  # pores
        x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.choice([1, 1.6, 2.6, 4], p=[.5, .3, .15, .05])
        d.ellipse([x - r * 1.5, y - r, x + r * 1.5, y + r], fill=int(rng.uniform(60, 170)))
    p = np.asarray(pit.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
    a *= (1 - 0.34 * p + 0.16 * np.roll(p, (2, 1), (0, 1)))[..., None]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    a *= (1.07 - 0.15 * xx / W - 0.10 * yy / H)[..., None]
    return _grain(a, 3)


def _carve(lay, m, x, y, fill, deep):
    """The mask cut into the stone: painted inside, its upper left wall in shade, the lower right edge lit."""
    p = deep * 3
    big = Image.new("L", (m.width + 2 * p, m.height + 2 * p), 0)
    big.paste(m, (p, p))
    lit = ImageChops.subtract(ImageChops.offset(big, max(1, deep // 2), max(1, deep // 2)), big)
    _put(lay, _col(lit.filter(ImageFilter.GaussianBlur(0.8)), (255, 248, 230), 0.85), x - p, y - p)
    _put(lay, _col(big, fill, 0.90), x - p, y - p)
    out = ImageChops.invert(big)
    sh = ImageChops.offset(out, deep, deep).filter(ImageFilter.GaussianBlur(deep * 0.7))
    _put(lay, _col(ImageChops.multiply(sh, big), (20, 8, 0), 0.72), x - p, y - p)
    glow = ImageChops.multiply(ImageChops.offset(out, -deep, -deep).filter(ImageFilter.GaussianBlur(deep * 0.6)), big)
    _put(lay, _col(glow, (255, 214, 160), 0.24), x - p, y - p)


def _st_paint(lay, m, x, y, kind, k, g):
    if kind in ("head", "foot"):
        _carve(lay, m, x, y, ST_INK, 1)
    else:
        s = g["s"] if kind == "q" else g["os"]
        _carve(lay, m, x, y, ST_INK, max(2, int(s * 0.034)))


def _st_page(g):
    im = _stone(g["H"]).copy()
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    w = int(g["x1"] - g["x0"])
    _carve(lay, Image.new("L", (w, 6), 255), g["x0"], int((g["qy"] + g["yo"]) / 2) - 3, ST_INK, 2)
    im.alpha_composite(lay)
    return im


def _st_cell(lay, x, y, w, h, k, g):
    """A sunk panel: a shallow cut all round."""
    x, y, w, h = int(x), int(y), int(w), int(h)
    m = _rr(w, h, 12)
    inner = Image.new("L", (w, h), 0)
    inner.paste(_rr(w - 8, h - 8, 9), (4, 4))
    _carve(lay, ImageChops.subtract(m, inner), x, y, (150, 116, 78), 2)


def _st_letter(lay, x, y, s, k, letter, g):
    _carve(lay, _disc(s), x, y, ST_RED, 3)
    _letter_in(lay, x, y, s, letter, (250, 232, 200), 0.50)


def _st_badge(lay, x, y, s, i, g):
    _carve(lay, _disc(s), x, y, ST_RED, 4)
    _num(lay, x, y, s, i, (250, 232, 200), 0.50)


# ---------------------------------------------------------------- Manuscript: ruled gold page
MS_PAGE, MS_INK, MS_GOLD, MS_BLUE, MS_RED = (250, 241, 218), (44, 26, 14), (196, 146, 52), (28, 66, 128), (166, 38, 34)


@lru_cache(maxsize=4)
def _vellum(H):
    n = _noise(W, H, 340, 71, 5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ed = np.clip(np.maximum(np.abs(xx - W / 2) / (W / 2), np.abs(yy - H / 2) / (H / 2)) - 0.7, 0, 1) / 0.3
    a = _flat(W, H, MS_PAGE) * (1.02 - 0.10 * np.clip(n - 0.35, 0, 1) - 0.12 * ed ** 2)[..., None]
    im = _img(a + _fibre(W, 1920)[:H] * 1.6)
    d = ImageDraw.Draw(im)
    for o, w_, c in ((24, 10, MS_GOLD), (40, 3, MS_BLUE), (49, 2, MS_RED)):  # the ruled frame
        d.rectangle([o, o, W - 1 - o, H - 1 - o], outline=c + (255,), width=w_)
    return im


def _rosette(s, core_col, seed=0):
    """An illuminated roundel: gold petals round a coloured centre."""
    def petals(d, q):
        c = s * q / 2
        for j in range(12):
            a = j * math.pi / 6
            r = c * 0.24
            x, y = c + c * 0.72 * math.cos(a), c + c * 0.72 * math.sin(a)
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        d.ellipse([c * 0.2, c * 0.2, c * 1.8, c * 1.8], fill=255)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    im.alpha_composite(_col(_shape(s, s, petals), MS_GOLD))
    e = int(s * 0.76)
    im.alpha_composite(_circle(e, core_col), ((s - e) // 2, (s - e) // 2))
    return im


def _ms_page(g):
    im = _vellum(g["H"]).copy()
    d = ImageDraw.Draw(im)
    y = (g["qy"] + g["yo"]) / 2
    d.rectangle([50, y - 7, W - 51, y + 7], fill=MS_GOLD + (255,))
    d.rectangle([50, y - 12, W - 51, y - 11], fill=MS_BLUE + (255,))
    d.rectangle([50, y + 11, W - 51, y + 12], fill=MS_BLUE + (255,))
    for x in range(108, W - 60, 72):
        d.polygon([(x - 9, y), (x, y - 5), (x + 9, y), (x, y + 5)], fill=MS_BLUE + (255,))
    for k, (x, yy, w, h) in enumerate(g["cells"]):
        if k // g["cols"] and (g["cols"] == 1 or k % 2 == 0):
            d.rectangle([g["x0"], yy - g["gc"] / 2 - 1, g["x1"], yy - g["gc"] / 2], fill=MS_GOLD + (255,))
    if g["cols"] == 2:
        last = [c for c in g["cells"] if c[2] < g["x1"] - g["x0"] - 2]
        d.rectangle([W // 2 - 1, g["yo"] + 2, W // 2, max(c[1] + c[3] for c in last)], fill=MS_GOLD + (255,))
    return im


def _ms_letter(lay, x, y, s, k, letter, g):
    e = int(s * 1.12)
    o = (e - s) // 2
    _put(lay, _rosette(e, (MS_BLUE, MS_RED)[(k + k // 2) % 2]), x - o, y - o)
    _letter_in(lay, x, y, s, letter, (255, 244, 216), 0.46)


def _ms_badge(lay, x, y, s, i, g):
    _put(lay, _rosette(s, MS_BLUE), x, y)
    _num(lay, x, y, s, i, (255, 244, 216), 0.44, 0.54)


# ---------------------------------------------------------------- Colour Wash: the whole page in watercolour
CW = [(240, 128, 116), (104, 164, 224), (240, 186, 84), (120, 188, 140)]
CW_INK = [(128, 20, 26), (12, 50, 114), (104, 54, 0), (8, 72, 42)]
CW_DEEP, CW_PAGE = (30, 52, 104), (252, 250, 245)


@lru_cache(maxsize=24)
def _wash_c(w, h, col, seed, dens, r=None):
    return _wash(w, h, col, seed, False, dens, 1.0, r)


def _cw_page(g):
    n = _noise(W, g["H"], 6, 5, 2)
    gy, gx = np.gradient(n)
    im = _img(_flat(W, g["H"], CW_PAGE) + ((gx + gy) * 24)[..., None])
    m = 30  # paper left white round the paint
    top = 30 if not g["tall"] else 90
    im2, p = _wash_c(W - 2 * m, int(g["qy"] + g["yo"]) // 2 - 6 - top, CW_DEEP, 401, 1.25, 34)
    _put(im, im2, m - p, top - p)
    for k, (x, y, w, h) in enumerate(g["cells"]):
        l = m if x <= g["x0"] + 1 else x - 2
        r = W - m if x + w >= g["x1"] - 1 else x + w + 2
        im2, p = _wash_c(int(r - l), int(h), _mix(CW[k], WHITE, 0.10), 410 + 7 * k, 0.80, 40)
        _put(im, im2, l - p, y - p)
    return im


def _cw_letter(lay, x, y, s, k, letter, g):
    im, p = _wash_c(s, s, CW_INK[k], 440 + k, 1.25)
    _put(lay, im, x - p, y - p)
    _letter_in(lay, x, y, s, letter, WHITE, 0.52)


def _cw_badge(lay, x, y, s, i, g):
    im, p = _wash_c(s, s, (244, 196, 92), 450, 1.3)
    _put(lay, im, x - p, y - p)
    _num(lay, x, y, s, i, CW_DEEP, 0.52)


# ---------------------------------------------------------------- Letterpress: a wood-type poster, each line its size
LP_PAGE, LP_INK, LP_RED = (243, 232, 206), (30, 26, 26), (190, 44, 34)


def _lp_page(g):
    n = _noise(W, g["H"], 300, 81, 4)
    im = _img(_flat(W, g["H"], LP_PAGE) * (0.955 + 0.07 * n)[..., None] + _fibre(W, 1920)[:g["H"]] * 2.6)
    d = ImageDraw.Draw(im)
    for o, w_ in ((28, 7), (42, 2)):
        d.rectangle([o, o, W - 1 - o, g["H"] - 1 - o], outline=LP_INK + (255,), width=w_)
    y = (g["qy"] + g["yo"]) / 2
    for sg in (-1, 1):  # an ornament between question and answers
        x = W / 2 + sg * 44
        e = g["x1"] if sg > 0 else g["x0"]
        d.rectangle([min(x, e), y - 4, max(x, e), y + 3], fill=LP_INK + (255,))
        d.rectangle([min(x, e), y + 7, max(x, e), y + 8], fill=LP_INK + (255,))
    pts = [(W / 2 + (22 if j % 2 == 0 else 9) * math.cos(j * math.pi / 5 - math.pi / 2),
            y + 1 + (22 if j % 2 == 0 else 9) * math.sin(j * math.pi / 5 - math.pi / 2)) for j in range(10)]
    d.polygon(pts, fill=LP_RED + (255,))
    for k, (x, yy, w, h) in enumerate(g["cells"]):
        if k // g["cols"] and (g["cols"] == 1 or k % 2 == 0):
            d.rectangle([g["x0"], yy - g["gc"] / 2, g["x1"], yy - g["gc"] / 2 + 1], fill=LP_INK + (255,))
    if g["cols"] == 2:
        last = [c for c in g["cells"] if c[2] < g["x1"] - g["x0"] - 2]
        d.rectangle([W // 2 - 1, g["yo"], W // 2, max(c[1] + c[3] for c in last)], fill=LP_INK + (255,))
    return im


def _lp_letter(lay, x, y, s, k, letter, g):
    lay.alpha_composite(_circle(s, LP_INK), (x, y))
    _letter_in(lay, x, y, s, letter, LP_PAGE, 0.52)


def _lp_badge(lay, x, y, s, i, g):
    lay.alpha_composite(_circle(s, LP_RED), (x, y))
    _num(lay, x, y, s, i, LP_PAGE)


LOOKS = {
    "blocks": dict(font="Alexandria", margin=(64, 60, 24), gap=62, cells=4, gx=72, pad=(0, 22), page=_cb_page,
                   paint=_solid(CB_INK, CB_TXT, foot=CB_PAGE), cell=_nothing, letter=_cb_letter, badge=_cb_badge,
                   soft=(150, 146, 140), accent=CB[0]),
    "frontpage": dict(font="NotoNaskhArabic", margin=(64, 108, 44), gap=56, cells=16, gx=56, pad=(0, 14), page=_fp_page,
                      paint=_press(dict(q=FP_INK, opt=FP_INK, head=FP_INK, foot=FP_INK)), cell=_nothing,
                      letter=_fp_letter, badge=_fp_badge, soft=(110, 104, 96), accent=FP_RED, lead=1.36, rules=False,
                      bare=36),
    "highlight": dict(font="Cairo", margin=(76, 74, 56), gap=52, cells=26, pad=(24, 18), page=_hl_page,
                      paint=_solid(HL_INK, HL_INK), cell=_hl_cell, letter=_hl_letter, badge=_hl_badge,
                      soft=(120, 126, 142), accent=(236, 92, 122), lead=1.36),
    "chalk": dict(font="Marhey", margin=(80, 84, 72), gap=52, cells=28, gx=56, pad=(0, 12), page=_ch_page,
                  paint=_ch_paint, cell=_ch_cell, letter=_ch_letter, badge=_ch_badge, soft=(190, 204, 196),
                  accent=CH_COL[2]),
    "stone": dict(font="NotoKufiArabic", margin=(68, 72, 54), gap=64, cells=22, pad=(24, 18), page=_st_page,
                  paint=_st_paint, cell=_st_cell, letter=_st_letter, badge=_st_badge, soft=(120, 88, 56),
                  accent=ST_RED, lead=1.40),
    "manuscript": dict(font="Amiri", margin=(88, 88, 78), gap=70, cells=20, gx=56, pad=(0, 10), page=_ms_page,
                       paint=_solid(MS_INK, MS_INK), cell=_nothing, letter=_ms_letter, badge=_ms_badge,
                       soft=(150, 112, 60), accent=MS_RED, lead=1.40),
    "wash": dict(font="Tajawal", margin=(76, 78, 42), gap=74, cells=22, pad=(26, 20), page=_cw_page,
                 paint=_solid((255, 252, 244), CW_INK, foot=CW_DEEP), cell=_nothing, letter=_cw_letter, badge=_cw_badge,
                 soft=(120, 134, 166), accent=(244, 196, 92), chip=34),
    "letterpress": dict(font="Lalezar", margin=(76, 78, 70), gap=66, cells=18, gx=56, pad=(0, 12), page=_lp_page,
                        paint=_press(dict(q=[LP_INK, LP_RED], opt=LP_INK, head=LP_INK, foot=LP_INK), 15, 0.2),
                        cell=_nothing, letter=_lp_letter, badge=_lp_badge, soft=(120, 104, 84), accent=LP_RED,
                        grow=1.30, loose=0.5, poster=True),
}
