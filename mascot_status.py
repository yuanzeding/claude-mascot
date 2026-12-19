#!/usr/bin/env python3
"""Status snapshot for the desktop mascot, and the watch list for detached jobs.

  mascot_status.py [--since EVENT_ID]      JSON snapshot (what the Mac app polls)
  mascot_status.py text                    human-readable summary
  mascot_status.py watch add LABEL LOG MARKER [--pid-file F] [--fail REGEX]
  mascot_status.py watch list | rm LABEL | clear-done

A watched job fires a "job_done" alert once MARKER appears in the last 64 kB
of LOG. With --pid-file, it fires "job_failed" if the PID is gone and the
marker never appeared; with --fail, it fires "job_failed" when REGEX matches.
Run from a Claude Code session, the job remembers that session (the alert links to it).
"""
import json
import os
import re
import sys
import time
import fcntl
import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("CLAUDE_MASCOT_STATE") or os.path.join(ROOT, "state")
SESS = os.path.join(STATE, "sessions")
EVENTS = os.path.join(STATE, "events.jsonl")
WATCH = os.path.join(STATE, "watch.json")
LOCK = os.path.join(STATE, ".lock")
SHOW_HOURS = 12        # list sessions active in the last N hours
ENDED_SHOW_MIN = 10    # keep ended sessions for N minutes


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def _write(path, obj):
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def _tail(path, n=65536):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            sz = f.tell()
            f.seek(max(0, sz - n))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return None


def _pid_alive(pid_file):
    try:
        pid = int(open(pid_file).read().split()[0])
    except Exception:
        return None  # unknown
    try:
        os.kill(pid, 0)          # works on Linux and macOS
    except ProcessLookupError:
        return False
    except PermissionError:
        return True              # alive, owned by someone else
    except OSError:
        return None
    return True


def check_jobs():
    """Update watch.json; append job_done/job_failed events. Caller holds LOCK."""
    jobs = _load(WATCH, [])
    changed = False
    for j in jobs:
        if j.get("state") in ("done", "failed"):
            continue
        txt = _tail(j["log"])
        state = None
        if txt is not None and j["marker"] in txt:
            state = "done"
        elif txt is not None and j.get("fail") and re.search(j["fail"], txt):
            state = "failed"
        elif j.get("pid_file") and _pid_alive(j["pid_file"]) is False:
            txt2 = _tail(j["log"]) or ""
            state = "done" if j["marker"] in txt2 else "failed"
        if state:
            now = time.time()
            j["state"], j["finished"] = state, now
            changed = True
            last = (txt or "").strip().splitlines()[-1:] or [""]
            with open(EVENTS, "a") as f:
                f.write(json.dumps({"id": time.time_ns(), "t": now,
                                    "kind": "job_done" if state == "done" else "job_failed",
                                    "job": j["label"], "session": j.get("session"),
                                    "title": j["label"], "cwd": os.path.dirname(j["log"]),
                                    "text": last[0][:200]}) + "\n")
    if changed:
        _write(WATCH, jobs)
    return jobs


