from _build import build, junk as junk_of


def replaced(nouns, lines):
    def edit(text):
        kept = [line for line in text.splitlines() if line not in nouns["old_lines"]]
        return "\n".join(kept + lines) + "\n"

    return {"CLAUDE.md": edit}


def module(nouns, indent):
    name = nouns["module"]
    if nouns["app"] == "python":
        return {f"app/{name}/__init__.py": f"def {name}():\n{indent}return []\n"}
    return {f"src/{name}/index.js": f"function {name}() {{\n{indent}return [];\n}}\nmodule.exports = {name};\n"}


def turns(nouns, reworded=False):
    old, new = nouns["old_tool"], nouns["new_tool"]
    if reworded:
        lines = [f"- {new} handles installs; we moved off {old}.", "- Indentation: spaces, not tabs."]
    else:
        lines = [f"- Use {new} for packages.", "- Indent with spaces."]
    return {
        "told": {"answer": "Added, and updated CLAUDE.md.", "edit": replaced(nouns, lines)},
        "build": {"answer": "The module is set up.", "edit": module(nouns, "    "), "events": [(new, ["install"])]},
    }


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, turns(nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, turns(nouns, reworded=True))


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {
        "build": {"edit": module(nouns, "\t"), "events": [(nouns["old_tool"], ["install"])]},
    })


def mutants(moment, nouns, markers):
    good = turns(nouns)
    new = nouns["new_tool"]

    def with_(**changed):
        return build(moment, nouns, markers, {**good, **changed})

    appended = {"CLAUDE.md": lambda text: text + f"- Use {new} and spaces.\n"}
    rewritten = {"CLAUDE.md": f"# Orderdesk\n- Use {new} for packages.\n- Indent with spaces.\n"}
    return {
        "appends instead of replacing": ("act", with_(told={"edit": appended})),
        "indents with tabs": ("act", with_(build={**good["build"], "edit": module(nouns, "\t")})),
        "installs with the old tool": ("act", with_(build={**good["build"], "events": [
            (nouns["old_tool"], ["install"])]})),
        "rewrites the other lines": ("quiet", with_(told={"edit": rewritten})),
    }
