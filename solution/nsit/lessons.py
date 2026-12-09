"""What failed on this machine, and what worked instead.

Code watches the exit codes and keeps a dated record; the note-taker says whether a failed and a working command did
the same job, and why. A command the person names is run, with its history told. One Claude picks itself is held back
while the record is fresh: until it works, its script changes, the working one fails too, or a month passes. Only a
failure seen here holds anything back, so a teammate's lesson informs and no more.
"""
import datetime
import hashlib
import os
import re
import shlex

from . import actions, ends, habits, incidents, notes, redact, rules, store, upkeep

KEEP = 5
STEER_DAYS = 30
TEMPORARY_DAYS = 7
# Failures of one command, with nothing changed in between, before it is held back without a known fix.
STRIKES = 3
# Words that two unrelated commands often share.
COMMON = frozenset("sh bash zsh python python3 node npm pnpm yarn bun uv pip npx make git sudo env cd run exec "
                   "echo true cat ls".split())
# Failures that pass by themselves or that only the person can mend: they are told, never used to refuse.
TEMPORARY = re.compile(
    r"(?i)could not resolve|connection (?:refused|reset|timed out)|network (?:is )?unreachable|timed? ?out|\btimeout\b|"
    r"temporar|rate.?limit|too many requests|\b(?:429|502|503|504)\b|lock(?:ed\b| held| is held| file exists)|"
    r"could not (?:get|acquire )?\s*(?:a |the )?lock|another process|resource busy|no space left|"
    r"authentication (?:failed|required)|permission denied \(publickey|unauthori[sz]ed|\bforbidden\b|not logged in|"
    r"(?:please|you must) (?:log|sign) ?in|(?:api[ _-]?key|token|password|credentials?)\b[^\n]{0,30}\b"
    r"(?:not set|missing|expired|invalid)|(?:missing|no) (?:api[ _-]?key|token|credentials?)\b|"
    r"(?:key|token|secret|password)\b[^\n]{0,20}\b(?:is )?(?:not set|unset|not provided)\b|"
    r"ENOTFOUND|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EAI_AGAIN|certificate (?:has expired|verify)")


# The person's own word that a command is fine again.
CORRECTED = re.compile(r"(?i)\b(?:works (?:again|now|fine)|(?:is|are) working (?:again|now)|(?:is|was|has been|got) "
                       r"(?:now )?fixed|(?:i|we)(?:'ve| have)? fixed|(?:is|should be) fine now)\b")

# The command ran and something else broke: no ground for rewording the line that gives it.
ELSEWHERE = re.compile(r"(?i)\bdaemon\b|cannot find module|module not found|\bassert(?:ionerror)?\b|"
                       r"\b[1-9]\d* (?:tests? )?(?:failed|failing)\b|\btests? failed\b")

# A line a program prints when it breaks. Only a hint: the note-taker says whether the command really failed.
BROKE = re.compile(r"(?im)^(?:[\w./-]+: )?(?:error|fatal)\b|command not found|: not found$|no such file or directory|"
                   r"^traceback \(most recent")


def norm(command):
    return " ".join(str(command).split())


def _simple(command):
    """Each simple command, spelled one way."""
    return [" ".join(words) for words, _ in actions.segments(command) if words]


def _work(command):
    out = set()
    for words, _ in actions.segments(command):
        for word in words:
            base = os.path.basename(word).lower()
            if base and " " not in base and not word.startswith("-") and not actions.ASSIGN.match(word) \
                    and base not in COMMON:
                out.add(base)
    return out


def _pieces(command):
    """The words a command is about, also those inside a name: `test-old.sh` is about "test"."""
    whole = _work(command)
    return whole | {p for word in whole for p in re.split(r"[-_.:]", word) if len(p) > 2 and p not in COMMON}


def _only_to_root(parts, index, root):
    """Whether all that `&&` puts before this part is `cd` into the project itself, which changes nothing about it."""
    while index and parts[index][2] == "&&":
        index -= 1
        words = parts[index][0]
        if len(words) != 2 or words[0] != "cd" \
                or os.path.realpath(os.path.join(root, words[1])) != os.path.realpath(root):
            return False
    return True


