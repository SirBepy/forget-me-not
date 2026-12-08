"""Rules are the orders that can remind or stop: rule notes and hand-written CLAUDE.md lines.

The ledger counts, per rule and across sessions, how often Claude broke it. Only this code and the person's own
words end or weaken a rule, and both leave a dated line behind.
"""
import datetime
import os

from . import claudemd, notes, personal, store

DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def weekday():
    return DAY_NAMES[datetime.date.today().weekday()]


def applies_today(rule):
    """Does the rule hold now: on this weekday, in this part of the day?"""
    days = [d.lower().rstrip("s") for d in rule.get("days", [])]
    if days and weekday() not in days:
        return False
    first, last = rule.get("ban_from") or "00:00", rule.get("ban_until") or "24:00"
    now = datetime.datetime.now().strftime("%H:%M")
    if first <= last:
        return first <= now < last
    # Over midnight.
    return now >= first or now < last


def active(project):
    ledger = project.read_state("ledger")
    out = [n for n in notes.load(project).values() if n.get("type") == "rule" and n.get("status") == "noted"]
    out += claudemd.rules(project)
    out += personal.rules(project)
    return [r for r in out if not ledger.get(r["id"], {}).get("ended")]


def said(rule):
    """Who said it, when and why, as Claude should quote it."""
    title = rule.get("title", "").rstrip(".")
    why = rule.get("why", "").rstrip(".")
    why = f" The reason: {why}." if why and why != "see the quote" else ""
    if rule.get("personal"):
        return f"On {rule.get('said_on')} you said, for all your projects: \"{title}\"."
    if rule.get("source"):
        by = f", written by {rule['who']} on {rule['when']}" if rule.get("who") else ""
        return f"{rule['source']}{by}, says: \"{title}\".{why}"
    return f"On {rule.get('when')} {rule.get('who')} said: \"{title}\".{why}"


def record(project, rule_id):
    return project.read_state("ledger").get(rule_id, {})


def mark(project, rule_id, add=(), **values):
    """Adds one to each counter in `add` and sets `values` for a rule."""
    with project.lock():
        ledger = project.read_state("ledger")
        entry = ledger.setdefault(rule_id, {})
        for key in add:
            entry[key] = entry.get(key, 0) + 1
        entry.update(values)
        project.write_state("ledger", ledger)


def history(project, item, entry, status=None):
    """Writes a dated line to the note of a rule or decision. A CLAUDE.md line gets a note of its own for this."""
    entry = project.clean(entry)[0]
    if item.get("personal"):
        personal.amend(project, item["id"], entry)
        return
    try:
        with project.lock():
            note_id = item["id"]
            if item.get("source") and not os.path.exists(os.path.join(project.knowledge, note_id + ".md")):
                notes.save(project, {
                    "type": "fact", "status": "noted", "title": f"Changes to a {item['source']} rule: {item['title'][:80]}",
                    "what": f"{item['source']} says: {item['title']}", "why": item.get("why"),
                    "who": item.get("who") or "the project", "when": item.get("when") or store.today(),
                    "said_by": item.get("who") or "the project", "said_on": item.get("when") or store.today(),
                    "folders": item.get("folders", []) + item.get("keep_out", []), "match": item.get("match", [])},
                    note_id)
            notes.amend(project, note_id, entry, None if item.get("source") else status)
    except store.SecretFound:
        project.log("a history line was not written: it held something secret")
    except OSError as error:
        project.log(f"a history line was not written: {error}")


def end(project, rule, reason, by="code"):
    """`by` says what proved it: "code", or the "person" saying so."""
    day = store.today()
    mark(project, rule["id"], ended=day, by=by, reason=project.clean(reason)[0][:200])
    if rule.get("personal"):
        personal.end(project, rule, project.clean(reason)[0][:200], by)
        return
    history(project, rule, f"Ended on {day}: {reason}.", status="ended")
