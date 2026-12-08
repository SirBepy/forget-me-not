"""What a tool call would write and run, read with plain code.

It reads the project's own shell scripts a command runs, not what they call in turn or other languages. The check of
changed files after a turn covers those.
"""
import fnmatch
import glob
import os
import re
import shlex
import subprocess

WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SHELLS = ("Bash", "PowerShell")
# What can stand before the program of a command.
WRAPPERS = ("sudo", "env", "time", "nohup", "command", "exec", "nice", "timeout", "xargs", "do", "then", "else",
            "elif", "if", "while", "until", "{", "!")
# These change every file they are given.
CHANGES = ("rm", "mv", "touch", "truncate", "tee", "unlink", "rmdir", "shred", "mkdir", "chmod", "chown",
           "set-content", "add-content", "out-file", "remove-item", "move-item", "new-item")
# These change only the last one.
CHANGES_LAST = ("cp", "ln", "rsync", "install", "copy-item")
GIT_CHANGES = ("rm", "mv", "checkout", "restore", "apply", "reset", "clean")
# Programs that look at or move files but never run what a banned command would.
NOT_RUNNING = ("cat", "ls", "grep", "rg", "head", "tail", "less", "more", "find", "wc", "echo", "printf", "which",
               "type", "man", "file", "stat", "diff", "awk", "sed", "test", "[", "cd", "vim", "nano", "code",
               "get-content", "select-string", *CHANGES, *CHANGES_LAST)
SHELL_PROGRAMS = ("sh", "bash", "zsh")
# Their code is not shell, so it is only searched for words that write.
INLINE = ("python", "python3", "node", "ruby", "perl", "pwsh", "powershell")
INLINE_WRITES = re.compile(r"open\([^)]*['\"][wa]|write_text|write_bytes|writefile|appendfile|os\.remove|os\.rename"
                           r"|os\.replace|unlink|rmtree|rmsync|renamesync|truncate|set-content|out-file|remove-item", re.I)
# For these the script or task named is as much the command as the program itself.
RUNNERS = (*SHELL_PROGRAMS, *INLINE, "make", "just", "task", "npm", "pnpm", "yarn", "bun", "npx", "uv", "poetry",
           "cargo")
# A command that only looks is not the banned thing being done.
LOOKING = frozenset("list ls view show status help --help --dry-run info describe get logs".split())
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_]\w*)\1")
MCP_WRITES = re.compile(r"write|edit|create|delete|update|move|replace|insert|remove|patch|save|append", re.I)
PATHISH = re.compile(r"(?:[\w.-]+/)+[\w.-]*|[\w-]+\.[A-Za-z]{1,6}\b")
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
# The name of a shell function and the label of a case branch: they look like commands and run nothing.
SH_NAMES = re.compile(r"(?m)(^[ \t]*|\bin[ \t]+|;;[ \t]*)(?:function[ \t]+)?\(?[\w*?|.\"'-]+[ \t]*(?:\(\)|\))")
# What a line of a script can start with before the program.
SH_KEYWORDS = ("{", "then", "do", "else", "elif", "if", "while", "until", "!", "time")
# Too broad to ban on their own: a rule saying only "git" would stop everything.
TOO_BROAD = frozenset("git npm pnpm yarn sh bash node python python3 make run test add install".split())


def _code_lines(command):
    """The command without comments and without heredoc bodies that no shell will run."""
    out, quote, ends, run_body = [], "", [], False
    for line in command.replace("\\\n", " ").split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            elif run_body:
                out.append(line)
            continue
        index, kept = 0, len(line)
        while index < len(line):
            char = line[index]
            if char == "\\" and quote != "'":
                index += 2
                continue
            if quote:
                quote = "" if char == quote else quote
            elif char in "'\"":
                quote = char
            elif char == "#" and (index == 0 or line[index - 1] in " \t;&|()"):
                kept = index
                break
            index += 1
        line = line[:kept]
        out.append(line)
        found = HEREDOC.findall(line)
        if found:
            ends = [name for _, name in found]
            run_body = bool(re.search(r"(?:^|[;&|]\s*)(?:\S*/)?(?:ba|z)?sh\b", line))
    return " ; ".join(out)


