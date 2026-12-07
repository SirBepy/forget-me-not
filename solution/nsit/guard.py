"""Claude's own writes are scanned too, where they would be kept between sessions."""
import os
import re

from . import redact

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
    return _under(real, os.path.expanduser("~/.claude")) and not _under(real, project.root)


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
    return (f"Never Say It Twice stopped this: it would write a secret value into {where}, which is kept between "
            "sessions. Keep the fact and leave out the value.")
