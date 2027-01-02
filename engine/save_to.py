"""📂 Finished videos straight into a folder the user picks on this computer: nothing to download, nothing to unzip."""
import filecmp
import os
import shutil
import subprocess
import sys
import threading

# The computer's own "choose a folder" window. In a small program of its own: Tk must run in a main thread, which the
# web app does not have to give.
_ASK = """
import sys
try:
    import tkinter as tk
    from tkinter import filedialog
except ImportError:
    sys.exit(3)
try:  # Windows: a sharp window on a big screen
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass
root = tk.Tk()
root.withdraw()
root.attributes("-topmost", True)  # in front of the browser
root.lift()
root.focus_force()
got = filedialog.askdirectory(parent=root, title=sys.argv[2], initialdir=sys.argv[1] or None)
sys.stdout.buffer.write(str(got or "").encode("utf-8"))
"""
_open = threading.Lock()


def choose(start="", title="Choose the folder for your videos"):
    """Ask for a folder in the computer's own window -> its path, "" = cancelled."""
    if not _open.acquire(blocking=False):
        raise ValueError("The folder window is already open — look for it behind the browser.")
    try:
        start = start if start and os.path.isdir(start) else ""
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        r = subprocess.run([sys.executable, "-c", _ASK, start, title], capture_output=True, timeout=900, **kw)
    except subprocess.TimeoutExpired:
        return ""
    finally:
        _open.release()
    if r.returncode:
        raise ValueError("The folder window could not open on this computer — paste the folder's path into the box "
                         "instead (in Explorer: click the address bar, copy).")
    got = r.stdout.decode("utf-8", "replace").strip()
    return os.path.normpath(got) if got else ""


def clean(folder):
    """The folder as typed or pasted (Windows' "Copy as path" puts it in quotes) -> its full path, "" = none."""
    path = str(folder or "").strip().strip('"').strip()
    if not path:
        return ""
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        raise ValueError(f"“{path}” is not a whole path — press 📂 Choose folder, or write it like D:\\My videos.")
    return os.path.normpath(path)


def put(paths, folder):
    """Copy finished videos (with their cover pictures) into `folder` -> how many videos are in it now. A file already
    there is never written over: another video of the same name becomes "name (2)"; the very same one is left alone."""
    folder = clean(folder)
    if not folder or not paths:
        return 0
    try:
        os.makedirs(folder, exist_ok=True)
        for path in paths:
            base, ext = os.path.splitext(path)
            files = [(path, ext)] + ([(base + " cover.png", " cover.png")] if os.path.isfile(base + " cover.png") else [])
            k = 1
            while True:
                name = os.path.basename(base) + (f" ({k})" if k > 1 else "")
                there = [(src, os.path.join(folder, name + end)) for src, end in files]
                if all(not os.path.exists(dst) or filecmp.cmp(src, dst, shallow=False) for src, dst in there):
                    break
                k += 1
            for src, dst in there:
                if not os.path.exists(dst):
                    shutil.copyfile(src, dst + ".part")  # never a half-written video under its final name
                    os.replace(dst + ".part", dst)
    except OSError as e:
        raise ValueError(f"Could not put the videos in {folder}: {e.strerror or e}") from e
    return len(paths)
