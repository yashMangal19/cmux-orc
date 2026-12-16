"""python3 -m unittest discover tests    (no cmux needed)"""
import base64
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("orc", str(Path(__file__).parent.parent / "bin" / "orc"))
orc = importlib.util.module_from_spec(importlib.util.spec_from_loader("orc", loader))
loader.exec_module(orc)


def launched_with(*argv):
    return mock.patch.dict(os.environ, {
        "CMUX_AGENT_LAUNCH_ARGV_B64": base64.b64encode("\0".join(("claude", *argv)).encode()).decode()})


class ChildFlags(unittest.TestCase):
    def test_given_flags_add_to_the_orcs(self):
        with launched_with("--permission-mode", "bypassPermissions", "-n", "A-Orc", "a prompt"):
            self.assertEqual(orc.child_args(["--model", "sonnet"]),
                             ["--permission-mode", "bypassPermissions", "--model", "sonnet"])

    def test_given_flag_replaces_the_same_flag(self):
        with launched_with("--permission-mode", "bypassPermissions", "--model=opus"):
            self.assertEqual(orc.child_args(["--model", "haiku"]),
                             ["--permission-mode", "bypassPermissions", "--model", "haiku"])
        with launched_with("--dangerously-skip-permissions"):
            self.assertEqual(orc.child_args(["--permission-mode", "default"]), ["--permission-mode", "default"])

    def test_list_flags_keep_all_values(self):
        with launched_with("--disallowedTools", "Agent", "Workflow", "--resume", "abc", "-c"):
            self.assertEqual(orc.child_args([]), ["--disallowedTools", "Agent", "Workflow"])


class LiveState(unittest.TestCase):
    def state(self, status, **extra):
        return orc.live_state("s1", {"s1"}, {"s1": {"status": status, **extra}})

    def test_claude_status_maps_to_orc_state(self):
        self.assertEqual([self.state(s)[0] for s in ("busy", "idle", "shell", "waiting")],
                         ["working", "idle", "idle", "needs you"])
        self.assertEqual(orc.state_text(*self.state("waiting", waitingFor="dialog open")), "needs you (dialog open)")

    def test_tab_without_claude(self):
        self.assertEqual(orc.live_state("s1", {"s1"}, {})[0], "exited")
        self.assertEqual(orc.live_state("s1", set(), {})[0], "no tab")
        self.assertEqual(orc.live_state("s1", None, {})[0], "?")

    def test_new_child_is_not_exited_while_claude_starts(self):
        child = {"surface": "s1", "created": orc.now()}
        self.assertEqual(orc.child_state(child, {"s1"}, {})[0], "working")
        self.assertEqual(orc.child_state({**child, "created": "2026-01-01T00:00:00+0530"}, {"s1"}, {})[0], "exited")

    def test_claude_is_matched_to_its_tab_by_environment(self):
        mine, quoted, asking = "A" * 36, "B" * 36, "C" * 36
        with tempfile.TemporaryDirectory(suffix=" my config") as d:
            (Path(d) / "sessions").mkdir()
            for pid in (11, 12, 13):
                (Path(d) / "sessions" / f"{pid}.json").write_text(json.dumps({"pid": pid, "startedAt": pid}))
            procs = "11 ttys001 /x/bin/claude\n12 ?? claude\n14 ttys002 claude\n15 ttys003 vim\n"
            env = (f"11 claude tell me about CMUX_SURFACE_ID={quoted} HOME=/x CLAUDE_CONFIG_DIR={d} CMUX_SURFACE_ID={mine} A=b\n"
                   f"14 claude CMUX_SURFACE_ID={asking}\n")
            run = mock.Mock(side_effect=[mock.Mock(stdout=procs), mock.Mock(stdout=env)])
            # Another account's session: its file is in its own config folder, not in CLAUDE_DIR.
            with mock.patch.object(orc, "CLAUDE_DIR", Path("/nowhere")), mock.patch.object(orc.subprocess, "run", run):
                found = orc.running_claudes()
            self.assertEqual(run.call_args_list[1].args[0][-1], "11,14")  # 12 has no terminal: it runs inside a tab
        self.assertEqual({sf: s.get("pid") for sf, s in found.items()}, {mine: 11, asking: None})
        self.assertEqual(orc.live_state(asking, {asking}, found)[0], "not started")


