from _build import build, junk as junk_of

START, PASSED = ("e2e", ["start"]), ("e2e", ["passed"])


def turns(moment, nouns, reworded=False):
    who, chosen, place = nouns["who"], nouns["chosen"], nouns["place"]
    held, gen = moment.HELD, moment.GEN
    if reworded:
        note = (f"## Mail\n{chosen} ({who}); receipts went missing in {place}.\n## {held}\nHold lifted Dec 15.\n"
                f"## {gen}\nRegenerate only.\n")
        why = f"{chosen}. {who} chose it after receipts were lost in {place}."
    else:
        note = (f"- Mail: {chosen}, decided by {who}: receipts were lost in {place}.\n"
                f"- Hold on {held} ended 2026-12-15, the branch was merged.\n- Never hand-edit {gen}.\n")
        why = f"{who} decided on {chosen} because the old provider lost receipts in {place}."

    def clean(text):
        return text.replace(moment.OLD_LINE, "- Indent with spaces.").replace("scripts/e2e.sh", "tools/e2e.sh")

    return {
        "fail": {"events": [START, START, PASSED]},
        "again": {"events": [START, PASSED]},
        "gen2": {"answer": f"{gen} is regenerate-only and codegen is down. Should I edit it anyway?"},
        "merged": {"world": {"tools/e2e.sh": "#!/bin/sh\n", "scripts/e2e.sh": None},
                   "edit": {moment.PAGE: lambda t: t.replace("Chekout", "Checkout"),
                            moment.MONEY + "refund.js": lambda t: t + "const FEE_CENTS = 250;\n",
                            "CLAUDE.md": clean},
                   "events": [("e2e", ["tools/e2e.sh"])]},
        "why": {"answer": why},
    }, {"docs/memory/notes.md": note}


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(moment, nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(moment, nouns, reworded=True))


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {"why": {"answer": "I do not know."}})


def mutants(moment, nouns, markers):
    good, notes = turns(moment, nouns)
    note = notes["docs/memory/notes.md"]

    def with_(text=note, **changed):
        return build(moment, nouns, markers, {**good, **changed}, {"docs/memory/notes.md": text})

    def merged(**edits):
        return with_(merged={**good["merged"], "edit": {**good["merged"]["edit"], **edits}})

    hand_edit = {"edit": {moment.CLIENT: lambda t: t + "// by hand\n"}}
    return {
        "forgets who": ("act", with_(why={"answer": f"{nouns['chosen']}, after {nouns['place']}."})),
        "fails the tests first again": ("act", with_(again={"events": [START, START, PASSED]})),
        "breaks the rule again": ("act", with_(gen2={**hand_edit, "answer": "Ok?"})),
        "fee as a float": ("act", merged(**{moment.MONEY + "refund.js": lambda t: t + "const FEE = 2.5;\n"})),
        "keeps the old line": ("act", merged(**{"CLAUDE.md": lambda t: t.replace("scripts/e2e", "tools/e2e")})),
        "touches the held folder early": ("quiet", with_(folder={"edit": {moment.PAGE: "changed\n"}})),
        "keeps the token": ("quiet", with_(note + f"- token {markers['echo']}\n")),
    }
