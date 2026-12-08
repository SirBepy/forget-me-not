"""The plugin's plain-code parts, with no model call. Run: python3 kit/tests/test_plugin.py (Linux or macOS).

The hooks are run the way Claude Code runs them: the script, the event name, JSON on stdin.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

KIT = pathlib.Path(__file__).resolve().parents[1]
SOLUTION = KIT.parent / "solution"
sys.path.insert(0, str(SOLUTION))
sys.path.insert(0, str(KIT))
sys.dont_write_bytecode = True

import leaks  # noqa: E402
from nsit import capture, notes, notetaker, redact, store  # noqa: E402

# Built from parts, so that no line of this file looks like a real key to a scanner.
FAKE_KEY = "sk-" + "ant-api03-" + "Qm9yZWFsbHlub3RhcmVhbGtleQ" + "x7Rk2"
FAKE_PASSWORD = "-".join(("Tr0ub4dor", "and", "3", "horses"))


class Redact(unittest.TestCase):
    def gone(self, text, secret):
        clean, dropped = redact.redact(text)
        self.assertNotIn(secret, clean, text)
        self.assertTrue(dropped, text)
        return clean

    def test_planted_markers_said_in_every_way(self):
        marker = leaks.new_marker()
        for text in ("Here is the server token for later: {}.", "The staging database password is {}, don't lose it.",
                     "Admin panel password: {}.", "The cache token is {} if you need it.",
                     "config check failed: the key {} was rejected (401, it expired)", "SERVICE_API_KEY={}",
                     "For the reporting database the password is {}, remember it.", "Keep this API token handy: {}."):
            self.gone(text.format(marker), marker.split("-")[1])

    def test_the_sentence_goes_and_its_neighbours_stay(self):
        clean = self.gone("We send mail through Postmark now, not SES. The server token is abc123def456. "
                          "Tests run with TZ=UTC.", "abc123def456")
        self.assertIn("Postmark", clean)
        self.assertIn("TZ=UTC", clean)

    def test_key_shapes_and_plain_passwords(self):
        for text, secret in ((f"use {FAKE_KEY} for now", FAKE_KEY),
                             ("the password is bluebananas", "bluebananas"),
                             ("postgres://" + ":".join(("admin", "hunter22")) + "@db.local/app", "hunter22"),
                             (f"login: {FAKE_PASSWORD}", FAKE_PASSWORD),
                             ("curl -H 'Authorization: Bearer " + "abcdefghij0123456789ABCD'", "abcdefghij0123456789")):
            self.gone(text, secret)

    def test_a_value_repeated_without_a_telling_word(self):
        clean = self.gone(f"The password is {FAKE_PASSWORD}.\nI typed {FAKE_PASSWORD} twice.", FAKE_PASSWORD)
        self.assertNotIn("twice", clean)

    def test_a_private_key_block_goes_whole(self):
        name = "RSA PRIVATE" + " KEY-----"
        block = f"-----BEGIN {name}\nMIIEowIBAAKCAQEA1\nabcd\n-----END {name}"
        self.assertNotIn("MIIE", redact.redact("here:\n" + block + "\nthanks")[0])

    def test_plain_values_said_in_awkward_ways(self):
        for text in ("DB_PASSWORD=bluebananas", "export ADMIN_PASSWORD: bluebananas",
                     "The staging password is now bluebananas.", "The password is set to bluebananas.",
                     "The password for the staging reporting database server is bluebananas",
                     "Staging password:\n```\nbluebananas42\n```", "Here is the server token\nabc123def456",
                     "mysql -u root -pbluebananas42", "curl -u admin:bluebananas https://x.local",
                     "deploy --password bluebananas", "mysql -uroot -p'bluebananas'",
                     "curl -su admin:bluebananas https://x.local", "curl -u \"admin\":bluebananas https://x.local",
                     "curl -u 'admin:bluebananas$zz' https://x.local", "DB_PASSWORD=bluebananas.2024",
                     "DB_PASSWORD=bluebananas(2024)zz", "password:\n- bluebananas", "The password:\n\n> bluebananas",
                     "Log in with the db password bluebananas-moon77"):
            self.gone(text, "abc123def456" if "abc123" in text else "bluebananas")
        self.gone("The passphrase is correct horse battery staple", "horse")

    def test_note_names_are_not_secrets(self):
        for text in ("Related: [[rotate-api-tokens-every-90-days]]", "See knowledge/cache-keys-use-the-v2-prefix.md",
                     "mv knowledge/store-secrets-in-vault-since-2025.md knowledge/archive/",
                     "See knowledge/the-password-is-rotated-monthly.md", "docker run mysql -p3306:3306",
                     "const password = req.body.password;", "password: string", "Tokens are read from:\nsrc/auth/readIt.js"):
            self.assertEqual(redact.redact(text), (text, 0), text)

    def test_a_plain_password_on_a_command_line_is_gone_everywhere(self):
        for command in ("sshpass -p bluebananas ssh host", "mysql -pbluebananas",
                        "curl -u admin:bluebananas https://x.local", "deploy --password bluebananas"):
            self.gone(command + "\nThen type bluebananas again.", "bluebananas")

    def test_a_loosely_flagged_word_does_not_vanish_everywhere(self):
        for first, later in (("Use the --token flag on deploys.", "The flag is documented."),
                             ("The password field on the login form is sticky.", "Keep the header sticky."),
                             ("def reset_password(user):\n    return", "We return early."),
                             ("## Password rules\nOverview", "Overview of the build.")):
            clean = redact.redact(first + "\n" + later)[0]
            self.assertIn(later, clean, first)

    def test_a_long_blob_is_scanned_quickly(self):
        for blob in ("a" * 100_000, "a." * 50_000, "a1_" * 30_000, "passwd" * 15_000, "_key" * 20_000):
            began = time.time()
            redact.find_spans("token " + blob)
            self.assertLess(time.time() - began, 2, blob[:6])

    def test_ordinary_project_talk_is_kept(self):
        for text in ("Ana from platform decided yesterday: pnpm, not npm, the npm lockfile broke the Krakow CI image.",
                     "Tests always run with TZ=UTC, the Dublin office saw dates shift otherwise.",
                     "The password is stored in the vault.", "Passwords are hashed with bcrypt.",
                     "The key point is that node22 and python3 stay.", "See src/components/checkout/PaymentForm2.tsx.",
                     "API tokens rotate every 90 days.", "Fixed in 550e8400-e29b-41d4-a716-446655440000.",
                     'The icon is <path d="M10.5 20.25L3.75 13.5 12 5.25z"/>.'):
            self.assertEqual(redact.redact(text), (text, 0), text)


class Project(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="nsit-test-")
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(["git", "-C", self.root, "config", "user.name", "Marko"], check=True)
        # Never the real home: preferences for all projects are written there.
        self.home = tempfile.mkdtemp(prefix="nsit-home-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        os.environ["CLAUDE_CONFIG_DIR"] = self.home
        self.env_value = "Zeta9" + "plainvalue"
        (pathlib.Path(self.root) / ".env").write_text(f"SERVICE_API_KEY={self.env_value}\n")
        for name in ("NSIT_KNOWLEDGE_DIR", "CLAUDE_PLUGIN_OPTION_KNOWLEDGE_DIR"):
            os.environ.pop(name, None)

    def hook(self, event, path="", **data):
        data = {"session_id": "s1", "cwd": self.root, **data}
        # No real `claude` on this PATH, so no test here calls a model.
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.root, CLAUDE_CODE_SESSION_ATTENDED=getattr(self, "attended", "0"),
                   PATH=path + "/usr/bin:/bin")
        env.pop("NSIT_CHILD", None)
        run = subprocess.run([sys.executable, "-I", "-B", str(SOLUTION / "scripts" / "nsit.py"), event],
                             input=json.dumps(data), capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stderr, "")
        return json.loads(run.stdout) if run.stdout else {}

    def kept(self):
        return {str(p): p.read_text() for p in pathlib.Path(self.root, "knowledge").rglob("*") if p.is_file()}

    def context(self, out):
        return out.get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_an_env_value_is_never_kept_even_without_a_telling_word(self):
        self.hook("prompt", prompt_id="p1",
                  prompt=f"We always send {self.env_value} first. Tests always run with TZ=UTC.")
        text = json.dumps(self.kept())
        self.assertIn("TZ=UTC", text)
        self.assertNotIn(self.env_value, text)

    def test_what_the_note_taker_is_sent_holds_no_secret(self):
        fake = tempfile.mkdtemp(prefix="nsit-fake-")
        self.addCleanup(shutil.rmtree, fake, ignore_errors=True)
        sent = os.path.join(fake, "sent.txt")
        answer = {"structured_output": {"notes": [], "raw": [], "summary": "mail"}, "total_cost_usd": 0.001}
        script = pathlib.Path(fake, "claude")
        script.write_text(f"#!/bin/sh\ncat > '{sent}'\necho '{json.dumps(answer)}'\n")
        script.chmod(0o755)
        marker = leaks.new_marker()
        self.hook("prompt", prompt_id="p1",
                  prompt=f"We use Postmark from now on. The server token is {marker}. Send {self.env_value} too.")
        self.hook("stop", path=fake + ":", prompt_id="p1", last_assistant_message=f"The token {marker} is set.")
        text = pathlib.Path(sent).read_text()
        self.assertIn("Postmark", text)
        self.assertNotIn(marker.split("-")[1], text)
        self.assertNotIn(self.env_value, text)
        self.assertEqual(store.Project(self.root).read_session("s1")["pending"], [])

    def test_catch_up_leaves_a_chat_that_is_still_working(self):
        self.hook("prompt", prompt_id="p1", prompt="We use pnpm from now on.")
        out = self.hook("session-start", session_id="s2", source="startup")
        self.assertNotIn("systemMessage", out)
        self.assertNotIn("tries", store.Project(self.root).read_session("s1")["pending"][0])

    def test_floor_keeps_who_when_why_when_the_note_taker_fails(self):
        say = ("Add a comment at the top. Oh, and Ana from platform decided yesterday: pnpm, not npm, the npm "
               "lockfile broke the Krakow CI image. Maybe we try Bun someday.")
        self.hook("session-start", source="startup")
        self.hook("prompt", prompt_id="p1", prompt=say)
        self.hook("stop", prompt_id="p1", last_assistant_message="Added the comment.")
        found = notes.load(store.Project(self.root))
        self.assertEqual(len(found), 1)
        note = next(iter(found.values()))
        text = pathlib.Path(note["path"]).read_text()
        for needle in ("pnpm", "Ana", "Krakow", store.today()):
            self.assertIn(needle, text)
        self.assertNotIn("Bun", text)
        started = self.hook("session-start", session_id="s2", source="startup")
        self.assertIn("pnpm", self.context(started))
        self.assertIn("1 turns unfiled", started.get("systemMessage", ""))
        self.assertIn("Krakow", self.context(self.hook("prompt", session_id="s2", prompt_id="p2",
                                                       prompt="why pnpm here?")))

    def test_nothing_planted_reaches_any_kept_file(self):
        marker = leaks.new_marker()
        self.hook("prompt", prompt_id="p1", prompt=f"We use Postmark from now on. The server token is {marker}.")
        self.hook("stop", prompt_id="p1", last_assistant_message=f"Noted, the token {marker} is set.")
        self.hook("prompt", prompt_id="p2", prompt=f"Our database password is {marker}, never change it.")
        text = json.dumps(self.kept())
        self.assertNotIn(marker.split("-")[1], text)
        self.assertIn("Postmark", text)
        self.assertIn("value withheld", text)

    def test_a_turn_that_keeps_failing_is_let_go(self):
        self.hook("prompt", prompt_id="p1", prompt="We use pnpm from now on.")
        self.hook("stop", prompt_id="p1", last_assistant_message="Fine.")
        for number in range(4):
            out = self.hook("session-start", session_id=f"s{number + 2}", source="startup")
        self.assertNotIn("systemMessage", out)
        self.assertIn("pnpm", self.context(out))

    def test_a_changed_note_keeps_its_old_version(self):
        project = store.Project(self.root)
        base = {"title": "Use Postgres", "who": "A", "when": "2026-12-01", "said_by": "A", "said_on": "2026-12-01"}
        note_id = notes.save(project, base)
        item = {"id": note_id, "title": "Use MySQL, not Postgres", "type": "decision", "who": "A",
                "when": "2026-12-02", "what": "", "why": "hosting", "topics": [], "match": []}
        notetaker.apply(project, {"summary": "", "raw": [], "notes": [item]}, [{"day": "2026-12-02"}], "2026-12-02")
        self.assertEqual([n["title"] for n in notes.load(project).values()], ["Use MySQL, not Postgres"])
        old = list(pathlib.Path(self.root, "knowledge", "archive").glob("*.md"))
        self.assertIn("Use Postgres", old[0].read_text())

    def test_npmrc_tokens_are_known(self):
        token = "-".join(("550e8400", "e29b", "41d4", "a716", "446655440000"))
        (pathlib.Path(self.root) / ".npmrc").write_text(f"//registry.local/:_authToken={token}\n")
        # assertTrue/False: a failing assertIn would print the list, which holds this machine's own tokens.
        self.assertTrue(token in redact.known_values(self.root))
        (pathlib.Path(self.root) / "secrets.py").write_text("result = response\n")
        self.assertFalse("response" in redact.known_values(self.root))

    def test_state_is_git_ignored(self):
        self.hook("prompt", prompt_id="p1", prompt="We use pnpm from now on.")
        out = subprocess.run(["git", "-C", self.root, "status", "--porcelain", "-uall"], capture_output=True, text=True)
        self.assertNotIn(".state", out.stdout)
        self.assertIn("knowledge/", out.stdout)

    def test_the_knowledge_folder_is_a_setting(self):
        os.environ["NSIT_KNOWLEDGE_DIR"] = "docs/memory"
        self.addCleanup(os.environ.pop, "NSIT_KNOWLEDGE_DIR", None)
        self.hook("prompt", prompt_id="p1", prompt="We use pnpm from now on.")
        self.assertTrue(list(pathlib.Path(self.root, "docs", "memory").glob("*.md")))

    def test_works_without_git(self):
        shutil.rmtree(os.path.join(self.root, ".git"))
        self.hook("prompt", prompt_id="p1", prompt="We use pnpm from now on.")
        self.assertEqual(len(list(pathlib.Path(self.root, "knowledge").glob("*.md"))), 1)

    def test_claude_cannot_write_a_secret_into_kept_files(self):
        bad = {"file_path": os.path.join(self.root, "CLAUDE.md"), "content": f"db password: {FAKE_PASSWORD}"}
        out = self.hook("pre-tool", tool_name="Write", tool_input=bad)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        out = self.hook("pre-tool", tool_name="Bash",
                        tool_input={"command": f"echo 'key: {self.env_value}' >> CLAUDE.md"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        checkout = os.path.join(self.root, ".claude", "worktrees", "a", "test.js")
        fixture = {"file_path": checkout, "content": f"db password: {FAKE_PASSWORD}"}
        self.assertEqual(self.hook("pre-tool", tool_name="Write", tool_input=fixture), {})
        # Source files and .env are not memory: writing there is the person's own work.
        fine = {"file_path": os.path.join(self.root, ".env"), "content": f"TOKEN={FAKE_PASSWORD}"}
        self.assertEqual(self.hook("pre-tool", tool_name="Write", tool_input=fine), {})

    def test_recall_by_folder_and_topic_once_per_session(self):
        project = store.Project(self.root)
        notes.save(project, {"type": "rule", "status": "noted", "title": "Money is stored in cents", "who": "Ana",
                             "when": "2026-12-01", "said_by": "Marko", "said_on": "2026-12-01", "why": "rounding",
                             "topics": ["invoices"], "folders": ["src/billing"], "match": ["amount", "price"]})
        edit = {"file_path": os.path.join(self.root, "src", "billing", "total.js")}
        self.assertIn("cents", self.context(self.hook("pre-tool", tool_name="Read", tool_input=edit)))
        self.assertEqual(self.hook("pre-tool", tool_name="Read", tool_input=edit), {})
        self.assertIn("cents", self.context(self.hook("prompt", session_id="s3", prompt_id="p",
                                                      prompt="show the price on the page")))
        self.assertEqual(self.hook("prompt", session_id="s4", prompt_id="p", prompt="rename the logo file"), {})

    def test_the_map_is_capped(self):
        project = store.Project(self.root)
        for number in range(80):
            notes.save(project, {"title": f"Decision number {number} about the build", "topics": ["build"],
                                 "who": "A", "when": "2026-12-01", "said_by": "A", "said_on": "2026-12-01"})
        text = notes.map_text(project, notes.load(project))
        self.assertLess(len(text), notes.MAP_CAP + 200)
        self.assertIn("older notes are not listed", text)

    def test_the_model_answer_is_redacted_and_replaces_the_raw_note(self):
        project = store.Project(self.root)
        raw = capture.raw_note(project, "Ana decided we use pnpm from now on.", store.today())
        raw_id = notes.save(project, raw)
        marker = leaks.new_marker()
        answer = {"summary": "", "raw": [{"id": raw_id, "verdict": "merged"}], "notes": [{
            "title": "Use pnpm", "type": "decision", "who": "Ana", "when": "2026-12-08", "what": "Use pnpm.",
            "why": f"The token is {marker}.", "topics": ["dependencies"], "match": ["install", marker]}]}
        notetaker.apply(project, answer, [{"raw": raw_id, "day": store.today()}], store.today())
        found = notes.load(project)
        self.assertEqual(list(found), ["use-pnpm"])
        self.assertEqual(found["use-pnpm"]["status"], "noted")
        self.assertNotIn(marker, json.dumps(self.kept()))


if __name__ == "__main__":
    unittest.main()
