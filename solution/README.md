# Never Say It Twice

A Claude Code plugin that keeps what was decided in a project, with who said it, when and why, and brings
it back when the work touches it.

Needs Python 3.9 or later as `python3`, on macOS or Linux. Git is optional.

## What it does

| When | What happens |
|---|---|
| You send a message | Secrets are removed. A sentence that sounds like a decision is saved at once as a raw note. Notes that match your words are shown to Claude. |
| Claude uses a tool | Notes that match the files or command are shown to Claude. A write that would put a secret into a kept file is refused. |
| Claude finishes a turn | A separate model call reads the redacted turn and writes the real notes. |
| A session starts | Turns left unfiled are filed, and Claude gets a short map: one line per note. |

In an interactive session all filing runs in the background. In `claude -p` it runs before the call
returns, which takes a few seconds.

## What it writes, and where

Everything is in one folder, `knowledge/` at the top of the project. Change it with the plugin's setting
"Where the knowledge is kept", or the `NSIT_KNOWLEDGE_DIR` environment variable. An absolute path outside
the project gets one subfolder per project.

| Path | What | In git |
|---|---|---|
| `knowledge/*.md` | One note per file: what, who, when, why, where it applies, `[[links]]`. Open the folder in Obsidian to see the graph. | yours to commit |
| `knowledge/archive/` | Earlier versions of notes that changed. Never loaded on its own. | yours to commit |
| `knowledge/.state/` | Turns waiting to be filed, the last two turns and a short summary per session (all redacted), which notes were shown, what the note-taker cost, an error log. | ignored by its own `.gitignore` |

It does not edit `CLAUDE.md`, your settings or your code.

## Network and model calls

The only call is the note-taker: `claude -p` on your own login, started with no tools, no settings, no
plugins and no session file. It receives the redacted turn, the last two turns, and the titles of existing
notes. It costs usage on your account (about $0.007 for a short turn with the default model, `sonnet`).
Set `NSIT_MODEL` to use another model. The plugin makes no other network call.

## Secrets

Plain code scans everything before it is written or sent to the note-taker:

- known key shapes, private key blocks, passwords inside URLs and on command lines
- whatever follows "password is" or `DB_PASSWORD=`, and key-like values after "token:", `API_KEY=` and the like
- long random strings, and letter-and-digit values in a sentence that talks about a key or password
- every value found in the project's `.env*`, key and credential files, and in secret-named environment variables

A match drops the whole sentence; nothing is masked. A decision lost this way leaves
"Decision about <topic>, value withheld".

**This is not perfect.** A secret that is an ordinary word, said without any telling word, cannot be told
apart from ordinary text. A false alarm costs one sentence of a note. Every `.env` value of six characters or
more counts as secret, so a harmless one (`MAIL_PROVIDER=postmark`) also keeps that word out of notes.

Claude Code's own chat records keep everything you type, with or without this plugin.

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

## Tests

```
python3 kit/tests/test_plugin.py     # plain code, no model call
python3 kit/gate.py                  # through ./try-plugin, real calls, 3 passes each
```
