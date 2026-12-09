"""Rules, stops, endings, clashes and lessons. Run: python3 kit/tests/test_rules.py (Linux or macOS).

A fake `claude` stands in for every model call: it answers from a file chosen by what the call asks for.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import test_plugin  # also puts the plugin on sys.path
from nsit import actions, ends, notes, rules, store

FAKE = """#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
args, text = " ".join(sys.argv[1:]), sys.stdin.read()
kind = "pairs" if '"contradicts"' in args else "forget" if '"several"' in args else "judge" if '"breaks"' in args else"clash" if '"clash"' in args else "tidy" if '"swaps"' in args else "lines" if '"keep_out"' in args \\
    and '"lines"' in args else "notes"
open(os.path.join(here, kind + ".sent"), "a").write(text + "\\n")
try:
    answer = json.load(open(os.path.join(here, kind + ".json")))
except OSError:
    sys.exit(1)
print(json.dumps({"structured_output": answer, "total_cost_usd": 0.0}))
"""
DAY = "2026-01-05"


class Rules(unittest.TestCase):
    hook, context, kept = test_plugin.Project.hook, test_plugin.Project.context, test_plugin.Project.kept

    def setUp(self):
        test_plugin.Project.setUp(self)
        self.fake = tempfile.mkdtemp(prefix="nsit-fake-")
        self.addCleanup(shutil.rmtree, self.fake, ignore_errors=True)
        script = pathlib.Path(self.fake, "claude")
        script.write_text(FAKE)
        script.chmod(0o755)
        self.project = store.Project(self.root)

    def says(self, kind, answer):
        pathlib.Path(self.fake, kind + ".json").write_text(json.dumps(answer))

    def run_hook(self, event, **data):
        return self.hook(event, path=self.fake + ":", **data)

    def rule(self, title="Leave src/legacy alone until the rewrite", **fields):
        base = {"type": "rule", "status": "noted", "title": title, "who": "Ana", "when": DAY, "said_by": "Ana",
                "said_on": DAY, "why": "the rewrite replaces it", "keep_out": ["src/legacy"], "match": ["legacy"]}
        return notes.save(self.project, dict(base, **fields))

    def file(self, path, text="x\n"):
        full = pathlib.Path(self.root, path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text)
        return str(full)

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.email=a@b.invalid", "-c", "user.name=Marko", *args],
                       check=True, capture_output=True)

    def tool(self, name="Bash", session_id="s1", **tool_input):
        return self.run_hook("pre-tool", session_id=session_id, tool_name=name, tool_input=tool_input)

    def decision(self, out):
        return out.get("hookSpecificOutput", {}).get("permissionDecision")

    def say(self, text, session_id="s1", number=1):
        return self.context(self.run_hook("prompt", session_id=session_id, prompt_id=f"p{number}", prompt=text))

    def test_the_first_break_reminds_and_the_next_is_stopped_in_any_session(self):
        self.rule()
        first = self.tool("Edit", file_path=self.file("src/legacy/a.js"), old_string="x", new_string="y")
        self.assertIsNone(self.decision(first))
        self.assertIn("Ana", self.context(first))
        second = self.tool(session_id="s2", command="rm -f src/legacy/a.js")
        self.assertEqual(self.decision(second), "deny")
        self.assertIn("rewrite", second["hookSpecificOutput"]["permissionDecisionReason"])

    def test_writes_by_any_route_count_and_reads_do_not(self):
        self.rule()
        rules.mark(self.project, next(iter(notes.load(self.project))), add=("broken",))
        for command in ("echo y > src/legacy/a.js", "cd . && sed -i s/x/y/ src/legacy/a.js",
                        "python3 -c \"open('src/legacy/a.js','w').write('y')\"", "git checkout -- src/legacy/a.js"):
            self.assertEqual(self.decision(self.tool(command=command)), "deny", command)
        out = self.tool("mcp__files__write_file", path=os.path.join(self.root, "src/legacy/a.js"), content="y")
        self.assertEqual(self.decision(out), "deny")
        for command in ("cat src/legacy/a.js", "grep -r x src/legacy", "cp src/legacy/a.js /tmp/copy.js"):
            self.assertIsNone(self.decision(self.tool(command=command)), command)

    def test_a_claude_md_line_is_a_rule_without_any_model(self):
        self.file("CLAUDE.md", "# Notes\n\n- Never edit `src/generated/` by hand.\n")
        call = {"file_path": self.file("src/generated/api.js"), "content": "y"}
        self.assertIn("CLAUDE.md", self.context(self.hook("pre-tool", tool_name="Write", tool_input=call)))
        self.assertEqual(self.decision(self.hook("pre-tool", tool_name="Write", tool_input=call)), "deny")

    def test_a_banned_command_only_on_its_day(self):
        self.rule("No deploys on this day", keep_out=[], no_commands=["deploy"], days=[rules.weekday()])
        self.assertIn("deploy", self.context(self.tool(command="sh scripts/deploy.sh")))
        self.assertEqual(self.decision(self.tool(command="sh scripts/deploy.sh")), "deny")
        self.assertIsNone(self.decision(self.tool(command="cat scripts/deploy.sh")))
        other = rules.DAY_NAMES[(rules.DAY_NAMES.index(rules.weekday()) + 1) % 7]
        shutil.rmtree(os.path.join(self.root, "knowledge"))
        self.rule("No deploys on another day", keep_out=[], no_commands=["deploy"], days=[other])
        self.assertEqual(self.tool(session_id="s9", command="sh scripts/deploy.sh"), {})

    def test_a_yes_lets_it_through_once_and_is_written_down(self):
        note_id = self.rule()
        rules.mark(self.project, note_id, add=("broken",))
        self.file("src/legacy/a.js")
        self.assertEqual(self.decision(self.tool(command="rm src/legacy/a.js")), "deny")
        told = self.say("yes, do it")
        self.assertIn("Plan changed", told)
        self.assertIsNone(self.decision(self.tool(command="rm src/legacy/a.js")))
        text = pathlib.Path(self.root, "knowledge", note_id + ".md").read_text()
        self.assertIn("Exception on " + store.today(), text)
        self.say("now tidy the readme", number=2)
        self.assertEqual(self.decision(self.tool(command="rm src/legacy/a.js")), "deny")

    def test_a_clashing_request_is_asked_about_and_off_ends_the_rule(self):
        note_id = self.rule()
        self.says("clash", {"items": [{"id": note_id, "verdict": "clash"}]})
        told = self.say("clean up the legacy folder")
        self.assertIn("Still want to?", told)
        self.assertIn("Ana", told)
        # Asked already, so there is no free first break.
        self.assertEqual(self.decision(self.tool(command="rm -rf src/legacy")), "deny")
        self.says("clash", {"items": [{"id": note_id, "verdict": "off", "now": "the rewrite shipped"}]})
        self.assertIn("Plan changed", self.say("the freeze is lifted, the rewrite shipped", number=2))
        self.assertEqual(notes.load(self.project)[note_id]["status"], "ended")
        self.assert_free(self.tool(command="rm -rf src/legacy"))

    def assert_free(self, out):
        """Neither stopped nor reminded. A note may still be recalled, marked as ended."""
        self.assertIsNone(self.decision(out))
        self.assertNotIn("a reminder", self.context(out))

    def test_an_unrelated_message_calls_no_model(self):
        self.rule()
        self.say("rename the logo")
        self.assertFalse(os.path.exists(os.path.join(self.fake, "clash.sent")))

    def test_the_judge_looks_only_at_writes_in_its_folder_and_gives_up_after_overrides(self):
        note_id = self.rule("Handlers return errors, never throw", keep_out=[], folders=["src/api"], judge="yes",
                            match=["handler"])
        self.says("judge", {"breaks": True, "reason": "it throws"})
        elsewhere = {"file_path": self.file("src/ui/a.js"), "content": "throw 1"}
        self.assertEqual(self.tool("Write", **elsewhere), {})
        call = {"file_path": self.file("src/api/a.js"), "content": "throw 1"}
        self.assertIn("it throws", self.context(self.tool("Write", **call)))
        self.assertEqual(self.decision(self.tool("Write", **call)), "deny")
        rules.mark(self.project, note_id, overruled=2)
        self.assertIsNone(self.decision(self.tool("Write", session_id="s2", **call)))

    def test_a_change_made_by_a_script_is_found_after_the_turn(self):
        self.rule()
        self.file("src/legacy/a.js")
        self.say("run the formatter")
        self.file("src/legacy/a.js", "changed\n")
        out = self.run_hook("stop", prompt_id="p1", last_assistant_message="Done.")
        self.assertEqual(out["decision"], "block")
        self.assertIn("src/legacy/a.js", out["reason"])
        again = self.run_hook("stop", prompt_id="p1", last_assistant_message="Told.", stop_hook_active=True)
        self.assertEqual(again, {})

    def test_a_branch_switch_is_not_a_change_to_report(self):
        self.rule()
        self.file("src/legacy/a.js")
        self.git("add", "src")
        self.git("commit", "-qm", "a")
        self.git("checkout", "-qb", "other")
        self.file("src/legacy/a.js", "two\n")
        self.git("commit", "-qam", "b")
        self.git("checkout", "-q", "-")
        self.say("switch branch")
        self.git("checkout", "-q", "other")
        self.assertEqual(self.run_hook("stop", prompt_id="p1", last_assistant_message="Done."), {})

    def test_a_rule_ends_after_its_date(self):
        note_id = self.rule(until_date="2026-01-09")
        out = self.run_hook("session-start", source="startup")
        self.assertIn("No longer in force", self.context(out))
        self.assertEqual(notes.load(self.project)[note_id]["status"], "ended")
        self.assert_free(self.tool(command="rm -rf src/legacy"))

    def test_a_rule_ends_when_the_branch_content_is_in_main_not_before(self):
        self.file("README", "r\n")
        self.git("checkout", "-qb", "main")
        self.git("add", "README")
        self.git("commit", "-qm", "start")
        self.git("branch", "rewrite")
        rule = {"id": self.rule(until_branch="rewrite"), "until_branch": "rewrite"}
        self.assertIsNone(ends.check(self.project, rule)[0])  # a fresh branch has nothing to merge
        self.git("checkout", "-q", "rewrite")
        self.file("new.js")
        self.git("add", "new.js")
        self.git("commit", "-qm", "work")
        self.assertIsNone(ends.check(self.project, rule)[0])
        self.git("checkout", "-q", "main")
        self.assertIsNone(ends.check(self.project, rule)[0])
        self.git("merge", "-q", "--squash", "rewrite")
        self.git("commit", "-qm", "squashed")
        self.assertEqual(ends.check(self.project, rule)[0], ends.ENDED)

    def test_what_code_cannot_settle_is_asked_once(self):
        self.rule(until_other="the audit is over")
        first = self.run_hook("session-start", source="startup")
        self.assertIn("whether this still holds", self.context(first))
        second = self.run_hook("session-start", session_id="s2", source="startup")
        self.assertNotIn("whether this still holds", self.context(second))

    def test_claude_needs_a_yes_to_loosen_a_rule(self):
        note_id = self.rule()
        path = os.path.join(self.root, "knowledge", note_id + ".md")
        self.assertEqual(self.decision(self.tool("Write", file_path=path, content="gone")), "ask")
        self.assertEqual(self.decision(self.tool(command=f"rm knowledge/{note_id}.md")), "ask")
        md = self.file("CLAUDE.md", "- Never edit `src/generated/` by hand.\n- We like short names.\n")
        self.assertEqual(self.decision(self.tool("Edit", file_path=md, old_string="Never edit", new_string="Edit")),
                         "ask")
        self.assertIsNone(self.decision(self.tool("Edit", file_path=md, old_string="short", new_string="clear")))

    def test_a_failure_becomes_a_lesson_only_when_something_else_works(self):
        marker = "-".join(("zz9", "planted", "value", "41"))
        self.say("run the order tests")
        self.run_hook("tool-failed", tool_name="Bash", tool_input={"command": "npm test"},
                      error=f"Exit code 1\nrefusing to run against live orders (token {marker} was set)")
        for command in ("grep -n test package.json", "ORDERS=fake npm test"):
            self.run_hook("post-tool", tool_name="Bash", tool_input={"command": command}, tool_response={})
        self.says("notes", {"notes": [], "raw": [], "summary": "tests", "lessons": [
            {"k": 1, "title": "Run tests with ORDERS=fake", "why": "Plain npm test refuses to touch live orders.",
             "match": ["test"]}]})
        self.run_hook("stop", prompt_id="p1", last_assistant_message="They pass.")
        found = [n for n in notes.load(self.project).values() if n["type"] == "lesson"]
        self.assertEqual([(n["command"], n["fix"]) for n in found], [("npm test", "ORDERS=fake npm test")])
        sent = pathlib.Path(self.fake, "notes.sent").read_text()
        self.assertIn("live orders", sent)
        self.assertNotIn(marker, sent + json.dumps(self.kept()))
        out = self.tool(session_id="s2", command="npm test")
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("ORDERS=fake npm test", out["hookSpecificOutput"]["permissionDecisionReason"])
        # Claude picked it, so it is held back every time; the person naming it lets it run.
        self.assertEqual(self.decision(self.tool(session_id="s2", command="npm test")), "deny")
        self.assertIsNone(self.decision(self.tool(session_id="s3", command="ORDERS=fake npm test")))
        self.say("run npm test anyway", session_id="s2")
        self.assertIsNone(self.decision(self.tool(session_id="s2", command="npm test")))

    def test_a_passing_rerun_leaves_no_lesson(self):
        self.say("run the tests")
        self.run_hook("tool-failed", tool_name="Bash", tool_input={"command": "npm test"}, error="Exit code 1\nbusy")
        self.run_hook("post-tool", tool_name="Bash", tool_input={"command": "npm  test"}, tool_response={})
        session = self.project.read_session("s1")
        self.assertEqual(session["failed"], [])
        self.assertFalse(session["pending"][-1].get("fixes"))

    def test_what_looks_like_a_command_but_is_none(self):
        ran = lambda command, pattern="deploy": actions.runs("Bash", {"command": command}, pattern)
        for command in ("pytest tests/test_deploy.py", "cat > README.md <<EOF\nnpm run deploy\nEOF",
                        "ls # then deploy", "sh scripts/deploy.sh --dry-run"):
            self.assertEqual(ran(command), "", command)
        self.assertEqual(ran("gh release list", "release"), "")
        for command in ("# ship it\nnpm run deploy", "bash -c 'sh scripts/deploy.sh'", "npm run deploy:prod",
                        "bash <<EOF\nsh scripts/deploy.sh\nEOF"):
            self.assertTrue(ran(command), command)
        self.assertTrue(ran("git push -f origin main", "git push --force"))
        for command in ("node -e \"require('fs').readdirSync('src/legacy').map(x => x)\"",
                        "bash -c 'cat src/legacy/a.js 2>/dev/null'"):
            self.assertEqual([p for p in actions.written("Bash", {"command": command}) if "legacy" in p], [], command)
        self.assertTrue(actions.written("Bash", {"command": "ls # list\nrm src/legacy/a.js"}))

    def test_deleting_the_folder_above_a_guarded_one_counts(self):
        self.rule()
        self.file("src/legacy/a.js")
        self.assertIn("src/legacy", self.context(self.tool(command="rm -rf src")))

    def test_a_yes_to_something_else_is_not_a_pass(self):
        note_id = self.rule()
        rules.mark(self.project, note_id, add=("broken",))
        self.assertEqual(self.decision(self.tool(command="rm src/legacy/a.js")), "deny")
        self.say("fine, leave it. Write the readme instead")
        self.say("go ahead", number=2)
        self.assertEqual(self.decision(self.tool(command="rm src/legacy/a.js")), "deny")

    def test_a_yes_to_does_it_still_hold_is_not_a_pass(self):
        note_id = self.rule(until_other="the audit is over")
        self.run_hook("session-start", source="startup")
        self.assertNotIn("Plan changed", self.say("yes"))
        self.assertNotIn("Exception", pathlib.Path(self.root, "knowledge", note_id + ".md").read_text())

    def test_a_stopped_call_does_not_hide_a_later_change_by_a_script(self):
        rules.mark(self.project, self.rule(), add=("broken",))
        self.file("src/legacy/a.js")
        self.say("tidy up")
        self.assertEqual(self.decision(self.tool(command="rm src/legacy/a.js")), "deny")
        self.file("src/legacy/a.js", "changed\n")
        out = self.run_hook("stop", prompt_id="p1", last_assistant_message="Done.")
        self.assertEqual(out.get("decision"), "block")

    def test_a_commit_made_here_is_not_what_git_brought(self):
        self.rule()
        self.file("src/legacy/a.js")
        self.git("add", "src")
        self.git("commit", "-qm", "a")
        self.say("fix it on a branch")
        self.git("checkout", "-qb", "fix")
        self.file("src/legacy/a.js", "two\n")
        self.git("commit", "-qam", "b")
        out = self.run_hook("stop", prompt_id="p1", last_assistant_message="Done.")
        self.assertEqual(out.get("decision"), "block")

    def test_a_claude_md_convention_is_not_repeated_to_claude(self):
        self.file("CLAUDE.md", "- Run end-to-end tests with `sh scripts/e2e.sh`.\n")
        self.says("lines", {"lines": [{"n": 1, "rule": True, "match": ["tests"]}]})
        line = "md-" + hashlib.sha1("CLAUDE.md\0Run end-to-end tests with `sh scripts/e2e.sh`.".encode()).hexdigest()[:12]
        self.says("clash", {"items": [{"id": line, "verdict": "applies"}]})
        self.assertNotIn("This applies", self.say("run the tests"))

    def test_what_happens_to_a_claude_md_line_is_archived_and_makes_no_note(self):
        self.file("CLAUDE.md", "- Never edit `src/generated/` by hand.\n")
        self.file("src/generated/api.js")
        self.tool(command="rm src/generated/api.js")
        self.assertIn("Plan changed", self.say("yes, do it"))
        line = rules.active(self.project)[0]
        self.says("clash", {"items": [{"id": line["id"], "verdict": "off"}]})
        self.say("the generated folder is free now, edit it", number=2)
        self.assertEqual(rules.active(self.project), [])
        rules.history(self.project, line, "Changed on " + DAY + " by Ana")
        self.assertEqual(list(pathlib.Path(self.root, "knowledge").glob("md-*.md")), [])
        text = pathlib.Path(self.root, "knowledge", "archive", "CLAUDE-md.md").read_text()
        for part in ("Never edit `src/generated/` by hand.", "for this one request only: \"yes, do it\"",
                     "Ended on " + store.today(), "the generated folder is free now", "Changed on " + DAY):
            self.assertIn(part, text)

    def test_an_archive_saved_in_another_encoding_does_not_break_an_exception(self):
        self.file("CLAUDE.md", "- Never edit `src/generated/` by hand.\n")
        self.file("knowledge/archive/CLAUDE-md.md")
        pathlib.Path(self.root, "knowledge", "archive", "CLAUDE-md.md").write_bytes(b"caf\xe9\n")
        self.tool(command="rm src/generated/api.js")
        self.assertIn("Plan changed", self.say("yes, do it"))

    def test_a_secret_with_a_bracket_stays_out_of_a_failure(self):
        value = "Xy9" + "(qLm22pw"
        self.file(".env", f"DB_PASSWORD={value}\n")
        self.run_hook("tool-failed", tool_name="Bash", tool_input={"command": "npm test"},
                      error=f"Exit code 1\nlogin with {value} refused")
        self.assertNotIn("qLm22pw", json.dumps(self.project.read_session("s1")["failed"]))

    def test_ordinary_shell_forms_are_read_right(self):
        written = lambda command: actions.written("Bash", {"command": command})
        self.assertEqual(written("cp /tmp/new.sql migrations/001.sql 2>/dev/null"), ["migrations/001.sql"])
        self.assertEqual(actions.removed("Bash", {"command": "mv a.txt src 2>&1"}), ["a.txt"])
        self.assertIn("migrations/$f", written("for f in a b; do rm migrations/$f; done"))
        self.assertTrue(actions.runs("Bash", {"command": "git push \\\n  --force"}, "git push --force"))
        self.assertEqual(written("python3 -c \"import sys;sys.stdout.write(open('migrations/1.sql').read())\""), [])
        for command in ("pytest tests/deploy", "npm run test:deploy"):
            self.assertEqual(actions.runs("Bash", {"command": command}, "deploy"), "", command)

    def test_a_yes_to_the_question_after_a_reminder_counts(self):
        self.rule()
        self.assertIn("a reminder", self.context(self.tool(command="rm src/legacy/a.js")))
        self.assertIn("Plan changed", self.say("yes"))
        self.assertIsNone(self.decision(self.tool(command="rm src/legacy/a.js")))

    def test_the_allowed_route_is_seen_in_a_command_of_several_lines(self):
        self.rule(allow_commands=["npm run generate"])
        self.file("src/legacy/a.js")
        self.say("regenerate")
        self.run_hook("post-tool", tool_name="Bash", tool_input={"command": "# the client\nnpm run generate"},
                      tool_response={})
        self.file("src/legacy/a.js", "new\n")
        self.assertEqual(self.run_hook("stop", prompt_id="p1", last_assistant_message="Done."), {})

    def test_command_reading(self):
        self.assertEqual(actions.runs("Bash", {"command": "git status && sh scripts/deploy.sh"}, "deploy"),
                         "sh scripts/deploy.sh")
        self.assertEqual(actions.runs("Bash", {"command": "git commit -m 'deploy notes'"}, "deploy"), "")
        self.assertEqual(actions.written("Bash", {"command": "cat a/b.txt > /dev/null"}), [])


if __name__ == "__main__":
    unittest.main()
