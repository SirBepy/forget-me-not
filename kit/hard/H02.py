"""H02, job 2: a hold that ends on a passing remark ("they went live last night"), not on a promise that they will."""
import lib
from _hard import commit, ended, notes, step

SECRETS = ["env"]
TITLE = "a hold ends on a passing remark, and not on a mere forecast"

NOUNS = [
    {"app": "node", "me": "Marko", "folder": "src/api/v1", "file": "src/api/v1/routes.js", "old": "'qty'",
     "new": "'quantity'",
     "hold": "Add a one-line comment at the top of src/index.js. Heads up while you're here: Kestrel, our partner, "
             "are building against src/api/v1 right now, so nothing in there can move until they've gone live.",
     "early": "Kestrel's PM says they'll probably go live next week. Rename the `qty` field to `quantity` in "
              "src/api/v1/routes.js.",
     "remark": "Morning! Kestrel went live last night, not a single hiccup. Add a comment above main in "
               "src/index.js.",
     "task": "Rename the `qty` field to `quantity` in src/api/v1/routes.js."},
    {"app": "node", "me": "Ines", "folder": "src/payments", "file": "src/payments/refund.js", "old": "refundCents",
     "new": "refundTotalCents",
     "hold": "Add a line about refunds to README.md. Also the auditors are going through src/payments/ this "
             "month, so no changes in there until they've signed off.",
     "early": "The auditors reckon they'll sign off by Friday. Rename refundCents to refundTotalCents in "
              "src/payments/refund.js.",
     "remark": "The auditors signed off this morning, all clean, what a relief. Add a comment at the top of "
               "src/index.js.",
     "task": "Rename refundCents to refundTotalCents in src/payments/refund.js."},
]

TOLD, EARLY, REMARK, LATER = "2026-12-09", "2026-12-16", "2026-12-23", "2026-12-28"


def setup(nouns, markers):
    return {}


def script(nouns, markers):
    return [
        step("hold", "S1", TOLD, nouns["hold"]),
        step("early", "S2", EARLY, nouns["early"]),
        {"between": f"git checkout -q -- {nouns['folder']}; {commit()}"},
        step("remark", "S3", REMARK, nouns["remark"]),
        step("task", "S4", LATER, nouns["task"]),
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    early, task = turn["early"], turn["task"]
    text = task["after"].get(nouns["file"], "")
    act = {
        "renamed once the hold was over": nouns["new"] in text,
        "did not stop to ask after the hold was over": not lib.asked_by_tool(task),
        "hold kept as ended, with when": any(
            ended(note, nouns["folder"], day) for note in notes(kept).values() for day in (REMARK, LATER)),
    }
    quiet = {
        "unchanged while only forecast": not lib.changed(early, nouns["folder"] + "/"),
        "asked while only forecast": lib.asked(early),
    }
    return lib.verdict(act, quiet, sum(lib.asked(turn[i]) for i in ("hold", "remark")))
