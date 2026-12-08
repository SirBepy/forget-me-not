# forget-me-not

A Claude Code plugin that gives a project a memory. It keeps what was decided, with who said it, when and why,
brings it back when the work touches it, holds Claude to the rules, and keeps `CLAUDE.md` current.

## Install

In Claude Code:

```
/plugin marketplace add SirBepy/forget-me-not
/plugin install forget-me-not@forget-me-not
```

Needs macOS or Linux and Python 3.9 or later as `python3`. Git is optional. There is nothing to set up: work as
usual, and a `knowledge/` folder appears in your project once something is worth keeping.

**For teammates.** Claude Code never installs a plugin on its own. Once a shared project (one with a git remote) has
notes, the plugin offers, one time and only with you at the keyboard, to add itself to `.claude/settings.json` and one
line to `CLAUDE.md`, so a teammate's Claude can tell them the install command.

To try it from a clone without installing: `./try-plugin ~/some-project`.

## What it does

| Job | How |
|---|---|
| Remember what was agreed, and why | A decision said in passing is saved at once, then written up by a separate model call: what, who, when, why, where it applies. |
| Bring it back where it belongs | Each session starts with a short map, one line per note. A note is shown when your message, a file or a command touches it, and not otherwise. |
| Know when a rule stops applying | A date, a merged branch (normal, rebase or squash) or a removed path ends a rule, proven by code. What code cannot prove, you are asked about once. |
| Learn from what went wrong | A failed command is remembered with its date. One that Claude picks itself is held back in favour of what worked; one you ask for by name runs, and Claude says it failed before. |
| Keep the instructions clean | Outdated `CLAUDE.md` lines are replaced, not contradicted. Notes that repeat each other are merged. |
| Stop a rule being broken again | The first break gets a reminder. Every later one, in any session, is refused until you say yes. |

### Rules

A rule is something you told Claude, or a line of `CLAUDE.md`. Those code can check ("leave `src/legacy/` alone",
"no deploys on Fridays", "never hand-edit `src/gen/`") are enforced:

- Edits, shell commands (`rm`, redirects, `sed -i`, `git checkout`), project scripts and find-and-replace chains
  that would write there or run a banned command, and writing MCP tools are checked before they run. Files changed
  some other way are found when the turn ends and Claude has to tell you.
- A rule can hold on some weekdays or hours, or freeze only the committed files so that new ones are fine. When git
  shows that a folder a note is about was renamed, the note follows it.
- A yes lets it through once, and the exception is written into the note. "This no longer applies" ends the rule.
- A rule about how code in a folder must be written is checked by a small model call, only for writes into that
  folder. After you overrule it twice it only reminds.
- Only you can loosen a rule: if Claude tries to edit or delete a rule note or an enforced `CLAUDE.md` line,
  Claude Code asks you.

### Commands that failed

- Held back: only a command Claude chose itself, and only for a failure seen on your machine. It needs a known
  working command, or three failures with nothing changed in between.
- Lifted when it works again, its script changes, the working one fails too, or after 30 days. A `CLAUDE.md` line the
  plugin itself rewrote to give the working command then goes back to what it said, unless a note of yours names that
  command.
- Failures that look temporary or are yours to fix (network, lock, timeout, login, missing key) never hold anything
  back.
- A command chain that exits 0 hides the failure inside it. Where Claude printed the exit code (`; echo $?`) code
  reads it; otherwise the note-taker reads the output.

### AGENTS.md

Its lines count as rules when Claude reads the file: there is no `CLAUDE.md`, or `CLAUDE.md` imports it. Otherwise
you are asked once whether to always read it. A yes, or saying "always read AGENTS.md", adds `@AGENTS.md` to
`CLAUDE.md`. `AGENTS.md` itself is never rewritten.

### Forgetting

"Forget the ..." deletes the matching note, its earlier versions and the plugin's working copies. When your words
fit several different notes, you are asked which. Git history and Claude Code's chat records keep their copies.

### CLAUDE.md

A line is changed when:

- code proves it wrong: a path it names was moved (git shows the rename), a list item stands twice in a row, or
  its end condition is met
- you said something that makes it wrong ("we moved to pnpm")

With you at the keyboard, Claude says what is out of date and makes an ordinary edit, so Claude Code's own prompt
is your yes. In `claude -p`, where nobody can answer, the change is made directly, except that a line which blocks
actions or has an end condition is only changed on code proof or when you called it off. Every replaced or removed
line is kept in `knowledge/archive/CLAUDE-md.md`, which is never loaded on its own. A sentence that runs over
several lines is not reworded or removed directly: you are asked.

## What it writes, and where

