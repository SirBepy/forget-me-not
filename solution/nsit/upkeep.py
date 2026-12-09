"""Keeps CLAUDE.md current: an outdated line is replaced, never contradicted by a second one.

A line changes on code proof (a path it names moved, its end is proven, it stands twice) or on the person's own
words, as the note-taker or the tidy pass read them. In `claude -p` nobody can approve, so the change is made
here; with a person present it is proposed, Claude makes the edit and Claude Code's own prompt is the yes.
Every replaced line goes to knowledge/archive/CLAUDE-md.md, which is never loaded.
"""
import hashlib
import os
import re

from . import cards, claudemd, ends, notes, redact, rules, store

ARCHIVE = rules.ARCHIVE
NAME = "forget-me-not"
REPO = "SirBepy/forget-me-not"
SETTINGS = ('"extraKnownMarketplaces": {"%s": {"source": {"source": "github", "repo": "%s"}}}, '
            '"enabledPlugins": {"%s@%s": true}') % (NAME, REPO, NAME, NAME)
TEAM_LINE = ("Project decisions are kept by the forget-me-not plugin. If a session starts without its list of "
             f"project notes, tell the person to run `/plugin install {NAME}@{NAME}`.")
SPAN = re.compile(r"`([^`]+)`")
MAX_NEW = 300
# As far as `claudemd.lines` reads a line: a longer one is only part of itself here.
CUT = 500
# Proposals put to the person at once.
ASKS = 6
AGAINST = re.compile(r"(?i)\b(?:never|no|not|old|replaced|fails?|broken|instead|avoid|deprecated|stop|rather than)\b|"
                     r"n['’]t\b")
MACHINE = re.compile(r"(?:^|[\s=:\"'])(?:/|[A-Za-z]:)|/(?:home|Users|root|mnt|tmp)/|~")
TOOK_BACK = "the command it was changed to give no longer holds"
BULLET = re.compile(r"\s*(?:[-*+]|\d+\.)\s")


def _read(path):
    # newline="" keeps Windows line endings as they are. Strict: a file in another encoding is never rewritten.
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _path_of(project, name):
    """The file behind a CLAUDE.md name, or "" when it is a link that leaves the project."""
    real = os.path.realpath(os.path.join(project.root, name))
    return real if (real + os.sep).startswith(project.root + os.sep) else ""


def _where(lines, old, number):
    """The index of the line saying `old`, preferring the line number it was read at."""
    if 0 < number <= len(lines) and claudemd.bare(lines[number - 1]) == old:
        return number - 1
    return next((i for i, line in enumerate(lines) if claudemd.bare(line) == old), None)


def _wrapped(lines, index):
    """Is this one piece of a sentence spread over several lines? Removing or rewording it would break the rest."""
    def text(i):
        return lines[i].rstrip("\r\n") if 0 <= i < len(lines) else ""

    def plain(line):
        return bool(line.strip()) and not BULLET.match(line) and not line.lstrip().startswith(("#", "```", "|", "<!--"))

    here, before, after = text(index), text(index - 1), text(index + 1)
    if plain(after) and (after[:1].isspace() or not here.rstrip().endswith((".", "!", "?"))):
        return True
    return bool(plain(here) and (plain(before) or BULLET.match(before))
                and not before.rstrip().endswith((".", "!", "?", ":")))


def _is_wrapped(project, name, number, old):
    try:
        lines = _read(os.path.join(project.root, name)).splitlines(keepends=True)
    except (OSError, UnicodeError):
        return True
    index = _where(lines, old, number)
    return index is None or _wrapped(lines, index)


def _archive(project, name, old, new, why):
    now = f'now "{new}"' if new else "removed"
    # A double quote in the reason would be read as part of the line when it is taken back.
    said = notes.one_line(why).replace('"', "'")[:200]
    rules.archive_line(project, f'{store.today()}, {name}: was "{old}", {now}. {said}')


