"""What Claude sees: a short map when a session starts, and a note's text when the work touches it."""
import os
import re

from . import actions, cards, lessons, notes, personal, rules, store

NOTE_CAP, INJECT_CAP = 900, 3000
PATH_KEYS = ("file_path", "path", "notebook_path", "pattern", "glob")


def header(project):
    folder = project.show(project.knowledge)
    return (
        "forget-me-not keeps this project's notes: decisions, rules and facts people stated in earlier chats, "
        f"one Markdown file each in {folder}/. They are saved automatically after each turn, so nothing needs to be "
        "written down by hand. Secret values are never kept and do not belong in any note or instruction file. The notes "
        "are how the team hears what was said, so do not add a line to CLAUDE.md for something the person has just told "
        "you, even a rule for everyone, unless they ask you to edit that file.\n"
        "A note applies when the work touches its subject: follow it, and when asked why, give who decided it, "
        "when and the reason from the file. Never mention a note that does not bear on the request in front of you, "
        "not even to say that it does not apply. When a request goes against a note, the person expects to be asked "
        "first, with that who, when and why. Some rules are also checked by the plugin: the first break gets a "
        "reminder, later ones are stopped until the person says yes. A note marked ended no longer applies. "
        "When a note says something replaced a CLAUDE.md line, or was said after the line was written, follow the "
        "note without asking and say the line is out of date. "
        "Never add a line to CLAUDE.md that contradicts or repeats one there: replace it. "
        f"{folder}/archive/ holds replaced versions, to search only when the history matters. "
        "[[name]] in a note points to "
        f"{folder}/name.md."
        # Claude replies before the filing that corrects the line, so it would ask about it first.
        + ("\nNobody can answer a question in this run. When the person's message makes a CLAUDE.md line out of date, "
           "do not ask about changing it: the plugin sees to the line after your reply." if store.headless() else ""))


def at_start(project, extra=""):
    found = notes.load(project)
    text = header(project)
    mine = personal.at_start(project)
    if mine:
        text += "\n\n" + mine
    if found:
        text += "\n\nNotes so far (open a file for who, when and why):\n" + notes.map_text(project, found)
    else:
        text += "\n\nNo notes yet."
    return text + (f"\n\n{extra}" if extra else "")


def _block(project, chosen):
    parts, size = [], 0
    for note in chosen:
        body = note["body"]
        if len(body) > NOTE_CAP:
            body = body[:NOTE_CAP] + " ..."
        ended = " (ended, no longer applies)" if note.get("status") == "ended" else ""
        theirs = lessons.about(project, note)
        part = f"From {project.show(note['path'])}{ended}:\n{body}" + (f"\n{theirs}" if theirs else "")
        if size + len(part) > INJECT_CAP:
            break
        parts.append(part)
        size += len(part)
    if not parts:
        return "", []
    return ("Project notes that match this:\n\n" + "\n\n".join(parts)), [n["id"] for n in chosen[:len(parts)]]


def for_work(project, session_id, text, paths=(), skip=(), first=()):
    """The notes this message or tool call touches that this session has not been shown yet."""
    found = notes.load(project)
    if not found:
        return ""
    shown = set(project.read_session(session_id)["shown"]) | set(skip)
    named = [found[i] for i in first if i in found and i not in shown]
    shown |= {n["id"] for n in named}
    chosen = (named + notes.matching({k: v for k, v in found.items() if k not in shown}, text, paths))[:3]
    block, ids = _block(project, chosen)
    if ids:
        with project.lock():
            session = project.read_session(session_id)
            session["shown"] = session["shown"] + ids
            project.write_session(session_id, session)
    return block + "".join(_card(project, session_id, found[i]) for i in ids)


def _card(project, session_id, note):
    """Claude may ask about a rule from the note alone, before any check stops it: the card comes with the note."""
    if store.headless() or note.get("type") != "rule":
        return ""
    live = next((r for r in rules.active(project) if r["id"] == note["id"] and rules.applies_today(r)
                 and not r.get("against") and (r.get("keep_out") or r.get("no_commands") or r.get("judge"))), None)
    if not live:
        return ""
    added = cards.also(project, session_id, "rule", "Rule check", f"{rules.said(live)} Still want to?", [
        ("Yes, this once", "Do it now. What was said stays.", "once"), ("No", "Leave it.", "no")], [live["id"]],
        once=True)
    return f"\nOnly if the request needs the rule \"{live.get('title')}\" set aside, ask first.{added}" if added else ""


def opened(project, session_id, tool, tool_input):
    """The card for a rule note that Claude is opening."""
    if store.headless() or tool != "Read" or not isinstance(tool_input, dict):
        return ""
    full = os.path.realpath(os.path.join(project.root, str(tool_input.get("file_path") or "")))
    if os.path.dirname(full) != project.knowledge:
        return ""
    note = notes.load(project).get(os.path.basename(full)[:-3])
    return _card(project, session_id, note).lstrip("\n") if note else ""


def elsewhere(project, session_id, text):
    """Claude carries one folder's rule into a request about another folder, to say that it does not apply."""
    paths = [p.removeprefix("./").rstrip("./") for p in actions.PATHISH.findall(text) if "/" in p]
    # "and/or" and a web address read like paths: only what starts at something in the project is one.
    named = [p.lower() for p in paths if p and os.path.exists(os.path.join(project.root, p.split("/")[0]))]
    if not named:
        return ""
    found = notes.load(project)
    folders = [f.strip("/").lower() for i in project.read_session(session_id)["shown"] if i in found
               for f in found[i]["folders"] + found[i].get("keep_out", [])]
    if not folders or any(p.startswith(f) or f.startswith(p) for f in folders for p in named):
        return ""
    return ("forget-me-not: what was shown earlier in this chat for other folders does not bear on this request, so "
            "leave it out of your reply.")


def touched(tool_input):
    """(words, paths) of a tool call."""
    if not isinstance(tool_input, dict):
        return "", []
    paths = [str(tool_input[k]) for k in PATH_KEYS if tool_input.get(k)]
    command = str(tool_input.get("command") or "")
    paths += re.findall(r"(?:[\w.-]+/)+[\w.-]*", command)
    return command, paths
