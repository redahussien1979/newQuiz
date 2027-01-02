"""🖼️ Image posts -> 🎬 videos: the very same pictures (word_posts.post), read by the voice.

Two kinds of movement (`MOTIONS`): the page is written in while it is read ("write"), or the page stands still and
something happens to the text being read (`post_actions`: pulse, grow, spotlight …; "still" = nothing at all).

"write": every post starts as its empty page (title, numbers, rules). Each word then arrives while it is read: the word,
its mark (highlighter, brush, glow …), the English meaning, the Arabic (right to left). `_Scene` asks word_posts
for the same picture with the parts that are still to come left out (`hide=`), so the last frame IS the picture, in
every design; between two of them only the part that changed is animated.

`_schedule` is the clock of a page: the voice, what is read from when to when (to 1/100 s, from the sound itself) and
the page's end = the end of its voice + `stay` seconds. Then `page_moves` takes over to the next page.

`make_video(posts, out, look, opts)`: posts = [(page, voices, number, how many)], voices = one entry per word.
Fast: a frame is only drawn while something moves, everything else is the same bytes again."""
import json
import math
import os
import re
import subprocess
import threading
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

from . import page_moves
from . import word_posts as wp
from .audio import MOODS, SR, Mixer, load_audio
from .core import _abort, check_stop, ffmpeg_exe
from .post_actions import ACTIONS, Action, lines as _lines
from .post_voices import HEARD

FPS = 30
S = wp.S
SIZES = [("Square 1080×1080", "square"), ("Portrait 1080×1350", "portrait"), ("Vertical 1080×1920", "vertical")]
HEIGHTS = {"square": 1080, "portrait": 1350, "vertical": 1920}
CLEAR = {1920: (170, 300)}  # px over / under the page that stay empty: a reel's own buttons and caption lie there
MOTIONS = ACTIONS + [("Written in with the voice", "write"), ("Nothing: still picture + voice", "still")]
REPEATS = [("Once", "1"), ("Every word twice", "2"), ("Every word 3 times", "3"), ("The whole page twice", "page")]
MUSIC = ["None"] + [m for m in MOODS if m != "None"]
MIN_LEN = 3.2  # s: Reels / Shorts refuse shorter videos
BEFORE = 0.3   # s: a page is fully there before its voice starts
GAP = 0.5      # s: between the word and its meaning, from the last sound of one to the first sound of the other
LEAD, TAIL = 0.04, 0.16  # s: what `load_clip` leaves before the first and after the last sound of every clip

_MARK_FIRST = {"brush", "tape", "soft"}             # the word is written on its mark …
_HL_FIRST = {"glow", "pill"}                        # … (Torn paper / Clouds: these highlights); else the mark comes after
_SOFT_MARKS = {"soft", "cm_pastel"}                 # marks that fade in (and those two); the others are drawn


# ---------------------------------------------------------------- what moves: the parts of every word
def _order(page, look):
    """([(word index, part)] in the order they are drawn, mark first?) — part = "en", "mark", "def", "glow", "ar"."""
    style, hl = look.get("style"), look.get("hl") or "glow"
    first = style in _MARK_FIRST or str(style).startswith("cm_") or (style in ("torn", "clouds") and hl in _HL_FIRST)
    return [(j, part) for j, w in enumerate(page["words"])
            for part in (("mark", "en") if first else ("en", "mark")) + (("def",) if w.get("def") else ())
            + (("glow", "ar") if style == "torn" else ("ar",))], first


def _page(height):
    """The height the words are laid out in, in a video `height` px high."""
    return height - sum(CLEAR.get(height, (0, 0)))


def _picture(page, look, n, of, height, hide=None, memo=None, ink=None):
    return np.asarray(wp.post(page, look.get("style"), look.get("palette"), look.get("handle"), n, of,
                              look.get("fonts", 0), look.get("layout", "side"), look.get("en_font", ""),
                              look.get("ar_font", ""), look.get("hl") or "glow", hide=hide, memo=memo,
                              ink=ink, height=_page(height)))


