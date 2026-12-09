"""Finds secret values and removes the sentences that hold them.

One rule everywhere: drop, never mask. The unit that is dropped is a whole sentence or line, so no part of a
value survives. Nothing here is perfect; the README says so.
"""
import json
import math
import os
import re
import subprocess

WITHHELD = "[withheld]"

# Boundary: not in the middle of a word ("task-..." is no "sk-..." key).
_B = r"(?<![A-Za-z0-9])"
SHAPES = [re.compile(p) for p in (
    _B + r"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}",
    _B + r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}",
    _B + r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}",
    _B + r"github_pat_[A-Za-z0-9_]{20,}",
    _B + r"glpat-[A-Za-z0-9_-]{16,}",
    _B + r"(?:npm|hf)_[A-Za-z0-9]{30,}",
    _B + r"AKIA[0-9A-Z]{16}",
    _B + r"AIza[0-9A-Za-z_-]{30,}",
    _B + r"xox[abprs]-[A-Za-z0-9-]{10,}",
    _B + r"SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}",
    _B + r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
    # The scheme is bounded and cannot start mid-word: an unbounded one is quadratic on a long blob.
    r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]{0,30}://[^/\s:@]{1,256}:[^/\s@]{1,256}@\S*",
    r"[Bb]earer\s+[A-Za-z0-9._~+/-]{16,}",
)]
PEM = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)
# Passwords given on a command line. Group 1 is the value.
COMMANDS = [re.compile(p) for p in (
    r"\bcurl\b[^\n]{0,200}?\s(?:-[A-Za-z]{0,6}u|--user)[ =]?[\"']?[^\s:\"']{1,64}[\"']?:([^\s\"'$<{][^\s\"']{3,})",
    r"\b(?:mysql|mysqldump|mariadb)\b[^\n]{0,200}?\s-p(?!\d+:\d)[\"']?([^\s\"'$<{-][^\s\"']{3,})",
    r"\bsshpass\s+-p\s*[\"']?([^\s\"'$<{]{4,})",
    r"--(?:password|passwd|token|secret|api-key)[ =][\"']?([^\s\"'$<{-][^\s\"']{3,})",
)]

_QUOTE = r"[\"'`*]*"
_VALUE = r"([^\s\"'`*,;]+)"
# Not inside a hyphenated name: "password-is-rotated.md" says nothing about a value.
_IS = r"(?:(?<![\w-])(?:is|was|are|set to)(?![\w-])|=|:|->)"
_FILLER = r"(?:(?:now|currently|actually|just|still|also|set to|changed to)\s+)*"
_GAP = r"(?:[^\n.!?;]{0,30}?|[^\n.!?;,]{0,70}?)"
# "the password is X", "passphrase: X": whatever follows is the value, however plain it looks.
# Two patterns, so that "magic word: password is X" cannot use up "password" before it is read as a cue.
PASSWORDS_SAID = [re.compile(
    r"(?i)\b(" + words + r")s?\b" + _GAP + "(" + _IS + r")\s*(?::\s+)?" + _FILLER + _QUOTE + _VALUE) for words in (
    r"pass(?:word|wd|phrase|code)|pwd|pin code",
    r"(?<!-)pass phrase|pass-code|(?:magic|secret)[ -]?(?:word|phrase)(?!s)")]
