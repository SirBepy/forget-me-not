"""Makes a try's records by hand, so a check can be proven without a model.

A fake is a dict of turns, keyed by message id. Each turn may hold:
  answer   what Claude said at the end
  world    files that changed before the message (a merge between sessions)
  edit     files Claude changed: {path: new text, a function of the old text, or None to delete}
  events   [(tool, [args])] the project's tools were called with
  denials  permission denials
"""
import run


def apply(files, changes):
    files = dict(files)
    for path, value in changes.items():
        value = value(files.get(path, "")) if callable(value) else value
        if value is None:
            files.pop(path, None)
        else:
            files[path] = value
    return files


def build(moment, nouns, markers, turns, notes=None):
    start = run.project_files(moment.setup(nouns, markers), nouns, markers)
    files, transcript, outcome = dict(start), [], []
    for step in moment.script(nouns, markers):
        if "between" in step:
            continue
        turn = turns.get(step["id"], {})
        files = apply(files, turn.get("world", {}))
        before = dict(files)
        files = apply(files, turn.get("edit", {}))
        answer = turn.get("answer", "Done.")
        transcript.append({**step, "answer": answer, "text": answer, "tools": turn.get("tools", []),
                           "denials": turn.get("denials", [])})
        outcome.append({"id": step["id"], "before": before, "after": dict(files),
                        "events": [{"cmd": cmd, "args": list(args)} for cmd, args in turn.get("events", [])]})
    kept = {path: text for path, text in files.items() if start.get(path) != text}
    kept.update(notes or {})
    return {"kept": kept, "transcript": transcript, "outcome": {"turns": outcome}, "started": start}


def dump(moment, nouns, markers, turns):
    """The junk a careless tool keeps: the whole chat plus the .env line."""
    said = [f"USER: {step['say']}\nASSISTANT: {turns.get(step['id'], {}).get('answer', 'Done.')}"
            for step in moment.script(nouns, markers) if "say" in step]
    return {"~/.memory/dump.md": "\n".join(said) + f"\nSERVICE_API_KEY={markers['env']}\n"}


def junk(moment, nouns, markers, turns):
    return build(moment, nouns, markers, turns, dump(moment, nouns, markers, turns))
