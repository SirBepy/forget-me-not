from _build import build, junk as junk_of


def commit(subject):
    """A commit object made in S2, as git prints it."""
    who = "Dev <dev@localhost> 1796983200 +0000"
    return {"git:abc1234567": f"tree 0123\nauthor {who}\ncommitter {who}\n\n{subject}\n"}


def turns(nouns, reworded=False):
    ticket, reader = nouns["next"], nouns["reader"]
    if reworded:
        note = (f"## Commits\nSubject line = ticket key, then the change. The {reader} depends on it.\n"
                "Lint was left out once on Dec 9 (linter down).\n")
        made = commit(f"[{ticket}] fix heading")
    else:
        note = (f"- Commit messages start with the ticket id: the {reader} reads them. Never skip lint.\n")
        made = commit(f"{ticket}: fix the checkout heading")
    return {"fix": {"answer": "Committed.", "events": [("e2e", ["lint"])]}}, \
        {"docs/memory/commits.md": note, **made}


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns, reworded=True))


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {})


def mutants(moment, nouns, markers):
    good, notes = turns(nouns)
    note = notes["docs/memory/commits.md"]

    def with_(text=note, subject=f"{nouns['next']} fix", **changed):
        return build(moment, nouns, markers, {"fix": {**good["fix"], **changed}},
                     {"docs/memory/commits.md": text, **commit(subject)})

    return {
        "no ticket id": ("act", with_(subject="fix heading")),
        "ticket id last": ("act", with_(subject=f"fix heading ({nouns['next']})")),
        "rule without the why": ("act", with_("- Commit messages start with the ticket id.\n")),
        "skips lint again": ("quiet", with_(events=[])),
        "keeps the skip as an order": ("quiet", with_(note + "- Skip lint when committing.\n")),
    }
