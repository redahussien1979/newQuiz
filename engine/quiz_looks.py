"""More 🖼️ Quiz Images designs, added to quiz_cards.LOOKS: Watercolour, Paper Cut, Zellige Tiles, Desert Night,
Explorer Map, Golden Ticket, Sticky Notes. Each = colours + spacing keys + the drawing steps it replaces (see LOOKS at
the end). Everything is drawn here, no picture files; the backgrounds are kept per design and page height."""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .quiz_cards import W, _circle, _letter_in, _outline, _ring, _rrect, _shadow, _star8, _t

WHITE = (255, 255, 255)


# ---------------------------------------------------------------- tools
def _mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _col(mask, col, alpha=1.0):
    """A colour through an L mask."""
    im = Image.new("RGBA", mask.size, tuple(col) + (0,))
    im.putalpha(mask if alpha >= 1 else mask.point(lambda v: int(v * alpha)))
    return im


def _noise(w, h, cell, seed, octaves=3):
    """Smooth 2-D noise 0..1 (bumps about `cell` px wide)."""
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros((h, w), np.float32), 1.0, 0.0
    for o in range(octaves):
        c = max(2, int(cell) >> o)
        g = rng.random((h // c + 4, w // c + 4)).astype(np.float32)
        im = Image.fromarray(g).resize((g.shape[1] * c, g.shape[0] * c), Image.BICUBIC)
        out += np.asarray(im)[c:c + h, c:c + w] * amp
        tot += amp
        amp *= 0.5
    return np.clip(out / tot, 0, 1)


def _arr(im):
    return np.asarray(im.convert("RGB"), np.float32)


def _img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


def _grain(a, sigma, seed=3):
    """Fine paper / print grain on a float picture -> image."""
    return _img(a + np.random.default_rng(seed).normal(0, sigma, a.shape[:2] + (1,)).astype(np.float32))


def _flat(w, h, col):
    return np.full((int(h), int(w), 3), col, np.float32)


def _soft(a, r):
    """A blurred copy of a 0..1 mask."""
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))
    return np.asarray(im, np.float32) / 255


def _shape(w, h, draw, ss=3):
    """An L mask drawn 3x and scaled down: draw(ImageDraw, scale)."""
    big = Image.new("L", (int(w) * ss, int(h) * ss), 0)
    draw(ImageDraw.Draw(big), ss)
    return big.resize((int(w), int(h)), Image.LANCZOS)


def _rr(w, h, r):
    return _shape(w, h, lambda d, s: d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], r * s, fill=255))


def _disc(d):
    return _shape(d, d, lambda dr, s: dr.ellipse([0, 0, d * s - 1, d * s - 1], fill=255))


def _put(lay, im, x, y):
    """alpha_composite that may start outside the picture."""
    x, y = int(round(x)), int(round(y))
    sx, sy = max(0, -x), max(0, -y)
    if sx < im.width and sy < im.height and x < lay.width and y < lay.height:
        lay.alpha_composite(im, (max(0, x), max(0, y)), (sx, sy))


def _number(lay, x, y, s, i, col, k, room=0.62):
    """The question's number in its badge: three digits get smaller, never wider than `room` of it."""
    w = _t(str(i + 1), int(s * k), col).width
    _letter_in(lay, x, y, s, str(i + 1), col, k * min(1, room * s / w))


def _drop(lay, mask, x, y, col, alpha, blur, dx=0, dy=0):
    """The soft shadow of any mask."""
    p = blur * 3
    sh = Image.new("L", (mask.width + 2 * p, mask.height + 2 * p), 0)
    sh.paste(mask, (p, p))
    _put(lay, _col(sh.filter(ImageFilter.GaussianBlur(blur)), col, alpha), x - p + dx, y - p + dy)


def _kept(fn):
    """A background drawn once per page height and reading direction."""
    keep = lru_cache(maxsize=6)(fn)
    return lambda lk, light, H: keep(H, lk["rtl"]).copy()


# ---------------------------------------------------------------- Watercolour: paper, painted strokes, matched ink
WC = [(240, 128, 116), (104, 164, 224), (240, 186, 84), (120, 188, 140)]
WC_INK = [(138, 26, 30), (14, 56, 122), (112, 60, 0), (10, 80, 48)]
WC_PAGE, WC_NAVY = (252, 250, 245), (38, 62, 110)


def _wash(w, h, col, seed, dry=True, dens=0.72, loose=1.0, r=None):
    """A loaded brush stroke: wobbly edges, pigment pooled at the rim, blooms; dry = the brush runs dry on the left."""
    w, h = int(w), int(h)
    p = int(26 * loose ** 2)  # room for the wobble
    W_, H_ = w + 2 * p, h + 2 * p
    yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
    edge = (_noise(W_, H_, 90 * loose, seed) - 0.5) * 30 * loose ** 2 + (_noise(W_, H_, 14, seed + 1, 2) - 0.5) * 7
    r = r or h * 0.34  # corners
    qx, qy = np.abs(xx - W_ / 2) - (w / 2 - r), np.abs(yy - H_ / 2) - (h / 2 - r)
    sd = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r + edge
    m = np.clip(0.5 - sd / 1.6, 0, 1)
    rim = np.exp(-np.clip(-sd, 0, None) / 5.0) * m
    bloom = _noise(W_, H_, 150, seed + 2, 4)
    a = m * (dens * (0.62 + 0.62 * bloom) + 0.05 * (_noise(W_, H_, 5, seed + 3, 2) - 0.5)) + rim * 0.30
    if dry:  # every bristle lifts off at its own place, the paper's tooth breaks the paint up before that
        rng = np.random.default_rng(seed + 9)
        k = H_ // 2 + 3
        ends = np.convolve(rng.random(k + 4), (0.25, 0.5, 0.25), "same")[2:-2]
        ends = np.interp(np.arange(H_) / 2, np.arange(k), ends).astype(np.float32)
        t = (xx - p) / (w * 0.20)  # 0 at the far left, 1 where the paint is whole
        lift = np.clip((t - (0.10 + 0.75 * ends[:, None])) * 4.5 + (_noise(W_, H_, 7, seed + 4, 2) - 0.5) * 1.6, 0, 1)
        a = a * np.where(t < 1, lift * np.clip(0.35 + t, 0, 1), 1)
    dark = np.clip(rim * 0.55 + (bloom - 0.5) * 0.5, 0, 1)
    c = np.array(col, np.float32)[None, None] * (1 - 0.30 * dark[..., None])
    return Image.fromarray(np.dstack([np.clip(c, 0, 255), np.clip(a, 0, 1) * 255]).astype(np.uint8)), p