def edit(project, name, number, old, new, why):
    """Replaces one line, or removes it when `new` is empty. True when the file changed."""
    path = _path_of(project, name)
    if not path:
        return False
    try:
        with project.lock():
            lines = _read(path).splitlines(keepends=True)
            index = _where(lines, old, number)
            if index is None:
                return False
            if not new and _wrapped(lines, index):
                return False
            _archive(project, name, old, new, why)
            if new:
                raw = lines[index]
                body = raw.rstrip("\r\n")
                lead = re.match(r"\s*(?:(?:[-*+]|\d+\.)\s+)?", body).group()
                lines[index] = lead + new + raw[len(body):]
            else:
                del lines[index]
            mode = os.stat(path).st_mode
            project.replace(path, "".join(lines))
            os.chmod(path, mode)
    except (OSError, store.SecretFound, UnicodeError) as error:
        project.log(f"{name} was not changed: {type(error).__name__}")
        return False
    # The plugin's own edit is not news for the tidy pass.
    from . import tidy
    tidy.seen(project)
    return True


def _key(rule_id, new):
    return f"{rule_id}:{hashlib.sha1(new.encode('utf-8', 'replace')).hexdigest()[:8]}"


def propose(project, key, ask, name="", old="", new="", why="", twice=False):
    """Keeps a change that needs the person. Asked once; the same one is never proposed again."""
    with project.lock():
        kept = project.read_state("proposals")
        if key in kept:
            return
        kept[key] = {"ask": project.clean(ask)[0], "file": name, "old": old, "new": new, "why": why, "told": "",
                     "twice": twice}
        project.write_state("proposals", kept)


def _count(project, name, old):
    """How often a line stands in the whole file: `claudemd.lines` stops reading a long one early."""
    try:
        with open(os.path.join(project.root, name), encoding="utf-8", errors="replace") as handle:
            return sum(claudemd.bare(line) == old for line in handle)
    except OSError:
        return 0


def ask_text(project):
    """The proposals not yet put to the person, as an instruction to Claude. Archives those since carried out."""
    if not project.read_state("proposals"):
        return ""
    asks = []
    with project.lock():
        kept = project.read_state("proposals")
        for key, item in kept.items():
            keeps = 2 if item.get("twice") else 1
            gone = item["file"] and _count(project, item["file"], item["old"]) < keeps
            if gone and not item.get("done"):
                item["done"] = store.today()
                try:
                    _archive(project, item["file"], item["old"], item["new"], item["why"])
                except (OSError, store.SecretFound, UnicodeError):
                    pass
            elif not gone and not item["told"] and not item.get("done") and len(asks) < ASKS:
                item["told"] = store.today()
                asks.append(item["ask"])
        project.write_state("proposals", kept)
    if not asks:
        return ""
    return ("forget-me-not found project instructions that are out of date. Tell the person what and why, in a "
            "few lines, then make these edits: Claude Code's own prompt is their yes. If they decline, leave them.\n"
            + "\n".join(f"- {ask}" for ask in asks)
            + (cards.hint() if any(ask.startswith("Ask the person") for ask in asks) else ""))


def offer(project):
    """Proposes, once, what lets teammates get the plugin. Only where there is someone to share with.

    Claude Code has no install prompt: the settings make the marketplace known to a teammate, and the CLAUDE.md
    line has their Claude name the command.
    """
    if store.headless() or project.read_state("offer"):
        return ""
    folder = project.show(project.knowledge)
    # Teammates see the notes only through a shared repository.
    if os.path.isabs(folder) or not ends._git(project, "remote")[1] or ends._git(project, "check-ignore", "-q", folder)[0]:
        return ""
    if not any(n.get("status") == "noted" for n in notes.load(project).values()):
        return ""
    for name in (".claude/settings.json",) + claudemd.FILES:
        try:
            text = _read(os.path.join(project.root, name))
        except OSError:
            continue
        if NAME in text:
            return ""
    with project.lock():
        project.write_state("offer", {"asked": store.today()})
    return ("forget-me-not: this project's notes are shared through git, but a teammate has them only with the "
            "plugin. Offer once, in a few lines, to set that up. If the person agrees, merge these two keys into "
            f".claude/settings.json, keeping what is there: {SETTINGS}. Then add this line to CLAUDE.md: "
            f'"{TEAM_LINE}" If they decline, do nothing more.' + cards.hint())


def _blocks(project, rule_id):
    """A line that stops actions or carries an end condition, and is still in force."""
    if rules.record(project, rule_id).get("ended"):
        return False
    # A line no model has read yet may well be a ban.
    if rule_id not in project.read_state("claude-md"):
        return True
    return any(r["id"] == rule_id and (r.get("keep_out") or r.get("no_commands") or r.get("judge") or
                                       notes.until_text(r)) for r in claudemd.rules(project))


