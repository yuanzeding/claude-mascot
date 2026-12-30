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
              "job_failed": "Job FAILED", "handoff": "Handoff?"}
# what Claude is doing (from the hooks' PreToolUse etc.), as shown in the bubble
ACT_LABEL = {"thinking": "thinking…", "reading": "reading files", "writing": "editing files",
             "running": "running commands", "web": "searching the web",
             "delegating": "subagents at work", "compacting": "compacting context",
             "error": "hit an error", "asking": "asking you", "working": "working"}
QUOTA_LABEL = {"five_hour": "5h", "seven_day": "wk", "spend_limit": "spend"}
ACTIVITY_FRESH_S = 600    # an activity older than this is not shown
QUOTA_FRESH_S = 6 * 3600  # nor a quota reading older than this
ART_CREDIT = ("素材：Claude大小姐的日记本（github.com/opsCar/claude-daxiaojie-assets）\n"
              "角色设定：ZipZipPipe（胖次狐）· 设定图：lmy414/ai-chan-sheets\n"
              "CC BY-NC-SA 4.0 — non-commercial use only. Fan work, not affiliated with Anthropic.")


def terminal_notifier():
    """Path of terminal-notifier (brew install terminal-notifier), whose notifications can
    open a link when clicked; None when it is not installed."""
    import shutil
    for p in (shutil.which("terminal-notifier"), "/opt/homebrew/bin/terminal-notifier",
              "/usr/local/bin/terminal-notifier"):
        if p and os.path.exists(p):
            return p
    return None


JOB_KINDS = ("job_done", "job_failed")


def is_job(e):
    return (e or {}).get("kind") in JOB_KINDS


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


REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL = "this computer"


