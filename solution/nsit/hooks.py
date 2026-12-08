"""What happens on each hook event."""
import os
import subprocess
import sys
import time

from . import (actions, branches, capture, cards, claudemd, clash, commits, enforce, ends, forget, guard, habits, ideas,
               incidents, lessons, notes, notetaker, personal, recall, rules, store, tidy, upkeep)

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
            session["shown"], session["branch_shown"] = [], []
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
    try:
        broke = incidents.at_start(project, session_id)
        extra = ([broke] if broke else []) + extra
    except Exception as error:  # the map must still be shown
        project.log(f"private notes at start failed: {type(error).__name__} {error}")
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
    personal.compare(project)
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
    torn = None if store.headless() else personal.to_ask(project)
    if torn:
        personal.asked(project, torn["id"])
        _asking(project, session_id, torn["id"])
        return out + [_torn(project, session_id, torn, early=True)]
    if unsure:
        rule, why = unsure[0]
        rules.mark(project, rule["id"], asked_end=store.today())
        _asking(project, session_id, rule["id"])
        meant = f"{rules.said(rule)} It was meant to last until {notes.until_text(rule)}."
        card = cards.also(project, session_id, "ending", "Still true?", f"Does this still hold? {meant}", [
            ("It still holds", "Keep following it.", "keep"), ("It is over", "End the rule.", "off")],
            [rule["id"]], early=True)
        out.append(f"Ask the person once, in your first reply, whether this still holds, because {why}: {meant}{card}")
        return out
    install = upkeep.offer(project)
    return out + [install] if install else out


def _asking(project, session_id, rule_id):
    """The person's next message is read as an answer about this rule."""
    with project.lock():
        session = project.read_session(session_id)
        session["ending"] = session["ending"] + [rule_id]
        project.write_session(session_id, session)


def _torn(project, session_id, rule, early=False):
    """The question about a preference that contradicts this project, with its card."""
    said = personal.question(project, rule)
    theirs = [item["id"] for item in rules.active(project) + list(notes.load(project).values())
              if not item.get("personal") and item.get("title") == rule["against"]]
    if not theirs:
        return said
    question = (f"Your preference \"{rule.get('title')}\" (all projects) contradicts this project's "
                f"\"{rule['against']}\". Which should this project follow?")
    return said + cards.also(project, session_id, "preference", "Preference", question, [
        ("This project's", "Drop my preference in this project.", "off"),
        ("Mine, this once", "Set the project's rule aside for this request only.", "mine")],
        [rule["id"]], early=early, mine=theirs)