def chain(command):
    """The simple commands of a shell line, each as (words, redirect targets, joiner before, joiner after)."""
    line = _code_lines(command)
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        tokens = re.sub(r"([;&|<>]+)", r" \1 ", line).split()
    out, words, targets, redirect, joiner = [], [], [], "", ""
    for token in tokens + [";"]:
        if token and set(token) <= set(";&|()"):
            if words or targets:
                out.append((words, targets, joiner, token))
            words, targets, redirect, joiner = [], [], "", token
        elif token and set(token) <= set("<>&"):
            redirect = token
            # The 2 of `2>file` names a stream, not a file.
            if words and words[-1] in ("0", "1", "2"):
                words.pop()
        elif redirect:
            if ">" in redirect and not (redirect.endswith("&") and token.isdigit()):
                targets.append(token)
            redirect = ""
        else:
            words.append(token)
    return out


def segments(command, depth=0):
    """The simple commands of a shell line, each as (words, redirect targets)."""
    out = [(words, targets) for words, targets, _, _ in chain(command)]
    if depth < 2:
        # What `bash -c "..."` runs is a command like any other.
        for words, _ in list(out):
            name, args = _program(words)
            flag = next((i for i, a in enumerate(args) if re.fullmatch(r"-[a-z]*c", a)), None)
            if name in SHELL_PROGRAMS and flag is not None and flag + 1 < len(args):
                out += segments(args[flag + 1], depth + 1)
    return out


def _program(words):
    """(name, arguments) once leading variables and wrappers are skipped."""
    index = 0
    while index < len(words) and (ASSIGN.match(words[index]) or words[index] in WRAPPERS
                                  or words[index].startswith("-") or words[index].isdigit()):
        index += 1
    if index >= len(words):
        return "", []
    return os.path.basename(words[index]).lower(), words[index + 1:]


def _plain(args):
    return [a for a in args if not a.startswith("-")]


def written(tool, tool_input):
    """The paths a call would change, as far as plain code can see."""
    if not isinstance(tool_input, dict):
        return []
    if tool in WRITE_TOOLS or (tool.startswith("mcp__") and MCP_WRITES.search(tool.split("__")[-1])):
        keys = ("file_path", "notebook_path", "path", "destination", "target", "filename")
        return [str(tool_input[k]) for k in keys if tool_input.get(k)]
    if tool not in SHELLS:
        return []
    command = str(tool_input.get("command") or "")
    out = []
    for words, targets in segments(command):
        out += targets
        name, args = _program(words)
        if name in CHANGES:
            out += _plain(args)
        elif name in CHANGES_LAST:
            out += _plain(args)[-1:]
        elif name in ("sed", "perl") and any(a.startswith(("-i", "-pi", "--in-place")) for a in args):
            out += _plain(args)
        elif name == "git" and _plain(args)[:1] and _plain(args)[0] in GIT_CHANGES:
            out += _plain(args)[1:]
        elif name == "dd":
            out += [a[3:] for a in args if a.startswith("of=")]
        elif name in INLINE and (any(a in ("-c", "-e", "-Command") for a in args) or "<<" in command) \
                and INLINE_WRITES.search(command):
            out += PATHISH.findall(command)
    return [p for p in out if p and p != "/dev/null"]


def relative(project, path):
    return project.show(os.path.normpath(os.path.join(project.root, os.path.expanduser(path))))


def covers(project, spec, path):
    """Is `path` (relative to the project) the thing a rule names, or inside it?"""
    spec = spec.strip().strip("`").replace("\\", "/")
    spec = spec[2:] if spec.startswith("./") else spec
    spec = spec.rstrip("/").removesuffix("/**").removesuffix("/*")
    if not spec or spec in (".", "*"):
        return False
    path = path.replace("\\", "/")
    if path == spec or path.startswith(spec + "/") or fnmatch.fnmatch(path, spec):
        return True
    # "the checkout folder", said without its place.
    return "/" not in spec and not os.path.exists(os.path.join(project.root, spec)) \
        and spec in path.split("/") and not path.startswith("/")


def _word_in(word, tokens, names=()):
    """Is a word of a banned pattern one of the tokens, or part of one of the program or script names?"""
    if any(token.lower() == word for token in tokens):
        return True
    for name in names:
        base = os.path.basename(name.lower())
        parts = re.split(r"[-_.:]", base)
        # test_deploy.py or lint:deploy checks the thing, it does not do it.
        if base == word or (word in parts and parts[0] not in ("test", "tests", "lint", "check")):
            return True
    return False


