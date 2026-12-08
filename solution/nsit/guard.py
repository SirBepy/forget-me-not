"""Claude's own writes are scanned too, where they would be kept between sessions."""
import glob
import os
import re

from . import actions, claudemd, notes, redact, store

INSTRUCTION_FILES = ("claude.md", "claude.local.md", "agents.md")
WRITES = re.compile(r">|\btee\b|\bsed\s+-i|\bcp\b|\bmv\b|Set-Content|Add-Content|Out-File")


def _under(path, folder):
    return (path + os.sep).startswith(os.path.realpath(folder) + os.sep)


def _kept_place(project, path):
    real = os.path.realpath(os.path.join(project.root, os.path.expanduser(path)))
    if os.path.basename(real).lower() in INSTRUCTION_FILES or _under(real, project.knowledge):
        return True
    own = os.path.join(project.root, ".claude")
    if _under(real, own):
        # Worktrees are checkouts of the code, not something Claude remembers.
        return not _under(real, os.path.join(own, "worktrees"))
    homes = (os.path.expanduser("~/.claude"), store.config_dir())
    return any(_under(real, home) for home in homes) and not _under(real, project.root)


def _new_text(tool_input):
    parts = [tool_input.get(k) for k in ("content", "new_string", "new_source")]
    parts += [e.get("new_string") for e in tool_input.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(str(p) for p in parts if p)


def check(project, tool, tool_input):
    """Why this call must not run, or None."""
    if not isinstance(tool_input, dict):
        return None
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit") and path:
        if not _kept_place(project, str(path)):
            return None
        text, where = _new_text(tool_input), str(path)
    elif tool in ("Bash", "PowerShell"):
        text = str(tool_input.get("command") or "")
        places = (os.path.basename(project.knowledge) + "/", ".claude/", "CLAUDE.md", "CLAUDE.local.md")
        if not (WRITES.search(text) and any(p in text.replace(".claude/worktrees/", "") for p in places)):
            return None
        where = "a file that is kept between sessions"
    else:
        return None
    if redact.is_clean(text, project.known, project.root):
        return None
    return (f"forget-me-not stopped this: it would write a secret value into {where}, which is kept between "
            "sessions. Keep the fact and leave out the value.")


def _enforced(project, name):
    ledger = project.read_state("ledger")
    return [r for r in claudemd.rules(project) if r["source"] == name and not ledger.get(r["id"], {}).get("ended")
            and (r.get("keep_out") or r.get("no_commands") or r.get("judge") or notes.until_text(r))]


def _after_edit(path, tool, tool_input):
    """The file's text once the call has run, or None when plain code cannot work it out."""
    if tool == "Write":
        return str(tool_input.get("content") or "")
    if tool not in ("Edit", "MultiEdit"):
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    for edit in tool_input.get("edits") or [tool_input]:
        count = -1 if edit.get("replace_all") else 1
        text = text.replace(str(edit.get("old_string") or ""), str(edit.get("new_string") or ""), count)
    return text


def _is_rule_note(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            note = notes.parse(handle.read(20_000))
    except OSError:
        return False
    return bool(note) and note.get("type") == "rule" and note.get("status") == "noted"


def weakens(project, tool, tool_input):
    """Why the person has to say yes to this call: it would remove or loosen a rule. Or None."""
    written = []
    for path in actions.written(tool, tool_input):
        full = os.path.join(project.root, os.path.expanduser(path))
        written += (glob.glob(full)[:200] or [full]) if tool in actions.SHELLS and glob.has_magic(full) else [full]
    for full in written:
        real = os.path.realpath(full)
        name = project.show(real)
        if _under(real, store.Personal(project).knowledge):
            return "it changes your own preferences for all your projects"
        if _under(real, project.state):
            return "it changes the plugin's own records of its rules"
        if _under(real, project.knowledge) and _is_rule_note(real):
            return f"it changes or removes the rule in {name}"
        if real == project.knowledge and any(_is_rule_note(n["path"]) for n in notes.load(project).values()):
            return "it removes the folder that holds the project's rules"
        if name in claudemd.FILES + (claudemd.AGENTS,):
            text = _after_edit(real, tool, tool_input)
            command = str(tool_input.get("command") or "")
            if text is None and ">>" in command and "sed" not in command:
                continue
            if any(text is None or r["title"] not in text for r in _enforced(project, name)):
                return f"it removes or rewrites a rule written in {name}"
    return None
