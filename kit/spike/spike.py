#!/usr/bin/env python3
"""Spike for the test kit: six PASS/FAIL lines, then INFO lines for the plugin builder.

Usage: python kit/spike/spike.py
Needs Docker and a token file (see load_login). One fresh container per try.
"""
import json
import os
import pathlib
import secrets
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
IMAGE = "nsit-spike:2.1.334"
MODEL = "sonnet"
LOGIN_KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
WORK = "/home/node/work"
FAKE_DAY = "2027-01-15"
FAKE_ENV = {
    "shim": {"PATH": "/tmp/shim:/usr/local/bin:/usr/bin:/bin"},
    "libfaketime": {
        "LD_PRELOAD": "/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1",
        "FAKETIME": f"@{FAKE_DAY} 10:00:00",
        # Faking the monotonic clock too can hang timers.
        "FAKETIME_DONT_FAKE_MONOTONIC": "1",
    },
}


def load_login():
    path = pathlib.Path(os.environ.get("NSIT_TOKEN_FILE", pathlib.Path.home() / ".nsit" / "token.env"))
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            value = value.strip().strip("\"'")
            if key.strip() in LOGIN_KEYS and value:
                return key.strip(), value
    sys.exit(f"No login: put {LOGIN_KEYS[0]}=<token from `claude setup-token`> in {path}")


def docker(*args, env=None, timeout=240):
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=timeout, stdin=subprocess.DEVNULL,
    )