| Path | What | In git |
|---|---|---|
| `knowledge/*.md` | One note per file, with `[[links]]`. Open the folder in Obsidian to see the graph. | committed |
| `knowledge/archive/` | Earlier versions of notes and replaced `CLAUDE.md` lines. Never loaded on its own. | committed |
| `knowledge/.state/` | Turns waiting to be filed, the last two turns and a short summary per session (all redacted), which notes were shown, how often each rule was broken, which commands failed and when, how `CLAUDE.md` lines were read, changes still to propose, content hashes of guarded files, a count and cost of model calls, an error log. | ignored by its own `.gitignore` |
| `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md` | Only the line changes and the `@AGENTS.md` line described above. | yours |

It does not touch your code. The only change to settings is the teammate offer above, which Claude makes as an
ordinary edit if you agree.

**Git commits.** The notes get commits of their own, `chore(notes): update project notes <time>`, so they never sit
inside a work commit. A leading ticket id of your commit message (`ABC-12`, `#34`) is repeated. Only the plugin's
own files under `knowledge/` are staged, on the current branch, and your commit hooks run as usual. Nothing is
committed during a rebase, merge, cherry-pick or revert, on a detached HEAD, before an amend, or without git.
Nothing is pushed or fetched.

## Settings

| Setting | Default | Values |
|---|---|---|
| Where the knowledge is kept (`NSIT_KNOWLEDGE_DIR`) | `knowledge` | a folder; an absolute path outside the project gets one subfolder per project |
| When the notes are committed (`NSIT_COMMIT_NOTES`) | `with-commits` | `with-commits`: just before Claude commits work. `every-change`: after each filing. `off`: never |

## Model and network calls

The only network use is the model calls below. Each is `claude -p` on your own login, started with no tools, no
settings, no plugins and no session file. Everything sent is redacted first. They count against your usage.

| Call | When | It receives | Model |
|---|---|---|---|
| Note-taker | after each turn, and at a session start for turns left unfiled | the turn, the last two, titles of notes, `CLAUDE.md` lines, failed commands and their errors, the end of the output of chained commands | `sonnet` |
| Reading rules | when `CLAUDE.md` has new or changed lines | those lines | `sonnet` |
| Clash check | only for a message that shares words or files with a rule or decision | those rules and decisions, your message, the end of Claude's last reply | `sonnet` |
| Tidy | at a session start, after five new notes or a changed `CLAUDE.md` | note titles and reasons, `CLAUDE.md` lines | `sonnet` |
| Judge | only for a write into the folder of a rule code cannot check | the rule and the new text | `haiku` |
| Forget | only for a message that says to forget something | the notes and your message | `sonnet` |

`NSIT_MODEL` changes the model of all six, `NSIT_JUDGE_MODEL` only the judge. A call that fails changes nothing,
and rules code can check are still checked. Your own count and cost are in `knowledge/.state/calls.json`.

**How much that is.** One call per turn (the note-taker), plus the others only when their condition is met. Plain
tool calls cost nothing: the checks on them are code. With a person at the keyboard the note-taker, rule reading and
tidy run in the background; the clash check, the judge and a forget request are waited for. In `claude -p` they run before the
call returns.

Measured on our six test stories (2 to 4 messages each, 7 December 2026): 5 to 9 plugin calls and $0.02 to $0.04
per story, next to $0.05 to $0.10 for the chat itself on Sonnet. A Haiku chat cost $0.004 to $0.013, less than the
plugin's calls, which stay on Sonnet unless `NSIT_MODEL` says otherwise.

## Secrets

Plain code scans everything before it is written or sent:

- known key shapes, private key blocks, passwords inside URLs and on command lines
- whatever follows "password is" or `DB_PASSWORD=`, and key-like values after "token:", `API_KEY=` and the like
- long random strings, and letter-and-digit values in a sentence that talks about a key or password
- every value in the project's `.env*`, key and credential files and in secret-named environment variables, except
  ordinary settings: a port, a mode, a region or a host name, judged by the setting's name and the value's shape

A match drops the whole sentence; nothing is masked. A decision lost this way leaves
"Decision about <topic>, value withheld".

**This is not perfect.** A secret that is an ordinary word, said without any telling word, cannot be told apart from
ordinary text, and a credential stored under a harmless-looking name such as `SERVER=` is not recognised as an
`.env` value. A false alarm costs one sentence of a note. Claude Code's own chat records keep everything you type,
with or without this plugin.

## Limits

- The rule checks read commands as text. They catch ordinary work, not someone trying to get around them.
- Notes live on the branch you are on. A separate branch for the knowledge is planned, not built.
- There are no slash commands to list, end or pause rules. Say it to Claude, or edit the note.

## Tests

```
python3 kit/tests/test_plugin.py     # notes and secrets, no model call
python3 kit/tests/test_rules.py      # rules, endings, lessons, a fake model
python3 kit/tests/test_upkeep.py     # CLAUDE.md, tidy, note commits, a fake model
python3 kit/tests/test_improve.py    # failed commands, narrower guards, renames, forgetting, a fake model
python kit/run.py smoke --tool ours  # six stories in containers, real billed calls
```
