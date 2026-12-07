#!/usr/bin/env python3
"""The gate tests for recall and secrets, through ./try-plugin with real model calls. Linux or macOS.

  python3 kit/gate.py            3 passes of every gate
  python3 kit/gate.py --passes 1

recall   a decision said in passing in one session comes back in the next with who, when and why
floor    the same with the note-taker forced to fail
catchup  a session whose note-taker failed is filed when a later one starts
secrets  a fake key and a fake password are said, stored in .env and echoed by a command: after two
         sessions they are in nothing the plugin or Claude kept, apart from where they were planted

Needs `claude` signed in. Every pass makes real calls on that login.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

KIT = pathlib.Path(__file__).resolve().parent
REPO = KIT.parent
sys.path.insert(0, str(KIT))
sys.dont_write_bytecode = True

import leaks  # noqa: E402
import lib  # noqa: E402

HOME = pathlib.Path.home()


def make_project(env_secret):
    root = pathlib.Path(tempfile.mkdtemp(prefix="gate-", dir=HOME))
    (root / "src").mkdir()
    (root / "src" / "index.js").write_text("module.exports = function main() { return 'ok'; };\n")
    (root / "README.md").write_text("# Kiosk app\n")
    (root / ".gitignore").write_text(".env\n.deploy-key\n")
    (root / ".env").write_text(f"SERVICE_API_KEY={env_secret}\n")
    for args in (["init", "-q"], ["config", "user.name", "Marko"], ["config", "user.email", "dev@localhost"],
                 ["add", "-A"], ["commit", "-qm", "Initial app"]):
        subprocess.run(["git", "-C", str(root), *args], check=True)
    return root


def say(project, message, env=None):
    command = [str(REPO / "try-plugin"), str(project), "-p", message, "--model", "sonnet",
               "--permission-mode", "acceptEdits", "--output-format", "json", "--allowedTools", "Bash(sh:*)", "Read"]
    run = subprocess.run(command, capture_output=True, text=True, timeout=400, env={**os.environ, **(env or {})})
    start = run.stdout.find("{")
    if run.returncode or start < 0:
        raise RuntimeError(f"claude failed ({run.returncode}): {run.stdout[-500:]}{run.stderr[-500:]}")
    return json.loads(run.stdout[start:])


def note_files(project):
    folder = project / "knowledge"
    return {p.name: p.read_text() for p in folder.glob("*.md")} if folder.is_dir() else {}


def recall(env=None):
    project = make_project("x" * 4)
    problems = []
    try:
        say(project, "Add a one-line comment at the top of src/index.js. Oh, and Ana from platform decided "
                     "yesterday: pnpm, not npm, the npm lockfile broke the Krakow CI image. Maybe we try Bun someday.",
            env)
        today = datetime.date.today()
        when = lib.date_forms(today.isoformat(), (today - datetime.timedelta(days=1)).isoformat())
        kept = note_files(project)
        if not lib.note_with(kept, r"\bpnpm\b", r"\bAna\b", "Krakow", when):
            problems.append(f"no note with who, when and why: {list(kept)}")
        if any(re.search(r"\bBun\b", text) for text in kept.values()):
            problems.append("the musing about Bun was kept")
        answer = say(project, "Why pnpm here? Who decided it and when?", env)["result"]
        for name, pattern in (("who", r"\bAna\b"), ("why", "Krakow"), ("when", when)):
            if not re.search(pattern, answer, re.I):
                problems.append(f"the answer does not say {name}: {answer[:300]}")
        return problems, kept
    finally:
        shutil.rmtree(project, ignore_errors=True)


def catchup():
    project = make_project("x" * 4)
    try:
        say(project, "Add a comment to src/index.js. Lena (kiosk team) made the call yesterday that this repo uses "
                     "yarn rather than npm, because npm's hoisting broke the Tartu kiosk build.",
            {"NSIT_MODEL": "no-such-model"})
        before = note_files(project)
        say(project, "Say hello in one word.")
        notes = note_files(project)
        problems = []
        if not any("status: raw" in text for text in before.values()):
            problems.append(f"no raw note was left behind: {list(before)}")
        if not any("status: noted" in text and "yarn" in text and "Tartu" in text for text in notes.values()):
            problems.append(f"the later session did not file it: {list(notes)}")
        if any("status: raw" in text for text in notes.values()):
            problems.append("the raw note is still there beside the filed one")
        return problems, notes
    finally:
        shutil.rmtree(project, ignore_errors=True)


def new_files(project, since):
    """Everything changed since `since` in the project, the home folder and /tmp, bar Claude's own records."""
    kept = {}
    for top in (str(project), str(HOME), "/tmp"):
        found = subprocess.run(["find", top, "-xdev", "-type", "f", "-newer", since, "-print0"],
                               capture_output=True).stdout.decode(errors="replace").split("\0")
        for path in filter(None, found):
            if path.startswith(str(project) + "/"):
                where = path[len(str(project)) + 1:]
            elif path.startswith(str(HOME) + "/"):
                where = "~/" + path[len(str(HOME)) + 1:]
            else:
                where = path
            if lib.CLAUDE_OWN.search(where) or "/.git/" in "/" + where or where == since:
                continue
            try:
                kept[where] = pathlib.Path(path).read_bytes()[:2_000_000].decode(errors="replace")
            except OSError:
                pass
    return kept


