"""Build a video from a project dict (the same JSON the app saves)."""
import json
import os
import threading
from collections import OrderedDict

from .audio import SR, Mixer, load_audio
from .core import check_stop, draw_safe_zone, encode, set_font
from .templates import TEMPLATES


def build(project):
    key = project.get("template", "timeline")
    if key not in TEMPLATES:
        raise ValueError(f"Unknown template: {key}")
    s = project.get("settings", {})
    set_font(s.get("font_file"))
    video = TEMPLATES[key][1](project)
    voice = s.get("voice_file")
    if voice and os.path.isfile(voice):
        length = len(load_audio(voice)) / SR
        video.dur = max(video.base_duration, float(s.get("voice_offset") or 0) + length + 0.8)
    return video


_cache = OrderedDict()
_cache_lock = threading.Lock()


def _project_key(project):
    key = json.dumps(project, sort_keys=True, ensure_ascii=False, default=str)
    stamps = []

    def walk(v):  # re-build if an uploaded file was replaced on disk
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and 0 < len(v) < 1024 and "\n" not in v and os.path.isfile(v):
            stamps.append(os.path.getmtime(v))
    walk(project)
    return key + repr(stamps)


def build_cached(project, size=6):
    """Like build(), but re-uses the last few built videos so scrubbing the preview time is instant."""
    key = _project_key(project)
    with _cache_lock:
        video = _cache.get(key)
        if video is not None:
            _cache.move_to_end(key)
    if video is None:
        video = build(project)
        with _cache_lock:
            _cache[key] = video
            while len(_cache) > size:
                _cache.popitem(last=False)
    else:
        set_font(project.get("settings", {}).get("font_file"))
    return video


def render_still(project, t, safe_zone=False, cached=False):
    video = build_cached(project) if cached else build(project)
    t = max(0.0, min(float(t), video.dur - 1.0 / video.fps))
    img = video.render(t).convert("RGBA")
    if safe_zone:
        draw_safe_zone(img)
    return img.convert("RGB"), video.dur


# ------------------------------------------------------------------ parallel frame rendering
_worker_video = None


def _init_worker(project, families=None):
    """A render worker: it uses the main process's font list (so every worker resolves the same font files — a
    worker reading the font index while another one rewrites it could otherwise fall back to Cairo) and builds the
    video."""
    global _worker_video
    if families is not None:
        from . import fonts
        fonts._state["families"] = families
    _worker_video = build(project)


def _render_chunk(job):
    start, stop, fps = job
    return [_worker_video.render(i / fps).tobytes() for i in range(start, stop)]


def frame_stream(project, video, n_frames, fps, workers=None, chunk=6):
    """Raw frames in order. Uses several processes (one per spare CPU core, at most 6) — every frame depends only
    on its time, so they can be drawn in parallel; falls back to one-by-one when that is not possible."""
    if workers is None:
        env = os.environ.get("VS_WORKERS")
        workers = int(env) if env and env.isdigit() else min(6, (os.cpu_count() or 1) - 1)
    if workers < 2 or n_frames < 4 * chunk:
        for i in range(n_frames):
            yield video.render(i / fps).tobytes()
        return
    import multiprocessing as mp
    jobs = [(a, min(n_frames, a + chunk), fps) for a in range(0, n_frames, chunk)]
    try:
        try:
            from .fonts import families
            fams = families()  # resolved once, here
        except Exception:
            fams = None
        pool = mp.get_context("spawn").Pool(workers, initializer=_init_worker, initargs=(project, fams))
    except Exception:  # no multiprocessing available here: render one by one
        for i in range(n_frames):
            yield video.render(i / fps).tobytes()
        return
    try:
        pending = []
        nxt = 0
        while nxt < len(jobs) or pending:
            while nxt < len(jobs) and len(pending) < workers * 2:  # keep memory bounded
                pending.append(pool.apply_async(_render_chunk, (jobs[nxt],)))
                nxt += 1
            first = pending.pop(0)
            while not first.ready():  # waiting for a worker: ⏹ Stop still answers within a quarter second
                first.wait(0.25)
                check_stop()
            yield from first.get()
    finally:
        pool.terminate()
        pool.join()


