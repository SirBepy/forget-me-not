"""One note per Markdown file, readable by a person, by Obsidian and by this plugin."""
import os
import re

MARK = "nsit: 1"
LISTS = ("topics", "folders", "match", "links")
FIELDS = ("type", "status", "title", "who", "when", "said_by", "said_on", "why", "topics", "folders", "match", "links")
GENERIC = frozenset(
    "the a an and or of to in on at for with by we is are be use used using add not no our this that it as from do don "
    "does should must will can when what why how who code file files project change changes new now run make please "
    "always never only decided decision rule".split())
MAP_CAP = 3000
TOPIC_WORDS = (
    "api", "auth", "billing", "branches", "build", "cache", "ci", "config", "database", "dates", "dependencies",
    "deploy", "docs", "email", "errors", "git", "invoices", "logging", "migrations", "naming", "payments",
    "release", "reports", "security", "sessions", "style", "tests", "ui")


def slug(title):
    words = re.findall(r"[a-z0-9]+", title.lower())
    return "-".join(words)[:60].strip("-") or "note"


def _one_line(value):
    return " ".join(str(value or "").split())


def _list(values):
    out = []
    for value in values or []:
        value = _one_line(value).replace(",", " ").replace("[", "").replace("]", "")
        if value and value not in out:
            out.append(value)
    return out[:10]


def render(note):
    lines = ["---", MARK]
    for field in FIELDS:
        if field in LISTS:
            lines.append(f"{field}: [{', '.join(_list(note.get(field)))}]")
        elif note.get(field):
            lines.append(f"{field}: {_one_line(note[field])}")
    lines += ["---", "", f"# {_one_line(note.get('title'))}", ""]
    if note.get("what"):
        lines += [str(note["what"]).strip(), ""]
    lines.append(f"- **Why:** {_one_line(note.get('why')) or 'no reason was given'}")
    lines.append(f"- **Who:** {_one_line(note.get('who'))}")
    lines.append(f"- **When:** {note.get('when')}")
    lines.append(f"- **Source:** said in chat by {_one_line(note.get('said_by'))} on {note.get('said_on')}")
    where = ", ".join(_list(note.get("folders")) + _list(note.get("topics"))) or "the whole project"
    lines.append(f"- **Applies to:** {where}")
    if note.get("quote"):
        lines += [""] + [f"> {line}" for line in str(note["quote"]).strip().splitlines()]
    links = _list(note.get("links"))
    if links:
        lines += ["", "Related: " + " ".join(f"[[{link}]]" for link in links)]
    return "\n".join(lines) + "\n"


def parse(text):
    """The front matter of a note, with its body. None for a file that is not one of ours."""
    parts = text.split("---\n", 2)
    if len(parts) != 3 or parts[0].strip() or MARK not in parts[1].splitlines():
        return None
    note = {"body": parts[2].strip(), "topics": [], "folders": [], "match": [], "links": []}
    for line in parts[1].splitlines():
        key, colon, value = line.partition(":")
        if not colon or key.strip() == "nsit":
            continue
        key, value = key.strip(), value.strip()
        if key in LISTS:
            note[key] = [v.strip() for v in value.strip("[]").split(",") if v.strip()]
        else:
            note[key] = value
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
    project.write(os.path.join(project.knowledge, note_id + ".md"), render(note))
    return note_id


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
    try:
        os.unlink(os.path.join(project.knowledge, note_id + ".md"))
    except OSError:
        pass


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
        scope = ", ".join(note["folders"] + note["topics"])
        line = f"- {note.get('title', note['id'])[:110]}" + (f" [{scope}]" if scope else "")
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
    for folder in note["folders"]:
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