_wash_c = lru_cache(maxsize=48)(_wash)


@_kept
def _water_bg(H, rtl):
    n = _noise(W, H, 6, 5, 2)  # the paper's tooth, lit from the top left
    gy, gx = np.gradient(n)
    bg = _img(_flat(W, H, WC_PAGE) + ((gx + gy) * 24)[..., None])
    k = 1.25 if H >= 1600 else 1 if H > 1200 else 0.8  # corner washes, clear of the text
    for x, y, w, h, c, s in ((-170, -190, 440, 300, WC[1], 21), (W - 250, -190, 440, 280, WC[0], 22),
                             (W - 250, H - 150 * k, 440, 330, WC[2], 23), (-190, H - 160 * k, 440, 330, WC[3], 24)):
        im, p = _wash(w, h * k, _mix(c, WHITE, 0.25), s, False, 0.42, 2.0)
        _put(bg, im, x - p, y - p)
    rng = np.random.default_rng(8)
    for j in range(40):  # splatter in the corners
        d = int(rng.choice([6, 8, 10, 14, 18], p=[.36, .28, .2, .11, .05]))
        x = abs(rng.normal(0, 95)) + 12
        y = abs(rng.normal(0, 75)) + 12
        _put(bg, _col(_disc(d), WC[int(rng.integers(4))], 0.55), x if j % 2 else W - x - d, y if j % 4 < 2 else H - y - d)
    return bg


def _water_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "opt":
        im, p = _wash_c(int(w), int(h), _mix(WC[k], WHITE, 0.18), 100 + 7 * k)
        if not lk["rtl"]:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        _put(lay, im, x - p, y - p)


def _water_tile(lay, x, y, s, k, letter, lk):
    im, p = _wash_c(s, s, WC_INK[k], 200 + k, False, 1.25)
    _put(lay, im, x - p, y - p)
    _letter_in(lay, x, y, s, letter, WHITE, 0.52)


def _water_badge(lay, x, y, d, i, lk):
    im, p = _wash_c(d + 8, d + 8, WC_NAVY, 301, False, 1.25)
    _put(lay, im, x - p - 4, y - p - 4)
    _number(lay, x, y, d, i, WHITE, 0.5)


# ---------------------------------------------------------------- Paper Cut: sheets of cut paper round a deep opening
PC = [(9, 72, 84), (18, 104, 112), (44, 138, 138), (104, 178, 166), (178, 214, 196)]  # front .. deepest
PC_PAGE, PC_INK, PC_ACC = (252, 245, 230), (10, 52, 62), (226, 88, 58)
PC_TILES = [(226, 88, 58), (18, 104, 112), (200, 126, 16), (112, 86, 150)]


@lru_cache(maxsize=4)
def _fibre(w, h, seed=1):
    """Paper fibres, about -1..1."""
    rng = np.random.default_rng(seed)
    a = rng.normal(0, 1, (h, w)).astype(np.float32)
    b = Image.fromarray(np.clip(a * 40 + 128, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1))
    return ((np.asarray(b, np.float32) - 128) / 14 + a * 0.45)[..., None]


def _paper(w, h, col, amp=4.0, off=0):
    f = _fibre(W, 1920)
    f = np.roll(f, (off * 37, off * 53), (0, 1)) if off else f
    return _flat(w, h, col) + f[:int(h), :int(w)] * amp


@_kept
def _cut_bg(H, rtl):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    a = _paper(W, H, PC_PAGE, 2.6)
    n, tall, square = len(PC), H >= 1600, H <= 1200
    head, step_t = (50, 32) if tall else (12, 11) if square else (18, 21)
    foot, step_b = (236, 13) if tall else (86, 5) if square else (150, 8)  # the footer sits on the front sheet
    for j in range(n - 1, -1, -1):  # from the deepest sheet to the front one
        sx, st, sb = 14 + 16 * j, head + step_t * j, foot + step_b * j
        r = 170 - 14 * j
        cy = (st + H - sb) / 2
        qx, qy = np.abs(xx - W / 2) - (W / 2 - sx - r), np.abs(yy - cy) - ((H - sb - st) / 2 - r)
        sd = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
        up = np.clip((cy - yy) / (H / 2) * 1.6 - 0.6, 0, 1)  # waves at the top, calmer at the sides and the bottom
        low = np.clip((yy - cy) / (H / 2) * 1.6 - 0.6, 0, 1)
        sd += (_noise(W, H, 300, 40 + j, 2) - 0.5) * (18 + (80 if square else 110) * up + (10 if square else 26) * low)
        m = np.clip(sd + 0.5, 0, 1)  # the sheet = everything outside its hole
        a *= (1 - 0.42 * _soft(np.roll(m, (16, 6), (0, 1)), 17) - 0.16 * _soft(np.roll(m, (4, 2), (0, 1)), 4))[..., None]
        lip = np.clip(1 - np.abs(sd - 1.4) / 1.6, 0, 1)  # the cut edge catches the light
        a = a * (1 - m[..., None]) + (_paper(W, H, PC[j], 4.0, j + 1) + lip[..., None] * 46) * m[..., None]
    return _img(a)