def runs(tool, tool_input, pattern):
    """The command of this call that matches a banned pattern, or ""."""
    wanted = pattern.lower().split()
    if not wanted or (len(wanted) == 1 and wanted[0] in TOO_BROAD):
        return ""
    if tool.startswith("mcp__"):
        parts = re.split(r"__|[-_]", tool)
        return tool if not LOOKING & set(parts) and all(_word_in(w, parts) for w in wanted) else ""
    if tool not in SHELLS or not isinstance(tool_input, dict):
        return ""
    for words, _ in segments(str(tool_input.get("command") or "")):
        name, args = _program(words)
        if name in NOT_RUNNING or not name:
            continue
        if name == "git" and wanted[0] != "git":
            continue
        if LOOKING & set(args):
            continue
        tokens = words + (["--force"] if name == "git" and "-f" in args else [])
        names = [name]
        if name in RUNNERS:
            names += [a for a in _plain(args) if a not in ("run", "exec")][:1]
        if all(_word_in(w, tokens, names) for w in wanted):
            return " ".join(words)
    return ""


def removed(tool, tool_input):
    """The paths a shell call deletes or moves away. Everything inside them goes too."""
    if tool not in SHELLS or not isinstance(tool_input, dict):
        return []
    out = []
    for words, _ in segments(str(tool_input.get("command") or "")):
        name, args = _program(words)
        if name in ("rm", "rmdir", "remove-item"):
            out += _plain(args)
        elif name in ("mv", "move-item"):
            out += _plain(args)[:-1]
    return out


def committed(project, rel):
    """Is this file already part of the project's history? Without git, whatever is there counts."""
    # `app/[id]/page.tsx` is a real file name, not a pattern.
    if glob.has_magic(rel) and not os.path.exists(os.path.join(project.root, rel)):
        # `rm db/*.sql` reaches whatever the pattern matches.
        return any(committed(project, project.show(found))
                   for found in glob.glob(os.path.join(glob.escape(project.root), rel))[:200])
    try:
        run = subprocess.run(["git", "-C", project.root, "rev-parse", "--verify", "-q", "HEAD"], capture_output=True,
                             timeout=5)
        if run.returncode == 0:
            return subprocess.run(["git", "-C", project.root, "cat-file", "-e", f"HEAD:{rel}"], capture_output=True,
                                  timeout=5).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return os.path.exists(os.path.join(project.root, rel))


def _guarded(project, rule, rel):
    if not any(covers(project, spec, rel) for spec in rule.get("keep_out", [])):
        return False
    return not rule.get("only_existing") or committed(project, rel)


def _restores(words):
    """The paths a `git checkout -- x` or `git restore x` puts back to what is committed."""
    name, args = _program(words)
    if name != "git" or not args:
        return []
    verb, rest = args[0], args[1:]
    if verb == "checkout" and "--" in rest:
        at = rest.index("--")
        return rest[at + 1:] if rest[:at] in ([], ["HEAD"]) else []
    if verb == "restore" and not any(a.startswith(("--source", "-s")) and a not in ("--source=HEAD", "--staged", "-S")
                                     for a in rest):
        return [a for a in _plain(rest) if a != "HEAD"]
    return []


def _script_runs(rule, text):
    """A banned command the text of a script runs, or "".

    Stricter than for a typed command: a script also names things it does not run, so the banned word must be the
    program or what a runner is told to run.
    """
    for words, _ in segments(SH_NAMES.sub(r"\1", text)):
        while words and words[0] in SH_KEYWORDS:
            words = words[1:]
        name, args = _program(words)
        names = [name] + ([a for a in _plain(args) if a not in ("run", "exec")][:1] if name in RUNNERS else [])
        line = {"command": shlex.join(words)}
        if any(runs("Bash", line, allowed) for allowed in rule.get("allow_commands", [])):
            continue
        for pattern in rule.get("no_commands", []):
            if runs("Bash", line, pattern) and _word_in(pattern.lower().split()[0], [name], names):
                return " ".join(words)
    return ""


def _scripts(project, command, doing=False):
    """The text of every project script a command runs. `doing` leaves out a call that only asks to look."""
    out = []
    for words, _ in segments(command):
        name, args = _program(words)
        if not name or (doing and LOOKING & set(args)):
            continue
        if name in SHELL_PROGRAMS:
            named = _plain(args)[:1] if not any(re.fullmatch(r"-[a-z]*[cn]", a) for a in args) else []
        else:
            # The script is run when it is the program itself or sourced, not when it is read or staged.
            program = words[len(words) - len(args) - 1]
            if name in ("source", "."):
                program = args[0] if args else ""
            named = [program] if program.endswith(".sh") and "/" in program else []
        for path in named:
            full = os.path.join(project.root, path)
            if os.path.isfile(full) and project.show(os.path.realpath(full)) != os.path.realpath(full) \
                    and os.path.getsize(full) <= 20_000:
                with open(full, encoding="utf-8", errors="replace") as handle:
                    out.append(handle.read())
    return out