class _Change:
    """What one part adds to the page: the area it changes, drawn in by p = 0 … 1."""

    def __init__(self, a, b, part, look):
        style = look.get("style")
        size = np.abs(a.astype(np.int16) - b).max(axis=2)
        diff = size > 2
        rows, cols = diff.any(axis=1), diff.any(axis=0)
        self.empty = not rows.any()
        if self.empty:
            return
        y0, y1 = int(rows.argmax()), len(rows) - int(rows[::-1].argmax())
        x0, x1 = int(cols.argmax()), S - int(cols[::-1].argmax())
        self.box = (slice(y0, y1), slice(x0, x1))
        self.w, self.h = x1 - x0, y1 - y0
        self.b = b[self.box].astype(np.float32)
        self.add = self.b - a[self.box]  # laid over what is there: a mark still being drawn under it stays as it is
        self.rtl = part == "ar"
        soft = style in _SOFT_MARKS or (style in ("torn", "clouds") and (look.get("hl") or "glow") in _HL_FIRST)
        self.kind = ("rise" if style == "chat" and part != "def" else
                     "fade" if part == "glow" or part == "mark" and soft else "wipe")
        d = size[self.box] > max(2, 0.4 * size.max())  # the letters themselves, not a soft edge around them
        self.parts = []  # the lines, one written after the other: (rows, start, end, first column, width)
        if self.kind == "wipe":
            lines = _lines(d.any(axis=1)) if part != "mark" else [(0, self.h)]
            spans = []
            for a_, b_ in lines:
                xs = np.flatnonzero(d[a_:b_].any(axis=0))
                spans.append((int(xs[0]), int(xs[-1]) + 1) if len(xs) else (0, 1))
            total = float(sum(e - s for s, e in spans))
            t = 0.0
            for (a_, b_), (s, e) in zip(lines, spans):
                self.parts.append((slice(a_, b_), t, t + (e - s) / total, s, e - s))
                t += (e - s) / total

    def paint(self, frame, p):
        """Draw the change at progress p over `frame` (in place)."""
        under = frame[self.box].astype(np.float32)
        if self.kind == "wipe":
            m = np.zeros((self.h, self.w), np.float32)
            xs = np.arange(self.w, dtype=np.float32)
            for rows, t0, t1, x, w in self.parts:
                soft = min(90.0, 0.35 * w + 12)
                q = min(1.0, max(0.0, (p - t0) / max(1e-6, t1 - t0)))
                reach = q * (w + soft)
                dist = (x + w - xs) if self.rtl else (xs - x)
                m[rows] = np.clip((reach - dist) / soft, 0, 1) if q < 1 else 1.0
            out = under + self.add * m[..., None]
        else:
            e = 1 - (1 - p) ** 3
            out = under + self.add * e
            dy = int(round((1 - e) * 26)) if self.kind == "rise" else 0
            if 0 < dy < self.h:  # a chat bubble comes up into its place
                out = under + (np.concatenate([under[:dy], self.b[:self.h - dy]]) - under) * e
        frame[self.box] = np.clip(out + 0.5, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- the voice
def _spoken(x):
    """True where something is said, for every 1/100 s of a sound."""
    mono = np.abs(x).mean(axis=1)
    hop = SR // 100
    n = len(mono) // hop
    lev = mono[:n * hop].reshape(n, hop).mean(axis=1)
    return lev > max(1e-4, 0.03 * np.percentile(lev, 98)) if n else np.zeros(0, bool)


def _parts(on, pause):
    """[(start, end)] seconds of the spoken parts: silences longer than `pause` split them."""
    at = np.flatnonzero(on)
    if not len(at):
        return [(0.0, max(0.1, len(on) / 100))]
    cuts = np.flatnonzero(np.diff(at) > pause * 100)
    segs = [(at[a] / 100, (at[b] + 1) / 100) for a, b in zip([0, *(cuts + 1)], [*cuts, len(at) - 1])]
    return [p for p in segs if p[1] - p[0] > 0.06] or [(segs[0][0], segs[-1][1])]


def _extra(parts, n):
    """The last part is not speech but the beginning of a text that never comes: a short sound after a silence, still
    going on when the recording stops. (ElevenLabs does that at the end of a word when it was told what comes next, as
    this page did at first: 0.01-0.08 s, 0.6-1 s after the word.)"""
    (a, b), last = parts[-1], parts[-2][1] if len(parts) > 1 else None
    return last is not None and b >= n - 0.03 and b - a <= 0.2 and a - last >= 0.3


def load_clip(path, read=()):
    """A voice clip ready for the mix, the very same for the videos and for the table's ▶ (`heard`): from LEAD s before
    its first sound to TAIL s after its last one (silence is added when the recording is shorter), without the beginning
    of a next text (`_extra`), every clip equally loud (clips of different voices would jump otherwise). -> dict(x, a / b
    = where the speech starts / ends in x, on = is something said, per 1/100 s, parts = the spoken parts, times =
    ElevenLabs' times of its words or None, read = what "The voice reads" says: a hint for your own recordings, see
    `_told`)."""
    raw = load_audio(path).astype(np.float32)
    on, hop = _spoken(raw), SR // 100
    parts = _parts(on, 0.3)
    if _extra(parts, len(on) / 100):
        parts = parts[:-1]
    first, last = int(round(parts[0][0] * 100)), int(round(parts[-1][1] * 100))  # on the grid of `on`
    k0, k1 = first - round(LEAD * 100), last + round(TAIL * 100)
    i, j = max(0, k0 * hop), min(len(raw), k1 * hop)
    x = np.zeros(((k1 - k0) * hop, 2), np.float32)
    cut = raw[i:j].copy()
    for room, side in ((first * hop - i, slice(None)), (j - last * hop, slice(None, None, -1))):
        n = min(len(cut) // 2, max(SR // 200, min(room, int(0.03 * SR))))  # no click, and no letter made quieter
        cut[side][:n] *= np.linspace(0, 1, n)[:, None]
    x[i - k0 * hop:i - k0 * hop + len(cut)] = cut
    lev = np.abs(x).mean(axis=1)
    loud = lev[lev > 0.1 * lev.max()] if len(lev) and lev.max() > 0 else lev
    rms = float(np.sqrt((loud ** 2).mean())) if len(loud) else 0.0
    peak = float(np.abs(x).max()) if len(x) else 1.0
    x *= min(0.16 / rms, 0.95 / peak) if rms > 0 else 1.0
    a, b = LEAD, len(x) / SR - TAIL
    try:  # the last word's time runs on to the end of the recording: it ends with the voice
        with open(os.path.splitext(path)[0] + ".json", encoding="utf-8") as f:
            times = [tuple(min(b, max(a, float(t) - k0 / 100)) for t in word) for word in json.load(f)]
    except (OSError, ValueError, TypeError):
        times = None
    on = _spoken(x)
    return dict(x=x, a=a, b=b, on=on, parts=_parts(on, 0.16), times=times, read=set(read or ()))


def heard(path):
    """The clip as the videos play it (`load_clip`), as a WAV for the table's ▶: written once."""
    out = os.path.join(os.path.dirname(path), HEARD, os.path.splitext(os.path.basename(path))[0] + ".wav")
    if not os.path.isfile(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        x = np.round(load_clip(path)["x"] * 32767).astype("<i2")
        part = f"{out}.{threading.get_ident()}"
        with wave.open(part, "wb") as f:
            f.setparams((2, 2, SR, len(x), "NONE", ""))
            f.writeframes(x.tobytes())
        try:
            os.replace(part, out)
        except OSError:  # Windows: another tab has just written it and it is being played
            os.remove(part)
    return out


def _told(w, clip):
    """Which stretch of your own recording is the word, which its meaning, which its Arabic: {part: (start, end)}. The
    recording may say only the word, or the word and its meaning …: its pauses are the possible borders, and the
    division whose lengths suit the texts best is taken (when two suit about as well: the one that "The voice reads"
    names)."""
    parts, n = clip["parts"], len(clip["parts"])
    want = {p: 0.25 + 0.065 * len(str(w.get(p) or "")) for p in ("en", "def", "ar") if w.get(p)}
    best, cost = {"en": (parts[0][0], parts[-1][1])}, None
    for names in (("en",), ("en", "def"), ("en", "ar"), ("en", "def", "ar")):
        if any(p not in want for p in names) or len(names) > n:
            continue
        cuts = [()] if len(names) == 1 else [(i,) for i in range(1, n)] if len(names) == 2 else \
            [(i, j) for i in range(1, n) for j in range(i + 1, n)]
        for cut in cuts:
            edge = (0, *cut, n)
            got = {p: (parts[edge[k]][0], parts[edge[k + 1] - 1][1]) for k, p in enumerate(names)}
            c = sum(abs(float(np.log((b - a) / want[p]))) for p, (a, b) in got.items()) + 0.35 * (len(want) - len(names))
            c -= 0.3 * (set(names) == clip["read"] & set(want))
            if cost is None or c < cost:
                best, cost = got, c
    return best


def _read(key, at, a, b, clip=None, times=None):
    """One text being read, in the video's time: s / e = its first / last sound; `share` = how much of it has been said
    at the moments `grid` (it waits in the pauses); times = its words, when ElevenLabs gave them."""
    grid = np.arange(int(round(a * 100)), int(round(b * 100)) + 1) / 100
    on = np.ones(len(grid)) if clip is None else np.interp(grid, np.arange(len(clip["on"])) / 100, clip["on"])
    share = np.concatenate([[0], np.cumsum(on[1:])])
    return dict(key=key, s=at + a, e=at + b, grid=at + grid, share=share / max(share[-1], 1e-6),
                times=[(at + s, at + e) for s, e in times] if times else None)


def _turns(n, again):
    """Which word is read when: [(word, is it its first time)]. again = REPEATS: every word n times in a row, or "page" =
    the whole page, then once more from the top."""
    if again == "page":
        return [(j, k == 0) for k in range(2) for j in range(n)]
    return [(j, k == 0) for j in range(n) for k in range(min(5, max(1, int(again or 1))))]


def _schedule(page, voices, first, gap, stay, t, again="1", inner=GAP):
    """The clock of one page whose voice starts at t. voices[j] = {"en": clip, "def": clip, "ar": clip} (any may be
    missing: that text is shown, not read) or {"all": clip} = one recording of the word, whatever it says. A word
    without any voice (▶️ Try before the voices are made) passes at a reading pace. again: see `_turns`. inner = s
    between a word and its meaning (and its Arabic).
    -> (moves of "write": [((word, part), start, length)], reads: [_read …], sound: [(start, clip)], end of the voice,
    end of the page = the end of its voice + stay)."""
    moves, reads, sound = [], [], []
    for j, new in _turns(len(page["words"]), again):
        w = page["words"][j]
        v = {k: c for k, c in ((voices[j] if j < len(voices) else None) or {}).items() if c}
        said = {}
        if v.get("all"):
            clip = v["all"]
            at = t - clip["a"]
            sound.append((at, clip))
            for part, (a, b) in _told(w, clip).items():
                said[part] = _read((j, part), at, a, b, clip)
            end = at + clip["b"]
        elif v:
            end = None
            for part in ("en", "def", "ar"):
                clip = v.get(part)
                if clip:
                    at = (t if end is None else end + inner) - clip["a"]
                    sound.append((at, clip))
                    said[part] = _read((j, part), at, clip["a"], clip["b"], clip, clip["times"])
                    end = at + clip["b"]
        else:
            end = t
            for part in ("en", "def"):
                if w.get(part):
                    said[part] = _read((j, part), end + (inner if said else 0), 0.0, 0.4 + 0.055 * len(w[part]))
                    end = said[part]["e"]
        reads += list(said.values())
        if not new:  # read once more: the page already shows it
            t = end + gap
            continue
        # "write": what is read writes itself in with the voice; the rest comes in as the voice ends
        word = said.get("en")
        s, size = (word["s"], word["e"] - word["s"]) if word else (t, 0.5)
        write = min(0.6, max(0.35, size * 0.8))
        if first:
            moves += [((j, "mark"), max(0.0, s - 0.15), 0.4), ((j, "en"), max(0.0, s - 0.05), write)]
        else:
            moves += [((j, "en"), max(0.0, s - 0.05), write), ((j, "mark"), s + max(0.3, size * 0.6), 0.42)]
        free = max(end - 0.35, s + write * 0.8)
        for part in ("def", "ar"):
            if not w.get(part):
                continue
            r = said.get(part)
            s, d = (r["s"], max(0.5, (r["e"] - r["s"]) * 0.9)) if r else (free, 0.55)
            free = free if r else free + 0.35
            if part == "ar":  # the tint behind the Arabic comes just before its first letters
                moves.append(((j, "glow"), s - 0.12, 0.4))
            moves.append(((j, part), s, d))
        t = end + gap
    return moves, reads, sound, end, end + stay


# ---------------------------------------------------------------- the room over / under the picture
def _pads(pic, height):
    """(top, bottom) strips that carry the picture's own paper on to the full height (CLEAR): its edge colours,
    softened along the edge, with the same grain."""
    top, bot = CLEAR.get(height, (0, 0))
    if not top + bot:
        return b"", b""
    rng = np.random.default_rng(5)

    def strip(rows, h):
        edge = rows.astype(np.float32).mean(axis=0)  # S x 3
        k = np.exp(-0.5 * (np.arange(-45, 46) / 15.0) ** 2)
        k /= k.sum()
        smooth = np.stack([np.convolve(np.pad(edge[:, c], 45, mode="edge"), k, mode="valid") for c in range(3)], 1)
        grain = float((rows.astype(np.float32) - smooth[None]).std())
        out = np.repeat(smooth[None], h, axis=0) + rng.normal(0, min(9.0, grain), (h, S, 1))
        return np.clip(out + 0.5, 0, 255).astype(np.uint8)
    return strip(pic[:4], top), strip(pic[-4:], bot)


# ---------------------------------------------------------------- one video
class _Scene:
    """One page on screen from t0 (when it starts to come in, for `come` seconds) to t1. Its pictures are drawn in the
    background (`open`, one page ahead) while the frames before them are already being encoded, and dropped after it
    (`close`): a video of 50 pages needs no more memory than one of 2."""

    def __init__(self, page, look, n, of, height, t0, come, voices, gap, stay, motion, again="1", inner=GAP):
        self.args, self.look, self.height, self.t0, self.come = (page, look, n, of, height), look, height, t0, come
        self.motion, self.voice0 = motion, t0 + come + BEFORE
        order, first = _order(page, look)
        moves, self.reads, self.sound, self.voice1, self.t1 = _schedule(page, voices, first, gap, stay, self.voice0,
                                                                             again, inner)
        when = {key: (s, d) for key, s, d in moves}
        self.order = order if motion == "write" else []
        self.when = [when[key] for key in self.order]
        # nothing is cut off: the last move ends before the page goes
        rest = max((s + d for s, d in self.when), default=0.0) if motion == "write" else \
            self.voice1 + (0.0 if motion == "still" else 0.35)
        self.t1 = max(self.t1, rest)
        self.jobs = None

    def open(self, pool):
        if self.jobs is None:
            memo, n = {}, len(self.order)
            full = pool.submit(_picture, *self.args, None, memo)
            self.jobs = [pool.submit(_picture, *self.args, set(self.order[k:]), memo) for k in range(n)] + [full]
            self.pads = pool.submit(lambda: _pads(full.result(), self.height))
            self.last, self.changes, self.action = full, {}, None
            if self.motion not in ("write", "still"):
                self.action = pool.submit(lambda: Action(self.motion, self.args[0], self.look, self.reads, full.result(),
                                                         lambda ink: _picture(*self.args, None, memo, ink)))
        return self

    def close(self):
        self.jobs, self.changes, self.action = [], {}, None  # `last` and the pads stay: the next page comes over them

    def change(self, k):
        if k not in self.changes:
            self.changes[k] = _Change(self.jobs[k].result(), self.jobs[k + 1].result(), self.order[k][1], self.look)
        return self.changes[k]

    def at(self, t):
        """(what is on screen at t: equal keys = the same picture, a function that draws it)."""
        if self.action:
            if Action.busy(self.motion, self.reads, t):
                return ("t", t), lambda: self.action.result().frame(t)
            return "rest", self.last.result
        prog = [(t - s) / d for s, d in self.when]
        moving = [k for k, p in enumerate(prog) if 0 < p < 1 and not self.change(k).empty]
        if not moving:
            k = max((k + 1 for k, p in enumerate(prog) if p > 0), default=0)
            return k, lambda: self.jobs[k].result()

        def draw():
            pic = self.jobs[moving[0]].result().copy()  # the page before the first part that moves, the parts on top
            for k in range(moving[0], len(prog)):
                if prog[k] > 0 and not self.change(k).empty:
                    self.change(k).paint(pic, _ease(min(1.0, prog[k])))
            return pic
        return ("t", t), draw


def plan(posts, look, height=S, motion="pulse", gap=0.6, stay=1.5, change="slide", again="1", inner=GAP):
    """(the pages as scenes, the length of the video in seconds)."""
    scenes, t = [], 0.0
    for k, (page, voices, n, of) in enumerate(posts):
        come = page_moves.LENGTH[page_moves.pick(change, k)] if k else 0.0
        scenes.append(_Scene(page, look, n, of, height, t, come, voices, max(0.0, float(gap)), max(0.0, float(stay)),
                             motion, again, max(0.0, float(inner))))
        scenes[-1].move = page_moves.pick(change, k) if k else ""
        t = scenes[-1].t1
    scenes[-1].t1 = math.ceil(round(max(t, MIN_LEN) * FPS, 3)) / FPS  # picture and sound end together, on a whole frame
    return scenes, scenes[-1].t1


def make_video(posts, out_path, look, size="square", motion="pulse", gap=0.6, stay=1.5, change="slide", music="None",
               music_file=None, music_gain=1.0, voice_gain=1.0, sounds=True, cover=True, progress=None, again="1",
               inner=GAP):
    """posts = [(page, voices, post number, how many posts)] -> out_path (MP4) and (cover) its cover picture.
    look = the picture's design: style, palette, handle, fonts, layout, en_font, ar_font, hl; motion = MOTIONS, change =
    page_moves.MOVES, gap = s between two words of a page, inner = s between a word and its meaning, stay = s a page stays after its voice, again = REPEATS.
    Returns the seconds."""
    height = HEIGHTS.get(size, S)
    scenes, dur = plan(posts, look, height, motion, gap, stay, change, again, inner)
    mx = Mixer(dur)
    for sc in scenes:
        for s, clip in sc.sound:
            i = max(0, int(round(s * SR)))
            x = clip["x"][:max(0, mx.n - i)]
            mx.voice[i:i + len(x)] += x * float(voice_gain)
            mx.has_voice = True
        if sounds:
            for (_, part), (s, _) in zip(sc.order, sc.when):
                if part == "en":
                    mx.add(max(0.0, s - 0.02), mx.pop(), 0.07)
            hear = page_moves.sound(mx, sc.move)
            if hear:
                mx.add(sc.t0, *hear)
    if music_file and os.path.isfile(music_file):
        mx.music_file(music_file, [], float(music_gain))
    else:
        mx.synth_bed(music or "None", [], float(music_gain))
    if not (mx.has_voice or mx.sfx.any() or mx.bed.any()):
        mx.sfx[0, 0] = 1e-6  # nothing to hear: still a sound track, some sites refuse a video without one
    check_stop()
    wav = os.path.splitext(out_path)[0] + "_audio.wav"
    mx.write(wav)
    try:
        with ThreadPoolExecutor(1) as pool:
            try:
                _encode(_frames(scenes, dur, pool), int(round(dur * FPS)), height, wav, out_path, progress)
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
    finally:
        if os.path.exists(wav):
            os.remove(wav)
    if cover:
        Image.fromarray(_whole(scenes[0].last.result(), scenes[0].pads.result())).save(
            os.path.splitext(out_path)[0] + " cover.png")
    return dur


def _ease(p):
    return p * p * (3 - 2 * p)


def _whole(pic, pads):
    """The picture with its strips over and under it."""
    return np.concatenate([pads[0], pic, pads[1]]) if len(pads[0]) else pic


def _frames(scenes, dur, pool):
    """The frames in order, each as its raw bytes in pieces (top strip, picture, bottom strip); while nothing moves
    the same pieces again."""
    last_key, last, k, old = None, None, 0, None
    for sc in scenes[:2]:
        sc.open(pool)
    for i in range(int(round(dur * FPS))):
        t = i / FPS
        if k < len(scenes) - 1 and t >= scenes[k].t1:
            old = _whole(scenes[k].last.result(), scenes[k].pads.result())
            scenes[k].close()
            k += 1
            for sc in scenes[k:k + 2]:
                sc.open(pool)
        sc = scenes[k]
        key, draw = sc.at(t)
        p = (t - sc.t0) / sc.come if k and sc.come else 1.0
        key = (k, key) if p >= 1 else (k, key, i)
        if key != last_key:
            if p < 1:  # the page is still coming in
                last = [page_moves.blend(sc.move, old, _whole(draw(), sc.pads.result()), p).tobytes()]
            else:
                top, bot = sc.pads.result()
                last = [bytes(x) if isinstance(x, bytes) else x.tobytes() for x in (top, draw(), bot)]
            last_key = key
        yield last


def _encode(frames, n, height, wav, out_path, progress=None):
    """Frames + sound -> MP4 (H.264 + AAC). The colours are written as BT.709, the way players read HD video: the
    video shows the picture's exact colours."""
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{S}x{height}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "17", "-g", str(FPS * 2),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i, pieces in enumerate(frames):
            for raw in pieces:
                if raw:
                    ff.stdin.write(raw)
            if i % 10 == 0:
                check_stop()
                if progress:
                    progress(i / max(1, n))
        ff.stdin.close()
    except BrokenPipeError:
        pass
    except BaseException:  # ⏹ Stop (or any error): nothing keeps running, no half-written video stays
        _abort(ff, None, out_path)
        raise
    err = ff.stderr.read().decode(errors="ignore")
    if ff.wait() != 0:
        raise RuntimeError("FFmpeg failed: " + err[-800:])


def video_name(k, words):
    """'03 Paper Tiger' — safe as a file name on Windows."""
    txt = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", words[0]["en"]) + (f" +{len(words) - 1}" if len(words) > 1 else "")
    return f"{k:02d} " + (" ".join(txt.split())[:60].strip(" .") or "video")


def groups(pgs, per):
    """The posts cut in order into videos of `per` posts (0 = all in one): [[(page, post number)]]."""
    per = int(per or 0) or len(pgs)
    both = list(zip(pgs, range(1, len(pgs) + 1)))
    return [both[i:i + per] for i in range(0, len(both), per)]
