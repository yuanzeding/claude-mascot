#!/usr/bin/env python3
"""Claude 大小姐 as a live desktop mascot for your Claude Code sessions.

A frameless, transparent, always-on-top window (pywebview, Safari's WebKit on a
Mac) shows Claude 大小姐 and a status bubble. Two characters (switch in the
right-click menu; the choice is remembered):
  chibi  (default) animated Q版 stickers: breathing, sway, lean toward the mouse,
         bobbing while Claude works, hops on alerts, crossfades between stickers.
         Art: Claude大小姐的日记本, CC BY-NC-SA 4.0 (chibi/ATTRIBUTION.txt).
  live2d the rigged PSD2Live model (blinks, gaze, lip sync, expressions). Every few
seconds it asks the host over ssh for the snapshot written by the Claude Code
hooks there (~/.claude/mascot/mascot_status.py):
  * context size of the latest session and tokens used today (bubble + bar)
  * a hop, a nod / head-shake, an expression, lip sync and a macOS notification
    when a session finishes a turn, needs your input, or a watched job ends
  * her eyes follow your mouse; while Claude works she looks down, reading

Mouse: drag = move; click = dismiss the alert shown (with no alert she reacts);
click on the bubble = session list; right-click = menu.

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
    python mascot_pet.py --character live2d  # the Live2D model
    python mascot_pet.py --diagnose          # check pywebview, model, ssh
"""
import argparse
import functools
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
                         save_cfg, IS_MAC, ART_CREDIT, resolve_remote)

LIVE2D = os.path.join(HERE, "live2d")
MODEL_PAGE = "https://github.com/Isha70852/zeroToHeroHandBook/releases/tag/claude-ojousama-v2"
MODEL_ZIP = ("https://github.com/Isha70852/zeroToHeroHandBook/releases/download/"
             "claude-ojousama-v2/claude-ojousama-viewer.zip")
NEEDED = ["p2l.js", "p2l_runtime.wasm", "claude.p2lrt", "reactions.json", "LICENSE-p2l-player.txt"]
BUBBLE_H = 92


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


# ---------------------------------------------------------------- local web server
class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def do_GET(self):  # serve only the page and the model, nothing else in this folder
        if not self.path.startswith(("/web/", "/live2d/", "/chibi/")) or ".." in self.path:
            self.send_error(404)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


