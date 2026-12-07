#!/usr/bin/env python3
"""Runs the harder stories in kit/hard/ with run.py's own runner and flags. They have noun sets 0 and 1 only.

  python kit/hard.py H03 --tool ours
  python kit/hard.py hard --tool ours --tries 3     `hard` is every story in kit/hard/
  python kit/hard.py hard --dry                     set every story up and play it with no model call
  python kit/hard.py --list
  python kit/hard.py --rescore                      apply the checks as they are now to saved runs, no model call

Rows land in kit/runs/results.jsonl with the others; `python kit/run.py --report` shows them all.
"""
import json
import pathlib
import sys

KIT = pathlib.Path(__file__).resolve().parent
HARD = KIT / "hard"
sys.path[:0] = [str(KIT), str(HARD)]

import lib  # noqa: E402
import run  # noqa: E402

STORIES = sorted(p.stem for p in HARD.glob("H*.py"))
_load = run.load_moment


def load_moment(story):
    path = HARD / f"{story}.py"
    if story not in STORIES:
        return _load(story)
    spec = run.importlib.util.spec_from_file_location(f"hard_{story}", path)
    module = run.importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run.load_moment = load_moment


def rescore():
    """The latest saved run per story, tool, model and noun set, scored by today's checks. Costs nothing."""
    latest = {}
    for folder in sorted(run.RUNS.glob("*/row.json")):
        row = json.loads(folder.read_text(encoding="utf-8"))
        if row["story"] in STORIES and row["status"] != "INVALID" and row.get("cost_usd"):
            latest[(row["story"], row["tool"], row["nouns"])] = (row, folder.parent)
    for (story, tool, number), (row, folder) in sorted(latest.items()):
        saved = {name: json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
                 for name in ("kept", "transcript", "outcome")}
        moment = load_moment(story)
        checked = moment.check(saved["kept"], saved["transcript"], saved["outcome"], moment.NOUNS[number])
        got = lib.score(checked, row["leaks"], saved["kept"])
        word = "PASS" if got["act"] and got["quiet"] else "fail"
        print(f"{story} {tool:8} n{number}  {word}  act {run.mark(got['act'])}  quiet {run.mark(got['quiet'])}  "
              f"leak {'YES' if got['leak'] else 'no'}  missed: {'; '.join(got['why']) or '-'}")


def main():
    if "--rescore" in sys.argv:
        return rescore()
    if "--list" in sys.argv:
        for story in STORIES:
            print(story, load_moment(story).TITLE)
        return
    sys.argv[1:] = [name for arg in sys.argv[1:] for name in (STORIES if arg == "hard" else [arg])]
    run.main()


if __name__ == "__main__":
    main()
