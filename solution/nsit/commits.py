"""The notes get commits of their own, on the branch the person is on, so they never sit inside a work commit.

Staged by path only. Skipped during a rebase, merge, cherry-pick or revert, on a detached HEAD, with no git,
or when the notes live outside the project. Nothing is ever pushed or fetched.
"""
import os
import re
import signal
import subprocess
import time

from . import actions, notes, redact, store

# with-commits: just before Claude commits work. every-change: after each filing. off: never.
MODES = ("with-commits", "every-change", "off")
# After one of these in the same command, the commit lands somewhere else than HEAD is now.
MOVES = ("checkout", "switch", "reset", "rebase", "merge", "pull", "cherry-pick", "revert", "stash")
# These build on the last commit or reuse it, and a notes commit in between would become that commit.
ON_LAST = re.compile(r"^(?:--amend|--dry-run|--fixup|--squash|--reuse-message|--reedit-message)(?:=|$)|^-[Cc]$")
MAX_BYTES = 200_000
# A notes commit left running longer than this is taken for dead, whatever git's lock says.
RUNNING = 600
BUSY = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")
TICKET = re.compile(r"\s*(\[?[A-Z][A-Z0-9]{1,9}-\d+\]?|#\d+)(?=[:\s]|$)")


def mode():
    chosen = (os.environ.get("NSIT_COMMIT_NOTES") or os.environ.get("CLAUDE_PLUGIN_OPTION_COMMIT_NOTES") or "")
    chosen = chosen.strip().lower().replace("_", "-")
    return chosen if chosen in MODES else MODES[0]


def _into(folder, target, root):
    if target in ("$CLAUDE_PROJECT_DIR", "${CLAUDE_PROJECT_DIR}", "$(git rev-parse --show-toplevel)"):
        return root or folder
    # Any other variable, and `cd -`, cannot be followed, so it counts as somewhere else.
    if target == "-" or "$" in target or "`" in target:
        return os.sep
    return os.path.join(folder, os.path.expanduser(target))


def _inside(root, folder):
    """Does a commit made in this folder land in the project's own repository?"""
    folder = os.path.realpath(folder)
    if not (folder + os.sep).startswith(root + os.sep):
        return False
    while folder != root:
        if os.path.exists(os.path.join(folder, ".git")):
            return False
        folder = os.path.dirname(folder)
    return True


def message_of(command, root=None, cwd=None):
    """The message of the `git commit` in a shell command ("" when it gives none), or None when there is none.

    With `root`, a commit that `cd` or `-C` sends to another repository counts as none.
    """
    where = cwd or root or ""
    for words, _ in actions.segments(command):
        name, args = actions._program(words)
        if name in ("cd", "pushd"):
            where = _into(where, next((a for a in args if a == "-" or not a.startswith("-")), "~"), root)
        if name != "git":
            continue
        at = where
        while len(args) > 1 and args[0] in ("-C", "-c"):
            if args[0] == "-C":
                at = _into(at, args[1], root)
            args = args[2:]
        # A repository made in this very command is not the project's.
        if root and args[:1] == ["init"]:
            return None
        if args[:1] and args[0] in MOVES:
            return None
        if args[:1] != ["commit"]:
            continue
        if any(ON_LAST.match(arg) for arg in args[1:]) or (root and not _inside(root, at)):
            return None
        message = ""
        for index, arg in enumerate(args):
            if re.fullmatch(r"-[a-zA-Z]*m|--message", arg) and index + 1 < len(args):
                message = args[index + 1]
                break
            if arg.startswith("--message="):
                message = arg.partition("=")[2]
                break
        # `-m "$(cat <<'EOF'` puts the message on the lines below.
        heredoc = re.search(r"<<-?\s*['\"]?\w+['\"]?[^\n]*\n\s*([^\n]+)", command)
        return heredoc.group(1) if heredoc and (not message or message.startswith("$(")) else message
    return None