def snapshot(since=0):
    os.makedirs(SESS, exist_ok=True)
    with open(LOCK, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        jobs = check_jobs()
    now = time.time()
    today = datetime.date.today().isoformat()
    sessions, today_total = [], 0
    for fn in os.listdir(SESS):
        if not fn.endswith(".json"):
            continue
        st = _load(os.path.join(SESS, fn), None)
        if not st:
            continue
        tok = st.get("tokens", {})
        today_total += tok.get("days", {}).get(today, 0)
        age = now - st.get("updated", 0)
        if age > SHOW_HOURS * 3600:
            continue
        if st.get("status") == "ended" and age > ENDED_SHOW_MIN * 60:
            continue
        sessions.append({
            "session": st.get("session_id"), "title": st.get("title") or "",
            "cwd": st.get("cwd"), "root": st.get("root") or st.get("cwd"), "entry": st.get("entry"),
            "window": st.get("window"),
            "status": st.get("status"), "updated": st.get("updated"),
            "model": st.get("model"), "context": tok.get("context", 0),
            "total": tok.get("total", 0), "output": tok.get("output", 0),
            "subagents": tok.get("subagents", 0), "today": tok.get("days", {}).get(today, 0),
            "activity": (st.get("activity") or {}).get("kind"),
            "activity_t": (st.get("activity") or {}).get("t"),
        })
    sessions.sort(key=lambda s: -(s["updated"] or 0))
    events = []
    try:
        with open(EVENTS) as f:
            for line in f:
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if e.get("id", 0) > since:
                    events.append(e)
    except OSError:
        pass
    last_id = events[-1]["id"] if events else max(since, 1)
    if since == 0:  # first poll: don't replay history as alerts
        events = []
    quota = _load(os.path.join(STATE, "quota.json"), None)  # written by the mascot-quota mod
    return {"now": now, "today_total": today_total, "sessions": sessions, "quota": quota,
            "events": events[-50:], "last_id": last_id,
            "jobs": [j for j in jobs if j.get("state") not in ("done", "failed")
                     or now - j.get("finished", 0) < 3600]}


def fmt(n):
    n = n or 0
    return "%.1fM" % (n / 1e6) if n >= 1e6 else ("%.0fk" % (n / 1e3) if n >= 1e3 else str(n))


def text():
    s = snapshot()
    print("today: %s tokens" % fmt(s["today_total"]))
    q = s.get("quota") or {}
    if q.get("limits"):
        print("quota: " + "  ".join("%s %s%%" % (l["kind"], l["percentUsed"]) for l in q["limits"]))
    for x in s["sessions"]:
        print("  [%-11s] ctx %6s  total %6s  %-10s %s" % (x["status"], fmt(x["context"]), fmt(x["total"]),
                                                         x.get("activity") or "", x["title"][:60]))
    for j in s["jobs"]:
        print("  [job %-7s] %s  (%s)" % (j.get("state", "running"), j["label"], j["log"]))


def watch(args):
    os.makedirs(STATE, exist_ok=True)
    with open(LOCK, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        jobs = _load(WATCH, [])
        if args[:1] == ["add"] and len(args) >= 4:
            label, log, marker = args[1], os.path.abspath(args[2]), args[3]
            j = {"label": label, "log": log, "marker": marker, "added": time.time(),
                 "state": "running"}
            if os.environ.get("CLAUDE_CODE_SESSION_ID"):   # run from a Claude session: link the job to it
                j["session"] = os.environ["CLAUDE_CODE_SESSION_ID"]
            rest = args[4:]
            if "--pid-file" in rest:
                j["pid_file"] = os.path.abspath(rest[rest.index("--pid-file") + 1])
            if "--fail" in rest:
                j["fail"] = rest[rest.index("--fail") + 1]
            jobs = [x for x in jobs if x["label"] != label] + [j]
            _write(WATCH, jobs)
            print("watching %s: %r in %s" % (label, marker, log))
        elif args[:1] == ["rm"] and len(args) == 2:
            jobs = [x for x in jobs if x["label"] != args[1]]
            _write(WATCH, jobs)
        elif args[:1] == ["clear-done"]:
            jobs = [x for x in jobs if x.get("state") not in ("done", "failed")]
            _write(WATCH, jobs)
        elif args[:1] == ["list"]:
            for x in jobs:
                print("%-8s %-30s %s  [%s]" % (x.get("state"), x["label"], x["log"], x["marker"]))
        else:
            print(__doc__)
            sys.exit(2)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["watch"]:
        watch(a[1:])
    elif a[:1] == ["text"]:
        text()
    else:
        since = int(a[a.index("--since") + 1]) if "--since" in a else 0
        json.dump(snapshot(since), sys.stdout)