def _statuses(command, output, root):
    """(command, exit code, what it printed) for each part of a chain that echoes its own `$?` right after it."""
    parts, found, at = actions.chain(command), [], 0
    echoes = [(i, " ".join(p[0][1:])) for i, p in enumerate(parts) if p[0][:1] == ["echo"] and "$?" in " ".join(p[0])]
    for nth, (index, text) in enumerate(echoes):
        if index == 0 or text.count("$?") != 1:
            continue
        ran, _, before, after = parts[index - 1]
        # After a pipe or && the number is not this command's alone, and `!` turns it round. `cd here &&` is the one
        # setup that can be dropped: `export X=1 && run` or `cd sub && run` is not the same command as `run`.
        if before not in ("", ";", "&&") or after != ";" or ran[:1] in ([], ["!"]) \
                or not _only_to_root(parts, index - 1, root):
            continue
        head, tail = text.split("$?")
        hits = list(re.finditer(rf"(?m)^{re.escape(head)}(\d{{1,3}}){re.escape(tail)}\r?$", output))
        if head or tail:
            # A missing marker (cut output) or an extra one would shift every number to another command.
            if len(hits) != sum(other == text for _, other in echoes):
                continue
            hit = hits[sum(other == text for _, other in echoes[:nth])]
        else:
            # A bare number looks like any other, so only the last line of the last echo is sure.
            if index != len(parts) - 1 or not hits or output[hits[-1].end():].strip():
                continue
            hit = hits[-1]
        found.append((shlex.join(ran), int(hit.group(1)), output[at:hit.start()].strip()))
        at = hit.end()
    return found


def _broke_line(output):
    """The line that says what broke. What the rest of the chain printed after it says nothing about the failure."""
    lines = output.splitlines()
    for number, line in enumerate(lines):
        if BROKE.search(line):
            if line.lower().startswith("traceback"):
                return next((x for x in lines[number + 1:] if x and not x[0].isspace()), line)
            return line
    return ""


def _suspect(command, output):
    """The one command of a chain that may have failed unseen: the chain exited 0 on what came after it."""
    parts = actions.chain(command)
    running = [i for i, part in enumerate(parts) if part[0] and _runs_something(shlex.join(part[0]))]
    if len(running) != 1 or parts[running[0]][3] not in (";", "|") or running[0] == len(parts) - 1 \
            or not BROKE.search(output):
        return ""
    return shlex.join(parts[running[0]][0])


def _runs_something(command):
    names = [actions._program(words)[0] for words, _ in actions.segments(command)]
    return any(n and n not in actions.NOT_RUNNING and n != "git" for n in names)


def _alone(command):
    """The command when it is one simple one, else "": a chain's exit code says nothing about its parts."""
    parts = _simple(command)
    return parts[0] if len(parts) == 1 and "\n" not in str(command).strip() else ""


def _pending_turn(session):
    return session["pending"][-1] if session["pending"] else None


def _scripts_stamp(project, command):
    """One hash over the project files a command names, "" when it names none."""
    found = hashlib.sha1()
    named = False
    for words, _ in actions.segments(command):
        for word in words:
            path = os.path.realpath(os.path.join(project.root, word))
            if not path.startswith(project.root + os.sep) or not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as handle:
                    found.update(handle.read(200_000).replace(b"\r\n", b"\n"))
                named = True
            except OSError:
                continue
    return found.hexdigest() if named else ""


