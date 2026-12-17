"""Shared, GUI-free part of the desktop mascot: polling the host over ssh,
alert bookkeeping, notifications and text formatting. Used by mascot_pet.py.
"""
import json
import os
import random
import subprocess
import sys
import threading
import time

CFG = os.path.expanduser("~/.claude_mascot.json")
IS_MAC = sys.platform == "darwin"
KIND_LABEL = {"finished": "Done", "needs_input": "Needs you", "job_done": "Job done",
              "job_failed": "Job FAILED"}
ART_CREDIT = ("素材：Claude大小姐的日记本（github.com/opsCar/claude-daxiaojie-assets）\n"
              "角色设定：ZipZipPipe（胖次狐）· 设定图：lmy414/ai-chan-sheets\n"
              "CC BY-NC-SA 4.0 — non-commercial use only. Fan work, not affiliated with Anthropic.")


def fmt(n):
    n = n or 0
    if n >= 1e6:
        return "%.1fM" % (n / 1e6)
    if n >= 1e3:
        return "%.0fk" % (n / 1e3)
    return str(int(n))


def short(s, n):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def load_cfg():
    try:
        with open(CFG) as f:
            return json.load(f)
    except Exception:
        return {}


def save_cfg(d):
    try:
        with open(CFG, "w") as f:
            json.dump(d, f)
    except Exception:
        pass


class Poller(threading.Thread):
    """Background thread: ssh to the host, put ("ok", snapshot) / ("err", msg) on a queue."""

    def __init__(self, args, q):
        super().__init__(daemon=True)
        self.args, self.q, self.since = args, q, 0
        self.wake = threading.Event()

    def cmd(self):
        cp = os.path.expanduser("~/.ssh/cm-mascot-%r@%h:%p")
        return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                "-o", "ServerAliveInterval=30", "-o", "ControlMaster=auto",
                "-o", "ControlPath=" + cp, "-o", "ControlPersist=600",
                self.args.host, self.args.remote_python, self.args.remote_script,
                "--since", str(self.since)]

    def fetch(self):
        r = subprocess.run(self.cmd(), capture_output=True, text=True, timeout=45)
        if r.returncode != 0:
            msg = (r.stderr or "").strip().splitlines()
            raise RuntimeError(msg[-1][:140] if msg else "ssh exit %d" % r.returncode)
        return json.loads(r.stdout)

    def run(self):
        while True:
            try:
                d = self.fetch()
                self.since = d.get("last_id", self.since)
                self.q.put(("ok", d))
            except Exception as e:
                self.q.put(("err", str(e)))
            self.wake.wait(self.args.interval)
            self.wake.clear()


