#!/usr/bin/env python3
"""cmux-orc hook: inbox notices and the ⚠ "needs you" tab marker.

  SessionStart, UserPromptSubmit  show this session its new or changed jobs
  PreToolUse(AskUserQuestion), Notification(permission/elicitation)
                                  mark the cmux tab "⚠ …" (the session is blocked on the user)
  PostToolUse, UserPromptSubmit, Stop
                                  clear the mark
  SessionStart, UserPromptSubmit, Stop in an Orc's or a child's tab
                                  start the panel's watcher if it is not running
  UserPromptSubmit                remind an Orc or child whose stage is over an hour old

The session's name is the one its tab has in the registry, else its last /rename (`custom-title` in the transcript).
Inboxes and Orcs come from $CLAUDE_ORC_HOME/registry.json (see bin/orc).
"""
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path(os.environ.get("CLAUDE_ORC_HOME", "~/.agentic/sessions")).expanduser()
STATE_DIR = HOME / "state"
CMUX = os.environ.get("CMUX_BUNDLED_CLI_PATH") or "cmux"
TITLE = re.compile(r'"customTitle":"([^"]*)"')
BLOCKING_NOTIFICATIONS = ("permission_prompt", "elicitation_dialog")


def session_name(state, transcript):
    # Scan only the bytes added since the last run, so long transcripts stay cheap.
    try:
        size = transcript.stat().st_size
        with transcript.open("rb") as f:
            start = state.get("offset", 0) if state.get("offset", 0) <= size else 0
            f.seek(start)
            found = TITLE.findall(f.read().decode("utf-8", "ignore"))
        if found:
            state["name"] = found[-1]
        state["offset"] = size
    except OSError:
        pass
    if not state.get("name"):
        state["name"] = launch_name()
    return state.get("name", "")


def launch_name():
    """`claude -n <name>` is written to the transcript only after SessionStart; cmux passes argv in env."""
    import base64
    raw = os.environ.get("CMUX_AGENT_LAUNCH_ARGV_B64")
    if not raw:
        return ""
    argv = base64.b64decode(raw).decode("utf-8", "ignore").split("\0")
    for i, arg in enumerate(argv[:-1]):
        if arg in ("-n", "--name"):
            return argv[i + 1]
    return ""


def registry():
    try:
        return json.loads((HOME / "registry.json").read_text())
    except (OSError, ValueError):
        return {"orcs": {}}


def inbox_dirs(reg):
    yield HOME / "inbox", "Sessions-Manager"
    for name, orc in reg["orcs"].items():
        yield Path(orc.get("inbox") or HOME / "orcs" / name / "inbox").expanduser(), name


def inbox_notice(name, state, reg):
    shown = state.setdefault("shown", {})
    lines, owners = [], set()
    for d, owner in inbox_dirs(reg):
        if not d.is_dir():
            continue
        for job in sorted(d.glob(f"{name}--*.md")):
            m = re.search(r"^status:\s*(\S+)", job.read_text(errors="ignore"), re.M)
            status = m.group(1) if m else "open"
            if status == "done" or shown.get(str(job)) == status:
                continue
            shown[str(job)] = status
            lines.append(f"- {job} (status: {status})")
            owners.add(owner)
    if not lines:
        return None
    return (f"[orc inbox] You are {name}. Jobs for you:\n" + "\n".join(lines)
            + f"\nRead each job, run `orc job set <id> taken`, and message {' / '.join(sorted(owners))}"
            " at every status change (taken, blocked, done).")


def stage_label(reg, surface):
    for orc_name, orc in reg["orcs"].items():
        if orc.get("surface") == surface:
            return f"{orc_name} · {orc['stage']}" if orc.get("stage") else None
        for c in orc["children"].values():
            if c.get("surface") == surface and c.get("status") == "open":
                return f"{c['role']} · {c['stage']}" if c.get("stage") else None
    return None


def cmux(*args):
    subprocess.run([CMUX, *args], capture_output=True, env={**os.environ, "CMUX_QUIET": "1"}, timeout=5)


def set_mark(state, on, name, reg):
    surface, ws = os.environ.get("CMUX_SURFACE_ID"), os.environ.get("CMUX_WORKSPACE_ID")
    if not surface or not ws or state.get("marked", False) == on:
        return
    state["marked"] = on
    label = stage_label(reg, surface)
    if on:
        cmux("rename-tab", "--workspace", ws, "--surface", surface, "⚠ " + (label or name or "needs you"))
    elif label:
        cmux("rename-tab", "--workspace", ws, "--surface", surface, label)
    else:
        cmux("tab-action", "--workspace", ws, "--surface", surface, "--action", "clear-name")


