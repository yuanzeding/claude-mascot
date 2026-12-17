# claude-mascot

A desktop mascot for [Claude Code](https://claude.com/claude-code). A small animated
Claude 大小姐 (fan character) sits on your desktop and shows:

- the context size of your latest session and the tokens used today, with a context bar
- an alert, with a macOS notification, when a session finishes a turn, needs your
  input, or a detached job you registered finishes or dies

It works when Claude Code runs on another machine, such as a server you ssh into. The
desktop app polls that machine over ssh.

> Fan project. Not affiliated with or endorsed by Anthropic. "Claude" is a trademark of Anthropic.

## How it works

```
machine running Claude Code                       your desktop (macOS)
---------------------------                       --------------------
Claude Code hooks ─▶ mascot_hook.py               desktop/mascot_pet.py
                       │ token counts, alerts       │  every 10 s:
                       ▼                            │  ssh host python3 mascot_status.py
                     state/  ◀── mascot_status.py ◀─┘
                                 (+ watched jobs)   ▼
                                                  transparent always-on-top window
                                                  (pywebview), animated character
```

- `mascot_hook.py` reads each session's transcript incrementally and records the
  context size, the total and today's tokens (including subagents), and alerts.
- `mascot_status.py` prints a JSON snapshot for the desktop app. It also keeps a
  watch list of detached jobs (see below).
- Nothing is sent anywhere except over your own ssh connection. `state/` stays on the
  Claude Code machine and is git-ignored.

## Setup

### 1. On the machine where Claude Code runs

```bash
git clone https://github.com/yuanzeding/claude-mascot.git ~/.claude/mascot
python3 ~/.claude/mascot/install_hooks.py
```

The installer adds async hooks (UserPromptSubmit, PostToolUse, Stop, Notification,
SessionEnd) to `~/.claude/settings.json`. It backs up the file first, keeps your other
settings, and can be re-run safely. `--uninstall` removes the hooks. Running sessions
pick up the hooks after `/hooks` or a restart.

The default location `~/.claude/mascot` is what the desktop app expects. If you clone
somewhere else, pass `--remote-script` to the desktop app.

### 2. On your desktop

```bash
git clone https://github.com/yuanzeding/claude-mascot.git ~/claude-mascot
python3 -m pip install pywebview
python3 ~/claude-mascot/desktop/mascot_pet.py --demo           # try the look, no ssh
python3 ~/claude-mascot/desktop/mascot_pet.py --host myserver  # first real run
```

`--host` is an ssh alias that works without a password prompt (key-based; check with
`ssh myserver true`). It is remembered in `~/.claude_mascot.json`, so later runs only
need `python3 ~/claude-mascot/desktop/mascot_pet.py`. `--remote-python` and
`--remote-script` are remembered the same way.

Requirements: Python 3.8+ and `pywebview`. Developed on macOS, where pywebview uses
Safari's WebKit and `osascript` sends the notifications. Other systems may work but are
untested.

To update, run `git pull` in both clones.

## Using it

- **Drag** to move her. The position is remembered.
- **Click** her to dismiss the alert shown. With no alert, she reacts.
- **Click the bubble** to open the session list.
- **Right-click** for the menu: sessions, acknowledge all, refresh, mute notifications,
  *Hop on alerts*, *Calm motion* (soft breathing only), hide the bubble when quiet,
  switch character, about, quit.

| State | Chibi stickers (rotating) |
|---|---|
| idle | tea, reading, diary, headphones… (sleepy late at night) |
| Claude working | typing, quill writing, thinking, magnifier, coffee |
| turn finished | cheer, victory flag, thumbs up, medal… |
| needs your input | waving, pointing at you, megaphone, clock… |
| job done / failed | clap, gift, sparkle thanks / panic, collapse, cry, facepalm |
| context ≥ 80 % | sweat, melting, flopped over |
| host unreachable | asleep at the desk |

Options: `--size 130` (smaller chibi, default 160), `--no-hops`, `--calm`, `--no-sound`,
`--character live2d`, `--interval 10`, `--reset-pos`, `--diagnose` (checks pywebview,
files and ssh).

### Characters

- **chibi** (default): Q版 stickers, animated in the browser with breathing, sway, a
  lean toward the mouse, bobbing while Claude works, hops on alerts and crossfades.
- **live2d**: a rigged model with blinking, gaze following, lip sync and expressions.
  It is downloaded on first use from its
  [original release](https://github.com/Isha70852/zeroToHeroHandBook/releases/tag/claude-ojousama-v2)
  into `desktop/live2d/` (git-ignored). It is not part of this repository.

### Alerts for detached jobs

Hooks only see Claude Code itself. To get an alert when a background job (`nohup`, `at`,
…) finishes, register its log and completion marker on the Claude Code machine:

```bash
python3 ~/.claude/mascot/mascot_status.py watch add <label> <logfile> ALLDONE --pid-file <job.pid>
python3 ~/.claude/mascot/mascot_status.py watch list
```

With `--pid-file`, a job whose process disappears without writing the marker is
reported as failed. `--fail REGEX` marks a failure as soon as the pattern appears in
the log.

## Licenses and credits

- **Code**: MIT (see `LICENSE`).
- **Chibi art** (`desktop/chibi/`): resized from
  [Claude大小姐的日记本 / claude-daxiaojie-assets](https://github.com/opsCar/claude-daxiaojie-assets).
  Character design: ZipZipPipe（胖次狐）; reference sheets:
  [lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets).
  **CC BY-NC-SA 4.0**, non-commercial use only; adaptations keep the same license.
  See `desktop/chibi/ATTRIBUTION.txt` and `desktop/chibi/LICENSE`. The MIT license
  does not apply to the art.
- **Live2D model**: not included. Its own terms (使用條款.md, downloaded with it) allow
  personal, non-commercial use and changes, and forbid redistributing the unmodified
  model files. Its player (`p2l.js`, `p2l_runtime.wasm`) is PSD2Live, MIT.