def local_status():
    """mascot_status of this computer (its own hooks write <repo>/state), or None when the
    hooks are not installed here (python3 install_hooks.py on this computer installs them)."""
    if not os.path.isdir(os.path.join(REPO, "state", "sessions")):
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("mascot_status_local", os.path.join(REPO, "mascot_status.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def merge(remote, local, host):
    """One snapshot from the host's and this computer's: every session, alert and job tagged
    with where it runs ("host"); tokens summed; the fresher plan-usage reading."""
    parts = [(d, h) for d, h in ((remote, host), (local, LOCAL)) if d]
    out = {"now": (remote or local)["now"], "today_total": 0, "sessions": [], "events": [], "jobs": [],
           "quota": None}
    for d, h in parts:
        out["today_total"] += d.get("today_total") or 0
        for key in ("sessions", "events", "jobs"):
            out[key] += [dict(x, host=h) for x in d.get(key, [])]
        q = d.get("quota")
        if q and (not out["quota"] or (q.get("t") or 0) > (out["quota"].get("t") or 0)):
            out["quota"] = q
    out["sessions"].sort(key=lambda x: -(x.get("updated") or 0))
    out["events"].sort(key=lambda e: e.get("t") or 0)
    return out


class Poller(threading.Thread):
    """Background thread: the host's snapshot over ssh, plus this computer's own sessions
    when its hooks are installed here; puts ("ok", merged snapshot) or ("err", msg) on a queue."""

    def __init__(self, args, q):
        super().__init__(daemon=True)
        self.args, self.q, self.since = args, q, 0
        self.wake = threading.Event()
        self.local_on = True      # Settings: also this computer's sessions
        self.local_since, self._local = 0, None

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

    def fetch_local(self):
        """This computer's snapshot, or None (off, or no hooks installed here)."""
        if not self.local_on:
            return None
        if self._local is None:
            self._local = local_status() or False
        if not self._local:
            self._local = None      # look again next time (hooks may be installed meanwhile)
            return None
        d = self._local.snapshot(self.local_since)
        self.local_since = d.get("last_id", self.local_since)
        return d

    def poll(self):
        remote = local = None
        err = lerr = None
        try:
            remote = self.fetch()
            self.since = remote.get("last_id", self.since)
        except Exception as e:
            err = str(e)
        try:
            local = self.fetch_local()
        except Exception as e:
            lerr = "this computer: %s" % e
        if remote is None and local is None:
            return ("err", err or lerr)
        d = merge(remote, local, self.args.host)
        d["error"] = err and "%s: %s" % (self.args.host, err) or lerr
        return ("ok", d)

    def run(self):
        while True:
            self.q.put(self.poll())
            self.wake.wait(self.args.interval)
            self.wake.clear()


class DemoPoller(Poller):
    """Fake data that walks through every state, for trying the look without ssh."""

    def fetch_local(self):
        return None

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
        acts = ["thinking", "reading", "writing", "running", "web", "delegating", "compacting", "error"]
        return {"now": now, "today_total": 1.2e6 + k * 1e4, "last_id": k, "events": ev,
                "quota": {"t": now, "limits": [
                    {"kind": "five_hour", "percentUsed": (k * 7) % 100, "resetsAt": None},
                    {"kind": "seven_day", "percentUsed": 23}]},
                "sessions": [{"session": "demo", "title": "Demo session", "cwd": "/demo",
                              "status": "working" if k % 3 else "finished", "updated": now,
                              "activity": acts[k % len(acts)], "activity_t": now,
                              "context": ctx, "total": 3e6, "output": 4e4, "subagents": 0,
                              "today": 9e5, "model": "demo"},
                             {"session": "demo-idle", "title": "Long idle session", "cwd": "/demo",
                              "status": "finished", "updated": now - 41 * 60, "context": 450000,
                              "total": 9e6, "output": 1e5, "subagents": 0, "today": 1e6}],
                "jobs": [{"label": "demo-job", "log": "/demo/log", "state": "running"}]}


class Book:
    """Latest snapshot + pending alerts; decides the mood and the bubble text."""

    def __init__(self, args, muted=False):
        self.args, self.muted = args, muted
        self.snap, self.err, self.last_ok, self.pending = None, None, 0.0, []
        # handoff reminder: a session with a big context that has been idle a while
        self.handoff_on, self.handoff_ctx, self.handoff_idle = True, 400000, 40 * 60
        self.handoff_seen = {}   # session -> its 'updated' when last reminded (persisted by the app)
        self.job_alerts = False  # watched jobs end as silent alerts; a notification only if asked for
        self.session_uri = None  # callable: session id -> link that opens that Claude session
        self.seen = {}           # session id -> {root, entry, title}: which window holds it, kept past the list
        self.play_sound = None   # callable: alert kind -> plays that kind's sound (Settings → Sounds)

    def take(self, d):
        self.snap, self.err, self.last_ok = d, d.get("error"), time.time()
        sess = {s["session"]: s for s in d.get("sessions", [])}
        for sid, s in sess.items():
            self.seen[sid] = {"root": s.get("root") or s.get("cwd"), "entry": s.get("entry"),
                              "window": s.get("window"), "title": s.get("title")}
        for e in d.get("events", []):
            if is_job(e):
                # listed with the alerts, but silent unless asked for: the session that started it handles it
                self.pending = [p for p in self.pending if not (is_job(p) and p.get("title") == e.get("title"))]
                self.pending.append(e)
                if self.job_alerts:
                    self.notify(e)
                else:
                    self.sound(e["kind"])   # no banner; its sound only if one is chosen (none by default)
                continue
            old = [p for p in self.pending if not is_job(p) and e.get("session")
                   and p.get("session") == e.get("session")]
            for p in old:
                self.pending.remove(p)
            self.pending.append(e)
            # one sound per alert; no 2nd sound for Claude's idle reminder after a finished turn
            if not old or (e["kind"] != old[-1]["kind"]
                           and not (old[-1]["kind"] == "finished" and e["kind"] == "needs_input")):
                self.notify(e)
        self.check_handoff(d)
        keep = []
        for p in self.pending:  # the user already answered that session
            s = None if is_job(p) else sess.get(p.get("session"))
            if s and s.get("status") == "working" and (s.get("updated") or 0) > p.get("t", 0) + 1:
                continue
            keep.append(p)
        self.pending = keep[-30:]

    def check_handoff(self, d):
        """Alert once per idle stretch when a session's context is big and it has sat idle."""
        if not self.handoff_on:
            return
        now = d.get("now") or time.time()   # the host's clock, like 'updated'
        for s in d.get("sessions", []):
            if s.get("status") not in ("finished", "needs_input"):
                continue
            up = s.get("updated") or now
            idle = now - up
            if (s.get("context") or 0) < self.handoff_ctx or idle < self.handoff_idle:
                continue
            sid = s.get("session")
            if self.handoff_seen.get(sid) == up:
                continue
            self.handoff_seen[sid] = up
            e = {"id": "handoff-%s-%d" % (sid, up), "t": time.time(), "kind": "handoff",
                 "session": sid, "title": s.get("title") or "session", "cwd": s.get("cwd"),
                 "text": "ctx %s, idle %d min: time for a handoff?" % (fmt(s.get("context")), idle // 60)}
            self.pending = [p for p in self.pending if is_job(p) or p.get("session") != sid] + [e]
            self.notify(e)

    def first(self):
        """The alert to show and act on: sessions waiting for you come before finished jobs."""
        for p in self.pending:
            if not is_job(p):
                return p
        return self.pending[0] if self.pending else None

    def quota(self):
        """[(label, percent)] of the fresh rate-limit windows, from the quota mod."""
        q = (self.snap or {}).get("quota") or {}
        now = (self.snap or {}).get("now") or time.time()
        if not q.get("limits") or now - (q.get("t") or 0) > QUOTA_FRESH_S:
            return []
        out = []
        for l in q["limits"]:
            reset = l.get("resetsAt")
            if reset:
                try:
                    import datetime
                    ts = datetime.datetime.fromisoformat(reset.replace("Z", "+00:00")).timestamp()
                    if ts < now:
                        continue   # that window has reset since the reading
                except ValueError:
                    pass
            out.append((QUOTA_LABEL.get(l["kind"], l["kind"]), l.get("percentUsed") or 0))
        return out

    def quota_max(self):
        return max([p for _, p in self.quota()] or [0])

    def activity(self):
        """What the most recently active working session is doing, or None."""
        snap = self.snap or {}
        now = snap.get("now") or time.time()
        for s in snap.get("sessions", []):   # newest first
            if s.get("status") == "working":
                if s.get("activity") and now - (s.get("activity_t") or 0) < ACTIVITY_FRESH_S:
                    return s["activity"]
                return None
        return None

    def jobs_running(self):
        """How many watched background jobs are running."""
        return sum(j.get("state") == "running" for j in (self.snap or {}).get("jobs", []))

    def strained(self):
        return self.ctx_frac() >= 0.8 or self.quota_max() >= 90

    def sound(self, kind):
        if self.muted or self.args.demo or not self.play_sound:
            return
        try:
            self.play_sound(kind)
        except Exception:
            pass

    def notify(self, e):
        """A banner (silent: the app plays the alert's own sound, which may be any file)."""
        if self.muted or self.args.demo:
            return
        self.sound(e["kind"])
        title = "Claude · %s" % KIND_LABEL.get(e["kind"], e["kind"])
        text = "%s — %s" % (short(e.get("title"), 60), short(e.get("text"), 120))
        try:
            uri = self.session_uri(e.get("session")) if self.session_uri else None
            tn = terminal_notifier()
            if IS_MAC and tn:
                # clicking this notification opens the Claude session it is about
                cmd = [tn, "-title", title, "-message", text, "-group", "claude-mascot"]
                if uri:
                    cmd += ["-open", uri]
                subprocess.Popen(cmd)
            elif IS_MAC:
                q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
                subprocess.Popen(["osascript", "-e", 'display notification "%s" with title "%s"'
                                  % (q(text), q(title))])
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
            e = self.first()
            return ("%s: %s" % (KIND_LABEL.get(e["kind"], e["kind"]), e.get("title") or ""),
                    e.get("text") or e.get("cwd") or "")
        ss = self.snap.get("sessions", [])
        q = self.quota()
        today = fmt(self.snap.get("today_total"))
        if q:
            l1 = "ctx %s · %s" % (fmt(self.ctx()), " · ".join("%s %g%%" % x for x in q))
        else:
            l1 = "ctx %s · today %s" % (fmt(self.ctx()), today)
        nw = sum(s.get("status") == "working" for s in ss)
        nj = self.jobs_running()
        parts = []
        if nw:
            parts.append(ACT_LABEL.get(self.activity() or "working", "working"))
            if nw > 1:
                parts.append("%d sessions" % nw)
        if nj:
            parts.append("%d job%s running" % (nj, "s" if nj > 1 else ""))
        if self.err:      # one source failed, the other still answers
            parts.append(short(self.err, 40))
        if not parts:
            parts = ["all quiet"] + (["today %s" % today] if q else [])
        return l1, " · ".join(parts)

    def details_text(self):
        s = self.snap or {}
        now = time.time()
        out = ["Host %s   today %s tokens   polled %s" % (
            self.args.host, fmt(s.get("today_total")),
            time.strftime("%H:%M:%S", time.localtime(self.last_ok)) if self.last_ok else "never")]
        if self.err:
            out.append("last error: %s" % self.err)
        q = self.quota()
        if q:
            out.append("plan usage: " + "   ".join("%s %g%%" % x for x in q))
        out += ["", "%-12s %-11s %7s %7s %7s %6s  %s" % ("status", "doing", "context", "total", "today",
                                                         "age", "session")]
        for x in s.get("sessions", []):
            age = now - (x.get("updated") or now)
            out.append("%-12s %-11s %7s %7s %7s %6s  %s  [%s]" % (
                x.get("status"), (x.get("activity") or "") if x.get("status") == "working" else "",
                fmt(x.get("context")), fmt(x.get("total")), fmt(x.get("today")),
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
    ap.add_argument("--interval", type=float, default=None,
                    help="poll interval in s (default 3; remembered, also in Settings)")
    ap.add_argument("--remote-python", help="python on that host (default: python3; remembered)")
    ap.add_argument("--remote-script", help="mascot_status.py on that host "
                    "(default: ~/.claude/mascot/mascot_status.py; remembered)")
    ap.add_argument("--ctx-window", type=float, default=1_000_000,
                    help="context window for the bar (default 1M)")
    ap.add_argument("--no-sound", action="store_true", help="start with notifications muted")
    ap.add_argument("--demo", action="store_true", help="fake data, no ssh")
    ap.add_argument("--reset-pos", action="store_true", help="forget the saved window position")
