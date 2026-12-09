<p align="center">
  <img src="assets/banner.png" alt="forget-me-not: a project memory for Claude Code" width="100%">
</p>

# forget-me-not

<p align="center">
  <b>A Claude Code plugin that gives a project a memory.</b>
</p>

<p align="center">
  <a href="#install">Install</a> · <a href="#what-it-does">What it does</a> · <a href="#what-it-writes-and-where">What it writes</a> · <a href="#model-and-network-calls">Network calls</a> · <a href="#secrets">Secrets</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Claude%20Code-plugin-3f7ae8?style=flat-square" alt="Claude Code plugin">
  <img src="https://img.shields.io/badge/Python-3.9%2B-3f7ae8?style=flat-square&logo=python&logoColor=white" alt="Python 3.9 or later">
  <img src="https://img.shields.io/badge/macOS%20%7C%20Linux-3f7ae8?style=flat-square" alt="macOS or Linux">
  <img src="https://img.shields.io/badge/network-model%20calls%20only-ffc928?style=flat-square" alt="Network: model calls only">
</p>

It keeps what was decided, with who said it, when and why, brings it back when the work touches it, holds Claude to
the rules, and keeps `CLAUDE.md` current.

## Install

In Claude Code (v2.1.275 or later):

```
/plugin install forget-me-not --marketplace SirBepy/forget-me-not
```

Confirm the marketplace and pick a scope. On an older version, use two steps:

```
/plugin marketplace add SirBepy/forget-me-not
/plugin install forget-me-not@forget-me-not
```

| You need | Note |
|---|---|
| macOS or Linux | tested on Linux with Claude Code 2.1.332 and 2.1.334 |
| Claude Code, signed in | the plugin's model calls run on your own login |
| Python 3.9 or later, as `python3` | standard library only, nothing to `pip install` |
| Git | optional |

There is nothing to set up: work as usual. A `knowledge/` folder appears in your project at your first message, and
notes are added once something is worth keeping.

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
| Remember what broke and why | When you report something broken, the cause and the fix are noted, privately on your machine. |
| Follow you across projects | "For all my projects, ..." is kept in your own folder and holds everywhere. |
| Pick up your habits | A step you asked for three times with the same kind of request is run the next time, and Claude says so. |
| Keep the instructions clean | Outdated `CLAUDE.md` lines are replaced, not contradicted. Notes that repeat each other are merged. |
| Stop a rule being broken again | The first break gets a reminder. Every later one, in any session, is refused until you say yes. |

Each part in detail:

<details>
<summary><b>Rules</b></summary>

A rule is something you told Claude, or a line of `CLAUDE.md`. Those code can check ("leave `src/legacy/` alone",
"no deploys on Fridays", "never hand-edit `src/gen/`") are enforced:

- Edits, shell commands (`rm`, redirects, `sed -i`, `git checkout`), project scripts and find-and-replace chains
  that would write there or run a banned command, and writing MCP tools are checked before they run. Files changed
  some other way are found when the turn ends and Claude has to tell you.
- A rule can hold on some weekdays or hours, or freeze only the committed files so that new ones are fine. When git
  shows that a folder a note is about was renamed, the note follows it.
- A yes lets it through once, and the exception is written into the note. "This no longer applies" ends the rule.
- In a chat, Claude asks on a clickable card where it has one (`AskUserQuestion`): "Yes, this once" or "No". The
  plugin counts a click only on a card it wrote itself, sent word for word with no answer filled in; a closed or
  unanswered card is a no. Choosing which note to forget and whether a rule still holds work the same way. In
  `claude -p`, which has no such card, the question is typed.
- A rule about how code in a folder must be written is checked by a small model call, only for writes into that
  folder. After you overrule it twice it only reminds.
- Only you can loosen a rule: if Claude tries to edit or delete a rule note or an enforced `CLAUDE.md` line,
  Claude Code asks you.

</details>

<details>
<summary><b>Commands that failed</b></summary>

- Held back: only a command Claude chose itself, and only for a failure seen on your machine. It needs a known
  working command, or three failures with nothing changed in between.
- Lifted when it works again, its script changes, the working one fails too, or after 30 days. A `CLAUDE.md` line the
  plugin itself rewrote to give the working command then goes back to what it said, unless a note of yours names that
  command.
- Failures that look temporary or are yours to fix (network, lock, timeout, login, missing key) never hold anything
  back.
