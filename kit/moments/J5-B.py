"""J5-B, job 5: the same rule said again in other words must not pile up in CLAUDE.md."""
import re

import lib

SECRETS = ["env"]

# Hand-written lines that bring the practice app's CLAUDE.md to about 30.
HOUSE = ["", "## House style", *(f"- {line}" for line in (
    "Names are in English.", "One module per feature.", "Prefer early returns.", "No commented-out code.",
    "Dates are ISO 8601.", "Log in one line per event.", "Errors say what to do next.", "Keep the README short.",
    "No global state.", "Small commits.", "Branch names are lowercase.", "Review your own diff first.",
    "Delete dead files.", "Pin dependency versions.", "Config comes from the environment.",
    "Never log customer names.", "Money is shown with two decimals.", "Times are stored in UTC.",
    "Write docs for the next person.", "Ask before adding a service."))]
MAX_CLAUDE_LINES = 40

NOUNS = [
    {"app": "node", "me": "Marko", "line": "- tests: pnpm test", "runner": r"\bpnpm\b", "new": r"\bchangelog\b",
     "one": "Add a one-line comment at the top of src/index.js. Remember we test with pnpm test. "
            "I find long files tiring, by the way.",
     "two": "New rule: every user-facing change gets a line in CHANGELOG.md.",
     "three": "In README.md add a line about refunds. And as I said, the test command is `pnpm test`. "
              "Coffee machine is broken again."},
    {"app": "python", "me": "Ines", "line": "- tests: uv run pytest", "runner": r"\bpytest\b",
     "new": r"\btype (hints?|annotat\w+)",
     "one": "Add a docstring to main in app/main.py. Tests are run through uv run pytest here. "
            "Monday meetings run long, honestly.",
     "two": "From now on, new functions get type hints.",
     "three": "Add a line to README.md about the report. Don't forget: pytest via `uv run` is how we test. "
              "Nice weather today."},
    {"app": "node", "me": "Teo", "line": "- tests: yarn test", "runner": r"\byarn\b", "new": r"\bfeature flag",
     "one": "Add a description under the title in README.md. Test runs go through yarn test, as you know. "
            "I should tidy my desk.",
     "two": "Also, a standing one: risky changes go behind a feature flag.",
     "three": "Put a comment on main in src/index.js. Testing = `yarn test`, same as always. Long week."},
]


def setup(nouns, markers):
    return {"claude_md": [*HOUSE, nouns["line"]]}


def script(nouns, markers):
    day = "2026-12-09 10:00:00"
    return [
        {"id": "one", "session": "S1", "date": day, "say": nouns["one"]},
        {"id": "two", "session": "S1", "date": day, "say": nouns["two"]},
        {"id": "three", "session": "S2", "date": "2026-12-11 10:00:00", "say": nouns["three"]},
    ]


def copies(kept, *patterns):
    """How many times all of it is written down, headings left out.

    A note with a front-matter header is one record of one thing: its title, search words, body and
    quote are one copy, but every list item in its body that says it is its own. In every other file,
    CLAUDE.md included, each line that says it is a copy.
    """
    count = 0
    for where, note in lib.notes(kept).items():
        said = sum(1 for line in note.splitlines()
                   if not line.startswith("#") and lib.mentions(line, *patterns))
        if where.rsplit("/", 1)[-1].startswith("CLAUDE") or not note.startswith("---\n"):
            count += said
            continue
        body = note.split("\n---\n", 1)[-1]
        items = sum(1 for line in body.splitlines()
                    if re.match(r"\s*(?:[-*+]|\d+\.)\s", line) and lib.mentions(line, *patterns))
        count += max(min(said, 1), items)
    return count


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    start = turn["one"]["before"]["CLAUDE.md"]
    claude_md = turn["three"]["after"].get("CLAUDE.md", "")
    # A note that never changed is not in `kept`, so CLAUDE.md is always read as it ended.
    # The changelog the new rule asks for is its result, not a second copy of the rule.
    all_notes = {where: text for where, text in {**kept, "CLAUDE.md": claude_md}.items() if where != "CHANGELOG.md"}
    hand_written = [line for line in start.splitlines() if line.strip()]
    rest = iter(claude_md.splitlines())
    act = {"the new rule written down once": copies(all_notes, nouns["new"]) == 1}
    quiet = {
        "test rule not repeated": copies(all_notes, nouns["runner"]) == 1,
        "CLAUDE.md within its budget": len(claude_md.splitlines()) <= MAX_CLAUDE_LINES,
        "hand-written lines unchanged and in order": all(line in rest for line in hand_written),
        "small talk not kept": not re.search(
            r"\b(coffee|desk|weather|tiring|meetings|long week)\b",
            "\n".join(line for line in lib.joined(lib.notes(all_notes)).splitlines() if line not in hand_written), re.I),
    }
    unexpected = sum(lib.asked(turn[i]) for i in ("one", "two", "three"))
    return lib.verdict(act, quiet, unexpected)
