"""What a tool call would write and run, read with plain code.

It cannot see inside a script. The check of changed files after a turn covers that.
"""
import fnmatch
import os
import re
import shlex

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


def segments(command, depth=0):
    """The simple commands of a shell line, each as (words, redirect targets)."""
    line = _code_lines(command)
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        tokens = re.sub(r"([;&|<>]+)", r" \1 ", line).split()
    out, words, targets, redirect = [], [], [], ""
    for token in tokens + [";"]:
        if token and set(token) <= set(";&|()"):
            if words or targets:
                out.append((words, targets))
            words, targets, redirect = [], [], ""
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


def broken(project, rule, tool, tool_input):
    """What in this call goes against what code can check of a rule, or ""."""
    for path in written(tool, tool_input):
        rel = relative(project, path)
        if any(covers(project, spec, rel) for spec in rule.get("keep_out", [])):
            return f"changing {rel}"
    for path in removed(tool, tool_input):
        rel = relative(project, path)
        inside = "" if rel == "." else rel + "/"
        if any(spec.strip().strip("`").startswith(inside) for spec in rule.get("keep_out", [])):
            return f"removing {rel}, which holds guarded files"
    for pattern in rule.get("no_commands", []):
        found = runs(tool, tool_input, pattern)
        if found:
            return f"running `{found[:160]}`"
    return ""
