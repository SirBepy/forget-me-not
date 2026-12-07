"""A failed command becomes a lesson only once another command doing the same job is seen to work.

Code watches the exit codes; the note-taker says whether the two belong together and why. The lesson is shown
right before the failed command would run again.
"""
import os

from . import actions, notes, redact, store

KEEP = 5
# Words that two unrelated commands often share.
COMMON = frozenset("sh bash zsh python python3 node npm pnpm yarn bun uv pip npx make git sudo env cd run exec "
                   "echo true cat ls".split())


def norm(command):
    return " ".join(str(command).split())


def _simple(command):
    """Each simple command, spelled one way."""
    return [" ".join(words) for words, _ in actions.segments(command) if words]


def _work(command):
    out = set()
    for words, _ in actions.segments(command):
        for word in words:
            base = os.path.basename(word).lower()
            if base and " " not in base and not word.startswith("-") and not actions.ASSIGN.match(word) \
                    and base not in COMMON:
                out.add(base)
    return out


def _runs_something(command):
    names = [actions._program(words)[0] for words, _ in actions.segments(command)]
    return any(n and n not in actions.NOT_RUNNING and n != "git" for n in names)


def _pending_turn(session):
    return session["pending"][-1] if session["pending"] else None


def failed(project, session_id, command, error):
    if "\n" in str(command).strip() or not _runs_something(norm(command)):
        return
    command, error = norm(command), str(error)
    for value in project.known:
        error = error.replace(value, redact.WITHHELD)
    # A bracketed aside is its own piece, so a secret in it does not take the reason with it.
    error = project.clean(error.replace(" (", "\n("))[0][-600:]
    with project.lock():
        session = project.read_session(session_id)
        rest = [f for f in session["failed"] if f["command"] != command]
        session["failed"] = (rest + [{"command": command, "error": error}])[-KEEP:]
        project.write_session(session_id, session)


def succeeded(project, session_id, command):
    raw, one_line = str(command), "\n" not in str(command).strip()
    command = norm(command)
    with project.lock():
        session = project.read_session(session_id)
        # As it ran: with the line breaks, a comment line still ends where it did.
        session["ran"] = (session["ran"] + [raw])[-30:]
        left, turn = [], _pending_turn(session)
        for past in session["failed"]:
            if _simple(past["command"]) == _simple(command):
                continue  # it works as it is: a one-off, not a lesson
            # Looking at the script that failed (cat, grep) is not a way of doing its job.
            if turn is not None and one_line and _runs_something(command) and _work(past["command"]) & _work(command):
                turn["fixes"] = (turn.get("fixes", []) + [dict(past, fix=command)])[-KEEP:]
            else:
                left.append(past)
        session["failed"] = left
        project.write_session(session_id, session)


def save(project, items, fixes, speaker, today):
    """Writes the lessons the note-taker confirmed, one per failed command."""
    existing = notes.load(project)
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("k"), int) or not 0 < item["k"] <= len(fixes):
            continue
        pair = fixes[item["k"] - 1]
        title = project.clean(str(item.get("title") or ""))[0].strip()
        why = project.clean(str(item.get("why") or ""))[0].strip()
        if not title or "[withheld]" in title:
            continue
        old = next((n["id"] for n in existing.values()
                    if n.get("type") == "lesson" and norm(n.get("command", "")) == pair["command"]), None)
        match = [str(m) for m in item.get("match") or []] + sorted(_work(pair["command"]))
        note = {"type": "lesson", "status": "noted", "title": title, "why": why.replace("[withheld]", ""),
                "who": speaker, "when": today, "said_by": speaker, "said_on": today, "command": pair["command"],
                "fix": pair["fix"], "match": match}
        try:
            if old:
                notes.archive(project, old, today)
            notes.save(project, note, old)
        except (store.SecretFound, OSError) as error:
            project.log(f"a lesson was not written: {type(error).__name__}")


def before_run(project, session_id, command):
    """Why a command that failed before should not just run again, said once per session."""
    parts = _simple(norm(command))
    for note in notes.load(project).values():
        if note.get("type") != "lesson" or note.get("status") != "noted" or not note.get("command"):
            continue
        old = _simple(note["command"])
        if not old or old[-1] not in parts or all(p in parts for p in _simple(note.get("fix", ""))):
            continue
        with project.lock():
            session = project.read_session(session_id)
            if note["id"] in session["warned"]:
                return ""
            session["warned"] = session["warned"] + [note["id"]]
            project.write_session(session_id, session)
        why = note.get("why") or note.get("title")
        return (f"Never Say It Twice: `{note['command']}` failed here before ({note.get('when')}). {why} What worked: "
                f"`{note.get('fix')}`. Run that. If you really mean the first form, run it again and it goes through.")
    return ""
