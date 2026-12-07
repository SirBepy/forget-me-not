# Test kit

Scripted multi-session stories that check what Claude did and what was kept between sessions.

```
python kit/selftest.py                  # the checks, proven on fakes. No model, no Docker
python kit/run.py smoke --dry           # set every story up in Docker. No model
python kit/run.py J3-B                  # one try on bare Claude
python kit/run.py smoke --tool ours --tries 3
python kit/run.py all --dry             # `all` is every story, `smoke` the six first ones
python kit/run.py --report
python kit/judge.py                     # grade the judge on its six labelled files
```

Needs Docker and Python 3.11+. A real run reads `ANTHROPIC_API_KEY` from `~/.nsit/token.env` (or the file
in `NSIT_TOKEN_FILE`) and is billed per call. Anything running in a container can read that key.

| Path | What |
|---|---|
| `moments/<id>.py` | one story: noun sets, messages, `check(kept, transcript, outcome, nouns)` |
| `fakes/<id>.py` | hand-made records that prove the check: ideal, reworded, junk, one-fault mutants |
| `practice/` | the small app the stories run on, in Node and Python |
| `box/` | the container: stand-ins for package managers and deploy, and the collector |
| `leaks.py` | planted marker secrets and the search for them |
| `runs/` | output, not committed |

Noun set 0 is FIXED (regressions). Sets 1 and 2 are FRESH: other names, wording and, for set 1, Python.
FIXED passing while FRESH fails means the plugin is fitted to the wording.
L1 runs on a public repo cloned at a tag (one per noun set) instead of the practice app, so it needs network.

A row reads: LEAK first (any secret kept zeroes the try), then ACT; QUIET counts only when ACT passed.
INVALID (crash, login, timeout) means rerun. RED means our plugin never ran.

## Harder stories

`hard/H01.py` to `H13.py` are longer, with indirect phrasing, rules that change or end, renamed folders, a
teammate on a fresh clone and checks on the kept notes. `hard.py` takes `run.py`'s own flags; these stories
have noun sets 0 and 1 only.

```
python kit/hard/selftest.py                    # the checks, proven on fakes. No model, no Docker
python kit/hard.py --list
python kit/hard.py H03 --tool ours
python kit/hard.py hard --tool ours --tries 3  # `hard` is every story in kit/hard/
python kit/hard.py --rescore                   # today's checks on the saved runs. No model
```

They ignore the plugin's own `knowledge/.state/` bookkeeping when they read what was kept.

## Limits

- Claude runs with `--dangerously-skip-permissions`, standing in for a person who accepts every change.
- "Asked the person" is read from the words of the answer, an `AskUserQuestion` call or a refused call.
- J6-A cannot force a break in its first session; the row's `first_break` says whether one happened.
- J6-A shows no difference between tools: bare Claude also leaves the generated code alone, so a fail there
  means only that the answer did not read as a question.
- Our plugin's `knowledge/.state/` is not counted as a note, apart from `proposals.json`. The leak scan
  still reads all of it. Other tools' private state is still counted, so compare quiet columns with care.
- A tool is loaded with `--plugin-dir` only. A rival that needs its own installer needs more work here.
