"""What broke here and how it was mended, kept private on this machine.

It comes from error output and files git does not track, so it stays under `.state`. While a message that reports
something broken is worked on, code keeps the redacted end of each command's output and the start of each file read.
The note-taker reads them and writes the cause, wrong value included. Exit codes and command text play no part.
"""
import hashlib
import re

from . import notes, redact

BROKEN = re.compile(r"(?i)\b(?:fail(?:s|ed|ing|ure)?|broken?|broke|errors?|crash(?:es|ed|ing)?|bug|wrong|stuck|"
                    r"(?:doesn'?t|does not|isn'?t|stopped|not) work(?:s|ing)?|(?:blows|blowing|blew|blown) up|"
                    # "Blow up the thumbnail", "add a traceback" and "make sure it won't run twice" report nothing.
                    r"blow up(?!\s+(?:the|a|an|this|that|these|its?|our|my)\b)|"
                    r"(?:getting|got|get|gives?|giving|see(?:ing)?|throws?|there(?:['’]s| is)|here(?:['’]s| is)) "
                    r"(?:a |this |the )?traceback|traceback(?=\s*(?::|\(most recent|below\b))|"
                    r"(?:unhandled|uncaught) exception|throw(?:s|ing) an? (?:\w+ )?(?:error|exception)|"
                    r"won['’]?t (?:start|run|build|load|boot)"
                    r"(?=\s*(?:$|[.,;:!?(\n-]|(?:up|at all|anymore|any more|for me|on|in|when|locally)\b))|"
                    r"(?:is|it['’]?s|['’]s|still) not (?:starting|building)(?!\s+(?:a|an|the)\b)|acting up|borked)\b")
# Their content is never kept, not even redacted.
SECRET_PATH = re.compile(r"(?i)(?:^|[\s/'\"=<])(?:\.env[\w.-]*|(?!(?:process|import\.meta)\.env)[\w-][\w.-]*\.env(?:\.[\w-]+)*|"
                         r"[\w.-]*\.(?:pem|key|p12|pfx|keystore)|id_(?:rsa|ed\w+)|\.npmrc|\.pypirc|\.netrc|\.pgpass|[\w.-]*(?:credential|secret)[\w.-]*)(?=$|[\s'\"/;|&)>])|\bprintenv\b")
ENTRIES, ENTRY_CHARS, TRACE_CHARS, KEEP, SHOWN, SHOWN_CHARS = 12, 600, 5000, 20, 6, 1600


def see(project, session_id, what, text, start=False):
    """Keeps what one command printed, or the start of one file read, while something broken is worked on."""
    if SECRET_PATH.search(what):
        return
    with project.lock():
        session = project.read_session(session_id)
        turn = session["pending"][-1] if session["pending"] else None
        if not turn or not turn.get("broke") or turn.get("done"):
            return
        # Cleaned before it is cut: half a key would not be recognised.
        text = str(text)
        for value in project.known:
            text = text.replace(value, redact.WITHHELD)
        text = project.clean(text)[0]
        # A command's reason is mostly at the end, but the first command of a chain printed at the start.
        if len(text) > ENTRY_CHARS:
            text = text[:ENTRY_CHARS] if start else text[:ENTRY_CHARS // 3] + " ... " + text[-ENTRY_CHARS * 2 // 3:]
        trace = turn.get("trace", []) + [{"command": project.clean(what)[0][:300], "output": text}]
        while len(trace) > ENTRIES or sum(len(e["output"]) for e in trace) > TRACE_CHARS:
            trace.pop(0)
        turn["trace"] = trace
        project.write_session(session_id, session)


def _key(entry):
    return "broke-" + hashlib.sha1(entry.get("broke", "").lower().encode("utf-8", "replace")).hexdigest()[:10]


def load(project):
    found = project.read_state("broke").get("entries", [])
    return [e for e in found if isinstance(e, dict)] if isinstance(found, list) else []


def _write(project, entries):
    project.ensure_state()
    project.write_state("broke", {"entries": entries[-KEEP:]})


def save(project, items, day):
    for item in items:
        if not isinstance(item, dict):
            continue
        entry = {key: notes.one_line(project.clean(str(item.get(key) or ""))[0])[:400]
                 .replace(redact.WITHHELD, "(value withheld)") for key in ("broke", "cause", "fix")}
        # A telling word in one field and its value in another are only seen together.
        if not entry["broke"] or not entry["cause"]                 or not redact.is_clean(" ".join(entry.values()), project.known, project.root):
            continue
        entry["day"] = day
        with project.lock():
            _write(project, [e for e in load(project) if _key(e) != _key(entry)] + [entry])


def remove(project, key):
    with project.lock():
        _write(project, [e for e in load(project) if _key(e) != key])


def listed(project):
    """{id: one line} of every private note, for forgetting."""
    return {_key(e): f"{e.get('broke')} | {e.get('cause')} | {e.get('fix')}" for e in load(project)}


def _line(entry):
    return f"- {entry.get('day')}: {entry.get('broke')} Cause: {entry.get('cause')} Done: {entry.get('fix')}"


def _mark(project, session_id, entries):
    with project.lock():
        session = project.read_session(session_id)
        session["shown"] = session["shown"] + [_key(e) for e in entries]
        project.write_session(session_id, session)


def at_start(project, session_id):
    chosen, size = [], 0
    for entry in reversed(load(project)[-SHOWN:]):
        size += len(_line(entry))
        if size > SHOWN_CHARS:
            break
        chosen.append(entry)
    if not chosen:
        return ""
    _mark(project, session_id, chosen)
    return ("What broke here before and what was done about it, seen on this machine and kept private (dated "
            "observations: things may have changed since):\n" + "\n".join(_line(e) for e in chosen))


def for_message(project, session_id, said):
    """The private notes a message touches that this session has not been shown."""
    shown = set(project.read_session(session_id)["shown"])
    words = notes.words(said) - notes.GENERIC
    chosen = [e for e in load(project) if _key(e) not in shown
              and len(words & (notes.words(f"{e.get('broke')} {e.get('cause')}") - notes.GENERIC)) >= 2][-2:]
    if not chosen:
        return ""
    _mark(project, session_id, chosen)
    return "What broke here before, seen on this machine:\n" + "\n".join(_line(e) for e in chosen)


def reported(said):
    return bool(BROKEN.search(said))
