#!/usr/bin/env python3
"""Claude Code hook for the desktop mascot (runs where Claude Code runs).

Registered in ~/.claude/settings.json (by install_hooks.py, all async) for UserPromptSubmit,
PreToolUse, PostToolUse, PostToolUseFailure, PreCompact, Stop, Notification and SessionEnd. Reads the hook JSON on stdin, updates
  state/sessions/<session_id>.json   (status, title, token counts)
and appends alerts (turn finished / needs input) to state/events.jsonl.

Token counts are read incrementally from the session transcript and its
subagent transcripts (byte offsets are kept, so a 20 MB transcript is parsed
once). The hook prints nothing and always exits 0, so it can never block or
change Claude's behaviour.
"""
import json
import os
import sys
import time
import fcntl
import glob
import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("CLAUDE_MASCOT_STATE") or os.path.join(ROOT, "state")
SESS = os.path.join(STATE, "sessions")
EVENTS = os.path.join(STATE, "events.jsonl")
LOCK = os.path.join(STATE, ".lock")
MAX_EVENTS = 500
POSTTOOL_MIN_INTERVAL = 15.0  # s; tool events rescan the transcript at most this often
MAX_TEXT = 4000  # characters of Claude's last message kept for the alert (read in full from the bubble)


def _atomic_write(path, obj):
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def _local_day(ts):
    try:
        t = datetime.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")
        t = t.replace(tzinfo=datetime.timezone.utc).astimezone()
        return t.strftime("%Y-%m-%d")
    except Exception:
        return datetime.date.today().isoformat()


def scan_file(path, fst, is_main):
    """Parse new lines of one transcript; update file state dict fst in place."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    off = fst.get("off", 0)
    if size < off:  # file rewritten: start over
        fst.clear()
        off = 0
    if size == off:
        return
    recent = fst.get("ids", [])
    with open(path, "rb") as f:
        f.seek(off)
        data = f.read(size - off)
    end = data.rfind(b"\n")
    if end < 0:
        return
    fst["off"] = off + end + 1
    for raw in data[: end + 1].splitlines():
        if not raw.strip():
            continue
        try:
            d = json.loads(raw)
        except Exception:
            continue
        typ = d.get("type")
        if typ == "ai-title" and is_main:
            fst["title"] = d.get("aiTitle") or fst.get("title")
            continue
        if typ != "assistant":
            continue
        m = d.get("message") or {}
        if is_main:
            for blk in m.get("content") or []:
                if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text", "").strip():
                    fst["last_text"] = blk["text"].strip()[:MAX_TEXT]
        u = m.get("usage")
        mid = m.get("id") or d.get("requestId")
        if not u or mid in recent:
            continue
        recent.append(mid)
        if len(recent) > 64:
            del recent[:-64]
        inp = (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0) \
            + (u.get("cache_read_input_tokens") or 0)
        out = u.get("output_tokens") or 0
        fst["in"] = fst.get("in", 0) + inp
        fst["out"] = fst.get("out", 0) + out
        fst["n"] = fst.get("n", 0) + 1
        day = _local_day(d.get("timestamp", ""))
        days = fst.setdefault("days", {})
        days[day] = days.get(day, 0) + inp + out
        if is_main:
            fst["ctx"] = inp + out
            fst["model"] = m.get("model") or fst.get("model")
    fst["ids"] = recent


def update_tokens(st, transcript):
    files = st.setdefault("files", {})
    if transcript and os.path.exists(transcript):
        scan_file(transcript, files.setdefault(transcript, {}), True)
        subdir = transcript[:-6] if transcript.endswith(".jsonl") else transcript
        for p in glob.glob(os.path.join(subdir, "subagents", "*.jsonl")):
            scan_file(p, files.setdefault(p, {}), False)
    tot_in = tot_out = sub = 0
    days = {}
    for p, fs in files.items():
        tot_in += fs.get("in", 0)
        tot_out += fs.get("out", 0)
        if p != transcript:
            sub += fs.get("in", 0) + fs.get("out", 0)
        for k, v in fs.get("days", {}).items():
            days[k] = days.get(k, 0) + v
    main = files.get(transcript, {})
    st["tokens"] = {
        "context": main.get("ctx", 0),
        "input": tot_in,
        "output": tot_out,
        "total": tot_in + tot_out,
        "subagents": sub,
        "requests": sum(fs.get("n", 0) for fs in files.values()),
        "days": days,
    }
    st["model"] = main.get("model")
    if main.get("title"):
        st["title"] = main["title"]
    st["last_text"] = main.get("last_text", "")


def add_event(ev):
    with open(EVENTS, "a") as f:
        f.write(json.dumps(ev) + "\n")
    try:
        with open(EVENTS) as f:
            lines = f.readlines()
        if len(lines) > MAX_EVENTS * 2:
            with open(EVENTS + ".tmp", "w") as f:
                f.writelines(lines[-MAX_EVENTS:])
            os.replace(EVENTS + ".tmp", EVENTS)
    except Exception:
        pass


# What Claude is doing, from the tool it is about to run (CrossPet-style activity).
TOOL_KIND = {
    "Read": "reading", "Grep": "reading", "Glob": "reading", "LS": "reading", "NotebookRead": "reading",
    "Skill": "reading", "ToolSearch": "thinking", "TodoWrite": "thinking",
    "Edit": "writing", "Write": "writing", "MultiEdit": "writing", "NotebookEdit": "writing",
    "Bash": "running", "BashOutput": "running", "KillShell": "running", "KillBash": "running",
    "Monitor": "running", "TaskStop": "running",
    "WebSearch": "web", "WebFetch": "web",
    "Task": "delegating", "Agent": "delegating", "SendMessage": "delegating", "Workflow": "delegating",
    "AskUserQuestion": "asking", "ExitPlanMode": "asking",
}
TOOL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PreCompact")


def tool_kind(name):
    if name in TOOL_KIND:
        return TOOL_KIND[name]
    low = (name or "").lower()
    if any(w in low for w in ("fetch", "search", "browser", "web")):
        return "web"
    return "working"


def activity_of(ev, hin):
    """The activity an event starts, or None to leave it (or clear it on Stop)."""
    if ev == "PreToolUse":
        return "delegating" if hin.get("agent_id") else tool_kind(hin.get("tool_name", ""))
    return {"PostToolUse": "thinking", "PostToolUseFailure": "error", "PreCompact": "compacting",
            "UserPromptSubmit": "thinking", "Notification": "asking"}.get(ev)


# editor servers / apps that keep one workspaceStorage/<id>/vscode.lock per window, naming its extension host
WINDOW_LOCKS = ["~/.vscode-server/data/User/workspaceStorage", "~/.vscode-server-insiders/data/User/workspaceStorage",
                "~/.cursor-server/data/User/workspaceStorage",
                "~/Library/Application Support/Code/User/workspaceStorage", "~/.config/Code/User/workspaceStorage"]


def parent_pid(pid):
    """Parent of a process: /proc on Linux, ps elsewhere (macOS)."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except OSError:
        pass
    import subprocess
    out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    return int(out.stdout.strip())