def orc(*args):
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if root:
        subprocess.run([sys.executable, str(Path(root) / "bin" / "orc"), *args], capture_output=True, timeout=5)


def use_own_orc():
    """Two accounts on one Mac each have this plugin, but ~/.local/bin/orc can lead to only one of them. Put this
    session's own `orc` first for its Bash commands. True when the link belongs to the other account."""
    root, env_file = os.environ.get("CLAUDE_PLUGIN_ROOT"), os.environ.get("CLAUDE_ENV_FILE")
    target = Path("~/.local/bin/orc").expanduser().resolve()
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude")).expanduser().resolve()
    if not root or "/plugins/" not in str(target) or not target.exists() or config in target.parents:
        return False
    if env_file:
        with open(env_file, "a") as f:
            f.write(f'export PATH={shlex.quote(str(Path(root) / "bin"))}:"$PATH"\n')
    return True


def relink_plugin():
    """After a plugin update the versioned plugin dir moves; point the orc link and the sidebar at it."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    link = Path("~/.local/bin/orc").expanduser()
    sidebar = Path(os.environ.get("CLAUDE_ORC_SIDEBAR", "~/.config/cmux/sidebars/orc-status.js")).expanduser()
    # A sidebar that is still a link is from a version before the watcher, which writes the file itself.
    if root and link.is_symlink() and (sidebar.is_symlink()
                                       or not str(link.resolve()).startswith(str(Path(root).resolve()))):
        orc("setup", "--quiet")


def my_entry(reg):
    """(name, entry) of this tab's Orc or open child in the registry."""
    surface = os.environ.get("CMUX_SURFACE_ID")
    for orc_name, o in reg["orcs"].items():
        for name, c in ((orc_name, o), *o["children"].items()):
            if surface and c.get("surface") == surface and (c is o or c.get("status") == "open"):
                return name, c
    return None, None


def start_watcher():
    """The panel's watcher ends with the last Orc, and may have been killed; start it when none holds the lock."""
    try:
        with open(HOME / "watch.lock", "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # one is running
    orc("watch", "--detach")


def stage_notice(me, state):
    """Remind a session, at most once an hour, that its stage is old."""
    try:
        age = time.time() - datetime.strptime(me["stage_at"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (KeyError, TypeError, ValueError):
        return None
    if age < 3600 or time.time() - state.get("stage_nudge", 0) < 3600:
        return None
    state["stage_nudge"] = time.time()
    return (f"[orc stage] The user's panel still says you are at: “{me.get('stage')}”, set {int(age / 3600)}h ago. "
            'If that is no longer true, run `orc stage "<what you do now>"`.')


def main():
    data = json.load(sys.stdin)
    event = data.get("hook_event_name", "")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_file = STATE_DIR / f"{data.get('session_id', 'unknown')}.json"
    try:
        state = json.loads(state_file.read_text())
    except (OSError, ValueError):
        state = {}
    reg = registry()
    my_name, me = my_entry(reg)
    name = my_name or session_name(state, Path(data.get("transcript_path", "")))
    out = None

    if event == "SessionStart":
        state["shown"] = {}
        if not use_own_orc():
            relink_plugin()
    if event in ("PreToolUse",) and data.get("tool_name") == "AskUserQuestion":
        set_mark(state, True, name, reg)
    elif event == "Notification" and (data.get("notification_type") in BLOCKING_NOTIFICATIONS
                                      or "permission" in data.get("message", "").lower()):
        set_mark(state, True, name, reg)
    elif event in ("PostToolUse", "UserPromptSubmit", "Stop"):
        set_mark(state, False, name, reg)

    if me and event in ("SessionStart", "UserPromptSubmit", "Stop"):
        start_watcher()
    if event in ("SessionStart", "UserPromptSubmit"):
        msg = "\n\n".join(filter(None, [inbox_notice(name, state, reg) if name else None,
                                        stage_notice(me, state) if me else None]))
        if msg:
            out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": msg}}

    state_file.write_text(json.dumps(state))
    if out:
        print(json.dumps(out))


if __name__ == "__main__":
    main()
