"""🎬 Videos with my voice: from one page to the next. blend(kind, a, b, p) -> the frame at p = 0 … 1 of the move from
page a to page b (arrays, any height)."""
import math

import numpy as np
from PIL import Image

MOVES = [("Slide", "slide"), ("Page turn", "turn"), ("New page on top", "cover"), ("Zoom in", "zoom"),
         ("Soft wipe", "wipe"), ("Fade (only the words change)", "fade"), ("Mix: a different one each time", "mix"),
         ("None (cut)", "cut")]
LENGTH = {"slide": 0.6, "turn": 0.9, "cover": 0.65, "zoom": 0.55, "wipe": 0.6, "fade": 0.4, "cut": 0.0}
MIX = ["slide", "turn", "cover", "zoom", "wipe"]


def pick(kind, k):
    """The k-th move (1 = from the first page to the second) of a menu choice."""
    return MIX[(k - 1) % len(MIX)] if kind == "mix" else kind if kind in LENGTH else "fade"


def _glide(p):
    """Slow start, long soft landing."""
    return 4 * p ** 3 if p < 0.5 else 1 - (2 - 2 * p) ** 3 / 2


def _mix(a, b, m):
    """a -> b by m (a number or a mask)."""
    a = a.astype(np.float32)
    return (a + (b.astype(np.float32) - a) * m + 0.5).astype(np.uint8)


def _slide(a, b, p):
    x = int(round(_glide(p) * a.shape[1]))
    return np.concatenate([a[:, x:], b[:, :x]], axis=1)


def _cover(a, b, p):
    """The new page comes over the old one, which steps back into its shadow."""
    w = a.shape[1]
    e = _glide(p)
    x = int(round(e * w))
    back = int(round(0.22 * x))
    left = w - x
    out = np.empty_like(a)
    if left:
        d = np.arange(left, 0, -1, dtype=np.float32)  # px to the edge of the new page
        shade = (1 - 0.16 * e) * (1 - 0.34 * np.exp(-d / 26.0) * min(1.0, 6 * p))
        out[:, :left] = (a[:, back:back + left] * shade[None, :, None] + 0.5).astype(np.uint8)
    out[:, left:] = b[:, :x]
    return out


def _zoom(a, b, p):
    """The old page comes towards you and dissolves over the new one."""
    h, w = a.shape[:2]
    k = 1 + 0.22 * p * p
    bw, bh = w / k, h / k
    box = ((w - bw) / 2, (h - bh) / 2, (w + bw) / 2, (h + bh) / 2)
    near = np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR, box=box))
    q = min(1.0, p / 0.9)
    return _mix(near, b, q * q * (3 - 2 * q))


def _wipe(a, b, p):
    h, w = a.shape[:2]
    lean = 0.28
    d = (np.arange(w, dtype=np.float32)[None, :] + lean * np.arange(h, dtype=np.float32)[:, None]) / (w + lean * h)
    soft = 0.16
    m = np.clip((_glide(p) * (1 + soft) - d) / soft, 0, 1)
    return _mix(a, b, (m * m * (3 - 2 * m))[..., None])


R = 92.0  # px: how tightly the turning page is rolled


def _turn(a, b, p):
    """A page turn: the old page rolls up from its right edge and is carried over to the left; the new one lies under
    it, in the shadow of the roll. Every column of the frame looks the same from top to bottom: only columns move."""
    w = a.shape[1]
    e = _glide(p)
    fold = (w + 30.0) + (-math.pi * R - 60.0 - (w + 30.0)) * e  # where the page leaves the table
    x = np.arange(w, dtype=np.float32) + 0.5
    col = lambda src: np.clip(src, 0, w - 1).astype(np.int32)  # noqa: E731
    d = np.clip(x - (fold + R), 0, None)
    out = b.astype(np.float32) * (1 - 0.42 * np.exp(-d / 60.0))[None, :, None]  # the new page under the roll's shadow
    flat = x < fold
    out[:, flat] = a[:, flat]
    rel = np.clip((x - fold) / R, 0, 1)
    roll = (x >= fold) & (x < fold + R)
    front = fold + R * np.arcsin(rel)           # the page on its way up …
    see = roll & (front < w)
    out[:, see] = a[:, col(front[see])] * (0.66 + 0.34 * np.sqrt(1 - rel[see] ** 2))[None, :, None]
    back = fold + R * (math.pi - np.arcsin(rel))  # … and over: its back, the print shining through a little
    paper = np.median(a[::16, ::16].reshape(-1, 3), axis=0).astype(np.float32)
    paper = paper * 0.5 + 255 * 0.5 * 0.97
    see = roll & (back < w)
    light = 0.80 + 0.24 * np.sqrt(1 - rel[see] ** 2)
    out[:, see] = (paper * 0.9 + a[:, col(back[see])] * 0.1) * light[None, :, None]
    lying = 2 * fold + math.pi * R - x           # the turned part lying on the page, mirrored
    see = flat & (lying < w)
    light = 1.0 - 0.10 * np.exp(-(fold - x[see]) / 60.0)
    out[:, see] = (paper * 0.9 + a[:, col(lying[see])] * 0.1) * light[None, :, None]
    edge = 2 * fold + math.pi * R - w            # its free edge throws a thin shadow
    dark = flat & (x < edge)
    out[:, dark] *= (1 - 0.24 * np.exp(-(edge - x[dark]) / 22.0))[None, :, None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def blend(kind, a, b, p):
    if p <= 0:
        return a
    if p >= 1:
        return b
    if kind == "fade":
        return _mix(a, b, p * p * (3 - 2 * p))
    return {"slide": _slide, "cover": _cover, "zoom": _zoom, "wipe": _wipe, "turn": _turn}[kind](a, b, p)


def sound(mx, kind):
    """(signal, loudness) of a move, or None."""
    if kind in ("turn", "cover"):
        return mx.paper(), 0.16
    if kind in ("slide", "zoom"):
        return mx.whoosh(0.5)[0], 0.10
    return None