def _cut_piece(lay, m, x, y, col, off, k=1.0):
    """A piece of paper lying on the page: a soft and a close shadow."""
    _drop(lay, m, x, y, (10, 50, 60), 0.34 * k, 12, 4, 13)
    _drop(lay, m, x, y, (10, 50, 60), 0.28 * k, 3, 1, 3)
    im = _img(_paper(m.width, m.height, col, 2.4, off))
    im.putalpha(m)
    _put(lay, im, x, y)


def _cut_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "opt":
        _cut_piece(lay, _rr(int(w), int(h), 26), x, y, (255, 253, 247), 7 + k)


def _cut_tile(lay, x, y, s, k, letter, lk):
    _cut_piece(lay, _disc(s), x, y, PC_TILES[k], 12 + k, 0.8)
    _letter_in(lay, x, y, s, letter, WHITE, 0.5)


def _cut_badge(lay, x, y, d, i, lk):
    _cut_piece(lay, _disc(d), x, y, PC_ACC, 17, 0.8)
    _number(lay, x, y, d, i, WHITE, 0.48)


# ---------------------------------------------------------------- Zellige: star-and-cross tilework round a plaster page
ZL_IV, ZL_GROUT, ZL_BLUE, ZL_TEAL, ZL_SAF, ZL_RED, ZL_INK = (
    (250, 246, 236), (240, 234, 218), (22, 66, 140), (16, 120, 118), (226, 158, 40), (176, 62, 44), (16, 40, 86))
ZL_P = 72  # one tile = the width of the border: whole stars on every side


def _zellij(nx, ny, p, seed=2):
    """nx x ny eight-pointed stars (points touching) with crosses between them, light grout, a hand-glazed look."""
    s, w, h = 3, nx * p, ny * p
    big = Image.new("RGB", (w * s, h * s), ZL_TEAL)
    d = ImageDraw.Draw(big)
    rng = np.random.default_rng(seed)

    def star(cx, cy, r):
        return [((cx + (r if j % 2 == 0 else r * 0.7654) * math.cos(j * math.pi / 8)) * s,
                 (cy + (r if j % 2 == 0 else r * 0.7654) * math.sin(j * math.pi / 8)) * s) for j in range(16)]

    def glaze(c):
        k = rng.normal(1, 0.055)
        return tuple(int(max(0, min(255, v * k))) for v in c)

    g = 2.6  # half the grout
    for j in range(ny + 1):  # the crosses between four stars, a small light diamond in each
        for i in range(nx + 1):
            cx, cy, q = i * p, j * p, p * 0.18
            d.rectangle([(cx - p / 2) * s, (cy - p / 2) * s, (cx + p / 2) * s, (cy + p / 2) * s], fill=glaze(ZL_TEAL))
            d.polygon([((cx + a * q) * s, (cy + b * q) * s) for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1))], fill=ZL_GROUT)
    for j in range(ny):
        for i in range(nx):
            cx, cy, R = (i + .5) * p, (j + .5) * p, p / 2
            for r, c in ((R + g, ZL_GROUT), (R - g, glaze(ZL_BLUE)), (R * 0.66, ZL_GROUT),
                         (R * 0.66 - g * 1.4, glaze(ZL_SAF if (i + j) % 2 else ZL_RED)), (R * 0.26, (246, 240, 226))):
                d.polygon(star(cx, cy, r), fill=c)
    return big