SWEEPS = re.compile(r"(?:\bxargs\b[^\n|;]*?|-exec\s+)(?:sed\s+(?:-\S+\s+)*-i|perl\s+-\S*i|rm\b)")


def _swept(command):
    """(folders, literal text or "") of a find-and-replace that picks its files as it runs."""
    out = []
    for line in command.replace("\\\n", " ").split("\n"):
        if not SWEEPS.search(line) or re.search(r"--exclude|\bgrep\s+(?:-\S+\s+)*-\S*v|-prune|-not\b| ! ", line):
            continue
        for words, _ in segments(line):
            name, args = _program(words)
            if name in ("grep", "rg"):
                plain = _plain(args)
                text = plain[0] if plain else ""
                out.append((plain[1:] or ["."], "" if re.search(r"[][\\^$.*+?(){}|]", text) else text, []))
            elif name == "find":
                roots = []
                for arg in args:
                    if arg.startswith("-"):
                        break
                    roots.append(arg)
                only = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-name", "-iname")]
                out.append((roots or ["."], "", only))
    return out


def _holds(project, rule, folder, text, only=()):
    """Does a folder about to be swept hold a guarded file the sweep would change?"""
    top = os.path.join(project.root, relative(project, folder))
    for index, (here, dirs, names) in enumerate(os.walk(top)):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for name in names:
            rel = project.show(os.path.join(here, name))
            if only and not any(fnmatch.fnmatch(name.lower(), p.lower()) for p in only):
                continue
            if not _guarded(project, rule, rel):
                continue
            if not text:
                return rel
            try:
                with open(os.path.join(here, name), encoding="utf-8", errors="replace") as handle:
                    if text in handle.read(500_000):
                        return rel
            except OSError:
                continue
        if index > 500:
            break
    return ""


def _changes(project, rule, tool, tool_input, undo):
    restored = set()
    # Only a command that does nothing but restore: a later part may change the same file again.
    if tool in SHELLS and isinstance(tool_input, dict) and len(segments(str(tool_input.get("command") or ""))) == 1:
        for words, _ in segments(str(tool_input.get("command") or "")):
            restored |= {p for p in _restores(words) if rule.get("only_existing") or relative(project, p) in undo}
    for path in written(tool, tool_input):
        rel = relative(project, path)
        if path not in restored and _guarded(project, rule, rel):
            return f"changing {rel}"
    for path in removed(tool, tool_input):
        rel = relative(project, path)
        inside = "" if rel == "." else rel + "/"
        for spec in rule.get("keep_out", []):
            spec = spec.strip().strip("`")
            if spec.startswith(inside) and (not rule.get("only_existing") or committed(project, spec.rstrip("/"))):
                return f"removing {rel}, which holds guarded files"
    return ""


def broken(project, rule, tool, tool_input, undo=()):
    """What in this call goes against what code can check of a rule, or ""."""
    found = _changes(project, rule, tool, tool_input, undo)
    if found:
        return found
    if tool in SHELLS and isinstance(tool_input, dict) and (rule.get("keep_out") or rule.get("no_commands")):
        command = str(tool_input.get("command") or "")
        # The proper way the rule names may do what is banned elsewhere.
        if not any(runs(tool, tool_input, allowed) for allowed in rule.get("allow_commands", [])):
            scripts = _scripts(project, command)
            for text in scripts:
                found = _changes(project, rule, tool, {"command": text}, undo)
                if found:
                    return f"running a script that is {found}"
            for text in _scripts(project, command, doing=True):
                found = _script_runs(rule, text)
                if found:
                    return f"running a script that runs `{found[:160]}`"
            for text in [command] + scripts if rule.get("keep_out") else []:
                for folders, literal, only in _swept(text):
                    for folder in folders:
                        hit = _holds(project, rule, folder, literal, only)
                        if hit:
                            return f"a find-and-replace that is changing {hit}"
    for pattern in rule.get("no_commands", []):
        found = runs(tool, tool_input, pattern)
        if found:
            return f"running `{found[:160]}`"
    return ""
