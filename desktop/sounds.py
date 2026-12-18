"""Alert sounds: macOS system sounds plus your own files, played with afplay (GUI-free).

Your own sounds: put audio files (.aiff .aif .wav .mp3 .m4a .caf) in desktop/sounds/ next to
this file (git-ignored: keep sounds you may not redistribute there) or in ~/Library/Sounds.
They appear in Settings by file name. A sound is named by its file name without extension;
your folders come first, so a file named like a system sound replaces it.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OWN_DIR = os.path.join(HERE, "sounds")
SOUND_DIRS = [OWN_DIR, os.path.expanduser("~/Library/Sounds"), "/Library/Sounds", "/System/Library/Sounds"]
EXTS = (".aiff", ".aif", ".wav", ".mp3", ".m4a", ".caf")
IS_MAC = sys.platform == "darwin"
# alert kind -> the Settings key of its sound; default sound
EVENTS = [("needs_input", "Needs you", "Glass"), ("finished", "Turn finished", "Glass"),
          ("handoff", "Handoff reminder", "Glass"), ("job_done", "Job done", ""),
          ("job_failed", "Job failed", "")]
SOUND_KEYS = {kind: "sound_" + kind for kind, _, _ in EVENTS}
DEFAULTS = dict({"sound_" + k: d for k, _, d in EVENTS}, sound_volume=70)


def list_sounds(dirs=None):
    """[(name, path, own)] of the sounds found; own = in one of your folders."""
    seen, out = set(), []
    for i, d in enumerate(dirs or SOUND_DIRS):
        try:
            files = sorted(os.listdir(d), key=str.lower)
        except OSError:
            continue
        for f in files:
            name, ext = os.path.splitext(f)
            if ext.lower() in EXTS and name not in seen and not f.startswith("."):
                seen.add(name)
                out.append((name, os.path.join(d, f), i < 2))
    return out


def resolve(name, dirs=None):
    """Path of the sound called `name`, or None."""
    if not name:
        return None
    for n, p, _ in list_sounds(dirs):
        if n == name:
            return p
    return None


def play(name, volume=70, dirs=None):
    """Play a sound without waiting; False when there is no such sound or no player."""
    path = resolve(name, dirs)
    if not path:
        return False
    v = max(0.0, min(1.0, float(volume) / 100.0))
    try:
        if IS_MAC:
            subprocess.Popen(["afplay", "-v", "%.2f" % v, path],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            for player in (["paplay", path], ["aplay", "-q", path]):
                try:
                    subprocess.Popen(player, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    break
                except FileNotFoundError:
                    continue
            else:
                return False
        return True
    except Exception:
        return False