def start_server():
    _Handler.extensions_map = dict(_Handler.extensions_map, **{".wasm": "application/wasm",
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


# ---------------------------------------------------------------- JS bridge
class Api:
    """Methods callable from the page as window.pywebview.api.<name>()."""

    def __init__(self, app):
        self._app = app

    def ready(self):
        a = self._app
        a.page_ready = True
        return {"settings": a.settings(), "state": a.state()}

    def click(self):
        a = self._app
        if not a.book.pending:
            return None
        a.book.pending.pop(0)
        return a.state()

    def ack_all(self):
        self._app.book.pending = []
        return self._app.state()

    def refresh(self):
        self._app.poller.wake.set()
        return True

    def toggle_mute(self):
        a = self._app
        a.book.muted = not a.book.muted
        a.cfg["muted"] = a.book.muted
        save_cfg(a.cfg)
        return a.book.muted

    def toggle_hops(self):
        a = self._app
        a.cfg["hops"] = not a.cfg.get("hops", True)
        save_cfg(a.cfg)
        return a.cfg["hops"]

    def toggle_calm(self):
        a = self._app
        a.cfg["calm"] = not a.cfg.get("calm", False)
        save_cfg(a.cfg)
        return a.cfg["calm"]

    def toggle_quiet(self):
        a = self._app
        a.cfg["quiet_bubble"] = not a.cfg.get("quiet_bubble", False)
        save_cfg(a.cfg)
        return a.cfg["quiet_bubble"]

    def details(self):
        self._app.show_text("Claude sessions on %s" % self._app.args.host, self._app.book.details_text(),
                            "details")
        return True

    def switch_character(self):
        self._app.switch()
        return True

    def about(self):
        if self._app.character == "chibi":
            self._app.show_text("About the art", ART_CREDIT, "about")
            return True
        terms = ""
        p = os.path.join(LIVE2D, "使用條款.md")
        if os.path.exists(p):
            terms = open(p, encoding="utf-8").read()
        self._app.show_text("About the character", (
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
        if args.no_hops:
            self.cfg["hops"] = False
            save_cfg(self.cfg)
        if args.calm:
            self.cfg["calm"] = True
            save_cfg(self.cfg)
        self.book = Book(args, muted=self.cfg.get("muted", args.no_sound))
        self.q = queue.Queue()
        self.poller = (DemoPoller if args.demo else Poller)(args, self.q)
        self.page_ready, self.running = False, True
        self.text_windows = {}
        self.cursor = cursor_reader()
        self.character = args.character or self.cfg.get("character", "chibi")
        self.layout()

    def layout(self):
        """Window size, page URL path and her head position for the current character."""
        if self.character == "chibi":
            self.size = int(self.args.size or 160)
            self.W = max(220, self.size + 60)
            self.H = BUBBLE_H + self.size + 24
            self.head = (self.W / 2, BUBBLE_H + 24 + self.size * 0.45)
            self.page = "/web/chibi.html?size=%d" % self.size
        else:
            self.size = int(self.args.size or 300)
            self.W, self.H = self.size, BUBBLE_H + int(round(self.size * 4 / 3))
            self.head = (self.W / 2, BUBBLE_H + self.size * 4 / 3 * 0.17)
            self.page = "/web/pet.html"

    def switch(self):
        self.character = "live2d" if self.character == "chibi" else "chibi"
        if self.character == "live2d" and not model_ok():
            fetch_model()
        self.cfg["character"] = self.character
        save_cfg(self.cfg)
        self.args.size = None   # each character uses its own default size
        self.layout()
        self.page_ready = False
        self.window.resize(self.W, self.H)
        self.window.load_url(self.base_url + self.page)

    def settings(self):
        return {"muted": self.book.muted, "quietBubble": self.cfg.get("quiet_bubble", False),
                "hops": self.cfg.get("hops", True), "calm": self.cfg.get("calm", False)}

    def state(self):
        b = self.book
        mood = b.mood()
        alert = None
        if b.pending:
            e = b.pending[0]
            alert = {"id": e.get("id"), "kind": e.get("kind"), "title": e.get("title"), "text": e.get("text")}
        h = time.localtime().tm_hour
        return {"mood": mood, "alert": alert, "lines": list(b.bubble_lines(mood)), "ctx": b.ctx_frac(),
                "pending": len(b.pending), "night": h >= 23 or h < 6, "ctxHigh": b.ctx_frac() >= 0.8}

    def js(self, code):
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
        w = self.webview.create_window(title, html=page, width=860, height=460, on_top=True)
        self.text_windows[key] = w
        try:
            w.events.closed += lambda: self.text_windows.pop(key, None)
        except Exception:
            pass

    def save_pos(self):
        try:
            self.cfg["live2d_pos"] = [int(self.window.x), int(self.window.y)]
            save_cfg(self.cfg)
        except Exception:
            pass

    def quit(self):
        self.running = False
        self.save_pos()
        for w in list(self.text_windows.values()):
            try:
                w.destroy()
            except Exception:
                pass
        self.window.destroy()

    def loop(self):
        """Runs in pywebview's worker thread: data in, state + gaze out."""
        self.poller.start()
        try:
            self.window.events.loaded.wait(30)
        except Exception:
            time.sleep(3)
        last_state, last_pos_save, last_details = 0.0, time.time(), 0.0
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
            if self.page_ready and (got or now - last_state > 1.0):
                self.js("window.mascot && window.mascot.update(%s)" % json.dumps(self.state()))
                last_state = now
            if got and "details" in self.text_windows and now - last_details > 5:
                last_details = now
                self.show_text("", self.book.details_text(), "details")
            if self.cursor and self.page_ready:
                try:
                    cx, cy = self.cursor()
                    hx = self.window.x + self.head[0]
                    hy = self.window.y + self.head[1]
                    self.js("window.mascot && window.mascot.look(%.0f,%.0f)" % (cx - hx, cy - hy))
                except Exception:
                    pass
            if now - last_pos_save > 15:
                last_pos_save = now
                self.save_pos()
            time.sleep(0.1)

    def run(self):
        srv = start_server()
        self.base_url = "http://127.0.0.1:%d" % srv.server_address[1]
        url = self.base_url + self.page
        x, y = self.cfg.get("live2d_pos", (None, None))
        if x is None:
            try:
                s = self.webview.screens[0]
                x, y = s.width - self.W - 40, max(40, s.height - self.H - 90)
            except Exception:
                x, y = 200, 200
        self.window = self.webview.create_window(
            "Claude mascot", url, js_api=Api(self), width=self.W, height=self.H, x=x, y=y,
            resizable=False, frameless=True, transparent=True, on_top=True, easy_drag=False,
            background_color="#FFFFFF")
        print("[mascot] %s character, window %dx%d at +%s+%s; polling %s every %gs. Ctrl-C here to quit." % (
            self.character, self.W, self.H, x, y, "demo data" if self.args.demo else self.args.host, self.args.interval),
            flush=True)
        self.webview.start(self.loop, debug=self.args.debug)


def diagnose(args):
    print("Python   %s  (%s)" % (sys.version.split()[0], sys.executable))
    try:
        import webview
        print("OK   pywebview %s" % getattr(webview, "__version__", "?"))
    except Exception as e:
        print("FAIL pywebview not importable (%s) -> pip install pywebview" % e)
    n = len([f for f in os.listdir(os.path.join(HERE, "chibi")) if f.endswith(".png")]) \
        if os.path.isdir(os.path.join(HERE, "chibi")) else 0
    print("%s chibi stickers: %d" % ("OK  " if n else "MISSING", n))
    print("%s Live2D model files in %s%s" % ("OK  " if model_ok() else "--  ", LIVE2D,
                                              "" if model_ok() else " (downloaded when you switch to it)"))
    if IS_MAC:
        print("%s global cursor (AppKit)" % ("OK  " if cursor_reader() else "FAIL"))
    print("...  ssh %s" % args.host)
    try:
        d = Poller(args, queue.Queue()).fetch()
        print("OK   ssh + status: %d sessions" % len(d.get("sessions", [])))
    except Exception as e:
        print("FAIL ssh: %s" % e)


def main():
    ap = argparse.ArgumentParser(description="Claude 大小姐 desktop mascot")
    add_common_args(ap, HERE)
    ap.add_argument("--character", choices=["chibi", "live2d"], default=None,
                    help="chibi (default; or the last one chosen in the menu) or live2d")
    ap.add_argument("--size", type=int, default=None,
                    help="chibi: sticker height (default 160); live2d: window width (default 300)")
    ap.add_argument("--no-hops", action="store_true",
                    help="no hopping on alerts (remembered; turn back on in the menu)")
    ap.add_argument("--calm", action="store_true",
                    help="calm motion: gentle breathing only (remembered; turn off in the menu)")
    ap.add_argument("--fetch-model", action="store_true", help="(re)download the model package")
    ap.add_argument("--diagnose", action="store_true", help="check setup and exit")
    ap.add_argument("--debug", action="store_true", help="pywebview debug mode (web inspector)")
    args = ap.parse_args()
    resolve_remote(args)
    if args.demo:
        args.interval = 4
    character = args.character or load_cfg().get("character", "chibi")
    if args.fetch_model or (character == "live2d" and not model_ok()):
        fetch_model()
    if args.diagnose:
        return diagnose(args)
    try:
        import webview
    except ImportError:
        sys.exit("[mascot] pywebview is missing: run  %s -m pip install pywebview" % sys.executable)
    App(args, webview).run()


if __name__ == "__main__":
    main()
