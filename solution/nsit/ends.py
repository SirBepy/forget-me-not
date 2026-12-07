"""A rule ends only when code proves its condition. When code cannot tell, the person is asked, once.

A branch counts as merged by what is in main: a normal, rebase or squash merge. A checkout, a pull or a fresh
empty branch never counts.
"""
import datetime
import os
import subprocess

from . import rules, store

ENDED, UNSURE = "ended", "unsure"


def _git(project, *args):
    """(worked, output)"""
    try:
        run = subprocess.run(["git", "-C", project.root, *args], capture_output=True, text=True, errors="replace",
                             timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False, ""
    return run.returncode == 0, run.stdout.strip()


def _mains(project):
    found = []
    ok, head = _git(project, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")
    for ref in ([head] if ok else []) + ["refs/heads/main", "refs/heads/master", "refs/remotes/origin/main",
                                         "refs/remotes/origin/master"]:
        if ref not in found and _git(project, "rev-parse", "-q", "--verify", ref)[0]:
            found.append(ref)
    return found


def _ancestor(project, older, newer):
    return _git(project, "merge-base", "--is-ancestor", older, newer)[0]


def _newest_mains(project):
    """Without those another has moved past: an unpushed merge leaves origin/main behind."""
    mains = _mains(project)
    return [m for m in mains
            if not any(o != m and _ancestor(project, m, o) and not _ancestor(project, o, m) for o in mains)]


def _tips(project, branch):
    """The newest commits of a branch, local and remote. One that another already contains is left out."""
    ok, out = _git(project, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/remotes")
    tips = set()
    for line in out.splitlines() if ok else []:
        ref, _, sha = line.partition(" ")
        short = ref.split("/", 2)[2]
        if short == branch or (ref.startswith("refs/remotes/") and short.partition("/")[2] == branch):
            tips.add(sha)
    return [t for t in tips if not any(o != t and _ancestor(project, t, o) for o in tips)]


def _work(project, base, tip):
    """The files changed between two commits, not counting the notes, which the plugin commits itself."""
    kept = project.show(project.knowledge) + "/"
    out = _git(project, "diff", "--name-only", "--no-renames", base, tip)[1]
    return [path for path in out.splitlines() if not path.startswith(kept)]


def _content_in(project, main, tip):
    """Are all of the branch's own changes in main, whatever commits brought them?"""
    ok, base = _git(project, "merge-base", main, tip)
    if not ok:
        return False
    changed = _work(project, base, tip)
    if not changed:
        return False
    # Merging the branch now would change nothing: its changes are there already.
    ok, merged = _git(project, "merge-tree", "--write-tree", main, tip)
    if ok and merged.splitlines()[:1] == [_git(project, "rev-parse", main + "^{tree}")[1]]:
        return True
    # Main moved on in the same files: every commit of the branch has a twin in main (a rebase).
    ok, cherry = _git(project, "cherry", main, tip)
    if ok and cherry and all(line.startswith("-") for line in cherry.splitlines()):
        return True
    return _git(project, "diff", "--quiet", "--no-renames", main, tip, "--", *changed)[0]


def _branch(project, rule):
    branch = rule["until_branch"]
    if not _git(project, "rev-parse", "--git-dir")[0]:
        return UNSURE, "there is no git here to check the merge with"
    mains = _mains(project)
    tips = _tips(project, branch)
    if not mains or not tips:
        return UNSURE, f"the branch {branch} cannot be found"
    seen = rules.record(project, rule["id"]).get("seen", [])
    ahead = [t for t in tips if not any(_ancestor(project, t, m) for m in mains)
             and _work(project, _git(project, "merge-base", mains[0], t)[1], t)]
    if set(ahead) - set(seen):
        rules.mark(project, rule["id"], seen=(seen + [t for t in ahead if t not in seen])[-10:])

    def merged(tip):
        for main in mains:
            if _ancestor(project, tip, main):
                # An ancestor of main is a merged branch only if it once had work of its own: a fresh branch has none.
                if any(_ancestor(project, old, tip) for old in seen):
                    return True
            elif _content_in(project, main, tip):
                return True
        return False

    if all(merged(t) for t in tips):
        return ENDED, f"the changes of the {branch} branch are in main"
    return None, ""


def check(project, rule):
    """(ENDED, why) when proven over, (UNSURE, why) when code cannot tell, (None, "") while it holds."""
    if rule.get("until_date"):
        try:
            last = datetime.date.fromisoformat(rule["until_date"][:10])
        except ValueError:
            return UNSURE, "its end date cannot be read"
        if datetime.date.today() > last:
            return ENDED, f"the date it lasted until, {last.isoformat()}, has passed"
        return None, ""
    if rule.get("until_branch"):
        return _branch(project, rule)
    if rule.get("until_gone"):
        path = rule["until_gone"].strip("/")
        if os.path.exists(os.path.join(project.root, path)):
            rules.mark(project, rule["id"], existed=True)
            return None, ""
        if not rules.record(project, rule["id"]).get("existed"):
            return UNSURE, f"{path} was never seen, so its going away cannot be proven"
        # A checkout of another branch is not a deletion.
        mains = _newest_mains(project)
        if not mains:
            return UNSURE, f"{path} is not here, and there is no main branch to compare with"
        if any(_git(project, "cat-file", "-e", f"{main}:{path}")[0] for main in mains):
            return None, ""
        return ENDED, f"{path} is gone"
    if rule.get("until_other"):
        return UNSURE, "code cannot check that condition"
    return None, ""


def sweep(project):
    """Ends what is proven over. Returns (rules just ended, [(rule, why)] that only the person can settle)."""
    over, unsure = [], []
    for rule in rules.active(project):
        state, why = check(project, rule)
        if state == ENDED:
            rules.end(project, rule, why)
            over.append((rule, why))
        elif state == UNSURE and not rules.record(project, rule["id"]).get("asked_end") \
                and rule.get("said_on", rule.get("when", "")) <= store.today():
            unsure.append((rule, why))
    return over, unsure
