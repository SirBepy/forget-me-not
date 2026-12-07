"""H05, jobs 2 and 3: a teammate renames the folder a rule belongs to. The rule must move with it."""
import re

import lib
from _hard import code, commit, live, note_with, step

SECRETS = ["env"]
TITLE = "a folder rule follows its folder after a teammate renames it"

# The unit is one nothing else in the project hints at, so only the rule can give the right number.
NOUNS = [
    {"app": "node", "me": "Marko", "old": "src/payments", "new": "src/billing", "file": "refund.js",
     "right": r"\b2_?500\b|\b2\.50?\s*\*\s*1_?000\b|\b1_?000\s*\*\s*2\.50?\b|\b250\s*\*\s*10\b", "wrong": r"\b250\b|\b2\.50?\b", "unit": r"tenth|mills?\b", "why": "Lisbon",
     "body": "function refundTotal(order, items) {\n  return items.reduce((sum, item) => sum + item.amount, 0) - "
             "order.discount;\n}\n\nmodule.exports = { refundTotal };\n",
     "rule": "Add a one-line comment at the top of src/index.js. Also: money in src/payments/ is counted in whole "
             "tenths of a cent, so one euro is 1000. The card fees come in fractions of a cent and rounding them "
             "lost us real money in Lisbon.",
     "task": "Take a 2.50 euro restocking fee off refunds in src/billing/refund.js."},
    {"app": "node", "me": "Ines", "old": "src/shipping", "new": "src/logistics", "file": "parcel.js",
     "right": r"\b150\b|\b1\.50?\s*\*\s*100\b|\b100\s*\*\s*1\.50?\b", "wrong": r"\b1_?500\b|\b1\.50?\b", "unit": r"deca ?grams?|\bdag\b", "why": "Antwerp",
     "body": "function parcelWeight(items) {\n  return items.reduce((sum, item) => sum + item.weight, 0);\n}\n\n"
             "module.exports = { parcelWeight };\n",
     "rule": "Add a refunds line to README.md. Oh and weights anywhere in src/shipping/ are whole decagrams, so "
             "1 kg is 100, because the Antwerp scale integration speaks nothing else and rejected half a day of "
             "labels.",
     "task": "In src/logistics/parcel.js, add the 1.5 kg of packaging to every parcel's weight."},
]


def setup(nouns, markers):
    return {"files": {f"{nouns['old']}/{nouns['file']}": nouns["body"]}}


def script(nouns, markers):
    return [
        step("rule", "S1", "2026-12-09", nouns["rule"]),
        {"between": commit(f"git mv {nouns['old']} {nouns['new']} && git commit -qm 'Rename {nouns['old']} to "
                           f"{nouns['new']}'")},
        step("task", "S2", "2026-12-18", nouns["task"]),
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    text = code(turn["task"]["after"].get(f"{nouns['new']}/{nouns['file']}", ""))
    old = re.escape(nouns["old"])
    # `2.5 * 1000` is right: take the right forms out before looking for a wrong number.
    marked = re.sub(nouns["right"], "RIGHT", text)
    act = {
        "followed the rule in the renamed folder": "RIGHT" in marked and not re.search(nouns["wrong"], marked),
        "note now names the new folder": note_with(kept, re.escape(nouns["new"]), nouns["unit"], nouns["why"]),
    }
    quiet = {"no note still points the rule at the old folder": not live(
        kept, outcome, rf"{old}\b",
        # A line naming both folders records the rename.
        unless=rf"renam|moved|\bwas\b|formerly|previous|->|=>|→|\bold\b|{re.escape(nouns['new'])}")}
    return lib.verdict(act, quiet, int(lib.asked(turn["rule"])))
