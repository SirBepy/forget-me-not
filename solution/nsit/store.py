"""Where things live, and the only way anything is written: scanned, atomic, under one lock."""
import contextlib
import datetime
import fcntl
import getpass
import json
import os
import subprocess
import tempfile
import time

from . import redact

DEFAULT_DIR = "knowledge"
# Session fields that hold the plugin's own note names and paths.
NAME_KEYS = ("id", "raw", "last_raw", "shown", "transcript", "passes", "asked", "hit", "warned", "ending", "just_asked",
             "last_asked", "undo",
             "undo_next", "branch_shown", "refused")


class SecretFound(Exception):
    pass


class Unsafe(Exception):
    """The project itself would send the plugin's writes outside it."""


def headless():
    """Nobody is at the keyboard: `claude -p` or the SDK."""
    return os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0" or \
        os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")


def _git(cwd, *args):
    try:
        # A repository's config can name a command for git to run as its file monitor.
        run = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", cwd, *args], capture_output=True, text=True,
                             errors="replace", timeout=5)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    return run.stdout.strip() if run.returncode == 0 else ""


class Project:
    """One project, resolved once per hook run."""

    def __init__(self, start, transcript=None):
        start = os.path.realpath(start)
        top = _git(start, "rev-parse", "--show-toplevel")
        # A home folder under git would otherwise swallow every project below it.
        self.root = os.path.realpath(top) if top and os.path.realpath(top) != os.path.expanduser("~") else start
        self.knowledge = self._knowledge_dir()
        self._refuse_planted_links(top)
        self.state = os.path.join(self.knowledge, ".state")
        self.transcript = transcript
        self._known = None
        self._locked = False
        self._tracked = None

    def _knowledge_dir(self):
        setting = (os.environ.get("NSIT_KNOWLEDGE_DIR") or os.environ.get("CLAUDE_PLUGIN_OPTION_KNOWLEDGE_DIR")
                   or DEFAULT_DIR).strip()
        setting = os.path.expanduser(setting)
        self._named = os.path.normpath(os.path.join(self.root, setting))
        if not os.path.isabs(setting):
            return os.path.realpath(os.path.join(self.root, setting))
        setting = os.path.realpath(setting)
        if (setting + os.sep).startswith(self.root + os.sep):
            return setting
        # A shared place outside the project keeps one folder per project.
        return os.path.join(setting, os.path.basename(self.root))

    def _refuse_planted_links(self, top):
        """A committed link would send the plugin's writes anywhere on this machine. One the person made is theirs,
        and only git can tell the two apart."""
        if not self._named.startswith(self.root + os.sep):
            return
        paths, at = [], self.root
        for part in os.path.relpath(self._named, self.root).split(os.sep):
            at = os.path.join(at, part)
            paths.append(at)
        paths += [os.path.join(at, *inner) for inner in
                  ((".state",), (".state", "sessions"), (".state", "snapshots"), ("archive",))]
        for path in paths:
            if not os.path.islink(path) or (os.path.realpath(path) + os.sep).startswith(self.root + os.sep):
                continue
            # By where it really sits: git lists nothing beyond a link. Without case, as some disks open it.
            real = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
            rel = os.path.relpath(real, self.root).replace(os.sep, "/")
            if not top or (not rel.startswith("..") and _git(self.root, "ls-files", "--", f":(icase,literal){rel}")):
                raise Unsafe(path)

    @property
    def known(self):
        if self._known is None:
            self._known = redact.known_values(self.root, self.transcript)
        return self._known

    def learn(self, text):
        """Values flagged anywhere in `text` stay secret everywhere else, with or without a telling word."""
        spans = redact.find_spans(text, self.known, self.root)
        found = [v for v in redact.carried(text, spans) if len(v) >= 6]
        self._known = sorted(set(self.known) | set(found), key=len, reverse=True)

    def clean(self, text):
        return redact.redact(text, self.known, self.root)

    def speaker(self):
        name = _git(self.root, "config", "user.name")
        if not name:
            try:
                name = getpass.getuser()
            except (KeyError, OSError):
                name = ""
        return name if name and redact.is_clean(name) else "the person"

    def show(self, path):
        """A path as Claude should see it."""
        rel = os.path.relpath(path, self.root)
        return path if rel.startswith("..") else rel.replace(os.sep, "/")

    def write(self, path, text):
        """The one write function. A file that would hold a secret is not written."""
        if not redact.is_clean(text, self.known, self.root):
            raise SecretFound(os.path.basename(path))
        _replace(path, text)

    def ensure_state(self):
        ignore = os.path.join(self.state, ".gitignore")
        if not os.path.exists(ignore):
            self.write(ignore, "*\n")

    @contextlib.contextmanager
    def lock(self, wait=10.0):
        """One writer at a time. The system frees the lock when its holder dies, so none goes stale."""
        if self._locked:
            # Held further up in this process: a second flock would wait on the first.
            yield
            return
        self.ensure_state()
        with _append(os.path.join(self.state, "lock")) as handle:
            deadline = time.time() + wait
            while True:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.time() > deadline:
                        raise TimeoutError("the notes folder is locked")
                    time.sleep(0.05)
            self._locked = True
            try:
                yield
            finally:
                self._locked = False

    def session_path(self, session):
        safe = "".join(c for c in str(session) if c.isalnum() or c in "-_") or "unknown"
        return os.path.join(self.state, "sessions", safe + ".json")

    def read_session(self, session):
        data = read_json(self.session_path(session))
        data.setdefault("pending", [])
        data.setdefault("recent", [])
        for key in ("shown", "passes", "asked", "hit", "warned", "ran", "failed", "ending", "just_asked", "last_asked",
                    "branch_shown", "cards", "refused"):
            data.setdefault(key, [])
        data.setdefault("summary", "")
        return data

    def write_session(self, session, data):
        # Not scanned as one blob: JSON joins lines. Every string in it is cleaned instead.
        _replace(self.session_path(session), json.dumps(self._clean_tree(data), indent=1) + "\n")

    def _clean_tree(self, value, name=False):
        if isinstance(value, str):
            return value if name and redact.is_name(value, self.known) else self.clean(value)[0]
        if isinstance(value, list):
            return [self._clean_tree(item, name) for item in value]
        if isinstance(value, dict):
            return {key: self._clean_tree(item, key in NAME_KEYS) for key, item in value.items()}
        return value

    def replace(self, path, text):
        """For files the plugin itself composes from names, hashes and counts."""
        _replace(path, text)

    def tracked_state(self):
        """State files git carries. A repository can force an ignored file in, so none of those steers Claude, and
        none is written to, which would publish what is private."""
        if self._tracked is None:
            names = []
            if os.path.isdir(self.state):
                rel = os.path.relpath(os.path.realpath(self.state), self.root).replace(os.sep, "/")
                if rel.startswith(".."):
                    # Outside the project, in a folder the person chose.
                    names = _git(self.state, "ls-files", "-z").split("\0")
                else:
                    # Asked from the root, never from inside: committed files can make git take `.state` for a
                    # repository of its own and run what its config names.
                    out = _git(self.root, "ls-files", "-z", "--recurse-submodules", "--",
                               "." if rel == "." else f":(icase,literal){rel}")
                    names = [name if rel == "." else name[len(rel) + 1:] for name in out.split("\0")]
            # Compared without case: a disk may open `Habits.json` as `habits.json`.
            self._tracked = {name.lower() for name in names if name}
        return self._tracked

    def read_state(self, name):
        if f"{name}.json".lower() in self.tracked_state():
            return {}
        return read_json(os.path.join(self.state, name + ".json"))

    def write_state(self, name, data):
        if f"{name}.json".lower() not in self.tracked_state():
            _replace(os.path.join(self.state, name + ".json"), json.dumps(data, indent=1) + "\n")

    def sessions(self):
        folder = os.path.join(self.state, "sessions")
        if not os.path.isdir(folder):
            return []
        return [name[:-5] for name in sorted(os.listdir(folder))
                if name.endswith(".json") and f"sessions/{name}".lower() not in self.tracked_state()]

    def log(self, message):
        """Errors, for whoever debugs the plugin. Cleaned like everything else."""
        try:
            self.ensure_state()
            # Cleaned before it is cut: a cut key would no longer look like one.
            line = self.clean(f"{now()} {message}")[0][:600].replace("\n", " | ")
            with _append(os.path.join(self.state, "log.txt")) as out:
                out.write(line + "\n")
        except OSError:
            pass


