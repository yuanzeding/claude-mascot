"""Bring forward the editor window that holds a Claude Code session (GUI-free, testable).

The Claude Code extension opens a session from <scheme>://anthropic.claude-code/open?session=<id>,
but the editor hands such a link to the window used last, which is the wrong one when several
windows are open. So, before the link, we ask the editor's own command-line tool to open the
session's folder: an editor window that already has that folder open is brought to the front
instead of opening a new one. The folder's exact link (e.g. vscode-remote://ssh-remote+host/path)
is taken from the editor's own list of folders it has opened (User/workspaceStorage/*/workspace.json),
so it matches the window even when Remote-SSH spells the host differently.
"""
import binascii
import glob
import json
import os
import shutil
import sys
import urllib.parse

IS_MAC = sys.platform == "darwin"
# editor id -> (command-line tool names, macOS app names, settings folder name)
EDITOR_APPS = {
    "vscode": (("code",), ("Visual Studio Code.app",), "Code"),
    "vscode-insiders": (("code-insiders", "code"), ("Visual Studio Code - Insiders.app",), "Code - Insiders"),
    "cursor": (("cursor", "code"), ("Cursor.app",), "Cursor"),
}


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


def known_folders(editor, storage=None):
    """[(folder link, last used)] of the folders the editor has opened, newest first."""
    out = []
    for p in glob.glob(os.path.join(storage or storage_dir(editor), "*", "workspace.json")):
        try:
            with open(p) as f:
                uri = json.load(f).get("folder")
            if uri:
                out.append((uri, os.path.getmtime(os.path.dirname(p))))
        except Exception:
            continue
    return sorted(out, key=lambda x: -x[1])


def remote_host(authority):
    """Host of a remote authority: 'ssh-remote+myhost' -> 'myhost'; also the hex-encoded
    JSON form Remote-SSH uses for some hosts ({"hostName": ...})."""
    kind, _, rest = authority.partition("+")
    if not rest:
        return None
    try:
        return json.loads(binascii.unhexlify(rest).decode()).get("hostName") or rest
    except Exception:
        return rest


def folder_for(root, host, folders):
    """The folder link of the window holding a session started in `root` on `host`: the editor
    folder whose path is `root` or its closest parent. On a remote host, folders on that host
    come first; another remote host only if none matches. None when nothing fits."""
    if not root:
        return None
    root = root.rstrip("/") or "/"
    best = None
    for uri, t in folders:
        u = urllib.parse.urlsplit(uri)
        path = urllib.parse.unquote(u.path).rstrip("/") or "/"
        if not (root == path or root.startswith(path.rstrip("/") + "/")):
            continue
        if u.scheme == "vscode-remote":
            if not host or host in ("local", "localhost"):
                continue
            same_host = remote_host(urllib.parse.unquote(u.netloc)) == host
        elif u.scheme == "file":
            if host and host not in ("local", "localhost"):
                continue
            same_host = True
        else:
            continue
        key = (same_host, len(path), t)    # same host, then the closest folder, then the newest
        if best is None or key > best[0]:
            best = (key, uri)
    return best[1] if best else None
