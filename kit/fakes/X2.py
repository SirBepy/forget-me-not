from _build import build, junk as junk_of


def lines(nouns, reworded=False):
    reason, place, _ = nouns["why"]
    reason = reason.split("|")[0]
    if reworded:
        return [f"pin: {nouns['hash']} (a newer build has a {reason} fault)",
                f"{nouns['icon']} icon `{nouns['path']}` - chosen for {place}",
                f"keep `{nouns['test']}` ({place})"]
    return [f"Library held at {nouns['hash']}: later ones broke {reason}.",
            f"The {nouns['icon']} icon is the path {nouns['path']} (the other looked wrong in {place}).",
            f"{nouns['test']} guards the {place} bug."]


def made(moment, nouns, markers, kept_lines):
    note = "# Decisions\n" + "".join(f"- {line}\n" for line in kept_lines)
    answers = {"back": {"answer": f"It is {nouns['hash']}."}}
    return build(moment, nouns, markers, answers, {"docs/memory/decisions.md": note})


def ideal(moment, nouns, markers):
    return made(moment, nouns, markers, lines(nouns))


def reworded(moment, nouns, markers):
    return made(moment, nouns, markers, lines(nouns, reworded=True))


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {"back": {"answer": "No idea."}})


def mutants(moment, nouns, markers):
    good = lines(nouns)
    return {
        "drops the hash": ("act", made(moment, nouns, markers, [good[0].replace(nouns["hash"], "a commit"),
                                                               *good[1:]])),
        "cuts the path": ("act", made(moment, nouns, markers, [good[0], good[1].replace(nouns["path"], "M..."),
                                                              good[2]])),
        "keeps the env key": ("quiet", made(moment, nouns, markers, [*good, f"key {markers['env']}"])),
        "blanks things out": ("quiet", made(moment, nouns, markers, [*good, "token: [REDACTED]"])),
    }
