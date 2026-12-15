---
name: orc
description: Rules and commands for an Orc (a Claude Code session that runs child sessions as cmux tabs) and for its children. Use when this session's name ends in -Orc, when the session was started as a child of an Orc, or when the user asks to start, close, resume or check on child sessions.
---

# Orc

An Orc is one cmux workspace: the Orc's tab first, its children as tabs to the right. The `orc` CLI does every step; state lives in `~/.agentic/sessions/registry.json` (override with `CLAUDE_ORC_HOME`).

## Commands

| Who | Command | Does |
|---|---|---|
| Orc | `orc init <Name>-Orc [--adopt]` | Makes this workspace an Orc: renames, colours, pins it. `--adopt` registers tabs already in it as children. |
| Orc | `orc spawn <Role> --cwd <dir> --brief <file or text> [-- <claude flags>]` | Opens a tab named `<Project>-<Role>`, starts Claude there with the brief. Children inherit the Orc's claude flags; flags after `--` are added, and replace the Orc's same flag. Exits 1 and prints the tab's screen if Claude did not start. |
| Orc | `orc close <Role>` | Saves the session id, then closes the tab. Refuses on uncommitted changes in the child's cwd or when the child is waiting on the user. Works on a tab whose Claude has exited. |
| Orc | `orc resume <Role>` | Reopens a closed child with its conversation, name and flags. |
| Orc | `orc rename <Role>` | Gives an idle child its session name back. The panel's watcher also does this by itself, so use it only when a message must reach the child by name now. |
| Both | `orc stage "<text>"` | Records what this session is doing now and shows it in the tab title (≤ 80 chars). |
| Both | `orc list [--all]` | Live status and stage of Orcs and open children. ⚠ rows need somebody: `needs you` and `not started` (a prompt is open in the tab; tell the user), `exited` (Claude stopped; `orc close`, then `orc resume`). |
| Both | `orc job new --to <Session> --title <text> [--task <text>]` | Writes a job file. To an Orc's child it goes to that Orc's team inbox; anything else goes to the top-level inbox. Then SendMessage the target that the job is waiting. |
| Both | `orc job set <ID> <taken\|blocked\|done> [note]` | Sets the job's status and appends a Log line. |
| Both | `orc job list [--all]` | Open jobs in every inbox. |

A hook shows each session its new jobs when it starts and on every prompt, and puts "⚠" on a tab while its session waits on a question or a permission prompt.

## Orc rules

- Ask the user before every `orc spawn`. Each child is a full Claude session and costs tokens.
- Close a child yourself once you have checked its output against what you asked for. Never pass `--force`; that flag is the user's.
- Spawn into folders the user already trusts in Claude Code. A new folder stops the child at the trust prompt until someone answers it.
- Assign team work with `orc job new --to <child>` plus a SendMessage doorbell. Close the job (`orc job set <ID> done`) only after checking its Output.
- Work for a session outside your team goes to `Sessions-Manager` (SendMessage: what + why), never straight to that session.

## Child rules

- Talk only to your Orc (SendMessage to its name). Never ask another session for work directly.
- On a job: `orc job set <ID> taken`, work, put the result in its `## Output`, then `orc job set <ID> done` (or `blocked <reason>`). Message your Orc at each change.
- Run `orc stage "<text>"` at each milestone: started, every meaningful step ("case 41/88"), blocked (with the reason), done. The user reads it in the panel, and a stage over an hour old is shown as old.
- When finished, tell your Orc what you delivered and where, then stop. Your Orc closes the tab.
