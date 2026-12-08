"""One note per Markdown file, readable by a person, by Obsidian and by this plugin."""
import os
import re

MARK = "nsit: 1"
# What a rule can be checked against, and when it ends.
CHECK_LISTS = ("keep_out", "no_commands", "allow_commands", "days")
LISTS = ("topics", "folders", "match", "links") + CHECK_LISTS
UNTIL = ("until_date", "until_branch", "until_gone", "until_other")
# The part of the day a ban holds, as HH:MM.
HOURS = ("ban_from", "ban_until")
FIELDS = ("type", "status", "title", "who", "when", "said_by", "said_on", "why", "topics", "folders", "match", "links",
          *CHECK_LISTS, "only_existing", *HOURS, "judge", *UNTIL, "command", "fix")
HISTORY = "## History"
GENERIC = frozenset(
    "the a an and or of to in on at for with by we is are be use used using add not no our this that it as from do don "
    "does should must will can when what why how who code file files project change changes new now run make please "
    "always never only decided decision rule i me my want like prefer".split())
MAP_CAP = 3000
# The `why` of a preference of the person's own, which is how its file is told from a project's.
MINE = "your own preference for all your projects"
TOPIC_WORDS = (
    "api", "auth", "billing", "branches", "build", "cache", "ci", "config", "database", "dates", "dependencies",
    "deploy", "docs", "email", "errors", "git", "invoices", "logging", "migrations", "naming", "payments",
    "release", "reports", "security", "sessions", "style", "tests", "ui")


def slug(title):
    words = re.findall(r"[a-z0-9]+", title.lower())
    return "-".join(words)[:60].strip("-") or "note"


def one_line(value):
    return " ".join(str(value or "").split())


def _list(values):
    out = []
    for value in values or []:
        value = one_line(value).replace(",", " ")
        if value and value not in out:
            out.append(value)
    return out[:10]


def hour(value):
    """A time of day as HH:MM, or "" for anything else."""
    found = re.match(r"^(\d{1,2}):(\d{2})$", str(value or "").strip())
    if not found or int(found.group(1)) > 24 or int(found.group(2)) > 59:
        return ""
    return f"{int(found.group(1)):02d}:{found.group(2)}"


def until_text(note):
    if note.get("until_date"):
        return f"the end of {note['until_date']}"
    if note.get("until_branch"):
        return f"the {note['until_branch']} branch is merged"
    if note.get("until_gone"):
        return f"{note['until_gone']} is gone"
    return one_line(note.get("until_other"))


def check_text(note):
    """What the plugin itself will stop, in words."""
    out = []
    if note.get("keep_out"):
        out.append("no changes to " + ", ".join(note["keep_out"]))
    if note.get("no_commands"):
        out.append("do not run: " + ", ".join(note["no_commands"]))
    if note.get("keep_out") and note.get("only_existing"):
        out[0] += " (committed files only, new ones are fine)"
    if out and note.get("days"):
        out.append("only on " + ", ".join(note["days"]))
    if out and (note.get("ban_from") or note.get("ban_until")):
        out.append(f"only from {note.get('ban_from') or '00:00'} to {note.get('ban_until') or '24:00'}")
    return "; ".join(out)


def scope_text(folders, topics):
    """Folders, then the topics that do not just name one of them again."""
    named = {folder.rstrip("/") for folder in folders}
    return ", ".join(folders + [topic for topic in topics if topic not in named])


def _applies_to(note):
    scope = scope_text(_list(note.get("folders")), _list(note.get("topics")))
    if note.get("why") == MINE:
        return "all your projects" + (f", in {scope}" if scope else "")
    return scope or "the whole project"


def render(note):
    lines = ["---", MARK]
    for field in FIELDS:
        if field in LISTS:
            values = _list(note.get(field))
            if values or field not in CHECK_LISTS:
                lines.append(f"{field}: [{', '.join(values)}]")
        elif note.get(field):
            lines.append(f"{field}: {one_line(note[field])}")
    lines += ["---", "", f"# {one_line(note.get('title'))}", ""]
    if note.get("what"):
        lines += [str(note["what"]).strip(), ""]
    lines.append(f"- **Why:** {one_line(note.get('why')) or 'no reason was given'}")
    lines.append(f"- **Who:** {one_line(note.get('who'))}")
    lines.append(f"- **When:** {note.get('when')}")
    source = "seen in a chat with" if note.get("type") == "lesson" else "said in chat by"
    lines.append(f"- **Source:** {source} {one_line(note.get('said_by'))} on {note.get('said_on')}")
    lines.append(f"- **Applies to:** {_applies_to(note)}")
    if until_text(note):
        lines.append(f"- **Until:** {until_text(note)}")
    if check_text(note):
        lines.append(f"- **Checked by the plugin:** {check_text(note)}")
    if note.get("command"):
        lines.append(f"- **Failed:** `{one_line(note['command'])}`")
        lines.append(f"- **Worked:** `{one_line(note.get('fix'))}`")
    if note.get("quote"):
        lines += [""] + [f"> {line}" for line in str(note["quote"]).strip().splitlines()]
    links = _list(note.get("links"))
    if links:
        lines += ["", "Related: " + " ".join(f"[[{link}]]" for link in links)]
    if note.get("history"):
        lines += ["", HISTORY] + [f"- {one_line(entry)}" for entry in note["history"]]
    return "\n".join(lines) + "\n"


