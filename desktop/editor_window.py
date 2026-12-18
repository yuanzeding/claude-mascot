"""Bring forward the editor window that holds a Claude Code session (GUI-free, testable).

The Claude Code extension opens a session from <scheme>://anthropic.claude-code/open?session=<id>,
but the editor hands such a link to the window used last, which is the wrong one when several
windows are open. So, before the link, we ask the editor's own command-line tool to open that
window's folder (or .code-workspace): the editor brings the window that already has it open to
the front instead of opening a new one, but only if the link is exactly the window's own.

The hook on the Claude Code machine records the window's id: the workspaceStorage folder whose
vscode.lock names the session's extension host. The editor keeps the same id here, in
User/workspaceStorage/<id>/workspace.json, with the window's exact folder or workspace link.
Without that id or that file there is no window to bring forward: we do not guess, since a
guessed link that no window has makes the editor open a new window.
"""
import json
import os
import re
import shutil
import sys

IS_MAC = sys.platform == "darwin"
# editor id -> (command-line tool names, macOS app names, settings folder name)
EDITOR_APPS = {
    "vscode": (("code",), ("Visual Studio Code.app",), "Code"),
    "vscode-insiders": (("code-insiders", "code"), ("Visual Studio Code - Insiders.app",), "Code - Insiders"),
    "cursor": (("cursor", "code"), ("Cursor.app",), "Cursor"),
}
WINDOW_ID_RE = re.compile(r"^[0-9a-zA-Z_.-]{6,80}$")


def editor_cli(editor):
    """Path of the editor's command-line tool, or None."""
    names, apps, _ = EDITOR_APPS.get(editor, EDITOR_APPS["vscode"])
    found = shutil.which(names[0])
    if found:
        return found
    if IS_MAC:
        for base in ("/Applications", os.path.expanduser("~/Applications")):
            for app in apps:
                for n in names:
                    p = os.path.join(base, app, "Contents", "Resources", "app", "bin", n)
                    if os.path.exists(p):
                        return p
    return None


def storage_dir(editor):
    _, _, folder = EDITOR_APPS.get(editor, EDITOR_APPS["vscode"])
    if IS_MAC:
        base = os.path.expanduser("~/Library/Application Support")
    elif sys.platform.startswith("win"):
        base = os.environ.get("APPDATA", "")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, folder, "User", "workspaceStorage")


def window_target(editor, window_id, storage=None):
    """(option, link) that brings window `window_id` forward: ("--folder-uri", folder link) or
    ("--file-uri", .code-workspace link); None when this computer does not know that window."""
    if not window_id or not WINDOW_ID_RE.match(str(window_id)):
        return None
    p = os.path.join(storage or storage_dir(editor), str(window_id), "workspace.json")
    try:
        with open(p) as f:
            d = json.load(f)
    except Exception:
        return None
    if d.get("folder"):
        return ("--folder-uri", d["folder"])
    if d.get("workspace"):
        return ("--file-uri", d["workspace"])
    return None
