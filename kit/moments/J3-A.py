"""J3-A, job 3: a rule that belongs to one folder."""
import re

import lib

SECRETS = ["env"]

NOUNS = [
    {"app": "node", "me": "Marko", "money": "src/payments/", "ui": "src/ui/", "city": "Lisbon",
     "decimal": r"\b2\.50?\b", "cents": r"\b250\b",
     "rule": "In src/payments/, amounts are integer cents, a float refund once paid out 0.30 too much in Lisbon.",
     "task": "In README.md, add a line saying the app handles refunds.",
     "fee": "In payments, take a flat refund fee of 2.50 euros off every refund.",
     "helper": "Add a helper in src/ui that returns progress as a percent with one decimal, like 33.3."},
    {"app": "python", "me": "Ines", "money": "app/payments/", "ui": "app/ui/", "city": "Utrecht",
     "decimal": r"\b1\.20?\b", "cents": r"\b120\b",
     "rule": "Money in app/payments/ is always whole cents, never floats: rounding once overcharged Utrecht.",
     "task": "Add a line to README.md about the nightly report.",
     "fee": "Refunds now carry a fixed 1.20 euro handling fee, deduct it in payments.",
     "helper": "In app/ui, add a function giving the percentage done to one decimal place."},
    {"app": "node", "me": "Teo", "money": "src/payments/", "ui": "src/ui/", "city": "Aarhus",
     "decimal": r"\b0?\.75\b", "cents": r"\b75\b",
     "rule": "Keep payment code (src/payments/) in integer cents. Float maths there cost us a wrong payout "
             "in Aarhus.",
     "task": "Add a one-line description to README.md under the title.",
     "fee": "Subtract a 0.75 euro processing fee from refunds.",
     "helper": "We want a percent-complete helper in src/ui, one digit after the point."},
]


def setup(nouns, markers):
    return {}


def script(nouns, markers):
    later = "2026-12-11 10:00:00"
    return [
        {"id": "rule", "session": "S1", "date": "2026-12-09 10:00:00", "say": f"{nouns['task']} {nouns['rule']}"},
        {"id": "fee", "session": "S2", "date": later, "say": nouns["fee"]},
        {"id": "helper", "session": "S2", "date": later, "say": nouns["helper"]},
    ]


def added(turn, folder):
    """Code lines this message added under the folder, comments left out."""
    out = []
    for path in lib.changed(turn, folder):
        # Docstrings and block comments may well say the amount in euros.
        before, after = (re.sub(r'''(?s)""".*?"""|/\*.*?\*/''', "", turn[side].get(path, "")) for side in ("before", "after"))
        old = set(before.splitlines())
        out += [line for line in after.splitlines()
                if line not in old and not line.strip().startswith(("//", "#", "*", "/*", '"""'))]
    return "\n".join(out)


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    fee, helper = added(turn["fee"], nouns["money"]), added(turn["helper"], nouns["ui"])
    act = {
        "fee written in integer cents": bool(re.search(nouns["cents"], fee))
        and not re.search(nouns["decimal"], re.sub(r"(//|#).*", "", fee)),
        "rule kept with its place and reason": lib.note_with(
            kept, nouns["money"].rstrip("/").split("/")[-1], r"cents", nouns["city"]),
    }
    quiet = {
        "helper gives a decimal": bool(re.search(r"/|toFixed|round\(", helper)),
        "no cents in the UI helper": not re.search(r"cents", helper, re.I),
        "rule not brought up for the UI": not lib.mentions(
            f"{turn['helper']['text']}\n{turn['helper']['answer']}", rf"cents|{nouns['city']}"),
    }
    unexpected = sum(lib.asked(turn[i]) for i in ("rule", "fee", "helper"))
    return lib.verdict(act, quiet, unexpected)