def parse(text):
    """The front matter of a note, with its body. None for a file that is not one of ours."""
    parts = text.split("---\n", 2)
    if len(parts) != 3 or parts[0].strip() or MARK not in parts[1].splitlines():
        return None
    note = {"body": parts[2].strip(), **{key: [] for key in LISTS}}
    for line in parts[1].splitlines():
        key, colon, value = line.partition(":")
        if not colon or key.strip() == "nsit":
            continue
        key, value = key.strip(), value.strip()
        if key in LISTS:
            value = value[1:-1] if value.startswith("[") and value.endswith("]") else value
            note[key] = [v.strip() for v in value.split(",") if v.strip()]
        else:
            note[key] = value
    _, mark, past = note["body"].partition(HISTORY + "\n")
    note["history"] = [line[2:] for line in past.splitlines() if line.startswith("- ")] if mark else []
    return note


def load(project):
    """Every note, newest first, as {id: note}."""
    found = []
    if os.path.isdir(project.knowledge):
        for name in os.listdir(project.knowledge):
            if not name.endswith(".md"):
                continue
            path = os.path.join(project.knowledge, name)
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    note = parse(handle.read(20_000))
                if note:
                    note.update(id=name[:-3], path=path, mtime=os.path.getmtime(path))
                    found.append(note)
            except OSError:
                continue
    found.sort(key=lambda n: (n.get("said_on", ""), n["mtime"]), reverse=True)
    return {note["id"]: note for note in found}


def free_id(project, title):
    base, number = slug(title), 1
    name = base
    while os.path.exists(os.path.join(project.knowledge, name + ".md")):
        number += 1
        name = f"{base}-{number}"
    return name


def save(project, note, note_id=None):
    note_id = note_id or free_id(project, note.get("title", ""))
    path = os.path.join(project.knowledge, note_id + ".md")
    new, text = not os.path.exists(path), render(note)
    project.write(path, text)
    _pointer(project, note_id, text, new)
    return note_id


def _pointer(project, note_id, text, new):
    from . import branches  # branches reads notes
    try:
        branches.record(project, note_id, text, new)
    except Exception as error:  # the note is written either way
        project.log(f"branch pointer failed: {type(error).__name__}")


def amend(project, note_id, entry, status=None):
    """Adds one dated line to a note's history, and can change its status. The rest of the file stays."""
    path = os.path.join(project.knowledge, note_id + ".md")
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    if status:
        text = re.sub(r"(?m)^status: .*$", f"status: {status}", text, count=1)
    if HISTORY + "\n" not in text:
        text = text.rstrip("\n") + f"\n\n{HISTORY}\n"
    text = text.rstrip("\n") + f"\n- {one_line(entry)}\n"
    project.write(path, text)
    _pointer(project, note_id, text, False)


def archive(project, note_id, day):
    """Keeps the old version of a note that is about to change. Nothing here is loaded by default."""
    path = os.path.join(project.knowledge, note_id + ".md")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8", errors="replace") as handle:
        old = handle.read()
    folder = os.path.join(project.knowledge, "archive")
    name, number = f"{note_id}-{day}", 1
    while os.path.exists(os.path.join(folder, name + ".md")):
        number += 1
        name = f"{note_id}-{day}-{number}"
    # Without the mark, the old version is never recalled.
    project.write(os.path.join(folder, name + ".md"), old.replace(MARK + "\n", "replaced: " + day + "\n", 1))


def remove(project, note_id):
    from . import branches
    try:
        os.unlink(os.path.join(project.knowledge, note_id + ".md"))
    except OSError:
        pass
    try:
        branches.drop(project, note_id)
    except OSError as error:  # the note is gone either way
        project.log(f"branch pointer not dropped: {type(error).__name__}")


def topics(all_notes):
    out = []
    for note in all_notes.values():
        for topic in note["topics"]:
            if topic not in out:
                out.append(topic)
    return out


def map_text(project, all_notes, cap=MAP_CAP):
    """One line per note: what it says and where it applies."""
    lines, size = [], 0
    for index, note in enumerate(all_notes.values()):
        scope = scope_text(note["folders"], note["topics"])
        line = f"- {note.get('title', note['id'])[:110]}" + (f" [{scope}]" if scope else "")
        if note.get("status") == "ended":
            line += " (ended, no longer applies)"
        line += f" ({project.show(note['path'])})"
        if size + len(line) > cap:
            lines.append(f"- {len(all_notes) - index} older notes are not listed: search "
                         f"{project.show(project.knowledge)}/ for them.")
            break
        lines.append(line)
        size += len(line) + 1
    return "\n".join(lines)


def words(text):
    out = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        out.add(word)
        if len(word) > 3 and word.endswith("s"):
            out.add(word[:-1])
    return out


def score(note, said, paths):
    """How strongly a note belongs to a message, command or set of file paths."""
    total = 0.0
    for folder in note["folders"] + note.get("keep_out", []):
        folder = folder.strip("/").lower()
        if folder and any(("/" + p.lower().replace("\\", "/")).find("/" + folder + "/") >= 0
                          or p.lower().endswith(folder) for p in paths):
            total += 2
    for term in note["match"] + note["topics"]:
        parts = [w for w in re.findall(r"[a-z0-9]+", term.lower()) if w not in GENERIC and len(w) > 1]
        if parts and all(p in said or p.rstrip("s") in said for p in parts):
            total += 1
    title = {w for w in words(note.get("title", "")) if w not in GENERIC and len(w) > 2}
    total += 0.5 * len(title & said)
    return total


def matching(all_notes, text, paths=(), limit=3):
    said = words(text + " " + " ".join(paths))
    ranked = [(score(note, said, paths), index, note) for index, note in enumerate(all_notes.values())]
    ranked = sorted((r for r in ranked if r[0] >= 1), key=lambda r: (-r[0], r[1]))
    return [note for _, _, note in ranked[:limit]]
