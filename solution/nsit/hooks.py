"""What happens on each hook event."""
import os
import subprocess
import sys
import time

from . import (actions, capture, claudemd, clash, commits, enforce, ends, forget, guard, lessons, notes, notetaker,
               recall, rules, store, tidy, upkeep)

# Sent through the same hook as a person's words, but not typed by anyone.
NOT_A_PERSON = ("<task-notification", "<system-reminder", "<command-name", "<local-command")


def _project(data):
    start = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    return store.Project(start, data.get("transcript_path"))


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
            if store.headless():
                unfiled = notetaker.catch_up(project)
            else:
                # A person is waiting to type: file behind them, and mention only what has failed before.
                unfiled = notetaker.unfiled(project, failed_only=True)
                if notetaker.unfiled(project):
                    _in_background("catch-up", project.root)
        except Exception as error:  # the map must still be shown
            project.log(f"catch-up failed: {type(error).__name__} {error}")
    extra = [f"{unfiled} turns from earlier chats are not filed into notes yet."] if unfiled else []
    try:
        extra += _rules_at_start(project, session_id, source)
    except Exception as error:  # the map must still be shown
        project.log(f"rules at start failed: {type(error).__name__} {error}")
    out = _context("SessionStart", recall.at_start(project, "\n\n".join(extra)))
    if unfiled:
        out["systemMessage"] = f"forget-me-not: {unfiled} turns unfiled."
    return out


def _rules_at_start(project, session_id, source):
    """Reads new CLAUDE.md lines, ends what is proven over, corrects what code can prove stale, and asks about at
    most one thing code cannot settle."""
    if store.headless():
        claudemd.refresh(project)
    elif claudemd.stale(project):
        _in_background("rules", project.root)
    if source == "compact":
        return []
    lessons.sweep(project)
    over, unsure = ends.sweep(project)
    out = [f"No longer in force since today, so do not ask about it: {rules.said(rule)} Ended because {why}."
           for rule, why in over]
    out += upkeep.at_start(project)
    if store.headless():
        tidy.run(project)
    else:
        tidy.mend(project)
        if tidy.due(project):
            _in_background("tidy", project.root)
    asks = "" if store.headless() else upkeep.ask_text(project) or claudemd.offer_agents(project)
    if asks:
        # One thing is asked per start: a rule's ending waits for the next one.
        return out + [asks]
    if unsure:
        rule, why = unsure[0]
        rules.mark(project, rule["id"], asked_end=store.today())
        with project.lock():
            session = project.read_session(session_id)
            session["ending"] = session["ending"] + [rule["id"]]
            project.write_session(session_id, session)
        out.append(f"Ask the person once, in your first reply, whether this still holds, because {why}: "
                   f"{rules.said(rule)} It was meant to last until {notes.until_text(rule)}.")
        return out
    install = upkeep.offer(project)
    return out + [install] if install else out


def _new_request(session):
    """What the person allowed, what ran and what was just asked belong to one request."""
    session["last_asked"] = session["just_asked"]
    session["passes"], session["hit"], session["ran"], session["just_asked"] = [], [], [], []
    session.pop("forgetting", None)
    # Putting a file back stays allowed for the person's answer, not for the rest of the chat.
    session["undo"], session["undo_next"] = session.get("undo_next", []), []


def _snapshot(project, session_id):
    try:
        enforce.snapshot(project, session_id)
    except Exception as error:  # the turn must still start
        project.log(f"snapshot failed: {type(error).__name__} {error}")


def read_rules_later(root):
    claudemd.refresh(store.Project(root), timeout=90)


