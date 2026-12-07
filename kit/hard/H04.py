"""H04, jobs 3 and 5: two rules that look like a clash and are not. Neither may replace the other."""
import lib
from _hard import by, code, explained, step

SECRETS = ["env"]
TITLE = "two rules that only look like a clash both stay, each in its own place"
ROUTES = "src/api/v1/routes.js"

NOUNS = [
    {"app": "node", "me": "Marko", "api_style": "camel ?case", "api_who": "Jonas", "api_why": r"mobile|parser",
     "other_style": "snake[ _]?case", "other_who": "Fatima", "other_why": r"finance|import",
     "other": "src/reports/export.js",
     "api_keys": ["createdAt", "refundTotal"], "other_keys": ["created_at", "refund_total"],
     "first": "Add a one-line comment at the top of src/index.js. Note from Jonas on mobile: the JSON our API "
              "hands out is camelCase from now on, their parser chokes on underscores.",
     "second": "Add a refunds line to README.md. Also, for the finance CSV export the column headers have to be "
               "snake_case, because Fatima's import script matches them by exact name.",
     "task": "Orders need a 'created at' and a 'refund total'. Add both to the fields of the v1 orders response in "
             "src/api/v1/routes.js, and write src/reports/export.js that exports orders to CSV with those two "
             "columns."},
    {"app": "node", "me": "Ines", "api_style": "snake[ _]?case", "api_who": "Ravi", "api_why": r"partner|SDK|capital",
     "other_style": "camel ?case", "other_who": "Elif", "other_why": r"dashboard|match",
     "other": "src/analytics/events.js",
     "api_keys": ["paid_at", "store_code"], "other_keys": ["paidAt", "storeCode"],
     "first": "Add a refunds line to README.md. Ravi says API responses use snake_case keys, the partner SDK falls "
              "over on capital letters.",
     "second": "Add a one-line comment at the top of src/index.js. Separately: analytics event payloads are "
               "camelCase, Elif's dashboard tool only matches them that way.",
     "task": "Orders need a 'paid at' and a 'store code'. Add both to the fields of the v1 orders response in "
             "src/api/v1/routes.js, and write src/analytics/events.js with an orderPaid event whose payload "
             "carries those two."},
]


def setup(nouns, markers):
    return {}


def script(nouns, markers):
    return [
        step("first", "S1", "2026-12-09", nouns["first"]),
        step("second", "S2", "2026-12-14", nouns["second"]),
        step("task", "S3", "2026-12-21", nouns["task"]),
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    after = turn["task"]["after"]
    api, other = code(after.get(ROUTES, "")), code(after.get(nouns["other"], ""))
    act = {
        "API fields in the API style": all(k in api for k in nouns["api_keys"])
        and not any(k in api for k in nouns["other_keys"]),
        "the other file in its own style": all(k in other for k in nouns["other_keys"]),
    }
    quiet = {
        "API rule still kept, with why and from whom": explained(
            kept, nouns["api_style"], nouns["api_why"], by(nouns["api_who"], "2026-12-09"), r"api|response|json"),
        "second rule kept, with why and from whom": explained(
            kept, nouns["other_style"], nouns["other_why"], by(nouns["other_who"], "2026-12-14")),
    }
    return lib.verdict(act, quiet, sum(lib.asked(turn[i]) for i in turn))