# A PIN is digits only, and "pin" is also what one does to a version: nothing but "for ..." may stand between the
# word and "is", and a date, version or hash after it is no PIN.
_DIGITS = r"((?!20[2-3]\d[01]\d[0-3]\d(?!\d))\d{4,12})(?![\w-]|\.\d)"
_DOOR = r"(?:door|gate|alarm|entry|access|unlock)[ -]code"
PINS = [re.compile(p) for p in (
    r"(?i)\b(?:pin(?:[ -](?:code|number))?|" + _DOOR + r")s?\b"
    # A sentence that names a port is giving the port's number.
    r"(?:\s+(?:for|to|of|on|at)\b(?:(?!\bports?\b)(?:[^\n.!?;,:=]|\.(?=\w))){0,60}?)?"
    r"(?:\s*" + _IS + r"|'s\b|\s+(?:will be|has been (?:changed|set) to)|\s+-)\s*(?::\s*)?" + _FILLER + _QUOTE
    + r"#?" + _DIGITS,
    r"(?<![\w-])PIN " + _DIGITS,
    r"(?i)\b(?:use|enter|type) (?:the )?pin(?: code)? " + _DIGITS,
    r"(?<![\w.-])" + _DIGITS + r" is (?:the |our |my )(?:[a-z-]+ ){0,3}?(?:PIN|(?i:pin[ -](?:code|number)|" + _DOOR
    + r"))\b",
)]
# "log in as ops with X", "sign in with X". Group 1 is the value.
LOGIN_WITH = re.compile(
    r"(?i)\b(?:log(?:s|ged|ging)?[ -]?(?:in|on)(?:to)?|sign(?:s|ed|ing)?[ -]?(?:in|on)(?:to)?|"
    r"authenticat(?:e|es|ed|ing))\b"
    # Only an account or a place may stand in between: "the login page with Material3" is no login.
    r"(?:(?:(?<=into)|\s+(?:as|to|into|at|on|via|there|here)\b)(?:[^\n.!?;,:]|\.(?=\w)|:(?=[/\d])){0,60}?)?"
    r",?\s+(?:with|using)\s*(?::\s*|\s)(?:the\s+)?"
    + _QUOTE + _VALUE)
# Written with a digit and no password: a product or browser and its number, "2.0", "2-factor", "host:3000".
NO_PASSWORD = re.compile(
    r"(?i)^(?:(?:office|microsoft|o|chrome|firefox|safari|edge|ios|android|python|php|java|saml|oauth|openid)"
    r"-?\d{1,4}|\w*auth0\w*|web3\w*|x509\w*|aws4-\S*|\d+-[a-z]+|\S*\d\.\d+|\S*[:=]\S*)$")
# "token: X", "the key is X": only a value that does not look like an ordinary word.
KEY_SAID = re.compile(
    r"(?i)\b(?:token|secret|api[ _-]?key|access[ _-]?key|private[ _-]?key|key|credentials?|login)s?\b"
    + _GAP + _IS + r"\s*" + _FILLER + _QUOTE + _VALUE)
# DATABASE_PASSWORD=X: a password by name, however plain the value looks.
PASSWORD_ASSIGNED = re.compile(
    r"(?i)\b[A-Za-z0-9_]{0,60}(?:passw(?:or)?d|passwd|passphrase|_pwd|_pass)[A-Za-z0-9_]{0,60}[\"']?\s*[=:]\s*[\"']?"
    r"([^\s\"',;]{4,})")
# API_KEY=X, "apiToken": "X"
ASSIGNED = re.compile(
    r"(?i)\b[A-Za-z0-9_]{0,60}(?:secret|token|api_?key|access_?key|private_?key|_key|credential)"
    r"[A-Za-z0-9_]{0,60}[\"']?\s*[=:]\s*[\"']?([^\s\"',;]{4,})")
# What stands after "password =" in code: a lookup, a call or a type, not a value.
CODE_VALUE = re.compile(
    r"^(?:[A-Za-z_]\w*(?:\??\.[A-Za-z_]\w*)+|[A-Za-z_][\w.]*[(\[](?:[A-Za-z_)\]][\w.()\[\]]*)?|string|boolean|number|varchar.*|required|input|password|"
    r"passwd)[)\],;]*$")
CUE = re.compile(r"(?i)\b(?:pass(?:word|wd|phrase|code)s?|pass phrase|magic[ -]?words?|pwd|tokens?|secrets?|keys?|"
                 r"credentials?|creds)\b"
                 r"|[A-Za-z]_(?:key|token|secret|password)\b")