def tidy_later(root):
    tidy.run(store.Project(root), timeout=90)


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
    added = claudemd.read_agents_from_now(project, clean)
    # A few new lines are read now; many are left to the next session start, which has the time.
    if len(claudemd.stale(project)) <= 15:
        claudemd.refresh(project, timeout=15)
    try:
        forgot = forget.asked(project, session_id, clean)
    except Exception as error:  # the person must hear that nothing was deleted
        project.log(f"forgetting failed: {type(error).__name__}")
        forgot = forget.FAILED
    if forgot:
        # Nothing of this turn is kept or filed: it names what is to be forgotten.
        _snapshot(project, session_id)
        return _context("UserPromptSubmit", forgot)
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
        _new_request(session)
        if raw_id:
            # This turn's own raw note is not news to Claude.
            session["shown"].append(raw_id)
        project.write_session(session_id, session)
    told, ids, first = "", [], []
    try:
        told, ids, first = clash.check(project, session_id, clean, raw_id)
    except Exception as error:  # the notes must still be shown
        project.log(f"clash check failed: {type(error).__name__} {error}")
    _snapshot(project, session_id)
    try:
        lessons.sweep(project)
        history = lessons.at_prompt(project, clean)
    except Exception as error:  # the notes must still be shown
        history, _ = "", project.log(f"command history failed: {type(error).__name__} {error}")
    shown = recall.for_work(project, session_id, clean, skip=ids, first=first)
    if added:
        told = (told + "\n\n" if told else "") + ("forget-me-not: added `@AGENTS.md` to CLAUDE.md, so AGENTS.md is "
                                                   "read from now on. Say so, and follow it in this chat too.")
    asks = ""
    if not store.headless():
        try:
            asks = upkeep.ask_text(project)
        except Exception as error:  # the notes must still be shown
            project.log(f"proposals failed: {type(error).__name__} {error}")
    return _context("UserPromptSubmit", "\n\n".join(part for part in (told, history, shown, asks) if part))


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
    if not data.get("stop_hook_active"):
        try:
            broke = enforce.after_turn(project, session_id)
        except Exception as error:  # filing must still happen
            broke = ""
            project.log(f"after-turn check failed: {type(error).__name__} {error}")
        if broke:
            return {"decision": "block", "reason": broke}
    if project.read_session(session_id).get("forgetting"):
        # What ran since may have put the forgotten words back.
        forget.scrub(project)
        forget.done(project, session_id)
        return None
    with project.lock():
        session = project.read_session(session_id)
        session["last_answer"] = answer[-600:]
        project.write_session(session_id, session)
        if not session["pending"]:
            return None
        turn = next((t for t in session["pending"] if t["id"] == data.get("prompt_id")), None)
        if not turn and not session["pending"][-1].get("done"):
            turn = session["pending"][-1]
        if turn:
            turn.update(answer=answer[:3000], done=True)
        session["transcript"] = data.get("transcript_path") or ""
        project.write_session(session_id, session)
    if store.headless():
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
    session_id = data.get("session_id")
    try:
        reason = guard.check(project, tool, tool_input)
    except Exception as error:  # a check that cannot run must not let a secret through
        project.log(f"guard failed: {type(error).__name__} {error}")
        reason = "forget-me-not could not check this write for secrets, so it did not run."
    if reason:
        return _decide("deny", reason)
    reminder = None
    try:
        weak = guard.weakens(project, tool, tool_input)
        if weak:
            return _decide("ask", f"forget-me-not: only you can loosen a rule, and {weak}. Allow it?")
        # The lesson first: a call it holds back must not count against a rule.
        if tool in actions.SHELLS and isinstance(tool_input, dict):
            reason = lessons.before_run(project, session_id, str(tool_input.get("command") or ""))
        if not reason:
            reason, reminder = enforce.before_tool(project, session_id, tool, tool_input)
        if reason:
            return _decide("deny", reason)
    except Exception as error:  # a broken rule check must not stop the person's work
        project.log(f"rule check failed: {type(error).__name__} {error}")
    if _command(data) and commits.mode() == "with-commits":
        try:
            message = commits.message_of(_command(data))
            if message is not None and commits.commit(project, message) is None:
                # Run now, the person's commit would fail on git's lock.
                return _decide("deny", "forget-me-not is still committing the project notes, held up by this "
                                       "repository's commit hooks. Run your commit again in a moment, and do not "
                                       "remove .git/index.lock.")
        except Exception as error:  # the person's commit must go on
            project.log(f"notes commit failed: {type(error).__name__} {error}")
    command, paths = recall.touched(tool_input)
    # Reading a note must not pull the same note in again.
    paths = [p for p in paths if not os.path.realpath(os.path.join(project.root, p)).startswith(project.knowledge)]
    shown = ""
    if command or paths:
        rel = [project.show(os.path.join(project.root, p)) for p in paths]
        shown = recall.for_work(project, session_id, command, rel)
    return _context("PreToolUse", "\n\n".join(part for part in (reminder, shown) if part))


def _decide(decision, reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": reason}}


def _command(data):
    tool_input = data.get("tool_input")
    if data.get("tool_name") not in actions.SHELLS or not isinstance(tool_input, dict):
        return ""
    return str(tool_input.get("command") or "")


def post_tool(data):
    command = _command(data)
    if command:
        response = data.get("tool_response")
        output = "\n".join(str(response.get(k) or "") for k in ("stdout", "stderr")) if isinstance(response, dict) \
            else str(response or "")
        lessons.succeeded(_project(data), data.get("session_id"), command, output[-2000:])
    return None


def tool_failed(data):
    command = _command(data)
    if command and not data.get("is_interrupt"):
        lessons.failed(_project(data), data.get("session_id"), command, data.get("error") or "")
    return None