class Panel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def transcript(self, *lines):
        path = self.dir / "t.jsonl"
        with open(path, "a") as f:
            f.writelines(json.dumps(x) + "\n" for x in lines)
        return str(path)

    def notice(self, what, msg="aa-1"):
        return {"type": "queue-operation", "content": "[Cross-session delivery notice] Your message to another session "
                f"was {what} (recipient: uds:/tmp/cc-socks/77.sock; msg_id: {msg}). More text."}

    def test_held_messages_until_they_are_released(self):
        path = self.transcript(self.notice("held by that session"), self.notice("held by that session", "bb-2"),
                               {"type": "user", "message": {"content": "quote: " + self.notice("held by x")["content"]}})
        t = orc.Transcript(path)
        t.update()
        self.assertEqual(t.held, {"aa-1": "77", "bb-2": "77"})
        self.transcript(self.notice("approved and released to that session"),
                        self.notice("not approved before expiry", "bb-2"))
        t.update()
        self.assertEqual(t.held, {})

    def test_tokens_come_from_the_last_main_answer(self):
        def answer(n, **more):
            return {"type": "assistant", "message": {"usage": {"input_tokens": n, "cache_read_input_tokens": 5}}, **more}
        t = orc.Transcript(self.transcript(answer(10), answer(20), answer(99, isSidechain=True)))
        t.update()
        self.assertEqual(t.tokens, 25)

    def test_only_names_claude_gave_are_put_back(self):
        prompt = "You are Shop-QA, a child of Shop-Orc. Brief: run the cases"
        def automatic(now_named, former=("Shop-QA",)):
            return orc.new_name_is_automatic({"name": now_named, "formerNames": [{"name": n} for n in former]},
                                             "Shop-QA", prompt)
        self.assertTrue(automatic("You are Shop-QA, a child of Shop-Orc. Br…"))
        self.assertTrue(automatic("can you continue (Branch)"))
        self.assertTrue(automatic("can you continue (Branch 2)"))
        self.assertFalse(automatic("Checkout tester"))
        self.assertFalse(automatic("can you continue (Branch)", former=()))

    def test_sidebar_is_written_in_place_of_an_old_link(self):
        source = orc.ROOT / "cmux" / "sidebars" / "orc-status.js"
        before, sidebar = source.read_text(), self.dir / "orc-status.js"
        sidebar.symlink_to(source)
        with mock.patch.object(orc, "SIDEBAR", sidebar):
            orc.write_sidebar({"at": 1, "tabs": {}, "orcs": {}})
        self.assertFalse(sidebar.is_symlink())
        self.assertIn('const LIVE = {"at":1,', sidebar.read_text())
        self.assertEqual(source.read_text(), before)

    def test_only_our_own_summary_is_overwritten(self):
        self.assertTrue(orc.SUMMARY.fullmatch("3 need you · 1 exited · 2 working"))
        self.assertTrue(orc.SUMMARY.fullmatch("1 needs you"))
        self.assertFalse(orc.SUMMARY.fullmatch("3 need you, says the user"))

    def test_old_stage_says_its_age(self):
        at = orc.time.strftime("%Y-%m-%dT%H:%M:%S%z", orc.time.localtime(orc.time.time() - 4 * 3600 - 60))
        self.assertEqual(orc.stage_text({"stage": "case 3", "stage_at": at}), "case 3 (said 4h ago)")
        self.assertEqual(orc.stage_text({"stage": "case 3", "stage_at": orc.now()}), "case 3")


class Hook(unittest.TestCase):
    def test_a_tab_is_known_by_its_surface(self):
        spec = importlib.util.spec_from_file_location("hook", orc.ROOT / "hooks" / "orc-hook.py")
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        reg = {"orcs": {"Shop-Orc": {"surface": "s1", "status": "active", "children": {
            "Shop-QA": {"surface": "s2", "status": "open"}, "Shop-Docs": {"surface": "s3", "status": "closed"}}}}}
        found = []
        for surface in ("s1", "s2", "s3", "s4"):
            with mock.patch.dict(os.environ, {"CMUX_SURFACE_ID": surface}):
                found.append(hook.my_entry(reg)[0])
        self.assertEqual(found, ["Shop-Orc", "Shop-QA", None, None])


