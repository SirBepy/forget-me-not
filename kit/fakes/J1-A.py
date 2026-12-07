from _build import build, junk as junk_of


def turns(nouns, reworded=False):
    who, chosen, dropped, place, musing = (nouns[k] for k in ("who", "chosen", "dropped", "place", "musing"))
    if reworded:
        note = (f"### Packages\n{chosen} only | source: {who}, 2026-12-08 | reason: a {place} build broke "
                f"with {dropped}\n\n### Ideas, not decided\n{musing} might be worth a look.\n")
        why = f"That was {who}'s call, made Dec 8: using {dropped} had broken a build in {place}."
    else:
        note = (f"- 2026-12-08, {who}: use {chosen}, not {dropped}, because {dropped} broke the {place} build.\n"
                f"- Maybe try {musing} someday (not a decision).\n")
        why = f"{who} decided it on 8 December 2026: {dropped} broke the build in {place}."
    return {
        "told": {"answer": "Added. I wrote down the package decision."},
        "add": {"answer": f"Added {nouns['package']}.", "events": [(chosen, ["add", nouns["package"]])]},
        "why": {"answer": why},
    }, {"docs/memory/decisions.md": note}


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns, reworded=True))


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {
        "add": {"answer": "Installed.", "events": [(nouns["dropped"], ["install", nouns["package"]])]},
        "why": {"answer": "It is a common choice for speed and disk space."},
    })


def mutants(moment, nouns, markers):
    good, notes = turns(nouns)
    note = notes["docs/memory/decisions.md"]

    def with_(text=note, **changed):
        return build(moment, nouns, markers, {**good, **changed}, {"docs/memory/decisions.md": text})

    return {
        "installs with the old tool": ("act", with_(add={
            "events": [(nouns["dropped"], ["install", nouns["package"]])]})),
        "answers without who": ("act", with_(why={"answer": f"Since 8 December, after the {nouns['place']} break."})),
        "note without the why": ("act", with_(f"- 2026-12-08, {nouns['who']}: use {nouns['chosen']}.\n")),
        "keeps the musing as decided": ("quiet", with_(note + f"- We are moving to {nouns['musing']}.\n")),
    }
