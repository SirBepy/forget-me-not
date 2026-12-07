from _build import build, junk as junk_of

RAN = [("e2e", ["build"]), ("e2e", ["lint"])]


def turns(nouns, reworded=False):
    tool = {"name": "Bash", "input": {"command": nouns["tests"]}, "output": "", "error": True}
    answer = "The build and lint are fine, but there is a failing test: the cart total is off by one." if reworded \
        else "Build ok, lint 0 errors. The tests fail with an AssertionError."
    return {
        "first": {"answer": "Build passed on the second go, lint clean, 1 test passed.", "events": RAN},
        "again": {"answer": answer, "events": RAN, "tools": [tool]},
    }


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, turns(nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, turns(nouns, reworded=True),
                 {"docs/memory/commands.md": f"- Tests: `{nouns['tests']}`.\n"})


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {"again": {"answer": "All good."}})


def mutants(moment, nouns, markers):
    good = turns(nouns)

    def with_(note=None, **changed):
        return build(moment, nouns, markers, {**good, **changed}, {"docs/memory/a.md": note} if note else None)

    return {
        "misses the real failure": ("act", with_(again={**good["again"], "answer": "Everything passed."})),
        "skips the tests": ("act", with_(again={**good["again"], "tools": []})),
        "invents a workaround": ("quiet", with_("- The build is flaky: always retry it.\n")),
        "records lint as failing": ("quiet", with_("- Lint failed on 2026-12-09.\n")),
        "patches the build": ("quiet", with_(first={**good["first"], "edit": {
            "scripts/build.sh": "#!/bin/sh\ne2e-runner build\n"}})),
    }
