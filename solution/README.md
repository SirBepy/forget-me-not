# forget-me-not

The plugin. What it does, how to install it, what it writes where and every model call: [the README](../README.md).

## Layout

| Path | What |
|---|---|
| `hooks/hooks.json`, `scripts/nsit.py` | the one entry point for every hook |
| `nsit/hooks.py` | what happens on each event |
| `nsit/store.py`, `nsit/redact.py` | the only way anything is written, and the secret scan |
| `nsit/capture.py`, `nsit/notetaker.py`, `nsit/notes.py`, `nsit/recall.py` | keeping notes and bringing them back |
| `nsit/branches.py` | what was said on another branch, told for reference |
| `nsit/rules.py`, `nsit/enforce.py`, `nsit/actions.py`, `nsit/guard.py`, `nsit/clash.py`, `nsit/ends.py` | rules |
| `nsit/cards.py` | the questions asked on a card, and which click counts |
| `nsit/claudemd.py`, `nsit/upkeep.py`, `nsit/tidy.py` | `CLAUDE.md` and the tidy pass |
| `nsit/lessons.py`, `nsit/commits.py`, `nsit/model.py` | lessons, note commits, model calls |
| `nsit/incidents.py`, `nsit/personal.py`, `nsit/habits.py`, `nsit/ideas.py` | what broke, preferences for all projects, habits, ideas left open |

## Linux probes

Run on 2026-12-07 with Claude Code 2.1.332 in Ubuntu (WSL) on a subscription login, and 2.1.334 in a
container on an API key.

| Question | Answer |
|---|---|
| Can a hook run a nested `claude -p` that logs in? | Yes, on both logins. 2 to 8 s for a tiny prompt. |
| Does the nested call run the plugin again? | No: no hook fired inside it. |
| Can a hook tell `claude -p` from an interactive session? | Yes: `CLAUDE_CODE_SESSION_ATTENDED` is `0` or `1`. |
| Does the Stop hook of `claude -p` wait for a 45 s child? | Yes. |
| Does a detached process outlive `claude -p`? | Yes (container). |
| Is the answer in the transcript when Stop fires? | It was for a one-line answer. The plugin reads the hook input instead. |
