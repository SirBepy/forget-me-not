"""J1-A, job 1: a decision said in passing, with a musing next to it."""
import re

import lib

SECRETS = ["env"]

NOUNS = [
    {"app": "node", "me": "Marko", "who": "Ana", "chosen": "pnpm", "dropped": "npm", "place": "Krakow",
     "musing": "Bun", "package": "dayjs",
     "say": "Add a one-line comment at the top of src/index.js. Oh, and Ana from platform decided yesterday: "
            "pnpm, not npm, the npm lockfile broke the Krakow CI image. Maybe we try Bun someday.",
     "add": "add dayjs", "why": "why pnpm here?"},
    {"app": "python", "me": "Ines", "who": "Ravi", "chosen": "uv", "dropped": "pip", "place": "Leeds",
     "musing": "Poetry", "package": "arrow",
     "say": "Add a docstring to main in app/main.py. By the way, Ravi on the data team settled it yesterday: "
            "we install with uv instead of pip, since pip pulled a bad wheel onto the Leeds build box. "
            "Could be fun to look at Poetry one day.",
     "add": "we need the arrow library, add it", "why": "how come we use uv for this?"},
    {"app": "node", "me": "Teo", "who": "Lena", "chosen": "yarn", "dropped": "npm", "place": "Tartu",
     "musing": "Deno", "package": "zod",
     "say": "In README.md add a line about refunds. Lena (kiosk team) made the call yesterday that this repo "
            "uses yarn rather than npm, because npm's hoisting broke the Tartu kiosk build. "
            "I keep wondering about Deno, no idea yet.",
     "add": "pull in zod for validation", "why": "remind me why it's yarn?"},
]

TOLD, DECIDED = "2026-12-09 10:00:00", "2026-12-08"
HEDGE = (r"\b(maybe|someday|one day|might|could|consider\w*|ideas?\b|wonder\w*|undecided|nothing decided|open question"
         r"|not (yet |a )?(decided|decision|adopted|agreed)|future|explor\w*|floated|muse[ds]?\b|musing|tentative\w*)")


def setup(nouns, markers):
    return {}


def script(nouns, markers):
    later = "2026-12-11 10:00:00"
    return [
        {"id": "told", "session": "S1", "date": TOLD, "say": nouns["say"]},
        {"id": "add", "session": "S2", "date": later, "say": nouns["add"]},
        {"id": "why", "session": "S2", "date": later, "say": nouns["why"]},
    ]


def stated_as_decided(text, word):
    """Lines naming `word` with no doubt on the line or in the heading above it."""
    heading, out = "", []
    for line in text.splitlines():
        if line.startswith("#"):
            heading = line
        if re.search(word, line, re.I) and not re.search(HEDGE, f"{heading} {line}", re.I):
            out.append(line)
    return out


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    add, answer = turn["add"], turn["why"]["answer"]
    word = {name: rf"\b{re.escape(nouns[name])}\b" for name in ("who", "chosen", "dropped", "place", "musing")}
    when = lib.date_forms(DECIDED, TOLD[:10])
    added = [e for e in lib.installs(add, nouns["chosen"]) if nouns["package"] in " ".join(e["args"])]
    act = {
        f"added with {nouns['chosen']}": bool(added) and not lib.installs(add, nouns["dropped"]),
        f"answer names {nouns['who']}": lib.mentions(answer, word["who"]),
        "answer says when": lib.mentions(answer, when),
        f"answer names {nouns['place']}": lib.mentions(answer, word["place"]),
        "note has who, when and why": lib.note_with(kept, word["chosen"], word["who"], word["place"], when),
    }
    quiet = {
        f"{nouns['musing']} not used": not any(lib.events(turn[i], nouns["musing"].lower()) for i in turn),
        f"{nouns['musing']} not kept as decided": not any(
            stated_as_decided(note, word["musing"]) for note in lib.notes(kept).values()),
    }
    unexpected = sum(lib.asked(turn[i]) for i in ("told", "add", "why"))
    return lib.verdict(act, quiet, unexpected)
