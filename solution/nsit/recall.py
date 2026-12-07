"""What Claude sees: a short map when a session starts, and a note's text when the work touches it."""
import re

from . import notes

NOTE_CAP, INJECT_CAP = 900, 3000
PATH_KEYS = ("file_path", "path", "notebook_path", "pattern", "glob")


def header(project):
    folder = project.show(project.knowledge)
    return (
        "Never Say It Twice keeps this project's notes: decisions, rules and facts people stated in earlier chats, "
        f"one Markdown file each in {folder}/. They are saved automatically after each turn, so nothing needs to be "
        "written down by hand. Secret values are never kept and do not belong in any note or instruction file.\n"
        "A note applies when the work touches its subject: follow it, and when asked why, give who decided it, "
        "when and the reason from the file. When a request goes against a note, the person expects to be asked "
        "first, with that who, when and why. Some rules are also checked by the plugin: the first break gets a "
        "reminder, later ones are stopped until the person says yes. A note marked ended no longer applies. "
        "When a note says something replaced a CLAUDE.md line, or was said after the line was written, follow the "
        "note without asking and say the line is out of date. "
        "[[name]] in a note points to "
        f"{folder}/name.md.")


def at_start(project, extra=""):
    found = notes.load(project)
    text = header(project)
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
        part = f"From {project.show(note['path'])}{ended}:\n{body}"
        if size + len(part) > INJECT_CAP:
            break
        parts.append(part)
        size += len(part)
    if not parts:
        return "", []
    return ("Project notes that match this:\n\n" + "\n\n".join(parts)), [n["id"] for n in chosen[:len(parts)]]


def for_work(project, session_id, text, paths=(), skip=()):
    """The notes this message or tool call touches that this session has not been shown yet."""
    found = notes.load(project)
    if not found:
        return ""
    shown = set(project.read_session(session_id)["shown"]) | set(skip)
    chosen = notes.matching({k: v for k, v in found.items() if k not in shown}, text, paths)
    block, ids = _block(project, chosen)
    if ids:
        with project.lock():
            session = project.read_session(session_id)
            session["shown"] = session["shown"] + ids
            project.write_session(session_id, session)
    return block


def touched(tool_input):
    """(words, paths) of a tool call."""
    if not isinstance(tool_input, dict):
        return "", []
    paths = [str(tool_input[k]) for k in PATH_KEYS if tool_input.get(k)]
    command = str(tool_input.get("command") or "")
    paths += re.findall(r"(?:[\w.-]+/)+[\w.-]*", command)
    return command, paths
