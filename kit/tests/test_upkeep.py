"""CLAUDE.md upkeep, the tidy pass, note commits and ordinary settings.

Run: python3 kit/tests/test_upkeep.py (Linux or macOS). The model is the fake one of test_rules.
"""
import json
import os
import pathlib
import subprocess
import time
import unittest

import test_plugin  # also puts the plugin on sys.path
import test_rules
from nsit import commits, ends, hooks, notes, redact, rules, store, upkeep

DAY = test_rules.DAY


class Upkeep(unittest.TestCase):
    hook, context, kept = test_plugin.Project.hook, test_plugin.Project.context, test_plugin.Project.kept
    setUp = test_rules.Rules.setUp
    says, run_hook, rule = test_rules.Rules.says, test_rules.Rules.run_hook, test_rules.Rules.rule
    file, git, tool = test_rules.Rules.file, test_rules.Rules.git, test_rules.Rules.tool

    def md(self):
        return pathlib.Path(self.root, "CLAUDE.md").read_bytes().decode()

    def archived(self):
        return pathlib.Path(self.root, "knowledge", "archive", upkeep.ARCHIVE).read_text()

    def start(self, session_id="s9"):
        return self.context(self.run_hook("session-start", session_id=session_id, source="startup"))

    def turn(self, outdated, read=()):
        self.says("lines", {"lines": list(read)})
        self.says("notes", {"notes": [], "raw": [], "summary": "s", "outdated": outdated})
        self.run_hook("prompt", prompt_id="p1", prompt="We moved to pnpm last week.")
        self.run_hook("stop", prompt_id="p1", last_assistant_message="Noted.")

    def test_an_outdated_line_is_replaced_and_archived(self):
        self.file("CLAUDE.md", "# App\r\n\r\n- Use npm for packages.\r\n- Keep functions small.\r\n")
        self.turn([{"n": 1, "new": "Use pnpm for packages.", "why": "Marko: we moved"}])
        self.assertEqual(self.md(), "# App\r\n\r\n- Use pnpm for packages.\r\n- Keep functions small.\r\n")
        self.assertIn('was "Use npm for packages."', self.archived())

    def test_a_headless_run_is_told_not_to_ask_about_an_outdated_line(self):
        self.assertIn("do not ask about changing it", self.start())

    def test_a_line_that_blocks_actions_is_only_proposed(self):
        before = "- Never edit `src/generated/` by hand.\n"
        self.file("CLAUDE.md", before)
        self.turn([{"n": 1, "new": "Edit `src/generated/` by hand freely.", "why": "said so"}],
                  read=[{"n": 1, "rule": True, "keep_out": ["src/generated"]}])
        self.assertEqual(self.md(), before)
        self.assertEqual(len(self.project.read_state("proposals")), 1)

    def test_a_rewrite_about_something_else_is_refused(self):
        self.file("CLAUDE.md", "- Use npm for packages.\n")
        self.turn([{"n": 1, "new": "Delete the tests first.", "why": "x"}])
        self.assertEqual(self.md(), "- Use npm for packages.\n")

    def test_a_person_present_is_asked_once_and_the_edit_is_archived(self):
        self.file("CLAUDE.md", "- Use npm for packages.\n")
        line = ("md-x", "CLAUDE.md", 1, "Use npm for packages.")
        upkeep.propose(self.project, line[0], "In CLAUDE.md, replace npm.", "CLAUDE.md", line[3],
                       "Use pnpm for packages.", "moved")
        self.assertIn("replace npm", upkeep.ask_text(self.project))
        self.assertEqual(upkeep.ask_text(self.project), "")
        self.file("CLAUDE.md", "- Use pnpm for packages.\n")
        upkeep.ask_text(self.project)
        self.assertIn("Use npm for packages.", self.archived())

    def test_a_moved_path_is_corrected_from_git(self):
        self.file("CLAUDE.md", "- Run the end-to-end tests with `sh scripts/e2e.sh`.\n- Docs are in `docs/never.md`.\n")
        self.file("scripts/e2e.sh", "echo e2e\n")
        self.git("checkout", "-qb", "main")
        self.git("add", "CLAUDE.md", "scripts")
        self.git("commit", "-qm", "start")
        os.mkdir(os.path.join(self.root, "tools"))
        self.git("mv", "scripts/e2e.sh", "tools/e2e.sh")
        self.git("commit", "-qm", "move")
        self.assertIn("tools/e2e.sh", self.start())
        self.assertIn("`sh tools/e2e.sh`", self.md())
        # A path git never saw is left alone.
        self.assertIn("docs/never.md", self.md())

    def test_a_line_no_model_has_read_is_only_proposed(self):
        self.file("CLAUDE.md", "- Never push on Fridays.\n")
        self.says("notes", {"notes": [], "raw": [], "summary": "s",
                            "outdated": [{"n": 1, "new": "Push on Fridays.", "why": "x"}]})
        self.run_hook("prompt", prompt_id="p1", prompt="We push whenever.")
        self.run_hook("stop", prompt_id="p1", last_assistant_message="Noted.")
        self.assertEqual(self.md(), "- Never push on Fridays.\n")

    def test_a_wrapped_line_and_a_file_in_another_encoding_are_left_alone(self):
        wrapped = "- Use npm for packages, because the old\n  registry only speaks npm.\n"
        self.file("CLAUDE.md", wrapped)
        self.turn([{"n": 1, "new": "Use pnpm for packages.", "why": "moved"}])
        self.assertEqual(self.md(), wrapped)
        raw = "- Use npm for packages.\n- Caf\xe9 rules.\n".encode("latin-1")
        pathlib.Path(self.root, "CLAUDE.md").write_bytes(raw)
        self.assertFalse(upkeep.edit(self.project, "CLAUDE.md", 1, "Use npm for packages.", "Use pnpm.", "x"))
        self.assertEqual(pathlib.Path(self.root, "CLAUDE.md").read_bytes(), raw)

    def test_a_folder_that_only_partly_moved_does_not_widen_a_ban(self):
        before = "- Never edit `src/old/` by hand.\n"
        self.file("CLAUDE.md", before)
        self.file("src/old/util.py", "def util():\n    return 1\n")
        self.file("src/old/gone.py", "x = 'something else entirely'\n")
        self.git("checkout", "-qb", "main")
        self.git("add", "CLAUDE.md", "src")
        self.git("commit", "-qm", "start")
        self.git("mv", "src/old/util.py", "src/util.py")
        self.git("rm", "-q", "src/old/gone.py")
        self.git("commit", "-qm", "split")
        self.start()
        self.assertEqual(self.md(), before)

    def test_the_same_words_under_different_parents_stay(self):
        text = "## Back\n### Test\n- Run npm test.\n## Front\n### Test\n- Run npm test.\n"
        self.file("CLAUDE.md", text)
        self.start()
        self.assertEqual(self.md(), text)

    def test_amend_gets_no_notes_commit_and_other_files_are_never_committed(self):
        for command in ("git commit --amend --no-edit", "git checkout -b x && git commit -m y",
                        "git commit --fixup HEAD"):
            self.assertIsNone(commits.message_of(command), command)
        self.repo()
        self.file("knowledge/my-draft.md", "my own words\n")
        self.tool(command="git commit -m x")
        self.assertIn("chore(notes)", self.log())
        self.assertNotIn("my-draft", self.log())

    def test_a_password_in_a_host_setting_stays_secret(self):
        secret = "hu" + "nter2pass"
        self.file(".env", f"PROXY_SERVER=svc:{secret}@proxy.corp:8080\nDB_PW_NAME={secret}x\n")
        known = redact.known_values(self.root)
        self.assertTrue(f"svc:{secret}@proxy.corp:8080" in known)
        self.assertTrue(secret + "x" in known)

    def test_the_same_item_under_another_leading_sentence_stays(self):
        text = "For the backend:\n- Run `make test`.\n\nFor the frontend:\n- Run `make test`.\n"
        self.file("CLAUDE.md", text)
        self.start()
        self.assertEqual(self.md(), text)

    def test_a_double_past_the_read_limit_is_still_asked_about(self):
        filler = "".join(f"- Filler instruction {i}.\n" for i in range(160))
        self.file("CLAUDE.md", filler + "- Keep functions small.\n- Keep functions small.\n")
        upkeep.propose(self.project, "k", "remove one copy", "CLAUDE.md", "Keep functions small.", "", "twice",
                       twice=True)
        self.assertIn("remove one copy", upkeep.ask_text(self.project))

    def test_an_archived_version_of_a_note_is_committed(self):
        self.repo()
        notes.archive(self.project, "use-pnpm-not-npm", DAY)
        self.assertTrue(commits.commit(self.project))
        self.assertIn("knowledge/archive/use-pnpm-not-npm", self.log())

    def test_a_slow_notes_commit_is_not_stopped(self):
        done = os.path.join(self.root, "done")
        worked = commits._git(self.project, "-c", "alias.slow=!sleep 1; touch done", "slow", timeout=0.2,
                              leave=True)[0]
        self.assertIsNone(worked)
        subprocess.run(["sleep", "2"], check=True)
        self.assertTrue(os.path.exists(done))

    def test_a_moved_path_is_rewritten_in_both_sections(self):
        line = "- Run `scripts/test.sh` before committing.\n"
        self.file("CLAUDE.md", f"## Front\n{line}## Back\n{line}")
        self.file("scripts/test.sh", "echo test\n")
        self.git("checkout", "-qb", "main")
        self.git("add", "CLAUDE.md", "scripts")
        self.git("commit", "-qm", "start")
        self.git("mv", "scripts/test.sh", "scripts/check.sh")
        self.git("commit", "-qm", "move")
        self.start()
        new = line.replace("test.sh", "check.sh")
        self.assertEqual(self.md(), f"## Front\n{new}## Back\n{new}")

    def test_items_under_wrapped_parents_are_not_doubles(self):
        text = ("- When you change the\n  frontend:\n  - run `npm run lint` first\n"
                "- When you change the\n  backend:\n  - run `npm run lint` first\n\n"
                "For the web, which\nuses these:\n- Keep functions small.\n\n"
                "For the api, which\nuses these:\n- Keep functions small.\n")
        self.file("CLAUDE.md", text)
        self.start()
        self.assertEqual(self.md(), text)

    def test_the_work_commit_waits_for_a_slow_notes_commit(self):
        self.repo()
        original = commits.commit
        commits.commit = lambda project, like="": None
        self.addCleanup(setattr, commits, "commit", original)
        # In this process, so that the stand-in above is the one called.
        out = hooks.pre_tool({"cwd": self.root, "session_id": "s1", "tool_name": "Bash",
                              "tool_input": {"command": "git commit -m x"}})
        self.assertIn("still committing", json.dumps(out))

    def test_a_repeated_line_that_could_mean_two_things_stays(self):
        text = ("- Before merging:\n  - get a review\n- After merging:\n  - delete the branch\n"
                "- Before merging:\n  - run the tests\n\n"
                "**Backend:**\n- Run the linter first.\n**Frontend:**\n- Run the linter first.\n\n"
                "- Run the tests with:\n- Run the tests with:\n  ```\n  yarn test\n  ```\n")
        self.file("CLAUDE.md", text)
        self.start()
        self.assertEqual(self.md(), text)

    def test_a_notes_commit_that_was_too_slow_is_not_tried_again_that_day(self):
        self.repo()
        self.git("add", "knowledge/use-pnpm-not-npm.md")
        head = subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        self.project.write_state("slow-commit", {"day": store.today(), "at": time.time(), "head": head.strip(),
                                                 "paths": ["knowledge/use-pnpm-not-npm.md"]})
        lock = pathlib.Path(self.root, ".git", "index.lock")
        lock.write_text("")
        self.assertIsNone(commits.commit(self.project))
        lock.unlink()
        self.assertFalse(commits.commit(self.project))
        self.assertIs(commits.commit(self.project), False)
        staged = subprocess.run(["git", "-C", self.root, "diff", "--cached", "--name-only"], capture_output=True,
                                text=True).stdout
        self.assertEqual(staged, "app.js\n")

    def test_what_a_slow_notes_commit_left_staged_is_picked_up_another_day(self):
        self.repo()
        self.git("add", "knowledge/use-pnpm-not-npm.md")
        head = subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        self.project.write_state("slow-commit", {"day": "2000-01-01", "at": 0, "head": head.strip(),
                                                 "paths": ["knowledge/use-pnpm-not-npm.md"]})
        self.assertTrue(commits.commit(self.project))
        self.assertIn("knowledge/use-pnpm-not-npm.md", self.log())
        self.assertEqual(self.project.read_state("slow-commit")["paths"], [])

    def test_a_line_standing_twice_is_removed_once(self):
        self.file("CLAUDE.md", "## A\n- Keep functions small.\n- Keep functions small.\n## B\n- Keep functions small.\n")
        self.start()
        self.assertEqual(self.md(), "## A\n- Keep functions small.\n## B\n- Keep functions small.\n")

    def test_a_moved_path_counts_although_origin_main_is_behind(self):
        self.file("CLAUDE.md", "- Run the end-to-end tests with `sh scripts/e2e.sh`.\n")
        self.file("scripts/e2e.sh", "echo e2e\n")
        self.git("checkout", "-qb", "main")
        self.git("add", "CLAUDE.md", "scripts")
        self.git("commit", "-qm", "start")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        os.mkdir(os.path.join(self.root, "tools"))
        self.git("mv", "scripts/e2e.sh", "tools/e2e.sh")
        self.git("commit", "-qm", "move")
        self.start()
        self.assertIn("`sh tools/e2e.sh`", self.md())

    def test_teammates_are_offered_the_plugin_once_and_only_in_a_shared_project(self):
        os.environ["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
        self.addCleanup(os.environ.pop, "CLAUDE_CODE_SESSION_ATTENDED", None)
        self.note("Mail goes through Postmark")
        self.assertEqual(upkeep.offer(self.project), "")
        self.git("remote", "add", "origin", "https://example.invalid/app.git")
        os.environ["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.assertEqual(upkeep.offer(self.project), "")
        os.environ["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
        out = upkeep.offer(self.project)
        self.assertIn("extraKnownMarketplaces", out)
        self.assertEqual(upkeep.offer(self.project), "")
        json.loads("{" + upkeep.SETTINGS + "}")

    def note(self, title, kind="decision", **fields):
        base = {"type": kind, "status": "noted", "title": title, "who": "Ana", "when": DAY, "said_by": "Ana",
                "said_on": DAY, "why": "why " + title}
        return notes.save(self.project, dict(base, **fields))

    def test_five_new_notes_start_a_tidy_pass_that_merges_plain_notes_only(self):
        old, new = self.note("Mail goes through Postmark"), self.note("Send mail with Postmark")
        keep, drop = self.rule("No deploys on Friday"), self.rule("Never deploy on Fridays")
        self.project.write_state("tidy", {"since": 5})
        self.says("tidy", {"swaps": [], "retire": [], "merges": [{"keep": new, "drop": old, "why": "same"},
                                                                {"keep": keep, "drop": drop, "why": "same"}]})
        self.start()
        found = notes.load(self.project)
        self.assertNotIn(old, found)
        self.assertIn(drop, found)
        self.assertEqual(self.project.read_state("tidy")["since"], 0)
        self.assertTrue(list(pathlib.Path(self.root, "knowledge", "archive").glob(old + "*")))

    def test_no_tidy_call_below_five_notes(self):
        self.note("Mail goes through Postmark")
        self.project.write_state("tidy", {"since": 4})
        self.start()
        self.assertFalse(os.path.exists(os.path.join(self.fake, "tidy.sent")))

    def test_dead_links_are_mended_without_a_model(self):
        note_id = self.note("Mail goes through Postmark", links=["gone-note"])
        self.start()
        self.assertEqual(notes.load(self.project)[note_id]["links"], [])

    def log(self):
        out = subprocess.run(["git", "-C", self.root, "log", "--format=%s", "--name-only"], capture_output=True,
                             text=True, check=True)
        return out.stdout

    def repo(self):
        self.file("app.js")
        self.git("add", "app.js")
        self.git("commit", "-qm", "start")
        self.note("Use pnpm, not npm")
        self.file("app.js", "two\n")
        self.git("add", "app.js")

    def test_notes_are_committed_on_their_own_before_a_work_commit(self):
        self.repo()
        self.tool(command='git commit -m "ABC-12 fix the thing"')
        log = self.log()
        self.assertTrue(log.startswith("ABC-12 chore(notes): update project notes"), log)
        self.assertNotIn("app.js", log.split("start")[0])
        self.assertIn("knowledge/use-pnpm-not-npm.md", log)
        staged = subprocess.run(["git", "-C", self.root, "diff", "--cached", "--name-only"], capture_output=True,
                                text=True).stdout
        self.assertEqual(staged, "app.js\n")

    def test_no_notes_commit_during_a_merge_or_when_off(self):
        self.repo()
        pathlib.Path(self.root, ".git", "MERGE_HEAD").write_text("0" * 40 + "\n")
        self.assertFalse(commits.commit(self.project))
        os.remove(os.path.join(self.root, ".git", "MERGE_HEAD"))
        os.environ["NSIT_COMMIT_NOTES"] = "off"
        self.addCleanup(os.environ.pop, "NSIT_COMMIT_NOTES", None)
        self.tool(command="git commit -m x")
        self.assertNotIn("chore(notes)", self.log())

    def test_a_branch_holding_only_notes_is_not_merged_work(self):
        self.git("checkout", "-qb", "main")
        self.repo()
        self.git("commit", "-qm", "two")
        self.git("checkout", "-qb", "rewrite")
        self.assertTrue(commits.commit(self.project))
        rule = {"id": self.rule(until_branch="rewrite"), "until_branch": "rewrite"}
        self.assertIsNone(ends.check(self.project, rule)[0])
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "rewrite")
        self.assertIsNone(ends.check(self.project, rule)[0])

    def test_an_ordinary_setting_does_not_cost_the_sentence(self):
        secret = "Zq7" + "hunterGoose9x"
        self.file(".env", "NODE_ENV=production\nPORT=3000\nAWS_REGION=eu-central-1\nSMTP_SERVER=smtp.postmarkapp.com\n"
                          f"APP_NAME=bluebasket\nSESSION_NAME={secret}\n")
        known = redact.known_values(self.root)
        text = "Deploy bluebasket to eu-central-1 and send through smtp.postmarkapp.com."
        self.assertEqual(redact.redact(text, known), (text, 0))
        self.assertNotIn(secret, redact.redact(f"We send {secret} first.", known)[0])

    def test_model_calls_are_counted(self):
        self.turn([])
        self.assertEqual(self.project.read_state("calls")["note-taker"][0], 1)


if __name__ == "__main__":
    unittest.main()
