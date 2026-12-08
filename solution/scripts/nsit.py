#!/usr/bin/env python3
"""The one entry point for every hook: `nsit.py <event>` with the hook's JSON on stdin.

A failure here never breaks the person's session: it is logged and the hook says nothing.
"""
import json
import os
import sys

# The note-taker's own nested call must not run the plugin again.
if os.environ.get("NSIT_CHILD"):
    sys.exit(0)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nsit import hooks, store  # noqa: E402

EVENTS = {"session-start": hooks.session_start, "prompt": hooks.prompt, "stop": hooks.stop, "pre-tool": hooks.pre_tool,
          "post-tool": hooks.post_tool, "tool-failed": hooks.tool_failed,
          "card": hooks.card}


BACKGROUND = {"file": hooks.file_later, "catch-up": hooks.catch_up_later, "rules": hooks.read_rules_later,
              "tidy": hooks.tidy_later}


def main(args):
    data = {}
    try:
        if args[0] in BACKGROUND:
            BACKGROUND[args[0]](*args[1:])
            return
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
        out = EVENTS[args[0]](data)
    except store.Unsafe:
        if args[0] != "session-start":
            return
        out = {"systemMessage": "forget-me-not is off here: a link in the project would make it write outside "
                                "it."}
    except Exception as error:
        start = args[1] if args[0] in BACKGROUND else data.get("cwd") or os.getcwd()
        store.Project(start).log(f"{args[0]} failed: {type(error).__name__} {error}")
        return
    if out:
        sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1:])
