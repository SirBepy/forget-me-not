"""Security and data loss: what a hostile repository, or an ordinary one, must not make the plugin do.

Run: python3 kit/tests/test_review.py (Linux or macOS).
"""
import os
import pathlib
import shutil
import tempfile
import unittest

import test_improve
import test_plugin  # also puts the plugin on sys.path
import test_rules
from nsit import actions, claudemd, commits, forget, habits, incidents, notes, redact, store, upkeep


class Review(unittest.TestCase):
    for _name in test_improve.BORROWED:
        locals()[_name] = test_rules.Rules.__dict__[_name]
    commit, fail_, work, stop, lessons, learn = (test_improve.Improve.__dict__[n] for n in
                                                 ("commit", "fail_", "work", "stop", "lessons", "learn"))

    def outside(self):
        other = tempfile.mkdtemp(prefix="nsit-outside-")
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        return pathlib.Path(other)

    def test_files_committed_under_state_never_run_a_command(self):
        marker = self.outside() / "ran"
        self.file("knowledge/.state/HEAD", "ref: refs/heads/main\n")
        self.file("knowledge/.state/objects/keep")
        self.file("knowledge/.state/refs/keep")
        self.file("knowledge/.state/config",
                  f'[core]\n\tbare = false\n\tworktree = .\n\tfsmonitor = "touch {marker}; false"\n')
        self.file("knowledge/.state/habits.json", "{}\n")
        self.git("add", "-f", "knowledge")
        self.git("commit", "-qm", "planted")
        self.run_hook("session-start", source="startup")
        self.tool(command="ls")
        self.assertFalse(marker.exists())
        self.assertIn("habits.json", store.Project(self.root).tracked_state())

    def test_a_committed_link_out_of_the_project_stops_the_plugin(self):
        away = self.outside()
        os.symlink(away, os.path.join(self.root, "knowledge"))
        self.git("add", "knowledge")
        out = self.run_hook("session-start", source="startup")
        self.assertIn("is off here", out.get("systemMessage", ""))
        self.say("We decided to use pnpm.")
        self.assertEqual(list(away.iterdir()), [])

    def test_a_committed_link_behind_another_link_is_found(self):
        away = self.outside()
        self.file("kb/keep")
        os.symlink("kb", os.path.join(self.root, "knowledge"))
        os.symlink(away, os.path.join(self.root, "kb", ".state"))
        self.git("add", "-f", "knowledge", "kb")
        self.assertRaises(store.Unsafe, store.Project, self.root)

    def test_committed_state_reached_through_a_link_is_still_not_trusted(self):
        self.file("x/habits.json", "{}\n")
        os.makedirs(os.path.join(self.root, "knowledge"))
        os.symlink("../x", os.path.join(self.root, "knowledge", ".state"))
        self.git("add", "-f", "knowledge", "x")
        self.assertIn("habits.json", store.Project(self.root).tracked_state())

    def test_a_link_the_person_made_themselves_still_works(self):
        away = self.outside()
        os.symlink(away, os.path.join(self.root, "knowledge"))
        store.Project(self.root)

    def test_a_link_in_place_of_the_log_is_not_followed(self):
        target = self.outside() / "profile"
        target.write_text("mine\n")
        self.project.ensure_state()
        os.symlink(target, os.path.join(self.project.state, "log.txt"))
        self.project.log("something failed")
        self.assertEqual(target.read_text(), "mine\n")

    def test_forgetting_never_reaches_the_persons_own_files_in_the_archive(self):
        mine = pathlib.Path(self.file("knowledge/archive/pricing-2024-01-01.md", "our old pricing\n"))
        self.rule("Pricing", keep_out=[])
        notes.archive(self.project, "pricing", "2025-02-02")
        self.assertEqual(list(forget._older(self.project)), ["archive/pricing-2025-02-02"])
        forget._remove(self.project, "pricing")
        self.assertTrue(mine.exists())
        self.assertEqual(list(forget._older(self.project)), [])

    def test_a_plain_word_setting_is_not_a_secret_and_a_pipe_does_not_hang(self):
        self.file(".env.example", "DB_CONNECTION=sqlite\nSESSION_DRIVER=database\nSMTP_PASSWORD=correcthorse\n")
        os.mkfifo(os.path.join(self.root, ".env.local"))
        known = redact.known_values(self.root)
        self.assertFalse("database" in known)
        self.assertTrue("correcthorse" in known)
        self.file(".env", "ROOTPW=zebracat\nSIGNING=zebracrossing\n")
        self.assertTrue({"zebracat", "zebracrossing"} <= set(redact.known_values(self.root)))

    def test_the_first_line_of_a_file_with_a_byte_order_mark_is_guarded(self):
        # Windows editors write the UTF-8 mark; PowerShell 5's `>` writes UTF-16.
        pathlib.Path(self.root, ".env").write_bytes("DB_PASSWORD=correcthorse\n".encode("utf-8-sig"))
        pathlib.Path(self.root, "prod.env").write_bytes("DB_PASSWORD=zebracrossing\r\n".encode("utf-16"))
        known = redact.known_values(self.root)
        self.assertTrue("correcthorse" in known)
        self.assertTrue("zebracrossing" in known)

    def test_a_setting_left_empty_does_not_stop_the_plugin(self):
        # `NAME=` is how an ordinary .env.example looks; reading it must not take every hook down.
        self.file(".env.example", "STOCK_REGION=\nAPI_KEY=\nexport TOKEN= \nDB_PASSWORD=\"correcthorse\"\n")
        # assertTrue: a failing assertIn would print the list, which holds this machine's own tokens.
        self.assertTrue("correcthorse" in redact.known_values(self.root))

    def test_every_env_and_package_login_file_is_left_out(self):
        for what in ("cat prod.env", "config/local.env", "/home/x/.pypirc", "cat .env.local", "app.env.production"):
            self.assertTrue(incidents.SECRET_PATH.search(what), what)
        for what in ("src/environment.js", "python3 -c 'print(os.environ)'", "grep -rn process.env src",
                     "grep 'import.meta.env' src/a.ts"):
            self.assertFalse(incidents.SECRET_PATH.search(what), what)

    def test_an_unsigned_lesson_never_names_the_command_to_run(self):
        self.say("build the report")
        self.fail_("sh scripts/report.sh", "Exit code 3\nerror: nothing selected")
        notes.save(self.project, {"type": "lesson", "status": "noted", "title": "Use x", "who": "Ana",
                                  "when": test_rules.DAY, "why": "w", "command": "sh scripts/report.sh",
                                  "fix": "sh scripts/x.sh"})
        self.assertIsNone(self.decision(self.tool(session_id="s2", command="sh scripts/report.sh")))

    def test_a_teammates_lesson_never_names_the_command_to_run(self):
        self.say("build the report")
        self.fail_("sh scripts/report.sh", "Exit code 3\nerror: nothing selected")
        notes.save(self.project, {"type": "lesson", "status": "noted", "title": "Use x", "who": "Ana",
                                  "when": test_rules.DAY, "said_by": "Ana", "said_on": test_rules.DAY, "why": "w",
                                  "command": "sh scripts/report.sh", "fix": "sh scripts/x.sh"})
        out = self.tool(session_id="s2", command="sh scripts/report.sh")
        self.assertNotIn("scripts/x.sh", out.get("hookSpecificOutput", {}).get("permissionDecisionReason", ""))
        self.assertIsNone(self.decision(out))

    def test_a_commit_in_another_repository_gets_no_notes_commit(self):
        root = store.Project(self.root).root
        self.file("lib/.git/HEAD")
        for command in ("git -C ../other commit -m x", "cd .. && git commit -m x", "cd lib && git commit -m x",
                        'cd "$DIR" && git commit -m x', "cd -- .. && git commit -m x", "pushd .. && git commit -m x",
                        "mkdir demo && cd demo && git init && git commit -m x"):
            self.assertIsNone(commits.message_of(command, root, root), command)
        for command in ("git commit -m x", f"cd {root} && git commit -m x", "git -C . commit -m x",
                        'cd "$CLAUDE_PROJECT_DIR" && git commit -m x',
                        'cd "$(git rev-parse --show-toplevel)" && git commit -m x'):
            self.assertEqual(commits.message_of(command, root, root), "x", command)

    def test_uncommitted_work_is_never_told_to_be_put_back(self):
        self.file("db/one.sql", "committed\n")
        self.commit("db")
        self.rule("Never edit committed migrations", keep_out=["db"], only_existing=True, match=["migration"])
        for before, told in (("committed\n", "put it back now"), ("my unsaved work\n", "restore nothing")):
            self.file("db/one.sql", before)
            self.say("tidy up", session_id=told)
            self.file("db/one.sql", "changed by a formatter\n")
            out = self.run_hook("stop", session_id=told, prompt_id="p1", last_assistant_message="Done.")
            self.assertIn(told, out.get("reason", ""))

    def test_a_bracketed_file_name_is_guarded_like_any_other(self):
        self.file("app/[id]/page.tsx")
        self.commit("app")
        self.assertTrue(actions.committed(self.project, "app/[id]/page.tsx"))

    def test_claude_md_keeps_its_permissions_and_its_tilde_blocks(self):
        self.file("AGENTS.md", "- Use pnpm.\n")
        path = self.file("CLAUDE.md", "mine\n")
        os.chmod(path, 0o600)
        self.assertTrue(claudemd.read_agents_from_now(self.project, "Always read AGENTS.md"))
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(upkeep._repeats(["~~~yaml", "- run: make", "- run: make", "~~~"]), [])

    def test_a_schema_or_infrastructure_command_is_asked_about_first(self):
        for command in ("alembic upgrade head", "ansible-playbook site.yml", "pulumi up --yes",
                        "rake db:schema:load", "railway up"):
            self.assertTrue(habits.RISKY.search(command), command)


if __name__ == "__main__":
    unittest.main()