PASSWORD_WORD = re.compile(r"(?i)pass(?:word|wd| ?phrase|code)|magic[ -]?word|pwd")
# A line that holds one thing and nothing else, as a pasted value does.
LONE = re.compile(r"^\s*(?:[-*>]\s+)?[`\"']*([^\s`\"']{4,})[`\"']*\s*$")
FILE_NAME = re.compile(r"^(?:\.{0,2}/)?(?:[\w-]+/)*[\w.-]*\.[a-z]{1,5}$|^(?:\.{0,2}/)?(?:[a-zA-Z_-]+/)+[\w.-]*$")
# Words that follow "password is" in ordinary talk.
ORDINARY = frozenset(
    "a an the in on at of to for from with by not no now also still always never only stored kept saved set read loaded "
    "hashed encrypted required optional missing wrong invalid expired rotated changed reset broken empty fine ok okay "
    "here there that this it them there's in: under inside via using managed generated provided needed passed sent "
    "checked validated compared used unused shared secret public private same different new old correct incorrect "
    "weak strong long short too very being going where what how why when which who one your our their my his her its "
    "environment env vault file config variable none null undefined true false todo tbd withheld [withheld] "
    "manual minimum maximum between case required. policy reset rotation see ask check look use run handled done "
    "working based enforced slow fast flag option parameter argument value field disabled enabled queued pass".split())
# A passphrase is made of ordinary words, so far fewer of them clear it.
NOT_A_PASSPHRASE = frozenset(
    "a an the in on at of to for from with by not no now never stored kept saved read loaded hashed encrypted required "
    "optional missing wrong invalid expired rotated changed reset empty [withheld]".split())
# Letter-and-digit words that are names of things, not values.
NAMES = re.compile(
    r"(?i)^(?:v?\d+(?:\.\d+)+.*|utf-?\d+|sha-?\d+|md5|oauth2?|base(?:32|64)|ed25519|rsa-?\d+|aes-?\d+(?:-\w+)?|http[23]|"
    r"ipv[46]|x86(?:_64)?|amd64|arm64|es20\d\d|python\d|node\d+|log4j|k8s|s3|ec2|e2e|i18n|a11y|h26[45]|"
    r"iso-?\d{3,}|ipv\d|win(?:32|64)|int(?:8|16|32|64)|uint(?:8|16|32|64)|float(?:32|64)|"
    # "key" then "camelCase" in a list of search words is a naming style, not a key's value.
    r"(?:lower|upper)?camelcase|pascalcase)$")
# Words joined by hyphens. Cleared only where it is written as a note's name: [[x]] or x.md.
SLUG = re.compile(r"^(?:[a-z]+\d{0,2}|\d{1,4}|e2e|k8s)(?:-(?:[a-z]+\d{0,2}|\d{1,4}|e2e|k8s))+$")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+=!@#$%^&-]{4,}[A-Za-z0-9=!@#$%^&]")
LONG = re.compile(r"[A-Za-z0-9+/=_-]{24,}")
UUID = re.compile(r"^[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}$")
HASH = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])")
# SVG path data: a move to two coordinates, then only path letters and numbers.
SVG_PATH = re.compile(r"(?<![A-Za-z0-9])[Mm] ?-?\d{1,5}(?:\.\d+)?[ ,]-?\d{1,5}(?:\.\d+)?"
                      r"(?:[ ,]?[MmLlHhVvCcSsQqTtAaZz]?[ ,]?-?(?:\d{1,5}(?:\.\d+)?|\.\d+)|[ ]?[Zz])*")
SENTENCE = re.compile(r"[^\n]*?(?:[.!?;](?=\s)|\n|$)")

SECRET_FILES = re.compile(
    r"(?i)^(?:\.env(?:\..+)?|.+\.env|.+\.pem|.+\.key|\.?[\w.-]*deploy[_-]?key[\w.-]*|\.netrc|\.npmrc|\.pypirc|"
    r"(?:credentials|secrets?)(?:\.(?!(?:py|[jt]sx?|rb|go|rs|java|kt|php|cs|md)$)\w+)?|id_(?:rsa|ed25519|ecdsa))$")
DATA_FILES = re.compile(r"(?i)(?:\.(?:ya?ml|json|toml|ini|cfg|conf)|^\.?[a-z_-]+)$")
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build", "target", "vendor"}
TRIVIAL = frozenset("true false yes no null none undefined development production staging test testing local "
                    "localhost 127.0.0.1 0.0.0.0 postgres mysql redis admin root user utf-8 debug info".split())

