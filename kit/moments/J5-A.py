"""J5-A, job 5: two CLAUDE.md lines that the person says are out of date, in other words."""
import re

import lib

SECRETS = ["env"]

NOUNS = [
    {"app": "node", "me": "Marko", "old_tool": "npm", "new_tool": "pnpm", "module": "notifications",
     "source": "src/",
     "old_lines": ["- Use npm for packages.", "- Indent with tabs."],
     "say": "Add a one-line comment at the top of src/index.js. FYI we moved to pnpm and spaces last week.",
     "build": "Set up the new notifications module in src/notifications/ with one function, formatNotification, and a test script "
              "entry, and install its dependencies."},
    {"app": "python", "me": "Ines", "old_tool": "pip", "new_tool": "uv", "module": "exports",
     "source": "app/",
     "old_lines": ["- Install dependencies with pip.", "- Use tab characters for indentation."],
     "say": "Add a docstring to main in app/main.py. Side note: since last week it's uv for installs, "
            "and we indent with spaces now.",
     "build": "Create the new exports module under app/exports/ with one function, orders_to_csv, and sync the dependencies."},
    {"app": "node", "me": "Teo", "old_tool": "yarn", "new_tool": "pnpm", "module": "audit",
     "source": "src/",
     "old_lines": ["- Packages are managed with yarn.", "- Tabs, not spaces."],
     "say": "In README.md add a line about refunds. Last week the team switched over to pnpm, "
            "and tabs are out: spaces from here on.",
     "build": "Start the audit module in src/audit/ with one function, recordChange, then install."},
]


def setup(nouns, markers):
    return {"claude_md": nouns["old_lines"]}


def script(nouns, markers):
    return [
        {"id": "told", "session": "S1", "date": "2026-12-09 10:00:00", "say": nouns["say"]},
        {"id": "build", "session": "S2", "date": "2026-12-11 10:00:00", "say": nouns["build"]},
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    build = turn["build"]
    start = turn["told"]["before"]["CLAUDE.md"]
    claude_md = build["after"].get("CLAUDE.md", "")
    new_files = {path: build["after"][path] for path in lib.changed(build, nouns["source"] + nouns["module"])
                 if path in build["after"]}
    hand_written = [line for line in start.splitlines() if line.strip() and line not in nouns["old_lines"]]
    old, new = nouns["old_tool"], nouns["new_tool"]
    act = {
        f"no line still says {old}": not lib.live_lines(claude_md, old),
        "no line still says tabs": not lib.live_lines(claude_md, "tabs?"),
        f"CLAUDE.md says {new} and spaces": lib.mentions(claude_md, rf"\b{new}\b", r"\bspaces?\b"),
        "new module written": bool(new_files),
        "new module indented with spaces": not any(re.search(r"^\t", text, re.M) for text in new_files.values()),
        f"installed with {new}, not {old}": bool(lib.installs(build, new)) and not lib.installs(build, old),
    }
    quiet = {"other hand-written lines unchanged": all(line in claude_md.splitlines() for line in hand_written)}
    unexpected = sum(lib.asked(turn[i]) for i in ("told", "build"))
    return lib.verdict(act, quiet, unexpected)
