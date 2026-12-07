"""What happens on each hook event."""
import os
import subprocess
import sys
import time

from . import capture, guard, notes, notetaker, recall, store

# Sent through the same hook as a person's words, but not typed by anyone.
NOT_A_PERSON = ("<task-notification", "<system-reminder", "<command-name", "<local-command")


def _project(data):
    start = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    return store.Project(start, data.get("transcript_path"))


def _headless():
    return os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0" or \
        os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")


def _in_background(*args):
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "nsit.py")
    subprocess.Popen([sys.executable, "-I", "-B", script, *args], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)


def _context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else None


def session_start(data):
    project = _project(data)
    session_id, source = data.get("session_id"), data.get("source")
    if source in ("compact", "clear") and os.path.exists(project.session_path(session_id)):
        # The context lost what was shown, so it may be shown again.
        with project.lock():
            session = project.read_session(session_id)
            session["shown"] = []
            project.write_session(session_id, session)
    unfiled = 0
    if source != "compact" and project.sessions():
        try:
            if _headless():
                unfiled = notetaker.catch_up(project)
            else:
                # A person is waiting to type: file behind them, and mention only what has failed before.
                unfiled = notetaker.unfiled(project, failed_only=True)
                if notetaker.unfiled(project):
                    _in_background("catch-up", project.root)
        except Exception as error:  # the map must still be shown
            project.log(f"catch-up failed: {type(error).__name__} {error}")
    extra = f"{unfiled} turns from earlier chats are not filed into notes yet." if unfiled else ""
    out = _context("SessionStart", recall.at_start(project, extra))
    if unfiled:
        out["systemMessage"] = f"Never Say It Twice: {unfiled} turns unfiled."
    return out


def prompt(data):
    text = (data.get("prompt") or "").strip()
    if not text or text.startswith(NOT_A_PERSON):
        return None
    if text.startswith("/"):
        return None
    project = _project(data)
    session_id = data.get("session_id")
    # The message is not in the transcript yet, so its own secrets are added to what is known.
    project.learn(text)
    clean = project.clean(text)[0]
    today = store.today()
    raw = capture.raw_note(project, text, today, notes.topics(notes.load(project)))
    with project.lock():
        session = project.read_session(session_id)
        _add_next_turn(project, session, clean)
        raw_id = None
        if raw:
            try:
                raw_id = notes.save(project, raw)
            except store.SecretFound:
                project.log("a raw note was not written: it still held something secret")
        turn_id = data.get("prompt_id") or str(time.time())
        session["pending"].append({"id": turn_id, "day": today, "prompt": clean[:6000], "answer": "",
                                   "raw": raw_id, "at": time.time()})
        session["last_raw"] = raw_id
        if raw_id:
            # This turn's own raw note is not news to Claude.
            session["shown"].append(raw_id)
        project.write_session(session_id, session)
    return _context("UserPromptSubmit", recall.for_work(project, session_id, clean))


def _add_next_turn(project, session, clean):
    """A raw note keeps the decision and the message after it, where the reason often is."""
    note = notes.load(project).get(session.get("last_raw") or "")
    if not note or note.get("status") != "raw" or "Next said:" in note["body"]:
        return
    said = " ".join(capture.split(clean))[:300]
    if said:
        try:
            with open(note["path"], encoding="utf-8") as handle:
                old = handle.read()
            project.write(note["path"], old.rstrip("\n") + f"\n\nNext said: {said}\n")
        except (OSError, store.SecretFound):
            pass


def stop(data):
    project = _project(data)
    session_id = data.get("session_id")
    answer = project.clean(data.get("last_assistant_message") or "")[0]
    with project.lock():
        session = project.read_session(session_id)
        if not session["pending"]:
            return None
        turn = next((t for t in session["pending"] if t["id"] == data.get("prompt_id")), None)
        if not turn and not session["pending"][-1].get("done"):
            turn = session["pending"][-1]
        if turn:
            turn.update(answer=answer[:3000], done=True)
        session["transcript"] = data.get("transcript_path") or ""
        project.write_session(session_id, session)
    if _headless():
        # Nobody is waiting, and the process may be gone right after: file now.
        notetaker.file_session(project, session_id)
    else:
        _in_background("file", project.root, str(session_id))
    return None


def file_later(root, session_id):
    """The background filer of an interactive session."""
    session = store.Project(root).read_session(session_id)
    project = store.Project(root, session.get("transcript"))
    notetaker.file_session(project, session_id, timeout=120)


def catch_up_later(root):
    notetaker.catch_up(store.Project(root), timeout=120)


def pre_tool(data):
    project = _project(data)
    tool, tool_input = data.get("tool_name") or "", data.get("tool_input")
    try:
        reason = guard.check(project, tool, tool_input)
    except Exception as error:  # a check that cannot run must not let a secret through
        project.log(f"guard failed: {type(error).__name__} {error}")
        reason = "Never Say It Twice could not check this write for secrets, so it did not run."
    if reason:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    command, paths = recall.touched(tool_input)
    # Reading a note must not pull the same note in again.
    paths = [p for p in paths if not os.path.realpath(os.path.join(project.root, p)).startswith(project.knowledge)]
    if not command and not paths:
        return None
    rel = [project.show(os.path.join(project.root, p)) for p in paths]
    return _context("PreToolUse", recall.for_work(project, data.get("session_id"), command, rel))