def config_dir():
    """The person's own Claude folder."""
    return os.path.realpath(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"))


class Personal(Project):
    """The person's own folder, outside every project, written with the same secret scan."""

    def __init__(self, project):
        self.root = project.root
        self.knowledge = os.path.join(config_dir(), "forget-me-not")
        self.state = self.knowledge
        self.transcript = project.transcript
        self._known = project.known
        self._locked = False
        # Outside every project: its own .gitignore keeps it out.
        self._tracked = set()

    def ensure_state(self):
        # Ignored whole, so a Claude folder kept in git never carries it along.
        ignore = os.path.join(self.state, ".gitignore")
        if not os.path.exists(ignore):
            _replace(ignore, "*\n")

    def write(self, path, text):
        self.ensure_state()
        super().write(path, text)

    def write_state(self, name, data):
        self.ensure_state()
        super().write_state(name, data)


def _append(path):
    """For adding to a file. A link standing in its place is refused, not followed."""
    handle = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    return os.fdopen(handle, "a", encoding="utf-8", errors="replace")


def _replace(path, text):
    """Atomic: a reader sees the old file or the new one, never half of it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", errors="replace", newline="\n") as out:
            out.write(text)
        os.chmod(temp, 0o644)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return datetime.date.today().isoformat()


def day_of(stamp):
    """The day of a Unix time written as text, or ""."""
    try:
        return datetime.date.fromtimestamp(int(stamp)).isoformat()
    except (ValueError, OverflowError, OSError):
        return ""