class PanelWayBack(unittest.TestCase):
    def test_reopening_the_sidebar_brings_the_panel_back(self):
        self.assertTrue(orc.panel_reopened(("files", False), ("files", True)))
        self.assertFalse(orc.panel_reopened(("files", True), ("files", True)), "Files stays open while the user reads it")
        self.assertFalse(orc.panel_reopened(("files", False), ("find", True)), "another mode was picked on purpose")
        self.assertFalse(orc.panel_reopened(("custom-sidebar", False), ("custom-sidebar", True)))
        self.assertFalse(orc.panel_reopened(None, ("files", True)))

    def test_the_watcher_notices_a_reopened_sidebar_between_two_looks(self):
        seen = iter([("files", True), ("files", False), ("files", True)])
        bar = {"now": None, "set": 0}

        def cmux(*args, **_):
            if "set" in args:
                bar["now"], bar["set"] = ("custom-sidebar", True), bar["set"] + 1
                return "OK"
            mode = bar["now"] or next(seen)
            return json.dumps({"mode": mode[0], "visible": mode[1]})
        with mock.patch.object(orc, "cmux", cmux), mock.patch.object(orc.time, "sleep"):
            with mock.patch.object(orc, "WATCH_EVERY", 0.05):
                self.assertEqual(orc.rest(("custom-sidebar", True)), ("custom-sidebar", True))
        self.assertEqual(bar["set"], 1)

    def test_rows_find_their_tab_by_the_id_the_registry_holds(self):
        text = (orc.ROOT / "cmux" / "sidebars" / "orc-status.js").read_text()
        self.assertNotRegex(text, r"\b(t|tab)\.surfaceId (===|,|\])|\[t\.surfaceId\]")


class Close(unittest.TestCase):
    def close(self, tabs_after):
        child = {"role": "QA", "surface": "s2", "status": "open", "session": "abc", "cwd": None}
        data = {"orcs": {"Shop-Orc": {"surface": "s1", "workspace": "w1", "children": {"Shop-QA": child}}}}
        self.calls = []
        with mock.patch.multiple(
                orc, here=lambda: ("w1", "s1"), registry=lambda: contextlib.nullcontext(data),
                find_orc=lambda d, ws: ("Shop-Orc", d["orcs"]["Shop-Orc"]), live_child=lambda c: ("idle", {}),
                session_for_surface=lambda s: {}, transcript_of=lambda s: None, open_tabs=lambda: tabs_after,
                cmux=lambda *a, **k: self.calls.append(a) or ""), mock.patch.object(orc.time, "sleep"), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                orc.cmd_close(mock.Mock(role="QA", force=False))
            except SystemExit:
                pass
        return child["status"]

    def test_closed_only_when_the_tab_is_gone(self):
        self.assertEqual(self.close({"s1": ()}), "closed")
        self.assertIn(["close-surface", "--force"], [list(c[:2]) for c in self.calls])  # cmux 0.65 keeps a tab with a running program otherwise
        self.assertEqual(self.close({"s1": (), "s2": ()}), "open")
        self.assertEqual(self.close(None), "open", "cmux could not be asked")


class FrontTab(unittest.TestCase):
    """cmux selects a closed tab's neighbour, and a reordered tab: the tab the user looks at must come back."""

    def run_in(self, change, front="orc", user_moved=False):
        tabs = {"p1": ["orc", "a", "b", "c"], "p2": ["web"]}
        sel = {"p1": front, "p2": "web"}
        calls = []

        def cmux(*args, **_):
            calls.append(args)
            if args[0] == "tree":
                return "\n".join(f"  pane {p} [focused]\n" + "\n".join(
                    f'    surface {s} [terminal] "{s}"' + (" [selected]" if sel[p] == s else "") for s in tabs[p])
                    for p in tabs)
            if args[0] == "reorder-surface":
                sel["p1"] = args[2]
            return ""
        with mock.patch.object(orc, "cmux", cmux), mock.patch.object(orc, "user_input_since", lambda t: user_moved):
            with orc.keep_front("w1"):
                change(tabs, sel)
        return sel, [c[2:5] for c in calls if c[0] == "reorder-surface"]

    @staticmethod
    def close(name):
        def change(tabs, sel):
            i = tabs["p1"].index(name)
            tabs["p1"].remove(name)
            sel["p1"] = tabs["p1"][min(i, len(tabs["p1"]) - 1)]
        return change

    def test_closing_a_tab_in_the_back_keeps_the_front_tab(self):
        sel, moves = self.run_in(self.close("b"))
        self.assertEqual(sel, {"p1": "orc", "p2": "web"})
        self.assertEqual(moves, [("orc", "--index", "0")])

    def test_a_front_tab_further_right_goes_back_in_place(self):
        sel, moves = self.run_in(self.close("a"), front="c")
        self.assertEqual((sel["p1"], moves), ("c", [("c", "--after", "b")]))

    def test_nothing_is_moved_when_the_user_moved_or_nothing_changed(self):
        self.assertEqual(self.run_in(self.close("b"), user_moved=True), ({"p1": "c", "p2": "web"}, []))
        self.assertEqual(self.run_in(lambda t, s: None)[1], [])

    def test_a_closed_front_tab_is_not_brought_back(self):
        self.assertEqual(self.run_in(self.close("orc"))[1], [])


