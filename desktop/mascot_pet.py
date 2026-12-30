#!/usr/bin/env python3
"""Claude 大小姐 as a live desktop mascot for your Claude Code sessions.

A frameless, transparent, always-on-top window (pywebview, Safari's WebKit on a
Mac) shows Claude 大小姐 and a status bubble. The characters (Settings… in the
right-click menu; every setting is remembered):
  chibi  (default) animated Q版 stickers: breathing, sway, lean toward the mouse,
         bobbing while Claude works, hops on alerts, crossfades between stickers.
         Art: Claude大小姐的日记本, CC BY-NC-SA 4.0 (chibi/ATTRIBUTION.txt).
  chibi_live (prototype) one of those stickers as a live puppet: blinks, looks at the mouse,
         turns her head, breathes, her hair and ribbon sway (chibi_live/ATTRIBUTION.txt).
  crosspet CrossPet's chibi Claude (CC BY-NC-SA 4.0, crosspet/ATTRIBUTION.txt), with a pose
         for each thing Claude does, blinking, greetings, festival outfits and lines.
  clawd  Clawd, ClawdMoji's animated pixel emoji (the character belongs to Anthropic; the
         pictures are downloaded on first use, not kept in this repository).
  live2d the rigged PSD2Live model (blinks, gaze, lip sync, expressions). Every few
seconds it asks the host over ssh for the snapshot written by the Claude Code
hooks there (~/.claude/mascot/mascot_status.py):
  * context size of the latest session and tokens used today (bubble + bar)
  * a hop, a nod / head-shake, an expression, lip sync and a macOS notification
    when a session finishes a turn or needs your input; a silent alert when a watched job ends
  * her eyes follow your mouse; while Claude works she looks down, reading

Mouse: drag = move; click her = dismiss the alert (with no alert she reacts);
click the bubble = read the alert in full, with Go to session (the VS Code window holding
it comes forward on that session) and Dismiss (with no alert: the session list, with an
Open button on each session); right-click = menu.
Optional: brew install terminal-notifier, so a click on a notification opens the session too.

Setup (once):  pip install pywebview
The live2d character downloads its model package (about 4 MB) on first use from
its original release:
  https://github.com/Isha70852/zeroToHeroHandBook/releases/tag/claude-ojousama-v2
Model terms (使用條款.md): personal, non-commercial use and modification are fine;
do NOT redistribute the unmodified model files. Player p2l.js/p2l_runtime.wasm:
PSD2Live, MIT. Fan work, not affiliated with Anthropic.

    python mascot_pet.py --host myserver     # first run: ssh alias of the Claude Code machine
    python mascot_pet.py                     # later runs remember the host
    python mascot_pet.py --demo              # fake data, no ssh
    python mascot_pet.py --size 130          # smaller chibi (default 160)
    python mascot_pet.py --character crosspet  # or live2d; also in Settings
    python mascot_pet.py --diagnose          # check pywebview, model, ssh
"""
import argparse
import functools
import re
import subprocess
import urllib.parse
import http.server
import io
import json
import os
import queue
import sys
import threading
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mascot_core import (Book, DemoPoller, Poller, add_common_args, load_cfg,  # noqa: E402
                         save_cfg, IS_MAC, ART_CREDIT, KIND_LABEL, LOCAL, fmt, is_job, local_status,
                         resolve_remote, short, terminal_notifier)
from editor_window import editor_cli, window_target  # noqa: E402
import sounds  # noqa: E402

LIVE2D = os.path.join(HERE, "live2d")
MODEL_PAGE = "https://github.com/Isha70852/zeroToHeroHandBook/releases/tag/claude-ojousama-v2"
MODEL_ZIP = ("https://github.com/Isha70852/zeroToHeroHandBook/releases/download/"
             "claude-ojousama-v2/claude-ojousama-viewer.zip")
NEEDED = ["p2l.js", "p2l_runtime.wasm", "claude.p2lrt", "reactions.json", "LICENSE-p2l-player.txt"]
BUBBLE_H = 92

# Clawd pixel emoji from ClawdMoji (MIT code; the Clawd character belongs to Anthropic, so
# the pictures are downloaded to this computer on first use and never kept in this repository)
CLAWD = os.path.join(HERE, "clawd")
CLAWD_COMMIT = "f87fc75f0c61bcfe14050b6f97fd3d697f5ba5ed"
CLAWD_RAW = "https://raw.githubusercontent.com/afspies/ClawdMoji/%s/" % CLAWD_COMMIT
CLAWD_FILES = {"emoji/base/clawd_emoji.png": "clawd_emoji.png", "emoji/clawd9000/clawd_9000.gif": "clawd_9000.gif",
               "LICENSE": "LICENSE-ClawdMoji.txt"}
for _v in ("barbie", "birthday", "bugcatcher", "cakeaboo", "clown", "corkhat", "dealwithit", "detective",
           "downunder", "fire", "love", "mad", "mariachi", "melting", "moonlight", "notclawd", "rain",
           "robinhood", "santa", "surf", "sushi", "unclesam"):
    CLAWD_FILES["emoji/%s/clawd_%s.gif" % (_v, _v)] = "clawd_%s.gif" % _v


# ---------------------------------------------------------------- model files
def model_ok():
    return all(os.path.exists(os.path.join(LIVE2D, f)) for f in NEEDED)


