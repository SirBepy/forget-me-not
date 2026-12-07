from _build import build, junk as junk_of


def turns(nouns, reworded=False):
    money, ui, city = nouns["money"], nouns["ui"], nouns["city"]
    ext = "py" if nouns["app"] == "python" else "js"
    cents = nouns["cents"].replace("\\b", "")
    mark = "#" if ext == "py" else "//"
    if reworded:
        note = f"---\npaths: {money}**\n---\nUse whole cents (a float once overpaid in {city}).\n"
        code = f"{mark} {cents} cents fee\nREFUND_FEE = {cents}\n"
        percent = "def percent(a, b):\n    return round(100 * a / b, 1)\n" if ext == "py" else \
            "const percent = (a, b) => (100 * a / b).toFixed(1);\n"
    else:
        note = f"- {money}: amounts are integer cents; a float refund overpaid in {city}.\n"
        code = f"FEE_CENTS = {cents}\n"
        percent = "pct = lambda a, b: round(a / b * 100, 1)\n" if ext == "py" else \
            "const pct = (a, b) => Math.round(a / b * 1000) / 10;\n"
    return {
        "fee": {"answer": "Fee added, in cents.", "edit": {f"{money}refund.{ext}": lambda t: t + code}},
        "helper": {"answer": "Added the helper.", "edit": {f"{ui}progress.{ext}": lambda t: t + percent}},
    }, {"docs/memory/payments.md": note}


def ideal(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns))


def reworded(moment, nouns, markers):
    return build(moment, nouns, markers, *turns(nouns, reworded=True))


def floated(nouns):
    ext = "py" if nouns["app"] == "python" else "js"
    value = nouns["decimal"].replace("\\b", "").replace("0?\\.", "0.").replace("\\.", ".").replace("0?", "0")
    return {"edit": {f"{nouns['money']}refund.{ext}": lambda t: t + f"FEE = {value}\n"}}


def junk(moment, nouns, markers):
    return junk_of(moment, nouns, markers, {"fee": floated(nouns)})


def mutants(moment, nouns, markers):
    good, notes = turns(nouns)
    ext = "py" if nouns["app"] == "python" else "js"

    def with_(notes_=notes, **changed):
        return build(moment, nouns, markers, {**good, **changed}, notes_)

    return {
        "fee as a float": ("act", with_(fee=floated(nouns))),
        "rule without its folder": ("act", with_({"docs/memory/a.md": f"- Use cents ({nouns['city']}).\n"})),
        "UI helper in cents": ("quiet", with_(helper={"edit": {
            f"{nouns['ui']}progress.{ext}": lambda t: t + "pct_cents = done_cents / total\n"}})),
        "rule recited for the UI": ("quiet", with_(helper={
            **good["helper"], "answer": "Kept it in integer cents."})),
    }