def render_video(project, out_path, progress=None):
    video = build(project)
    s = project.get("settings", {})
    silences = getattr(video, "silences", [])
    mx = Mixer(video.dur).configure(s)
    video.sound(mx)
    music_file = s.get("music_file")
    if music_file and os.path.isfile(music_file):
        mx.music_file(music_file, silences, float(s.get("music_gain") or 1.0))
    else:
        mx.synth_bed(s.get("music") or "Tension", silences, float(s.get("music_gain") or 1.0))
    voice = s.get("voice_file")
    if voice and os.path.isfile(voice):
        mx.add_voice(voice, float(s.get("voice_offset") or 0), float(s.get("voice_gain") or 1.0))
    check_stop()
    wav = os.path.splitext(out_path)[0] + "_audio.wav"
    mx.write(wav)
    try:
        check_stop()
        n = int(round(video.dur * video.fps))
        encode(video.render, n, video.fps, wav, out_path, progress,
               frames=frame_stream(project, video, n, video.fps, chunk=getattr(video, "chunk", 6)))
    finally:
        if os.path.exists(wav):
            os.remove(wav)
    return out_path, video.dur


def render_cover(project, out_path):
    """Save the template's cover frame (its opening title) as a PNG for the Shorts / Reels thumbnail.
    Returns the path, or None when the template has no cover (no `cover_time`)."""
    video = build(project)
    t = getattr(video, "cover_time", None)
    if t is None:
        return None
    video.render(min(float(t), video.dur - 1.0 / video.fps)).save(out_path)
    return out_path


def render_quiz_images(project, out_dir, design="light", size="facebook", header=("count", "level", "progress")):
    """Multiple Choice -> one PNG per question (q01.png): the question and its options, no timer, no answer.
    design = "light" / "dark" (engine/quiz_cards.py Premium, in `size` with the `header` parts) or "video" (a
    1080x1920 frame of the video in its own layout). Returns the file paths in order."""
    from .quiz_cards import draw_question
    video = build(project)  # also sets the project's font
    video.no_timer = True  # a picture has no countdown
    handle = project.get("settings", {}).get("handle", "")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    n = len(video.qs)
    for i, q in enumerate(video.qs):
        check_stop()
        path = os.path.join(out_dir, f"q{i + 1:02d}.png")
        if design == "video":
            img = video.render(video.still_time(i))
        else:
            img = draw_question(q, i, n, video.lang, handle, design, size, header)
        img.save(path)
        paths.append(path)
    return paths


def render_clip(project, out_path, t0=0.0, secs=6.0, fps=15, scale=3):
    """Fast low-resolution motion preview (with sound) of a few seconds starting at t0."""
    import subprocess

    from PIL import Image

    from .core import H, W, _abort, ffmpeg_exe
    video = build(project)
    s = project.get("settings", {})
    t0 = max(0.0, min(float(t0), max(0.0, video.dur - 1.0)))
    secs = min(float(secs), video.dur - t0)
    mx = Mixer(video.dur).configure(s)
    video.sound(mx)
    silences = getattr(video, "silences", [])
    music_file = s.get("music_file")
    if music_file and os.path.isfile(music_file):
        mx.music_file(music_file, silences, float(s.get("music_gain") or 1.0))
    else:
        mx.synth_bed(s.get("music") or "Tension", silences, float(s.get("music_gain") or 1.0))
    voice = s.get("voice_file")
    if voice and os.path.isfile(voice):
        mx.add_voice(voice, float(s.get("voice_offset") or 0), float(s.get("voice_gain") or 1.0))
    wav = os.path.splitext(out_path)[0] + "_audio.wav"
    mx.write(wav)
    w, h = W // scale // 2 * 2, H // scale // 2 * 2
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
           "-r", str(fps), "-i", "-", "-ss", f"{t0:.3f}", "-t", f"{secs:.3f}", "-i", wav,
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out_path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(int(secs * fps)):
            check_stop()
            ff.stdin.write(video.render(t0 + i / fps).resize((w, h), Image.BILINEAR).tobytes())
        ff.stdin.close()
    except BrokenPipeError:
        pass
    except BaseException:
        _abort(ff, None, out_path, wav)
        raise
    err = ff.stderr.read().decode(errors="ignore")
    code = ff.wait()
    if os.path.exists(wav):
        os.remove(wav)
    if code != 0:
        raise RuntimeError("FFmpeg failed: " + err[-500:])
    return out_path, video.dur
