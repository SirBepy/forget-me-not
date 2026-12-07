# Never Say It Twice

A Claude Code plugin that keeps what was decided in a project, with who said it, when and why, brings it
back when the work touches it, and holds Claude to the rules.

Needs Python 3.9 or later as `python3`, on macOS or Linux. Git is optional.

## What it does

| When | What happens |
|---|---|
| A session starts | Turns left unfiled are filed. New `CLAUDE.md` lines are read as rules. Rules whose end is proven are ended. Claude gets a short map: one line per note. |
| You send a message | Secrets are removed. A sentence that sounds like a decision is saved at once as a raw note. If the message goes against an earlier rule or decision, Claude is told to ask first. Matching notes are shown to Claude. |
| Claude uses a tool | The call is checked against the rules (see below) and against commands that failed before. Matching notes are shown. A write that would put a secret into a kept file is refused. |
| Claude finishes a turn | Guarded files are compared with how they were. A separate model call reads the redacted turn and writes the real notes. |

In an interactive session all filing runs in the background. In `claude -p` it runs before the call
returns, which takes a few seconds.

## Rules

A rule is something you told Claude in chat, or a line of `CLAUDE.md`. The ones code can check ("leave
`src/legacy/` alone", "no deploys on Fridays", "never hand-edit `src/gen/`") are enforced:

- **Remind, then stop.** The first time Claude goes against a rule it gets a reminder. Every later time,
  in any session, the call is refused and Claude has to ask you, quoting who said it, when and why.
- **A yes lets it through once.** The exception is written into the note's history. "This no longer applies"
  ends the rule. Either way Claude says the plan changed.
- **Every route.** Edits, shell commands (`rm`, redirects, `sed -i`, `git checkout`) and writing MCP tools
  are checked before they run. Files changed some other way, for example by a script, are found when the turn
  ends and Claude has to tell you.
- **A judge for the rest.** A rule about how code in some folder must be written is checked by a small model
  call, only for writes into that folder. After you overrule it twice it only reminds.
- **Endings.** "Until Friday week" ends after that date. "Until the rewrite branch is merged" ends when the
  branch's changes are in main, by a normal, rebase or squash merge. What code cannot prove, you are asked
  about once.
- **Only you loosen a rule.** If Claude tries to edit or delete a rule note or an enforced `CLAUDE.md` line,
  Claude Code asks you.

**Lessons.** When a command fails and another command doing the same job then works, that is noted. The next
time the failing form would run, it is stopped once and Claude is shown what worked.

The checks read commands as text. They catch ordinary work, not someone trying to get around them.

## What it writes, and where

Everything is in one folder, `knowledge/` at the top of the project. Change it with the plugin's setting
"Where the knowledge is kept", or the `NSIT_KNOWLEDGE_DIR` environment variable. An absolute path outside
the project gets one subfolder per project.

| Path | What | In git |
|---|---|---|
| `knowledge/*.md` | One note per file: what, who, when, why, where it applies, `[[links]]`. Open the folder in Obsidian to see the graph. | yours to commit |
| `knowledge/archive/` | Earlier versions of notes that changed. Never loaded on its own. | yours to commit |
| `knowledge/.state/` | Turns waiting to be filed, the last two turns and a short summary per session (all redacted), which notes were shown, how often each rule was broken, how `CLAUDE.md` lines were read, content hashes of guarded files, an error log. | ignored by its own `.gitignore` |

It does not edit `CLAUDE.md`, your settings or your code.

## Network and model calls

Every call is `claude -p` on your own login, started with no tools, no settings, no plugins and no session
file. Everything sent is redacted first. It costs usage on your account.

| Call | When | It receives | Model |
|---|---|---|---|
| Note-taker | after a turn that said something | the turn, the last two, titles of notes, `CLAUDE.md` lines, failed commands and their errors | `sonnet` |
| Reading rules | once per new or changed `CLAUDE.md` line | those lines | `sonnet` |
| Clash check | a message that shares words or files with a rule or decision | those rules and decisions, your message, the end of Claude's last reply | `sonnet` |
| Judge | a write into the folder of a rule code cannot check | the rule and the new text | `haiku` |

`NSIT_MODEL` changes all four, `NSIT_JUDGE_MODEL` only the judge. A call that fails changes nothing: rules
code can check are still checked. The plugin makes no other network call.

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
python3 kit/tests/test_plugin.py     # notes and secrets, no model call
python3 kit/tests/test_rules.py      # rules, endings, lessons, a fake model
python3 kit/gate.py                  # through ./try-plugin, real calls, 3 passes each
```
