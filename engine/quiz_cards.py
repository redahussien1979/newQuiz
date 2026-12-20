"""🖼️ Quiz Images tab: a still picture of one question and its options (no answer), drawn for reading — big, clear
type on clean cards. Independent of the videos: its own questions (Excel sheet or text) and settings. Design "Premium": soft paper background with two blurred colour
glows, a white question card with a numbered badge, one white card per option with a coloured letter tile.
One text size for the question and ONE size for all its options (the biggest that fits), every element placed by
its ink, the whole block centred between the header and the footer."""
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


def _card(frame, x, y, w, h, r, lk, light):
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


def _fit_question(txt, max_w, top=88, max_h=10 ** 6):
    """Size and lines of the question: for 1 to 8 lines the biggest size that fits the width (lines balanced) and
    the height max_h, then the best of them — fewer lines win unless they cost a lot of size."""
    best = None
    for n_lines in range(1, 9):
        for size in range(top, 27, -2):
            pitch = int(size * 1.42)
            if pitch * (n_lines - 1) + size * 1.35 > max_h:
                continue
            if text_width(txt, size, "Black") > n_lines * max_w:  # cannot fit in n_lines: smaller
                continue
            lines = _balanced(txt, size, "Black", max_w, n_lines)
            if lines and all(text_width(l, size, "Black") <= max_w for l in lines):
                n_l = len(lines)  # 2-3 lines cost some size; past 3 only a little more (long questions)
                score = size * (1 - 0.15 * min(n_l - 1, 2)) - 1.5 * max(0, n_l - 3)
                if best is None or score > best[0]:
                    best = (score, size, lines)
                break
    _, size, lines = best or (0, 28, wrap(txt, 28, "Black", max_w))
    return size, lines, int(size * 1.42)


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


