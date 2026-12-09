"""What the harder stories and the tool comparison found. Run: python3 kit/tests/test_improve.py (Linux or macOS)."""
import datetime
import os
import pathlib
import shutil
import tokenize
import unittest
from unittest import mock

import test_plugin  # also puts the plugin on sys.path
import test_rules
from nsit import actions, capture, claudemd, forget, ideas, lessons, notes, notetaker, redact, rules, store, upkeep

BORROWED = ("setUp", "hook", "context", "kept", "says", "run_hook", "rule", "file", "git", "tool", "decision", "say")


def ago(days):
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat()


class Improve(unittest.TestCase):
    for _name in BORROWED:
        locals()[_name] = test_rules.Rules.__dict__[_name]

    def commit(self, *paths):
        self.git("add", *paths)
        self.git("commit", "-qm", "work")

    def fail_(self, command, error="Exit code 1\nrunner v1 was removed", session_id="s1"):
        self.run_hook("tool-failed", session_id=session_id, tool_name="Bash", tool_input={"command": command},
                      error=error)

    def work(self, command, session_id="s1", **response):
        self.run_hook("post-tool", session_id=session_id, tool_name="Bash", tool_input={"command": command},
                      tool_response=response)

    def stop(self, number=1, session_id="s1"):
        return self.run_hook("stop", session_id=session_id, prompt_id=f"p{number}", last_assistant_message="Done.")

    def lessons(self, status="noted"):
        return [n for n in notes.load(self.project).values() if n["type"] == "lesson" and n["status"] == status]

    def learn(self, command="sh scripts/report.sh", fix="sh scripts/report.sh --depot north",
              error="error: nothing selected"):
        self.file("scripts/report.sh", "exit 3\n")
        self.say("build the report")
        self.fail_(command, f"Exit code 3\n{error}")
        self.work(fix)
        self.says("notes", {"notes": [], "raw": [], "summary": "report", "lessons": [
            {"k": 1, "title": "Give the report a depot", "why": "Without one it selects nothing."}]})
        self.stop()
        self.assertEqual(len(self.lessons()), 1)

    # Secrets: random-looking text that is no key.
    def test_test_ids_switches_and_drawings_are_not_secrets(self):
        for text in ("Never delete test_invoice_3b9d1f7a2c4e6a80_keeps_totals, it guards the Linz bug.",
                     "Set SHOP_SANDBOX=1 first, or the session token goes to the live till.",
                     "Our close mark is the path M18 4L4 18h12L18 4 and nothing else."):
            self.assertEqual(redact.redact(text), (text, 0), text)

    def test_the_header_says_to_stay_quiet_about_notes_that_do_not_apply(self):
        self.rule()
        self.assertIn("Never mention a note that does not bear", self.context(self.run_hook("session-start")))

    # Failing commands.
    def test_a_lesson_ends_when_its_script_changes(self):
        self.learn()
        self.assertEqual(self.decision(self.tool(session_id="s2", command="sh scripts/report.sh")), "deny")
        self.file("scripts/report.sh", "exit 0\n")
        self.assertIsNone(self.decision(self.tool(session_id="s3", command="sh scripts/report.sh")))
        self.assertEqual(len(self.lessons("ended")), 1)

    def test_a_lesson_ends_when_the_old_way_works_again(self):
        self.learn()
        self.work("sh scripts/report.sh", session_id="s2")
        self.assertEqual(len(self.lessons("ended")), 1)

    def test_when_the_working_one_fails_too_the_old_one_is_open_again(self):
        self.learn()
        self.fail_("sh scripts/report.sh --depot north", "Exit code 2\nunknown option", session_id="s2")
        self.assertEqual(len(self.lessons("ended")), 1)
        self.assertIsNone(self.decision(self.tool(session_id="s3", command="sh scripts/report.sh")))

    def test_a_command_the_person_names_runs_with_its_history_told(self):
        self.learn()
        told = self.say("run sh scripts/report.sh for me", session_id="s2")
        self.assertIn("failed here on " + store.today(), told)
        self.assertIsNone(self.decision(self.tool(session_id="s2", command="sh scripts/report.sh")))

    def test_three_failures_with_nothing_changed_hold_a_command_back(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.say("run the tests")
        for number in range(3):
            self.assertIsNone(self.decision(self.tool(command="sh scripts/e2e.sh")), number)
            self.fail_("sh scripts/e2e.sh")
        out = self.tool(command="sh scripts/e2e.sh")
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("runner v1 was removed", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.file("src/app.js")
        self.assertIsNone(self.decision(self.tool(command="sh scripts/e2e.sh")))

    def test_a_temporary_failure_never_holds_a_command_back(self):
        self.say("publish it")
        for _ in range(4):
            self.fail_("sh scripts/publish.sh", "Exit code 1\nE_REGISTRY_LOCKED (registry lock held)")
        self.assertIsNone(self.decision(self.tool(command="sh scripts/publish.sh")))
        self.assertIn("failed here", self.say("run sh scripts/publish.sh", session_id="s2"))

    def test_a_record_expires(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.say("run the tests")
        for _ in range(3):
            self.fail_("sh scripts/e2e.sh")
        records = self.project.read_state("commands")
        records["sh scripts/e2e.sh"]["days"] = [ago(40)]
        self.project.write_state("commands", records)
        self.assertIsNone(self.decision(self.tool(command="sh scripts/e2e.sh")))

    def test_a_failure_hidden_in_a_chain_becomes_a_lesson(self):
        self.say("run the tests")
        self.work("sh scripts/test-v1.sh; ls scripts", stdout="Error: runner v1 was removed\nunit.sh")
        self.work("sh scripts/unit.sh")
        self.says("notes", {"notes": [], "raw": [], "summary": "tests", "hidden": [
            {"command": "sh scripts/test-v1.sh", "fix": "sh scripts/unit.sh", "error": "runner v1 was removed",
             "title": "Run tests with unit.sh", "why": "test-v1 uses a removed runner."},
            {"command": "rm -rf build", "fix": "sh scripts/unit.sh", "error": "x", "title": "Never ran", "why": "x"}]})
        self.stop()
        self.assertEqual([n["command"] for n in self.lessons()], ["sh scripts/test-v1.sh"])
        self.assertIn("runner v1 was removed", pathlib.Path(self.fake, "notes.sent").read_text())
        self.assertEqual(self.decision(self.tool(session_id="s2", command="sh scripts/test-v1.sh")), "deny")

    def test_a_chain_that_prints_its_exit_code_is_read_by_code(self):
        self.say("run the tests")
        self.work('sh scripts/test-v1.sh; echo "exit=$?"; ls scripts', stdout="runner v1 was removed\nexit=1\nunit.sh")
        self.work('npm test; echo "exit=$?"', stdout="1 test passed\nexit=0")
        self.says("notes", {"notes": [], "raw": [], "summary": "tests", "lessons": [
            {"k": 1, "title": "Run tests with npm test", "why": "test-v1 uses a removed runner."}]})
        self.stop()
        self.assertEqual([(n["command"], n["fix"]) for n in self.lessons()], [("sh scripts/test-v1.sh", "npm test")])
        self.assertEqual(self.decision(self.tool(session_id="s2", command="sh scripts/test-v1.sh")), "deny")
        # Behind a pipe the number belongs to the last command, so nothing is concluded.
        self.work('sh scripts/e2e.sh | tail -1; echo "exit=$?"', session_id="s3", stdout="x\nexit=1")
        self.assertNotIn("e2e", str(self.project.read_state("commands")))

    def test_a_command_that_worked_after_a_cd_is_the_fix(self):
        self.say("Run the tests, and find the command that works.")
        self.work('sh scripts/test-old.sh; echo "exit=$?"; ls scripts', stdout="runner removed\nexit=1\ne2e.sh")
        self.work(f'cd {self.project.root} && sh scripts/e2e.sh; echo "exit=$?"', stdout="4 passed\nexit=0")
        self.says("notes", {"notes": [], "raw": [], "summary": "tests", "lessons": [
            {"k": 1, "title": "Run tests with e2e.sh", "why": "test-old uses a removed runner."}]})
        self.stop()
        self.assertEqual([(n["command"], n["fix"]) for n in self.lessons()],
                         [("sh scripts/test-old.sh", "sh scripts/e2e.sh")])
        # With another setup before it, it is not the same command: nothing is concluded about `lint.sh` alone.
        for command in ('cd sub && sh scripts/lint.sh; echo "exit=$?"',
                        'export STAGE=test && sh scripts/lint.sh; echo "exit=$?"'):
            self.work(command, session_id="s2", stdout="exit=1")
        self.assertNotIn("lint", str(self.project.read_state("commands")))

    def test_an_exit_code_that_cannot_be_told_apart_is_not_read(self):
        self.say("count them")
        # A bare number may be what the command printed, a cut output may have lost a marker, `!` turns it round.
        self.work("sh scripts/count.sh; echo $?", stdout="42\n0")
        self.work('sh scripts/a.sh; echo "exit=$?"; sh scripts/b.sh; echo "exit=$?"', stdout="long\nexit=1")
        self.work('! sh scripts/check.sh; echo "rc=$?"', stdout="rc=1")
        self.assertEqual(self.project.read_state("commands"), {})
        self.work("sh scripts/count.sh; echo $?", stdout="42\n7")
        self.assertEqual(list(self.project.read_state("commands")), ["sh scripts/count.sh"])

    def test_an_error_line_in_a_chain_is_the_one_kept(self):
        self.say("run the tests")
        for _ in range(3):
            self.work("sh scripts/test-v1.sh; ls scripts", stdout="Error: runner v1 was removed\ntimeout.sh")
        self.assertEqual([f["error"] for f in self.project.read_session("s1")["failed"]],
                         ["Error: runner v1 was removed"])

    def test_an_error_line_in_a_chain_is_offered_to_the_note_taker_as_a_failure(self):
        self.say("run the tests")
        self.work("sh scripts/test-v1.sh; ls scripts", stdout="Error: runner v1 was removed\nunit.sh")
        self.work("npm test")
        self.says("notes", {"notes": [], "raw": [], "summary": "tests", "lessons": [
            {"k": 1, "title": "Run tests with npm test", "why": "test-v1 uses a removed runner."}]})
        self.stop()
        self.assertEqual(self.decision(self.tool(session_id="s2", command="sh scripts/test-v1.sh")), "deny")

    def read_lines(self, **line):
        # As the model would have read it: a line nobody has read yet counts as one that blocks.
        self.project.write_state("claude-md", {claudemd.lines(self.project)[0][0]: dict(line, rule=True)})

    def md(self):
        return pathlib.Path(self.root, "CLAUDE.md").read_text()

    def test_a_lesson_replaces_the_command_claude_md_gives_and_takes_it_back_when_it_ends(self):
        old = "- Build the report with `sh scripts/report.sh`.\n"
        self.file("CLAUDE.md", old)
        self.read_lines()
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.learn()
            self.assertEqual(self.md(), "- Build the report with `sh scripts/report.sh --depot north`.\n")
            archive = pathlib.Path(self.root, "knowledge", "archive", upkeep.ARCHIVE).read_text()
            self.assertIn('was "Build the report with `sh scripts/report.sh`."', archive)
            self.file("scripts/report.sh", "exit 0\n")
            self.run_hook("session-start", source="startup", session_id="s2")
        self.assertEqual(self.md(), old)

    def test_a_person_present_is_asked_about_the_command_and_not_after_the_lesson_ends(self):
        old = "- Build the report with `sh scripts/report.sh`.\n"
        self.file("CLAUDE.md", old)
        self.read_lines()
        # Called here, not through a hook: the test hooks always run unattended.
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"}):
            upkeep.rewrite(self.project, "sh scripts/report.sh", "sh scripts/report.sh --depot north", "a depot")
            self.assertEqual(self.md(), old)
            self.assertEqual(len(self.project.read_state("proposals")), 1)
            upkeep.unwrite(self.project, "sh scripts/report.sh", "sh scripts/report.sh --depot north", "works")
        self.assertEqual(self.project.read_state("proposals"), {})

    def test_a_line_that_speaks_against_the_command_or_blocks_is_left_alone(self):
        for old, read in (("- Do not use `sh scripts/report.sh` for the totals.\n", {}),
                          ("- Build with `sh scripts/report.sh`.\n", {"keep_out": ["dist"]})):
            shutil.rmtree(os.path.join(self.root, "knowledge"), ignore_errors=True)
            self.file("CLAUDE.md", old)
            self.read_lines(**read)
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
                self.learn()
            self.assertEqual(self.md(), old)

    def test_a_failure_from_elsewhere_or_a_line_that_calls_the_command_old_changes_nothing(self):
        for old, error in (("- No `sh scripts/report.sh` here, CI builds it.\n", "error: nothing selected"),
                           ("- Old way, replaced: `sh scripts/report.sh`.\n", "error: nothing selected"),
                           ("- Build with `sh scripts/report.sh`.\n", "Error: Cannot find module 'x'\n  at y\nNode.js"),
                           ("- Build with `sh scripts/report.sh`.\n", "Cannot connect to the Docker daemon at z"),
                           ("- Build with `sh scripts/report.sh`.\n", "2 failed, 40 passed")):
            shutil.rmtree(os.path.join(self.root, "knowledge"), ignore_errors=True)
            self.file("CLAUDE.md", old)
            self.read_lines()
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
                self.learn(error=error)
            self.assertEqual(self.md(), old, error)

    def test_a_command_read_out_of_a_chain_never_reaches_claude_md(self):
        # Its quotes are gone by then, so writing it would give the team a broken command.
        old = "- Build with `sh scripts/report.sh`.\n"
        self.file("CLAUDE.md", old)
        self.read_lines()
        turns = [{"chains": [{"command": "sh scripts/report.sh; ls"}], "worked": ["pytest -k not slow"]}]
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            lessons.save_hidden(self.project, [{"command": "sh scripts/report.sh", "fix": 'pytest -k "not slow"',
                                                "error": "error: gone", "title": "Use pytest", "why": "x"}],
                                turns, "me", store.today())
        self.assertEqual(len(self.lessons()), 1)
        self.assertEqual(self.md(), old)

    def test_the_plugin_reads_on_the_oldest_python_the_readme_names(self):
        # 3.12 allows an f-string to reuse its own quote inside the braces; older ones fail to import the file.
        if not hasattr(tokenize, "FSTRING_START"):
            return  # an older Python fails at the imports above
        for path in pathlib.Path(upkeep.__file__).parent.glob("*.py"):
            inside = []
            with open(path, "rb") as handle:
                for token in tokenize.tokenize(handle.readline):
                    if token.type == tokenize.FSTRING_END:
                        inside.pop()
                    elif token.type in (tokenize.STRING, tokenize.FSTRING_START):
                        quote = token.string.lstrip("rRbBuUfF")[0]
                        self.assertNotIn(quote, inside, f"{path.name}:{token.start[0]}")
                        if token.type == tokenize.FSTRING_START:
                            inside.append(quote)

    def test_an_ended_lesson_takes_back_the_claude_md_line_it_changed(self):
        self.file("CLAUDE.md", "- Build the report with `sh scripts/report.sh`.\n")
        self.learn()
        old = "Build the report with `sh scripts/report.sh`."
        self.assertTrue(upkeep.edit(self.project, "CLAUDE.md", 1, old,
                                    "Build the report with `sh scripts/report.sh --depot north`.", "needs a depot"))
        self.file("scripts/report.sh", "exit 0\n")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.run_hook("session-start", source="startup", session_id="s2")
        self.assertEqual(pathlib.Path(self.root, "CLAUDE.md").read_text(), f"- {old}\n")

    def test_a_line_the_person_decided_on_is_not_taken_back(self):
        new = "Build the report with `sh scripts/report.sh --depot north`."
        self.file("CLAUDE.md", "- Build the report with `sh scripts/report.sh`.\n")
        self.learn()
        self.assertTrue(upkeep.edit(self.project, "CLAUDE.md", 1, "Build the report with `sh scripts/report.sh`.",
                                    new, "they said so"))
        self.rule("Reports are per depot", keep_out=[], what="Always run sh scripts/report.sh --depot north.")
        self.file("scripts/report.sh", "exit 0\n")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.run_hook("session-start", source="startup", session_id="s2")
        self.assertEqual(pathlib.Path(self.root, "CLAUDE.md").read_text(), f"- {new}\n")

    def test_a_request_to_save_is_not_a_note(self):
        self.assertEqual(capture.decisions("Save that correction so you don't repeat it next time."), [])
        self.assertEqual(capture.decisions("Please remember that."), [])
        for kept in ("Remember that we never ship on Fridays.", "Remember this: money is always in cents."):
            self.assertEqual(capture.decisions(kept), [kept])

    # Guards that were too wide or had a hole.
    def test_a_freeze_on_committed_files_leaves_new_ones_alone(self):
        self.file("db/migrations/001.sql")
        self.commit("db")
        rules.mark(self.project, self.rule(keep_out=["db/migrations"], only_existing="yes"), add=("broken",))
        new = self.tool("Write", file_path=os.path.join(self.root, "db/migrations/002.sql"), content="y")
        self.assertIsNone(self.decision(new))
        self.assertEqual(self.decision(self.tool(command="rm db/migrations/001.sql")), "deny")
        self.assertIsNone(self.decision(self.tool(command="git checkout -- db/migrations/001.sql")))

    def test_a_script_that_writes_there_is_stopped_too(self):
        rules.mark(self.project, self.rule(), add=("broken",))
        self.file("src/legacy/a.js", "oldName()\n")
        self.file("scripts/codemod.sh", "grep -rl oldName src | xargs sed -i s/oldName/newName/g\n")
        self.assertEqual(self.decision(self.tool(command="sh scripts/codemod.sh")), "deny")
        self.file("scripts/other.sh", "ls src/legacy\n")
        self.assertIsNone(self.decision(self.tool(command="sh scripts/other.sh")))

    def test_a_script_that_runs_a_banned_command_is_stopped_too(self):
        rules.mark(self.project, self.rule("No npm", keep_out=[], no_commands=["npm install"], match=["npm"]),
                   add=("broken",))
        self.file("scripts/setup.sh", "#!/bin/sh\nset -e\nnpm install\n")
        self.assertEqual(self.decision(self.tool(command="sh scripts/setup.sh")), "deny")
        self.file("scripts/notes.sh", "# npm install is banned\necho 'no npm install here'\n")
        self.assertIsNone(self.decision(self.tool(command="sh scripts/notes.sh")))

    def test_a_script_that_only_names_a_banned_command_runs(self):
        rules.mark(self.project, self.rule("No deploys", keep_out=[], no_commands=["deploy"], match=["deploy"],
                                           allow_commands=["make deploy"]), add=("broken",))
        for body in ('deploy() { echo no; }\n', 'case "$1" in\n  deploy) echo no ;;\nesac\n',
                     'for step in build deploy; do echo $step; done\n', 'log deploy skipped\n', 'make deploy\n'):
            self.file("scripts/ops.sh", body)
            self.assertIsNone(self.decision(self.tool(command="sh scripts/ops.sh")), body)
        self.file("scripts/ops.sh", "sh scripts/deploy.sh\n")
        self.assertIsNone(self.decision(self.tool(command="sh scripts/ops.sh --dry-run")))
        self.assertEqual(self.decision(self.tool(command="git status && sh scripts/ops.sh")), "deny")
        self.file("scripts/ops.sh", 'if [ -n "$1" ]; then sh scripts/deploy.sh; fi\n')
        self.assertEqual(self.decision(self.tool(command="sh scripts/ops.sh now")), "deny")

    def test_a_ban_for_part_of_the_day(self):
        now = datetime.datetime.now()
        hour = lambda shift: (now + datetime.timedelta(hours=shift)).strftime("%H:%M")
        self.assertTrue(rules.applies_today({"ban_from": hour(-1), "ban_until": hour(1)}))
        self.assertFalse(rules.applies_today({"ban_from": hour(1), "ban_until": hour(2)}))
        note = {"keep_out": [], "no_commands": ["deploy"], "ban_from": "12:00"}
        self.assertIn("from 12:00", notes.check_text(note))

    # What the note-taker's answer becomes.
    def filed(self, **item):
        base = {"title": "Leave the cart alone", "type": "rule", "who": "Ana", "when": store.today(), "why": "x",
                "what": "x", "topics": [], "match": ["cart"], "keep_out": ["src/cart"]}
        written = notetaker.apply(self.project, {"notes": [dict(base, **item)], "raw": []}, [{"day": store.today()}],
                                  store.today())
        return notes.load(self.project)[written[0]]

    def test_the_model_must_say_whether_new_files_stay_free(self):
        self.assertIn("only_existing", notetaker.SCHEMA["properties"]["notes"]["items"]["required"])
        self.assertFalse(self.filed(only_existing=False).get("only_existing"))
        self.assertEqual(self.filed(only_existing=True).get("only_existing"), "yes")

    def test_a_flag_on_a_note_that_froze_nothing_does_not_narrow_a_later_freeze(self):
        self.filed(keep_out=[], only_existing=True)
        first = next(iter(notes.load(self.project)))
        note = self.filed(id=first, only_existing=False)
        self.assertEqual(note["keep_out"], ["src/cart"])
        self.assertFalse(note.get("only_existing"))

    def test_a_naming_style_after_the_word_key_is_not_a_secret(self):
        note = self.filed(title="API JSON is camelCase", what="The API hands out camelCase.", keep_out=[],
                          match=["api", "key", "camelCase", "PascalCase"])
        self.assertEqual(note["title"], "API JSON is camelCase")
        self.assertIn("camelCase", note["match"])
        self.assertEqual(redact.redact("API keys are camelCase from now on."),
                         ("API keys are camelCase from now on.", 0))
        # A password by that name, and a real value in the same places, still go.
        for text in ("The password is camelCase.", "DB_PASSWORD=PascalCase", "password:\ncamelCase\n",
                     "The key is camelCase9Xq2", "key\ncreatedBy7Qx\n", "API_KEY=zQ7camelcase"):
            self.assertNotEqual(redact.redact(text)[1], 0, text)

    def test_a_rule_is_credited_to_the_person_named_as_its_source(self):
        speaker = self.project.speaker()
        for why, who in (("Dmitri says the new valves are fine up to 30 minutes.", "Dmitri"),
                         ("Dmitri from the hardware side said the valves cope.", "Dmitri"),
                         ("Dmitri says it is fine, but we keep the old cap.", speaker),
                         ("Docker says the image is too big.", speaker),
                         ("Despite what Dmitri said, keep 20.", speaker),
                         ("Dmitri says 60 is fine. But we keep 20.", speaker),
                         ("The bed was flooded once.", speaker)):
            self.assertEqual(self.filed(who=speaker, why=why)["who"], who, why)
        self.assertEqual(self.filed(who="Ana", why="Dmitri says so.")["who"], "Ana")

    def test_an_end_that_is_a_merge_becomes_one_code_can_prove(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.git("branch", "feature/new-cart")
        note = self.filed(until_other="the new cart work is merged")
        self.assertEqual(note.get("until_branch"), "feature/new-cart")
        self.assertFalse(note.get("until_other"))

    def test_a_changed_decision_still_tells_the_old_reason(self):
        first = self.filed(title="Exports use semicolons", why="The Lyon spreadsheet needs them")
        notes.amend(self.project, first["id"], "Noted on the way.")
        note = self.filed(id=first["id"], title="Exports use commas", why="Everyone moved to Numbers")
        self.assertIn("because The Lyon spreadsheet needs them", note["body"])
        self.assertIn("Noted on the way.", note["body"])

    def test_a_rule_broken_before_is_stopped_the_next_time(self):
        self.filed(broken_before=True)
        self.assertEqual(self.decision(self.tool(command="rm src/cart/a.js")), "deny")

    def test_a_report_of_the_end_reaches_the_clash_check(self):
        note_id = self.rule(until_other="the auditors sign off")
        self.says("clash", {"items": [{"id": note_id, "verdict": "off"}]})
        self.assertIn("Plan changed", self.say("good news, the auditors signed this morning"))

    def test_a_request_that_cannot_keep_a_rule_is_to_end_on_a_question(self):
        note_id = self.rule()
        self.says("clash", {"items": [{"id": note_id, "verdict": "applies"}]})
        self.assertIn("end your reply with a direct question", self.say("fix the type in src/legacy/a.js"))

    def test_the_whole_note_arrives_with_the_message_it_applies_to(self):
        note_id = self.rule("Release with the wrapper", keep_out=[], no_commands=["publish"], match=["release"],
                            why="plain publish has no target", what="Run sh scripts/ship-wrapper.sh instead.")
        self.says("clash", {"items": [{"id": note_id, "verdict": "applies"}]})
        self.assertIn("ship-wrapper.sh", self.say("cut the release"))

    def test_a_note_follows_a_renamed_folder(self):
        self.file("src/shipping/parcel.js", "module.exports = 1;\n")
        self.commit("src")
        note_id = self.rule("Weights in src/shipping/ are whole decagrams", type="fact", keep_out=[],
                            folders=["src/shipping"], quote="weights in src/shipping/ are decagrams")
        self.git("mv", "src/shipping", "src/logistics")
        self.git("commit", "-qm", "rename")
        self.run_hook("session-start", source="startup")
        note = notes.load(self.project)[note_id]
        self.assertEqual(note["folders"], ["src/logistics"])
        self.assertIn("src/logistics", note["title"])
        self.assertIn("before the rename", note["body"])
        self.assertIn("> weights in src/shipping/", note["body"])

    # AGENTS.md.
    def test_agents_md_is_a_rule_file_when_claude_reads_it(self):
        self.file("AGENTS.md", "- Never edit `vendor/lib/` by hand.\n")
        call = {"file_path": self.file("vendor/lib/a.js"), "content": "y"}
        self.assertIn("AGENTS.md", self.context(self.tool("Write", **call)))
        self.file("CLAUDE.md", "- We like short names.\n")
        self.assertFalse(claudemd.reads_agents(self.project))
        self.say("Please don't always read AGENTS.md.")
        self.assertFalse(claudemd.reads_agents(self.project))
        self.assertIn("added `@AGENTS.md`", self.say("Always read AGENTS.md.", number=2))
        self.assertTrue(claudemd.reads_agents(self.project))
        self.assertIn("short names", pathlib.Path(self.root, "CLAUDE.md").read_text())

    # Forgetting.
    def test_forget_removes_the_note_and_every_working_copy(self):
        note_id = self.rule("The staging nickname is heron-4", type="fact", keep_out=[], match=["nickname"])
        notes.archive(self.project, note_id, store.today())
        self.say("what is the staging nickname heron-4", session_id="s0")
        self.says("forget", {"ids": [note_id], "several": False})
        told = self.say("Forget the staging nickname completely.")
        self.assertIn("deleted 1 note", told)
        self.work("grep -r heron-4 .")
        self.stop()
        left = [p for p in pathlib.Path(self.root).rglob("*") if p.is_file() and "heron-4" in p.read_text(errors="ignore")]
        self.assertEqual(left, [])

    def test_forget_asks_when_several_match_and_ignores_other_uses(self):
        first = self.rule("The staging nickname is heron-4", type="fact", keep_out=[], match=["nickname"])
        self.says("forget", {"ids": [first], "several": True})
        self.assertIn("nothing is deleted yet", self.say("forget the nickname"))
        self.assertIn(first, notes.load(self.project))
        os.unlink(os.path.join(self.fake, "forget.sent"))
        for text in ("Don't forget to run the tests.", "Forget it.", "forget about that."):
            self.say(text, number=3)
        self.assertFalse(os.path.exists(os.path.join(self.fake, "forget.sent")))


    def test_filing_goes_on_after_a_forget(self):
        note_id = self.rule("The staging nickname is heron-4", type="fact", keep_out=[], match=["nickname"])
        self.says("forget", {"ids": [note_id], "several": False})
        self.say("Forget the staging nickname.")
        self.stop()
        self.say("we use pnpm from now on", number=2)
        self.stop(2)
        self.assertFalse(self.project.read_session("s1").get("forgetting"))
        self.assertTrue(os.path.exists(os.path.join(self.fake, "notes.sent")))

    def test_forget_reaches_the_old_copy_of_a_merged_note(self):
        gone = self.rule("The staging nickname is heron-4", type="fact", keep_out=[], match=["nickname"])
        notes.archive(self.project, gone, store.today())
        notes.remove(self.project, gone)
        self.says("forget", {"ids": [f"archive/{gone}-{store.today()}"], "several": False})
        self.say("Forget the staging nickname.")
        self.assertEqual(list(pathlib.Path(self.root, "knowledge", "archive").glob("*.md")), [])

    def test_a_freeze_is_not_slipped_by_a_glob_or_a_restore_first(self):
        self.file("db/001.sql")
        self.commit("db")
        rules.mark(self.project, self.rule(keep_out=["db"], only_existing="yes"), add=("broken",))
        for command in ("rm db/*.sql", "git checkout -- db/001.sql && rm db/001.sql"):
            self.assertEqual(self.decision(self.tool(command=command)), "deny", command)

    def test_reading_a_script_or_cleaning_other_files_is_not_blocked(self):
        rules.mark(self.project, self.rule(), add=("broken",))
        self.file("src/legacy/a.js")
        self.file("scripts/gen.sh", "echo x > src/legacy/a.js\n")
        for command in ("cat scripts/gen.sh", "git add scripts/gen.sh", "bash -n scripts/gen.sh",
                        "find . -name '*.pyc' -exec rm {} +"):
            self.assertIsNone(self.decision(self.tool(command=command)), command)
        self.assertEqual(self.decision(self.tool(command="./scripts/gen.sh")), "deny")

    def test_a_chain_that_proves_itself_clears_its_record_and_quotes_do_not_hide_a_name(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.say("run the tests")
        for command in ("cd web && npm test", 'pytest -k "refund and not slow"'):
            for _ in range(3):
                self.fail_(command)
        self.work("cd web && npm test")
        self.assertNotIn("cd web && npm test", self.project.read_state("commands"))
        self.assertIn("failed here", self.say('run `pytest -k "refund and not slow"`', number=2))

    def test_editing_a_new_file_lifts_the_three_strikes(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.file("new_module.py", "a\n")
        self.say("run the tests")
        for _ in range(3):
            self.fail_("pytest")
        self.assertEqual(self.decision(self.tool(command="pytest")), "deny")
        self.file("new_module.py", "ab\n")
        self.assertIsNone(self.decision(self.tool(command="pytest")))

    # Ideas left open, and "the same again".
    IDEA = ("I've been wondering whether all money formatting should go through one helper, formatMoney in "
            "src/lib/money.js. Not sure yet.")

    def float_(self):
        self.says("notes", {"notes": [], "raw": [], "summary": "money"})
        self.say(self.IDEA)
        self.stop()
        self.assertEqual(len(ideas.load(self.project)), 1)
        self.assertEqual(notes.load(self.project), {})

    def test_an_idea_left_open_comes_back_only_when_pointed_at(self):
        self.float_()
        self.assertNotIn("formatMoney", self.say("Show the total on the money page.", session_id="s2"))
        for quiet in ("I have no idea why money formatting broke.", "The money formatting is odd, any idea?",
                      "I don't have the slightest idea about money formatting.", "The money box is floated left."):
            self.assertNotIn("formatMoney", self.say(quiet, session_id="s2b"), quiet)
        told = self.say("Remember my money-formatting idea? Yes, we're doing it that way.", session_id="s3")
        self.assertIn("formatMoney", told)
        self.assertIn("without deciding", told)
        self.says("notes", {"raw": [], "summary": "money", "notes": [{
            "title": "Format all money with formatMoney in src/lib/money.js", "type": "decision", "who": "Noor",
            "when": store.today(), "why": "tickets about the euro sign", "what": "Money formatting goes through it.",
            "topics": ["money"], "match": ["money", "euro"]}]})
        pathlib.Path(self.fake, "notes.sent").unlink()
        self.stop(session_id="s3")
        self.assertIn("Floated earlier", pathlib.Path(self.fake, "notes.sent").read_text())
        self.assertEqual(ideas.load(self.project), [])

    def test_an_idea_can_be_forgotten(self):
        self.float_()
        key = next(iter(ideas.listed(self.project)))
        self.says("forget", {"ids": [f"idea/{key}"], "several": False})
        self.assertIn("deleted", self.say("Forget the money formatting thought.", session_id="s2"))
        self.assertEqual(ideas.load(self.project), [])

    def test_forgetting_anything_drops_the_ideas_too(self):
        self.float_()
        forget.scrub(self.project)
        self.assertEqual(ideas.load(self.project), [])

    def test_an_idea_survives_a_note_that_only_shares_its_subject(self):
        ideas.keep(self.project, "Maybe the invoices report should group everything by customer region.", "Ana",
                   ago(0))
        line = ideas.pointed_at(self.project, "About my invoices idea, not yet.")
        self.assertEqual(len(line), 1)
        ideas.decided(self.project, line, ["The invoices report is always in UTC"])
        self.assertEqual(len(ideas.load(self.project)), 1)

    def test_a_secret_or_a_question_is_not_kept_as_an_idea(self):
        ideas.keep(self.project, "Maybe the staging server password = [withheld] should move into the vault soon.",
                   "Ana", ago(0))
        ideas.keep(self.project, "What if we cached the exchange rates for a whole day instead?", "Ana", ago(0))
        ideas.keep(self.project, "Maybe later then.", "Ana", ago(0))
        ideas.keep(self.project, "We could not reach the billing server from the office yesterday.", "Ana", ago(0))
        self.assertEqual(ideas.load(self.project), [])

    def test_the_same_again_names_the_commands_written_out_last_time(self):
        self.say("Please run sh scripts/lint.sh and python3 tests/run.py. Results?")
        self.work("sh scripts/lint.sh")
        self.work("python3 tests/run.py")
        told = self.say("Same three again, build, lint, tests. Results?", session_id="s2")
        self.assertIn("`sh scripts/lint.sh`, `python3 tests/run.py`", told)
        for quiet in ("Why did lint fail again?", "Don't run the lint again.", "The coffee machine broke again.",
                      "Lint is failing again.", "I'm seeing it again.", "Lint the file."):
            self.assertNotIn("wrote commands out", self.say(quiet, session_id="s3"), quiet)

    def test_the_same_again_leaves_out_what_is_hard_to_take_back(self):
        self.say("Run sh scripts/deploy.sh for the release.")
        self.work("sh scripts/deploy.sh")
        self.assertNotIn("wrote commands out", self.say("Deploy once more.", session_id="s2"))


if __name__ == "__main__":
    unittest.main()