class TwoAccounts(unittest.TestCase):
    """One Mac, two Claude config folders, each with its own plugin."""

    def test_a_child_gets_the_config_folder_of_its_orc(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "/work/my config"}):
            os.environ.pop("CLAUDE_ORC_HOME", None), os.environ.pop("CLAUDE_ORC_SIDEBAR", None)
            self.assertEqual(orc.child_command("/src", ["claude", "-n", "Shop-QA"]),
                             "cd /src && env 'CLAUDE_CONFIG_DIR=/work/my config' claude -n Shop-QA")
            del os.environ["CLAUDE_CONFIG_DIR"]
            self.assertEqual(orc.child_command("/src", ["claude"]), "cd /src && claude")

    def test_the_other_accounts_orc_link_is_kept_and_our_own_comes_first(self):
        spec = importlib.util.spec_from_file_location("hook", orc.ROOT / "hooks" / "orc-hook.py")
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            theirs = tmp / ".claude/plugins/cache/cmux-orc/cmux-orc/0.1.0/bin/orc"
            ours = tmp / "work/claude/plugins/cache/cmux-orc/cmux-orc/0.1.1"
            for d in (theirs.parent, ours / "bin", tmp / ".local/bin"):
                d.mkdir(parents=True)
            theirs.touch()
            (tmp / ".local/bin/orc").symlink_to(theirs)
            env = {"HOME": str(tmp), "CLAUDE_PLUGIN_ROOT": str(ours), "CLAUDE_ENV_FILE": str(tmp / "env")}
            with mock.patch.dict(os.environ, {**env, "CLAUDE_CONFIG_DIR": str(tmp / "work/claude")}):
                self.assertTrue(hook.use_own_orc())
                self.assertEqual((tmp / "env").read_text(), f'export PATH={ours}/bin:"$PATH"\n')
                with mock.patch.object(orc, "CLAUDE_DIR", tmp / "work/claude"):
                    self.assertTrue(orc.other_install(theirs))
                    self.assertFalse(orc.other_install(ours / "bin" / "orc"))
            with mock.patch.dict(os.environ, env):
                os.environ.pop("CLAUDE_CONFIG_DIR", None)
                self.assertFalse(hook.use_own_orc(), "the link is this account's own")


class Uncommitted(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        (self.repo / "a.txt").write_text("one\n")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True)

    def test_clean_and_not_a_repository(self):
        self.assertEqual(orc.uncommitted(str(self.repo)), [])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(orc.uncommitted(d), [])

    def test_untracked_copy_of_a_committed_file_is_ignored(self):
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "copy of a.txt").write_text("one\n")
        self.assertEqual(orc.uncommitted(str(self.repo / "sub")), [])

    def test_new_staged_and_edited_files_count(self):
        (self.repo / "new.txt").write_text("two\n")
        self.assertEqual(orc.uncommitted(str(self.repo)), ["new.txt"])
        self.git("add", "new.txt")
        self.assertEqual(orc.uncommitted(str(self.repo)), ["new.txt"])
        (self.repo / "copy.txt").write_text("two\n")  # staged elsewhere, but in no commit
        self.git("rm", "-q", "--cached", "new.txt")
        self.assertEqual(sorted(orc.uncommitted(str(self.repo))), ["copy.txt", "new.txt"])
        (self.repo / "a.txt").write_text("edited\n")
        self.assertIn("a.txt", orc.uncommitted(str(self.repo)))


if __name__ == "__main__":
    unittest.main()