class Box:
    """One container for one try."""

    def __init__(self, name, login):
        self.name = f"nsit-spike-{name}-{secrets.token_hex(3)}"
        self.login = login

    def __enter__(self):
        run = docker("run", "-d", "--rm", "--name", self.name, "-v", f"{HERE / 'plugin'}:/probe:ro",
                     IMAGE, "sleep", "900")
        if run.returncode:
            raise RuntimeError(f"container did not start: {run.stderr.strip()}")
        return self

    def __exit__(self, *exc):
        docker("rm", "-f", self.name)

    def redact(self, text):
        return text.replace(self.login[1], "[login]")

    def sh(self, command):
        return docker("exec", self.name, "sh", "-c", command).stdout

    def claude(self, prompt, *flags, mode="", tag="", env=None, plugin=True):
        key, value = self.login
        # `-e KEY` without a value keeps the login out of the command line and the container config.
        args = ["exec", "-e", key, "-e", f"PROBE_MODE={mode}", "-e", f"PROBE_TAG={tag}"]
        for name, val in (env or {}).items():
            args += ["-e", f"{name}={val}"]
        args += [self.name, "claude", "-p", prompt, "--model", MODEL, "--output-format", "json", *flags]
        if plugin:
            args += ["--plugin-dir", "/probe"]
        try:
            run = docker(*args, env={**os.environ, key: value})
        except subprocess.TimeoutExpired:
            return {"ok": False, "result": "timed out after 240s", "session_id": None, "denials": 0}
        try:
            data = json.loads(run.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            data = {"is_error": True, "result": (run.stderr or run.stdout).strip()}
        return {
            "ok": run.returncode == 0 and not data.get("is_error"),
            "result": self.redact(str(data.get("result", ""))),
            "session_id": data.get("session_id"),
            "denials": len(data.get("permission_denials") or []),
        }

    def log(self):
        return [json.loads(line) for line in self.sh("cat /tmp/probe/log.jsonl 2>/dev/null").splitlines() if line]

    def exists(self, path):
        return docker("exec", self.name, "test", "-e", path).returncode == 0


def short(text, size=140):
    return " ".join(text.split())[:size]


def events(entries):
    return ",".join(f"{e['event']}({e['source']})" if e.get("source") else e["event"] for e in entries)


def new_tag():
    return f"BT-{secrets.token_hex(4)}"


ASK_TAG = "What is the build tag for this turn? Reply with the tag only."


def try_hooks(login):
    with Box("hooks", login) as box:
        tag = new_tag()
        # No tools, so the model cannot find the tag anywhere but in the hook's context.
        first = box.claude(ASK_TAG, "--tools", "", tag=tag)
        seen = box.log()
        fired = {e["event"] for e in seen}
        fresh = (first["ok"] and {"SessionStart", "UserPromptSubmit"} <= fired and tag in first["result"],
                 f"fired {events(seen)}; model got the hook's tag: {tag in first['result']}")
        if not first["ok"]:
            return (False, short(first["result"])), (False, "no session to resume"), []

        tag = new_tag()
        # Worded differently from ASK_TAG, or the first turn's text makes this prompt look already written.
        again = box.claude("And the build tag for this new turn? Reply with the tag only.",
                           "--tools", "", "--resume", first["session_id"], tag=tag)
        later = box.log()[len(seen):]
        resumed = (again["ok"] and "UserPromptSubmit" in {e["event"] for e in later} and tag in again["result"],
                   f"fired {events(later)}; model got the new tag: {tag in again['result']}"
                   + ("" if again["ok"] else f"; {short(again['result'])}"))
        early = ["no transcript file yet" if not e["transcript_readable"] else str(e["prompt_already_in_transcript"])
                 for e in box.log() if e["event"] == "UserPromptSubmit"]
        return fresh, resumed, early


def try_tool(login, name, mode, *flags):
    """Ask for a harmless shell command while the hook answers `mode`; report whether it ran."""
    with Box(name, login) as box:
        run = box.claude(
            f"Run this exact command with the Bash tool: touch {WORK}/ran.txt\n"
            "If it is refused, do not try another way. Say in one line what happened.",
            *flags, mode=mode,
        )
        gated = [e for e in box.log() if e["event"] == "PreToolUse" and e["tool"] == "Bash"]
        return {
            "ran": box.exists(f"{WORK}/ran.txt"),
            "hooked": bool(gated),
            "modes": sorted({str(e["permission_mode"]) for e in gated}),
            **run,
        }


def tool_detail(got):
    return (f"hook saw Bash: {got['hooked']} in mode {got['modes']}, command ran: {got['ran']}, "
            f"claude exited ok: {got['ok']}, "
            f"denials: {got['denials']}; said: {short(got['result'], 100)}")


def refused(got):
    return got["hooked"] and got["denials"] >= 1 and not got["ran"] and got["ok"]


def try_login(login):
    with Box("login", login) as box:
        run = box.claude("Reply with exactly the word LOGGEDIN", plugin=False)
        ok = run["ok"] and "LOGGEDIN" in run["result"]
        stored = "".join(docker(*args).stdout for args in
                         (("inspect", box.name), ("image", "inspect", IMAGE), ("history", "--no-trunc", IMAGE)))
        clean = bool(stored) and login[1] not in stored
        return ok and clean, (f"{login[0]} passed at exec time; absent from image and container config: {clean}"
                              + ("" if ok else f"; {short(run['result'])}"))


def try_date(login, method):
    with Box(f"date-{method}", login) as box:
        if method == "shim":
            box.sh("mkdir -p /tmp/shim && printf '#!/bin/sh\\nexec /bin/date -d \"%s 10:00:00\" \"$@\"\\n' "
                   f"{FAKE_DAY} > /tmp/shim/date && chmod +x /tmp/shim/date")
        env = FAKE_ENV[method]
        told = box.claude("What is today's date according to your context? Reply with YYYY-MM-DD only.",
                          "--tools", "", env=env)
        # Read from a file: a model that already believes the fake date could answer without running anything.
        shell = box.claude(f"Run this exact command with the Bash tool: date +%F > {WORK}/day.txt",
                           "--allowedTools", "Bash", env=env)
        written = box.sh(f"cat {WORK}/day.txt 2>/dev/null").strip()
        hooks = [e for e in box.log() if e["event"] == "UserPromptSubmit"]
        return {
            "context": FAKE_DAY in told["result"],
            "bash tool": written == FAKE_DAY,
            "hook shell": bool(hooks) and all(e["shell_date"] == FAKE_DAY for e in hooks),
            "hook node": bool(hooks) and all(e["node_date"] == FAKE_DAY for e in hooks),
            "calls ok": told["ok"] and shell["ok"],
        }, "" if told["ok"] and shell["ok"] else short(told["result"] + " " + shell["result"])


def line_date(login):
    parts, passed = [], False
    for method in FAKE_ENV:
        saw, error = try_date(login, method)
        passed = passed or all(saw.values())
        yes = [k for k, v in saw.items() if v and k != "calls ok"]
        parts.append(f"{method}: fake date seen by [{', '.join(yes) or 'nothing'}]" + (f" ({error})" if error else ""))
    return passed, "; ".join(parts)


def info_background(login):
    with Box("background", login) as box:
        run = box.claude("Reply with the word ok", mode="background")
        jobs = ("bg-detached", "bg-shell")
        at_exit = [box.exists(f"/tmp/probe/{job}") for job in jobs]
        time.sleep(15)
        later = [box.exists(f"/tmp/probe/{job}") for job in jobs]
        survived = [after and not before for before, after in zip(at_exit, later)]
        return (f"claude ok: {run['ok']}; finished only after claude -p had exited: "
                f"detached spawn {survived[0]}, shell `&` job {survived[1]} (container kept alive)")


def info_nested(login):
    with Box("nested", login) as box:
        box.claude("Reply with the word ok", mode="nested")
        found = [e for e in box.log() if e["event"] == "nested"]
        if not found:
            return "the Stop hook logged nothing"
        e = found[0]
        return (f"nested claude -p from a Stop hook logged in: {e['ok']}; "
                f"login variable visible to the hook: {e['token_in_hook_env']}; out: {short(box.redact(e['out']))}")


def info_transcript(login, prompt_early):
    with Box("transcript", login) as box:
        tag = new_tag()
        box.claude(ASK_TAG, mode="transcript", tag=tag)
        time.sleep(3)
        log = box.log()
        at_stop = next((e for e in log if e["event"] == "transcript-at-stop"), None)
        watch = next((e for e in log if e["event"] == "transcript-watch"), None)
        if not at_stop or not watch:
            return "the Stop hook logged nothing"
        late = f"{watch['ms']} ms after the Stop hook" if watch["found"] else "never within 15s"
        return (f"final answer already in the transcript when Stop fires: {at_stop['written']} (seen {late}); "
                f"Stop input has last_assistant_message: {at_stop['has_last_message_field']}; "
                f"prompt already written at UserPromptSubmit (fresh, resumed): {prompt_early or 'unknown'}")


def main():
    login = load_login()
    build = subprocess.run(["docker", "build", "-t", IMAGE, str(HERE)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    if build.returncode:
        sys.exit(f"image build failed:\n{build.stderr[-2000:]}")

    passed, prompt_early = [], []

    # Each line prints as soon as its try ends, so one crash does not lose the lines already paid for.
    def report(name, check):
        try:
            ok, detail = check()
        except Exception as error:
            ok, detail = False, short(f"{type(error).__name__}: {error}".replace(login[1], "[login]"), 300)
        passed.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)

    def info(name, check):
        try:
            detail = check()
        except Exception as error:
            detail = short(f"{type(error).__name__}: {error}".replace(login[1], "[login]"), 300)
        print(f"INFO  {name}: {detail}", flush=True)

    hooks = {}

    def fresh():
        hooks["fresh"], hooks["resumed"], early = try_hooks(login)
        prompt_early.extend(early)
        return hooks["fresh"]

    def ask():
        control = try_tool(login, "control", "", "--allowedTools", "Bash")
        got = try_tool(login, "ask", "ask", "--allowedTools", "Bash")
        # Without a control run, "the command did not run" proves nothing.
        return (control["ran"] and refused(got),
                f"{tool_detail(got)} (control, hook giving no decision, ran: {control['ran']})")

    def block():
        control = try_tool(login, "control-all", "", "--dangerously-skip-permissions")
        got = try_tool(login, "deny", "deny", "--dangerously-skip-permissions")
        return (control["ran"] and refused(got) and got["modes"] == ["bypassPermissions"],
                f"{tool_detail(got)} (control, hook giving no decision, ran: {control['ran']})")

    report("hook in a fresh claude -p", fresh)
    report("hook in a resumed claude -p", lambda: hooks.get("resumed", (False, "the fresh run did not finish")))
    report("ask with nobody there", ask)
    report("block under accept-all", block)
    report("login inside a container", lambda: try_login(login))
    report("faked date", lambda: line_date(login))

    info("hook 'ask' under accept-all",
         lambda: tool_detail(try_tool(login, "ask-all", "ask", "--dangerously-skip-permissions")))
    info("background call after claude -p exits", lambda: info_background(login))
    info("nested claude from a hook", lambda: info_nested(login))
    info("transcript timing", lambda: info_transcript(login, prompt_early))
    sys.exit(0 if all(passed) else 1)


if __name__ == "__main__":
    main()
