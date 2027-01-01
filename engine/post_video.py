"""🖼️ Image posts -> 🎬 videos: the very same pictures (word_posts.post), written in by the voice.

Every post starts as its empty page (title, numbers, rules). Each word then arrives while it is read: the word, its
mark (highlighter, brush, glow …), the English meaning, the Arabic (right to left). `_Scene` asks word_posts
for the same picture with the parts that are still to come left out (`hide=`), so the last frame IS the picture, in
every design; between two of them only the part that changed is animated.

`make_video(posts, out, look, opts)`: posts = [(page, voices)], voices = one entry per word, see `_schedule`.
Fast: a frame is only drawn while something moves, everything else is the same bytes again."""
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

from . import word_posts as wp
from .audio import MOODS, SR, Mixer, load_audio
from .core import _abort, check_stop, ffmpeg_exe

FPS = 30
S = wp.S
SIZES = [("Square 1080×1080", "square"), ("Portrait 1080×1350", "portrait"), ("Vertical 1080×1920", "vertical")]
HEIGHTS = {"square": 1080, "portrait": 1350, "vertical": 1920}
MOTIONS = [("Written in with the voice", "write"), ("Still picture + voice", "still")]
MUSIC = ["None"] + [m for m in MOODS if m != "None"]
MIN_LEN = 3.2  # s: Reels / Shorts refuse shorter videos
FADE = 0.35    # s: from one post to the next in the same video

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


def _picture(page, look, n, of, hide=None, memo=None):
    return np.asarray(wp.post(page, look.get("style"), look.get("palette"), look.get("handle"), n, of,
                              look.get("fonts", 0), look.get("layout", "side"), look.get("en_font", ""),
                              look.get("ar_font", ""), look.get("hl") or "glow", hide=hide, memo=memo))


def _lines(rows):
    """Text lines inside a changed area: [(y0, y1)] covering all its rows. Dots and vowel marks stay with their line."""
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
        y0, y1 = int(rows.argmax()), S - int(rows[::-1].argmax())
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
def _voiced(x):
    """[(start, end)] seconds of the spoken parts of a clip: silences of 0.3 s and more split it."""
    mono = np.abs(x).mean(axis=1)
    hop = SR // 100
    n = len(mono) // hop
    if not n:
        return [(0.0, len(mono) / SR)]
    lev = mono[:n * hop].reshape(n, hop).mean(axis=1)
    on = np.flatnonzero(lev > max(1e-4, 0.03 * np.percentile(lev, 98)))
    if not len(on):
        return [(0.0, len(mono) / SR)]
    cuts = np.flatnonzero(np.diff(on) > 30)
    segs = [(on[a] / 100.0, (on[b] + 1) / 100.0) for a, b in zip([0, *(cuts + 1)], [*cuts, len(on) - 1])]
    return [s for s in segs if s[1] - s[0] > 0.06] or [(segs[0][0], segs[-1][1])]


