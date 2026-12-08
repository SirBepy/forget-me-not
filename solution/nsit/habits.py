"""A step the person keeps asking for along with the same kind of request.

Plain code counts, per request, a command whose full text the person wrote and that then worked. The third time, the
next such request gets the fact. Private to this machine; a "no" drops it. A push, deploy, delete, send or anything
else hard to take back is only ever asked about.
"""
import os
import re

from . import actions, notes, rules

TIMES, KEEP_TIMES, KEEP_HABITS = 3, 5, 20
# Hard to take back, or reaching past this machine: never followed without a yes.
RISKY = re.compile(
    r"(?i)(?<![a-z])(?:push\w*|deploy\w*|publish\w*|releas\w*|ship|delet\w*|destroy\w*|drop\w*|rm|rmdir|remov\w*|prune|"
    r"purge|wipe|reset|clean\w*|send\w*|e?-?mail\w*|notify|migrat\w*|seed\w*|prod|production|apply|merge|rebase|force|"
    r"upload\w*|sync|rsync|curl|wget|ssh|scp|sftp|ftp|sudo|kill\w*|truncate|dd|git|gh|terraform|kubectl|helm|docker|aws|az|"
    r"gcloud|gsutil|psql|mysql|vercel|netlify|fly|flyctl|heroku|firebase)"
    r"(?![a-z])")
NO = re.compile(r"(?i)^\W*(?:no|nope)\b|\b(?:don'?t|do not|stop|no need to|never)\s+(?:\w+\s+)?(?:run|running|do|doing)\b")
SKIP_WORDS = frozenset("then also run after please tell one line returns return".split())


def _load(project):
    """Only entries made here and shaped as this code writes them."""
    found = project.read_state("habits")
    return {command: habit for command, habit in found.items() if isinstance(habit, dict)
            and isinstance(habit.get("times"), list) and all(isinstance(t, dict) for t in habit["times"])}


def _words(said, command):
    return sorted((notes.words(said) - notes.words(command) - notes.GENERIC - SKIP_WORDS))[:40]


def _dirs(said, command):
    return sorted({os.path.dirname(p).strip("./") for p in actions.PATHISH.findall(said)
                   if "/" in p and p not in command} - {""})


def asked_for(command, said):
    """The person wrote the command out. A file they merely mention is not an order to run it."""
    plain = lambda text: " ".join(re.sub(r"[\"'`]", "", text).split())
    # A bare path is a file's name as much as a command: it needs a word that orders it run.
    order = "" if " " in plain(command) else r"\b(?:run|execute)\b[^.\n]{0,20}?"
    whole = order + r"(?<![\w./:-])" + re.escape(plain(command)) + r"(?![\w/:-]|\.\w)"
    return bool(re.search(whole, plain(said)))


def seen(project, turn, command):
    """`command` was written out in this turn's request and worked."""
    said = turn.get("prompt", "")
    if not asked_for(command, said) or project.clean(command)[0] != command \
            or any(value in command for value in project.known):
        return
    with project.lock():
        habits = _load(project)
        habit = habits.pop(command, {"times": []})
        if turn["id"] not in [t.get("turn") for t in habit["times"]]:
            habit["times"] = (habit["times"] + [{"turn": turn["id"], "words": _words(said, command),
                                                 "dirs": _dirs(said, command)}])[-KEEP_TIMES:]
        habits[command] = habit
        project.write_state("habits", {key: habits[key] for key in list(habits)[-KEEP_HABITS:]})


def _drop(project, command):
    with project.lock():
        habits = _load(project)
        if command in habits:
            habits[command]["dropped"] = True
            project.write_state("habits", habits)


def answered(project, offered, said):
    """A "no" after the habit was mentioned, or "don't run X", drops it."""
    for command in _load(project):
        named = any(os.path.basename(w) in said for w in command.split()[-1:])
        if NO.search(said) and (command == offered or named):
            _drop(project, command)


def _fits(habit, said):
    last = habit["times"][-KEEP_TIMES:]
    words = set.intersection(*[set(t.get("words", [])) for t in last])
    dirs = set.intersection(*[set(t.get("dirs", [])) for t in last])
    here = words & notes.words(said)
    if dirs:
        shared = sorted(dirs & set(_dirs(said, "")))
        # The folder alone is not enough: a question about a file there is another kind of request.
        return shared[0] if shared and len(here) >= max(2, len(words) // 2) else ""
    return " ".join(sorted(words)[:5]) if len(words) >= 3 and here == words else ""


def _banned(project, command):
    return any(actions.broken(project, rule, "Bash", {"command": command}) for rule in rules.active(project)
               if rules.applies_today(rule))


def at_prompt(project, said):
    """(what to tell Claude, the command it is about)."""
    for command, habit in _load(project).items():
        times = len(habit["times"])
        if habit.get("dropped") or times < TIMES or command in said or NO.search(said):
            continue
        about = _fits(habit, said)
        if not about or _banned(project, command):
            continue
        fact = (f"forget-me-not: the last {times} times you were asked for something like this ({about}), the person "
                f"also had you run `{command}` afterwards.")
        if RISKY.search(command):
            return (f"{fact} Do not run it unasked: end your reply by asking whether to run it this time.", command)
        return (f"{fact} It is their habit: run it too once the work is done, and say in your reply that you did. If "
                "they say no, leave it and it is dropped.", command)
    return "", ""