def editor_window():
    """Id of the editor window running this session: the workspaceStorage folder whose
    vscode.lock names one of our ancestor processes (the window's extension host). The
    desktop app reads the window's exact folder link from its own workspaceStorage/<id>."""
    locks = {}
    for base in WINDOW_LOCKS:
        for lk in glob.glob(os.path.join(os.path.expanduser(base), "*", "vscode.lock")):
            try:
                with open(lk) as f:
                    locks[int(json.load(f)["pid"])] = os.path.basename(os.path.dirname(lk))
            except Exception:
                continue
    if not locks:
        return None
    pid = os.getppid()
    for _ in range(10):
        if pid in locks:
            return locks[pid]
        try:
            pid = parent_pid(pid)
        except Exception:
            return None
        if pid <= 1:
            return None
    return None


def main():
    try:
        hin = json.load(sys.stdin)
    except Exception:
        return
    sid = hin.get("session_id") or "unknown"
    ev = hin.get("hook_event_name", "")
    os.makedirs(SESS, exist_ok=True)
    spath = os.path.join(SESS, sid + ".json")
    now = time.time()
    with open(LOCK, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = _load(spath, {})
        st["session_id"] = sid
        st["cwd"] = hin.get("cwd") or st.get("cwd")
        # the folder the session started in = the editor window's folder, used to bring that window forward
        if st.get("cwd"):
            st.setdefault("root", st["cwd"])
        if os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
            st["entry"] = os.environ["CLAUDE_CODE_ENTRYPOINT"]
        if ev == "UserPromptSubmit" or "window" not in st:   # a resumed session may sit in another window
            st["window"] = editor_window()
        st.setdefault("started", now)
        st.pop("agent_type", None)
        transcript = hin.get("transcript_path") or st.get("transcript")
        st["transcript"] = transcript

        act = activity_of(ev, hin)
        if act:
            st["activity"] = {"kind": act, "tool": hin.get("tool_name"), "t": now}
        elif ev in ("Stop", "SessionEnd"):
            st.pop("activity", None)

        # token counts: every non-tool event; tool events at most every POSTTOOL_MIN_INTERVAL s
        if ev not in TOOL_EVENTS or now - st.get("scanned", 0) >= POSTTOOL_MIN_INTERVAL:
            update_tokens(st, transcript)
            st["scanned"] = now
        st["updated"] = now

        label = st.get("title") or os.path.basename(st.get("cwd") or "") or sid[:8]
        if ev == "UserPromptSubmit" or ev in TOOL_EVENTS:
            st["status"] = "working"
        elif ev == "Stop":
            st["status"] = "finished"
            add_event({"id": time.time_ns(), "t": now, "kind": "finished", "session": sid,
                       "title": label, "cwd": st.get("cwd"),
                       "text": st.get("last_text", "")[:MAX_TEXT],
                       "context": st.get("tokens", {}).get("context", 0)})
        elif ev == "Notification":
            st["status"] = "needs_input"
            add_event({"id": time.time_ns(), "t": now, "kind": "needs_input", "session": sid,
                       "title": label, "cwd": st.get("cwd"),
                       "text": (hin.get("message") or "Claude is waiting for you")[:MAX_TEXT]})
        elif ev == "SessionEnd":
            st["status"] = "ended"
        _atomic_write(spath, st)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never disturb Claude; leave a trace for debugging
        try:
            with open(os.path.join(STATE, "hook_errors.log"), "a") as f:
                f.write("%s %r\n" % (time.strftime("%F %T"), e))
        except Exception:
            pass
    sys.exit(0)