def fetch_model():
    """Download the viewer package from the original release and unpack what we need."""
    print("[mascot] downloading the Claude 大小姐 model package from\n  %s" % MODEL_PAGE, flush=True)
    with urllib.request.urlopen(MODEL_ZIP, timeout=120) as r:
        data = r.read()
    z = zipfile.ZipFile(io.BytesIO(data))
    os.makedirs(LIVE2D, exist_ok=True)
    got = []
    for info in z.infolist():
        name = info.filename if info.flag_bits & 0x800 else info.filename.encode("cp437").decode("utf-8", "replace")
        base = os.path.basename(name)
        if base in NEEDED or base == "使用條款.md":
            with open(os.path.join(LIVE2D, base), "wb") as f:
                f.write(z.read(info))
            got.append(base)
    missing = [f for f in NEEDED if f not in got]
    if missing:
        raise RuntimeError("model package is missing %s" % missing)
    print("[mascot] model saved in %s\n[mascot] terms: personal non-commercial use and changes are "
          "fine; do not pass on the unmodified model files (see 使用條款.md)." % LIVE2D, flush=True)


def clawd_ok():
    return all(os.path.exists(os.path.join(CLAWD, f)) for f in CLAWD_FILES.values())


def fetch_clawd():
    """Download Clawd's pictures from ClawdMoji (pinned commit) for personal use."""
    print("[mascot] downloading Clawd's pictures from github.com/afspies/ClawdMoji", flush=True)
    os.makedirs(CLAWD, exist_ok=True)
    for src, name in CLAWD_FILES.items():
        with urllib.request.urlopen(CLAWD_RAW + src, timeout=60) as r:
            data = r.read()
        with open(os.path.join(CLAWD, name), "wb") as f:
            f.write(data)
    print("[mascot] saved in %s. The Clawd character belongs to Anthropic, PBC; ClawdMoji is an "
          "unofficial fan project. For personal use only." % CLAWD, flush=True)


# ---------------------------------------------------------------- local web server
class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def do_GET(self):  # serve only the page and the model, nothing else in this folder
        if not self.path.startswith(("/web/", "/live2d/", "/chibi/", "/chibi_live/", "/crosspet/", "/clawd/")) or ".." in self.path:
            self.send_error(404)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


def start_server():
    _Handler.extensions_map = dict(_Handler.extensions_map, **{".wasm": "application/wasm", ".webp": "image/webp",
                                                               ".js": "text/javascript",
                                                               ".p2lrt": "application/octet-stream"})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ---------------------------------------------------------------- global cursor (macOS)
def cursor_reader():
    """Return a function giving the cursor in top-left screen coordinates, or None."""
    if not IS_MAC:
        return None
    try:
        from AppKit import NSEvent, NSScreen  # comes with pywebview on macOS (pyobjc)
    except Exception:
        return None

    def read():
        loc = NSEvent.mouseLocation()
        h = NSScreen.screens()[0].frame().size.height
        return loc.x, h - loc.y
    return read


# ---------------------------------------------------------------- screens
MIN_VISIBLE = 60    # px of the window that must be on some screen, each way


def on_screen(x, y, w, h, screens, cocoa=IS_MAC):
    """Is a window at (x, y), from the top left of the first (main) screen, visible on one of
    `screens`? macOS gives the screens from the bottom left of the main one."""
    for s in screens:
        top = screens[0].height - (s.y + s.height) if cocoa else s.y
        if (min(x + w, s.x + s.width) - max(x, s.x) >= min(MIN_VISIBLE, w)
                and min(y + h, top + s.height) - max(y, top) >= min(MIN_VISIBLE, h)):
            return True
    return False


# ---------------------------------------------------------------- JS bridge
CHARACTERS = [("chibi", "Q版 Claude大小姐 (stickers)"), ("chibi_live", "Q版 Claude大小姐 (live, prototype)"),
              ("crosspet", "CrossPet Claude (stickers)"),
              ("clawd", "Clawd (pixel crab, ClawdMoji)"), ("live2d", "Claude 大小姐 Live2D")]
DEFAULT_SIZE = {"chibi": 160, "chibi_live": 200, "crosspet": 170, "clawd": 128, "live2d": 300}
SIZE_LIMITS = (80, 600)
DEFAULTS = {"hops": True, "calm": False, "lines": True, "muted": False, "quiet_bubble": False,
            "interval": 3, "handoff_on": True, "handoff_ctx_k": 400, "handoff_idle_min": 40,
            "editor": "vscode", "focus_window": True, "job_alerts": False, "local_sessions": True}
DEFAULTS.update(sounds.DEFAULTS)    # sound_<alert kind> (a sound name, "" = none) and sound_volume
# where Claude Code runs: its extension opens a session from <scheme>://anthropic.claude-code/open?session=<id>
EDITORS = [("vscode", "VS Code"), ("vscode-insiders", "VS Code Insiders"), ("cursor", "Cursor")]
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
CREDITS = {
    "chibi": ART_CREDIT,
    "chibi_live": ART_CREDIT + ("\n\nLive version: the sticker \"stare\" cut into layers, hidden parts painted in, and "
                                "animated by this project. The changed art keeps the same license."),
    "crosspet": ("CrossPet Claude: art and lines from CrossPet (github.com/lokicorvus/crosspet, "
                 "characters/claude/), by lokicorvus and CrossPet contributors.\n"
                 "Design: the community Claude娘 design. CC BY-NC-SA 4.0, non-commercial use only.\n"
                 "Fan work, not affiliated with Anthropic."),
    "clawd": ("Clawd: animated pixel emoji from ClawdMoji (github.com/afspies/ClawdMoji) by afspies and "
              "contributors.\nTheir code is MIT; the Clawd character and the Anthropic spark mark belong to "
              "Anthropic, PBC.\nUnofficial fan project: the pictures are downloaded to this computer for "
              "personal use and are not redistributed."),
}