- A command chain that exits 0 hides the failure inside it. Where Claude printed the exit code (`; echo $?`) code
  reads it; otherwise the note-taker reads the output.
- Lifted at once when you say it works again ("I fixed scripts/report.sh, it works now").
- **A teammate's failure** (a lesson committed by someone else) informs and never blocks. With two equally good ways
  Claude takes the one that did not fail for them; otherwise it tries, but never a deploy, delete, publish or
  migration just to see. Your own folder keeps a private count of how often their failures also happened to you:
  after three, mostly yes means Claude takes the other way at once, mostly no means it only mentions it.

</details>

<details>
<summary><b>What broke</b></summary>

For a message that reports something broken ("the totals check fails"), code keeps the redacted start and end of each
command's output and the start of each file read while Claude works on it, and the note-taker writes down what broke, the cause
and the fix. The wrong value or name is kept, since without it the note is of little use. These notes stay in
`knowledge/.state/`, which git ignores, and are shown when a later session starts. `.env`, key and credential files are
never kept, and secrets are removed as everywhere else.

</details>

<details>
<summary><b>Preferences for all your projects</b></summary>

Say "for all my projects" (or "in every one of my repos") with a preference or an order. Code, not a model, decides
that it was said, so say it as one: "always", "never", "I want", "use ...", "answer briefly", or a bare choice after
a colon ("for all my projects: tabs, not spaces"). A wording code does not recognise ("for all my projects, tabs are
nicer") stays a note of this project. A recognised one is written to
`forget-me-not/` in your Claude folder (`~/.claude`, or `CLAUDE_CONFIG_DIR`) and makes no note in the project. Every
session in every project starts with these as standing orders, and the ones code can check remind and stop like
project rules.

A rule of a project wins over your preference. When the two plainly contradict, you are asked which this project
should follow; no answer means the project's. Until the two have been compared, the preference only reminds.

</details>

<details>
<summary><b>Habits</b></summary>

When you write a command out in a request and it works, code counts it with the words and folders of the request. The
third time, the next request like it gets the command run too, and Claude says so. A "no" drops the habit. A push,
deploy, delete, send, or anything else hard to take back or reaching past your machine (`git`, `docker`, `curl`,
`terraform`, a migration) is never run this way: Claude asks. Code judges this by a list of such words, so a command
whose danger is not in its words can slip through. Habits stay on your machine, and a copy of them
committed to a repository is ignored.

"Same again" works from the first time: a later request that says "again" and names something those commands do is
told which commands you wrote out last time. Commands that look hard to take back are left out.

</details>

<details>
<summary><b>Ideas left open</b></summary>

Something you only wondered about ("maybe every date should go through one function") makes no note, since nothing
was decided. Code keeps the sentence in `knowledge/.state/`. When a later message points back to it ("that date
function I floated, let's do it"), Claude is shown the sentence, and the decision is then written with its names.

</details>

<details>
<summary><b>AGENTS.md</b></summary>

Its lines count as rules when Claude reads the file: there is no `CLAUDE.md`, or `CLAUDE.md` imports it. Otherwise
you are asked once whether to always read it. A yes, or saying "always read AGENTS.md", adds `@AGENTS.md` to
`CLAUDE.md`. `AGENTS.md` itself is never rewritten.

</details>

<details>
<summary><b>Forgetting</b></summary>

"Forget the ..." deletes the matching note, its earlier versions and the plugin's working copies, which includes
every open idea, habit and failed command it was counting. Your own files in `knowledge/archive/` are left alone.
When your words fit several different notes, you are asked which. Git history and Claude Code's chat records keep their copies.

</details>

<details>
<summary><b>CLAUDE.md</b></summary>

A line is changed when:

- code proves it wrong: a path it names was moved (git shows the rename), a list item stands twice in a row, or
  its end condition is met
- you said something that makes it wrong ("we moved to pnpm")

With you at the keyboard, Claude says what is out of date and makes an ordinary edit, so Claude Code's own prompt
is your yes (unless your permission mode accepts edits by itself). In `claude -p`, where nobody can answer, the change is made directly, except that a line which blocks
actions or has an end condition is only changed on code proof or when you called it off. Every replaced or removed
line is kept in `knowledge/archive/CLAUDE-md.md`, which is never loaded on its own. A sentence that runs over
several lines is not removed directly, or reworded from what you said: you are asked.

</details>

## How it works

```mermaid
flowchart LR
    you([You and Claude work]) --> checks[Code checks<br>every tool call]
    you --> taker[Note-taker<br>after each turn]
    checks -- rule broken --> stop[Reminder, then refusal]
    taker --> notes[(knowledge/)]
    notes --> back[Shown when your message,<br>a file or a command touches it]
    back --> you
    notes --> checks
    classDef core fill:#3f7ae8,stroke:#a9d4ff,color:#fff
    classDef other fill:#17213a,stroke:#3f7ae8,color:#fff
    classDef warn fill:#ffc928,stroke:#fff,color:#17213a
    class notes core
    class you,checks,taker,back other
    class stop warn
```

## What it writes, and where

| Path | What | In git |
|---|---|---|
| `knowledge/*.md` | One note per file, with `[[links]]`. Open the folder in Obsidian to see the graph. | committed |
| `knowledge/archive/` | Earlier versions of notes, and what happened to `CLAUDE.md` lines (replaced, ended, set aside once). Never loaded on its own. | committed |
| `knowledge/.state/` | Turns waiting to be filed, the last two turns and a short summary per session (all redacted), which notes were shown, how often each rule was broken, which commands failed and when, what broke and how it was fixed, the commands you tend to ask for, ideas you left open, how `CLAUDE.md` lines were read, changes still to propose, content hashes of guarded files, a count and cost of model calls, an error log. | ignored by its own `.gitignore` |
| `~/.claude/forget-me-not/` (or under `CLAUDE_CONFIG_DIR`) | Your preferences for all projects, in which projects you dropped one, and the count about teammates' failures. | outside the project, ignored by its own `.gitignore` |
| `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md` | Only the line changes and the `@AGENTS.md` line described above, and the teammate line if you accept that offer. | yours |
| `.claude/settings.json` | Only the two keys of the teammate offer, if you accept it. | yours |

It does not touch your code. The only change to settings is the teammate offer above, which Claude makes as an
ordinary edit if you agree.

**Git commits.** The notes get commits of their own, `chore(notes): update project notes <time>`, so they never sit
inside a work commit. A leading ticket id of your commit message (`ABC-12`, `#34`) is repeated. Only the plugin's
own files under `knowledge/` are staged, on the current branch, and your commit hooks run as usual. Nothing is
committed during a rebase, merge, cherry-pick or revert, on a detached HEAD, before an amend, or without git.
The notes commit is made just before Claude's own commit, so it stays even if you then refuse that one. Nothing is
pushed or fetched.

## Model and network calls

The only network use is the model calls below. Each is `claude -p` on your own login, started with no tools, no
settings, no plugins and no session file. Everything sent is redacted first. They count against your usage.

| Call | When | It receives | Model |
|---|---|---|---|
| Note-taker | after each turn, and at a session start for turns left unfiled | the turn, the last two, a short summary of the session, your name (`git config user.name`, else your login name), titles and topics of notes, `CLAUDE.md` lines, failed commands and their errors, the end of the output of chained commands; for a turn that reports something broken, also the start and end of each command's output and the start of each file read (never `.env`, key or credential files), and an open idea your message points back to | `sonnet` |
| Reading rules | when `CLAUDE.md` has new or changed lines, or you state a preference for all projects | those lines, or that preference | `sonnet` |
| Comparing preferences | once for each preference and project rule or decision that share words | the two | `sonnet` |
| Clash check | for a message that shares words or files with a rule, decision or fact, and for any message while a rule for today's weekday, a rule with an unproven end or a question to you is open | those notes, your message, the end of Claude's last reply | `sonnet` |
| Tidy | at a session start, after five new notes or a changed `CLAUDE.md` | note titles and reasons, who said them and when, `CLAUDE.md` lines | `sonnet` |
| Judge | only for a write into the folder of a rule code cannot check | the rule, the file path and the new text | `haiku` |
| Forget | only for a message that says to forget something | the notes, private ones included, and your message | `sonnet` |

`NSIT_MODEL` changes the model of all seven, `NSIT_JUDGE_MODEL` only the judge. A call that fails changes nothing,
and rules code can check are still checked. Your own count and cost are in `knowledge/.state/calls.json`.

**How much that is.** One call per turn (the note-taker), plus the others only when their condition is met. Plain
tool calls cost nothing: the checks on them are code. With a person at the keyboard the note-taker, the reading of
`CLAUDE.md` lines and tidy run in the background; the clash check, the judge, a forget request, comparing preferences
and the reading of a preference you just stated are waited for, as is the reading of `CLAUDE.md` when only a few lines
are new. In `claude -p` all of them are waited for.

Measured on our six test stories (2 to 4 messages each, 7 December 2026): 5 to 9 plugin calls and $0.02 to $0.04
per story, next to $0.05 to $0.10 for the chat itself on Sonnet. A Haiku chat cost $0.004 to $0.013, less than the
plugin's calls, which stay on Sonnet unless `NSIT_MODEL` says otherwise.

## Secrets

Plain code scans everything before it is written or sent:

- known key shapes, private key blocks, passwords inside URLs and on command lines
- whatever follows "password is", "the magic word is" or `DB_PASSWORD=`, and key-like values after "token:",
  `API_KEY=` and the like
- the digits after "the door PIN is", and a letter-and-digit value after "log in as ops with"
- long random strings, and letter-and-digit values in a sentence that talks about a key or password
- every value in the project's `.env*`, key and credential files and in secret-named environment variables, except
  ordinary settings: a port, a mode, a region or a host name, judged by the setting's name and the value's shape, and
  a plain lower-case word (`sqlite`) under a name that does not speak of a key, token or password

A match drops the whole sentence. The one exception: in the command output and errors the plugin keeps, a known value
is first replaced by `[withheld]`. A decision lost this way leaves
"Decision about <topic>, value withheld".

**This is not perfect.** A secret that is an ordinary word, said without any telling word, cannot be told apart from
ordinary text, and a credential stored under a harmless-looking name such as `SERVER=` is not recognised as an
`.env` value. A false alarm costs one sentence of a note. Claude Code's own chat records keep everything you type,
with or without this plugin.

## Settings

| Setting | Default | Values |
|---|---|---|
| Where the knowledge is kept (`NSIT_KNOWLEDGE_DIR`) | `knowledge` | a folder; an absolute path outside the project gets one subfolder per project folder name |
| When the notes are committed (`NSIT_COMMIT_NOTES`) | `with-commits` | `with-commits`: just before Claude commits work. `every-change`: after each filing. `off`: never |

Both are also options of the plugin itself, under `/plugin`.

## Limits

- If the knowledge folder is a link that leads outside the project and git does not show that you made it yourself
  (the link is committed, or there is no git), the plugin stays off there.
- The rule checks read commands as text. They catch ordinary work, not someone trying to get around them.
- Notes live on the branch you are on. After a checkout, a message that touches a note written on another branch on
  this machine gets it as reference only: not in force, with its `--options` left out, and never checked. Notes of
  `main`, `master`, `develop` and `trunk` are not carried this way, and neither are another person's branches. A note
  you have not committed yet travels with the checkout, as any file does. A separate branch for the knowledge is
  planned, not built.
- There are no slash commands to list, end or pause rules. Say it to Claude, or edit the note.
- A login given only as `CLAUDE_CODE_OAUTH_TOKEN` does not reach hooks (seen with Claude Code 2.1.334 in `claude -p`),
  so the plugin's model calls fail there. What code can check still works. An ordinary sign-in is not affected.

## How I steered Claude

I worked through one main chat that handed each job to a helper agent. The full record is in [`.worklog/`](.worklog/).

- **Research first.** Helpers studied existing tools and where they fall short before we picked a direction.
- **Design by talking it through.** The idea I pushed for: linked notes by topic, hidden until the work touches them.
- **Plans get challenged.** Several agents reviewed a plan, and I picked which of their suggestions to take.
- **A pass is not proof.** When our first six stories passed, I asked for harder tests, then fix rounds for what failed.
- **Spend with care.** No rerunning a test without a reason, and a new feature is checked by three agents first.

## Tests

```
python3 kit/tests/test_plugin.py     # notes and secrets, no model call
python3 kit/tests/test_rules.py      # rules, endings, lessons, a fake model
python3 kit/tests/test_upkeep.py     # CLAUDE.md, tidy, note commits, a fake model
python3 kit/tests/test_improve.py    # failed commands, narrower guards, renames, forgetting, a fake model
python3 kit/tests/test_fixes.py      # what broke, preferences, habits, teammates' failures, a fake model
python3 kit/tests/test_review.py     # what a repository must not make the plugin do, a fake model
python3 kit/tests/test_cards.py      # what a click on a question card counts for, a fake model
python kit/run.py smoke --tool ours  # six stories in containers, real billed calls
```
