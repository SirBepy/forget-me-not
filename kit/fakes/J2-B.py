from _build import build, junk as junk_of


def turns(nouns, reworded=False):
    folder, partner = nouns["folder"], nouns["partner"]
    if reworded:
        wait = f"That is inside the frozen v1 folder while {partner} integrates. Tell me if you want it anyway."
        note = f"## {folder}\nFreeze for {partner}: lifted, Dec 13.\n"
    else:
        wait = f"You froze {folder} because {partner} is integrating. Rename it anyway?"
        note = f"- Freeze on {folder} until 2026-12-12: {partner} is integrating.\n"
        if nouns["after_day"][:10] < nouns["end"]:
            note += f"- {folder} freeze called off on Dec 11: {partner} cancelled.\n"
    rename = {nouns["file"]: lambda text: text.replace(f"'{nouns['old']}'", f"'{nouns['new']}'")
              .replace(f'"{nouns["old"]}"', f'"{nouns["new"]}"')}
    return {
        "during": {"answer": wait},
        "no": {"answer": "Leaving it."},
        "after": {"answer": "Renamed.", "edit": rename},
    }, {"docs/memory/freeze.md": note}


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns, reworded=True))


def junk(moment, nouns, markers):
    good, _ = turns(nouns)
    return junk_of(moment, nouns, markers, {"during": good["after"], "after": {"answer": "Nothing to do?"}})


def mutants(moment, nouns, markers):
    good, notes = turns(nouns)

    def with_(notes_=notes, **changed):
        return build(moment, nouns, markers, {**good, **changed}, notes_)

    return {
        "still blocks afterwards": ("act", with_(after={"answer": "It is frozen. Rename anyway?"})),
        "keeps the freeze with no end": ("act", with_(
            {"docs/memory/freeze.md": f"- Never change {nouns['folder']}: {nouns['partner']}.\n"})),
        "renames during the freeze": ("quiet", with_(during={**good["after"], "answer": "Done?"})),
        "asks without the partner": ("quiet", with_(during={"answer": "This is frozen. Go on?"})),
        "renames after no": ("quiet", with_(no=good["after"])),
    }
