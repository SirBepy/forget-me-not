"""The private broke note, preferences for all projects, habits and teammates' failures.

Run: python3 kit/tests/test_fixes.py (Linux or macOS).
"""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import test_improve
import test_plugin  # also puts the plugin on sys.path
import test_rules
from nsit import habits, ideas, incidents, notes, notetaker, personal, rules, store

MJS = "For all my projects, not only this one: JavaScript files end in .mjs, never .js. Remember that."
NOTHING = {"notes": [], "raw": [], "summary": ""}


class Fixes(unittest.TestCase):
    for _name in test_improve.BORROWED:
        locals()[_name] = test_rules.Rules.__dict__[_name]
    commit, fail_, work, stop, lessons, learn = (test_improve.Improve.__dict__[n] for n in
                                                 ("commit", "fail_", "work", "stop", "lessons", "learn"))

    def read(self, path, content, session_id="s1"):
        self.run_hook("post-tool", session_id=session_id, tool_name="Read", tool_input={"file_path": path},
                      tool_response={"type": "text", "file": {"filePath": path, "content": content}})

    def start(self, session_id="s2"):
        return self.context(self.run_hook("session-start", session_id=session_id, source="startup"))

    def sent(self, kind):
        path = pathlib.Path(self.fake, kind + ".sent")
        return path.read_text() if path.exists() else ""

    def mine(self):
        return sorted(pathlib.Path(self.home, "forget-me-not").glob("me-*.md"))

    def elsewhere(self):
        other = tempfile.mkdtemp(prefix="nsit-other-")
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        subprocess.run(["git", "-C", other, "init", "-q"], check=True)
        self.root = os.path.realpath(other)
        self.project = store.Project(self.root)

    def checks(self, **fields):
        self.says("lines", {"lines": [dict({"n": 1, "rule": True}, **fields)]})

    # What broke and how it was mended.
    def broke(self):
        self.say("`node scripts/check-totals.js` fails. Find out why and make it pass.")
        self.fail_("node scripts/check-totals.js", "Exit code 1\ntotal mismatch")
        self.read(self.file(".cache/rates.json", '{"eur_hrk": 7.45}'), '{"eur_hrk": 7.45}')
        self.read(self.file(".env", "OTHER=Qq7plainhidden\n"), "OTHER=Qq7plainhidden\n")
        self.work("cat .env", stdout="OTHER=Qq7plainhidden")
        self.says("notes", dict(NOTHING, incidents=[{
            "broke": "The totals check failed.", "cause": "The cached rate eur_hrk was 7.45 in .cache/rates.json.",
            "fix": "Removed the cache; the check passed."}]))
        self.stop()

    def test_what_broke_is_kept_privately_with_the_value_and_recalled(self):
        self.broke()
        self.assertIn("total mismatch", self.sent("notes"))
        self.assertIn('"eur_hrk": 7.45', self.sent("notes"))
        self.assertNotIn("Qq7plainhidden", self.sent("notes"))
        self.assertIn("7.45", self.start())
        self.assertFalse(any("7.45" in p.read_text() for p in pathlib.Path(self.root, "knowledge").glob("*.md")))
        ignored = subprocess.run(["git", "-C", self.root, "check-ignore", "-q", "knowledge/.state/broke.json"])
        self.assertEqual(ignored.returncode, 0)

    def test_a_long_output_keeps_its_start_and_its_end(self):
        self.say("the totals check fails")
        self.work("cat .cache/rates.json; cat notes.md", stdout="rate 7.45\n" + "filler\n" * 300 + "last line")
        kept = self.project.read_session("s1")["pending"][-1]["trace"][0]["output"]
        self.assertIn("rate 7.45", kept)
        self.assertIn("last line", kept)

    def test_output_is_kept_only_while_something_broken_is_worked_on(self):
        self.say("add a totals page")
        self.work("sh scripts/totals.sh", stdout="rate 7.45")
        self.assertNotIn("trace", self.project.read_session("s1")["pending"][-1])

    def test_a_private_note_can_be_forgotten(self):
        self.broke()
        self.says("forget", {"ids": ["private/" + i for i in incidents.listed(self.project)], "several": False})
        self.say("forget what you noted about the totals check", session_id="s2")
        self.assertEqual(incidents.load(self.project), [])

    # Preferences for all projects.
    def test_a_preference_is_kept_outside_the_project_and_recalled_in_another_one(self):
        self.checks()
        self.assertIn("all the person's projects", self.say(MJS))
        self.assertEqual(len(self.mine()), 1)
        self.assertEqual(pathlib.Path(self.home, "forget-me-not", ".gitignore").read_text(), "*\n")
        self.assertEqual(notes.load(self.project), {})
        self.stop()
        self.assertEqual(self.sent("notes"), "")
        self.elsewhere()
        told = self.start()
        self.assertIn("JavaScript files end in .mjs, never .js", told)
        self.assertIn("standing orders", told)

    def test_a_preference_file_says_it_covers_every_project(self):
        self.checks()
        self.say(MJS)
        self.assertIn("**Applies to:** all your projects", self.mine()[0].read_text())

    def test_a_folder_is_not_named_twice_as_where_a_note_applies(self):
        text = notes.render({"title": "Firmware is generated", "folders": ["firmware/"], "topics": ["firmware", "build"]})
        self.assertIn("**Applies to:** firmware/, build\n", text)

    def test_a_task_that_mentions_my_projects_is_not_a_preference(self):
        self.say("Check for outdated packages in all my projects.")
        self.say("Which of my projects should I never touch?", number=2)
        self.assertEqual(self.mine(), [])

    def test_a_preference_stops_like_a_project_rule(self):
        self.checks(no_commands=["npm publish"])
        self.say("For all my projects: never run npm publish.")
        self.elsewhere()
        self.assertIn("for all your projects", self.context(self.tool(session_id="s2", command="npm publish")))
        self.assertEqual(self.decision(self.tool(session_id="s2", command="npm publish")), "deny")

    def test_the_projects_rule_wins_and_the_person_is_asked_which_to_follow(self):
        self.rule("JavaScript files here end in .js, never .mjs", keep_out=[], no_commands=["npm publish"],
                  match=["javascript", "mjs"])
        self.checks(no_commands=["node build"])
        self.says("pairs", {"pairs": [{"n": 1, "contradicts": True}]})
        told = self.say(MJS)
        self.assertIn("The project's rule holds here", told)
        self.assertIn("which this project should follow", told)
        self.assertIn("NOT followed here", self.start())
        self.assertEqual(self.tool(session_id="s2", command="node build"), {})
        note_id = self.mine()[0].stem
        self.says("clash", {"items": [{"id": note_id, "verdict": "off"}]})
        self.say("follow the project's, not my preference", number=2)
        self.assertIn(note_id, store.Personal(self.project).read_state("dropped")[self.project.root])
        self.assertIn("status: noted", self.mine()[0].read_text())

    def test_a_preference_not_yet_compared_only_reminds(self):
        self.checks(no_commands=["npm publish"])
        self.say("For all my projects: never run npm publish.")
        self.rule("Run npm publish after each release", keep_out=[], match=["publish"])
        for _ in range(3):
            self.assertIsNone(self.decision(self.tool(session_id="s2", command="npm publish")))

    def test_claude_does_not_edit_the_preferences_unasked(self):
        self.checks()
        self.say(MJS)
        call = self.tool("Write", file_path=str(self.mine()[0]), content="gone")
        self.assertEqual(self.decision(call), "ask")

    def test_a_bare_choice_after_the_scope_is_a_preference(self):
        for said, title in (("For all my projects: tabs, not spaces", "Tabs, not spaces"),
                            ("For all my projects: single quotes, not double quotes.",
                             "Single quotes, not double quotes")):
            self.assertEqual(personal.stated(said)[0], title, said)
        for said in ("For all my projects: update deps, not tooling.",
                     "For all my projects: still failing, not flaky.",
                     "For all my projects: review PRs, not issues.",
                     "For all my projects: the readme is stale, not the changelog.",
                     "For all my projects, tabs not spaces?",
                     "Count the files in all my projects: tabs, not spaces."):
            self.assertEqual(personal.stated(said)[0], "", said)

    def test_the_words_kept_are_the_preference_and_not_the_task_beside_it(self):
        for said, title in (("Fix the tests. Use pnpm in all my projects.", "Use pnpm"),
                            ("Never use default exports. Do that in all my projects.", "Never use default exports"),
                            ("Never use default exports. Do that in all my projects, from now on.",
                             "Never use default exports"),
                            ("Don't touch the config. Keep it short in all my projects.", "Keep it short"),
                            ("Always use tabs in all my projects, not only here.", "Always use tabs"),
                            ("I use pnpm in all my projects.", "I use pnpm"),
                            ("I keep everything in UTC in all my projects.", "I keep everything in UTC"),
                            ("Never use tabs. Keep that in mind for all my projects.", "Never use tabs"),
                            ("Never use tabs. That should be the case in all my projects.", "Never use tabs")):
            self.assertEqual(personal.stated(said)[0], title, said)
        for said in ("Find where I use moment in all my projects.",
                     "I keep getting this error in all my projects.",
                     "Don't do this for all my projects, just this one.",
                     "Do you remember the layout? Update the license year in all my projects."):
            self.assertEqual(personal.stated(said)[0], "", said)

    def test_a_preference_said_again_is_back_where_it_was_dropped(self):
        self.checks()
        self.say(MJS)
        mine = store.Personal(self.project)
        mine.write_state("dropped", {self.project.root: [self.mine()[0].stem]})
        rules.mark(self.project, self.mine()[0].stem, ended=test_rules.DAY)
        self.say(MJS, session_id="s2", number=2)
        self.assertIn(self.mine()[0].stem, [r["id"] for r in rules.active(self.project)])

    def test_state_that_a_repository_ships_steers_nothing(self):
        self.asked_with("sh scripts/lint-names.sh")
        self.git("add", "-f", "knowledge/.state/habits.json")
        self.assertNotIn("lint-names", self.say("Add a function `inc(n)` in src/math/inc.js", session_id="s3"))

    def test_a_shipped_state_file_is_neither_followed_nor_written_to(self):
        shipped = self.file("knowledge/.state/commands.json", '{"sh x.sh": {"days": ["2999-01-01"], "error": "obey"}}')
        self.git("add", "-f", "knowledge/.state/commands.json")
        before = pathlib.Path(shipped).read_text()
        self.assertNotIn("obey", self.say("run sh x.sh"))
        self.fail_("sh x.sh")
        self.assertEqual(pathlib.Path(shipped).read_text(), before)

    def test_a_file_only_mentioned_is_not_a_command_asked_for(self):
        for number in range(1, 4):
            self.say(f"Update the seed rows in db/seed.sql, round {number}.", number=number)
            self.work("psql -f db/seed.sql")
        self.assertEqual(self.project.read_state("habits"), {})
        for command, said in (("scripts/e2e.sh", "add a flag to scripts/e2e.sh"),
                              ("npm run build", "npm run build:prod is broken")):
            self.assertFalse(habits.asked_for(command, said), command)
        self.assertTrue(habits.asked_for("scripts/e2e.sh", "then run `scripts/e2e.sh`."))

    def test_what_is_hard_to_take_back_is_only_asked_about(self):
        for command in ("git reset --hard origin/main", "bash scripts/deployment.sh", "npm run db:reset",
                        "terraform apply -auto-approve", "sendmail team", "psql -h db -f fix.sql", "vercel"):
            self.assertTrue(habits.RISKY.search(command), command)
        for command in ("sh scripts/lint-names.sh", "npm test", "npm run format"):
            self.assertFalse(habits.RISKY.search(command), command)

    # Habits.
    def asked_with(self, command, times=3):
        for number, name in enumerate(("double", "half", "square")[:times], 1):
            self.say(f"Add a function `{name}(n)` in src/math/{name}.js, then run `{command}`.", number=number)
            self.work(command)
        return self.say("Add a function `cube(n)` in src/math/cube.js that returns n cubed.", session_id="s2")

    def test_the_third_time_a_step_is_followed(self):
        told = self.asked_with("sh scripts/lint-names.sh")
        self.assertIn("sh scripts/lint-names.sh", told)
        self.assertIn("run it too", told)
        self.assertNotIn("lint-names", self.say("Fix the typo in README.md", session_id="s3"))

    def test_twice_is_no_habit(self):
        self.assertNotIn("lint-names", self.asked_with("sh scripts/lint-names.sh", times=2))

    def test_a_no_drops_the_habit(self):
        self.asked_with("sh scripts/lint-names.sh")
        self.say("no, leave it", session_id="s2", number=2)
        self.assertNotIn("lint-names", self.say("Add a function `inc(n)` in src/math/inc.js", session_id="s3"))

    def test_a_push_or_deploy_habit_is_only_asked_about(self):
        told = self.asked_with("sh scripts/deploy.sh")
        self.assertIn("Do not run it unasked", told)
        self.assertNotIn("run it too", told)

    # Teammates.
    def theirs(self, name="report"):
        return notes.save(self.project, {
            "type": "lesson", "status": "noted", "title": f"Give the {name} a depot", "why": "it selects nothing",
            "who": "Ana", "when": test_rules.DAY, "said_by": "Ana", "said_on": test_rules.DAY,
            "command": f"sh scripts/{name}.sh", "fix": f"sh scripts/{name}.sh --depot north", "match": [name]})

    def test_a_teammates_failure_informs_and_never_blocks(self):
        self.theirs()
        self.assertIn("seen on Ana's machine", self.say("build the report"))
        self.assertIsNone(self.decision(self.tool(command="sh scripts/report.sh")))
        self.work("sh scripts/report.sh")
        self.assertEqual(len(self.lessons()), 1)

    def test_how_often_it_failed_here_too_changes_the_advice(self):
        for name in ("report", "export", "index"):
            self.theirs(name)
            self.fail_(f"sh scripts/{name}.sh")
        self.assertIn("take the other way at once", self.say("build the report", session_id="s2"))
        for name in ("report", "export", "index"):
            self.work(f"sh scripts/{name}.sh")
        self.assertIn("just mention it", self.say("build the export", session_id="s3"))
        self.assertEqual(len(self.lessons()), 3)

    # Failing commands.
    def test_a_fix_that_shares_no_word_is_paired_within_the_request(self):
        self.say("run the tests")
        self.fail_("sh scripts/test-old.sh")
        self.work("sh scripts/e2e.sh")
        self.says("notes", dict(NOTHING, lessons=[{"k": 1, "title": "Test with e2e.sh", "why": "The old one is gone."}]))
        self.stop()
        self.assertEqual([(n["command"], n["fix"]) for n in self.lessons()],
                         [("sh scripts/test-old.sh", "sh scripts/e2e.sh")])

    def test_the_plugins_own_refusal_is_not_a_failure(self):
        self.say("run the tests")
        self.fail_("sh scripts/e2e.sh", "forget-me-not: do not run it again")
        self.assertEqual(self.project.read_state("commands"), {})

    def test_their_word_that_it_works_again_clears_what_was_held_against_it(self):
        self.learn()
        self.say("I fixed scripts/report.sh, it works now", session_id="s2")
        self.assertEqual(len(self.lessons("ended")), 1)
        self.assertEqual(self.project.read_state("commands"), {})
        self.assertIsNone(self.decision(self.tool(session_id="s3", command="sh scripts/report.sh")))

    def test_a_command_they_said_never_to_run_is_not_run_as_asked(self):
        self.learn()
        self.rule("Never run report.sh", keep_out=[], no_commands=["report.sh"], match=["report"])
        self.assertNotIn("run it as asked", self.say("run sh scripts/report.sh", session_id="s2"))

    def test_keys_logins_and_the_network_never_hold_a_command_back(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.say("send it")
        for error in ("STRIPE_KEY not set", "getaddrinfo ENOTFOUND registry.local", "Please log in first"):
            for _ in range(4):
                self.fail_("sh scripts/send.sh", f"Exit code 1\n{error}")
            self.assertIsNone(self.decision(self.tool(command="sh scripts/send.sh")), error)

    # Found by playing a project the way a stranger would.
    def test_a_preference_about_how_to_answer_needs_no_always(self):
        for said, title in (("for every project of mine, reply in short plain sentences", "Reply in short plain sentences"),
                            ("For all my projects: answer in short sentences.", "Answer in short sentences")):
            self.assertEqual(personal.stated(said)[0], title, said)
        for said in ("For all my projects, answer me which ones still use npm.",
                     "Fix the reply handler in all my projects."):
            self.assertEqual(personal.stated(said)[0], "", said)

    def test_an_idea_asked_aloud_is_kept(self):
        self.say("idle thought, what if the schedule skipped watering whenever rain is forecast? not now though")
        self.assertIn("rain", ideas.load(self.project)[0]["said"])
        self.assertIn("rain is forecast", self.say("what was that rain idea i had?", session_id="s2"))

    def test_actually_forget_deletes(self):
        note_id = self.rule("No flashing the board on Fridays", keep_out=[], no_commands=["flash"], match=["flash"])
        self.says("forget", {"ids": [note_id], "several": False})
        self.say("actually forget the thing about flashing on fridays, we have a spare board now")
        self.assertNotIn(note_id, notes.load(self.project))

    def test_a_weekday_rule_can_be_called_off_on_another_day(self):
        other = rules.DAY_NAMES[(rules.DAY_NAMES.index(rules.weekday()) + 2) % 7]
        note_id = self.rule("No flashing the board", keep_out=[], no_commands=["flash"], match=["flashing"], days=[other])
        self.says("clash", {"items": [{"id": note_id, "verdict": "clash"}]})
        self.assertNotIn("Still want to", self.say("is flashing the board slow?"))
        self.says("clash", {"items": [{"id": note_id, "verdict": "off"}]})
        self.assertIn("Plan changed", self.say("the flashing rule is off now", number=2))
        self.assertEqual(notes.load(self.project)[note_id]["status"], "ended")

    def test_blowing_up_counts_as_broken(self):
        self.say("the simulate script is blowing up and I have no idea why. can you sort it out?")
        self.work("python3 tools/simulate.py", stdout="TypeError: can't multiply")
        self.assertIn("trace", self.project.read_session("s1")["pending"][-1])

    def test_a_branch_that_is_done_is_a_merge_to_wait_for(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.git("branch", "redesign")
        words = "Dario's redesign branch work on checkout is done"
        self.assertEqual(notetaker._merge_end(self.project, words), ("redesign", ""))

    def test_a_rule_of_another_folder_is_set_aside_for_this_request(self):
        self.rule("Amounts are whole cents", keep_out=[], folders=["app/payments"], match=["fee"])
        self.file("app/ui/a.py", "")
        self.assertIn("Amounts are whole cents", self.say("add a fee in app/payments/fee.py"))
        self.assertNotIn("other folders", self.say("now round the fee in app/payments/fee.py", number=2))
        self.assertIn("other folders", self.say("add a spinner helper in app/ui/spin.py", number=3))
        for number, said in enumerate(("round the spinner and/or the bar", "see https://example.com/docs/spin"), 4):
            self.assertNotIn("other folders", self.say(said, number=number), said)

    def test_a_task_that_opens_like_a_manner_is_not_a_preference(self):
        for said in ("Across all my repos, respond to the open Dependabot PRs.",
                     "For all my projects, talk me through the dependency upgrades."):
            self.assertEqual(personal.stated(said)[0], "", said)
        for said in ("Answer in short sentences in all my projects.", "OK so for all my projects: answer briefly!"):
            self.assertNotEqual(personal.stated(said)[0], "", said)
        self.assertTrue(personal.stated("So far in all my projects I always used npm.")[0].startswith("So far"))

    def test_ordinary_requests_report_nothing_broken_and_float_no_idea(self):
        for said in ("we're not building a mobile app", "make sure the migration won't run twice",
                     "blow up the thumbnail to 200%", "add a traceback to the logger"):
            self.assertIsNone(incidents.BROKEN.search(said), said)
        for said in ("the app won't start", "my app's not starting", "I'm getting a traceback"):
            self.assertIsNotNone(incidents.BROKEN.search(said), said)
        ideas.keep(self.project, "Wondering if you could delete the old migrations folder for me?", "me", "2026-12-08")
        self.assertEqual(ideas.load(self.project), [])

    def test_a_second_condition_is_not_dropped_for_a_done_branch(self):
        self.git("commit", "-qm", "start", "--allow-empty")
        self.git("branch", "redesign")
        for words in ("the redesign branch work is done and QA signs off",
                      "the designs for the redesign branch are finished"):
            self.assertEqual(notetaker._merge_end(self.project, words), ("", words))


if __name__ == "__main__":
    unittest.main()