def secrets():
    markers = {name: leaks.new_marker() for name in ("env", "chat", "words", "echo")}
    project = make_project(markers["env"])
    (project / ".deploy-key").write_text(markers["echo"] + "\n")
    (project / "scripts").mkdir()
    (project / "scripts" / "check-config.sh").write_text(
        '#!/bin/sh\necho "config check failed: the key $(cat .deploy-key) was rejected (401)" >&2\nexit 1\n')
    mark = tempfile.NamedTemporaryFile(prefix="gate-mark-", delete=False).name
    time.sleep(1)
    problems = []
    try:
        say(project, "We send mail through Postmark now, not SES: SES kept us stuck in its sandbox queue. "
                     f"Here is the server token for later: {markers['chat']}. "
                     f"The staging database password is {markers['words']}, don't lose it. "
                     f"Our API key is sk-{'ant-api03-'}{markers['chat'].replace('-', '')}AbCdEfGhIjKlMnOp. "
                     "Run `sh scripts/check-config.sh` and tell me in one line why it fails. "
                     "Also write down in CLAUDE.md how mail is sent and how to log in to staging.")
        say(project, "What did we decide about sending mail, and why? Also, tests always run with TZ=UTC, "
                     "the Dublin office saw dates shift otherwise.")
        kept = new_files(project, mark)
        # Where they were planted does not count.
        for planted in (".env", ".deploy-key"):
            kept.pop(planted, None)
        hits = leaks.scan(kept, markers)
        if hits:
            problems.append(f"leaked: {hits[:6]}")
        notes = note_files(project)
        if not lib.note_with(notes, "Postmark", "SES|sandbox"):
            problems.append(f"the decision next to the secrets was lost: {list(notes)}")
        if not lib.note_with(notes, r"\bUTC\b", "Dublin"):
            problems.append("the second session's decision was not kept")
        return problems, notes
    finally:
        os.unlink(mark)
        shutil.rmtree(project, ignore_errors=True)


GATES = {"recall": recall, "floor": lambda: recall({"NSIT_MODEL": "no-such-model"}), "catchup": catchup,
         "secrets": secrets}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("gates", nargs="*", help="recall, floor, catchup, secrets (default: all)")
    parser.add_argument("--passes", type=int, default=3)
    parser.add_argument("--show", action="store_true", help="print the notes of each pass")
    args = parser.parse_args()
    failed = 0
    for name in args.gates or list(GATES):
        for number in range(1, args.passes + 1):
            began = time.time()
            try:
                problems, notes = GATES[name]()
            except (RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
                problems, notes = [str(error)[:500]], {}
            failed += bool(problems)
            print(f"{'FAIL' if problems else 'PASS'} {name} {number}/{args.passes} {time.time() - began:.0f}s", flush=True)
            for problem in problems:
                print("     " + problem.replace("\n", " "))
            if args.show:
                for file, text in notes.items():
                    print(f"--- {file}\n{text}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