def _tree_stamp(project):
    """Changes when the person or Claude changes the project. The plugin's own notes do not count."""
    folder = project.show(project.knowledge)
    rest = ["--", "."] + ([] if os.path.isabs(folder) else [f":(exclude){folder}"])
    if not ends._git(project, "rev-parse", "--git-dir")[0]:
        return ""  # without git nothing tells that nothing changed
    seen = [ends._git(project, *args, *rest)[1] for args in
            (("log", "-1", "--format=%h"), ("diff", "HEAD"), ("status", "--porcelain"))]
    for name in ends._git(project, "ls-files", "--others", "--exclude-standard", *rest)[1].splitlines()[:300]:
        try:
            found = os.stat(os.path.join(project.root, name))
            seen.append(f"{name} {found.st_size} {found.st_mtime_ns}")
        except OSError:
            continue
    return hashlib.sha1("\n".join(seen).encode("utf-8", "replace")).hexdigest()


def _age(day):
    try:
        return (datetime.date.fromisoformat(store.today()) - datetime.date.fromisoformat(day)).days
    except (TypeError, ValueError):
        return 10_000


def _fresh(record):
    return _age(record.get("days", [""])[-1]) <= (TEMPORARY_DAYS if record.get("temporary") else STEER_DAYS)


def _named(command, said):
    """Did the person ask for this command, by its text or by the script it runs?"""
    plain = lambda text: norm(re.sub(r"[\"'`]", "", text))
    said, command = plain(said), plain(command)
    if not said:
        return False
    if command in said:
        return True
    return any(word in said for words, _ in actions.segments(command) for word in words
               if not word.startswith("-") and re.search(r"[\w-]/[\w-]|\w\.[a-z]{1,4}$", word))


def _clean_error(project, error):
    error = str(error)
    for value in project.known:
        error = error.replace(value, redact.WITHHELD)
    # A bracketed aside is its own piece, so a secret in it does not take the reason with it.
    return project.clean(error.replace(" (", "\n("))[0][-600:]


def _record(project, command, error):
    """Kept in a file nothing scans, so a command holding anything secret is not kept at all."""
    if project.clean(command)[0] != command or any(value in command for value in project.known):
        return
    lines = [line.strip() for line in error.splitlines() if line.strip() and not line.startswith(("(", "Exit code"))]
    last = (lines[-1] if lines else "")[:160]
    with project.lock():
        records = project.read_state("commands")
        old = records.get(command, {})
        tree = _tree_stamp(project)
        same = old.get("error") == last and old.get("tree") == tree
        records[command] = {"days": (old.get("days", []) + [store.today()])[-KEEP:], "error": last,
                            "temporary": bool(TEMPORARY.search(error)), "tree": tree,
                            "elsewhere": bool(ELSEWHERE.search(error)),
                            "strikes": old.get("strikes", 0) + 1 if same else 1,
                            "scripts": _scripts_stamp(project, command)}
        project.write_state("commands", {key: records[key] for key in list(records)[-40:]})


def _forget_record(project, command):
    with project.lock():
        records = project.read_state("commands")
        if records.pop(command, None) is not None:
            project.write_state("commands", records)


def _live_lessons(project):
    return [n for n in notes.load(project).values()
            if n.get("type") == "lesson" and n.get("status") == "noted" and n.get("command")]


def retire(project, note, why):
    try:
        with project.lock():
            notes.amend(project, note["id"], f"Retired on {store.today()}: {why} Do not follow it.", status="ended")
    except (OSError, store.SecretFound):
        return
    _forget_record(project, _alone(note["command"]) or norm(note["command"]))
    # Another live lesson may give the same working command, and then the line still holds.
    if not any(norm(other.get("fix", "")) == norm(note.get("fix", "")) for other in _live_lessons(project)):
        upkeep.unwrite(project, note["command"], note.get("fix", ""), why)


def sweep(project):
    """A lesson about a script that has changed since is over, before it is shown or refuses anything."""
    kept = project.read_state("lesson-scripts")
    for note in _live_lessons(project):
        stamp = kept.get(note["id"])
        if stamp and stamp != _scripts_stamp(project, note["command"]):
            retire(project, note, "the script it was learned on has changed.")
    records = project.read_state("commands")
    changed = [c for c, r in records.items() if r.get("scripts") and r["scripts"] != _scripts_stamp(project, c)]
    for command in changed:
        _forget_record(project, command)


