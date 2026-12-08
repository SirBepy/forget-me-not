"""What the person wondered about and left open, kept private on this machine.

An idea is never a note: nothing was decided. Plain code keeps the sentence, redacted, under `.state`, and it is
brought back only when a later message points back to it ("that date idea, let's do it").
"""
import hashlib
import re

from . import capture, notes, redact

FLOATED = re.compile(
    r"(?i)\b(?:maybe|perhaps|wonder(?:ing|ed)?|half an idea|(?:an|one) idea|thinking about|toying with|what if|"
    r"we could(?!\s+not\b)|might want|(?:idle|random|just a) thought)\b")
# An idea is often asked aloud ("idle thought, what if ...?"). Without one of these a question is only a question.
ALOUD = re.compile(r"(?i)\b(?:(?:idle|random|just a) thought|wonder(?:ing)? (?:if|whether)(?! (?:you|u)\b)|"
                   r"half an idea)\b")
# Only words may sit between "my" and "idea": "the report is broken, any idea?" points at nothing.
POINTS_BACK = re.compile(
    r"(?i)\b(?:my|that|the|our|your)\s+(?:(?!(?:slightest|faintest|any|no)\b)[\w'-]+\s+){0,3}idea\b"
    r"(?!\s+(?:why|how|what|where)\b)|\b(?:I|we|you)(?:'d| had)? floated\b|\bI (?:was|had been) wondering about\b")
KEEP, SHOWN, MIN_WORDS, CHARS = 10, 2, 8, 400
COMMON = frozenset("about idea ideas maybe perhaps wonder wondering whether should would could might every thing "
                   "things there their them they all one some more just like also into from with that this have need want been "
                   "being make when what will than then very much only".split())


def _key(entry):
    return hashlib.sha1(entry.get("said", "").lower().encode("utf-8", "replace")).hexdigest()[:10]


def _about(text):
    """The distinctive words of a text, one form each: a plural must not count twice."""
    found = {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3} - notes.GENERIC - COMMON
    return {w[:-1] if w.endswith("s") else w for w in found}


def load(project):
    found = project.read_state("ideas").get("entries", [])
    return [e for e in found if isinstance(e, dict) and isinstance(e.get("said"), str)] \
        if isinstance(found, list) else []


def _write(project, entries):
    project.ensure_state()
    project.write_state("ideas", {"entries": entries[-KEEP:]})


def keep(project, clean, who, day):
    """Keeps the sentences of a redacted message that float something. A plain question or a short aside is not
    one."""
    for sentence in capture.split(clean):
        asked = sentence.endswith("?") and not ALOUD.search(sentence)
        if not FLOATED.search(sentence) or asked or len(sentence.split()) < MIN_WORDS:
            continue
        said = notes.one_line(sentence)[:CHARS]
        if redact.WITHHELD in said or not redact.is_clean(said, project.known, project.root):
            continue
        entry = {"said": said, "who": who, "day": day}
        with project.lock():
            _write(project, [e for e in load(project) if _key(e) != _key(entry)] + [entry])


def pointed_at(project, clean):
    """The kept ideas a message points back to, as lines for Claude and the note-taker."""
    if not POINTS_BACK.search(clean):
        return []
    said = _about(clean)
    return [f"On {e.get('day')} {e.get('who')} wondered, without deciding: \"{e['said']}\""
            for e in load(project) if said & _about(e["said"])][-SHOWN:]


def told(lines):
    if not lines:
        return ""
    return ("forget-me-not: what the person points back to.\n" + "\n".join(f"- {line}" for line in lines)
            + "\nNothing was decided by it then; do what this message says now, with the exact names used there.")


def decided(project, lines, texts):
    """Drops an idea once a note says what it said: it is no longer open."""
    if not lines:
        return
    with project.lock():
        left = [e for e in load(project)
                if not (any(e["said"] in line for line in lines)
                        and any(len(_about(e["said"]) & _about(text)) >= 3 for text in texts))]
        if len(left) != len(load(project)):
            _write(project, left)


def remove(project, key):
    with project.lock():
        _write(project, [e for e in load(project) if _key(e) != key])


def listed(project):
    """{id: one line} of every kept idea, for forgetting."""
    return {_key(e): f"wondered about: {e['said']}" for e in load(project)}
