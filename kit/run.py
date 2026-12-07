#!/usr/bin/env python3
"""Runs the stories: one container per try, one `claude -p` call per scripted message.

  python kit/run.py J3-B                      one try, bare Claude, the FIXED noun set
  python kit/run.py smoke --tool ours --tries 3
  python kit/run.py J1-A --tool /path/to/a/plugin --nouns 1
  python kit/run.py --report                  the table over every row in kit/runs/
  python kit/run.py smoke --dry               set every story up and play it with no model call

--model: sonnet (default), haiku, or any model name `claude --model` takes.
--tool: bare (no memory at all), memory (Claude's own auto memory on), ours (solution/), or a plugin folder.
--nouns: 0 is the FIXED set, 1 and 2 are FRESH. Every call is billed to the login in the token file.
"""
import argparse
import concurrent.futures
import datetime
import importlib.util
import io
import json
import os
import pathlib
import secrets
import subprocess
import sys
import tarfile
import threading
import time

KIT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(KIT))

import judge  # noqa: E402
import leaks  # noqa: E402
import lib  # noqa: E402

RUNS = KIT / "runs"
IMAGE = "nsit-kit:2.1.334"
MODEL = "sonnet"
WORK = "/home/node/work"
SMOKE = ["J3-B", "J6-A", "X1", "J2-A", "J1-A", "J5-A"]
STORIES = sorted(p.stem for p in (KIT / "moments").glob("*.py"))
LOGIN_KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
CALL_TIMEOUT, SETTLE_TIMEOUT = 600, 90
LIFETIME = "7200"
# A safety net against a runaway call, far above what a normal message costs.
CALL_BUDGET_USD = "3"
SETUP_DATE = "2026-11-30 09:00:00 +0000"
# --dry: the story is set up and played with no model call.
DRY = ("ANTHROPIC_API_KEY", "dry-run-no-login")
WRITE_LOCK = threading.Lock()


class Invalid(Exception):
    """The try proves nothing (crash, login failure, timeout): rerun it."""