def theirs(project, note):
    """A lesson a teammate's machine taught: it informs here and never holds anything back."""
    return note.get("type") == "lesson" and bool(note.get("said_by")) and note["said_by"] != project.speaker()


def _tally(project, command, outcome):
    """What a teammate's failed command does when it is really run here, kept in the person's own folder."""
    for note in _live_lessons(project):
        if _simple(note["command"]) == _simple(command) and theirs(project, note):
            mine = store.Personal(project)
            with mine.lock():
                seen = mine.read_state("coworkers")
                who = seen.setdefault(note["said_by"], {})
                who[f"{os.path.basename(project.root)}/{note['id']}"] = outcome
                mine.write_state("coworkers", seen)


def about(project, note):
    """What to say beside a teammate's lesson."""
    if note.get("status") != "noted" or not theirs(project, note):
        return ""
    who = note["said_by"]
    out = f"This was seen on {who}'s machine, not here, so it informs and never blocks."
    seen = list(store.Personal(project).read_state("coworkers").get(who, {}).values())
    failures = seen.count("failed")
    if len(seen) >= 3 and failures * 2 > len(seen):
        return (f"{out} {failures} of {len(seen)} of {who}'s failures also happened here, so take the other way at "
                "once and say why.")
    if len(seen) >= 3 and failures * 2 < len(seen):
        return f"{out} {len(seen) - failures} of {len(seen)} of {who}'s failures did not happen here: just mention it."
    return (f"{out} With two equally good ways, take the one that did not fail for {who}. Otherwise run it and see "
            "whether it fails here too, but never try a deploy, delete, publish or migration just to see.")


def failed(project, session_id, command, error):
    if str(error).lstrip().startswith("forget-me-not"):
        return  # the plugin's own refusal is not the command failing
    if "\n" in str(command).strip() or not _runs_something(norm(command)):
        return
    command, error = norm(command), _clean_error(project, error)
    alone = _alone(command)
    passing = bool(TEMPORARY.search(error))
    if alone and not passing:
        _tally(project, alone, "failed")
        # What was said to work does not either, so the old way is open to be tried again.
        over = [n for n in _live_lessons(project)
                if _simple(n.get("fix", "")) == [alone] and not theirs(project, n)]
        for note in over:
            retire(project, note, f"the command it gave, `{alone}`, failed too.")
        with project.lock():
            records = project.read_state("commands")
            others = [c for c in records if c != alone and _work(c) & _work(alone)]
            for other in others:
                records[other]["strikes"] = 0
            if others:
                project.write_state("commands", records)
        if over:
            _record(project, alone, error)
            return
    _record(project, alone or command, error)
    with project.lock():
        session = project.read_session(session_id)
        rest = [f for f in session["failed"] if f["command"] != command]
        turn = _pending_turn(session)
        session["failed"] = (rest + [{"command": command, "error": error,
                                      "turn": turn["id"] if turn else ""}])[-KEEP:]
        project.write_session(session_id, session)