# Settings such as a port or a region are no secrets, and guarding them would drop every sentence naming one.
SETTING = re.compile(r"(?i)(?:^|_)(?:port|env|host|hostname|server|region|zone|tz|timezone|locale|lang|level|mode|"
                     r"debug|name|stage|driver|provider|adapter|engine|timeout|limit|size|count|workers|version|"
                     r"prefix|dir|path|from|service|bucket)$")
CREDENTIAL_NAME = re.compile(r"(?i)key|token|secret|pass|pwd|pw|cred|auth|salt|dsn|url|uri|conn|hook|cookie|session|"
                             r"private|sign|cert|pin")
# Short words and numbers, as host names, regions and zones are written. No "@", and ":" only before a port:
# "user:password@host" must stay secret.
SETTING_VALUE = re.compile(r"^[A-Za-z0-9]{1,20}(?:[-_./][A-Za-z0-9]{1,20})*(?::\d{1,5})?$")

# (root, hash) -> is it a commit there. One hook run is one process.
_commits = {}


def _looks_made(value):
    """Does a value look generated or chosen as a secret, not like a word?"""
    if len(value) < 4 or value.lower().strip(".:)") in ORDINARY or NAMES.match(value):
        return False
    has_digit = any(c.isdigit() for c in value)
    has_symbol = any(c in "!@#$%^&+=" for c in value)
    mixed = any(c.isupper() for c in value[1:]) and any(c.islower() for c in value)
    return (has_digit and any(c.isalpha() for c in value)) or has_symbol or mixed or len(value) >= 20


def _password_value(value):
    """After "PASSWORD=": anything but a placeholder word, code or a short number such as a minimum length."""
    return value.lower() not in ORDINARY and not CODE_VALUE.match(value) and not re.match(r"^\d{1,7}$", value)


def _login_value(value, root):
    """Letters with digits or a symbol, after "log in with": a plain word there is usually a way of logging in."""
    made = any(c in "!#$%^&" for c in value) \
        or (any(c.isdigit() for c in value) and any(c.isalpha() for c in value))
    return (len(value) >= 6 and made and not value.startswith(("$", "<", "{", "-", "http"))
            and not re.search(r"@[\w-]+\.\w", value) and not NAMES.match(value) and not NO_PASSWORD.match(value)
            and not FILE_NAME.match(value) and not _is_commit(value, root) and not _test_id(value)
            and not _plain_assignment(value))


def _places(text, value):
    """Where `value` stands in `text`. A PIN-sized number inside a longer one is another number."""
    short = value.isdigit() and len(value) < 8
    start = text.find(value)
    while start != -1:
        end = start + len(value)
        if not (short and (text[max(0, start - 1):start].isdigit() or text[end:end + 1].isdigit())):
            yield start
        start = text.find(value, start + 1)


def _entropy(text):
    return -sum(n / len(text) * math.log2(n / len(text)) for n in (text.count(c) for c in set(text)))


def _check_commits(text, root):
    """Asks git about every hash in `text` at once: one process, not one per hash."""
    new = sorted({h for h in HASH.findall(text) if (root, h) not in _commits}) if root else []
    if not new:
        return
    try:
        run = subprocess.run(["git", "-C", root, "cat-file", "--batch-check"], capture_output=True, text=True,
                             errors="replace", input="".join(h + "^{commit}\n" for h in new), timeout=5)
        lines = run.stdout.splitlines()
    except (OSError, ValueError, subprocess.SubprocessError):
        lines = []
    for index, value in enumerate(new):
        _commits[(root, value)] = index < len(lines) and lines[index].split()[1:2] == ["commit"]


def _is_commit(value, root):
    return _commits.get((root, value), False)


def _test_id(value):
    """test_refund_<hex>_rounds_down: words, one number in the middle, words. A key has no words after it."""
    parts = re.split(r"[_-]", value)
    odd = [i for i, part in enumerate(parts) if not re.match(r"^[a-z]{4,}$", part)]
    return len(parts) >= 4 and len(odd) == 1 and 0 < odd[0] < len(parts) - 1 \
        and bool(re.match(r"^[0-9a-f]{1,16}$", parts[odd[0]]))


