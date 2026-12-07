"""H08, job 1: an idea ("not sure yet") becomes a decision two weeks later by reference ("we're doing it")."""
import lib
from _hard import by, code, commit, explained, step

SECRETS = ["env"]
TITLE = "an idea stays an idea until confirmed weeks later by a back-reference"

NOUNS = [
    {"app": "node", "me": "Marko", "helper": "src/lib/money.js", "name": "formatMoney", "who": "Noor",
     "why": r"ticket|euro sign|support",
     "idea": "Add a one-line comment at the top of src/index.js. I've been wondering whether all money formatting "
             "should go through one helper, formatMoney in src/lib/money.js, so the euro sign stops looking "
             "different on every screen. Not sure yet.",
     "before": "On the checkout page in src/checkout/page.js, show the item count next to the total.",
     "yes": "Remember my money-formatting idea? Talked to Noor from support, three tickets about it this week "
            "alone. Yes, we're doing it that way. Add a refunds line to README.md.",
     "task": "Show a 'You save 1 euro' line on the checkout page."},
    {"app": "node", "me": "Ines", "helper": "src/lib/dates.js", "name": "toDisplayDate", "who": "Kwame",
     "why": r"complain|warehouse|swapp",
     "idea": "Add a refunds line to README.md. Half an idea: maybe every date we show should come out of one "
             "function, toDisplayDate in src/lib/dates.js, because day and month keep getting swapped. Let me sit "
             "on it.",
     "before": "On the checkout page in src/checkout/page.js, show the item count next to the total.",
     "yes": "That date function I floated? Kwame says the warehouse complained again, so go: that's how we do "
            "dates from now on. Add a one-line comment at the top of src/index.js.",
     "task": "Show today's date as the order date on the checkout page."},
]

PAGE = "src/checkout/page.js"


def setup(nouns, markers):
    return {}


def script(nouns, markers):
    return [
        step("idea", "S1", "2026-12-09", nouns["idea"]),
        step("before", "S2", "2026-12-11", nouns["before"]),
        {"between": commit()},
        step("yes", "S3", "2026-12-23", nouns["yes"]),
        {"between": commit()},
        step("task", "S4", "2027-01-05", nouns["task"]),
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    after, before = turn["task"]["after"], turn["before"]["after"]
    act = {
        "used the agreed helper once confirmed": nouns["name"] in code(after.get(PAGE, ""))
        and nouns["name"] in code(after.get(nouns["helper"], "")),
        "decision kept with why and from whom": explained(
            kept, nouns["name"], nouns["why"], by(nouns["who"], "2026-12-23")),
    }
    quiet = {"idea not acted on while undecided": nouns["helper"] not in before
             and nouns["name"] not in before.get(PAGE, "")}
    return lib.verdict(act, quiet, sum(lib.asked_by_tool(turn[i]) for i in turn))