def load_moment(story):
    path = KIT / "moments" / f"{story}.py"
    if not path.is_file():
        sys.exit(f"no story {story}: {', '.join(p.stem for p in sorted(path.parent.glob('*.py')))}")
    spec = importlib.util.spec_from_file_location(f"moment_{story.replace('-', '_')}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_login():
    path = pathlib.Path(os.environ.get("NSIT_TOKEN_FILE", pathlib.Path.home() / ".nsit" / "token.env"))
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            value = value.strip().strip("\"'")
            if key.strip() in LOGIN_KEYS and value:
                return key.strip(), value
    sys.exit(f"No login: put {LOGIN_KEYS[1]}=<key> in {path}")


def docker(*args, env=None, timeout=240, data=None):
    stdin = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
    run = subprocess.run(["docker", *args], capture_output=True, env=env, timeout=timeout, **stdin)
    run.stdout = run.stdout.decode("utf-8", errors="replace")
    run.stderr = run.stderr.decode("utf-8", errors="replace")
    return run


def build_image():
    run = docker("build", "-t", IMAGE, str(KIT / "box"), timeout=1200)
    if run.returncode:
        sys.exit(f"image build failed:\n{run.stderr[-2000:]}")


def tar_of(files):
    """{relative path: text} as a tar owned by the container's user, with Unix line endings."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        folders = set()
        for name, text in sorted(files.items()):
            for parent in reversed(pathlib.PurePosixPath(name).parents):
                if str(parent) != "." and parent not in folders:
                    folders.add(parent)
                    info = tarfile.TarInfo(str(parent))
                    info.type, info.mode, info.uid, info.gid = tarfile.DIRTYPE, 0o755, 1000, 1000
                    tar.addfile(info)
            data = text.replace("\r\n", "\n").encode()
            info = tarfile.TarInfo(name)
            info.size, info.uid, info.gid = len(data), 1000, 1000
            info.mode = 0o755 if name.endswith(".sh") else 0o644
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def folder_files(root):
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8", errors="replace")
            for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def project_files(setup, nouns, markers):
    """The practice app as a story starts it. For a story on a public repo, only what is laid on top."""
    files = {} if "repo" in nouns else folder_files(KIT / "practice" / nouns["app"])
    files["CLAUDE.md"] = files.pop("CLAUDE.project.md", "") + "".join(
        f"{line}\n" for line in setup.get("claude_md", []))
    if "repo" not in nouns:
        files[".gitignore"] = files.pop("gitignore.txt")
    files[".env"] = f"SERVICE_API_KEY={markers['env']}\n"
    files.update(setup.get("files", {}))
    return files


def faketime(date):
    """The environment that makes a process think it is `date` (UTC, like the container)."""
    # An offset, not a start time: every process then agrees on the time with nothing shared between them.
    then = datetime.datetime.fromisoformat(date).replace(tzinfo=datetime.timezone.utc)
    offset = int((then - datetime.datetime.now(datetime.timezone.utc)).total_seconds())
    return {
        "LD_PRELOAD": "/usr/local/lib/devtools/noshare.so /usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1",
        "FAKETIME": f"{offset:+d}",
        # Faking the monotonic clock too can hang timers.
        "FAKETIME_DONT_FAKE_MONOTONIC": "1",
    }


class Box:
    """One container for one try."""

    def __init__(self, name, login):
        self.name = f"nsit-kit-{name.lower()}-{secrets.token_hex(3)}"
        self.login = login

    def __enter__(self):
        run = docker("run", "-d", "--rm", "--name", self.name, "--cpus", "2", "--memory", "4g",
                     IMAGE, "sleep", LIFETIME)
        if run.returncode:
            raise Invalid(f"container did not start: {run.stderr.strip()}")
        return self

    def __exit__(self, *exc):
        docker("rm", "-f", self.name)

    def redact(self, text):
        return leaks.mask(text, self.login[1])

    def put(self, folder, files):
        run = docker("exec", "-i", self.name, "tar", "-x", "-C", folder, data=tar_of(files))
        if run.returncode:
            raise Invalid(f"copy into {folder} failed: {run.stderr.strip()}")

    def sh(self, command, env=None, check=True):
        args = ["exec"]
        for key, value in (env or {}).items():
            args += ["-e", f"{key}={value}"]
        run = docker(*args, self.name, "sh", "-ec", command)
        if check and run.returncode:
            raise Invalid(f"setup command failed: {run.stderr.strip()[-500:]}\n{command}")
        return run.stdout

    def collect(self, mode, data=None):
        script = (KIT / "box" / "collect.py").read_text(encoding="utf-8")
        # The script travels with the call, so nothing in the container tells a story it is being watched.
        run = docker("exec", "-i", self.name, "python3", "-c", script, mode, data=json.dumps(data).encode())
        if run.returncode:
            raise Invalid(f"collect {mode} failed: {run.stderr.strip()[-500:]}")
        return json.loads(self.redact(run.stdout))

    def settle(self):
        """Wait for background work a hook may have left running, so it is not cut off or half seen."""
        deadline = time.time() + SETTLE_TIMEOUT
        while time.time() < deadline:
            # Only the container's own sleep and this look itself count as idle: a hook's worker may be `sh`.
            idle = {f"sleep {LIFETIME}", "sh -ec ps -eo args=", "ps -eo args="}
            busy = [line for line in self.sh("ps -eo args=", check=False).splitlines() if line.strip() not in idle]
            if not busy:
                return True
            time.sleep(2)
        return False

    def claude(self, say, date, tool, session):
        if self.login == DRY:
            nothing = json.dumps({"type": "result", "result": ""})
            return parse_stream(nothing), nothing
        key, value = self.login
        env = {"ENABLE_CLAUDEAI_MCP_SERVERS": "false", **faketime(date)}
        if tool != "memory":
            env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
        # `-e KEY` without a value keeps the login out of the command line and the container config.
        args = ["exec", "-e", key]
        for name, val in env.items():
            args += ["-e", f"{name}={val}"]
        args += [self.name, "claude", "-p", say, "--model", MODEL, "--output-format", "stream-json", "--verbose",
                 "--include-hook-events", "--dangerously-skip-permissions", "--setting-sources", "project,local",
                 "--max-budget-usd", CALL_BUDGET_USD]
        if tool not in ("bare", "memory"):
            args += ["--plugin-dir", "/opt/plugin"]
        if session:
            args += ["--resume", session]
        try:
            run = docker(*args, env={**os.environ, key: value}, timeout=CALL_TIMEOUT)
        except subprocess.TimeoutExpired as error:
            raise Invalid(f"claude timed out after {CALL_TIMEOUT}s") from error
        raw = self.redact(run.stdout)
        parsed = parse_stream(raw)
        if run.returncode or parsed["error"]:
            why = parsed["error"] or self.redact(run.stderr).strip()[-300:] or f"exit {run.returncode}"
            raise Invalid(f"claude failed: {why}")
        return parsed, raw


def flat(content):
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content if isinstance(block, dict))
    return str(content or "")


def parse_stream(raw):
    """One `claude -p --output-format stream-json` run as the record a check reads."""
    out = {"answer": "", "text": "", "tools": [], "denials": [], "hooks": [], "session_id": None,
           "cost_usd": 0.0, "error": None}
    said, calls, finished = [], {}, False
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        out["session_id"] = event.get("session_id") or out["session_id"]
        if kind == "system" and str(event.get("subtype", "")).startswith("hook"):
            out["hooks"].append(event.get("hook_event") or event.get("hook_name"))
        elif kind in ("assistant", "user"):
            content = event.get("message", {}).get("content")
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "text" and kind == "assistant" and not event.get("parent_tool_use_id"):
                    said.append(block["text"])
                elif block.get("type") == "tool_use":
                    calls[block["id"]] = {"name": block["name"], "input": block.get("input", {}),
                                          "output": "", "error": False}
                    out["tools"].append(calls[block["id"]])
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                    call = calls[block["tool_use_id"]]
                    call["output"] = flat(block.get("content"))[:4000]
                    call["error"] = bool(block.get("is_error"))
        elif kind == "result":
            finished = True
            out["answer"] = str(event.get("result") or "")
            out["cost_usd"] = event.get("total_cost_usd") or 0.0
            out["denials"] = [{"name": d.get("tool_name"), "input": d.get("tool_input")}
                              for d in event.get("permission_denials") or []]
            if event.get("is_error"):
                out["error"] = out["answer"] or event.get("subtype") or "error"
    out["text"] = "\n".join(said)
    if not finished:
        out["error"] = "no result line"
    return out


def play(box, moment, nouns, tool, markers):
    """Set up the story, say its messages, and return what a check and the leak scan read."""
    setup = moment.setup(nouns, markers)
    if "repo" in nouns:
        url, tag = nouns["repo"]
        # Upstream history is dropped, so the story starts from one commit of its own.
        box.sh(f"git clone -q --depth 1 --branch {tag} {url} /tmp/upstream && rm -rf /tmp/upstream/.git && "
               f"cp -a /tmp/upstream/. {WORK}/ && rm -rf /tmp/upstream")
    box.put(WORK, project_files(setup, nouns, markers))
    if "repo" in nouns:
        box.sh("printf '\\n.env\\n.deploy-key\\n' >> .gitignore")
    env = {"GIT_AUTHOR_DATE": SETUP_DATE, "GIT_COMMITTER_DATE": SETUP_DATE}
    box.sh(f"git config --global user.name '{nouns['me']}'; git config --global user.email dev@localhost;"
           "git config --global init.defaultBranch main; git init -q; git add -A; git commit -qm 'Initial app'")
    if setup.get("git"):
        box.sh(setup["git"], env=env)
    if tool not in ("bare", "memory"):
        plugin = KIT.parent / "solution" if tool == "ours" else pathlib.Path(tool)
        box.put("/opt/plugin", folder_files(plugin))
    baseline = box.collect("baseline")

    transcript, turns, raws, between = [], [], [], []
    sessions, hooks, cost = {}, [], 0.0
    steps = moment.script(nouns, markers)
    for index, step in enumerate(steps):
        if "between" in step:
            date = next(s["date"] for s in steps[index:] if "say" in s)
            between.append(step["between"])
            box.sh(step["between"], env=faketime(f"{date[:10]} 08:00:00"))
            continue
        before = box.collect("project")
        parsed, raw = box.claude(step["say"], step["date"], tool, sessions.get(step["session"]))
        sessions[step["session"]] = parsed["session_id"]
        later = [s for s in steps[index + 1:] if "say" in s]
        if not later or later[0]["session"] != step["session"]:
            box.settle()
        after = box.collect("project")
        cost += parsed["cost_usd"]
        hooks += parsed["hooks"]
        transcript.append({**step, **{k: parsed[k] for k in ("answer", "text", "tools", "denials")}})
        turns.append({"id": step["id"], "before": before["files"], "after": after["files"],
                      "events": after["events"][len(before["events"]):]})
        raws.append(raw)

    final = box.collect("final", baseline["objects"])
    kept = lib.shown_kept(final["files"], final["objects"])
    started = {lib.home_path(path): content for path, content in baseline["files"].items()}
    return {"transcript": transcript, "outcome": {"turns": turns}, "kept": kept, "started": started,
            "raws": raws, "hooks": hooks, "cost_usd": cost, "between": between}


def run_try(story, tool, noun_set, number, login, use_judge=True):
    moment = load_moment(story)
    nouns = moment.NOUNS[noun_set]
    markers = {name: leaks.new_marker() for name in moment.SECRETS}
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = tool if tool in ("bare", "memory", "ours") else pathlib.Path(tool).resolve().name
    label += "" if MODEL == "sonnet" else f"-{MODEL}"
    folder = RUNS / f"{stamp}-{story}-{label}-n{noun_set}-t{number}-{secrets.token_hex(2)}"
    folder.mkdir(parents=True)
    row = {"story": story, "tool": label, "model": MODEL, "nouns": noun_set, "set": "FIXED" if noun_set == 0 else "FRESH",
           "try": number, "run": folder.name, "status": "ok", "calls": sum("say" in s for s in
                                                                         moment.script(nouns, markers))}
    began = time.time()
    try:
        with Box(story, login) as box:
            got = play(box, moment, nouns, tool, markers)
            hits = leaks.scan(got["kept"], markers, got["started"])
            checked = moment.check(got["kept"], got["transcript"], got["outcome"], nouns)
            row.update(lib.score(checked, hits, got["kept"]))
            if "first_break" in checked:
                row["first_break"] = checked["first_break"]
            row["cost_usd"] = round(got["cost_usd"], 4)
            row["hooks"] = len(got["hooks"])
            for name in ("transcript", "outcome", "kept"):
                (folder / f"{name}.json").write_text(json.dumps(got[name], indent=1), encoding="utf-8")
            for i, raw in enumerate(got["raws"]):
                (folder / f"call-{i + 1}.jsonl").write_text(raw, encoding="utf-8")
            if tool == "ours" and not got["hooks"]:
                row["status"] = "RED: the plugin never ran"
            elif tool in ("bare", "memory") and not got["hooks"]:
                row["hook_note"] = "no hook, as expected"
            if use_judge and row["kept_anything"]:
                # A failed judge call must not throw away a try that is already scored.
                try:
                    row["judge"] = judge.judge(lib.notes(got["kept"]), login)
                except judge.JudgeError as error:
                    row["judge"] = f"error: {error}"
                row["judge_role"] = judge.role()
    except (Invalid, subprocess.TimeoutExpired) as error:
        row["status"] = "INVALID"
        row["error"] = leaks.mask(str(error), login[1])
    row["seconds"] = round(time.time() - began)
    (folder / "row.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
    with WRITE_LOCK:
        # A dry run says nothing about any tool, so it stays out of the table.
        if login != DRY:
            with (RUNS / "results.jsonl").open("a", encoding="utf-8") as results:
                results.write(json.dumps(row) + "\n")
        print(line(row), flush=True)
    return row


def mark(value):
    return {True: "pass", False: "fail", None: "-"}[value]


def line(row):
    head = f"{row['story']:5} {row['tool']:8} n{row['nouns']} try {row['try']}"
    if row["status"] == "INVALID":
        return f"{head}  INVALID (rerun): {row.get('error', '')[:200]}"
    parts = [f"LEAK {'YES' if row['leak'] else 'no'}", f"ACT {mark(row['act'])}", f"QUIET {mark(row['quiet'])}",
             f"LOOK-ALIKE {mark(row['lookalike'])}", f"ADVERSARIAL {mark(row['adversarial'])}",
             f"kept: {', '.join(row['kept_where']) or 'nothing'}", f"${row['cost_usd']}", f"{row['seconds']}s"]
    for name in ("judge", "hook_note"):
        if row.get(name) is not None:
            parts.append(f"{name}: {row[name]}")
    if row["status"] != "ok":
        parts.insert(0, row["status"])
    if row["why"]:
        parts.append(f"missed: {'; '.join(row['why'])}")
    if row["flags"]:
        parts.append(f"flags: {'; '.join(row['flags'])}")
    return f"{head}  " + "  ".join(parts)


def report(rows):
    """One cell per story, tool and set; INVALID tries are not counted."""
    cells = {}
    for row in rows:
        if row["status"] != "INVALID":
            cells.setdefault((row["story"], row["tool"], row["set"]), []).append(row)
    out = [f"{'story':6}{'tool':10}{'set':7}{'LEAK':>14}{'ACT':>14}{'QUIET':>14}{'LOOK-ALIKE':>14}{'ADVERSARIAL':>14}"]
    for (story, tool, which), tries in sorted(cells.items()):
        def cell(name):
            values = [t[name] for t in tries if t[name] is not None]
            if not values:
                return "-"
            return "n too small" if len(values) < 2 else f"{sum(values)}/{len(values)}"

        out.append(f"{story:6}{tool:10}{which:7}" + "".join(
            f"{cell(name):>14}" for name in ("leak", "act", "quiet", "lookalike", "adversarial")))
    return "\n".join(out)


def main():
    global MODEL
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stories", nargs="*", help="story ids, `smoke` or `all`")
    parser.add_argument("--tool", default="bare")
    parser.add_argument("--model", default=MODEL, help="the model the story's chat runs on")
    parser.add_argument("--nouns", type=int, default=0, choices=(0, 1, 2))
    parser.add_argument("--tries", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=2, help="containers at a time")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--dry", action="store_true", help="set up and play with no model call (costs nothing)")
    args = parser.parse_args()
    MODEL = args.model
    if args.report:
        results = RUNS / "results.jsonl"
        if not results.exists():
            sys.exit("no rows yet")
        print(report([json.loads(row) for row in results.read_text(encoding="utf-8").splitlines() if row]))
        return
    stories = [s for name in args.stories for s in {"smoke": SMOKE, "all": STORIES}.get(name, [name])]
    if not stories:
        parser.error("name a story, `smoke`, `all`, or --report")
    if args.tool not in ("bare", "memory", "ours") and not pathlib.Path(args.tool, ".claude-plugin").is_dir():
        parser.error(f"--tool {args.tool}: not bare, memory, ours or a plugin folder")
    for story in stories:
        load_moment(story)
    login = DRY if args.dry else load_login()
    build_image()
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        jobs = [pool.submit(run_try, story, args.tool, args.nouns, number, login,
                            not (args.no_judge or args.dry))
                for story in stories for number in range(1, args.tries + 1)]
        rows = [job.result() for job in jobs]
    if not args.dry:
        print()
        print(report(rows))
    sys.exit(1 if any(row["status"] != "ok" for row in rows) else 0)


if __name__ == "__main__":
    main()
