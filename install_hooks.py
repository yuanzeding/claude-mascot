#!/usr/bin/env python3
"""Add the mascot hooks to Claude Code's user settings (~/.claude/settings.json),
or remove them. Run it on the machine where Claude Code runs:

    python3 install_hooks.py               # install or update
    python3 install_hooks.py --uninstall   # remove

The hooks run mascot_hook.py from this folder with this Python, in the background
(async), on UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, PreCompact,
Stop, Notification and SessionEnd. The mascot-quota mod (mod/, which saves the plan's
5-hour and weekly usage) is loaded by adding its folder to CLAUDE_CODE_PLUGIN_DIRS in
the settings' env block; --no-mod leaves that out.
Re-running replaces earlier mascot entries; other hooks and settings are kept.
A backup of the settings file is written next to it first.
"""
import argparse
import json
import os
import shlex
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS = ["UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "PreCompact",
          "Stop", "Notification", "SessionEnd"]
TOOL_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure"}
MOD = os.path.join(HERE, "mod")
MARK = "mascot_hook.py"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--settings", default=os.path.expanduser("~/.claude/settings.json"))
    ap.add_argument("--python", default=sys.executable, help="python that runs the hook")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--no-mod", action="store_true", help="do not load the quota mod")
    a = ap.parse_args()

    s = {}
    if os.path.exists(a.settings):
        with open(a.settings) as f:
            s = json.load(f)  # refuses to touch a file that is not valid JSON
        bak = "%s.bak_mascot_%s" % (a.settings, time.strftime("%Y%m%d%H%M%S"))
        shutil.copy2(a.settings, bak)
        print("backup: %s" % bak)

    hooks = s.setdefault("hooks", {})
    removed = 0
    for ev in list(hooks):  # drop earlier mascot hooks (any path, any python)
        kept = []
        for group in hooks[ev]:
            hs = [h for h in group.get("hooks", []) if MARK not in h.get("command", "")]
            removed += len(group.get("hooks", [])) - len(hs)
            if hs:
                kept.append(dict(group, hooks=hs))
        if kept:
            hooks[ev] = kept
        else:
            del hooks[ev]

    if not a.uninstall:
        cmd = "%s %s" % (shlex.quote(a.python), shlex.quote(os.path.join(HERE, "mascot_hook.py")))
        for ev in EVENTS:
            group = {"hooks": [{"type": "command", "command": cmd, "timeout": 30, "async": True}]}
            if ev in TOOL_EVENTS:
                group = dict(matcher="*", **group)
            hooks.setdefault(ev, []).append(group)
    if not hooks:
        del s["hooks"]

    # the quota mod: one folder in CLAUDE_CODE_PLUGIN_DIRS (others there are kept)
    env = s.setdefault("env", {})
    dirs = [d for d in env.get("CLAUDE_CODE_PLUGIN_DIRS", "").split(os.pathsep)
            if d and os.path.normpath(os.path.expanduser(d)) != MOD]
    if not a.uninstall and not a.no_mod:
        dirs.append(MOD)
    if dirs:
        env["CLAUDE_CODE_PLUGIN_DIRS"] = os.pathsep.join(dirs)
    else:
        env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
    if not env:
        del s["env"]

    os.makedirs(os.path.dirname(a.settings), exist_ok=True)
    tmp = a.settings + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, indent=2)
        f.write("\n")
    os.replace(tmp, a.settings)
    if a.uninstall:
        print("removed %d mascot hook(s) from %s" % (removed, a.settings))
    else:
        print("installed mascot hooks for %s in %s%s" % (", ".join(EVENTS), a.settings,
              " (replaced %d old)" % removed if removed else ""))
        print("hook command: %s" % cmd)
        if not a.no_mod:
            print("quota mod: %s (via CLAUDE_CODE_PLUGIN_DIRS)" % MOD)
        print("Running Claude Code sessions pick this up after /hooks or a restart.")


if __name__ == "__main__":
    main()
