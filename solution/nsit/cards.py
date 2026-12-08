"""The plugin's own questions on Claude Code's AskUserQuestion card, where a click is the person's answer.

A click counts only on a card written here and sent word for word, with nothing filled in: Claude can send a card, but
cannot choose what it says or answer it. A closed or unanswered card counts for nothing. In an unattended run there is
no such tool, and nothing here adds a word or keeps anything.
"""
import hashlib
import json

from . import store

TOOL = "AskUserQuestion"
# What Claude Code returns for an answered card. Anything more (an idle timeout, for one) is not the person's answer.
ANSWERED = {"questions", "answers", "annotations"}
# A card sent wrong is refused this often, then let through, where it counts for nothing.
REFUSALS = 2


def hint():
    """For a question whose answer only Claude acts on."""
    return "" if store.headless() else " Ask it on an AskUserQuestion card when you have that tool."


def _json(card):
    return json.dumps({"questions": [card]}, ensure_ascii=False)


def _key(tool_use_id):
    return "use-" + hashlib.sha1(str(tool_use_id).encode()).hexdigest()[:8]


def also(project, session_id, kind, header, question, options, ids=(), early=False, once=False, **extra):
    """What to add to an instruction to ask, so that it is asked on a card. `options` are (label, description, action).
    `early` marks a card made before the person's first message, which that message must not take away. With `once`,
    a card already waiting is not repeated."""
    if store.headless():
        return ""
    card = {"question": project.clean(" ".join(question.split()))[0], "header": header, "multiSelect": False,
            "options": [{"label": project.clean(label)[0], "description": text} for label, text, _ in options]}
    entry = {"card": card, "kind": kind, "actions": [action for *_, action in options], "id": list(ids),
             "early": early, **extra}
    with project.lock():
        session = project.read_session(session_id)
        if once and any(c["card"]["question"] == card["question"] for c in session["cards"]):
            return ""
        session["cards"] = [c for c in session["cards"] if c["card"]["question"] != card["question"]] + [entry]
        project.write_session(session_id, session)
        # As stored: what is compared later is what is shown here.
        card = project.read_session(session_id)["cards"][-1]["card"]
    return ("\nIf you have the AskUserQuestion tool, do not type the question: when you ask it, send this card word for "
            f"word, alone, with no answers filled in, then act on their answer: {_json(card)} Only their click on that "
            "card counts as an answer, and a closed card is a no. Without that tool, ask in text as said above.")


def expire(session):
    """A card belongs to the request it was made in."""
    session["cards"] = [dict(c, early=False) for c in session["cards"] if c.get("early")]
    session["refused"] = []


def before(project, session_id, tool_input, tool_use_id):
    """Why this card must not be shown as it is, or None. The one sent as written is marked as the one to count."""
    if not isinstance(tool_input, dict) or not isinstance(tool_input.get("questions"), list):
        return None
    asked = [dict({"multiSelect": False}, **q) for q in tool_input["questions"] if isinstance(q, dict)]
    with project.lock():
        session = project.read_session(session_id)
        filled = set(tool_input) - {"questions", "metadata"}
        exact = None if filled else next((c for c in session["cards"] if asked == [c["card"]]), None)
        if exact:
            exact["use"] = _key(tool_use_id)
            # From here the click answers it: after a closed card, a later "yes" about something else is no answer.
            for key in ("just_asked", "ending"):
                session[key] = [i for i in session[key] if i not in exact["id"]]
            project.write_session(session_id, session)
            return None
        near = next((c for c in reversed(session["cards"]) for q in asked
                     if q.get("header") == c["card"]["header"] or q.get("question") == c["card"]["question"]), None)
        if not near or near.get("refusals", 0) >= REFUSALS:
            return None
        near["refusals"] = near.get("refusals", 0) + 1
        project.write_session(session_id, session)
    return ("forget-me-not: its card counts only as written. Send exactly this, alone, with no answers filled in: "
            + _json(near["card"]))


def answer(project, session_id, data):
    """(the card, the action of the button pressed or None, the person's words), or (None, None, what to tell Claude)
    when nothing counts. A card is answered once."""
    response = data.get("tool_response")
    answers = response.get("answers") if isinstance(response, dict) else None
    with project.lock():
        session = project.read_session(session_id)
        entry = next((c for c in session["cards"] if c.get("use") == _key(data.get("tool_use_id"))), None)
        if entry:
            session["cards"] = [c for c in session["cards"] if c is not entry]
            project.write_session(session_id, session)
    if not entry:
        if not session["cards"] or not answers:
            return None, None, ""
        return None, None, ("forget-me-not: that was not its card, so it answered nothing of forget-me-not's. If you "
                            "meant to ask its question, send this word for word: " + _json(session["cards"][-1]["card"]))
    question = entry["card"]["question"]
    said = None if set(response) - ANSWERED or not isinstance(answers, dict) else answers.get(question)
    if not isinstance(said, str) or not said.strip():
        if entry["kind"] == "rule":
            with project.lock():
                session = project.read_session(session_id)
                session["refused"] = session["refused"] + entry["id"]
                project.write_session(session_id, session)
        return None, None, "forget-me-not: the person did not answer its card, which is a no."
    extra = (response.get("annotations") or {}).get(question)
    note = str(extra.get("notes") or "").strip() if isinstance(extra, dict) else ""
    labels = [option["label"] for option in entry["card"]["options"]]
    if said in labels and not note:
        return entry, entry["actions"][labels.index(said)], said
    # Their own words, typed on the card or added to a choice.
    words = f"{said}. {note}" if note else said
    project.learn(words)
    return entry, None, project.clean(words)[0]