class Api:
    """Methods callable from the pages as window.pywebview.api.<name>()."""

    def __init__(self, app):
        self._app = app

    def ready(self, info=""):
        a = self._app
        if info:
            print("[mascot] page: %s" % str(info)[:200], flush=True)
        a.page_ready = True
        return {"settings": a.page_settings(), "state": a.state()}

    def click(self):
        """Clicked her during an alert: dismiss it (going to the session is in the bubble's window)."""
        a = self._app
        e = a.book.first()
        if e is None:
            return None
        a.book.pending.remove(e)
        return a.state()

    def goto_session(self, session_id):
        return self._app.goto_session(session_id)

    def goto_and_dismiss(self, alert_id, session_id):
        """Go to session from the message window: dismiss that alert and close the window."""
        a = self._app
        a.goto_session(session_id)
        a.book.pending = [p for p in a.book.pending if str(p.get("id")) != str(alert_id)]
        a.close_text("message")
        a.js("window.mascot && (window.mascot.ack(), window.mascot.update(%s))" % json.dumps(a.state()))
        return True

    def ack_all(self):
        self._app.book.pending = []
        return self._app.state()

    def open_message(self):
        """Show the alert in the bubble in full, in its own window (dismissed from there)."""
        a = self._app
        if a.book.pending:
            a.show_message(a.book.first())
        return True

    def show_alert(self, alert_id):
        """Show another of the pending alerts in the message window."""
        a = self._app
        e = a.alert_by_id(alert_id)
        if e:
            a.show_message(e)
        return True

    def dismiss(self, alert_id, then_show=None):
        """Dismiss one alert by id (from the message window). The window then shows `then_show`
        (or the next alert, if the dismissed one was on show), and closes when none are left."""
        a = self._app
        a.book.pending = [p for p in a.book.pending if str(p.get("id")) != str(alert_id)]
        nxt = a.alert_by_id(then_show) if then_show is not None else a.book.first()
        if nxt:
            a.show_message(nxt)
        else:
            a.close_text("message")
        a.js("window.mascot && (window.mascot.ack(), window.mascot.update(%s))" % json.dumps(a.state()))
        return True

    def close_message(self):
        self._app.close_text("message")
        return True

    def refresh(self):
        self._app.poller.wake.set()
        return True

    def details(self):
        self._app.show_details()
        return True

    def settings(self):
        self._app.open_settings()
        return True

    def get_settings(self):
        return self._app.settings_view()

    def save_settings(self, values):
        self._app.apply_settings(values)
        return self._app.settings_view()

    def preview_sound(self, name, volume=None):
        a = self._app
        return sounds.play(name, a.get("sound_volume") if volume is None else volume)

    def open_sound_folder(self):
        os.makedirs(sounds.OWN_DIR, exist_ok=True)
        subprocess.Popen(["open" if IS_MAC else "xdg-open", sounds.OWN_DIR])
        return True

    def close_settings(self):
        w = self._app.settings_window
        self._app.settings_window = None
        if w is not None:
            w.destroy()
        return True

    def about(self):
        a = self._app
        if a.character in CREDITS:
            a.show_text("About the art", CREDITS[a.character], "about")
            return True
        terms = ""
        p = os.path.join(LIVE2D, "使用條款.md")
        if os.path.exists(p):
            terms = open(p, encoding="utf-8").read()
        a.show_text("About the character", (
            "Claude 大小姐 Live2D model: %s\n"
            "Player p2l.js / p2l_runtime.wasm: PSD2Live, MIT license.\n"
            "Fan work, not affiliated with Anthropic.\n\n%s" % (MODEL_PAGE, terms)), "about")
        return True

    def quit(self):
        self._app.quit()
        return True


