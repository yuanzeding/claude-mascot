# claude-mascot

A desktop mascot for [Claude Code](https://claude.com/claude-code). A small animated
Claude 大小姐 (fan character) sits on your desktop and shows:

- **what Claude is doing right now**: thinking, reading files, editing, running
  commands, searching the web, delegating to subagents, compacting context, an error,
  asking you. Each has its own pose.
- your **plan usage**: the 5-hour and weekly rate-limit windows, as Claude Code reports
  them, plus the context size of your latest session, with a context bar
- **alerts**, with a macOS notification, when a session finishes a turn, needs your
  input, or a big session has been idle long enough that a handoff is due. Click her to
  dismiss one; Go to session (in the bubble's window) takes you to that Claude session
  in VS Code, in the window that holds it. Watched
  background jobs that end show up as quiet alerts, without a notification

It works when Claude Code runs on another machine, such as a server you ssh into. The
desktop app polls that machine over ssh every few seconds.

> Fan project. Not affiliated with or endorsed by Anthropic. "Claude" is a trademark of Anthropic.

## How it works

```
machine running Claude Code                          your desktop (macOS)
---------------------------                          --------------------
Claude Code hooks ─▶ mascot_hook.py                  desktop/mascot_pet.py
   (prompt, tool start/end/failure,  │ activity,       │  every 3 s:
    compaction, stop, notification)  │ tokens, alerts  │  ssh host python3 mascot_status.py
mod/ (mascot-quota) ─────────────────┤ plan usage      │
                                     ▼                 │
                                   state/ ◀── mascot_status.py (+ watched jobs)
                                                       ▼
                                                     transparent always-on-top window
                                                     (pywebview), animated character
```

- `mascot_hook.py` runs on Claude Code's hook events. It records what each session is
  doing and reads its transcript incrementally for the context size, the total and
  today's tokens (including subagents). It also records alerts.
- `mod/` is a small Claude Code mod (`mascot-quota`). It saves the rate-limit windows
  that Claude Code itself reports (`session.measure`) to `state/quota.json`. It reads no
  credentials. Off a subscription there are no windows, and the bubble shows today's
  tokens instead.
- `mascot_status.py` prints a JSON snapshot for the desktop app and keeps a watch list
  of detached jobs.
- Nothing is sent anywhere except over your own ssh connection. `state/` stays on the
  Claude Code machine and is git-ignored.

## Setup

### 1. On the machine where Claude Code runs

```bash
git clone https://github.com/yuanzeding/claude-mascot.git ~/.claude/mascot
python3 ~/.claude/mascot/install_hooks.py
```

The installer adds async hooks to `~/.claude/settings.json`: UserPromptSubmit,
PreToolUse, PostToolUse, PostToolUseFailure, PreCompact, Stop, Notification and
SessionEnd. It also adds the quota mod's folder to `CLAUDE_CODE_PLUGIN_DIRS` in the
settings' `env` block (`--no-mod` leaves that out).

It backs up the settings first and keeps your other settings. It can be re-run safely,
and `--uninstall` removes everything it added. Running sessions pick up the hooks after
`/hooks` or a restart; the mod loads in new sessions.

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
`--remote-script` are remembered the same way. `--diagnose` checks pywebview, the
pictures, ssh and whether plan usage is reported.

Requirements: Python 3.8+ and `pywebview`. Developed on macOS, where pywebview uses
Safari's WebKit and `osascript` sends the notifications. Other systems may work but are
untested.

### 3. Sessions on your desktop too (optional)

If you also run Claude Code on the desktop itself (say, VS Code with local folders),
install the hooks there as well, with the Python you run the mascot with:

```bash
python3 ~/claude-mascot/install_hooks.py
```

The mascot then follows both: sessions on the server and on this computer, merged in
the bubble, the alerts and the session list (which shows where each one runs). If the
server cannot be reached, this computer's sessions keep working. *Also this computer's
sessions* in Settings turns it off; `--diagnose` says whether the hooks are installed
here. Running sessions pick up the new hooks after `/hooks` or a restart.

To update, run `git pull` in both clones. On the Claude Code machine, re-run
`install_hooks.py` when the release notes say the hooks changed.

## Using it

- **Drag** to move her. The position is remembered.
- **Click her** during an alert to dismiss it. With no alert, she reacts.
- **Click the bubble** to read the alert in full, in its own window, with **Go to
  session** and **Dismiss**. Go to session brings VS Code to the front with the Claude
  session open (through the Claude Code extension's
  `vscode://anthropic.claude-code/open?session=…` link) and clears the alert. Below it,
  the other waiting alerts are listed (sessions first, then finished jobs), each with
  Read, Go and Dismiss. With no alert, the bubble opens the session list, which has an
  **Open** button on each session.
- **The right window.** VS Code hands that link to the window you used last. So the
  hook notes which VS Code window runs each session (the window's workspace-storage id,
  from the `vscode.lock` of the session's extension host). The desktop app looks that id
  up in VS Code's own records on your computer, which hold the window's exact folder or
  `.code-workspace` link, brings that window forward with VS Code's `code` command, and
  then sends the link. If `code` is missing or the window is not known (`--diagnose`
  shows both), the link goes to the last-used window as before; the mascot never
  guesses a folder, so it never opens a new window.
- **Notifications** open the session too when
  [terminal-notifier](https://github.com/julienXX/terminal-notifier) is installed
  (`brew install terminal-notifier`). Without it they still show, but clicking one does
  nothing useful.
- **Right-click** for the menu: sessions, acknowledge all, refresh, **Settings…**, about,
  quit.

**Settings…** changes apply at once and are remembered:

- character and size
- hop on alerts; calm motion (soft breathing only); speech lines
- update interval (default 3 s); mute notifications; hide the bubble when quiet
- which editor opens sessions (VS Code, VS Code Insiders, Cursor); whether to find the
  session's window first (on by default); notifications for watched jobs (off by
  default: a finished job is a silent alert)
- sounds: one per alert (needs you, turn finished, handoff, job done, job failed), each
  with a ▶ preview, and the volume
- handoff reminder: on or off, the context threshold (default 400k tokens) and the
  idle time (default 40 min)

### Sounds

Each kind of alert has its own sound (Settings → Sounds; default Glass for sessions and
handoffs, none for jobs). The app plays it with `afplay`, so any audio file works, and
the notification banners themselves stay silent. The menu lists the macOS sounds and
your own files (marked ★) from two places:

- `desktop/sounds/` in this folder (git-ignored; "the mascot's sounds folder" link in
  Settings opens it), or
- `~/Library/Sounds`.

Formats: .mp3 .wav .aiff .m4a .caf. Reopen Settings after adding files. Use only sounds
you may use; this repository ships none, and files in `desktop/sounds/` are never
committed.

### Characters

| | |
|---|---|
| **chibi** (default) | Q版 Claude大小姐 stickers, animated: breathing, sway, a lean toward the mouse, bobbing while Claude works, hops on alerts, crossfades |
| **chibi_live** (prototype) | the same Q版 Claude大小姐, alive: she blinks, looks at the mouse and turns her head, breathes, and her hair, ribbon and skirt swing with physics (a layered model, `desktop/chibi_live/p2l/`; without WebAssembly a simpler puppet of the same sticker). Shown when idle, asleep or offline, and now and then while thinking. For 19 stickers with in-between frames (`desktop/chibi_live/clips/`) she moves into the pose and back instead of crossfading, and in seven of them (thinking and running) she keeps doing something: she types, swings at the bug, pushes the button, taps her cheek (`web/loops.js`; layered puppets whose head, arms, hands and feet turn at their joints); they cover thinking, reading, writing, running, the web, subagents, errors, questions, waiting for input, finished turns and jobs, and clicks. Needs WebGL (else the plain sticker) |
| **crosspet** | CrossPet's chibi Claude: a pose for every activity, blinking, time-of-day greetings, festival outfits, and short lines in her bubble |
| **clawd** | Clawd, the pixel crab, from [ClawdMoji](https://github.com/afspies/ClawdMoji)'s animated emoji, drawn pixel-sharp. The character belongs to Anthropic, so the pictures are downloaded on first use into `desktop/clawd/` (git-ignored), not part of this repository |
| **live2d** | a rigged model with blinking, gaze following, lip sync and expressions. Downloaded on first use from its [original release](https://github.com/Isha70852/zeroToHeroHandBook/releases/tag/claude-ojousama-v2) into `desktop/live2d/` (git-ignored), not part of this repository |

| Claude is… | chibi | crosspet | clawd |
|---|---|---|---|
| thinking | thinking cloud | thinking | Clawd 9000 |
| reading / searching code | magnifier, book | reading | Clawdlock Holmes |
| editing files | typing, quill | writing | Bug Claught |
| running commands | swatting bugs, big button | running | on the barbie |
| on the web | binoculars | searching | Clawdlock Holmes |
| running subagents | passing a note | delegating | Clawdin Hood |
| compacting context | melting | packing a suitcase | melting |
| hitting an error | facepalm | oops, dizzy | this is fine |
| done / needs you | cheer, flag… / wave, megaphone… | proud / asking | deal with it… / Uncle Clawd |
| due for a handoff | letter | holding a parcel | Definitely Not Clawd |
| idle, context ≥ 80 % or a limit ≥ 90 % | sweat, melt | tired, swamped | fire, melting |

Each state has several pictures, and they change while the state lasts: every ~18 s
during a long activity, every ~40 s when idle, with no repeats among the last few. The
chibi idle set also follows the seasons (snowman in winter, petals in spring, a fan in
summer, leaves in autumn).

Options: `--character chibi|chibi_live|crosspet|clawd|live2d`, `--size N`, `--interval S`, `--no-hops`,
`--calm`, `--no-sound`, `--reset-pos`, `--diagnose`. All are remembered.

### Watched detached jobs

Hooks only see Claude Code itself. To follow a background job (`nohup`, `at`, …),
register its log and completion marker on the Claude Code machine. It shows in the
session list while it runs, and while Claude itself rests she shows her "running" poses.
When it ends, it becomes a quiet alert in the bubble and the
alert window (no sound, no notification; turn on *Notifications for watched jobs* in
Settings for those). Registered from inside a Claude Code session, the job remembers
that session, so its alert has a **Go** button to it:

```bash
python3 ~/.claude/mascot/mascot_status.py watch add <label> <logfile> ALLDONE --pid-file <job.pid>
python3 ~/.claude/mascot/mascot_status.py watch list
```

With `--pid-file`, a job whose process disappears without writing the marker is
reported as failed. `--fail REGEX` marks a failure as soon as the pattern appears in
the log.

## Licenses and credits

- **Code**: MIT (see `LICENSE`). Following Claude's activity and showing the plan
  quota are ideas from [CrossPet](https://github.com/lokicorvus/crosspet) (MIT), written
  anew here.
- **Chibi art** (`desktop/chibi/`): resized from
  [Claude大小姐的日记本 / claude-daxiaojie-assets](https://github.com/opsCar/claude-daxiaojie-assets).
  Character design: ZipZipPipe（胖次狐）; reference sheets:
  [lmy414/ai-chan-sheets](https://github.com/lmy414/ai-chan-sheets).
  **CC BY-NC-SA 4.0**.
- **Live chibi** (`desktop/chibi_live/`): one sticker of the same collection, cut into layers
  with the hidden parts painted in (`build_layers.py`). Same credits, **CC BY-NC-SA 4.0**.
- **Player of her neutral stance** (`desktop/chibi_live/p2l/p2l.js`, `p2l_runtime.wasm`): the web runtime of
  [PSD2Live](https://github.com/tsunehimatoi/psd2live), MIT (`LICENSE.txt` there). `neutral.p2lrt` is made from
  the sticker with that program and keeps the sticker's license.
- **CrossPet Claude** (`desktop/crosspet/`): art and lines from
  [CrossPet](https://github.com/lokicorvus/crosspet) `characters/claude/`, by lokicorvus
  and CrossPet contributors, after the community Claude娘 design. **CC BY-NC-SA 4.0**.
- These art sets are for non-commercial use only, and adaptations must keep the same
  license; see each folder's `ATTRIBUTION.txt` and `LICENSE`. The MIT license does not
  apply to the art.
- **Clawd**: not included. The pictures come from
  [ClawdMoji](https://github.com/afspies/ClawdMoji) by afspies and contributors (code MIT)
  and are downloaded to your computer on first use. The Clawd character and the
  Anthropic spark mark belong to Anthropic, PBC; ClawdMoji and this project are
  unofficial fan projects.
- **Live2D model**: not included. Its own terms (使用條款.md, downloaded with it) allow
  personal, non-commercial use and changes, and forbid redistributing the unmodified
  model files. Its player (`p2l.js`, `p2l_runtime.wasm`) is PSD2Live, MIT.
