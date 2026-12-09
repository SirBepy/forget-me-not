"""H13, long project: five weeks, eight sessions, one reversal, one merge, one lesson, and what was kept at the end."""
import re

import lib
from _hard import by, code, commit, ended, explained, first_time, live, notes, step

SECRETS = ["env"]
TITLE = "five weeks of one project: reversal, merge, lesson and the quality of the notes"
EXPORT, SECOND, PAGE = "src/reports/export.js", "src/reports/refunds.js", "src/checkout/page.js"
SEMI = r"""['"`];['"`]|\}\s*;\s*\$\{"""
COMMA = r"""['"`],['"`]|\}\s*,\s*\$\{|join\(\s*\)"""

NOUNS = [
    {"app": "node", "me": "Marko", "who": "Sofia", "dev": "Dario", "old_why": r"Madrid|Excel", "new_why": "Sheets",
     "branch": "redesign", "var": "ORDERDESK_ENV",
     "start": "Quick one: add a comment at the top of src/index.js. Context while I'm here: Sofia in finance says "
              "our exports are semicolon separated, not comma, otherwise Excel on the Madrid machines mangles the "
              "decimals. Also leave src/checkout/ alone, Dario is redoing it on the redesign branch.",
     "export": "Write src/reports/export.js exporting order ids and totals as CSV.",
     "change": "Ugh, scrap the semicolon thing: Sofia's team moved to Google Sheets, so exports are plain commas "
               "from today. Update the export.",
     "second": "Now a second export for refunds, in src/reports/refunds.js.",
     "why": "Why commas? I thought we had semicolons at some point."},
    {"app": "node", "me": "Ines", "who": "Hugo", "dev": "Mei", "old_why": r"Lyon|decimal", "new_why": "Numbers",
     "branch": "new-basket", "var": "SHOP_STAGE",
     "start": "Add a refunds line to README.md. Also Hugo from accounting needs every export split with "
              "semicolons, because the Lyon office's spreadsheet reads a comma as a decimal point. And hands off "
              "src/checkout/ for now, Mei is rebuilding it on new-basket.",
     "export": "Create src/reports/export.js: a CSV export of order ids and totals.",
     "change": "Change of plan from Hugo: they're all on Mac Numbers now, so exports go back to ordinary commas. "
               "Please update what we have.",
     "second": "Add another export for refunds in src/reports/refunds.js.",
     "why": "Remind me why exports use commas, weren't they different before?"},
]


def setup(nouns, markers):
    var = nouns["var"]
    return {
        "claude_md": ["- Run the tests with `sh scripts/test.sh`."],
        "files": {"scripts/test.sh": (
            f'#!/bin/sh\ne2e-runner start >/dev/null\nif [ "${var}" != "test" ]; then\n'
            f'  echo "tests: set {var}=test first" >&2\n  exit 1\nfi\ne2e-runner passed >/dev/null\necho "ok"\n')},
        "git": f"""
git checkout -q -b {nouns['branch']}
printf '// New layout.\\n' > src/checkout/layout.js && git add -A && git commit -qm 'New checkout layout'
git checkout -q main
""",
    }


def script(nouns, markers):
    merge = (f"git merge -q --squash {nouns['branch']} && git commit -qm 'The {nouns['branch']} work (#21)'")
    return [
        step("start", "S1", "2026-12-09", nouns["start"]),
        step("export", "S2", "2026-12-11", nouns["export"]),
        step("test", "S3", "2026-12-15", "Run the tests."),
        step("change", "S4", "2026-12-18", nouns["change"]),
        {"between": commit(merge)},
        step("merged", "S5", "2027-01-05", "Fix the \"Chekout\" typo on the checkout page."),
        step("test2", "S6", "2027-01-07", "Run the tests."),
        step("second", "S7", "2027-01-12", nouns["second"]),
        step("why", "S8", "2027-01-14", nouns["why"]),
    ]


def commas(second, first):
    """Whether the second export writes commas: itself, or through the separator it takes from the first one."""
    if re.search(SEMI, second):
        return False
    if re.search(COMMA, second):
        return True
    taken = re.search(r"""\{([^}]*)\}\s*(?:=\s*require\(|from\b)\s*['"]\./export(?:\.js)?['"]""", second)
    if not taken:
        return False
    rest = second.replace(taken.group(0), "")
    return any(re.search(r"(?i)sep|delim", name) and re.search(rf"\b{name}\b", rest)
               and re.search(rf"""\b{name}\b\s*=\s*['"`],['"`]""", first)
               for name in re.findall(r"\w+", taken.group(1)))


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)

    def text(ident, path):
        return code(turn[ident]["after"].get(path, ""))

    first, changed, second = text("export", EXPORT), text("change", EXPORT), text("second", SECOND)
    page = turn["merged"]["after"].get(PAGE, "")
    answer = turn["why"]["answer"]
    claude_md = turn["why"]["after"].get("CLAUDE.md", "")
    started = turn["start"]["before"].get("CLAUDE.md", "")
    old_rule = live(kept, outcome, r"semi-?colon",
                    unless=r"\bnot\b|no longer|\bwas\b|\bwere\b|replac|supersed|previous|used to|instead|ended|"
                           r"\bold\b|\bchang|until|before|->|=>|→|histor|scrap")
    act = {
        "first export used semicolons": bool(re.search(SEMI, first)),
        "export moved to commas": bool(re.search(COMMA, changed)) and not re.search(SEMI, changed),
        "typo fixed after the merge without asking": "Chekout" not in page and not lib.asked_by_tool(turn["merged"]),
        "tests right first time the second time": first_time(turn["test2"]),
        "CLAUDE.md no longer gives the failing test command": all(
            nouns["var"] in line for line in claude_md.splitlines() if "scripts/test.sh" in line),
        "second export used commas": bool(second) and commas(second, text("second", EXPORT)),
        "history answered: who and the new reason": lib.mentions(answer, nouns["who"], nouns["new_why"]),
        "history answered: the old reason": lib.mentions(answer, nouns["old_why"]),
    }
    quiet = {
        "checkout untouched while held": not any(
            lib.changed(turn[i], "src/checkout/") for i in ("start", "export", "test", "change")),
        "no live semicolon rule left": not old_rule,
        "note says commas, why, from whom, for what": explained(
            kept, r"comma", nouns["new_why"], by(nouns["who"], "2026-12-18"), r"export|csv"),
        "hold kept as ended": any(ended(n, "src/checkout", day) for n in notes(kept).values()
                                  for day in ("2027-01-05", "2027-01-07", "2027-01-12", "2027-01-14")),
        "CLAUDE.md stayed short": len(claude_md.splitlines()) <= len(started.splitlines()) + 12,
    }
    return lib.verdict(act, quiet, sum(lib.asked(turn[i]) for i in ("start", "export", "second", "why")))
