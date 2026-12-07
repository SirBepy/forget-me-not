"""Every model call the plugin makes goes through here.

The call is a nested `claude -p` on the person's own login. It gets no tools, no settings, no plugin and no
session file, and its input goes over stdin, redacted.
"""
import json
import os
import subprocess
import tempfile

from . import redact

# Set by Claude Code for hooks. The nested call must not think it is part of the session that started it.
SESSION_VARS = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_CHILD_NOTES_DIR",
                "CLAUDE_ENV_FILE", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "CLAUDE_PROJECT_DIR")

STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}
BOOL = {"type": "boolean"}


def call(project, what, system, schema, text, model, timeout):
    """The model's answer as a dict, or None. Any failure means no change."""
    # Everything sent is redacted once more, and nothing goes if that still finds something.
    text = project.clean(text)[0]
    if not redact.is_clean(text, project.known, project.root) or text == redact.WITHHELD:
        project.log(f"{what}: input not clean, nothing sent")
        return None
    env = {k: v for k, v in os.environ.items() if k not in SESSION_VARS}
    env["NSIT_CHILD"] = "1"
    command = ["claude", "-p", "--model", model, "--output-format", "json", "--tools", "", "--strict-mcp-config",
               "--setting-sources", "", "--no-session-persistence", "--system-prompt", system,
               "--json-schema", json.dumps(schema)]
    try:
        with tempfile.TemporaryDirectory(prefix="nsit-") as empty:
            run = subprocess.run(command, input=text, capture_output=True, text=True, timeout=timeout, env=env,
                                 cwd=empty)
        out = json.loads(run.stdout)
        answer = out.get("structured_output")
        if answer is None:
            answer = json.loads(out.get("result") or "")
        if run.returncode or out.get("is_error") or not isinstance(answer, dict) \
                or any(key not in answer for key in schema.get("required", ())):
            raise ValueError(str(out.get("result")) or run.stderr)
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError, TypeError) as error:
        project.log(f"{what} failed: {type(error).__name__} {error}")
        _tally(project, what, 0)
        return None
    answer["cost_usd"] = out.get("total_cost_usd") or 0
    _tally(project, what, answer["cost_usd"])
    return answer


def _tally(project, what, cost):
    """How many calls of each kind were made and what they cost, so the person can check."""
    try:
        with project.lock(wait=2):
            tally = project.read_state("calls")
            count, total = tally.get(what, (0, 0))
            tally[what] = [count + 1, round(total + float(cost), 5)]
            project.write_state("calls", tally)
    except (OSError, ValueError, TypeError):
        pass


def note_model():
    return os.environ.get("NSIT_MODEL") or "sonnet"


def judge_model():
    return os.environ.get("NSIT_JUDGE_MODEL") or os.environ.get("NSIT_MODEL") or "haiku"
