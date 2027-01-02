"""🖼️ Image posts -> 🎬 videos: the voice of every word — picked, listened to and approved in the page's own table.

Independent of every other page: its own ElevenLabs settings, its own clips, all in DATA_DIR/posts_voice/
(`store.json` + the MP3s; the API key stays on this computer, never in a project or a video). Only the key is taken
over once from 🔑 ElevenLabs voice (English Texts) when this page has none yet.

store.json = {"settings": {…}, "voices": [[id, name, kind, sample url]], "words": {key: record}}. A word's record:
  voice   its own voice id ("" = the voice for all words)
  say, say_def, say_ar   what to read instead of the word / its meaning / its Arabic ("" = as in the sheet)
  takes   [take, …] newest last: {"sig": how it was made, "voice": name, "parts": {"en" / "def" / "ar": [text, file]},
          "of": {part: the sheet's own text it was made for}}
          or your own recording {"own": file name, "parts": {"all": ["", file]}}
  cur     the take shown when one was picked by hand (‹ ›) or approved, else None = the newest one made the way the
          settings say now
  ok      approved: this very take is used in the videos, whatever is changed in the settings later
A word is found again by its text, so approvals survive a new upload of the sheet, a restart and a new app version."""
import hashlib
import json
import os
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import elevenlabs as el
from .word_import import _sentence

PARTS = [("The word", "en"), ("English meaning", "def"), ("Arabic meaning", "ar")]
DEFAULTS = {"api_key": "", "voice": "", "ar_voice": "", "model": el.DEFAULTS["model"], "speed": 1.0, "stability": 0.5,
            "similarity": 0.75, "read": ["en", "def"]}
SAY = {"en": "say", "def": "say_def", "ar": "say_ar"}  # ✏️ other words to read, for every part
AUDIO = (".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm", ".mp4")
HEARD = "heard"  # folder: every clip as the videos play it, for the table's ▶ (post_video.heard)
WORKERS = 4    # voices made at the same time (a smaller plan answers "busy": those simply try again)
KEEP = 8       # takes kept per word

_LOCK = threading.RLock()
_busy, _errors = set(), {}  # word keys being made now / what went wrong last
_stop = threading.Event()
_count = [0, 0]             # 🎙️ Make voices: how many are ready, of how many (0 = not running)


def making():
    return f"{_count[0]} of {_count[1]}" if _count[1] else ""


# ---------------------------------------------------------------- the store
def folder(data_dir):
    return os.path.join(data_dir, "posts_voice")


def _path(data_dir):
    return os.path.join(folder(data_dir), "store.json")