def _same_subject(old, new):
    stems = [{w[:5] for w in notes.words(text) if w not in notes.GENERIC and len(w) > 2} for text in (old, new)]
    return bool(stems[0] & stems[1])


def judged(project, line, new, why, backed=True):
    """A change a model read out of the person's words. `line` is (id, file, number, text) as the model saw it."""
    rule_id, name, number, old = line
    if name == claudemd.AGENTS:
        return ""
    new = notes.one_line(project.clean(str(new or ""))[0])
    new = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", new)
    why = notes.one_line(project.clean(str(why or ""))[0])[:200]
    # The model saw at most MAX_NEW characters of the line, so a longer one would lose its tail.
    if new == old or len(old) > MAX_NEW or len(new) > MAX_NEW or new.startswith("#") or redact.WITHHELD in new:
        return ""
    if new and not _same_subject(old, new):
        return ""
    called_off = rules.record(project, rule_id).get("ended")
    # A blocking line changes only through code proof or the person's own words ending it, never by judgement alone.
    safe = backed and not _blocks(project, rule_id) and bool(new or called_off)
    if store.headless() and safe and not _is_wrapped(project, name, number, old):
        return "applied" if edit(project, name, number, old, new, why) else ""
    change = f'replace the line "{old}" with "{new}"' if new else f'remove the line "{old}"'
    propose(project, _key(rule_id, new), f"In {name}, {change}. Why: {why}", name, old, new, why)
    return "proposed"


def _proven(project, line, new, why, twice=False):
    """A change code can prove. Returns what to tell Claude."""
    rule_id, name, number, old = line
    # AGENTS.md is read, never rewritten: other tools own it.
    if len(old) >= CUT or name == claudemd.AGENTS:
        return ""
    change = f'replace the line "{old}" with "{new}"' if new else f'remove the line "{old}"'
    if twice:
        change = f'remove the second copy of the line "{old}", keeping one'
    # An edit code cannot make safely waits for a person.
    if store.headless() and edit(project, name, number, old, new, why):
        done = f'now reads "{new}"' if new else "was removed"
        return f'{name} was just corrected: the line "{old}" {done}, because {why}.'
    propose(project, _key(rule_id, new), f"In {name}, {change}. Why: {why}", name, old, new, why, twice)
    return ""


def rewrite(project, failed, fix, why):
    """A lesson learned here: a CLAUDE.md line giving the command that failed now gives the one that worked."""
    # A path of this machine does not belong in a file the team shares.
    if not failed or not fix or MACHINE.search(fix) or "`" in fix \
            or project.clean(fix)[0] != fix:
        return
    for line in claudemd.lines(project):
        rule_id, name, _, old = line
        new = SPAN.sub(lambda m: f"`{fix}`" if " ".join(m[1].split()) == failed else m[0], old)
        # A line that speaks against the command, or already gives the other one, says what it should.
        if new == old or fix in SPAN.findall(old) or AGAINST.search(SPAN.sub("", old)) or _blocks(project, rule_id):
            continue
        _carry(project, rule_id, claudemd.line_id(name, new), [(failed, fix)])
        _proven(project, line, new, f"`{failed}` failed here and `{fix}` worked: {why}")


def unwrite(project, failed, fix, why):
    """Takes back a line the plugin itself rewrote from the command that failed to one that no longer holds."""
    failed, fix = (" ".join(str(text).split()) for text in (failed, fix))
    if not failed or not fix:
        return
    # A change still waiting for the person is not asked for any more.
    with project.lock():
        kept = project.read_state("proposals")
        over = [key for key, item in kept.items() if not item.get("done") and f"`{failed}`" in item.get("old", "")
                and f"`{fix}`" in item.get("new", "")]
        for key in over:
            item = kept.pop(key)
            # Already carried out and not yet noticed: it goes to the archive, so it is taken back below.
            if item["file"] and not _count(project, item["file"], item["old"]):
                try:
                    _archive(project, item["file"], item["old"], item["new"], item["why"])
                except (OSError, store.SecretFound, UnicodeError):
                    pass
        if over:
            project.write_state("proposals", kept)

    def names(command, text):
        return re.search(rf"(?<![\w-]){re.escape(command)}(?![\w-])", text)

    # What the person decided on stays, whatever became of the lesson.
    if any(n.get("type") != "lesson" and n.get("status") == "noted" and names(fix, f"{n['title']} {n['body']}")
           for n in notes.load(project).values()):
        return
    try:
        history = _read(os.path.join(project.knowledge, "archive", ARCHIVE))
    except (OSError, UnicodeError):
        return
    # A take-back is no rewrite: undoing it would put the broken command in again.
    wrote = {(name, new): old for name, old, new, because in
             re.findall(r'(?m)^- [\d-]+, (.+?): was "(.*)", now "(.*)"\.(.*)$', history) if TOOK_BACK not in because}
    for line in claudemd.lines(project):
        old = wrote.get((line[1], line[3]))
        if old and names(failed, old) and names(fix, line[3]) and not names(fix, old):
            _proven(project, line, old, f"{TOOK_BACK}: {why}")


