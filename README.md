# cmux-orc

**Run a team of Claude Code sessions in [cmux](https://cmux.com). See which one needs you.**

![An Orc and its children as tabs in cmux, with the status sidebar on the right](assets/media/cmux-orc-hero.gif)

```
/plugin marketplace add yashMangal19/cmux-orc
/plugin install cmux-orc@cmux-orc
/cmux-orc:sessions-setup
```

Then restart your running Claude sessions so they load the plugin's hooks.

## What you get

### Orcs: one session runs a team

An *Orc* (orchestrator) is a Claude session that starts, closes and reopens child sessions. Its cmux workspace becomes one coloured, pinned tile in the left panel. Its children are tabs to the right of the Orc's tab. Each child gets a brief and reports back to the Orc only.

![An Orc spawning two children into new tabs](assets/media/feature-orc-tabs.gif)

### Status sidebar: what every session is doing

A right-sidebar panel shows the sessions that need you first and why (a permission prompt, a question, a held message), then exited, working and idle ones. Each row has the time in that state, the stage it last reported (`case 41/88`), its tokens in context and its last commit. Inside an Orc you see its children. Everywhere else you see one row per Orc (`1 needs you: Payments`) and then every independent session. Click a row to go to its tab. cmux's left sidebar gets one summary line per Orc.

![The status sidebar inside an Orc and in the Sessions overview](assets/media/feature-sidebar.gif)

### ⚠ needs you: blocked sessions stand out

When a session stops on a question (`AskUserQuestion`) or a permission prompt, a hook puts ⚠ in front of its tab title, and the sidebar shows the row in red. The mark goes away when the session continues.

![A child stops on a permission prompt; its tab and sidebar row turn red](assets/media/feature-needs-you.gif)

### Jobs: small Markdown files in an inbox

A job is a Markdown file with a header (`id`, `status`, `from`, `to`) and Task / Inputs / Output / Log sections. A hook shows each session its new or changed jobs when it starts and on every prompt. A child works only through its Orc. Work between Orcs and independent sessions goes through one session named `Sessions-Manager`.

![A job created by the Orc appears in the child's next prompt](assets/media/feature-jobs.gif)

## Quick start

1. Install (above) and restart your Claude sessions.
2. In a cmux workspace, make the session an Orc. Its name must end in `-Orc`:

   ```
   /rename Shop-Orc
   ```

   Then ask it to run `orc init Shop-Orc` (or type `! orc init Shop-Orc`). This renames, colours and pins the workspace. Add `--adopt` to register tabs already in the workspace as children.
3. Tell the Orc what you want done, in plain words. With the plugin's `orc` skill it asks before it starts each child, then runs commands like these:

   ```
   orc spawn QA --cwd ~/shop --brief "Run the checkout smoke cases"
   orc list                     # who is working, idle, waiting on you or exited
   orc close QA                 # refuses on uncommitted changes or while QA waits on you
   orc resume QA                # reopens the same conversation in a new tab
   ```

   `--brief` takes a file path or text. A child gets the Orc's own `claude` flags. Flags after `--` are added for that child, for example `orc spawn QA -- --model sonnet`; a flag given there replaces the Orc's same flag.
4. Children report progress, which shows in their tab title and in the sidebar:

   ```
   orc stage "case 3/12"
   ```
5. Hand out work as jobs:

   ```
   orc job new --to Shop-QA --title "Smoke cases" --task "Run the 12 checkout cases"
   orc job set J-001 taken
   orc job set J-001 done "12/12 pass"
   orc job list                 # open jobs in every inbox; --all includes done ones
   ```

   A job for an Orc's child goes into that Orc's team inbox (IDs `J-001`, …). Any other job goes into the top-level inbox (IDs `S-001`, …), which `Sessions-Manager` runs.

If you switch the right sidebar to Files, Find or Vault, press ⌘⌥B twice to bring the status panel back.

## Commands

| Command | Does |
|---|---|
| `orc init <Name>-Orc [--colour C] [--adopt] [--inbox DIR] [--prefix P]` | Make the current cmux workspace an Orc: rename, colour, pin. `--inbox` uses an existing team inbox folder; `--prefix` sets its job-ID prefix (default `J`). |
| `orc spawn <Role> [--cwd DIR] [--brief FILE\|TEXT] [-- claude flags]` | Open a tab named `<Project>-<Role>` and start Claude there with the brief. Says so if Claude does not start. |
| `orc stage <text>` | Record what this session is doing now (≤ 80 chars) and show it in the tab title. Works in an Orc tab or a child tab. |
| `orc close <Role> [--force]` | Save the child's session id, then close its tab. `--force` skips the safety checks; it is meant for you, not the Orc. |
| `orc resume <Role> [-- claude flags]` | Reopen a closed child with its conversation, name and flags. |
| `orc rename [<Role>]` | Give an idle child (or the Orc) its session name back at once. The watcher also does this by itself. |
| `orc list [--all] [--json]` | Orcs and open children with live status and stage, the ones that need you first. `--all` adds closed children and Orcs with no open tab. |
| `orc pane` | Show the status panel in cmux's right sidebar, and restart its watcher if it stopped. |
| `orc watch [--detach\|--stop]` | The panel's background watcher. It starts by itself while Orcs are open. |
| `orc setup [--quiet]` | Link `orc` into `~/.local/bin`, write the sidebar into `~/.config/cmux/sidebars/`, then show the panel. |
| `orc job new --to <Session> --title <text> [--task TEXT] [--from NAME]` | Write a job file into the right inbox. |
| `orc job set <ID> <open\|taken\|blocked\|done> [note]` | Set a job's status and append a Log line. |
| `orc job list [--all]` | Open jobs in every inbox. |

## How it works

```
 cmux workspace "Shop-Orc"  (pinned, coloured)
 ┌──────────┬───────────────────┬──────────────────┐   ┌─ right sidebar ─────┐
 │ Shop-Orc │ QA · case 3/12    │ ⚠ Docs · drafting │   │ ● QA     case 3/12  │
 └──────────┴───────────────────┴──────────────────┘   │ ● Docs   ⚠ needs you│
        │  orc spawn / close / resume                   └─────────────────────┘
        ▼                                                  reads tab titles
 ~/.agentic/sessions/registry.json   orcs/Shop-Orc/inbox/*.md   inbox/*.md
```

| Piece | Where | What it does |
|---|---|---|
| `orc` CLI | `bin/orc` | Drives cmux through its CLI (`new-surface`, `rename-tab`, `workspace-action`, …) and keeps the registry. |
| Hook | `hooks/orc-hook.py` | Inbox notices on SessionStart and UserPromptSubmit. ⚠ on `AskUserQuestion` and on permission or elicitation notifications; cleared on PostToolUse, UserPromptSubmit and Stop. Starts the watcher, and reminds a session whose stage is over an hour old. |
| Watcher | `bin/orc watch` | Reads Claude Code's session files every 2 seconds and writes every session's status into the sidebar file. |
| Sidebar | `cmux/sidebars/orc-status.js` | A cmux Custom Sidebar. It cannot read files, so the watcher writes the live data into the installed copy and cmux reloads it. |
| Skills | `skills/orc`, `skills/sessions-manager`, `skills/sessions-setup` | The rules for each role, and the first-time setup command. |

Children talk to their Orc with Claude Code's `SendMessage`. The spawn prompt tells each child its name, its Orc, and to report its stage.

## Requirements

- macOS with [cmux](https://cmux.com) 0.64 or later, with Custom Sidebars on (the default)
- Claude Code with plugin support
- `python3` (standard library only)
- `git`, if you want `orc close` to check for uncommitted changes

## FAQ

**What does a child session cost?**
Each child is a full Claude Code session with its own context, so it uses tokens like any session you start yourself. That is why the `orc` skill tells the Orc to ask you before every `orc spawn`. Close children when their work is checked; `orc resume` brings one back if you need it again.

**Does it need cmux?**
Yes. Tabs, workspace colours, pinning, the ⚠ mark and the sidebar all go through cmux. `orc init`, `spawn`, `stage`, `close`, `resume`, `rename` and `pane` stop with `not running inside a cmux terminal` outside it. `orc setup` makes its links anywhere, but shows the panel only inside cmux. The job commands only read and write files, and `orc list` works outside cmux too.

**What is the difference between idle and needs you?**
Idle (green) means the session finished its turn. Nothing is wrong, and it starts again when you or another session writes to it. Needs you (red) means it stopped at a question, a permission prompt or another dialog, or that a message to it is held for your approval. Nothing happens until you act, and the row says which it is.

**Does it work on Linux or Windows?**
No. cmux is a macOS app, and cmux-orc needs it. The CLI also uses `fcntl` file locks, which Windows does not have.

**Can I use it without Orcs?**
Yes. With the plugin installed, every session in cmux gets the ⚠ mark, and the sidebar's Sessions overview lists independent sessions with their status. You can name one session `Sessions-Manager` and pass jobs between independent sessions. `orc stage` works only in an Orc tab or a child tab.

**Where does state live?**
In `~/.agentic/sessions` (set `CLAUDE_ORC_HOME` to move it): `registry.json` for Orcs and children, `inbox/` for top-level jobs, `orcs/<Name>/inbox/` for each team, `state/` for the hook's per-session notes. cmux-orc also reads cmux's `~/.cmuxterm/claude-hook-sessions.json` and Claude Code's `~/.claude/sessions` (or `sessions` in `CLAUDE_CONFIG_DIR`) to see which session runs in which tab and what it is doing; it never writes them.

**Can two Claude accounts on one Mac use it?**
Yes. Install the plugin once for each Claude config folder (`CLAUDE_CONFIG_DIR`). Children start with their Orc's config folder, so they use the same account, and each session runs its own plugin's `orc`. The status comes from that folder too. To keep the two sets of Orcs apart, give the second folder its own state and panel in its `settings.json`: `"env": {"CLAUDE_ORC_HOME": "…", "CLAUDE_ORC_SIDEBAR": "~/.config/cmux/sidebars/orc-status-work.js"}`. cmux's right sidebar shows one of the two panels at a time.

**Can I get a closed child back?**
Yes. `orc close` saves the child's Claude session id before it closes the tab, and `orc resume <Role>` opens a new tab with `claude --resume <id>`. `orc close` refuses while the child's folder has uncommitted git changes or while the child waits on you. Untracked files that are exact copies of committed ones do not count. It also closes a tab whose Claude has already exited.

**Can a child use different Claude flags from the Orc?**
Yes. `orc spawn Review -- --model opus` starts that child with the Orc's own flags, for example `--permission-mode`, and `--model opus`. A flag given after `--` replaces the Orc's same flag. Flags that belong to the Orc's own session are left out: `--name`, `--resume`, `--continue`, `--session-id`, `--worktree`, `--from-pr`, `--teleport`, `--cloud` and `--remote-control`.

**Why is my stage in the tab title?**
So you can read it on the tab itself. The panel takes the stage from orc's registry, so renaming a tab by hand does not lose it.

**Does anything leave my machine?**
No. `orc` and the hook make no network calls. They run local `cmux` and `git` commands and read and write files under `~/.agentic/sessions`. (Children are Claude sessions, so they talk to Claude as usual.)

**The status panel disappeared.**
cmux has no button yet that leads from Files, Find or Vault back to a custom sidebar ([cmux issue 14025](https://github.com/manaflow-ai/cmux/issues/14025)). Hide the right sidebar and show it again (⌘⌥B twice, or the ✕ and then ⌘⌥B): it opens on the panel. `orc pane` does the same.

**How does the panel stay current?**
cmux's own session status misses some sessions and can stay on "running" after a turn ends. So `orc watch`, one small background process, reads Claude Code's session files every 2 seconds and writes the result into the sidebar file, which cmux reloads. It starts by itself with the first Orc, stops about a minute after the last one, and installs no LaunchAgent. If it ever stops early, the panel turns grey and says so. The stage is what a session last said about itself; past an hour the panel shows how old it is, and the session gets a reminder.

**Why did orc type `/rename` into a tab?**
Claude can rename a session after its first prompt when you branch it or continue it on another account, and messages sent to the old name then miss it. The watcher types `/rename` into that tab once it is idle, its input line is empty and it is not the tab in front. A name you chose yourself stays. `orc rename <Role>` does the same at once.

**How do I uninstall?**
In Claude Code, `/plugin uninstall cmux-orc@cmux-orc`. Run `orc watch --stop`, then remove the files that setup made, and the state if you no longer want it:

```
rm ~/.local/bin/orc ~/.config/cmux/sidebars/orc-status.js
rm -rf ~/.agentic/sessions      # registry, inboxes and jobs
```

Workspace colours and pins are cmux settings; change them in cmux.

## Known limits

- A question that a session asks in plain text, without a dialog, counts as idle: its turn is over.
- Spawning into a folder Claude Code has not trusted yet stops the child at the trust prompt until someone answers it.
- Hooks load when a session starts, so restart running sessions after you install.
- Job IDs are unique inside one inbox, not across all of them. `orc job set` uses the caller's own inbox first and refuses an ID that is still ambiguous. Give each Orc its own prefix (`orc init Shop-Orc --prefix SH`) to avoid the clash.
- One level only. Children are tabs in the Orc's workspace; there is no nesting of Orcs inside Orcs.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