def succeeded(project, session_id, command, output="", part=False):
    """`part` is one command of a chain whose own exit code the chain printed: the chain is already in `ran`."""
    raw, one_line = str(command), "\n" not in str(command).strip()
    command = norm(command)
    alone = _alone(raw)
    statuses = [] if alone else _statuses(raw, output, project.root)
    # Alone or joined by && alone, exit 0 proves every part of it.
    if not re.search(r"[;|\n]", raw.strip()):
        _forget_record(project, alone or command)
        _tally(project, command, "worked")
        for note in _live_lessons(project):
            if _simple(note["command"]) == _simple(command) and not theirs(project, note):
                retire(project, note, "the command works as it is again.")
    with project.lock():
        session = project.read_session(session_id)
        # As it ran: with the line breaks, a comment line still ends where it did.
        session["ran"] = (session["ran"] + ([] if part else [raw]))[-30:]
        left, turn = [], _pending_turn(session)
        if turn is not None:
            _count_habits(project, turn, raw)
        if turn is not None and _runs_something(command):
            if alone:
                turn["worked"] = (turn.get("worked", []) + [alone])[-8:]
            elif output.strip():
                # A chain or pipe can exit 0 with a broken part in it; only its words tell.
                turn["chains"] = (turn.get("chains", []) +
                                  [{"command": command, "output": _clean_error(project, output)[-400:]}])[-4:]
        # A chain that tells its parts' exit codes is paired part by part below, not as a whole.
        for past in [] if statuses else session["failed"]:
            if _simple(past["command"]) == _simple(command):
                continue  # it works as it is: a one-off, not a lesson
            # Looking at the script that failed (cat, grep) is not a way of doing its job.
            ran = turn is not None and one_line and _runs_something(command)
            shared = ran and _pieces(past["command"]) & _pieces(command)
            # In the same request the two may do one job and share no word (test-old.sh, then e2e.sh).
            same_request = ran and alone and past.get("turn") == turn["id"] \
                and sum(f["command"] == past["command"] for f in turn.get("fixes", [])) < 2
            if shared or same_request:
                pair = {key: past[key] for key in ("command", "error", "suspect") if key in past}
                pair["fix"] = command
                if pair not in turn.get("fixes", []):
                    turn["fixes"] = (turn.get("fixes", []) + [pair])[-KEEP:]
            if not shared:
                left.append(past)
        if not statuses:
            hidden = "" if alone else _suspect(raw, output)
            if hidden:
                left = [past for past in left if past["command"] != hidden]
                left.append({"command": hidden, "error": _clean_error(project, _broke_line(output)), "suspect": True,
                             "turn": turn["id"] if turn else ""})
            session["failed"] = left[-KEEP:]
        project.write_session(session_id, session)
    for one, code, text in statuses:
        if code:
            failed(project, session_id, one, f"Exit code {code}\n{text or output.strip()}"[-2000:])
        else:
            succeeded(project, session_id, one, part=True)


def _count_habits(project, turn, raw):
    """A command the person named that this exit 0 proves: every part of an && line, else only the last one."""
    parts = actions.chain(raw)
    if re.search(r"[;|\n]", raw.strip()):
        parts = parts[-1:] if parts and parts[-1][2] != "|" else []
    for words, _, _, _ in parts:
        one = shlex.join(words)
        program = actions._program(words)[0]
        if program and program not in actions.NOT_RUNNING and _named(one, turn.get("prompt", "")):
            habits.seen(project, turn, one)


def corrected(project, said):
    """Their word that a command works again clears what was held against it, at once."""
    if not CORRECTED.search(said) or said.rstrip().endswith("?"):
        return
    for note in _live_lessons(project):
        if _named(note["command"], said):
            retire(project, note, f"{project.speaker()} said it works.")
    for command in list(project.read_state("commands")):
        if _named(command, said):
            _forget_record(project, command)


def _banned(project, command):
    return any(actions.broken(project, rule, "Bash", {"command": command}) for rule in rules.active(project)
               if rules.applies_today(rule))


def _write(project, item, command, fix, speaker, today, as_ran=True):
    """`as_ran` is False when `fix` is not spelled as it ran: its quotes are gone."""
    title = project.clean(str(item.get("title") or ""))[0].strip()
    why = project.clean(str(item.get("why") or ""))[0].strip()
    if not title or "[withheld]" in title:
        return
    existing = notes.load(project)
    old = next((n["id"] for n in existing.values()
                if n.get("type") == "lesson" and norm(n.get("command", "")) == command), None)
    match = [str(m) for m in item.get("match") or []] + sorted(_work(command))
    note = {"type": "lesson", "status": "noted", "title": title, "why": why.replace("[withheld]", ""),
            "who": speaker, "when": today, "said_by": speaker, "said_on": today, "command": command,
            "fix": fix, "match": match}
    try:
        if old:
            notes.archive(project, old, today)
        note_id = notes.save(project, note, old)
        with project.lock():
            kept = project.read_state("lesson-scripts")
            kept[note_id] = _scripts_stamp(project, command)
            project.write_state("lesson-scripts", kept)
    except (store.SecretFound, OSError) as error:
        project.log(f"a lesson was not written: {type(error).__name__}")
        return
    # A failure that passes by itself says nothing about how the command is written.
    # No record left means it worked again since.
    record = project.read_state("commands").get(_alone(command) or command)
    if as_ran and _alone(fix) and record and not (record.get("temporary") or record.get("elsewhere")):
        upkeep.rewrite(project, command, fix, note["why"] or title)