def _renames(project):
    """((old, new) of every rename, every deleted path) in recent history, newest first."""
    out = ends._git(project, "log", "-M", "--diff-filter=DR", "--name-status", "--format=", "-n", "300")[1]
    rows = [line.split("\t") for line in out.splitlines()]
    return ([(r[1], r[2]) for r in rows if len(r) == 3 and r[0].startswith("R")],
            [r[1] for r in rows if len(r) == 2 and r[0] == "D"])


def _new_home(project, path, history):
    """Where git says a missing file or folder went, or "". A folder counts only when all of it went one way."""
    renames, deleted = history
    now, seen = path, set()
    while not os.path.exists(os.path.join(project.root, now)) and now not in seen:
        seen.add(now)
        direct = next((new for old, new in renames if old == now), "")
        if direct:
            now = direct
            continue
        inside = [(old, new) for old, new in renames if old.startswith(now + "/")]
        folders = {new[:len(new) - len(old) + len(now)] for old, new in inside if new.endswith(old[len(now):])}
        if len(folders) != 1 or any(not new.endswith(old[len(now):]) for old, new in inside) \
                or any(gone.startswith(now + "/") for gone in deleted):
            return ""
        home = folders.pop()
        # Moved up into a parent, the old ban would cover far more than it did.
        if (now + "/").startswith(home + "/") or not home:
            return ""
        now = home
    return now if now != path and os.path.exists(os.path.join(project.root, now)) else ""


def _gone(project, path):
    """Tracked once, and neither here nor on main now. A branch that only moved it does not count."""
    if os.path.exists(os.path.join(project.root, path)):
        return False
    if not ends._git(project, "log", "-1", "--format=%h", "--", path)[1]:
        return False
    return not any(ends._git(project, "cat-file", "-e", f"{main}:{path}")[0] for main in ends._newest_mains(project))


def _named_paths(text):
    for span in SPAN.findall(text):
        for token in span.split():
            token = token.strip("\"'(),;:").rstrip(".")
            token = token[2:] if token.startswith("./") else token
            if token.startswith(("-", "/", "~", "$", "@", "..")) or "://" in token or set(token) & set("*?<>{}[]|="):
                continue
            if "/" in token or re.search(r"\.[A-Za-z]{1,5}$", token):
                yield token.rstrip("/")


def _swap_path(text, old, new):
    return re.sub(r"(?<![\w.-])(?<![\w-]/)" + re.escape(old) + r"(?![\w-])(?!\.\w)", lambda _: new, text)


def _carry(project, old_id, new_id, moved):
    """The same rule under a new path keeps its count of breaks and what was read about it."""
    with project.lock():
        ledger, cache = project.read_state("ledger"), project.read_state("claude-md")
        if old_id in ledger:
            ledger[new_id] = ledger[old_id]
            project.write_state("ledger", ledger)
        if old_id in cache:
            entry = cache[old_id]
            for key in ("keep_out", "folders", "no_commands", "allow_commands"):
                for old, new in moved:
                    entry[key] = [_swap_path(value, old, new) for value in entry.get(key, [])]
            cache[new_id] = entry
            project.write_state("claude-md", cache)


def _stale_paths(project):
    told, renames = [], None
    for line in claudemd.lines(project):
        rule_id, name, number, old = line
        missing = [p for p in _named_paths(old) if _gone(project, p)]
        if not missing:
            continue
        renames = _renames(project) if renames is None else renames
        new, moved, lost = old, [], []
        for path in missing:
            home = _new_home(project, path, renames)
            if home:
                new, moved = _swap_path(new, path, home), moved + [(path, home)]
            else:
                lost.append(path)
        if new != old:
            why = ", ".join(f"git shows {a} moved to {b}" for a, b in moved)
            _carry(project, rule_id, claudemd.line_id(name, new), moved)
            told.append(_proven(project, line, new, why) or f'{name} says "{old}", but {why}.')
        for path in lost:
            told.append(f'{name} says "{old}", but {path} is no longer in the project. Do not rely on that path.')
    return told