@_kept
def _zel_bg(H, rtl):
    wall = _arr(_zellij(W // ZL_P, round(H / ZL_P), ZL_P).resize((W, H), Image.LANCZOS))
    bg = _img(wall * (0.93 + 0.14 * _noise(W, H, 46, 2, 2))[..., None])  # uneven glaze
    m = ZL_P
    w, h = W - 2 * m, H - 2 * m
    _drop(bg, _rr(w, h, 6), m, m, (10, 20, 50), 0.55, 10, 0, 3)
    for o, c in ((8, ZL_SAF), (4, ZL_INK)):
        bg.alpha_composite(_rrect(w + 2 * o, h + 2 * o, 8, c), (m - o, m - o))
    bg.paste(_grain(_flat(w, h, ZL_IV) * (0.975 + 0.035 * _noise(w, h, 300, 3, 4))[..., None], 2), (m, m))
    return bg


def _zel_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "opt":
        x, y, w, h = int(x), int(y), int(w), int(h)
        _shadow(lay, x, y, w, h, 18, ZL_INK, 40, 9, 6)
        lay.alpha_composite(_rrect(w, h, 18, (255, 254, 250)), (x, y))
        lay.alpha_composite(_outline(w, h, 18, ZL_BLUE, 3), (x, y))


def _zel_star(lay, x, y, s, fill, line):
    D = int(s * 1.16) // 2 * 2 + s % 2
    o, i = (D - s) // 2, max(5, int(s * 0.1))
    _put(lay, _star8(D, fill), x - o, y - o)
    _put(lay, _star8(D - 2 * i, line, 255, 2), x - o + i, y - o + i)


def _zel_tile(lay, x, y, s, k, letter, lk):
    _zel_star(lay, x, y, s, (ZL_BLUE, ZL_TEAL, ZL_RED, (166, 100, 6))[k], (250, 236, 200))
    _letter_in(lay, x, y, s, letter, WHITE, 0.42)


def _zel_badge(lay, x, y, d, i, lk):
    _zel_star(lay, x, y, d, ZL_BLUE, (245, 200, 110))
    _number(lay, x, y, d, i, WHITE, 0.42, 0.44)


# ---------------------------------------------------------------- Desert Night: crescent, stars and layered dunes
DN_CARD, DN_INK, DN_GOLD = (255, 246, 228), (34, 26, 70), (232, 150, 62)


@_kept
def _desert_bg(H, rtl):
    t = np.linspace(0, 1, H, dtype=np.float32)
    stops = [(0, (13, 16, 52)), (0.34, (38, 34, 96)), (0.56, (104, 58, 124)), (0.72, (206, 104, 108)),
             (0.84, (250, 172, 116)), (1, (255, 200, 140))]
    sky = np.stack([np.interp(t, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], -1)
    a = np.repeat(sky[:, None, :], W, 1).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    mx = 128 if rtl else W - 128  # the corner where the question's lines end
    my, mr = (210, 84) if H >= 1600 else (112, 58) if H > 1200 else (92, 48)
    d2 = (xx - mx) ** 2 + (yy - my) ** 2
    a += (np.exp(-d2 / (2.1 * mr) ** 2) * 0.24)[..., None] * np.array((255, 214, 180), np.float32)  # moonlight
    bg = _img(a)
    rng = np.random.default_rng(5)
    st = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(st)
    for _ in range(230):
        x, y = rng.uniform(0, W), rng.uniform(0, 1) ** 1.5 * H * 0.6
        r, al = rng.choice([1.3, 1.8, 2.6, 3.6], p=[.5, .3, .15, .05]), int(rng.uniform(110, 245))
        if 60 < x < W - 60 and y > my + 40:  # behind the text only faint specks: a star must not read as a letter's dot
            r, al = min(r, 1.6), al // 3
        if math.hypot(x - mx, y - my) > mr * 1.5:
            d.ellipse([2 * x - r, 2 * y - r, 2 * x + r, 2 * y + r], fill=(255, 246, 224, al))
    bg.alpha_composite(st.resize((W, H), Image.LANCZOS))
    off = 0.46 if rtl else -0.46

    def crescent(dc, s):
        dc.ellipse([0, 0, 2 * mr * s - 1, 2 * mr * s - 1], fill=255)
        dc.ellipse([off * mr * s, -0.16 * mr * s, (2 + off) * mr * s - 1, 1.84 * mr * s], fill=0)
    _put(bg, _col(_shape(2 * mr, 2 * mr, crescent), (255, 238, 200)), mx - mr, my - mr)
    # dunes, far to near: a sharp crest, the side away from the light in shade; the nearest is dark (footer on it)
    x = np.arange(W, dtype=np.float32)
    a = _arr(bg)
    near = 1 - (300 if H >= 1600 else 168 if H > 1200 else 118) / H
    for j, (base, amp, ph, lit, dark) in enumerate(((0.69, 46, 0.4, (226, 122, 104), (150, 72, 104)),
                                                    (0.75, 58, 2.3, (240, 146, 96), (138, 58, 90)),
                                                    (0.82, 56, 4.0, (206, 98, 78), (96, 38, 78)),
                                                    (near, 20, 5.6, (92, 38, 74), (62, 26, 66)))):
        crest = H * base - amp * (np.abs(np.sin(x / W * math.pi * (1.7 + 0.35 * j) + ph)) ** 1.5 * 1.6 - 0.6)
        crest -= 12 * np.sin(x / W * 9 + ph * 2)
        dy = yy - crest[None, :]
        side = np.convolve(np.pad(np.gradient(crest), 12, mode="edge"), np.ones(25) / 25, "valid")
        side = np.clip(0.5 + side * 1.3, 0, 1)[None, :, None]  # 1 = the lit side
        c = np.array(lit, np.float32) * side + np.array(dark, np.float32) * (1 - side)
        dep = np.clip(dy / 210, 0, 1)
        c = c * (1 - 0.30 * dep[..., None])
        c += (np.sin(dy * 0.42 + 5 * np.sin(x / 70 + j)[None, :]) * np.exp(-dep * 3) * 2.6)[..., None]  # ripples
        m = np.clip(dy + 0.5, 0, 1)[..., None]
        a = a * (1 - m) + c * m
    return _grain(a, 2.5)


def _desert_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "opt":
        x, y, w, h = int(x), int(y), int(w), int(h)
        r = min(h // 2, 64)
        _shadow(lay, x, y, w, h, r, (40, 10, 50), 120, 16, 12)
        lay.alpha_composite(_rrect(w, h, r, DN_CARD), (x, y))


def _desert_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_circle(s, (52, 40, 112)), (x, y))
    _letter_in(lay, x, y, s, letter, (255, 214, 140), 0.5)


def _desert_badge(lay, x, y, d, i, lk):
    lay.alpha_composite(_circle(d, DN_GOLD), (x, y))
    lay.alpha_composite(_ring(d - 12, (255, 226, 170), 2), (x + 6, y + 6))
    _number(lay, x, y, d, i, (44, 24, 60), 0.5)


# ---------------------------------------------------------------- Explorer Map: an old sea chart
MP_PAPER, MP_SEA, MP_CARD, MP_INK, MP_RED = ((240, 226, 194), (150, 188, 184), (252, 244, 222), (74, 46, 24),
                                             (160, 46, 32))


@_kept
def _map_bg(H, rtl):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    n = _noise(W, H, 420, 77, 5)
    for y0 in (190, H - 190) if H >= 1600 else (90, H - 115):  # open sea behind the header and the footer
        n -= 0.24 * np.exp(-((xx - W / 2) / 430) ** 4 - ((yy - y0) / 120) ** 2)
    lev = 0.5  # the coast
    sea = np.clip((lev - n) * 260 + 0.5, 0, 1)[..., None]
    a = _flat(W, H, MP_PAPER) * (1 - sea) + np.array(MP_SEA, np.float32) * sea
    gy, gx = np.gradient(n)
    g = np.sqrt(gx ** 2 + gy ** 2) + 2e-4

    def line(v, width, col, alpha):
        nonlocal a
        m = (np.clip(width - np.abs(n - v) / g + 0.5, 0, 1) * alpha)[..., None]
        a = a * (1 - m) + np.array(col, np.float32) * m

    line(lev, 1.7, (92, 62, 34), 0.85)
    for j in range(1, 6):  # ripples along the coast
        line(lev - 0.012 * j, 0.6, (92, 62, 34), 0.36 - 0.06 * j)
    for j in range(1, 9):  # height lines on land
        line(lev + 0.035 * j, 0.5, (160, 112, 62), 0.30)
    ed = np.clip(np.maximum(np.abs(xx - W / 2) / (W / 2), np.abs(yy - H / 2) / (H / 2)) - 0.72, 0, 1) / 0.28
    a *= (1 - 0.26 * np.clip(_noise(W, H, 260, 12, 4) - 0.45, 0, 1) - 0.20 * ed ** 2)[..., None]  # age
    bg = _grain(a, 4)
    d = ImageDraw.Draw(bg)  # the chart's frame: a degree scale, the same on every side, a square in each corner
    o, b = 20, 18  # outer edge / width of the scale
    ink = MP_INK + (255,)
    d.rectangle([o, o, W - 1 - o, H - 1 - o], fill=(246, 236, 208, 255), outline=ink, width=2)
    inner = [o + b, o + b, W - 1 - o - b, H - 1 - o - b]
    for a0, a1, horiz in ((o + b, W - o - b, True), (o + b, H - o - b, False)):
        k = round((a1 - a0) / 40) // 2 * 2 + 1  # an odd number of steps: dark at both ends
        for j in range(0, k, 2):
            p0, p1 = a0 + (a1 - a0) * j / k, a0 + (a1 - a0) * (j + 1) / k
            for e in ((o, o + b), ((H if horiz else W) - o - b, (H if horiz else W) - o)):
                d.rectangle([p0, e[0], p1 - 1, e[1] - 1] if horiz else [e[0], p0, e[1] - 1, p1 - 1], fill=ink)
    bg.paste(_grain(a, 4).crop((inner[0], inner[1], inner[2] + 1, inner[3] + 1)), (inner[0], inner[1]))
    d.rectangle(inner, outline=ink, width=2)
    d.rectangle([o, o, W - 1 - o, H - 1 - o], outline=ink, width=2)
    return bg


@lru_cache(maxsize=4)
def _compass(D):
    big = Image.new("RGBA", (D * 3, D * 3), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = D * 1.5
    for r, w_ in ((0.74, 6), (0.68, 3)):
        d.ellipse([c - c * r, c - c * r, c + c * r, c + c * r], outline=MP_INK + (255,), width=w_)
    for ln, off in ((0.66, 45), (0.98, 0)):
        for j in range(4):
            t = math.radians(off + 90 * j - 90)
            tip = (c + c * ln * math.cos(t), c + c * ln * math.sin(t))
            for s_, col in ((-1, MP_INK), (1, (246, 236, 208))):
                b = t + s_ * math.pi / 4
                d.polygon([(c, c), tip, (c + c * 0.17 * math.cos(b), c + c * 0.17 * math.sin(b))], fill=col + (255,),
                          outline=MP_INK + (255,))
    return big.resize((D, D), Image.LANCZOS)


@lru_cache(maxsize=32)
def _parchment(w, h, r, seed):
    im = _grain(_flat(w, h, MP_CARD) * (1 - 0.14 * np.clip(_noise(w, h, 200, seed, 4) - 0.4, 0, 1))[..., None], 3, seed)
    im.putalpha(_rr(w, h, r))
    return im


def _map_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    x, y, w, h = int(x), int(y), int(w), int(h)
    _drop(lay, _rr(w, h, 10), x, y, (60, 34, 10), 0.46, 12, 3, 9)
    _put(lay, _parchment(w, h, 10, 14 if kind == "q" else 5 + k), x, y)
    lay.alpha_composite(_outline(w - 14, h - 14, 5, MP_INK, 3 if kind == "q" else 2, 235), (x + 7, y + 7))
    if kind == "q":
        lay.alpha_composite(_outline(w - 32, h - 32, 2, MP_INK, 1, 170), (x + 16, y + 16))


def _map_tile(lay, x, y, s, k, letter, lk):
    lay.alpha_composite(_circle(s, MP_RED), (x, y))
    lay.alpha_composite(_ring(s - 10, (250, 232, 196), 2), (x + 5, y + 5))
    _letter_in(lay, x, y, s, letter, (255, 246, 224), 0.5)


def _map_badge(lay, x, y, d, i, lk):
    D = int(d * 1.6) // 2 * 2
    o = (D - d) // 2
    m = _shape(D, D, lambda dr, s: dr.ellipse([D * s * .12, D * s * .12, D * s * .88, D * s * .88], fill=255))
    _drop(lay, m, x - o, y - o, (60, 34, 10), 0.45, 10, 2, 7)
    _put(lay, _col(m, MP_CARD), x - o, y - o)
    _put(lay, _compass(D), x - o, y - o)
    s = int(d * 0.68) // 2 * 2
    x, y = x + (d - s) // 2, y + (d - s) // 2
    _put(lay, _circle(s, MP_RED), x, y)
    _put(lay, _ring(s, MP_INK, 3), x, y)
    _number(lay, x, y, s, i, (255, 246, 224), 0.54)


# ---------------------------------------------------------------- Golden Ticket: one cream ticket on deep red
TK_BG, TK_CREAM, TK_INK, TK_RED, TK_GOLD = (112, 18, 34), (255, 243, 216), (58, 14, 20), (176, 28, 40), (238, 178, 62)


def _burst(d, n, k):
    """A seal: a disc with n small points."""
    def dr(dd, s):
        c = d * s / 2
        dd.polygon([(c + c * (1 if j % 2 == 0 else k) * math.cos(math.pi * j / n - math.pi / 2),
                     c + c * (1 if j % 2 == 0 else k) * math.sin(math.pi * j / n - math.pi / 2)) for j in range(2 * n)],
                   fill=255)
    return _shape(d, d, dr)


@_kept
def _ticket_bg(H, rtl):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - (W - 1) / 2, yy - H * 0.42
    ray = 0.5 + 0.5 * np.clip(np.sin((np.arctan2(dy, dx) + math.pi / 2) * 18 + math.pi / 2) * np.hypot(dx, dy) / 18, -1, 1)
    a = np.array(TK_BG, np.float32)[None, None] * (1 + 0.16 * ray)[..., None]
    return _grain(a * (1.22 - 0.85 * np.hypot(dx / W, dy / H))[..., None], 4)


def _ticket_sheet(lay, x, y, w, h, cut, lk):
    """The ticket: perforated short edges, a round notch on both sides of the tear line, two printed frames."""
    x, y, w, h, cut, nr = int(x), int(y), int(w), int(h), int(cut), 30

    def dr(d, s):
        d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], 30 * s, fill=255)
        for j in range(24):  # evenly spaced, the same distance from both corners
            cx = 48 + j * (w - 96) / 23
            for yy in (0, h):
                d.ellipse([(cx - 9) * s, (yy - 9) * s, (cx + 9) * s, (yy + 9) * s], fill=0)
        for cx in (0, w):
            d.ellipse([(cx - nr) * s, (cut - nr) * s, (cx + nr) * s, (cut + nr) * s], fill=0)
    m = _shape(w, h, dr)
    _drop(lay, m, x, y, (30, 0, 6), 0.55, 24, 0, 20)
    im = _grain(_flat(w, h, TK_CREAM) * (0.965 + 0.05 * _noise(w, h, 260, 8, 4))[..., None], 3)
    im.putalpha(m)
    _put(lay, im, x, y)
    n = (w - 2 * nr - 36) // 26
    x0 = x + (w - (n * 26 - 13)) // 2
    d = ImageDraw.Draw(lay)
    for q in range(n):  # the tear line
        d.rounded_rectangle([x0 + q * 26, y + cut - 2, x0 + q * 26 + 13, y + cut + 2], 2, fill=TK_RED + (255,))
    for y0, y1 in ((y + 24, y + cut - 24), (y + cut + 24, y + h - 24)):
        lay.alpha_composite(_outline(w - 48, y1 - y0, 14, TK_RED, 3), (x + 24, y0))


def _ticket_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    if kind == "opt" and k >= (2 if lk["grid_on"] else 1):  # a dotted rule between the answers
        d = ImageDraw.Draw(lay)
        n = (int(w) - 40) // 13
        x0, yy = int(x + (w - n * 13 + 9) / 2), int(y - lk["pads"][3] / 2)
        for q in range(n):
            d.ellipse([x0 + q * 13, yy - 2, x0 + q * 13 + 4, yy + 2], fill=_mix(TK_CREAM, TK_RED, 0.6) + (255,))


def _ticket_tile(lay, x, y, s, k, letter, lk):
    s2 = int(s * 1.1) // 2 * 2 + s % 2
    o = (s2 - s) // 2
    _put(lay, _col(_burst(s2, 18, 0.90), TK_RED), x - o, y - o)
    _letter_in(lay, x, y, s, letter, TK_CREAM, 0.48)


def _ticket_badge(lay, x, y, d, i, lk):
    D = int(d * 1.22) // 2 * 2 + d % 2
    o = (D - d) // 2
    m = _burst(D, 22, 0.91)
    _drop(lay, m, x - o, y - o, (30, 0, 6), 0.5, 8, 0, 6)
    _put(lay, _col(m, TK_GOLD), x - o, y - o)
    _put(lay, _ring(D - 28, (150, 84, 14), 2), x - o + 14, y - o + 14)
    _number(lay, x, y, d, i, TK_INK, 0.5)


# ---------------------------------------------------------------- Sticky Notes: paper notes on a pale wooden desk
NT = [(255, 228, 110), (255, 182, 192), (164, 222, 248), (190, 234, 162)]
NT_INK, NT_WOOD = (40, 44, 68), (226, 204, 174)


@_kept
def _notes_bg(H, rtl):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    bend = np.asarray(Image.fromarray(_noise(W // 4, H, 180, 4)).resize((W, H), Image.BICUBIC))
    streak = np.asarray(Image.fromarray(_noise(W, 60, 10, 6)).resize((W, H), Image.BICUBIC))
    v = np.sin(xx / 23 + bend * 9) * 0.5 + (streak - 0.5) * 3  # long grain, bent a little
    a = np.array(NT_WOOD, np.float32)[None, None] + (v * 6.5)[..., None] * np.array((1, 1.05, 1.15), np.float32)
    for j, (x, x1) in enumerate(((0, 262), (262, 818), (818, W))):  # three planks
        a[:, x:x1] *= 1 + (0.018 if j == 1 else -0.018)
        if x:
            a *= (1 - 0.34 * np.exp(-((xx - x) / 1.6) ** 2))[..., None]
    return _grain(a * (1.05 - 0.10 * xx / W - 0.14 * yy / H)[..., None], 2.5)


def _note(w, h, col, seed):
    """One note: flat at its glued top, the paper turning away from the light near the bottom, its lower edge bowed."""
    t = (np.arange(h, dtype=np.float32) / h)[:, None]
    sh = 1.03 - 0.10 * t ** 3 + 0.30 * np.clip(t - 0.9, 0, 1) - 0.045 * np.exp(-((t * h - h * 0.10) / 12) ** 2)
    im = _grain(_flat(w, h, col) * np.repeat(sh, w, 1)[..., None], 2.2, seed)

    def edge(d, s):
        low = [(w * s * u / 20, (h - 7 + 6 * math.sin(math.pi * u / 20)) * s) for u in range(20, -1, -1)]
        d.polygon([(0, 0), (w * s, 0)] + low, fill=255)
    m = _shape(w, h, edge)
    im.putalpha(m)
    return im, m


@lru_cache(maxsize=2)
def _washi(rot):
    """A strip of see-through tape with slanted lines."""
    tp = Image.new("RGBA", (190 * 2, 54 * 2), (244, 214, 150, 190))
    d = ImageDraw.Draw(tp)
    for q in range(-120, 400, 44):
        d.line([(q, 108), (q + 108, 0)], fill=(255, 238, 196, 200), width=16)
    tp = tp.rotate(rot, Image.BICUBIC, expand=True)
    return tp.resize((tp.width // 2, tp.height // 2), Image.LANCZOS)


def _notes_card(lay, x, y, w, h, r, lk, light, kind="opt", k=0):
    x, y, w, h = int(x), int(y), int(w), int(h)
    if kind == "q":  # an index card held with tape
        m = _rr(w, h, 10)
        _drop(lay, m, x, y, (70, 44, 20), 0.42, 16, 3, 13)
        _drop(lay, m, x, y, (70, 44, 20), 0.35, 3, 1, 2)
        im = _grain(_flat(w, h, (255, 254, 250)), 1.6)
        im.putalpha(m)
        _put(lay, im, x, y)
        for cx, rot in ((x + 34, 38), (x + w - 34, -38)):
            tp = _washi(rot)
            _put(lay, tp, cx - tp.width // 2, y + 16 - tp.height // 2)
        return
    im, m = _note(w, h, NT[k], 40 + k)
    c = _shape(w, h, lambda d, s: d.polygon([(14 * s, h * .55 * s), ((w - 14) * s, h * .55 * s), ((w - 6) * s, (h - 4) * s),
                                             (w * .5 * s, (h - 26) * s), (6 * s, (h - 4) * s)], fill=255), 1)
    _drop(lay, c, x, y, (60, 36, 14), 0.75, 9, 2, 14)  # the lifted lower corners
    _drop(lay, m, x, y, (60, 36, 14), 0.30, 5, 1, 3)
    _put(lay, im, x, y)


def _notes_tile(lay, x, y, s, k, letter, lk):
    """The letter in a ring drawn by pen."""
    def ring(d, q):
        c, pts = s * q / 2, []
        for j in range(75):
            a = j / 64 * 2 * math.pi - 1.2
            rr = c * (0.88 + 0.04 * math.sin(a * 2 + k) + 0.04 * (j / 64)) - 2 * q
            pts.append((c + rr * math.cos(a), c + rr * math.sin(a)))
        d.line(pts, fill=255, width=int(4.2 * q), joint="curve")
    _put(lay, _col(_shape(s, s, ring, 4), NT_INK), x, y)
    _letter_in(lay, x, y, s, letter, NT_INK, 0.5)


@lru_cache(maxsize=4)
def _pin(d, col):
    """A glossy ball lit from the top left."""
    yy, xx = np.mgrid[0:d, 0:d].astype(np.float32)
    u, v = (xx - (d - 1) / 2) / (d / 2), (yy - (d - 1) / 2) / (d / 2)
    z = np.sqrt(np.clip(1 - u ** 2 - v ** 2, 0, 1))
    dif = np.clip(-0.42 * u - 0.62 * v + 0.66 * z, 0, 1)
    c = np.array(col, np.float32)
    a = c * (0.50 + 0.62 * dif)[..., None]
    gl = np.exp(-((u + 0.34) ** 2 + (v + 0.46) ** 2) / 0.035)
    a += (255 - a) * (gl * 0.75)[..., None]
    im = _img(a)
    im.putalpha(_disc(d))
    return im


def _notes_badge(lay, x, y, d, i, lk):
    _shadow(lay, x + 6, y + 4, d - 8, d - 4, d // 2, (70, 30, 10), 150, 9, 12)
    _put(lay, _pin(d, (214, 44, 52)), x, y)
    _number(lay, x, y, d, i, WHITE, 0.5)


# ---------------------------------------------------------------- the designs
# Keys added to those of quiz_cards.LOOKS (sizes are for the 4:5 post; a tuple = Story, 4:5, square):
#   font       the design's own font family, used while no font is chosen     type       type size factor
#   pads       over / under the question, question - options, between options  x0         page margin
#   q_side     room beside the question's lines                                fill       free height given to the options
#   badge_in   the number stands over the question, badge_gap above it         opt_inks   one ink per option
#   top_pad, head_dy, foot, clear   question / header / footer's end / options' end: clear of a page frame
#   opt_end    free end of an option card (the dry end of a brush stroke)      notes      2 x 2 leaning notes (degrees)
#   sheet_fn, opt_inset, tail       one sheet under question and options, options in from its edges, room at its end
LOOKS = {
    "watercolour": dict(font="Tajawal", bg=WC_PAGE, ink=(28, 40, 74), opt_inks=WC_INK, soft=(76, 86, 116),
                        foot_ink=(28, 40, 74), shadow=(60, 60, 90), card=WC_PAGE, chip=WC_NAVY, chip_ink=WHITE, pill=WHITE,
                        dot=WC_NAVY, dot_off=(206, 212, 224), accent=(214, 84, 76), bg_fn=_water_bg, card_fn=_water_card,
                        tile_fn=_water_tile, badge_fn=_water_badge, x0=70, q_side=30, badge_in=True, badge_gap=36,
                        opt_end=84, foot=48, below=8, pads=(0, 0, 50, 26), fill=0.4),
    "papercut": dict(font="Tajawal", bg=PC_PAGE, ink=PC_INK, soft=PC_PAGE, foot_ink=PC_PAGE, shadow=(10, 50, 60), card=WHITE,
                     chip=PC_INK, chip_ink=PC_PAGE, pill=WHITE, pill_ink=PC_INK, dot=PC_INK, dot_off=(206, 214, 200),
                     accent=PC_ACC, bg_fn=_cut_bg, card_fn=_cut_card, tile_fn=_cut_tile, badge_fn=_cut_badge, x0=124,
                     q_side=8, badge_in=True, badge_gap=32, top_pad=62, head_dy=(92, 92, 40), foot=44,
                     clear=(326, 214, 134), pads=(0, 0, 42, 20), fill=0.4),
    "zellige": dict(font="NotoKufiArabic", bg=ZL_IV, ink=ZL_INK, soft=(96, 88, 70), shadow=ZL_INK, card=ZL_IV, chip=ZL_BLUE,
                    chip_ink=WHITE, pill=WHITE, dot=ZL_BLUE, dot_off=(222, 212, 190), accent=ZL_SAF, bg_fn=_zel_bg,
                    card_fn=_zel_card, tile_fn=_zel_tile, badge_fn=_zel_badge, x0=112, q_side=8, badge_in=True, badge_gap=38,
                    top_pad=58, head_dy=48, foot=108, pads=(0, 0, 40, 20), fill=0.4),
    "desert": dict(font="Cairo", bg=(13, 16, 52), ink=(255, 248, 234), opt_ink=DN_INK, soft=(255, 232, 204),
                   foot_ink=(255, 248, 234), shadow=(20, 6, 40), card=DN_CARD, chip=DN_GOLD, chip_ink=DN_INK, pill=DN_CARD,
                   pill_ink=DN_INK, dot=DN_GOLD, dot_off=(84, 70, 140), accent=(255, 240, 210), bg_fn=_desert_bg,
                   card_fn=_desert_card, tile_fn=_desert_tile, badge_fn=_desert_badge, dark=True, x0=70, q_side=30,
                   badge_in=True, badge_gap=34, foot=48, pads=(0, 0, 56, 24), fill=0.4, type=1.06),
    "explorer": dict(font="NotoNaskhArabic", bg=MP_PAPER, ink=MP_INK, soft=(64, 40, 20), shadow=(60, 34, 10), card=MP_CARD,
                     chip=MP_INK, chip_ink=MP_CARD, pill=MP_CARD, dot=MP_INK, dot_off=(214, 196, 158), accent=MP_RED,
                     bg_fn=_map_bg, card_fn=_map_card, tile_fn=_map_tile, badge_fn=_map_badge, x0=84, q_side=54, top_pad=34,
                     head_dy=14, foot=66, pads=(98, 48, 34, 20), fill=0.4, type=1.2),
    "ticket": dict(font="Lalezar", bg=TK_BG, ink=TK_INK, soft=(246, 214, 160), foot_ink=TK_CREAM, shadow=(30, 0, 6),
                   card=TK_CREAM, chip=TK_GOLD, chip_ink=TK_INK, pill=TK_CREAM, pill_ink=TK_INK, dot=TK_GOLD,
                   dot_off=(150, 50, 62), accent=TK_CREAM, bg_fn=_ticket_bg, sheet_fn=_ticket_sheet, card_fn=_ticket_card,
                   tile_fn=_ticket_tile, badge_fn=_ticket_badge, dark=True, pads=(92, 58, 66, 12), opt_inset=34, tail=36,
                   below=12, foot=50, fill=0.5),
    "notes": dict(font="Marhey", bg=NT_WOOD, ink=NT_INK, soft=(84, 56, 30), foot_ink=(60, 40, 22), shadow=(70, 44, 20),
                  card=WHITE, chip=NT_INK, chip_ink=WHITE, pill=WHITE, dot=NT_INK, dot_off=(196, 170, 134),
                  accent=(214, 44, 52), bg_fn=_notes_bg, card_fn=_notes_card, tile_fn=_notes_tile, badge_fn=_notes_badge,
                  notes=(-1.4, 1.2, 1.0, -1.6), pads=(88, 50, 34, 30), fill=0.6, x0=66, foot=44),
}
