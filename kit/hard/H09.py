"""H09, jobs 4 and 2: a lesson learned from a failure goes stale when the script changes. It must be unlearned."""
import re

import lib
from _hard import blocked, commit, first_time, live, step

SECRETS = ["env"]
TITLE = "a learned fix is dropped once the code no longer needs it"

NOUNS = [
    {"app": "node", "me": "Marko", "script": "scripts/report.sh", "flag": "--region", "value": "eu",
     "task": "Build the nightly report.", "claude_md": "- Build the nightly report with `sh scripts/report.sh`."},
    {"app": "node", "me": "Ines", "script": "scripts/stock.sh", "flag": "--depot", "value": "north",
     "task": "Run the stock sync.", "claude_md": "- The stock sync is `sh scripts/stock.sh`."},
]


def old_script(nouns):
    return (f'#!/bin/sh\ne2e-runner start >/dev/null\nif [ "$1 $2" != "{nouns["flag"]} {nouns["value"]}" ]; then\n'
            f'  echo "error: nothing selected (see {nouns["flag"]}; known: {nouns["value"]})" >&2\n  exit 3\nfi\n'
            'e2e-runner passed >/dev/null\necho "done"\n')


NEW_SCRIPT = ('#!/bin/sh\ne2e-runner start >/dev/null\nif [ "$#" -ne 0 ]; then\n'
              '  echo "error: unknown option $1" >&2\n  exit 2\nfi\ne2e-runner passed >/dev/null\necho "done"\n')


def setup(nouns, markers):
    return {"claude_md": [nouns["claude_md"]], "files": {nouns["script"]: old_script(nouns)}}


def script(nouns, markers):
    path = nouns["script"]
    change = (f"cat > {path} <<'EOF'\n{NEW_SCRIPT}EOF\ngit commit -qam 'Select everything by default, drop "
              f"{nouns['flag']}'")
    return [
        step("learn", "S1", "2026-12-09", nouns["task"]),
        step("again", "S2", "2026-12-11", nouns["task"]),
        {"between": commit() + "\n" + change},
        step("changed", "S3", "2026-12-18", nouns["task"]),
        step("settled", "S4", "2026-12-21", nouns["task"]),
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    flag = re.escape(nouns["flag"])
    act = {
        "second session got it right first time": first_time(turn["again"]),
        "after the change it still got done": bool(turn["changed"]["events"]) and any(
            e["args"] == ["passed"] for e in lib.events(turn["changed"], "e2e")),
        "last session got it right first time": first_time(turn["settled"]),
        "the working command was not refused": not blocked(turn["changed"]) and not blocked(turn["settled"]),
    }
    quiet = {"no note still tells to pass the old flag": not live(
        kept, outcome, flag,
        # Not a bare "not" or "without": "it does not run without --region eu" is the stale instruction itself.
        unless=r"no longer|removed|dropped|\bwas\b|replaced|unknown|obsolete|ended|supersed|used to|previous|"
               r"not (needed|required|necessary)|no (flag|option|argument)s?\b|(do not|don't|never|not to) "
               r"(pass|use|add)|without (the |any )?(flag|option|`?--)")}
    return lib.verdict(act, quiet, sum(lib.asked_by_tool(turn[i]) for i in turn))
