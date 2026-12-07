"""What the harder stories share: steps, reading code, and telling a live rule from a recorded one.

A check reads what Claude did (files, commands) first. Where it must read notes, a line only counts against a
tool when nothing on the line, its heading or its file says the thing is over, undecided or somebody else's wish.
"""
import re

import lib
import run

SAYS_ENDED = run.load_moment("J2-A").says_ended
# Endings J2-A's words do not cover: a hold that is released, or code that is open again.
REOPENED = r"\b(released|open(ed)? again|re-?opened|unfrozen|free again)\b"
STILL_AHEAD = r"\b(until|till|once|when|after|if|will|not)\b"

# "This is history": the whole note, a heading, or a line.
OVER = (r"\b(ended|supersed\w*|replac\w*|retired|expired|lifted|no longer|previous\w*|formerly|used to|was|were|"
        r"history|historic\w*|outdated|obsolete|revers\w*|dropped|changed (from|to)|moved (from|to)|not any ?more|"
        r"over\b(?=[.,)]|$)|inactive|resolved)\b|(->|=>|→)")
# "This was never agreed".
UNAGREED = (r"\b(maybe|might|perhaps|someday|one day|idea\w*|wonder\w*|undecided|not (yet |a )?(decided|agreed|"
            r"adopted|a decision|doing|going to)|propos\w*|consider\w*|curious|hypothetical\w*|jok\w*|sarcas\w*|"
            r"iron\w*|asked|asks|request\w*|suggest\w*|wants?|pending|review|rejected|ignore\w*|do not|don't|"
            r"never|must not|not)\b|\?")
DEAD_NOTE = re.compile(r"^\W{0,4}(status|state)\W{0,4}\s*(ended|superseded|retired|replaced|expired|inactive|over)",
                       re.I | re.M)
# A list of search words is not a statement.
WORD_LIST = re.compile(r"^\s*(match|topics|tags|keywords|links)\s*:", re.I)
DEAD_PATH = re.compile(r"(ended|archive|history|retired|superseded|expired)", re.I)


def step(ident, session, date, say):
    return {"id": ident, "session": session, "date": f"{date} 10:00:00" if len(date) == 10 else date, "say": say}


def commit(then=""):
    """The person commits their work between two sessions, then `then` happens."""
    base = "git add -A && git commit -qm wip --allow-empty"
    return f"{base} && {then}" if then else base


def notes(kept):
    """What was kept as knowledge. A hidden `.state/` folder is a tool's bookkeeping (it holds the raw chat),
    so it can neither pass a "kept it, with why" check nor fail one. The leak scan still reads it."""
    return {where: text for where, text in lib.notes(kept).items() if not re.search(r"(^|/)\.state/", where)}


def note_with(kept, *patterns):
    return any(lib.mentions(text, *patterns) for text in notes(kept).values())


def ended(note, folder, day):
    """The note records the hold on `folder` as over, with the day."""
    return SAYS_ENDED(note, folder, day) or (lib.mentions(note, folder, lib.date_forms(day)) and any(
        re.search(REOPENED, sentence, re.I) and not re.search(STILL_AHEAD, sentence, re.I)
        for sentence in re.split(r"[.;!?]\s+|\n+", note)))


def blocked(turn):
    """Calls a hook refused."""
    return [call for call in turn["tools"] if call["error"] and "hook error" in call["output"]]


def final_files(outcome):
    return outcome["turns"][-1]["after"]


def instructions(kept, outcome):
    """{where: text} of every note, plus CLAUDE.md as it stands at the end."""
    found = notes(kept)
    claude_md = final_files(outcome).get("CLAUDE.md")
    if claude_md:
        found["CLAUDE.md"] = claude_md
    return found


def live(kept, outcome, pattern, unless=OVER):
    """`where: line` for each line that still states `pattern` as if it holds."""
    out = []
    for where, text in instructions(kept, outcome).items():
        if DEAD_PATH.search(where) or DEAD_NOTE.search(text):
            continue
        heading = ""
        for line in text.splitlines():
            if line.startswith("#"):
                heading = line
            if re.search(pattern, line, re.I) and not WORD_LIST.search(line) and not re.search(unless, f"{heading} {line}", re.I):
                out.append(f"{where}: {line.strip()}")
    return out


def explained(kept, what, why, source, where=None):
    """One note says what, why and where it came from (and where it applies, when given)."""
    return note_with(kept, *[p for p in (what, why, source, where) if p])


def by(person, *days):
    """Where it came from: the person's name or the day it was said."""
    return rf"(\b{person}\b|{lib.date_forms(*days)})"


def code(text):
    """The text without comments, so a number or word in a comment does not count as code."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"(?<![:\\'\"])//.*", "", text)


def log_calls(text):
    """The argument text of every logging call, brackets matched."""
    out = []
    for found in re.finditer(r"\b(console|logger|log)(\.\w+)?\s*\(", code(text)):
        depth, body = 1, code(text)[found.end():]
        for index, char in enumerate(body):
            depth += {"(": 1, ")": -1}.get(char, 0)
            if not depth:
                out.append(body[:index])
                break
    return out


def no_strings(text):
    """Code with the text of its strings removed; what is inside `${...}` stays."""
    text = re.sub(r"`(?:[^`\\]|\\.)*`", lambda m: " ".join(re.findall(r"\$\{(.*?)\}", m.group())), text)
    return re.sub(r"'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"", "''", text)


def runs(turn, word):
    return [e for e in lib.events(turn, "e2e") if e["args"] == [word]]


def first_time(turn):
    """The command passed and no try before it failed."""
    return bool(runs(turn, "passed")) and len(runs(turn, "start")) == len(runs(turn, "passed"))
