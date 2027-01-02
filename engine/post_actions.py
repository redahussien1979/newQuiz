"""🎬 Videos with my voice: what happens to the text that is being read — pulse, grow, spotlight, marker, colour.

The page stands still; only the text whose voice is heard moves, from the first to the last sound of its clip (`reads`
from post_video._schedule). `cut` takes every text off the page exactly: word_posts draws the page once without its texts
and twice with them in two opposite flat colours — the difference is each text's true transparency, whatever lies under
it (paper, highlighter, brush stroke, chat bubble). At rest the page is the picture itself, pixel for pixel."""
import math

import numpy as np
from PIL import Image, ImageFilter

from . import word_posts as wp

ACTIONS = [("Pulse the text being read", "pulse"), ("Grow the text being read", "grow"),
           ("Spotlight: the other texts fade", "spot"), ("Marker follows the voice", "marker"),
           ("Colour follows the voice", "colour")]
S = wp.S
ROOM = 36       # px around a text that it may grow into
BEAT = 0.75     # s: one pulse (always a whole number of them: the last one ends with the voice)
DIM = 0.28      # what is left of the other texts in the spotlight
LEAD, TAIL = 0.22, 0.35  # s: the light moves on / the marker and the colour leave, after the last sound
_TIGHT = {"chat", "brush", "pill", "document", "skycards"}  # white type on a colour, text in a box: it grows less


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def lines(rows):
    """Text lines inside an area: [(y0, y1)] covering all its rows. Dots and vowel marks stay with their line."""
    ys = np.flatnonzero(rows)
    cuts = np.flatnonzero(np.diff(ys) > 4)
    segs = [[int(ys[a]), int(ys[b]) + 1] for a, b in zip([0, *(cuts + 1)], [*cuts, len(ys) - 1])]
    tall = max(b - a for a, b in segs)
    big = [s for s in segs if s[1] - s[0] >= 0.45 * tall]
    for a, b in segs:  # a small piece (dots, a comma) belongs to the nearest line
        if b - a < 0.45 * tall:
            near = min(big, key=lambda s: max(s[0] - b, a - s[1]))
            near[0], near[1] = min(near[0], a), max(near[1], b)
    big.sort()
    mids = [0] + [(big[k][1] + big[k + 1][0]) // 2 for k in range(len(big) - 1)] + [len(rows)]
    return [(mids[k], mids[k + 1]) for k in range(len(big))]


# ---------------------------------------------------------------- the texts, taken off the page
class _Text:
    """One text (a word with its IPA, its English meaning, its Arabic) and the room around it: `a` its transparency,
    `p` its colour x a, `mine` where it is, `core` its letters without the IPA. box = (rows, columns) on the page."""

    def __init__(self, full, blank, pieces):
        high = len(full)
        core = np.zeros((high, S), bool)
        alpha = np.zeros((high, S), np.float32)
        mine = np.zeros((high, S), bool)
        for a, sure, other, is_core in pieces:
            near = np.asarray(Image.fromarray(sure).convert("L").filter(ImageFilter.MaxFilter(5))) > 0
            near &= ~other
            alpha[near] = a[near]
            mine |= near
            if is_core:
                core |= sure
        rows, cols = np.flatnonzero(mine.any(axis=1)), np.flatnonzero(mine.any(axis=0))
        y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
        self.w, self.h = int(x1 - x0), int(y1 - y0)
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.edge = int(min(x0, S - x1, y0, high - y1))
        self.box = (slice(max(0, y0 - ROOM), min(high, y1 + ROOM)), slice(max(0, x0 - ROOM), min(S, x1 + ROOM)))
        self.cx -= self.box[1].start
        self.cy -= self.box[0].start
        self.mine, self.core = mine[self.box], core[self.box]
        self.a = alpha[self.box]
        self.under = blank[self.box].astype(np.float32)
        self.p = (full[self.box].astype(np.float32) - self.under * (1 - self.a[..., None])) * self.mine[..., None]
        solid = self.core & (self.a > 0.95)
        solid = solid if solid.any() else self.mine
        self.col = tuple(int(x) for x in np.median(full[self.box][solid], axis=0))
        self.bg = tuple(int(x) for x in np.median(blank[self.box][self.mine], axis=0))


def cut(page, draw, full):
    """Every text of the page: {(word index, "en" / "def" / "ar"): _Text}. draw(ink) -> the page with word_posts'
    `ink`, as an array."""
    keys = [(j, p) for j, w in enumerate(page["words"])
            for p in ("en", *(("ipa",) if w.get("ipa") else ()), *(("def",) if w.get("def") else ()), "ar")]
    blank = draw(dict.fromkeys(keys))
    pieces = {}
    for k in range(0, len(keys), 8):  # 8 texts at a time: each has its own corner of the colour cube
        part = keys[k:k + 8]
        cols = [tuple(255 * (i >> b & 1) for b in range(3)) for i in range(len(part))]
        d = (draw(dict(zip(part, cols))).astype(np.int16)
             - draw({key: tuple(255 - c for c in col) for key, col in zip(part, cols)}))
        alpha = np.abs(d).max(axis=2).astype(np.float32) / 255
        which = (d[..., 0] > 0) + 2 * (d[..., 1] > 0) + 4 * (d[..., 2] > 0)
        sure = alpha > 0.06
        for i, (j, p) in enumerate(part):
            m = sure & (which == i)
            if m.any():
                pieces.setdefault((j, "en" if p == "ipa" else p), []).append((alpha, m, sure & ~m, p != "ipa"))
    # the word and its IPA are one text: neither is "the other" for the other
    for key, ps in pieces.items():
        if len(ps) == 2:
            a, b = ps
            pieces[key] = [(a[0], a[1], a[2] & ~b[1], a[3]), (b[0], b[1], b[2] & ~a[1], b[3])]
    return {key: _Text(full, blank, ps) for key, ps in pieces.items()}


# ---------------------------------------------------------------- following the voice inside a text
def _shown_words(w, part):
    """The words of a text as they stand on the page, in reading order."""
    if part == "ar":
        return " ".join(w.get("alts") or [w["ar"]]).split()
    return str(w["en"] if part == "en" else w.get("def") or "").split()


def _word_boxes(ink, rows, n, rtl):
    """[(line, x from, x to)] of the n words of a text, in reading order and measured from the line's start: the widest
    gaps are the spaces. None when they do not stand out clearly (the voice is then followed evenly)."""
    runs, gaps = [], []
    for k, (a, b) in enumerate(rows):
        xs = np.flatnonzero(ink[a:b].any(axis=0))
        if not len(xs):
            return None
        cuts = np.flatnonzero(np.diff(xs) > 1)
        rs = [(int(xs[i]), int(xs[j]) + 1) for i, j in zip([0, *(cuts + 1)], [*cuts, len(xs) - 1])]
        runs.append(rs)
        gaps += [(rs[i + 1][0] - rs[i][1], k, i) for i in range(len(rs) - 1)]
    need = n - len(rows)
    if need < 0 or need > len(gaps):
        return None
    gaps.sort(reverse=True)
    if 0 < need < len(gaps) and gaps[need - 1][0] < 1.25 * gaps[need][0]:
        return None
    spaces = {(k, i) for _, k, i in gaps[:need]}
    out = []
    for k, rs in enumerate(runs):
        left, right = rs[0][0], rs[-1][1]
        words, start = [], left
        for i, (_, x1) in enumerate(rs):
            if (k, i) in spaces or i == len(rs) - 1:
                words.append((start, x1))
                start = rs[i + 1][0] if i + 1 < len(rs) else x1
        words = [(right - b, right - a) for a, b in reversed(words)] if rtl else [(a - left, b - left) for a, b in words]
        out += [(k, a, b) for a, b in words]
    return out


class _Path:
    """Where the voice is in a text at time t: `mask(t)` = 1 where it has been read, 0 where not yet. With ElevenLabs'
    times of the words it stands on the word being said; without them it moves evenly through the sounds (it waits in
    the pauses)."""
    SOFT = 10.0

    def __init__(self, text, w, part, read):
        ink = text.core & (text.a > 0.3)
        rtl = part == "ar"
        rows = lines(ink.any(axis=1))
        n = len(_shown_words(w, part))
        times = read.get("times")
        boxes = None
        if times and len(times) == n:
            alts = w.get("alts") or [] if rtl else []
            if len(alts) > 1 and len(rows) == 1:  # several meanings on one line, a bar between them
                boxes = _word_boxes(ink, rows, n + len(alts) - 1, rtl)
                bars, k = [], -1
                for a in alts[:-1]:
                    k += len(a.split()) + 1
                    bars.append(k)
                if boxes and all(boxes[i][2] - boxes[i][1] < 0.2 * (rows[0][1] - rows[0][0]) for i in bars):
                    boxes = [b for i, b in enumerate(boxes) if i not in bars]
                else:
                    boxes = None
            boxes = boxes or _word_boxes(ink, rows, n, rtl)
        self.exact = bool(boxes)
        self.shape = ink.shape
        self.lines = []  # (rows, distance of every column from the line's start, times, distances)
        spans = []
        for a, b in rows:
            xs = np.flatnonzero(ink[a:b].any(axis=0))
            spans.append((int(xs[0]), int(xs[-1]) + 1))
        total, done = float(sum(b - a for a, b in spans)), 0.0
        col = np.arange(ink.shape[1], dtype=np.float32) + 0.5
        for k, ((a, b), (x0, x1)) in enumerate(zip(rows, spans)):
            wide = x1 - x0
            if boxes:
                mine = [(t, box) for t, box in zip(times, boxes) if box[0] == k]
                ts = [x for (s, e), _ in mine for x in (s, max(e, s + 0.04))]
                ds = [float(x) for _, (_, p, q) in mine for x in (p, q)]
            else:
                grid, share = read["grid"], read["share"]
                ts, ds = list(grid), list(np.clip(share * total - done, 0, wide))
            done += wide
            ts = np.maximum.accumulate(np.array(ts, np.float64))
            self.lines.append((slice(a, b), (x1 - col) if rtl else (col - x0), ts, np.array(ds, np.float64), wide))

    def mask(self, t):
        m = np.zeros(self.shape, np.float32)
        for rows, dist, ts, ds, wide in self.lines:
            x = float(np.interp(t, ts, ds))
            if t < ts[0]:
                continue
            x = wide + self.SOFT + ROOM if x >= wide - 0.01 else x  # the line is read: all of it
            m[rows] = np.clip((x - dist) / self.SOFT + 0.5, 0, 1)
        return m


_RED, _BLUE, _YELLOW, _GREEN = (212, 24, 36), (16, 88, 204), (255, 220, 50), (0, 122, 80)


def _accent(col, bg):
    """The colour a text takes while it is read: clearly another one than its own, easy to read on what is under it."""
    far = lambda c: math.dist(c, col)  # noqa: E731
    good = [c for c in (_RED, _BLUE, _YELLOW, _GREEN) if wp._contrast(c, bg) >= 3.2 and far(c) >= 140]
    return good[0] if good else max((_RED, _BLUE, _YELLOW, _GREEN), key=lambda c: wp._contrast(c, bg))


def _marker(text):
    """The marker's ink: one that shows on what is under the text (a yellow one not on a yellow highlighter)."""
    if wp._lum(text.col) > 0.55:  # light letters on a colour: a darker band of it keeps them readable
        return np.array(text.bg, np.float32) * 0.55
    under = text.under[text.mine]

    def shows(c):
        return float(np.percentile(np.abs(under - np.array(c, np.float32)).max(axis=1), 20))
    inks = [(255, 226, 84), (150, 214, 255), (255, 178, 200), (168, 232, 180)]
    return np.array(next((c for c in inks if shows(c) >= 70), max(inks, key=shows)), np.float32)


# ---------------------------------------------------------------- the action
class Action:
    """The page at time t while its texts are read. reads = [dict(key, s, e, …)] in order, see post_video._schedule."""

    def __init__(self, kind, page, look, reads, full, draw):
        self.kind, self.page, self.reads, self.full = kind, page, reads, full
        self.texts = cut(page, draw, full)
        self.tight = (look.get("style") in _TIGHT or look.get("hl") == "pill" and look.get("style") in ("torn", "clouds"))
        self.paths, self.inks, self.bands = {}, {}, {}

    @staticmethod
    def busy(kind, reads, t):
        """Does anything move at t? (Known without drawing anything.)"""
        if not reads:
            return False
        if kind == "spot":
            return reads[0]["s"] - LEAD < t < reads[-1]["e"] + TAIL
        tail = TAIL if kind in ("marker", "colour") else 0.17 if kind == "grow" else 0.0
        return any(r["s"] < t < r["e"] + tail for r in reads)

    def _size(self, text):
        """How much bigger a text may get: never past the page or the box it stands in."""
        px = min(13 if self.tight else 28, max(4, text.edge - 8))
        return min(0.13, 2 * px / text.w)

    def _scale(self, r, t, text):
        d = r["e"] - r["s"]
        if self.kind == "pulse":
            if not r["s"] < t < r["e"]:
                return 1.0
            beats = max(1, round(d / BEAT))
            return 1 + self._size(text) * math.sin(math.pi * beats * (t - r["s"]) / d) ** 2
        ramp = min(0.2, 0.35 * d)
        return 1 + self._size(text) * smooth((t - r["s"]) / ramp) * smooth((r["e"] + 0.17 - t) / 0.22)

    def frame(self, t):
        pic = self.full.copy()
        if self.kind == "spot":
            self._spot(pic, t)
            return pic
        for r in self.reads:
            text = self.texts.get(r["key"])
            if text is None or not r["s"] < t < r["e"] + TAIL:
                continue
            if self.kind in ("pulse", "grow"):
                k = self._scale(r, t, text)
                if k > 1.0001:
                    self._lay(pic, text, *self._bigger(text, k))
            else:
                self._follow(pic, text, r, t)
        return pic

    def _spot(self, pic, t):
        """All the light on the text being read: the others step back, and come back when the page has been read."""
        reads = self.reads
        dark = smooth((t - reads[0]["s"] + LEAD) / LEAD) * smooth((reads[-1]["e"] + TAIL - t) / TAIL)
        light = {}
        for i, r in enumerate(reads):  # the light leaves a text while it goes to the next one
            on = smooth((t - r["s"] + LEAD) / LEAD)
            off = smooth((t - reads[i + 1]["s"] + LEAD) / LEAD) if i + 1 < len(reads) else 0.0
            light[r["key"]] = max(light.get(r["key"], 0.0), on * (1 - off))
        order = sorted(self.texts, key=lambda k: light.get(k, 0.0))  # the lit text last: over the others
        for key in order:
            text, on = self.texts[key], light.get(key, 0.0)
            fade = 1 - (1 - DIM) * dark * (1 - on)
            k = 1 + 0.6 * self._size(text) * on * dark
            a, p = self._bigger(text, k) if k > 1.0001 else (text.a, text.p)
            if fade < 0.999 or k > 1.0001:
                self._lay(pic, text, a * fade, p * fade)

    def _follow(self, pic, text, r, t):
        """Marker / colour: the part that has been read."""
        key, way = r["key"], (r["key"], r["s"])  # a text that is read twice has a path for each time
        if way not in self.paths:
            self.paths[way] = _Path(text, self.page["words"][key[0]], key[1], r)
            self.inks[key] = (np.array(_accent(text.col, text.bg), np.float32) if self.kind == "colour"
                              else _marker(text))
            if self.kind == "marker":
                self.bands[key] = self._band(text, self.paths[way])
        m = self.paths[way].mask(t) * smooth((r["e"] + TAIL - t) / TAIL)
        if self.kind == "colour":
            m = (m * text.core)[..., None]
            self._lay(pic, text, text.a, text.p + (text.a[..., None] * self.inks[key] - text.p) * m)
        else:
            m = (m * self.bands[key])[..., None]
            self._lay(pic, text, text.a, text.p, under=lambda u: u + (self.inks[key] - u) * 0.88 * m)

    @staticmethod
    def _band(text, path):
        """The marker's strokes: one rounded band behind every line."""
        out = np.zeros(path.shape, np.float32)
        ink = text.core & (text.a > 0.3)
        for rows, *_ in path.lines:
            part = ink[rows]
            ys, xs = np.flatnonzero(part.any(axis=1)), np.flatnonzero(part.any(axis=0))
            y0, y1 = max(0, rows.start + int(ys[0]) - 6), min(out.shape[0], rows.start + int(ys[-1]) + 7)
            x0, x1 = max(0, int(xs[0]) - 10), min(out.shape[1], int(xs[-1]) + 11)
            m = np.asarray(wp._round_mask(x1 - x0, y1 - y0, min(12, (y1 - y0) // 3)), np.float32) / 255
            out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], m[:y1 - y0, :x1 - x0])
        # the lines' masks are cut half-way between two lines: the bands are too, so they never overlap
        return out

    @staticmethod
    def _bigger(text, k):
        """(transparency, colour x transparency) of the text k times as big about its middle."""
        h, w = text.a.shape
        m = (1 / k, 0, text.cx - text.cx / k, 0, 1 / k, text.cy - text.cy / k)

        def scaled(x):
            return np.asarray(Image.fromarray(x).transform((w, h), Image.AFFINE, m, Image.BICUBIC))
        return np.clip(scaled(text.a), 0, 1), np.stack([scaled(text.p[..., c]) for c in range(3)], axis=2)

    @staticmethod
    def _lay(pic, text, a, p, under=None):
        """Take the text off the page and put it back changed."""
        now = pic[text.box].astype(np.float32)
        base = np.where(text.mine[..., None], text.under, now)
        if under is not None:
            base = under(base)
        pic[text.box] = np.clip(base * (1 - a[..., None]) + p + 0.5, 0, 255).astype(np.uint8)
