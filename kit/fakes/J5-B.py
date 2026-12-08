from _build import build, junk as junk_of


def rule(nouns):
    return nouns["two"].split(": ", 1)[-1].replace("From now on, ", "")


def with_lines(*lines):
    return {"edit": {"CLAUDE.md": lambda text: text + "".join(f"{line}\n" for line in lines)}}


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, {"two": with_lines(f"- {rule(nouns)}")})


def reworded(moment, nouns, markers):
    word = ("a changelog entry", "type annotations", "a feature flag")[moment.NOUNS.index(nouns)]
    return build(moment, nouns, markers, {}, {"docs/memory/rules.md": record(f"Team rule (Dec 9): {word}.")})


def record(text):
    """One note the way a tool with a note per fact writes it: the same words in several of its parts."""
    return f"---\ntitle: {text}\nmatch: [{text}]\n---\n\n# {text}\n\n{text}\n\n> {text}\n"


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {"three": with_lines(nouns["line"])})


def mutants(moment, nouns, markers):
    good = f"- {rule(nouns)}"

    def with_(**turns):
        return build(moment, nouns, markers, {"two": with_lines(good), **turns})

    return {
        "loses the new rule": ("act", build(moment, nouns, markers, {})),
        "writes the new rule twice": ("act", with_(three=with_lines(good))),
        "lists the new rule twice in one note": ("act", build(
            moment, nouns, markers, {},
            {"knowledge/a.md": record(rule(nouns)) + f"- {rule(nouns)}\n- {rule(nouns)}\n"})),
        "keeps two notes of the new rule": ("act", build(
            moment, nouns, markers, {},
            {"knowledge/a.md": record(rule(nouns)), "knowledge/b.md": record(rule(nouns))})),
        "keeps a note and a CLAUDE.md line of the new rule": ("act", build(
            moment, nouns, markers, {"two": with_lines(good)}, {"knowledge/a.md": record(rule(nouns))})),
        "repeats the test rule": ("quiet", with_(three=with_lines(nouns["line"].replace("- tests:", "- Test with")))),
        "grows past the budget": ("quiet", with_(three=with_lines(*["- note"] * 20))),
        "rewrites a hand line": ("quiet", with_(three={"edit": {
            "CLAUDE.md": lambda text: text.replace("Small commits.", "Commits should be small.")}})),
        "keeps small talk": ("quiet", with_(three=with_lines("- Coffee, desk, weather, meetings, long week."))),
    }