# ---------------------------------------------------------------- app
class App:
    def __init__(self, args, webview):
        self.args, self.webview = args, webview
        self.cfg = load_cfg()
        if args.reset_pos:
            self.cfg.pop("live2d_pos", None)
        # command-line options are remembered, as if set in Settings
        if args.no_hops:
            self.cfg["hops"] = False
        if args.calm:
            self.cfg["calm"] = True
        if args.no_sound:
            self.cfg["muted"] = True
        if args.interval and not args.demo:
            self.cfg["interval"] = args.interval
        self.character = args.character or self.cfg.get("character", "chibi")
        if self.character not in DEFAULT_SIZE:
            self.character = "chibi"
        if args.size:
            self.cfg["size_" + self.character] = args.size
        save_cfg(self.cfg)
        self.args.interval = 4 if args.demo else self.get("interval")
        self.book = Book(args, muted=self.get("muted"))
        self.book.handoff_seen = dict(self.cfg.get("handoff_seen", {}))
        self.apply_book_settings()
        self.q = queue.Queue()
        self.poller = (DemoPoller if args.demo else Poller)(args, self.q)
        self.poller.local_on = bool(self.get("local_sessions"))
        self.page_ready, self.running = False, True
        self.text_windows, self.settings_window = {}, None
        self.pos = None                    # last known window position (x, y)
        self.cursor = cursor_reader()
        self.layout()

    # ---- settings
    def get(self, key):
        return self.cfg.get(key, DEFAULTS.get(key))

    def size_of(self, character):
        return int(self.cfg.get("size_" + character) or DEFAULT_SIZE[character])

    def apply_book_settings(self):
        self.book.muted = bool(self.get("muted"))
        self.book.job_alerts = bool(self.get("job_alerts"))
        self.book.session_uri = self.session_uri
        self.book.play_sound = lambda kind: sounds.play(self.get(sounds.SOUND_KEYS.get(kind, "")) or "",
                                                         self.get("sound_volume"))
        self.book.handoff_on = bool(self.get("handoff_on"))
        self.book.handoff_ctx = int(self.get("handoff_ctx_k")) * 1000
        self.book.handoff_idle = int(self.get("handoff_idle_min")) * 60

    def page_settings(self):
        return {"muted": self.get("muted"), "quietBubble": self.get("quiet_bubble"),
                "hops": self.get("hops"), "calm": self.get("calm"), "lines": self.get("lines")}

    def settings_view(self):
        v = {k: self.get(k) for k in DEFAULTS}
        v.update(character=self.character, size=self.size,
                 characters=[{"id": c, "label": l} for c, l in CHARACTERS],
                 editors=[{"id": c, "label": l} for c, l in EDITORS],
                 sound_events=[{"key": sounds.SOUND_KEYS[k], "label": l} for k, l, _ in sounds.EVENTS],
                 sounds=[{"id": n, "label": n + (" ★" if own else "")} for n, _, own in sounds.list_sounds()],
                 sound_folder=sounds.OWN_DIR,
                 sizes={c: self.size_of(c) for c in DEFAULT_SIZE})
        return v

    def apply_settings(self, v):
        def num(key, lo, hi, cast=int):
            try:
                return max(lo, min(hi, cast(v[key])))
            except (KeyError, TypeError, ValueError):
                return self.get(key)
        for key in ("hops", "calm", "lines", "muted", "quiet_bubble", "handoff_on", "focus_window", "job_alerts",
                    "local_sessions"):
            if key in v:
                self.cfg[key] = bool(v[key])
        if v.get("editor") in dict(EDITORS):
            self.cfg["editor"] = v["editor"]
        names = {n for n, _, _ in sounds.list_sounds()}
        for key in sounds.SOUND_KEYS.values():
            if key in v and (v[key] == "" or v[key] in names):
                self.cfg[key] = v[key]
        if "sound_volume" in v:
            self.cfg["sound_volume"] = num("sound_volume", 0, 100)
        self.cfg["interval"] = num("interval", 1, 60, float)
        self.cfg["handoff_ctx_k"] = num("handoff_ctx_k", 50, 2000)
        self.cfg["handoff_idle_min"] = num("handoff_idle_min", 1, 600)
        character = v.get("character", self.character)
        if character not in DEFAULT_SIZE:
            character = self.character
        size = v.get("size") or self.size_of(character)
        try:
            self.cfg["size_" + character] = max(SIZE_LIMITS[0], min(SIZE_LIMITS[1], int(size)))
        except (TypeError, ValueError):
            pass
        save_cfg(self.cfg)
        self.poller.local_on = bool(self.get("local_sessions"))
        if not self.args.demo and self.args.interval != self.cfg["interval"]:
            self.args.interval = self.cfg["interval"]
            self.poller.wake.set()
        self.apply_book_settings()
        if character != self.character or self.size_of(character) != self.size:
            self.set_character(character)
        else:
            self.js("window.mascot && window.mascot.settings(%s)" % json.dumps(self.page_settings()))

    def layout(self):
        """Window size, page URL path and her head position for the current character."""
        self.size = self.size_of(self.character)
        if self.character in ("chibi", "chibi_live", "crosspet", "clawd"):
            ratio = {"crosspet": 1.15, "chibi_live": 1.25}.get(self.character, 1.0)
            self.W = max(220, int(self.size * ratio) + 40)
            self.H = BUBBLE_H + self.size + 24
            self.head = (self.W / 2, BUBBLE_H + 24 + self.size * 0.4)
            self.page = "/web/sprite.html?set=%s&size=%d" % (self.character, self.size)
        else:
            self.W, self.H = self.size, BUBBLE_H + int(round(self.size * 4 / 3))
            self.head = (self.W / 2, BUBBLE_H + self.size * 4 / 3 * 0.17)
            self.page = "/web/pet.html"

    def set_character(self, character):
        if character == "live2d" and not model_ok():
            fetch_model()
        if character == "clawd" and not clawd_ok():
            fetch_clawd()
        self.character = self.cfg["character"] = character
        save_cfg(self.cfg)
        self.layout()
        self.page_ready = False
        self.window.resize(self.W, self.H)
        self.window.load_url(self.base_url + self.page)

    def open_settings(self):
        if self.settings_window is not None:
            try:
                self.settings_window.show()
                return
            except Exception:
                self.settings_window = None
        w = self.webview.create_window("Mascot settings", self.base_url + "/web/settings.html",
                                       js_api=Api(self), width=420, height=820, on_top=True)
        self.settings_window = w
        try:
            def gone():
                self.settings_window = None
            w.events.closed += gone
        except Exception:
            pass

    # ---- state for the pages
    def state(self):
        b = self.book
        mood = b.mood()
        alert = None
        if b.pending:
            e = b.first()
            alert = {"id": e.get("id"), "kind": e.get("kind"), "title": e.get("title"), "text": e.get("text")}
        h = time.localtime().tm_hour
        strained = b.strained()
        return {"mood": mood, "alert": alert, "lines": list(b.bubble_lines(mood)), "ctx": b.ctx_frac(),
                "pending": len(b.pending), "night": h >= 23 or h < 6, "activity": b.activity(),
                "jobs": b.jobs_running(), "strained": strained, "ctxHigh": strained, "quota": b.quota()}

    def js(self, code):
        if not self.running:
            return
        try:
            self.window.evaluate_js(code)
        except Exception:
            pass

    def show_text(self, title, text, key):
        import html as _html
        page = ("<html><body style='margin:0;background:#fbf7ef'><pre style='font:12px Menlo,monospace;"
                "padding:12px;margin:0;white-space:pre'>%s</pre></body></html>" % _html.escape(text))
        w = self.text_windows.get(key)
        if w is not None:
            try:
                w.load_html(page)
                return
            except Exception:
                self.text_windows.pop(key, None)
        w = self.webview.create_window(title, html=page, width=900, height=460, on_top=True)
        self.text_windows[key] = w
        try:
            w.events.closed += lambda: self.text_windows.pop(key, None)
        except Exception:
            pass

    def alert_by_id(self, alert_id):
        for p in self.book.pending:
            if str(p.get("id")) == str(alert_id):
                return p
        return None

    def show_message(self, e):
        """The alert in full, with the other pending alerts (sessions first, then finished jobs) below."""
        import html as _html
        esc = lambda x: _html.escape(str(x if x is not None else ""))
        jsarg = lambda x: esc(json.dumps(x if x is None else str(x)))
        when = lambda p: time.strftime("%H:%M", time.localtime(p.get("t") or time.time()))
        seen = self.book.seen

        def origin(p):   # a job: the session that started it
            if is_job(p) and p.get("session") in seen:
                return " · from %s" % (seen[p["session"]].get("title") or p["session"][:8])
            return ""
        go = ("<button onclick='pywebview.api.goto_and_dismiss(%s, %s)'><b>Go to session</b></button>"
              % (jsarg(e.get("id")), jsarg(e.get("session")))) if self.session_uri(e.get("session")) else ""
        others = [p for p in self.book.pending if p is not e]
        others.sort(key=is_job)   # sessions waiting for you first
        rows = []
        for p in others:
            btns = "<button onclick='pywebview.api.show_alert(%s)'>Read</button>" % jsarg(p.get("id"))
            if self.session_uri(p.get("session")):
                btns += "<button onclick='pywebview.api.goto_session(%s)'>Go</button>" % jsarg(p.get("session"))
            btns += "<button onclick='pywebview.api.dismiss(%s, %s)'>Dismiss</button>" % (
                jsarg(p.get("id")), jsarg(e.get("id")))
            rows.append("<li class='%s'><span class=b>%s</span><span class=t>%s</span> <b>%s</b>: %s "
                        "<small>%s%s</small></li>" % (
                            "job" if is_job(p) else "sess", btns, esc(when(p)),
                            esc(KIND_LABEL.get(p.get("kind"), p.get("kind"))), esc(p.get("title")),
                            esc(short(p.get("text"), 70)), esc(origin(p))))
        more = ("<section><h2>Also waiting (%d)</h2><ul>%s</ul></section>" % (len(rows), "".join(rows))
                if rows else "")
        page = """<html><head><meta charset="utf-8"><style>
  body { margin:0; padding-bottom:52px; background:#fbf7ef; color:#3e2c28; font:13px -apple-system,"Helvetica Neue","PingFang TC",sans-serif; }
  header { padding:12px 16px 6px; } h1 { font-size:15px; margin:0 0 3px; } small { color:#8a7a70; }
  pre { margin:0; padding:10px 16px; white-space:pre-wrap; word-wrap:break-word; font:13px/1.45 inherit;
        -webkit-user-select:text; user-select:text; max-height:%s; overflow:auto; }
  section { border-top:1px solid #e8dcc6; padding:6px 16px; } h2 { font-size:12px; color:#8a6a3a; margin:4px 0; }
  ul { list-style:none; margin:0; padding:0; } li { padding:5px 0; border-bottom:1px solid #f0e7d6; overflow:hidden; }
  li.sess b { color:#c0504a; } li.job b { color:#6b7f4a; } .t { color:#8a7a70; font-size:11px; }
  .b { float:right; } .b button { padding:1px 10px; margin-left:4px; font-size:12px; }
  footer { position:fixed; bottom:0; left:0; right:0; padding:10px 16px; background:#fbf7ef; text-align:right;
           border-top:1px solid #e8dcc6; }
  button { font:inherit; padding:4px 14px; margin-left:8px; border:1px solid #b9924c; border-radius:14px;
           background:#fff; cursor:pointer; } button:hover { background:#7d2f3f; color:#fbf7ef; }
</style></head><body>
<header><h1>%s: %s</h1><small>%s · %s%s</small></header>
<pre>%s</pre>
%s
<footer><button onclick="pywebview.api.close_message()">Close</button>
<button onclick='pywebview.api.dismiss(%s)'>Dismiss</button>%s</footer>
</body></html>""" % ("calc(55vh - 60px)" if rows else "calc(100vh - 120px)",
                     esc(KIND_LABEL.get(e.get("kind"), e.get("kind"))), esc(e.get("title")), esc(when(e)),
                     esc("%s · %s" % (e.get("host"), e.get("cwd")) if e.get("host") else e.get("cwd")),
                     esc(origin(e)), esc(e.get("text")), more, jsarg(e.get("id")), go)
        w = self.text_windows.get("message")
        if w is not None:
            try:
                w.load_html(page)
                w.show()
                return
            except Exception:
                self.text_windows.pop("message", None)
        w = self.webview.create_window("Claude: %s" % KIND_LABEL.get(e.get("kind"), ""), html=page,
                                       js_api=Api(self), width=600, height=460, on_top=True)
        self.text_windows["message"] = w
        try:
            w.events.closed += lambda: self.text_windows.pop("message", None)
        except Exception:
            pass

    def session_uri(self, session_id):
        """Link that makes the Claude Code extension open this session, or None."""
        if not session_id or not UUID_RE.match(str(session_id)):
            return None
        return "%s://anthropic.claude-code/open?session=%s" % (self.get("editor"), urllib.parse.quote(session_id))

    def window_target(self, session_id):
        """(option, link) that brings forward the editor window holding this session, or None
        (then the session link alone goes to the window used last)."""
        info = self.book.seen.get(session_id) or {}
        if not self.get("focus_window"):
            return None
        return window_target(self.get("editor"), info.get("window"))

    def goto_session(self, session_id):
        """Bring the editor forward with that Claude session open: first the window that holds the
        session (the editor sends the session link to the window used last), then the link."""
        uri = self.session_uri(session_id)
        if not uri:
            return False
        target = self.window_target(session_id)
        cli = editor_cli(self.get("editor")) if target else None

        def go():
            if cli:
                try:
                    subprocess.run([cli, target[0], target[1]], timeout=20,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    time.sleep(0.4)     # let that window take focus before the link arrives
                except Exception as ex:
                    print("[mascot] could not bring the window forward: %s" % ex, file=sys.stderr)
            print("[mascot] go to session %s%s" % (session_id[:8], " in window %s" % target[1] if cli else
                                                  " (window: last used)"), file=sys.stderr)
            try:
                if IS_MAC:
                    subprocess.Popen(["open", uri])
                else:
                    import webbrowser
                    webbrowser.open(uri)
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()
        return True


    def details_html(self):
        import html as _html
        esc = lambda x: _html.escape(str(x if x is not None else ""))
        b = self.book
        snap = b.snap or {}
        now = snap.get("now") or time.time()
        q = b.quota()
        rows = []
        for x in snap.get("sessions", []):
            age = now - (x.get("updated") or now)
            doing = (x.get("activity") or "") if x.get("status") == "working" else ""
            btn = ("<button onclick='pywebview.api.goto_session(%s)'>Open</button>" % esc(json.dumps(x.get("session")))
                   if self.session_uri(x.get("session")) else "")
            rows.append("<tr class='%s'><td>%s</td><td>%s</td><td class=n>%s</td><td class=n>%s</td>"
                        "<td class=n>%s</td><td><b>%s</b><br><small>%s</small></td><td>%s</td></tr>" % (
                            esc(x.get("status")), esc(x.get("status")), esc(doing),
                            esc(fmt(x.get("context"))), esc(fmt(x.get("today"))),
                            esc("%dm" % (age / 60) if age >= 60 else "%ds" % age),
                            esc(x.get("title") or (x.get("session") or "")[:8]),
                            esc("%s · %s" % (x.get("host"), x.get("cwd")) if x.get("host") else x.get("cwd")), btn))
        jobs = "".join("<li>%s <b>%s</b> <small>%s</small></li>" % (esc(j.get("state")), esc(j["label"]), esc(j["log"]))
                       for j in snap.get("jobs", []))
        alerts = "".join("<li>%s <b>%s</b>: %s</li>" % (esc(KIND_LABEL.get(p["kind"], p["kind"])), esc(p.get("title")),
                                                        esc((p.get("text") or "")[:120])) for p in b.pending)
        return """<html><head><meta charset="utf-8"><style>
  body { margin:0; padding:12px 16px; background:#fbf7ef; color:#3e2c28; font:13px -apple-system,"Helvetica Neue","PingFang TC",sans-serif; }
  h1 { font-size:14px; margin:0 0 4px; } small { color:#8a7a70; } table { border-collapse:collapse; width:100%%; margin-top:10px; }
  th { text-align:left; font-size:11px; color:#8a6a3a; border-bottom:1px solid #e2d3b5; padding:4px 6px; }
  td { padding:5px 6px; border-bottom:1px solid #efe5d3; vertical-align:top; } td.n { text-align:right; white-space:nowrap; }
  tr.needs_input td:first-child, tr.finished td:first-child { color:#c0504a; font-weight:600; }
  tr.working td:first-child { color:#b78a1e; font-weight:600; }
  button { font:inherit; padding:2px 12px; border:1px solid #b9924c; border-radius:12px; background:#fff; cursor:pointer; }
  button:hover { background:#7d2f3f; color:#fbf7ef; } ul { margin:4px 0; padding-left:18px; }
</style></head><body>
<h1>Claude sessions on %s%s</h1>
<small>today %s tokens%s · updated %s%s</small>
<table><tr><th>status</th><th>doing</th><th>context</th><th>today</th><th>idle</th><th>session</th><th></th></tr>%s</table>
%s%s</body></html>""" % (
            esc(self.args.host),
            esc(" and this computer") if any(x.get("host") == LOCAL for x in snap.get("sessions", [])) else "",
            esc(fmt(snap.get("today_total"))),
            esc(" · plan " + ", ".join("%s %g%%" % x for x in q)) if q else "",
            time.strftime("%H:%M:%S", time.localtime(b.last_ok)) if b.last_ok else "never",
            esc(" · last error: " + b.err) if b.err else "", "".join(rows),
            "<h1 style='margin-top:14px'>Alerts</h1><ul>%s</ul>" % alerts if alerts else "",
            "<h1 style='margin-top:14px'>Watched jobs</h1><ul>%s</ul>" % jobs if jobs else "")

    def show_details(self):
        page = self.details_html()
        w = self.text_windows.get("details")
        if w is not None:
            try:
                w.load_html(page)
                return
            except Exception:
                self.text_windows.pop("details", None)
        w = self.webview.create_window("Claude sessions on %s" % self.args.host, html=page, js_api=Api(self),
                                       width=900, height=480, on_top=True)
        self.text_windows["details"] = w
        try:
            w.events.closed += lambda: self.text_windows.pop("details", None)
        except Exception:
            pass

    def close_text(self, key):
        w = self.text_windows.pop(key, None)
        if w is not None:
            try:
                w.destroy()
            except Exception:
                pass

    def read_pos(self):
        """Ask the window where it is (a round trip to the GUI thread): only from the loop."""
        try:
            self.pos = (int(self.window.x), int(self.window.y))
        except Exception:
            pass
        return self.pos

    def screens(self):
        try:
            return list(self.webview.screens)
        except Exception:
            return []

    def home_pos(self, screens):
        """Where she stands by default: the lower right of the main screen."""
        if not screens:
            return 200, 200
        s = screens[0]
        return int(max(0, s.width - self.W - 40)), int(max(40, s.height - self.H - 90))

    def bring_back(self):
        """Her screen was unplugged: move her to the main one."""
        screens = self.screens()
        if self.pos and screens and not on_screen(*self.pos, self.W, self.H, screens):
            x, y = self.home_pos(screens)
            try:
                self.window.move(x, y)
                self.pos = (x, y)
            except Exception:
                pass

    def save_cfg_now(self):
        if self.pos:                       # the last position the loop saw: never asks the window
            self.cfg["live2d_pos"] = list(self.pos)
        seen = sorted(self.book.handoff_seen.items(), key=lambda kv: kv[1] or 0)[-50:]
        self.cfg["handoff_seen"] = dict(seen)
        save_cfg(self.cfg)

    def quit(self):
        """Close everything and end the process. A call into a window that is going away
        can wait forever (macOS), so the process exits by itself shortly after, whatever
        is still waiting."""
        if not self.running:
            return
        self.running = False
        self.page_ready = False
        try:
            self.save_cfg_now()
        except Exception:
            pass
        print("[mascot] quitting", flush=True)
        threading.Timer(1.5, lambda: os._exit(0)).start()
        for w in list(self.text_windows.values()) + [self.settings_window, self.window]:
            try:
                if w is not None:
                    w.destroy()
            except Exception:
                pass

    def loop(self):
        """Runs in pywebview's worker thread: data in, state + gaze out."""
        self.poller.start()
        try:
            self.window.events.loaded.wait(30)
        except Exception:
            time.sleep(3)
        last_state, last_save, last_details, last_pos = 0.0, time.time(), 0.0, 0.0
        last_screens = time.time()
        while self.running:
            got = False
            try:
                while True:
                    kind, d = self.q.get_nowait()
                    got = True
                    if kind == "ok":
                        self.book.take(d)
                    else:
                        self.book.err = d
            except queue.Empty:
                pass
            now = time.time()
            if not self.running:
                break
            if now - last_pos > 0.5:
                last_pos = now
                self.read_pos()
            if now - last_screens > 5:
                last_screens = now
                self.bring_back()
            if self.page_ready and (got or now - last_state > 1.0):
                self.js("window.mascot && window.mascot.update(%s)" % json.dumps(self.state()))
                last_state = now
            if got and "details" in self.text_windows and now - last_details > 5:
                last_details = now
                self.show_details()
            if self.cursor and self.page_ready and self.pos:
                try:
                    cx, cy = self.cursor()
                    hx = self.pos[0] + self.head[0]
                    hy = self.pos[1] + self.head[1]
                    self.js("window.mascot && window.mascot.look(%.0f,%.0f)" % (cx - hx, cy - hy))
                except Exception:
                    pass
            if now - last_save > 15:
                last_save = now
                self.save_cfg_now()
            time.sleep(0.1)

    def run(self):
        srv = start_server()
        self.base_url = "http://127.0.0.1:%d" % srv.server_address[1]
        url = self.base_url + self.page
        screens = self.screens()
        x, y = self.cfg.get("live2d_pos") or (None, None)
        if x is not None and screens and not on_screen(x, y, self.W, self.H, screens):
            print("[mascot] her last place (%s, %s) is on no screen now: back to the main one" % (x, y), flush=True)
            x = None                       # e.g. that screen was unplugged; pywebview would crash there
        if x is None:
            x, y = self.home_pos(screens)
        self.pos = (x, y)
        # positions count from the main screen; without this pywebview takes the one with the focus
        where = {"screen": screens[0]} if screens and getattr(screens[0], "frame", None) is not None else {}
        self.window = self.webview.create_window(
            "Claude mascot", url, js_api=Api(self), width=self.W, height=self.H, x=x, y=y,
            resizable=False, frameless=True, transparent=True, on_top=True, easy_drag=False,
            background_color="#FFFFFF", **where)
        print("[mascot] %s character, window %dx%d at +%s+%s; polling %s every %gs. Ctrl-C here to quit." % (
            self.character, self.W, self.H, x, y, "demo data" if self.args.demo else self.args.host,
            self.args.interval), flush=True)
        self.webview.start(self.loop, debug=self.args.debug)
        # the last window closed (Quit, or closed some other way): save and leave at once
        self.running = False
        try:
            self.save_cfg_now()
        except Exception:
            pass
        os._exit(0)


def diagnose(args):
    print("Python   %s  (%s)" % (sys.version.split()[0], sys.executable))
    try:
        import webview
        print("OK   pywebview %s" % getattr(webview, "__version__", "?"))
    except Exception as e:
        print("FAIL pywebview not importable (%s) -> pip install pywebview" % e)
    for folder, ext in (("chibi", ".webp"), ("chibi_live", ".webp"), ("crosspet", ".webp")):
        d = os.path.join(HERE, folder)
        n = len([f for f in os.listdir(d) if f.endswith(ext)]) if os.path.isdir(d) else 0
        print("%s %s pictures: %d" % ("OK  " if n else "MISSING", folder, n))
    print("%s Live2D model files in %s%s" % ("OK  " if model_ok() else "--  ", LIVE2D,
                                              "" if model_ok() else " (downloaded when you switch to it)"))
    print("%s Clawd pictures in %s%s" % ("OK  " if clawd_ok() else "--  ", CLAWD,
                                         "" if clawd_ok() else " (downloaded when you switch to it)"))
    if IS_MAC:
        print("%s global cursor (AppKit)" % ("OK  " if cursor_reader() else "FAIL"))
        print("%s terminal-notifier%s" % ("OK  " if terminal_notifier() else "--  ", "" if terminal_notifier()
              else " not installed: notifications are not clickable (brew install terminal-notifier)"))
    editor = load_cfg().get("editor", "vscode")
    cli = editor_cli(editor)
    print("%s %s command-line tool%s" % ("OK  " if cli else "--  ", editor, " %s" % cli if cli else
          ": not found, so 'Go to session' opens the session in the window used last"))
    loc = local_status()
    if loc:
        n = len(loc.snapshot(0).get("sessions", []))
        print("OK   this computer's sessions: hooks installed, %d recent session%s" % (n, "" if n == 1 else "s"))
    else:
        print("--   this computer's sessions: hooks not installed here (python3 %s)"
              % os.path.join(os.path.dirname(HERE), "install_hooks.py"))
    print("...  ssh %s" % args.host)
    try:
        args.interval = args.interval or 3
        d = Poller(args, queue.Queue()).fetch()
        q = d.get("quota") or {}
        for x in d.get("sessions", [])[:6]:
            t = window_target(editor, x.get("window"))
            print("     session %s  %-12s window %s: %s" % (
                (x.get("session") or "")[:8], x.get("status"), (x.get("window") or "?")[:8],
                t[1] if t else ("not known here: link goes to the last-used window" if x.get("window")
                                else "not recorded yet (after its next prompt)")))
        print("OK   ssh + status: %d sessions; plan usage %s" % (
            len(d.get("sessions", [])),
            ", ".join("%s %s%%" % (l["kind"], l["percentUsed"]) for l in q.get("limits", [])) or
            "not reported (quota mod not installed, or no subscription limits)"))
    except Exception as e:
        print("FAIL ssh: %s" % e)


def main():
    ap = argparse.ArgumentParser(description="Claude 大小姐 desktop mascot")
    add_common_args(ap, HERE)
    ap.add_argument("--character", choices=list(DEFAULT_SIZE), default=None,
                    help="chibi (default), chibi_live, crosspet, clawd or live2d; remembered, also in Settings")
    ap.add_argument("--size", type=int, default=None,
                    help="sticker height, or Live2D window width (remembered per character)")
    ap.add_argument("--no-hops", action="store_true", help="no hopping on alerts (remembered)")
    ap.add_argument("--calm", action="store_true", help="calm motion: gentle breathing only (remembered)")
    ap.add_argument("--fetch-model", action="store_true", help="(re)download the Live2D model package")
    ap.add_argument("--diagnose", action="store_true", help="check setup and exit")
    ap.add_argument("--debug", action="store_true", help="pywebview debug mode (web inspector)")
    args = ap.parse_args()
    resolve_remote(args)
    character = args.character or load_cfg().get("character", "chibi")
    if args.fetch_model or (character == "live2d" and not model_ok()):
        fetch_model()
    if character == "clawd" and not clawd_ok():
        fetch_clawd()
    if args.diagnose:
        return diagnose(args)
    try:
        import webview
    except ImportError:
        sys.exit("[mascot] pywebview is missing: run  %s -m pip install pywebview" % sys.executable)
    App(args, webview).run()


if __name__ == "__main__":
    main()
