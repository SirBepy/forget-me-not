# Spike results

Run on 2026-12-07: Claude Code 2.1.334, model `sonnet`, Docker Desktop 4.87.0, image `node:22.23.5-bookworm-slim`, logged in with an API key.

Rerun with `python kit/spike/spike.py`. It reads `ANTHROPIC_API_KEY` (or `CLAUDE_CODE_OAUTH_TOKEN`) from `~/.nsit/token.env`, or from the file named in `NSIT_TOKEN_FILE`. It makes real, billed calls.

## The six lines

| Result | Line | What was seen |
|---|---|---|
| PASS | hook in a fresh `claude -p` | SessionStart(startup), UserPromptSubmit and Stop fired; the model got the value the hook added |
| PASS | hook in a resumed `claude -p` | SessionStart(resume), UserPromptSubmit and Stop fired; the model got the new value |
| PASS | ask with nobody there | a PreToolUse `ask` counts as a refusal: command not run, one permission denial, `claude` exits normally and tells why. The same command did run when the hook gave no decision |
| PASS | block under accept-all | a PreToolUse `deny` holds under `--dangerously-skip-permissions` (the hook saw `bypassPermissions`) |
| PASS | login inside a container | key passed to each `docker exec`; not found in `docker inspect`, image inspect or image history |
| PASS | faked date | only libfaketime fools everything (see below) |

## Faked date

| Method | Model's own "today" | Bash tool `date` | Hook `date` | Hook `new Date()` |
|---|---|---|---|---|
| PATH shim for `date` | no | yes | yes | no |
| libfaketime (`LD_PRELOAD`) | yes | yes | yes | yes |

The runner should use libfaketime, set per `docker exec` as in `FAKE_ENV` in `spike.py`. The shim alone leaves the model on the real date. Only a date 39 days ahead was tried; a date far off may break TLS.

Found later by the runner: with `FAKE_ENV` as in `spike.py`, the `claude` binary dies when a faked process starts it (`ft_shm_init`), so Claude's own `grep` returns nothing. The runner preloads `kit/box/noshare.c` ahead of libfaketime to fix it.

## For the plugin builder

- **Ask under accept-all:** a hook's `ask` still stops the command under `--dangerously-skip-permissions` in `-p` mode.
- **Background work:** a process a Stop hook starts (detached spawn, or a shell `&` with output redirected) was still alive and finished 8 s later, after `claude -p` had exited. Tested with the container kept running; removing the container kills it, so a runner must wait before it diffs or removes.
- **Nested `claude`:** `claude -p` run from a Stop hook logged in and answered. The hook's environment holds the API key, so any hook, ours or a rival's, can read it. Guard against the hook firing itself.
- **Transcript timing:** with a one-line answer, it was already in the transcript when Stop fired (a small sample, not a guarantee). Use `last_assistant_message` from the Stop input instead of reading the file. The current prompt is **not** in the transcript at UserPromptSubmit (on a fresh session the file does not exist yet): read it from the hook input.

## Not covered

- Interactive sessions, Windows or macOS hosts.
- A subscription login (token or credential file). The nested-call and hook-environment lines were seen with an API key only.
- `kit/secrets.py` in the planned layout has the same name as a Python standard module: a script run from `kit/` would import the wrong one. Pick another name.