def load_clip(path):
    """A voice clip ready for the mix: the silence around the speech cut off, every clip equally loud (clips of
    different voices would jump otherwise). -> dict(x, dur, segs = the spoken parts from the clip's own start)."""
    x = load_audio(path).astype(np.float32)
    segs = _voiced(x)
    a, b = max(0.0, segs[0][0] - 0.04), min(len(x) / SR, segs[-1][1] + 0.16)
    x = x[int(a * SR):int(b * SR)].copy()
    n = min(len(x) // 2, int(0.03 * SR))
    if n:
        ramp = np.linspace(0, 1, n)[:, None]
        x[:n] *= ramp
        x[-n:] *= ramp[::-1]
    lev = np.abs(x).mean(axis=1)
    loud = lev[lev > 0.1 * lev.max()] if lev.max() > 0 else lev
    rms = float(np.sqrt((loud ** 2).mean())) if len(loud) else 0.0
    peak = float(np.abs(x).max()) or 1.0
    x *= min(0.16 / rms, 0.95 / peak) if rms > 0 else 1.0
    return dict(x=x, dur=segs[-1][1] - a, segs=[(s - a, e - a) for s, e in segs])


def _reading(txt, per):
    return min(2.5, 0.5 + per * len(str(txt or "")))


def _glow(j, part, s):
    """The tint behind the Arabic comes just before its first letters."""
    return [((j, "glow"), s - 0.12, 0.4)] if part == "ar" else []


def _schedule(page, voices, first, pause, t):
    """When everything of one post happens, from time t. voices[j] = {"en": clip, "def": clip, "ar": clip} (any may be
    missing: that part is shown, not read) or {"all": clip} = one recording of the word, whatever it says.
    -> ([((word, part), start, length)], [(start, clip)], end)."""
    moves, sound = [], []
    for j, w in enumerate(page["words"]):
        v = voices[j] if j < len(voices) else {}
        v = {k: c for k, c in (v or {}).items() if c}
        parts = ["def"] * bool(w.get("def")) + ["ar"]
        at = t + 0.05  # the voice starts as the word appears
        own = v.get("all")
        word = own or v.get("en")
        segs = word["segs"] if word else [(0.0, 0.7)]
        said = (segs[0] if own else (0.0, segs[-1][1])) if word else segs[0]  # the word itself
        if word:
            sound.append((at, word))
        size = said[1] - said[0]
        write = min(0.6, max(0.35, size * 0.8))
        if first:
            moves += [((j, "mark"), max(0.0, t - 0.1), 0.4), ((j, "en"), t, write)]
        else:
            moves += [((j, "en"), t, write), ((j, "mark"), t + max(0.35, size * 0.6), 0.42)]
        end = at + said[1]
        rest = list(segs[1:]) if own else []  # the next spoken parts of your own recording
        for part in parts:
            n = len(w.get(part) or "")
            clip = v.get(part)
            if clip:
                s = end + 0.3
                sound.append((s, clip))
                moves += _glow(j, part, s) + [((j, part), s, max(0.5, clip["dur"] * 0.9))]
                end = s + clip["dur"]
            elif rest:
                a, b = rest.pop(0)
                moves += _glow(j, part, at + a) + [((j, part), at + a, max(0.5, (b - a) * 0.9))]
                end = max(end, at + (b if rest else segs[-1][1]))
            else:
                s = (max(end, at + segs[-1][1]) if own else end) + 0.22
                write = 0.55 + 0.006 * n
                moves += _glow(j, part, s) + [((j, part), s, write)]
                end = s + write + _reading(w.get(part), 0.022 if part == "def" else 0.016)
        if own:
            end = max(end, at + segs[-1][1])
        t = end + pause
    return moves, sound, t


# ---------------------------------------------------------------- the room over / under the picture
def _pads(pic, height):
    """(top, bottom) strips that carry the picture's own paper on to a taller format: its edge colours, softened
    along the edge, with the same grain."""
    room = height - S
    if room <= 0:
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
    top = room // 2
    return strip(pic[:4], top), strip(pic[-4:], room - top)


# ---------------------------------------------------------------- one video
class _Scene:
    """One post on screen from t0 to t1. Its pictures are drawn in the background (`open`, one post ahead) while the
    frames before them are already being encoded, and dropped after it (`close`): a video of 50 posts needs no more
    memory than one of 2."""

    def __init__(self, page, look, n, of, height, t0, lead, voices, pause, still):
        self.args, self.look, self.height, self.t0 = (page, look, n, of), look, height, t0
        self.order, first = _order(page, look)
        moves, self.sound, t = _schedule(page, voices, first, pause, t0 + lead)
        when = {key: (s, d) for key, s, d in moves}
        self.order = [] if still else self.order
        self.when = [when[key] for key in self.order]
        self.t1 = t + 0.4
        self.jobs = None

    def open(self, pool):
        if self.jobs is None:
            memo, n = {}, len(self.order)
            full = pool.submit(_picture, *self.args, None, memo)
            self.jobs = [pool.submit(_picture, *self.args, set(self.order[k:]), memo) for k in range(n)] + [full]
            self.pads = pool.submit(lambda: _pads(full.result(), self.height))
            self.last, self.changes = full, {}
        return self

    def close(self):
        self.jobs, self.changes = [], {}  # `last` and the pads stay: the next post fades in over them

    def change(self, k):
        if k not in self.changes:
            self.changes[k] = _Change(self.jobs[k].result(), self.jobs[k + 1].result(), self.order[k][1], self.look)
        return self.changes[k]

    def at(self, t):
        """(what is on screen at t: equal keys = the same picture, a function that draws it)."""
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


def make_video(posts, out_path, look, size="square", motion="write", pause=0.8, music="None", music_file=None,
               music_gain=1.0, voice_gain=1.0, sounds=True, cover=True, progress=None):
    """posts = [(page, voices, post number, how many posts)] -> out_path (MP4) and (cover) its cover picture.
    look = the picture's design: style, palette, handle, fonts, layout, en_font, ar_font, hl. Returns the seconds."""
    height = HEIGHTS.get(size, S)
    scenes, t = [], 0.0
    for page, voices, n, of in posts:
        scenes.append(_Scene(page, look, n, of, height, t, FADE + 0.2 if scenes else 0.35, voices,
                             max(0.0, float(pause)), motion == "still"))
        t = scenes[-1].t1
    dur = max(t, MIN_LEN)
    scenes[-1].t1 = dur

    mx = Mixer(dur)
    for sc in scenes:
        for s, clip in sc.sound:
            i = int(s * SR)
            x = clip["x"][:max(0, mx.n - i)]
            mx.voice[i:i + len(x)] += x * float(voice_gain)
            mx.has_voice = True
        if sounds:
            for (_, part), (s, _) in zip(sc.order, sc.when):
                if part == "en":
                    mx.add(max(0.0, s - 0.02), mx.pop(), 0.07)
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
        pic, (top, bot) = scenes[0].last.result(), scenes[0].pads.result()
        Image.fromarray(np.concatenate([top, pic, bot]) if height > S else pic).save(
            os.path.splitext(out_path)[0] + " cover.png")
    return dur


def _ease(p):
    return p * p * (3 - 2 * p)


def _blend(a, b, q):
    return (a + (b.astype(np.float32) - a) * q + 0.5).astype(np.uint8) if len(b) else b


def _frames(scenes, dur, pool):
    """The frames in order, each as its raw bytes in pieces (top strip, picture, bottom strip); while nothing moves
    the same pieces again."""
    last_key, last, k = None, None, 0
    for sc in scenes[:2]:
        sc.open(pool)
    for i in range(int(round(dur * FPS))):
        t = i / FPS
        if k < len(scenes) - 1 and t >= scenes[k].t1:
            scenes[k].close()
            k += 1
            for sc in scenes[k:k + 2]:
                sc.open(pool)
        sc = scenes[k]
        key, draw = sc.at(t)
        q = (t - sc.t0) / FADE if k else 1.0
        key = (k, key) if q >= 1 else (k, key, i)
        if key != last_key:
            pic, (top, bot) = draw(), sc.pads.result()
            if q < 1:  # the next post comes in over the last one: the same paper, only the words change
                old = scenes[k - 1]
                pic = _blend(old.last.result(), pic, _ease(q))
                top, bot = (_blend(a, b, _ease(q)) for a, b in zip(old.pads.result(), (top, bot)))
            last_key, last = key, [bytes(x) if isinstance(x, bytes) else x.tobytes() for x in (top, pic, bot)]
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