def draw_question(q, i, n, lang="ar", handle="", look="light", size="story", header=("count", "level", "progress"),
                  cta=None):
    """One picture of question i (0-based) of n with its options, no answer. size = "story" 1080x1920,
    "facebook" 1080x1350 (4:5 feed post) or "square" 1080x1080. Long text: the question wraps to as many as 8
    balanced lines, long options to 2, and both shrink together until the whole block fits the page.
    header = the top parts to show (HEADER_PARTS keys); a part left out gives its room to the question block.
    lang "auto" = Arabic when the question has Arabic letters; cta = the bottom line (None = the default one)."""
    if lang == "auto":
        lang = "ar" if core.is_rtl(q["q"]) else "en"
    cta = CTA.get(lang, CTA["en"]) if cta is None else str(cta).strip()
    H = SIZES.get(size, SIZES["story"])[1]
    tall = H >= 1600
    lk = LOOKS.get(look, LOOKS["light"])
    light = look != "dark"
    rtl = lang == "ar"
    L = S(lang)
    frame = _background(lk, light, H)

    # ---- header (each part optional): "Question i of n" chip + difficulty pill on one row, progress bars under it
    header = set(header or ())
    y_chip, ch, fs = (130, 84, 42) if tall else (54, 70, 36)
    row = []
    if "count" in header:
        chip_t, cb = _line(L["question"].format(i=i + 1, n=n), fs, lk["chip_ink"], "Bold")
        cw = chip_t.width + 70
        chip = _rrect(cw, ch, ch // 2, lk["chip"])
        chip.alpha_composite(chip_t, ((cw - chip_t.width) // 2, ch // 2 + int(fs * 0.36) - cb))
        row.append((chip, False))
    if "level" in header and q.get("level"):
        col = LEVEL_COLS[q["level"]]
        lt, lb = _line(L["levels"][q["level"]], fs - 4, lk["ink"], "Bold")
        dot = 18
        lw = lt.width + dot + 70
        pill = _rrect(lw, ch, ch // 2, lk["card"])
        dx = (lw - 28 - dot) if rtl else 28
        ImageDraw.Draw(pill).ellipse([dx, (ch - dot) // 2, dx + dot, (ch + dot) // 2], fill=col + (255,))
        pill.alpha_composite(lt, (26 if rtl else 28 + dot + 14, ch // 2 + int((fs - 4) * 0.36) - lb))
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
                bar = _rrect(dw, 10, 5, (TILES[i % 4] if kk == i else lk["dot"]) if on else lk["dot_off"])
                frame.alpha_composite(bar, (x + k * (dw + gap), y_bars))
        else:  # too many questions for bars: one slim line, filled up to this question (from the right in Arabic)
            lw = 600
            x = (W - lw) // 2
            frame.alpha_composite(_rrect(lw, 10, 5, lk["dot_off"]), (x, y_bars))
            fw = max(10, round(lw * (i + 1) / n))
            frame.alpha_composite(_rrect(fw, 10, 5, TILES[i % 4]), (x + lw - fw if rtl else x, y_bars))
        y_end = y_bars + 10
    y_bars = y_end - 10  # the block below starts from here

    # ---- room for the question block: under the bars (+ half the number badge), above the footer
    square = H < 1200
    badge = 116 if tall else 96
    TOP = y_bars + 10 + (90 if tall else 34) + badge // 2
    BOT = H - (250 if tall else 100 if square else 150)
    avail = BOT - TOP

    pad_top, pad_bot = (100, 80) if tall else (76, 54) if not square else (68, 44)  # the number badge sits in the top padding
    gap_q, gap_o = (64, 30) if tall else (36, 18)
    q_top, o_top, o_min = (88, 70, 150) if tall else (76, 60, 116 if not square else 104)
    tile_max = 104 if tall else 84
    full_w = X1 - X0 - tile_max - 110  # text room in a full-width option card
    half_w = (X1 - X0 - gap_o) // 2 - tile_max - 90  # in a 2 x 2 grid card (square pictures)
    grid = square and len(q["opts"]) == 4 and all(text_width(o, 40, "Bold") <= half_w for o in q["opts"])

    def options(o_size):
        os_, ls = _fit_options(q["opts"], half_w if grid else full_w, o_size)
        op = int(os_ * 1.42)
        hs = [max(int(o_min * os_ / o_top), os_ + (64 if tall else 46) + op * (len(x) - 1)) for x in ls]
        hs = [max(hs)] * len(hs)  # every option card the same height
        if grid:  # two rows of two
            total = hs[0] * 2 + gap_o
        else:
            total = sum(hs) + gap_o * (len(hs) - 1)
        return os_, ls, op, hs, total

    # every option size from the biggest down: the question gets the height left; keep the pair where the
    # smaller of (question size, 1.25 x option size) is biggest — big type for both, the question a bit bigger
    best = None
    for o_size in range(o_top, 21, -2):
        os_, ls, op, hs, total = options(o_size)
        rest = avail - pad_top - pad_bot - gap_q - total
        if rest < 30:
            continue
        qs_, ql, qp = _fit_question(q["q"], X1 - X0 - 120, q_top, rest)
        est = qp * (len(ql) - 1) + qs_ * 1.35
        if est > rest:
            continue
        score = min(qs_, 1.25 * os_) + 0.01 * os_
        if best is None or score > best[0]:
            best = (score, o_size, qs_, ql, qp)
    if best is None:  # nothing fits: smallest of both, the block is scaled down below
        best = (0, 22) + _fit_question(q["q"], X1 - X0 - 120, 28, 10 ** 6)
    _, o_size, qs, qlines, pitch = best
    os_, olines, opitch, opt_h, opt_total = options(o_size)

    qlay = Image.new("RGBA", (W, pitch * len(qlines) + 4 * qs), (0, 0, 0, 0))
    for k, line in enumerate(qlines):
        li, base = _line(line, qs, lk["ink"])
        qlay.alpha_composite(li, ((W - li.width) // 2, 2 * qs + k * pitch - base))
    box = qlay.getchannel("A").getbbox()
    qlay = qlay.crop((0, box[1], W, box[3]))
    q_h = pad_top + qlay.height + pad_bot
    block = q_h + gap_q + opt_total

    # ---- the block (question card, badge, options) on its own layer: scaled down if it is still too tall
    m = 80  # room for the shadows and the badge
    lay = Image.new("RGBA", (W, block + 2 * m), (0, 0, 0, 0))
    y = m
    _card(lay, X0, y, X1 - X0, q_h, 56, lk, light)
    bx, by = W // 2 - badge // 2, y - badge // 2
    _shadow(lay, bx, by, badge, badge, badge // 2, TILES[i % 4], 90, 14, 8)
    ring = _circle(badge, lk["card"])
    ring.alpha_composite(_circle(badge - 16, TILES[i % 4]), (8, 8))
    num = _t(str(i + 1), int(badge * 0.5), (255, 255, 255))
    ring.alpha_composite(num, ((badge - num.width) // 2, (badge - num.height) // 2))
    lay.alpha_composite(ring, (bx, by))
    lay.alpha_composite(qlay, (0, y + pad_top))
    y += q_h + gap_q

    # ---- options: a column of full-width cards, or a 2 x 2 grid (square pictures with short options)
    cw_ = (X1 - X0 - gap_o) // 2 if grid else X1 - X0
    for k, (ls, h) in enumerate(zip(olines, opt_h)):
        if grid:  # reading order: first card on the right in Arabic
            col_k = (1 - k % 2) if rtl else k % 2
            cx0, cy0 = X0 + col_k * (cw_ + gap_o), y + (0 if k < 2 else opt_h[0] + gap_o)
        else:
            cx0, cy0 = X0, y
        _card(lay, cx0, cy0, cw_, h, min(40, h // 3), lk, light)
        tile = min(tile_max, h - 36)
        tx = (cx0 + cw_ - 24 - tile) if rtl else (cx0 + 24)
        lay.alpha_composite(_rrect(tile, tile, int(tile * 0.29), TILES[k]), (tx, cy0 + (h - tile) // 2))
        let = _t(L["letters"][k], int(tile * 0.58), (255, 255, 255))
        lay.alpha_composite(let, (tx + (tile - let.width) // 2, cy0 + (h - let.height) // 2))
        n_l = len(ls)
        for j, line in enumerate(ls):
            li, base = _line(line, os_, lk["ink"], "Bold")
            bl = cy0 + h // 2 + int((j - (n_l - 1) / 2) * opitch) + int(os_ * 0.36)  # baseline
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

    # ---- footer: call to answer + handle (square: on one line)
    if square:
        parts = [_line(cta, 32, lk["soft"], "Bold")] if cta else []
        if handle:
            parts.append(_line(handle, 30, lk["ink"], "Bold"))
        if rtl:
            parts = parts[::-1]  # drawn left to right: the Arabic call on the right, read first
        sep = 44
        x = (W - sum(im.width for im, _ in parts) - sep * (len(parts) - 1)) // 2
        for k, (im, base) in enumerate(parts):
            frame.alpha_composite(im, (x, H - 50 - base))
            x += im.width
            if k < len(parts) - 1:
                ImageDraw.Draw(frame).ellipse([x + sep // 2 - 4, H - 66, x + sep // 2 + 4, H - 58],
                                              fill=lk["soft"] + (255,))
                x += sep
        return frame.convert("RGB")
    ct = _t(cta, 40 if tall else 34, lk["soft"], "Bold") if cta else None
    ht = _t(handle, 34 if tall else 30, lk["ink"], "Bold") if handle else None
    if ct and ht:
        fy = H - (200 if tall else 112)
        frame.alpha_composite(ct, ((W - ct.width) // 2, fy))
        frame.alpha_composite(ht, ((W - ht.width) // 2, fy + ct.height + (24 if tall else 16)))
    elif ct or ht:
        one = ct or ht
        frame.alpha_composite(one, ((W - one.width) // 2, H - (150 if tall else 80) - one.height // 2))
    return frame.convert("RGB")


# ---------------------------------------------------------------- questions in, pictures out
EXAMPLE = ("كم عدد عظام جسم الإنسان البالغ؟\n186\n206\n226\n306\n! easy\n\n"
           "ما أكبر كوكب في المجموعة الشمسية؟\nزحل\nنبتون\nالمشتري\n! medium\n\n"
           "في أي مدينة تأسست جامعة القرويين؟\nالقيروان\nبغداد\nالقاهرة\nفاس\n! medium\n\n"
           "ما الفلز السائل في درجة حرارة الغرفة؟\nالزئبق\nالرصاص\nالصوديوم\n! hard\n\n"
           "كم يستغرق ضوء الشمس ليصل إلى الأرض؟\nنحو 30 ثانية\nنحو 8 دقائق\nنحو ساعة\nنحو يوم كامل\n! easy")


def parse_text(text):
    """Questions typed in the tab: blocks split by an empty line — question line, then 2-4 option lines, optional
    '! easy|medium|hard' (or سهل / متوسط / صعب). A '*' (correct mark) and '>' explanation lines are allowed and
    ignored: no answer is shown. Returns (items, problems)."""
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
        lines = [l for l in lines if not l.startswith((">", "»", "!"))]
        opts = [o.strip("*").strip() for o in lines[1:]]
        opts = [o for o in opts if o]
        if not lines or len(opts) < 2:
            problems.append(f"Question {n}: write the question, then 2-4 options on separate lines — skipped")
            continue
        if len(opts) > 4:
            problems.append(f"Question {n}: only the first 4 options are used")
        items.append(dict(q=lines[0], opts=opts[:4], level=level))
    return items, problems


def make_images(items, out_dir, progress=None, **opts):
    """One PNG per question (q01.png …, numbered across all the questions), drawn by draw_question(**opts).
    Returns the file paths in order."""
    os.makedirs(out_dir, exist_ok=True)
    n = len(items)
    digits = max(2, len(str(n)))
    paths = []
    for i, q in enumerate(items):
        core.check_stop()
        path = os.path.join(out_dir, f"q{i + 1:0{digits}d}.png")
        draw_question(q, i, n, **opts).save(path)
        paths.append(path)
        if progress:
            progress((i + 1) / n)
    return paths