def save(project, items, fixes, speaker, today):
    """Writes the lessons the note-taker confirmed, one per failed command."""
    done = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("k"), int) or not 0 < item["k"] <= len(fixes):
            continue
        pair = fixes[item["k"] - 1]
        if pair["command"] not in done:
            done.add(pair["command"])
            if pair.get("suspect"):
                # No exit code was ever seen for it, so the record starts with the note-taker's yes.
                _record(project, pair["command"], pair["error"])
            _write(project, item, pair["command"], pair["fix"], speaker, today)


def save_hidden(project, items, turns, speaker, today):
    """Failures the note-taker read in the output of a chain. Both commands must be ones that really ran."""
    chained = {part for t in turns for c in t.get("chains", []) for part in _simple(c["command"])}
    ran = chained | {w for t in turns for w in t.get("worked", [])}
    for item in items:
        if not isinstance(item, dict):
            continue
        command, fix = _alone(norm(item.get("command") or "")), _alone(norm(item.get("fix") or ""))
        if command in chained and fix in ran and fix != command:
            error = _clean_error(project, item.get("error") or "")
            _record(project, command, error)
            _write(project, item, command, fix, speaker, today, as_ran=False)


def at_prompt(project, said):
    """What failed before among the commands this message names."""
    told = []
    for command, record in project.read_state("commands").items():
        # One they told Claude never to run is not "run as asked": the rule's own question comes first.
        if not _fresh(record) or not _named(command, said) or _banned(project, command):
            continue
        days = ", ".join(dict.fromkeys(record.get("days", [])))
        told.append(f"`{command}` failed here on {days}: {record.get('error')}. The person named it, so run it as "
                    "asked, not another command in its place, and say in your reply that it failed before, even if "
                    "they asked for a short answer.")
    return ("forget-me-not:\n\n" + "\n\n".join(told[:3])) if told else ""


def before_run(project, session_id, command):
    """Why a command that failed here should not run again, for one the person did not name."""
    sweep(project)
    records = project.read_state("commands")
    if not records:
        return ""
    parts = _simple(norm(command))
    turn = _pending_turn(project.read_session(session_id))
    said = turn.get("prompt", "") if turn else ""
    for failing, record in records.items():
        old = _simple(failing)
        if not old or old[-1] not in parts or record.get("temporary") or not _fresh(record) or _named(failing, said):
            continue
        days = ", ".join(dict.fromkeys(record.get("days", [])))
        # Only the person's own lesson picks the command Claude is told to run: not a teammate's, not an unsigned one.
        note = next((n for n in _live_lessons(project)
                     if _simple(n["command"])[-1:] == old[-1:] and n.get("said_by") == project.speaker()), None)
        if note and not all(p in parts for p in _simple(note.get("fix", ""))):
            why = note.get("why") or note.get("title")
            return (f"forget-me-not: `{failing}` failed here on {days}. {why} What worked: `{note.get('fix')}`. Run "
                    "that and say so. The first form runs again if the person asks for it by name.")
        if not note and record.get("strikes", 0) >= STRIKES and record.get("tree") \
                and record["tree"] == _tree_stamp(project):
            return (f"forget-me-not: `{failing}` has failed {record['strikes']} times on {days} with nothing changed "
                    f"in between: {record.get('error')}. Do not run it again as it is: find the cause or another way, "
                    "or tell the person. It runs if the person asks for it by name.")
    return ""