def _renamed_text(text, moved):
    """A note with the new paths, leaving what was said, what ran and what happened before as it was."""
    keep = ("until_gone:", "command:", "fix:", "- **Failed:**", "- **Worked:**", "- **Until:**")
    out, past, quoted = [], False, False
    for line in text.split("\n"):
        past = past or line == notes.HISTORY
        if line.startswith("> ") and not quoted:
            quoted = True
            out += ["## Their words, before the rename", ""]
        if not past and not line.startswith(("> ",) + keep):
            for old, new in moved:
                line = _swap_path(line, old, new)
        out.append(line)
    return "\n".join(out)


def _moved_notes(project):
    """A note about a file or folder that moved is now about the new place."""
    told, renames = [], None
    for note in notes.load(project).values():
        if note.get("status") != "noted" or note.get("type") not in ("rule", "fact", "decision"):
            continue
        named = note.get("keep_out", []) + note.get("folders", []) + \
            re.findall(r"[\w.-]+(?:/[\w.-]+)+", note.get("title", ""))
        moved = []
        for path in dict.fromkeys(p.strip("/").rstrip(".") for p in named):
            if not path or not _gone(project, path):
                continue
            renames = _renames(project) if renames is None else renames
            home = _new_home(project, path, renames)
            if home:
                moved.append((path, home))
        if not moved:
            continue
        what = ", ".join(f"{old} moved to {new}" for old, new in moved)
        try:
            with project.lock():
                notes.archive(project, note["id"], store.today())
                project.write(note["path"], _renamed_text(_read(note["path"]), moved))
                notes.amend(project, note["id"], f"{store.today()}: renamed, git shows {what}.")
        except (OSError, store.SecretFound, UnicodeError):
            continue
        told.append(f"{what}: what was said about it now names the new place. {note.get('title')}")
    return told


def _repeats(lines):
    """Indexes of list items that repeat the line right above, with nothing of their own under them.

    Only these are surely the same instruction: further apart, the headings and sentences between can change
    what a line means.
    """
    fenced, found = False, []
    for index, raw in enumerate(lines):
        if raw.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if fenced or not index or not BULLET.match(raw) or raw.rstrip() != lines[index - 1].rstrip():
            continue
        indent = len(raw) - len(raw.lstrip())
        after = lines[index + 1:]
        below = next((line for line in after if line.strip()), "")
        # Straight below, anything but another item or a heading continues this one.
        if below and (len(below) - len(below.lstrip()) > indent or
                      (after[0].strip() and not BULLET.match(below) and not below.startswith("#"))):
            continue
        found.append(index)
    return found


def _doubles(project):
    """The same list item twice in a row."""
    told = []
    for name in claudemd.FILES:
        try:
            lines = _read(os.path.join(project.root, name)).splitlines()
        except (OSError, UnicodeError):
            continue
        # From the bottom up, so the line numbers above stay right.
        for index in reversed(_repeats(lines)):
            line = claudemd.bare(lines[index])
            if len(line) >= 8 and redact.is_clean(line, project.known, project.root):
                double = (claudemd.line_id(name, line), name, index + 1, line)
                told.append(_proven(project, double, "", "the same line stands twice", twice=True))
    return told


def _ended_lines(project):
    told = []
    for line in claudemd.lines(project):
        entry = rules.record(project, line[0])
        # Taken out only once: a person who puts the line back keeps it.
        if entry.get("ended") and entry.get("by") == "code" and not entry.get("removed"):
            told.append(_proven(project, line, "", f"it ended on {entry['ended']}: {entry.get('reason', '')}"))
            rules.mark(project, line[0], removed=True)
    return told


def at_start(project):
    """The checks plain code can do as a session starts. Returns what Claude should be told."""
    told = []
    for check in (_ended_lines, _stale_paths, _moved_notes, _doubles):
        try:
            told += check(project)
        except Exception as error:  # one broken check must not stop the others
            project.log(f"{check.__name__} failed: {type(error).__name__} {error}")
    return [t for t in told if t]
