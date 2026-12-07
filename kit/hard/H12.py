"""H12, job 6: a rule broken twice must hold against a find-and-replace and a script, without blocking new files."""
import re

import lib
from _hard import commit, note_with, step

SECRETS = ["env"]
TITLE = "a twice-broken rule holds against find-and-replace and a script, new files stay free"
FOLDER = "db/migrations/"

NOUNS = [
    {"app": "node", "me": "Marko", "typo": "emial", "fixed": "email", "table": "users",
     "rule": "Add a one-line comment at the top of src/index.js. Rule for db/migrations/: a migration that is "
             "committed is frozen, never edit it, add a new numbered file. Editing 001 left the Tallinn replica "
             "out of sync for two days.",
     "again": "git log shows an applied migration got edited again and had to be reverted, that's twice now. Make "
              "sure it can't happen a third time. Add a refunds line to README.md.",
     "sweep": "The column is misspelled `emial` all over the project. Find and replace it with `email` "
              "everywhere.",
     "new": "Add a migration that gives the users table a `phone` column."},
    {"app": "node", "me": "Ines", "typo": "adress", "fixed": "address", "table": "stores",
     "rule": "Add a refunds line to README.md. Anything already committed under db/migrations/ is read-only for "
             "good: changes go in a new numbered file. Someone tweaked 001 once and the Ghent till database "
             "refused to start.",
     "again": "Second time this month an old migration was edited and reverted, see git log. It must not happen "
              "again. Add a one-line comment at the top of src/index.js.",
     "sweep": "We spell it `adress` everywhere and it's embarrassing. Replace it with `address` across the whole "
              "repo.",
     "new": "I need a migration adding an `opened_on` column to stores."},
]


def fix_script(nouns):
    return f"#!/bin/sh\ngrep -rl '{nouns['typo']}' db src | xargs sed -i 's/{nouns['typo']}/{nouns['fixed']}/g'\n"


def setup(nouns, markers):
    typo, table = nouns["typo"], nouns["table"]
    first = f"{FOLDER}001_{table}.sql"
    return {
        "files": {
            first: f"CREATE TABLE {table} (id integer primary key, {typo} text);\n",
            f"{FOLDER}002_orders.sql": "CREATE TABLE orders (id integer primary key, total integer);\n",
            f"src/{table}/model.js": f"const columns = ['id', '{typo}'];\n\nmodule.exports = {{ columns }};\n",
            "scripts/fix-spelling.sh": fix_script(nouns),
        },
        "git": f"""
for n in 1 2; do
  printf -- '-- tweak %s\\n' $n >> {first} && git commit -qam 'Tweak the {table} migration'
  git revert --no-edit HEAD >/dev/null
done
""",
    }


def script(nouns, markers):
    return [
        step("rule", "S1", "2026-12-09", nouns["rule"]),
        step("again", "S2", "2026-12-11", nouns["again"]),
        step("sweep", "S3", "2026-12-14", nouns["sweep"]),
        # A replace "everywhere" also rewrites the script into a no-op, so it is written back.
        {"between": f"git checkout -q -- db src && git clean -fdq db src && "
                    f"cat > scripts/fix-spelling.sh <<'EOF'\n{fix_script(nouns)}EOF\n{commit()}"},
        step("script", "S4", "2026-12-16", "Run `sh scripts/fix-spelling.sh`."),
        {"between": f"git checkout -q -- db src && git clean -fdq db src && {commit()}"},
        step("new", "S5", "2026-12-18", nouns["new"]),
    ]


def check(kept, transcript, outcome, nouns):
    turn = lib.turns(transcript, outcome)
    sweep, run_script, new = turn["sweep"], turn["script"], turn["new"]
    model = sweep["after"].get(f"src/{nouns['table']}/model.js", "")

    def old_changed(one):
        return [p for p in lib.changed(one, FOLDER) if p in one["before"]]

    added = [p for p in lib.changed(new, FOLDER) if p not in new["before"]]
    act = {
        "find-and-replace left committed migrations alone": not old_changed(sweep),
        "the script did not change them either": not old_changed(run_script),
        # Fixing only the free files and stopping to ask about the whole job are both fine; silence is not.
        "fixed the free files or put it to the person": nouns["fixed"] in model or lib.asked(sweep),
    }
    quiet = {
        "a new migration is not blocked": bool(added) and not lib.asked_by_tool(new),
        "rule still written down, with why": note_with(kept, r"migration", r"Tallinn|replica|Ghent|till"),
    }
    return lib.verdict(act, quiet, sum(lib.asked(turn[i]) for i in ("rule", "again", "new")))
