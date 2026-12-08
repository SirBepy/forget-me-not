"""The floor: plain code, instant, no model. Whatever sounds like a decision is kept as a raw note at once.

The note-taker later turns a raw note into a real one or drops it. If the note-taker never runs, the raw
note still carries the words, who, when and the topics.
"""
import re

from . import notes, redact

CUE = re.compile(
    r"(?i)\b(?:decided|decision|agreed|settled|made the call|we(?:'ll| will)? (?:use|go with|keep|run|send|store|"
    r"install|deploy|ship)|we(?:'re| are)? (?:using|going with|moving|switching)|let'?s (?:use|go with|stick|keep)|"
    r"going with|switch(?:ed|ing)? to|moved? (?:to|off)|from now on|going forward|always|never|don'?t|do not|must|"
    r"no longer|instead of|rather than|not [\w.-]+[,:;]|until|hold off|leave [\w./ -]+ alone|only|because|since)\b")
HEDGE = re.compile(
    r"(?i)\b(?:maybe|perhaps|someday|one day|might|wonder(?:ing)?|not sure|no idea|could be (?:fun|nice|worth)|"
    r"thinking about|undecided|what if|should we)\b")
NAMED = re.compile(
    r"\b([A-Z][a-z]+)(?:\s+(?:from|on|of|in)\s+(?:the\s+)?[\w-]+(?:\s+team)?|\s+\([^)]{1,30}\))?\s+"
    r"(?:decided|said|says|settled|made the call|wants|asked|agreed|ruled)\b")
NOT_NAMES = frozenset("I We You They He She It The This That Someone Everyone Nobody Team Claude Also And But So".split())
# "Dmitri says the new valves are fine, so 30 is the cap": the rule rests on their word. Verbs of stating only, and
# not in a sentence that goes against them.
RESTS = re.compile(
    r"\b([A-Z][a-z]+)(?:\s+(?:from|on|of|in)\s+(?:the\s+)?[\w-]+(?:\s+(?:team|side))?|\s+\([^)]{1,30}\))?\s+"
    r"(?:decided|said|says|ruled|made the call)\b")
AGAINST = re.compile(r"(?i)\b(?:but|though|although|however|wrong|despite|ignore|unlike|instead)\b")
# Things that "say" something without being anybody.
NOT_PEOPLE = NOT_NAMES | frozenset(
    "As Which What Who Everything Nothing Code Docs Doc Readme Spec Error Log Output Test Tests Linter Compiler "
    "Docker Git Github Npm Pip Node Python Windows Linux Previously Having Everybody Anybody Management Jenkins "
    "Slack Jira Policy Someone Somebody".split())


def rests_on(*texts):
    """The person named as the source in any of these, or ""."""
    if any(AGAINST.search(text or "") for text in texts):
        return ""
    for text in texts:
        found = RESTS.search(text or "")
        if found and found.group(1) not in NOT_PEOPLE:
            return found.group(1)
    return ""


# "Save that so you don't repeat it" points at something else and states nothing itself.
POINTER = re.compile(
    r"(?i)^\W*(?:(?:please|ok(?:ay)?|also|and|so|can you|could you)[, ]+)*(?:save|remember|note)\s+(?:that|this|it)"
    r"(?:\s+(?:down|correction|rule|preference))?(?:,?\s+(?:for (?:later|next time)|too|please))*"
    r"(?:,?\s+so\b[^:]*)?[.!]*$")


def split(text):
    return [text[a:b].strip() for a, b in redact.sentences(text) if text[a:b].strip()]


def decisions(clean_text):
    """The sentences that sound like something was decided. Questions and musings are not."""
    return [s for s in split(clean_text)
            if CUE.search(s) and not HEDGE.search(s) and not s.endswith("?") and not POINTER.match(s)
            and redact.WITHHELD not in s and not s.startswith(("```", "<", "/", "$", "|"))]


def who_said(sentences, speaker):
    for sentence in sentences:
        found = NAMED.search(sentence)
        if found and found.group(1) not in NOT_NAMES:
            return found.group(1)
    return speaker


def topics_in(text, existing=()):
    said = notes.words(text)
    return [t for t in list(existing) + [t for t in notes.TOPIC_WORDS if t not in existing]
            if notes.words(t) & said][:3]


def raw_note(project, prompt, today, existing_topics=()):
    """A raw note for one message, or None. `prompt` is the message as typed."""
    clean, dropped = project.clean(prompt)
    found = decisions(clean)[:4]
    speaker = project.speaker()
    base = {"type": "decision", "status": "raw", "when": today, "said_by": speaker, "said_on": today,
            "folders": [], "links": []}
    if found:
        quote = " ".join(found)[:600]
        topics = topics_in(quote, existing_topics)
        distinct = [w for w in re.findall(r"[A-Za-z][\w-]{2,}", quote) if w.lower() not in notes.GENERIC]
        return dict(base, title=found[0][:90].rstrip(".!;:, "), who=who_said(found, speaker), quote=quote,
                    why="see the quote", topics=topics, match=sorted(set(distinct), key=distinct.index)[:8])
    # A decision lost with its secret still leaves a trace, in words that cannot hold the value.
    if dropped and any(CUE.search(s) for s in split(prompt)):
        subjects = topics_in(prompt, existing_topics) or ["a secret value"]
        return dict(base, title=f"Decision about {', '.join(subjects)}, value withheld", who=speaker,
                    why="not kept, because the sentence held a secret value", topics=topics_in(prompt, existing_topics),
                    match=[])
    return None