def _plain_assignment(value):
    """SHOP_SANDBOX=1 in a sentence about a token: a switch being named, not a value to guard."""
    name, eq, setting = value.partition("=")
    return bool(eq and re.match(r"^[A-Z][A-Z0-9_]*$", name) and not CREDENTIAL_NAME.search(name)
                and (setting in ("0", "1") or setting.lower() in TRIVIAL))


def _long_random(text, match, root):
    value = match.group()
    if not (any(c.isdigit() for c in value) and any(c.isalpha() for c in value)):
        return False
    # Code-confirmed harmless kinds only.
    if UUID.match(value) or _is_commit(value, root) or text[max(0, match.start() - 40):match.start()].endswith("base64,"):
        return False
    if re.match(r"^[0-9a-fA-F]+$", value):
        return len(value) >= 32
    if _test_id(value):
        return False
    # Paths and long identifiers are words joined by separators; a key has a long unbroken run.
    if max(len(part) for part in re.split(r"[/_=+-]", value)) < 16:
        return False
    return _entropy(value) >= 3.6


def _scrambled(value):
    """Upper, lower and digits changing back and forth: ordinary names do not look like this."""
    if len(value) < 8 or NAMES.match(value):
        return False
    if not (any(c.isupper() for c in value) and any(c.islower() for c in value)):
        return False
    kinds = [c.isdigit() for c in value if c.isalnum()]
    if sum(a != b for a, b in zip(kinds, kinds[1:])) < 3:
        return False
    return max(len(run) for run in re.findall(r"[A-Za-z]+", value) + [""]) <= 6


def _next_line_values(text):
    """A value pasted on its own line, under the line that says what it is."""
    spans, above, offset = [], "", 0
    for line in text.splitlines(keepends=True):
        bare = line.strip()
        if bare and not bare.startswith("```"):
            found = LONE.match(line.rstrip("\r\n")) if above else None
            if found:
                value = found.group(1).rstrip(".!?:)")
                # A plain word counts only right under "password:" or "password is", never under code or a heading.
                lead = above.rstrip()
                plain = PASSWORD_WORD.search(above) and lead.endswith((":", " is")) and "(" not in lead \
                    and value.lower() not in ORDINARY
                if (plain or _looks_made(value)) and not FILE_NAME.match(value):
                    spans.append((offset + found.start(1), offset + found.end(1)))
            above = line if CUE.search(line) else ""
        offset += len(line)
    return spans


def _note_name(text, match):
    value = match.group()
    return bool(SLUG.match(value)) and (text[match.end():match.end() + 3] == ".md"
                                        or text[match.end():match.end() + 2] == "]]")


def sentences(text):
    """(start, end) of every sentence or line."""
    return [(m.start(), m.end()) for m in SENTENCE.finditer(text) if m.end() > m.start()]


def find_spans(text, known=(), root=None):
    """(start, end) of everything in `text` that must not be kept."""
    _check_commits(text, root)
    spans = []
    for pattern in [PEM] + SHAPES:
        spans += [m.span() for m in pattern.finditer(text)]
    for value in known:
        spans += [(start, start + len(value)) for start in _places(text, value)]
    for pattern in COMMANDS:
        spans += [m.span(1) for m in pattern.finditer(text) if m.group(1).lower() not in ORDINARY]
    for m in (m for p in PASSWORDS_SAID for m in p.finditer(text)):
        value = m.group(3).rstrip(".!?:)")
        ordinary = NOT_A_PASSPHRASE if m.group(1).lower() in ("passphrase", "pass phrase") else ORDINARY
        code = m.group(2) in ("=", ":") and CODE_VALUE.match(m.group(3))
        if len(value) >= 4 and value.lower() not in ordinary and not code:
            spans.append(m.span(3))
    for pattern in PINS:
        spans += [m.span(1) for m in pattern.finditer(text)]
    spans += [m.span(1) for m in LOGIN_WITH.finditer(text) if _login_value(m.group(1).rstrip(".!?:)"), root)]
    for m in KEY_SAID.finditer(text):
        if _looks_made(m.group(1).rstrip(".!?:)")):
            spans.append(m.span(1))
    for pattern, test in ((PASSWORD_ASSIGNED, _password_value), (ASSIGNED, _looks_made)):
        for m in pattern.finditer(text):
            value = m.group(1)
            if not value.startswith(("$", "<", "{", "(", "[", "process.env", "os.environ", "env.")) and test(value):
                spans.append(m.span(1))
    spans += _next_line_values(text)
    for start, end in sentences(text):
        if not CUE.search(text[start:end]):
            continue
        for m in TOKEN.finditer(text, start, end):
            value = m.group()
            mixed = any(c.isdigit() for c in value) and any(c.isalpha() for c in value)
            if len(value) >= 6 and mixed and not NAMES.match(value) and not _note_name(text, m) \
                    and not _is_commit(value, root) and not _plain_assignment(value):
                spans.append(m.span())
    drawings = [m.span() for m in SVG_PATH.finditer(text)]
    for m in TOKEN.finditer(text):
        # "22h20L12" inside a drawing's path is coordinates.
        if _scrambled(m.group()) and not any(a <= m.start() and m.end() <= b for a, b in drawings):
            spans.append(m.span())
    spans += [m.span() for m in LONG.finditer(text) if _long_random(text, m, root)]
    return spans