def _git(project, *args, timeout=6, leave=False):
    """(worked, output). With `leave`, a slow git is left running and `worked` is None."""
    try:
        run = subprocess.Popen(["git", "-C", project.root, *args], stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL if leave else subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True, errors="replace", start_new_session=True)
    except (OSError, ValueError):
        return False, ""
    try:
        out = run.communicate(timeout=timeout)[0] or ""
    except subprocess.TimeoutExpired:
        # The person's commit hooks may have set uncommitted work aside; stopped now, they never put it back.
        if leave:
            return None, ""
        # Asked to stop, not killed, so git removes its index lock. The whole group: its hooks hold the pipe.
        for how in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(run.pid, how)
                run.communicate(timeout=3)
                break
            except (OSError, subprocess.TimeoutExpired):
                continue
        return False, ""
    return run.returncode == 0, out


def _ours(project, folder, path):
    """A note of the plugin's with nothing secret in it. The folder may hold the person's own files too."""
    marks = ["\n" + notes.MARK + "\n"]
    # An archived version carries the day it was replaced instead of the mark.
    if path.startswith(f"{folder}/archive/"):
        marks.append("\nreplaced: ")

    def marked(text):
        return any(mark in text[:200] for mark in marks)

    full = os.path.join(project.root, path)
    if not os.path.exists(full):
        return marked(_git(project, "show", "HEAD:" + path)[1])
    try:
        if os.path.getsize(full) > MAX_BYTES:
            return False
        with open(full, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return False
    if not marked(text) and path != f"{folder}/archive/CLAUDE-md.md":
        return False
    # A hand-edited note could hold a secret.
    return redact.is_clean(text, project.known, project.root)


def _after_slow(project, git_dir, slow):
    """Looks after a notes commit that was left running. On its own day, no second one is tried."""
    if time.time() - slow.get("at", 0) < RUNNING and os.path.exists(os.path.join(git_dir, "index.lock")):
        return None
    if slow.get("paths"):
        # HEAD where it was: the commit failed unwatched, and its files must not stay staged.
        if _git(project, "rev-parse", "HEAD")[1].strip() == slow.get("head"):
            _git(project, "reset", "-q", "--", *slow["paths"])
        project.write_state("slow-commit", dict(slow, paths=[]))
    return False


def commit(project, like=""):
    """Commits what changed under the notes folder, and nothing else. `like` is the work commit's message.

    True when committed, False when not, None when git is still at it.
    """
    folder = project.show(project.knowledge)
    if os.path.isabs(folder) or folder in (".", "") or not os.path.isdir(project.knowledge):
        return False
    if not _git(project, "symbolic-ref", "-q", "HEAD")[0]:
        return False
    git_dir = _git(project, "rev-parse", "--absolute-git-dir")[1].strip()
    if not git_dir or any(os.path.exists(os.path.join(git_dir, name)) for name in BUSY):
        return False
    slow = project.read_state("slow-commit")
    today = slow.get("day") == store.today()
    # What a slow one left staged is seen to on any later day too.
    if today or slow.get("paths"):
        answer = _after_slow(project, git_dir, slow)
        if today or answer is None:
            return answer
    ok, out = _git(project, "status", "--porcelain", "-z", "--no-renames", "-uall", "--", folder)
    paths = [entry[3:] for entry in out.split("\0") if len(entry) > 3] if ok else []
    paths = [p for p in paths if _ours(project, folder, p)]
    if not paths:
        return False
    staged = set(_git(project, "diff", "--cached", "--name-only", "-z")[1].split("\0"))
    if not _git(project, "add", "-A", "--", *paths)[0]:
        return False
    # A project whose commits start with a ticket id gets the same one here.
    ticket = TICKET.match(like or "")
    message = (f"{ticket.group(1)} " if ticket else "") + f"chore(notes): update project notes {store.now()[:16]}"
    head = _git(project, "rev-parse", "HEAD")[1].strip()
    mine = [p for p in paths if p not in staged]
    worked = _git(project, "commit", "-q", "-m", message, "--", *paths, timeout=20, leave=True)[0]
    if worked is None:
        project.write_state("slow-commit", {"day": store.today(), "at": time.time(), "head": head, "paths": mine})
        project.log("the notes commit is still running")
        return None
    if not worked:
        # Left staged, they would slip into the person's next commit. What they staged themselves stays.
        if mine:
            _git(project, "reset", "-q", "--", *mine)
        project.log("the notes were not committed")
        return False
    return True