def load(data_dir):
    with _LOCK:
        try:
            with open(_path(data_dir), encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        st = st if isinstance(st, dict) else {}
        s = dict(DEFAULTS)
        s.update({k: v for k, v in (st.get("settings") or {}).items() if k in DEFAULTS and v is not None})
        if not s["api_key"] or not s["voice"]:  # first time here: start from the key (+ voice) you already saved
            old = el.load_settings(data_dir)
            s["api_key"] = s["api_key"] or old["api_key"]
            s["voice"] = s["voice"] or old["voice_id"]
            if not st.get("voices") and old["voice_id"]:
                st["voices"] = [[old["voice_id"], old["voice_name"] or old["voice_id"], "", ""]]
        return {"settings": s, "voices": st.get("voices") or [], "models": st.get("models") or [],
                "words": st.get("words") or {}}


def _save(data_dir, st):
    os.makedirs(folder(data_dir), exist_ok=True)
    tmp = _path(data_dir) + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    for n in range(10):
        try:
            return os.replace(tmp, _path(data_dir))
        except PermissionError:  # Windows: OneDrive / the virus scanner is just reading the old one
            if n == 9:
                raise
            time.sleep(0.05)


def save_settings(data_dir, **kw):
    """Keep changed settings. Words that are not approved follow them (a take picked by hand is let go)."""
    with _LOCK:
        st = load(data_dir)
        new = {k: v for k, v in kw.items() if k in DEFAULTS and v is not None}
        changed = any(st["settings"][k] != v for k, v in new.items() if k not in ("api_key", "read"))
        st["settings"].update(new)
        if changed:
            for r in st["words"].values():
                if not r.get("ok") and not _own(r):
                    r["cur"] = None
        _save(data_dir, st)
        return st["settings"]


def _update(data_dir, key, fn):
    """fn(record, store) changes one word's record; saved at once."""
    with _LOCK:
        st = load(data_dir)
        r = st["words"].setdefault(key, {"voice": "", "say": "", "takes": [], "cur": None, "ok": False})
        out = fn(r, st)
        _save(data_dir, st)
        return out


def _own(r):
    c = r.get("cur")
    return c is not None and c < len(r["takes"]) and bool(r["takes"][c].get("own"))


def load_voices(data_dir, key):
    """Every voice of the account with its free sample (+ the models it can use) -> how many voices. Saved, so the
    page has them next time."""
    out, token = [], None
    try:
        while len(out) < 1000:
            data = el._request("/v2/voices?page_size=100" + (f"&next_page_token={token}" if token else ""), key)
            out += data.get("voices") or []
            token = data.get("next_page_token") if data.get("has_more") else None
            if not token:
                break
    except RuntimeError:
        if out:
            raise
        out = el._request("/v1/voices", key).get("voices") or []  # the older list of the same voices
    seen, voices = set(), []
    for v in out:
        vid = v.get("voice_id")
        if vid and vid not in seen:
            seen.add(vid)
            lab = v.get("labels") or {}
            kind = " · ".join(str(x) for x in (lab.get("gender"), lab.get("accent"), v.get("category")) if x)
            voices.append([vid, v.get("name") or vid, kind, v.get("preview_url") or ""])
    try:
        models = [list(m) for m in el.list_models(key)]
    except RuntimeError:  # the voices are what matters: the menu keeps its usual models
        models = []
    with _LOCK:
        st = load(data_dir)
        st["settings"]["api_key"] = key
        st["models"] = models or st["models"]
        for vid in (st["settings"]["voice"], st["settings"]["ar_voice"]):  # a pasted voice stays in the menu
            if vid and vid not in seen:
                voices += [x for x in st["voices"] if x[0] == vid] or [[vid, vid, "", ""]]
        st["voices"] = sorted(voices, key=lambda x: x[1].lower())
        if not st["settings"]["voice"] and voices:
            st["settings"]["voice"] = st["voices"][0][0]
        _save(data_dir, st)
    return len(seen)


# ---------------------------------------------------------------- words and their takes
def keys(words):
    """One key per word of the sheet: its text (a second row with the same text gets its own)."""
    seen, out = {}, []
    for w in words:
        k = " ".join(w["en"].lower().split())
        seen[k] = seen.get(k, 0) + 1
        out.append(k if seen[k] == 1 else f"{k} #{seen[k]}")
    return out


def _texts(w, r, read):
    """{part: what is read} of a word, for the parts ticked in "The voice reads" (r = {}: the sheet's own text)."""
    parts = [p for _, p in PARTS if p in read and w.get(p)] or ["en"]
    return {p: (r.get(SAY[p]) or "").strip() or _sentence(w[p]) for p in parts}


def _sig(s, r):
    """How a word is read now: [voice, voice of the Arabic ("" = the same), model, speed, stability, similarity]."""
    return [r.get("voice") or s["voice"], s["ar_voice"], s["model"], round(float(s["speed"]), 2),
            round(float(s["stability"]), 2), round(float(s["similarity"]), 2)]


def _complete(take, texts, where):
    """The take has a clip for everything that is read now."""
    if take.get("own"):
        return os.path.isfile(os.path.join(where, take["parts"]["all"][1]))
    return all(take["parts"].get(p, [None])[0] == t and os.path.isfile(os.path.join(where, take["parts"][p][1]))
               for p, t in texts.items())


def _same(sig, other, part=None):
    """Two ways of reading sound the same (for that part: only the Arabic depends on the voice of the Arabic)."""
    if not sig or not other or sig[2:] != other[2:]:
        return False
    return (sig[1] or sig[0]) == (other[1] or other[0]) if part == "ar" else sig[0] == other[0]


def _current(w, r, s):
    """(the index of the take a word uses now or None, {part: the text it has to say}). The take: the one picked by hand
    / approved, else the newest one that says these texts the way the settings say (it may still lack a part that was
    ticked later)."""
    sig, texts = _sig(s, r), _texts(w, r, s["read"])
    c, takes = r.get("cur"), r["takes"]
    if c is not None and c < len(takes):  # it may say them in other words (✏️), as long as the sheet is the same
        sheet, had, of = _texts(w, {}, s["read"]), takes[c]["parts"], takes[c].get("of") or {}
        return c, {p: had[p][0] if p in had and sheet[p] in (had[p][0], of.get(p)) else t for p, t in texts.items()}
    return next((i for i in range(len(takes) - 1, -1, -1) if _same(takes[i].get("sig"), sig) and
                 ("ar" not in texts or "ar" not in takes[i]["parts"] or _same(takes[i]["sig"], sig, "ar")) and
                 all(takes[i]["parts"].get(p, [t])[0] == t for p, t in texts.items())), None), texts


def _how(r, s, take):
    """The sig to read with: what a take still lacks is read the way the rest of it was (the Arabic: in its voice of
    now)."""
    sig, old = _sig(s, r), (take or {}).get("sig")
    return [old[0], old[1] if "ar" in take["parts"] else sig[1], *old[2:]] if old else sig


def _there(takes, sig, texts, where):
    """{part: [text, file]} of the clips that are there already, in any of these takes that sounds the same: they are
    not paid again."""
    out = {}
    for t in takes:
        for p, x in t["parts"].items():
            if p not in out and p != "all" and texts.get(p, x[0]) == x[0] and _same(t.get("sig"), sig, p) \
                    and os.path.isfile(os.path.join(where, x[1])):
                out[p] = x
    return out


def rows(words, data_dir):
    """What the table shows, one dict per word: key, state ("none" / "ready" / "ok"), files in the order they are
    played, which take of how many, its voice, own recording or not, what is read (texts per part; reads = the line
    under the word), characters still to make."""
    st = load(data_dir)
    s, where = st["settings"], folder(data_dir)
    names = {v[0]: v[1] for v in st["voices"]}
    out = []
    for w, k in zip(words, keys(words)):
        r = st["words"].get(k) or {"takes": []}
        c, texts = _current(w, r, s)
        take = r["takes"][c] if c is not None else None
        done = bool(take) and _complete(take, texts, where)
        files = [os.path.join(where, take["parts"][p][1]) for p in (["all"] if take.get("own") else texts)] if done else []
        have = {} if done else _there(([take] if take else []) + r["takes"][::-1], _how(r, s, take), texts, where)
        vid = r.get("voice") or s["voice"]
        out.append(dict(
            key=k, state=("ok" if r.get("ok") else "ready") if done else "none", files=files,
            take=(c + 1 if c is not None else 0), takes=len(r["takes"]), own=(take or {}).get("own") or "",
            voice=r.get("voice") or "", said=(take or {}).get("voice") if done else names.get(vid, vid),
            texts=texts, busy=k in _busy, error=_errors.get(k, ""),
            reads=" · ".join(t for p, t in texts.items() if p != "en" or t != _sentence(w["en"])),
            chars=0 if done else sum(len(t) for p, t in texts.items() if p not in have)))
    return out


def voices_of(words, data_dir):
    """Per word {"en": path, "def": path, "ar": path} or {"all": path} of its current take ({} = none yet) — what
    post_video reads."""
    st = load(data_dir)
    s, where = st["settings"], folder(data_dir)
    out = []
    for w, k in zip(words, keys(words)):
        r = st["words"].get(k) or {"takes": []}
        c, texts = _current(w, r, s)
        take = r["takes"][c] if c is not None else None
        ok = bool(take) and _complete(take, texts, where)
        out.append({p: os.path.join(where, take["parts"][p][1]) for p in (["all"] if take.get("own") else texts)}
                   if ok else {})
    return out


# ---------------------------------------------------------------- making the voices
def stop():
    """The ■ button of the table: no new voice is started."""
    _stop.set()


def _speak(text, s, voice, before):
    """One clip from ElevenLabs (sound, times of its letters); "busy" (too many at once for the plan) waits a moment
    and tries again."""
    wait = 0.8
    for n in range(8):
        try:
            return el.synthesize(text, s["api_key"], voice, s["model"], s["speed"], s["stability"], s["similarity"], before)
        except RuntimeError as e:
            if "busy" not in str(e) or n == 7 or _stop.is_set():
                raise
            time.sleep(wait)
            wait = min(6.0, wait * 1.6)


def _save_times(mp3, text, letters):
    """When each word of a clip is said (<clip>.json): the marker / the colour of the videos follow it word by word."""
    try:
        spans, pos = [], 0
        for wd in text.split():
            a = text.index(wd, pos)
            spans.append((a, a + len(wd)))
            pos = a + len(wd)
        with open(os.path.splitext(mp3)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(el.word_times(spans, text, letters), f)
    except Exception:
        pass  # without them the voice is followed evenly


def make(w, key, data_dir, new=False):
    """The voice of one word with the settings of now: only the clips it still lacks are made (and charged); new=True
    = read everything again as a new take, the older ones stay (‹ ›). An approved word only gets what is missing."""
    with _LOCK:
        st = load(data_dir)
        s = st["settings"]
        r = st["words"].get(key) or {"takes": []}
        c, texts = _current(w, r, s)
        take = r["takes"][c] if c is not None and not new else None
        where = folder(data_dir)
        if take and (take.get("own") or _complete(take, texts, where)):
            return
        if not s["api_key"]:
            raise RuntimeError("Add your ElevenLabs API key first (🔑 above the table).")
        sig = _how(r, s, take)
        other = texts != _texts(w, r, s["read"])  # 🔄 on a take picked by hand that says it in other words than ✏️ now
        names, of = {v[0]: v[1] for v in st["voices"]}, _texts(w, {}, s["read"])
        _busy.add(key)
        _errors.pop(key, None)
    try:
        use = dict(s, model=sig[2], speed=sig[3], stability=sig[4], similarity=sig[5])
        parts = {} if new else _there(([take] if take else []) + r["takes"][::-1], sig, texts, where)
        os.makedirs(where, exist_ok=True)
        for p, text in texts.items():
            if p in parts:
                continue
            # read as part of a lesson, not as a label on its own (context: not spoken, not charged). Never say what comes
            # AFTER it: ElevenLabs then begins to say it at the end of the clip (heard in 13 of 21 real recordings, in
            # none of 149 without it)
            before = {"en": "Here is the next one to learn.", "def": texts.get("en")}.get(p)
            audio, letters = _speak(text, use, (sig[1] or sig[0]) if p == "ar" else sig[0],
                                    None if use["model"].startswith("eleven_v3") else before)
            name = hashlib.sha1(f"{key}|{p}|{text}|{sig}|{time.time_ns()}".encode("utf-8")).hexdigest()[:16] + ".mp3"
            with open(os.path.join(where, name), "wb") as f:
                f.write(audio)
            _save_times(os.path.join(where, name), text, letters)
            parts[p] = [text, name]

        def put(r, _):
            if take is not None and take in r["takes"]:
                i = r["takes"].index(take)
                r["takes"][i] = dict(take, parts=parts, sig=sig, of={**(take.get("of") or {}), **of})
                r["cur"], r["ok"] = (i if r.get("ok") else r.get("cur")), False  # something new to listen to
            else:
                r["takes"].append({"sig": sig, "voice": names.get(sig[0], sig[0]), "parts": parts, "of": of})
                r["cur"], r["ok"] = (len(r["takes"]) - 1 if other else None), False
                _prune(r, where)
        _update(data_dir, key, put)
    except Exception as e:
        _errors[key] = str(e)
        raise
    finally:
        _busy.discard(key)


def _prune(r, where):
    while len(r["takes"]) > KEEP:
        old = r["takes"].pop(0)
        kept = {name for t in r["takes"] for _, name in t["parts"].values()}
        if r.get("cur"):
            r["cur"] -= 1
        for name in {name for _, name in old["parts"].values()} - kept:
            stem = os.path.splitext(name)[0]
            for x in (name, stem + ".json", os.path.join(HEARD, stem + ".wav")):
                try:
                    os.remove(os.path.join(where, x))
                except OSError:
                    pass


def make_all(words, data_dir):
    """Every voice that is missing, several at once. Yields (done, total) as they arrive; approved words, own
    recordings and clips already made are not touched. Raises the first error that would hit every word (wrong key, no
    credits, no internet) and stops."""
    if _count[1]:
        return  # already at it
    todo = [(w, r["key"]) for w, r in zip(words, rows(words, data_dir)) if r["state"] == "none" and not r["busy"]]
    _busy.update(k for _, k in todo)
    _count[:] = 0, len(todo)
    fatal, done = None, 0

    def job(w, k):
        if _stop.is_set():
            _busy.discard(k)
            return
        make(w, k, data_dir)
    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            try:
                futures = [pool.submit(job, w, k) for w, k in todo]
                yield 0, len(todo)
                for f in as_completed(futures):
                    _count[0] = done = done + 1
                    if f.exception() and not fatal:
                        fatal = f.exception()
                        _stop.set()
                    yield done, len(todo)
            except BaseException:  # the page was closed: no new voice is started
                _stop.set()
                raise
    finally:
        _busy.difference_update(k for _, k in todo)
        _count[:] = 0, 0
        _stop.clear()
    if fatal:
        raise fatal


# ---------------------------------------------------------------- picking, approving, own recordings
def set_voice(key, voice, data_dir):
    def fn(r, st):
        r["voice"] = "" if voice == st["settings"]["voice"] else voice
        r["cur"], r["ok"] = None, False
    _update(data_dir, key, fn)
    _errors.pop(key, None)


def set_say(key, say, data_dir):
    """✏️ : say = {part: what the voice reads instead of the sheet's text ("" = the sheet's text)}."""
    def fn(r, _):
        for p, x in SAY.items():
            if p in say:
                t = " ".join(str(say[p] or "").split())
                r[x] = t if t[-1:] in tuple(",;:-–—؟،؛]>") else _sentence(t)
        r["cur"], r["ok"] = None, False
    _update(data_dir, key, fn)


def step_take(w, key, by, data_dir):
    """‹ › : another take of the word (no credits)."""
    def fn(r, st):
        n = len(r["takes"])
        if n:
            c = _current(w, r, st["settings"])[0]
            r["cur"] = ((n - 1 if by < 0 else 0) if c is None else (c + by) % n)
            r["ok"] = False
    _update(data_dir, key, fn)


def approve(words, items, data_dir, ok=True):
    """Approve (or reopen) the words whose keys are in `items` and whose voice is complete: the take in use is pinned,
    so later changes of the settings do not touch it."""
    with _LOCK:
        st = load(data_dir)
        s = st["settings"]
        for w, k in zip(words, keys(words)):
            r = st["words"].get(k) if k in items else None
            if r:
                c, texts = _current(w, r, s)
                if c is not None and (not ok or _complete(r["takes"][c], texts, folder(data_dir))):
                    r["cur"], r["ok"] = c, bool(ok)
        _save(data_dir, st)


def add_own(key, path, data_dir, name=""):
    """Your own recording of a word (an MP3 from ElevenLabs, your voice …) as its take."""
    where = folder(data_dir)
    os.makedirs(where, exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if ext not in AUDIO:
        raise RuntimeError("That is not an audio file (MP3, WAV, M4A …).")
    from .audio import audio_length
    audio_length(path)  # a file that cannot be read is refused here, not in the middle of a video
    dst = hashlib.sha1(f"{key}|own|{time.time_ns()}".encode("utf-8")).hexdigest()[:16] + ext
    shutil.copyfile(path, os.path.join(where, dst))

    def fn(r, _):
        r["takes"].append({"own": name or os.path.basename(path), "voice": "My recording", "parts": {"all": ["", dst]}})
        _prune(r, where)
        r["cur"], r["ok"] = len(r["takes"]) - 1, False
    _update(data_dir, key, fn)
    _errors.pop(key, None)


def _plain(s):
    return re.sub(r"[^a-z0-9\u0621-\u064a]+", " ", str(s).lower()).strip()


def match_files(names, words, taken=()):
    """Which recording belongs to which word, from the file names: [(file index, word index, how)], [files left over].
    By the word in the name ("Paper Tiger.mp3"), else by its number (3.mp3, 03 - ….mp3, w3.mp3), else in order (files
    named by ElevenLabs carry the time they were made) onto the words that have no recording yet (taken = the
    indexes that do)."""
    stem = [os.path.splitext(os.path.basename(n))[0] for n in names]
    plain = [_plain(w["en"]) for w in words]
    used, out, rest, later = set(), [], [], []
    for f, n in enumerate(stem):
        hits = [i for i, t in enumerate(plain) if t and i not in used and f" {t} " in f" {_plain(n)} "]
        if hits:
            i = max(hits, key=lambda i: len(plain[i]))  # "paper tiger" before "paper"
            used.add(i)
            out.append((f, i, "name"))
        else:
            rest.append(f)
    for f in rest:
        m = re.match(r"^\s*(?:w|word|no|#)?[\s_\-]*0*(\d{1,3})(?!\d)", stem[f], re.I)
        i = int(m.group(1)) - 1 if m else -1
        if 0 <= i < len(words) and i not in used:
            used.add(i)
            out.append((f, i, "number"))
        else:
            later.append(f)
    free = [i for i in range(len(words)) if i not in used and i not in set(taken)]
    later.sort(key=lambda f: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", stem[f].lower())])
    return out + [(f, i, "order") for f, i in zip(later, free)], later[len(free):]