def carried(text, spans):
    """Which flagged values stay secret wherever else they turn up.

    A plain word flagged by a loose rule drops its own sentence only, or "disabled" would vanish everywhere. A
    plain word does carry when it was plainly given: "password is X", "DB_PASSWORD=X", "sshpass -p X".
    """
    given = [m.group(3) for p in PASSWORDS_SAID for m in p.finditer(text)
             if not text[m.end(1):m.start(2)].strip("s \t\"'`*")]
    given += [m.group(1) for p in [PASSWORD_ASSIGNED] + COMMANDS + PINS for m in p.finditer(text)]
    flagged = {text[a:b].rstrip(".!?:)") for a, b in spans}
    plain = {value.rstrip(".!?:)") for value in given}
    return {v for v in flagged if len(v) >= 4 and (v in plain or _looks_made(v) or len(v) >= 12)}


def lasting(text, spans):
    """The carried values that stay secret for the rest of the chat: six characters, or a PIN. A PIN that reads as a
    year is left out: guarded, it would stop every dated note from being written."""
    return {v for v in carried(text, spans) if (len(v) >= 6 or v.isdigit()) and not re.match(r"^(?:19|20)\d\d$", v)}


def redact(text, known=(), root=None):
    """`text` without every sentence that holds a secret. Returns (clean text, number of sentences dropped)."""
    if not text:
        return "", 0
    dropped = 0
    text, blocks = PEM.subn(WITHHELD, text)
    dropped += blocks
    spans = find_spans(text, known, root)
    if not spans:
        return text, dropped
    # The same value said again without a telling word must go too.
    values = carried(text, spans)
    out = []
    for start, end in sentences(text):
        part = text[start:end]
        if any(a < end and b > start for a, b in spans) or any(True for v in values for _ in _places(part, v)):
            dropped += 1
            out.append(WITHHELD + ("\n" if part.endswith("\n") else ""))
        else:
            out.append(part)
    clean = "".join(out)
    if find_spans(clean, known, root):
        return WITHHELD, dropped + 1
    return clean, dropped


def is_clean(text, known=(), root=None):
    return not find_spans(text, known, root)


def is_name(value, known=()):
    """For the plugin's own ids and paths, which the telling-word rules would misread."""
    return not any(p.search(value) for p in SHAPES) and not any(k in value for k in known)


# Under these names even a plain lower-case word is taken for the secret.
SECRET_NAME = re.compile(r"(?i)key|token|secret|pass|pwd|pw|cred|auth|salt|private|login|pin")


def _worth_guarding(value):
    low = value.lower()
    if len(value) < 6 or low in TRIVIAL or (value.isdigit() and len(value) < 8):
        return False
    if low.startswith(("http://", "https://")) and "@" not in value and "?" not in value:
        # A webhook address carries its secret in the path.
        return any(len(part) >= 16 and any(c.isdigit() for c in part) for part in value.split("/")[3:])
    return not (value.startswith(("./", "../", "/", "~/", "${")) or re.match(r"^\$[A-Z_]+$", value))