def _preference(project, session_id, clean):
    """(what to tell Claude, the id kept, what is left of the message) for words meant for all projects."""
    title, rest = personal.stated(clean)
    if not title:
        return "", None, clean
    try:
        note_id = personal.keep(project, title, clean)
        rules.mark(project, note_id, ended="")
        personal.compare(project, timeout=10)
    except (store.SecretFound, OSError, TimeoutError) as error:
        project.log(f"a preference was not written: {type(error).__name__}")
        return ("forget-me-not could not keep this for all projects: say so.", None, clean)
    told = (f"forget-me-not kept this for all the person's projects, in their own folder: \"{title}\". Follow it "
            "here too. It is not a note of this project: do not write it into the project or its CLAUDE.md.")
    rule = next((r for r in personal.rules(project) if r["id"] == note_id and r["against"]), None)
    if rule:
        personal.asked(project, note_id)
        _asking(project, session_id, note_id)
        told += " " + _torn(project, session_id, rule)
    return told, note_id, rest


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
    with project.lock():
        session = project.read_session(session_id)
        if session["cards"] or session["refused"]:
            cards.expire(session)
            project.write_session(session_id, session)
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
    offered = project.read_session(session_id).get("habit_offered", "")
    mine, mine_id, rest = _preference(project, session_id, clean)
    # What was said for all projects makes no note in this one.
    topics = notes.topics(notes.load(project))
    raw = capture.raw_note(project, rest if mine_id else text, today, topics) if rest else None
    floated = []
    try:
        # Looked up before this message's own sentences are kept: it cannot point back to itself.
        floated = ideas.pointed_at(project, rest)
        ideas.keep(project, rest, project.speaker(), today)
    except Exception as error:  # the turn must still start
        project.log(f"ideas failed: {type(error).__name__} {error}")
    with project.lock():
        session = project.read_session(session_id)
        _add_next_turn(project, session, rest)
        raw_id = None
        if raw:
            try:
                raw_id = notes.save(project, raw)
            except store.SecretFound:
                project.log("a raw note was not written: it still held something secret")
        turn_id = data.get("prompt_id") or str(time.time())
        branch = branches.current(project)
        session["pending"].append({"id": turn_id, "day": today, "prompt": rest[:6000], "answer": "",
                                   "raw": raw_id, "at": time.time(), "broke": incidents.reported(rest),
                                   "skip": not rest, "floated": floated, "branch": branch})
        session["last_raw"] = raw_id
        _new_request(session)
        if raw_id:
            # This turn's own raw note is not news to Claude.
            session["shown"].append(raw_id)
        project.write_session(session_id, session)
    told, ids, first = "", [], []
    try:
        told, ids, first = clash.check(project, session_id, clean, mine_id or raw_id)
    except Exception as error:  # the notes must still be shown
        project.log(f"clash check failed: {type(error).__name__} {error}")
    _snapshot(project, session_id)
    try:
        lessons.sweep(project)
        lessons.corrected(project, clean)
        history = lessons.at_prompt(project, clean)
    except Exception as error:  # the notes must still be shown
        history, _ = "", project.log(f"command history failed: {type(error).__name__} {error}")
    habit = broke = ""
    try:
        habits.answered(project, offered, clean)
        habit, command = habits.at_prompt(project, clean)
        if habit and habits.RISKY.search(command):
            habit += cards.also(project, session_id, "habit", "Habit", f"Run `{command}` this time too?", [
                ("Yes, run it", "Run it now.", "run"), ("No", "Leave it, and stop offering it.", "no")],
                command=command)
        habit = habit or habits.again(project, clean)
        broke = incidents.for_message(project, session_id, clean)
        with project.lock():
            session = project.read_session(session_id)
            session["habit_offered"] = command
            project.write_session(session_id, session)
    except Exception as error:  # the notes must still be shown
        project.log(f"habits failed: {type(error).__name__} {error}")
    shown = recall.for_work(project, session_id, clean, skip=ids, first=first)
    if not told and not shown:
        shown = recall.elsewhere(project, session_id, clean)
    try:
        away = branches.for_message(project, session_id, clean)
    except Exception as error:  # the notes must still be shown
        away, _ = "", project.log(f"other branches failed: {type(error).__name__} {error}")
    if added:
        told = (told + "\n\n" if told else "") + ("forget-me-not: added `@AGENTS.md` to CLAUDE.md, so AGENTS.md is "
                                                   "read from now on. Say so, and follow it in this chat too.")
    asks = ""
    if not store.headless():
        try:
            asks = upkeep.ask_text(project)
        except Exception as error:  # the notes must still be shown
            project.log(f"proposals failed: {type(error).__name__} {error}")
    parts = (mine, told, history, habit, broke, ideas.told(floated), shown, away, asks)
    return _context("UserPromptSubmit", "\n\n".join(part for part in parts if part))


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
    if tool == cards.TOOL:
        try:
            reason = cards.before(project, session_id, tool_input, data.get("tool_use_id"))
        except Exception as error:  # a card that is not checked counts for nothing, so it may be shown
            reason, _ = None, project.log(f"card check failed: {type(error).__name__} {error}")
        return _decide("deny", reason) if reason else None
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
            message = commits.message_of(_command(data), project.root, data.get("cwd"))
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
    shown = shown or recall.opened(project, session_id, tool, tool_input)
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
    response = data.get("tool_response")
    if command:
        output = "\n".join(str(response.get(k) or "") for k in ("stdout", "stderr")) if isinstance(response, dict) \
            else str(response or "")
        project = _project(data)
        lessons.succeeded(project, data.get("session_id"), command, output[-2000:])
        incidents.see(project, data.get("session_id"), command, output)
    elif data.get("tool_name") == "Read" and isinstance(response, dict):
        read = response.get("file")
        if isinstance(read, dict) and read.get("content"):
            project = _project(data)
            full = os.path.realpath(os.path.join(project.root, str(read.get("filePath") or "")))
            # Files of the project only: what is read elsewhere is the person's own.
            if full.startswith(project.root + os.sep):
                incidents.see(project, data.get("session_id"), f"read {project.show(full)}",
                              str(read["content"])[:20_000], start=True)
    return None


def card(data):
    """The person's answer on a card, which arrives inside the turn and counts as a typed one would."""
    if data.get("tool_name") != cards.TOOL or store.headless():
        return None
    project = _project(data)
    return _context("PostToolUse", _answered(project, data.get("session_id"), data))


def _answered(project, session_id, data):
    entry, action, said = cards.answer(project, session_id, data)
    if not entry:
        return said
    kind, ids = entry["kind"], entry["id"]
    if kind == "forget":
        if action == "keep" or (action is None and not forget.ASKED.search(said)):
            return "forget-me-not: nothing was deleted."
        try:
            if action:
                # A button deletes the one thing it names, with no model deciding again.
                return forget.delete(project, session_id, [ids[int(action.partition(":")[2])]])
            return forget.asked(project, session_id, said) or "forget-me-not: nothing was deleted."
        except Exception as error:  # the person must hear that nothing was deleted
            project.log(f"forgetting failed: {type(error).__name__}")
            return forget.FAILED
    if kind == "habit":
        if action == "run":
            return "forget-me-not: they said yes. Run it now."
        habits.answered(project, entry["command"], said)
        return "forget-me-not: they said no. Leave it." if action == "no" else ""
    if action in ("no", "keep"):
        with project.lock():
            session = project.read_session(session_id)
            session["just_asked"] = [i for i in session["just_asked"] if i not in ids]
            session["ending"] = [i for i in session["ending"] if i not in ids]
            if action == "no":
                session["refused"] = session["refused"] + ids
            project.write_session(session_id, session)
        return ("forget-me-not: they said no. Do not do it, in this way or another, and do not ask again."
                if action == "no" else "forget-me-not: they said it still holds. Follow it.")
    if action == "mine":
        return clash.answered(project, session_id, entry["mine"], said, "once")
    return clash.answered(project, session_id, ids, said, action, ending=kind in ("ending", "preference"))


def tool_failed(data):
    command = _command(data)
    if command and not data.get("is_interrupt"):
        project = _project(data)
        lessons.failed(project, data.get("session_id"), command, data.get("error") or "")
        incidents.see(project, data.get("session_id"), command, data.get("error") or "")
    return None
