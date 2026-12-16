# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- Children now start through cmux's `claude` wrapper, so cmux tracks them. Before, the sidebar showed them as "no session" and left them out of the counts, and `orc list` showed `?`.
- `orc list` reads the live status from Claude Code's own session files: working, idle, needs you (with the reason), not started, exited. It no longer guesses from a message that ends in `?`.
- `orc spawn … -- <flags>` adds the flags to the Orc's own instead of replacing them all, so a child keeps the Orc's permission mode. Flags with several values (`--disallowedTools A B`) are passed on whole.
- `orc spawn` and `orc resume` check that Claude started. If not, they print what the tab shows and exit 1, and the child no longer stays on "starting".
- `orc spawn` keeps the tab you are looking at in front.
- A click on a child in the panel goes to its tab, the panel marks the tab you are in, and independent sessions are listed. The panel compared two different tab ids before.
- A child runs on its Orc's account: `orc spawn` and `orc resume` pass on `CLAUDE_CONFIG_DIR`. Two accounts on one Mac can each have the plugin without replacing the other's `orc`.
- `orc spawn`, `orc close` and `orc resume` no longer change the tab you are looking at. cmux 0.64 brought a closed tab's neighbour to the front, even when you were on another tab; orc now puts your tab back, unless you clicked or typed meanwhile.
- `orc close` closes the tab on cmux 0.65, which refuses while a program runs in it, and says "closed" only when the tab is gone.
- Status also covers sessions that use another Claude config folder.
- `orc resume` opens the right conversation after a session was copied to another account. The hook finds a renamed session's jobs.
- `orc resume` keeps the child's session name and the flags it was spawned with.
- `orc close` works when the child's Claude has already exited, ignores untracked files that are exact copies of committed ones, and names the files that stop it.

### Added

- The status panel is live: `orc watch`, a background process that starts and stops with your Orcs, reads what every session is really doing and updates the panel within about 3 seconds. It replaces cmux's own session status, which misses sessions and can stay on "running" after a turn ends.
- The panel puts sessions that need you first and says why: the dialog's own heading, a permission prompt, a question, or messages held for your approval. It also shows exited sessions, tokens in context and the last commit. A stage over an hour old says its age, and the session is reminded to update it.
- If the watcher stops, the panel turns grey and says so. The hook starts it again.
- Session names that Claude changed (after a branch or an account switch) are put back by themselves once the tab is idle.
- One summary line per Orc in cmux's left sidebar.
- Hide and show the right sidebar (⌘⌥B twice) to get from Files, Find or Vault back to the panel.
- `orc rename <Role>` gives a child its session name back after Claude changed it. `orc list` says when that is needed.
- `orc list` counts each Orc's children by status and puts the ones that need you first. Closed children and Orcs with no open tab are now behind `--all`; `--json` has a `live` entry for each open session.
- Unit tests: `python3 -m unittest discover tests`.

## [0.1.0] - 2026-10-19

First public release.

### Added

- `orc` CLI: `init`, `spawn`, `stage`, `close`, `resume`, `list`, `pane`, `setup`, and `job new / set / list`.
- `orc spawn` gives a child the Orc's own `claude` flags with their values (`--model opus`, `--permission-mode …`), minus the flags that belong to the Orc's own session. Flags after `--` replace them.
- `orc init --inbox DIR --prefix P` adopts an existing team inbox folder and sets the team's job-ID prefix.
- `orc job set` uses the caller's own team inbox when the same job ID is in several inboxes, and refuses an ID that is still ambiguous. `orc job new` says when a job goes to the top-level inbox because the target is not a child yet.
- `orc list` says how to start when there are no Orcs yet. Outside cmux, or with no `cmux` binary, the cmux commands stop with a short message.
- Orcs: a cmux workspace whose session name ends in `-Orc` runs child sessions as tabs. The workspace is renamed, coloured and pinned.
- `orc close` saves the child's session id and refuses while the child's folder has uncommitted changes or while the child waits on you. `orc resume` reopens it with its conversation.
- `orc-status` cmux Custom Sidebar: the children of the current Orc with status, time in state and stage; elsewhere, one row per Orc and every independent session.
- Hook: shows each session its new or changed jobs on SessionStart and UserPromptSubmit; marks a tab with ⚠ on `AskUserQuestion` and on permission or elicitation notifications, and clears it on PostToolUse, UserPromptSubmit and Stop.
- Jobs: Markdown files in a team inbox per Orc (`J-` IDs) or the top-level inbox run by `Sessions-Manager` (`S-` IDs).
- Skills: `orc`, `sessions-manager`, `sessions-setup`.
- Packaged as the `cmux-orc` Claude Code plugin with its own marketplace.

[Unreleased]: https://github.com/yashMangal19/cmux-orc/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/yashMangal19/cmux-orc/releases/tag/v0.1.0