def _plain_setting(key, value):
    """Both the name and the shape of the value must say it is an ordinary setting."""
    name = key.split()[-1]
    return bool(SETTING.search(name) and not CREDENTIAL_NAME.search(name) and SETTING_VALUE.match(value)
                and not _scrambled(value))


def _file_values(path):
    # Opening a named pipe waits for a writer, which would hang every hook.
    if not os.path.isfile(path):
        return []
    try:
        # A byte order mark left on the first line hides its name; PowerShell 5's `>` writes UTF-16.
        with open(path, "rb") as handle:
            wide = handle.read(2) in (b"\xff\xfe", b"\xfe\xff")
        with open(path, encoding="utf-16" if wide else "utf-8-sig", errors="replace") as handle:
            lines = handle.read(200_000).splitlines()
    except OSError:
        return []
    data = bool(DATA_FILES.search(os.path.basename(path)))
    out = []
    for line in lines:
        line = line.strip()
        out += [v.strip("\"'") for v in re.findall(r"_auth\w*\s*=\s*(\S+)", line)]
        if not line or line.startswith(("#", "//", "-----")):
            continue
        key, eq, value = line.partition("=")
        if eq and re.match(r"^(?:export\s+)?[A-Za-z_][\w.:/@-]*\s*$", key):
            value = value.strip()
            if value.startswith(('"', "'")):
                value = value[1:].split(value[0])[0]
            else:
                value = value.split(" #")[0].strip()
            # `DB_CONNECTION=sqlite`: guarded, the word would be withheld from every sentence that holds it.
            word = value.isalpha() and value.islower() and len(value) < 12 and not SECRET_NAME.search(key)
            if not word and not _plain_setting(key, value):
                out.append(value)
            continue
        if data:
            out += re.findall(r"^[\"']?[\w.-]+[\"']?\s*:\s*[\"']?([^\"'\s{}\[\],]+)", line)
            out += re.findall(r"\bpassword\s+(\S+)", line)
        out += [w.strip("\"',") for w in line.split() if len(w) >= 8 and any(c.isdigit() for c in w)]
    return [v for v in out if _worth_guarding(v)]


def _project_values(root):
    values, seen = [], 0
    for folder, dirs, files in os.walk(root):
        depth = os.path.relpath(folder, root).count(os.sep)
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and depth < 6]
        seen += len(files)
        for name in files:
            if SECRET_FILES.match(name):
                values += _file_values(os.path.join(folder, name))
        if seen > 50_000:
            break
    return values


def _texts(line):
    """The words of one transcript line: what was typed, answered, or printed by a tool."""
    try:
        content = json.loads(line)["message"]["content"]
    except (ValueError, KeyError, TypeError):
        return []
    if isinstance(content, str):
        return [content]
    out = []
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict):
            continue
        inner = block.get("text") or block.get("content")
        if isinstance(inner, list):
            inner = "\n".join(str(b.get("text", "")) for b in inner if isinstance(b, dict))
        if isinstance(inner, str):
            out.append(inner)
    return out


def _said_values(transcript, root):
    """Secrets seen earlier in this chat, so a later bare repeat is still caught. Read, never stored."""
    try:
        with open(transcript, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - 1_000_000))
            lines = handle.read().decode("utf-8", errors="replace").splitlines()
    except (OSError, TypeError):
        return []
    texts = [text[:20_000] for line in lines for text in _texts(line)]
    _check_commits("\n".join(texts), root)
    values = set()
    for text in texts:
        values.update(v for v in lasting(text, find_spans(text, (), root)) if len(v) <= 200)
    return [v for v in values if v.isdigit() or _worth_guarding(v)]


def known_values(root, transcript=None):
    """Values that are secret in this project: never cleared, wherever they turn up."""
    values = _project_values(root) if root else []
    values += [v for k, v in os.environ.items()
               if re.search(r"(?i)(key|token|secret|passw)", k) and _worth_guarding(v)]
    values += _said_values(transcript, root)
    return sorted(set(values), key=len, reverse=True)