class DemoPoller(Poller):
    """Fake data that walks through every state, for trying the look without ssh."""

    def fetch(self):
        now = time.time()
        k = int(now / self.args.interval)
        kinds = ["finished", "needs_input", "job_done", "job_failed"]
        ev = []
        if k % 4 == 0:
            ev = [{"id": k, "t": now, "kind": kinds[(k // 4) % 4], "session": "demo%d" % k,
                   "title": "Demo session", "cwd": "/demo",
                   "text": "This is what an alert looks like."}]
        ctx = [120000, 380000, 650000, 870000][(k // 2) % 4]
        return {"now": now, "today_total": 1.2e6 + k * 1e4, "last_id": k, "events": ev,
                "sessions": [{"session": "demo", "title": "Demo session", "cwd": "/demo",
                              "status": "working" if k % 2 else "finished", "updated": now,
                              "context": ctx, "total": 3e6, "output": 4e4, "subagents": 0,
                              "today": 9e5, "model": "demo"}],
                "jobs": [{"label": "demo-job", "log": "/demo/log", "state": "running"}]}


class Book:
    """Latest snapshot + pending alerts; decides the mood and the bubble text."""

    def __init__(self, args, muted=False):
        self.args, self.muted = args, muted
        self.snap, self.err, self.last_ok, self.pending = None, None, 0.0, []

    def take(self, d):
        self.snap, self.err, self.last_ok = d, None, time.time()
        sess = {s["session"]: s for s in d.get("sessions", [])}
        for e in d.get("events", []):
            old = [p for p in self.pending if e.get("session") and p.get("session") == e.get("session")]
            for p in old:
                self.pending.remove(p)
            self.pending.append(e)
            # one sound per alert; no 2nd sound for Claude's idle reminder after a finished turn
            if not old or (e["kind"] != old[-1]["kind"]
                           and not (old[-1]["kind"] == "finished" and e["kind"] == "needs_input")):
                self.notify(e)
        keep = []
        for p in self.pending:  # the user already answered that session
            s = sess.get(p.get("session"))
            if s and s.get("status") == "working" and (s.get("updated") or 0) > p.get("t", 0) + 1:
                continue
            keep.append(p)
        self.pending = keep[-30:]

    def notify(self, e):
        if self.muted or self.args.demo:
            return
        title = "Claude · %s" % KIND_LABEL.get(e["kind"], e["kind"])
        text = "%s — %s" % (short(e.get("title"), 60), short(e.get("text"), 120))
        try:
            if IS_MAC:
                q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
                snd = "Basso" if e["kind"] == "job_failed" else "Glass"
                subprocess.Popen(["osascript", "-e", 'display notification "%s" with title "%s" '
                                  'sound name "%s"' % (q(text), q(title), snd)])
            elif sys.platform.startswith("linux"):
                subprocess.Popen(["notify-send", title, text])
        except Exception:
            pass

    def mood(self):
        if self.snap is None or (self.err and time.time() - self.last_ok > 3 * self.args.interval):
            return "offline"
        if self.pending:
            return "alert"
        if any(s.get("status") == "working" for s in self.snap.get("sessions", [])):
            return "working"
        return "idle"

    def ctx(self):
        ss = (self.snap or {}).get("sessions", [])
        return ss[0]["context"] if ss else 0

    def ctx_frac(self):
        return min(1.0, self.ctx() / float(self.args.ctx_window))

    def bubble_lines(self, mood):
        if mood == "offline":
            if not self.err:
                return "Connecting to %s…" % self.args.host, "waiting for the first poll"
            return "Can't reach %s" % self.args.host, short(self.err, 60)
        if self.pending:
            e = self.pending[0]
            return ("%s: %s" % (KIND_LABEL.get(e["kind"], e["kind"]), e.get("title") or ""),
                    e.get("text") or e.get("cwd") or "")
        ss = self.snap.get("sessions", [])
        l1 = "ctx %s · today %s" % (fmt(self.ctx()), fmt(self.snap.get("today_total")))
        nw = sum(s.get("status") == "working" for s in ss)
        nj = sum(j.get("state") == "running" for j in self.snap.get("jobs", []))
        parts = []
        if nw:
            parts.append("%d working" % nw)
        if nj:
            parts.append("%d job%s running" % (nj, "s" if nj > 1 else ""))
        return l1, " · ".join(parts) or "all quiet"

    def details_text(self):
        s = self.snap or {}
        now = time.time()
        out = ["Host %s   today %s tokens   polled %s" % (
            self.args.host, fmt(s.get("today_total")),
            time.strftime("%H:%M:%S", time.localtime(self.last_ok)) if self.last_ok else "never")]
        if self.err:
            out.append("last error: %s" % self.err)
        out += ["", "%-12s %7s %7s %7s %6s  %s" % ("status", "context", "total", "today", "age", "session")]
        for x in s.get("sessions", []):
            age = now - (x.get("updated") or now)
            out.append("%-12s %7s %7s %7s %6s  %s  [%s]" % (
                x.get("status"), fmt(x.get("context")), fmt(x.get("total")), fmt(x.get("today")),
                "%dm" % (age / 60) if age >= 60 else "%ds" % age,
                short(x.get("title") or x.get("session", "")[:8], 44),
                os.path.basename(x.get("cwd") or "")))
        jobs = s.get("jobs", [])
        if jobs:
            out += ["", "Watched jobs:"]
            out += ["  %-8s %-30s %s" % (j.get("state"), j["label"], j["log"]) for j in jobs]
        if self.pending:
            out += ["", "Alerts (click her to dismiss one):"]
            for p in self.pending:
                out.append("  %s  %-10s %s — %s" % (
                    time.strftime("%H:%M", time.localtime(p.get("t", 0))),
                    KIND_LABEL.get(p["kind"], p["kind"]), short(p.get("title"), 40),
                    short(p.get("text"), 60)))
        return "\n".join(out)


REMOTE_DEFAULTS = {"remote_python": "python3", "remote_script": "~/.claude/mascot/mascot_status.py"}


def resolve_remote(args):
    """Fill --host / --remote-* from the saved settings; remember the ones given now."""
    cfg = load_cfg()
    changed = False
    for key in ("host", "remote_python", "remote_script"):
        val = getattr(args, key)
        if val:
            changed |= cfg.get(key) != val
            cfg[key] = val
        else:
            setattr(args, key, cfg.get(key) or REMOTE_DEFAULTS.get(key))
    if changed:
        save_cfg(cfg)
    if not args.host and not args.demo:
        sys.exit("[mascot] first run: tell me where Claude Code runs, e.g.  --host myserver  "
                 "(an ssh alias that works without a password). It is remembered.")
    if not args.host:
        args.host = "demo"


def add_common_args(ap, here):
    ap.add_argument("--host", help="ssh host or alias of the machine running Claude Code "
                    "(needed once; remembered in %s)" % CFG)
    ap.add_argument("--interval", type=float, default=10, help="poll interval in s (default 10)")
    ap.add_argument("--remote-python", help="python on that host (default: python3; remembered)")
    ap.add_argument("--remote-script", help="mascot_status.py on that host "
                    "(default: ~/.claude/mascot/mascot_status.py; remembered)")
    ap.add_argument("--ctx-window", type=float, default=1_000_000,
                    help="context window for the bar (default 1M)")
    ap.add_argument("--no-sound", action="store_true", help="start with notifications muted")
    ap.add_argument("--demo", action="store_true", help="fake data, no ssh")
    ap.add_argument("--reset-pos", action="store_true", help="forget the saved window position")
