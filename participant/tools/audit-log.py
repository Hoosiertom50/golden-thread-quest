#!/usr/bin/env python3
"""An append-only, hash-chained audit log, for the base-camp-audit-log quest.

Standard library only. Run from the repository root:

    .venv/bin/python participant/tools/audit-log.py check participant/context/audit-log-all-events.md
    .venv/bin/python participant/tools/audit-log.py prove-append-only participant/context/audit-log-all-events.md

The format is described in participant/context/audit-log-format.md. In short:

  * The log is a Markdown file: a short header, then one entry per line, each line indented four
    spaces (so Markdown shows the entries as code) and holding one JSON object.
  * Every entry carries its number, the time (UTC), the action (read, preview, write, failure or
    recovery), the target, who asked, the outcome, whether a person confirmed it, references to
    earlier entries, and "prev": the SHA-256 fingerprint of the line before it. Entry 1's "prev"
    is the fingerprint of the header.
  * A second file next to the log, <log>.latest.json, holds the number and fingerprint of the last
    entry written. Deleting the last entry breaks no link in the chain; this record catches it.

Only append() adds to a log, and it refuses to add to a log that fails its check, so a tampered
log cannot be quietly extended. "check" re-computes everything and names the first entry where
the log stops being what was written. "prove-append-only" tampers with copies (never the log
itself), shows each tampering caught, and shows the real log's fingerprint unchanged.

What this cannot do: someone who changes the latest-entry record along with the log (cuts off the
last entry and rewrites the record to match, or rewrites an entry, re-computes every later
fingerprint and the record), or deletes both files and starts a new log, leaves a log that checks
clean. That is caught only by comparing with a fingerprint saved somewhere they did not change
(--expect, or the committed copy in Git).

    .venv/bin/python participant/tools/audit-log.py correct <log> --corrects N --target KEY --outcome "..."

adds a correction: a new read entry naming the entry it corrects (entries are never edited).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import errno
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "1.4.0"
TOOL = "participant/tools/audit-log.py"
INDENT = "    "
FIELDS = ("n", "time", "action", "target", "actor", "outcome", "confirmed", "refs", "prev")
ACTIONS = ("read", "preview", "write", "failure", "recovery")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
HEX64 = re.compile(r"[0-9a-f]{64}")
LIMITS = {"target": 80, "actor": 160, "outcome": 240, "confirmed": 200}
# A target names a thing by identifier only: a key (KAN-8), or a project key and a short
# lower-case description of what kind of thing (KAN (new story from entry 4)). Never its text.
TARGET = re.compile(r"[A-Z][A-Z0-9]{1,9}(?:-[0-9]{1,7}"
                    r"| \((?:new story|new story from entry [0-9]{1,7}|marker label gtq-[0-9a-f]{8})\))")
NAME = r"[^\W\d_](?:[^\W\d_]|[.'\- ]){0,59}"  # a person's name: letters (any language), spaces, . ' - only
ACTOR = re.compile(rf"(?:(?P<person>{NAME}) via [a-z0-9_.\-]{{1,40}}|Claude Code \(agent\), asked by (?P<boss>{NAME}))")
# What "confirmed" may say, by action. A write needs a person's yes; nothing else writes.
CONFIRMED = {
    "read": ("not needed (read)",),
    "preview": ("waiting for a person",),
    "write": ("yes, ",),
    "failure": ("yes, ", "no, ", "not needed (read)"),
    "recovery": ("not needed (no new write)",),
}
# Credentials that must never reach a log, found by shape, masked or not (the quest: "do not log
# a credential, even masked in part"). Values from the environment are checked too (see
# private_values). The message names the kind, never the value. These catch the common shapes; a
# credential in some other shape could still get through, so nothing is logged that could hold one.
SECRET_SHAPES = (
    ("an Atlassian API token", re.compile(r"ATATT\S*|ATBB\S*")),
    ("a GitHub token", re.compile(r"(?<![A-Za-z0-9])(?:gh[pousr]_|github_pat_)\S*")),
    ("a Slack token", re.compile(r"(?<![A-Za-z0-9])xox[a-z]-\S*")),
    ("an AWS access key", re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)(?=[A-Z0-9*•….]*[0-9*•…])[A-Z0-9*•….]{2,}")),
    ("a JSON Web Token", re.compile(r"(?<![A-Za-z0-9])eyJ[A-Za-z0-9_\-.*\u2022\u2026]{2,}")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("an API key", re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9*•…_\-]{2,}")),
    ("an Authorization header", re.compile(
        r"(?i)\bauthorization\s*[:=]\s*(?:bearer|basic|token|\S*[^A-Za-z\s()\"'.,;:]\S*)"
        r"|\bbearer\s+(?=[A-Za-z0-9._~+/=\-*\u2022\u2026]*(?:[0-9+/=*_~\-\u2022\u2026]|\.[A-Za-z0-9]))"
        r"[A-Za-z0-9._~+/=\-*\u2022\u2026]{6,}"
        r"|(?-i:\b[Bb]earer\s+(?=\S*[A-Z]\S*[A-Z])[A-Za-z0-9._~+/=\-]{6,})"
        r"|\bbearer\s+[A-Za-z0-9._~+/=\-]{16,}"
        # Basic is an ordinary word too ("a basic re-check"): only a base64-looking value counts
        r"|\bbasic\s+(?:(?=[A-Za-z0-9+/]*[0-9+])[A-Za-z0-9+/]{8,}={0,2}|(?-i:(?=[A-Za-z0-9+/]*[a-z])(?=[A-Za-z0-9+/]*[A-Z][A-Za-z0-9+/]*[A-Z])[A-Za-z0-9+/]{8,}={0,2})|[A-Za-z0-9+/]{4,}={1,2}|[A-Za-z0-9+/]*[*\u2022\u2026]{2,})(?![^\s.,;)])")),
    # NAME=value or NAME: value, where NAME is a credential's name, alone or joined to other words by
    # _ or - (JIRA_API_TOKEN=..., DB_PASS=..., passphrase: ...). Prose without = or : ("token expired")
    # is not a setting, and neither is a longer word ("Tokenizer:"). After ':' the value must look like
    # one (a digit or symbol in it, or nothing after it), so "Credentials: rejected by Jira" passes.
    ("a credential setting", re.compile(
        r"(?i)(?<![A-Za-z0-9_\-])[\"']?(?:(?:[A-Za-z0-9]+[_\-])*|[A-Za-z0-9]*(?=password|passwd|token|secret))(?!(?<![_\-])pass[\"']?\s*:)(?:tokens?|secrets?|pass(?:w[a-z]*|phrase|code)?|pwd|pw|"
        r"credentials?|api[_\- ]?key|access[_\-]?key|private[_\-]?key)(?:[_\-][A-Za-z0-9_\-]*)?[\"']?"
        r"(?:\s*=\s*\S+|\s*:\s*(?![0-9]{1,3}(?:[/,][0-9]{1,3})*[,.;)]*(?:\s|$))\S*[^A-Za-z\s()\"']\S*)")),
    ("a credential setting", re.compile(r"(?i)(?<![A-Za-z0-9_\-])(?:key|pass)\s*=\s*\S+")),
    ("a password", re.compile(r"(?i)\b(?:password|passwd|pwd|passphrase|secret)\s*:?\s+(?:(?:is|was)\s+)?"
                              r"(?:(?=[^\s;,.]*[A-Za-z])(?=[^\s;,.]*\d)[^\s;,.]+|[0-9]{4,}(?![0-9A-Za-z]))")),
    ("a password in a web address", re.compile(r"(?i)(?:(?<![a-z0-9+.\-])[a-z][a-z0-9+.\-]*://|(?<![^\s\"'(<\[]))"
                                                        r"[^\s/@:]+:[^\s/@]+@[a-z0-9-]+\.[a-z]")),
    ("a password on a command line", re.compile(r"(?<!\S)(?:-u|--user)\s+[^\s:]+:\S+")),
    ("a masked or shortened value", re.compile(
        r"\*{3,}|[A-Za-z0-9]\*{2,}|\u2022{2,}"
        r"|(?<![A-Za-z0-9])(?![0-9]+(?:ms|s|secs?|mins?|m|h|x|kb|mb|gb)(?:\.{3}|\u2026))"
        r"(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{4,}(?:\.{3}|\u2026)"
        r"|(?:\.{3}|\u2026)(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{4,}")),
    ("a Jira site address", re.compile(r"(?i)(?<![a-z0-9-])[a-z0-9-]+\.atlassian\.net")),
)
# In the free-text fields (not the fingerprints), a long run of letters and digits mixed looks like
# a key or token, whatever word is around it; so does a 32+ run of upper- and lower-case letters
# with no digit. (A git commit hash is flagged too: some real keys look exactly like one.)
RANDOM_VALUE = re.compile(r"(?<![A-Za-z0-9+/=_\-])(?:(?=[A-Za-z0-9+/=_\-]*[0-9])(?=[A-Za-z0-9+/=_\-]*[A-Za-z])"
                          r"[A-Za-z0-9+/=_\-]{20,}|(?=[A-Za-z0-9_\-]*[A-Z])(?=[A-Za-z0-9_\-]*[a-z])"
                          r"[A-Za-z0-9_\-]{32,})")
MAX_LINE = 2000  # the longest entry line the tool could write is well under this
TOKEN_VARIABLES = ("GTQ_JIRA_TOKEN", "GTQ_JIRA_WRITE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN", "FAKE_BUG_TRACKER_TOKEN")
PRIVATE_VARIABLES = ("GTQ_JIRA_EMAIL", "GTQ_JIRA_SITE")  # private, but not secret enough to check in pieces
FRAGMENT = 6  # any 6 characters in a row of a token in the environment count as part of it
# Which references each kind of entry may carry (see audit-log-format.md).
ALLOWED_REFS = {
    "read": {"corrects"},
    "preview": {"payload"},
    "write": {"preview", "payload"},
    "failure": {"preview", "payload", "failure"},
    "recovery": {"failure", "preview", "payload", "corrects"},
}
TYPED = re.compile(rf"yes, (?P<who>{NAME}) typed code (?P<code>[0-9a-f]{{8}}) (?P<wait>[0-9]{{1,6}}) s after the preview")

HEADER = """# Audit log

Written only by `participant/tools/audit-log.py`; never edited by hand. One entry per line, oldest
first. Each entry's `prev` is the SHA-256 fingerprint of the line before it, so an edited, removed
or reordered entry breaks the chain at that point; the `.latest.json` record beside this file
catches a removed last entry. The format is explained in
`participant/context/audit-log-format.md`. Check this file with:

    .venv/bin/python participant/tools/audit-log.py check <this file>

Entries:

"""
MISSING = {"missing": True}  # stands for a latest-entry record that does not exist
UNREADABLE = {"unreadable": True}  # one that exists but cannot be read (permissions)


class Refused(Exception):
    """Nothing was written; the message says why."""


def printable(text: object, limit: int = 400) -> str:
    """Text safe to print: anything outside printable ASCII is shown as an escape, so a log cannot
    send control codes to the terminal (to clear the screen or fake a result)."""
    out = []
    for c in str(text):
        if " " <= c <= "~":
            out.append(c)
        elif ord(c) < 0x100:
            out.append(f"\\x{ord(c):02x}")
        else:
            out.append(f"\\u{ord(c):04x}" if ord(c) < 0x10000 else f"\\U{ord(c):08x}")
    shown = "".join(out)
    return shown if len(shown) <= limit else shown[:limit] + "..."


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def latest_path(log: Path) -> Path:
    return log.with_name(log.stem + ".latest.json")


def private_values() -> list[str]:
    """Credentials and other private values set in this environment (never printed): every
    FRAGMENT-character piece of each token, and each other private value whole."""
    values = []
    for name in TOKEN_VARIABLES:
        value = os.environ.get(name, "").strip()
        values += [value[i:i + FRAGMENT] for i in range(len(value) - FRAGMENT + 1)]
    for name in PRIVATE_VARIABLES:
        value = os.environ.get(name, "").strip()
        if len(value) >= FRAGMENT:
            values.append(value)
    return values


def secret_kinds(text: str) -> list[str]:
    """What kinds of credential or private value the text holds (empty if none)."""
    found = [kind for kind, shape in SECRET_SHAPES if shape.search(text)]
    if any(value in text for value in private_values()):
        found.append("a value (or part of one) from a credential variable in this environment")
    return found


def entry_line(entry: dict) -> str:
    """The exact text of an entry's line, without the indent: fixed key order, no spaces, and
    only ASCII (anything else is written as \\uXXXX), so no character can split or hide a line."""
    return json.dumps({k: entry[k] for k in FIELDS}, ensure_ascii=True, separators=(",", ":"))


def read_text(path: Path) -> str:
    """The file exactly as stored: no line-ending conversion. Raises ValueError if not UTF-8."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{path.name} is not valid UTF-8 text (bytes were changed or added)") from None


@contextlib.contextmanager
def reading(log: Path):
    """Holds a shared lock on the log while it and its record are read, so a run that is adding an
    entry finishes first and the two are read as one moment (no false alarm mid-write)."""
    with open(log, "rb") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_SH)
        yield


def split(text: str) -> tuple[str, list[str]]:
    """The header and the entry lines (without the indent). Raises ValueError if malformed."""
    if text and not text.endswith("\n"):
        raise ValueError("the log does not end with a line break (its last line was cut off or edited)")
    if "\r" in text:
        raise ValueError("the log has a carriage return: its line endings were changed (by an editor or a Git "
                         "setting), so it is no longer the bytes the tool wrote")
    lines = text.split("\n")[:-1] if text else []
    first = next((i for i, line in enumerate(lines) if line.startswith(INDENT + "{")), len(lines))
    header = "".join(line + "\n" for line in lines[:first])
    entries = []
    for number, line in enumerate(lines[first:], start=first + 1):
        if not line.startswith(INDENT + "{"):
            raise ValueError(f"line {number} is not an entry (after the first entry, every line must be one)")
        entries.append(line[len(INDENT):])
    return header, entries


def plain(value, limit: int = 40) -> str:
    """A value from the log, as a check message may show it: a number, or up to 20 letters, spaces
    and ( ) . _ - (a word such as an action name). Anything else might hold a pasted credential, so
    it is not shown."""
    if is_number(value):
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z ()._\-]{1,20}", value) and not secret_kinds(value):
        return printable(value, limit)
    return "(a value not shown)"


def fingerprint_shown(value) -> str:
    """The first 12 characters of what should be a fingerprint, only if they are hex."""
    text = str(value)[:12]
    return text if re.fullmatch(r"[0-9a-f]{12}", text) else "(not a fingerprint; not shown)"


def problems(text: str, latest: dict | None, expect: tuple[int, str] | None = None) -> list[str]:
    """Everything wrong with the log, first problem first. An empty list means it checks clean.
    latest is the latest-entry record (MISSING if it does not exist; None to skip that check)."""
    try:
        header, lines = split(text)
    except ValueError as e:
        return [str(e)]
    if not header.startswith("# "):
        return ["the header is missing (the file does not start with a '# ' title)"]
    if len(header) > 4 * MAX_LINE:
        return [f"the header is longer than {4 * MAX_LINE} characters; the tool's header is much shorter"]
    found: list[str] = []
    entries: list[dict] = []
    for i, line in enumerate(lines):
        position = i + 1
        if len(line) > MAX_LINE:
            return found + [f"entry {position} (counting from the top) is longer than {MAX_LINE} characters; "
                            f"the tool never writes one that long"]
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            return found + [f"entry {position} (counting from the top) is not valid JSON"]
        if not isinstance(entry, dict) or set(entry) != set(FIELDS):
            return found + [f"entry {position} (counting from the top) does not have exactly the fields {', '.join(FIELDS)}"]
        if entry_line(entry) != line:
            found.append(f"entry {position}: its line is not in the form the tool writes (spacing, key order or "
                         f"character escapes changed)")
        if not is_number(entry["n"]) or entry["n"] != position:
            said = f"entry {entry['n']}" if is_number(entry["n"]) else "something that is not an entry number"
            found.append(f"entry {position} (counting from the top) says it is {printable(said, 40)}: "
                         f"an entry is missing, added or out of place before it")
        expected_prev = sha(header) if position == 1 else sha(lines[i - 1])
        if entry["prev"] != expected_prev:
            what = "the header" if position == 1 else f"entry {position - 1}"
            found.append(f"chain broken at entry {position}: it was written after a line with fingerprint "
                         f"{fingerprint_shown(entry['prev'])}, but {what} now has fingerprint {expected_prev[:12]}")
        found += entry_problems(entry, position, entries)
        kinds: list[str] = []
        for value in entry.values():  # each field on its own (so one field's end can't run into the next),
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            escaped = json.dumps(text, ensure_ascii=True)[1:-1]  # as read and as written with escapes
            for k in secret_kinds(text) + (secret_kinds(escaped) if escaped != text else []):
                if k not in kinds:
                    kinds.append(k)
        if any(isinstance(entry[f], str) and RANDOM_VALUE.search(entry[f]) for f in ("target", "actor", "outcome", "confirmed")):
            kinds.append("a long random-looking value (like a key or token)")
        if kinds:
            found.append(f"entry {position} holds {' and '.join(kinds)} (value not shown)")
        entries.append(entry)
    if secret_kinds(header):
        found.append("the header holds " + " and ".join(secret_kinds(header)) + " (value not shown)")
    if latest is not None:
        found += latest_problems(latest, lines)
    if expect is not None:
        number, prefix = expect
        if not 1 <= number <= len(lines):
            found.append(f"the saved fingerprint is for entry {number}, but the log has entries 1 to {len(lines)}")
        elif not sha(lines[number - 1]).startswith(prefix):
            found.append(f"entry {number} now has fingerprint {sha(lines[number - 1])[:12]}, but the fingerprint "
                         f"saved earlier is {prefix[:12]}: entry {number} or an entry before it was rewritten")
    return found


def is_number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def valid_time(value: object) -> bool:
    """A UTC time in the log's form that is also a real date and time."""
    if not isinstance(value, str) or not TIME.fullmatch(value):
        return False
    try:
        dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def entry_problems(entry: dict, position: int, earlier: list[dict]) -> list[str]:
    """Checks on one entry's own fields and on its references to earlier entries."""
    found = []
    action = entry["action"]
    if action not in ACTIONS:
        return [f"entry {position}: action {plain(action)} is not one of {', '.join(ACTIONS)}"]
    for field in ("target", "actor", "outcome", "confirmed"):
        value = entry[field]
        if not isinstance(value, str) or not value.strip():
            found.append(f"entry {position}: {field} is empty or not text")
        elif len(value) > LIMITS[field]:
            found.append(f"entry {position}: {field} is longer than {LIMITS[field]} characters")
    if not valid_time(entry["time"]):
        found.append(f"entry {position}: time is not a real UTC time like 2026-12-04T14:05:00Z")
    elif earlier and valid_time(earlier[-1]["time"]) and entry["time"] < earlier[-1]["time"]:
        found.append(f"entry {position}: its time {entry['time']} is earlier than entry {position - 1}'s "
                     f"{earlier[-1]['time']} (out of order)")
    if not isinstance(entry["prev"], str) or not HEX64.fullmatch(entry["prev"]):
        found.append(f"entry {position}: prev is not a SHA-256 fingerprint")
    if isinstance(entry["target"], str) and entry["target"] and not TARGET.fullmatch(entry["target"]):
        found.append(f"entry {position}: target must be an identifier, like KAN-8 or 'KAN (new story)', "
                     f"never an item's text")
    if isinstance(entry["actor"], str) and entry["actor"] and not ACTOR.fullmatch(entry["actor"]):
        found.append(f"entry {position}: actor must read '<name> via <tool>' or 'Claude Code (agent), asked by <name>'")
    named = re.search(r"new story from entry ([0-9]+)\)$", entry["target"]) if isinstance(entry["target"], str) else None
    if named and not (1 <= int(named.group(1)) < position and earlier[int(named.group(1)) - 1]["action"] == "preview"):
        found.append(f"entry {position}: its target names entry {named.group(1)}, which is not an earlier preview")
    refs = entry["refs"]
    if not isinstance(refs, dict):
        return found + [f"entry {position}: refs is not an object"]
    for name in ("preview", "failure", "corrects"):
        if name in refs and (not is_number(refs[name]) or not 1 <= refs[name] < position):
            found.append(f"entry {position}: refs.{name} must name an earlier entry by its number")
    unknown = set(refs) - ALLOWED_REFS[action]
    if unknown:
        found.append(f"entry {position}: a {action} entry may not carry "
                     f"{', '.join('refs.' + plain(name, 20) for name in sorted(unknown, key=str))}")
    if "payload" in refs and not (isinstance(refs["payload"], str) and re.fullmatch(r"[0-9a-f]{12}", refs["payload"])):
        found.append(f"entry {position}: refs.payload must be 12 lower-case hex characters")
    confirmed = entry["confirmed"] if isinstance(entry["confirmed"], str) else ""

    def ref(name: str, kind: str) -> dict | None:
        number = refs.get(name)
        if not is_number(number) or not 1 <= number < position:
            found.append(f"entry {position}: refs.{name} must name an earlier entry")
            return None
        target = earlier[number - 1]
        if target["action"] != kind:
            found.append(f"entry {position}: refs.{name} points at entry {number}, a {plain(target['action'], 20)}, "
                         f"not a {kind}")
            return None
        return target

    def from_preview() -> dict | None:
        """The preview this entry came from; what was sent must be what that preview showed, to the
        same project, and a target 'new story from entry N' must name that preview."""
        preview = ref("preview", "preview")
        if preview is None:
            return None
        if isinstance(entry["target"], str) and isinstance(preview["target"], str):
            project = re.match(r"[A-Z][A-Z0-9]*", entry["target"])
            shown_in = re.match(r"[A-Z][A-Z0-9]*", preview["target"])
            if project and shown_in and project.group() != shown_in.group():
                found.append(f"entry {position}: its target is in project {plain(project.group(), 12)}, but the preview it "
                             f"names (entry {refs['preview']}) was for {plain(preview['target'].split(' ')[0], 12)}")
            named = re.search(r"new story from entry ([0-9]+)\)$", entry["target"])
            if named and int(named.group(1)) != refs["preview"]:
                found.append(f"entry {position}: its target says 'from entry {named.group(1)}', but refs.preview "
                             f"is {refs['preview']}")
        shown = preview["refs"].get("payload") if isinstance(preview["refs"], dict) else None
        if refs.get("payload") != shown:
            found.append(f"entry {position}: its payload fingerprint does not match the preview it names "
                         f"(entry {refs['preview']}): what was sent is not what was shown")
        return preview

    def typed_code() -> None:
        match = TYPED.fullmatch(confirmed)
        who = ACTOR.fullmatch(entry["actor"]) if isinstance(entry["actor"], str) else None
        if not match:
            found.append(f"entry {position}: confirmed must read 'yes, <name> typed code <code> <n> s after the preview'")
            return
        preview = earlier[refs["preview"] - 1] if is_number(refs.get("preview")) and 1 <= refs["preview"] < position else None
        if preview is not None and valid_time(preview["time"]) and valid_time(entry["time"]):
            elapsed = (dt.datetime.strptime(entry["time"], "%Y-%m-%dT%H:%M:%SZ")
                       - dt.datetime.strptime(preview["time"], "%Y-%m-%dT%H:%M:%SZ")).total_seconds()
            if int(match.group("wait")) > elapsed + 1:
                found.append(f"entry {position}: it says the code was typed {match.group('wait')} s after the "
                             f"preview, but it was written {int(elapsed)} s after it")
        if isinstance(refs.get("payload"), str) and match.group("code") != refs["payload"][:8]:
            found.append(f"entry {position}: the code typed ({match.group('code')}) is not the code its preview showed")
        if who is not None and who.group("boss") is not None:
            found.append(f"entry {position}: an agent ran this, and only a person may confirm a send")
        elif who is not None and who.group("person") != match.group("who"):
            found.append(f"entry {position}: the person who typed the code must be the person in actor")

    def first_outcome() -> None:
        """One preview, one confirmation, one send: a preview is acted on (or declined) once."""
        for number, other in enumerate(earlier, start=1):
            if (other["action"] in ("write", "failure") and isinstance(other["refs"], dict)
                    and other["refs"].get("preview") == refs.get("preview")):
                found.append(f"entry {position}: preview {plain(refs.get('preview'))} was already acted on in entry {number}; "
                             f"a new send needs a new preview")
                return

    if action == "read" and confirmed != "not needed (read)":
        found.append(f"entry {position}: a read entry's confirmed must be 'not needed (read)'")
    elif action == "preview":
        if confirmed != "waiting for a person":
            found.append(f"entry {position}: a preview entry's confirmed must be 'waiting for a person'")
        if "payload" not in refs:
            found.append(f"entry {position}: a preview must give refs.payload, the payload's fingerprint")
    elif action == "write":
        if isinstance(entry["target"], str) and not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}-[0-9]{1,7}", entry["target"]):
            found.append(f"entry {position}: a write's target must be the key of the story it created, like KAN-8")
        from_preview()
        typed_code()
        first_outcome()
    elif action == "failure":
        if confirmed == "not needed (read)":
            if "preview" in refs or "payload" in refs:
                found.append(f"entry {position}: a failed read carries no preview or payload reference")
            if "failure" in refs:  # a recovery's own check that failed names the failure it was checking
                checked = ref("failure", "failure")
                if checked is not None and not str(checked["confirmed"]).startswith("yes, "):
                    found.append(f"entry {position}: refs.failure must name a confirmed send that failed")
        elif confirmed.startswith("yes, ") or re.fullmatch(r"no, \S.{2,}", confirmed):
            if "failure" in refs:
                found.append(f"entry {position}: only a recovery, or a failed recovery check, may carry refs.failure")
            from_preview()
            first_outcome()
            if confirmed.startswith("yes, "):
                typed_code()
        else:
            found.append(f"entry {position}: a failure entry's confirmed must be 'not needed (read)' (a failed read), "
                         f"'yes, ...' (a confirmed send that failed) or 'no, <why>' (a send the person did not confirm)")
    elif action == "recovery":
        if confirmed != "not needed (no new write)":
            found.append(f"entry {position}: a recovery entry's confirmed must be 'not needed (no new write)'")
        failure = ref("failure", "failure")
        if failure is not None:
            if not str(failure["confirmed"]).startswith("yes, "):
                found.append(f"entry {position}: it recovers entry {refs['failure']}, which was not a confirmed send "
                             f"with an unknown outcome")
            elif isinstance(failure["refs"], dict) and refs.get("preview") != failure["refs"].get("preview"):
                found.append(f"entry {position}: it names preview {plain(refs.get('preview'), 20)}, but the "
                             f"failure it recovers came from preview {plain(failure['refs'].get('preview'), 20)}")
        from_preview()
        if "corrects" in refs and is_number(refs["corrects"]) and 1 <= refs["corrects"] < position:
            corrected = earlier[refs["corrects"] - 1]
            if not (corrected["action"] == "recovery" and isinstance(corrected["refs"], dict)
                    and corrected["refs"].get("failure") == refs.get("failure")):
                found.append(f"entry {position}: a recovery may only correct an earlier recovery of the same "
                             f"failure (entry {refs['corrects']} is not one)")

        # A recovery is replaced only by a later recovery of the same failure that corrects it
        # (collected in one pass, so a long log still checks quickly).
        replaced_ones = {o["refs"].get("corrects") for o in earlier
                         if o["action"] == "recovery" and isinstance(o["refs"], dict)
                         and o["refs"].get("failure") == refs.get("failure") and is_number(o["refs"].get("corrects"))}

        def replaced(number: int) -> bool:
            return number in replaced_ones

        for number, other in enumerate(earlier, start=1):  # one standing answer per failure
            if (other["action"] == "recovery" and isinstance(other["refs"], dict)
                    and other["refs"].get("failure") == refs.get("failure") and refs.get("corrects") != number
                    and not replaced(number)):
                found.append(f"entry {position}: failure {plain(refs.get('failure'))} was already settled in entry {number}; "
                             f"a different answer must correct it (refs.corrects = {number})")
                break
    if "corrects" in refs:  # a correction is a new entry that names the one it corrects, about the same thing
        if not is_number(refs["corrects"]) or not 1 <= refs["corrects"] < position:
            found.append(f"entry {position}: refs.corrects must name an earlier entry")
        elif action == "read" and earlier[refs["corrects"] - 1]["target"] != entry["target"]:
            found.append(f"entry {position}: a read that corrects an entry has the same target as that entry "
                         f"(entry {refs['corrects']})")
        elif action == "read" and earlier[refs["corrects"] - 1]["confirmed"] != "not needed (read)":
            found.append(f"entry {position}: a read may only correct an earlier read (entry {refs['corrects']} is a "
                         f"{plain(earlier[refs['corrects'] - 1]['action'], 20)}; a send's outcome is settled "
                         f"with settle)")
    return found


def latest_problems(latest: dict, lines: list[str]) -> list[str]:
    if latest is MISSING:
        return ["the latest-entry record is missing" + (" (a log with entries always has one)" if lines else "")]
    if latest is UNREADABLE:
        return ["the latest-entry record could not be read (check its permissions)"]
    count, last = latest.get("entries"), latest.get("last")
    if not is_number(count) or not isinstance(last, str):
        return ["the latest-entry record is not in the form the tool writes"]
    if len(lines) < count:
        return [f"the log ends at entry {len(lines)}, but the latest-entry record says {count} entries were "
                f"written: entries after entry {len(lines)} were removed"]
    if len(lines) > count:
        return [f"the log has entries after entry {count}, the last one the latest-entry "
                f"record knows: either a run stopped between writing the entry and the record, or they were "
                f"added without the tool"]
    if count and sha(lines[-1]) != last:
        return [f"entry {count}'s fingerprint is {sha(lines[-1])[:12]}, but the latest-entry record says "
                f"{fingerprint_shown(last)}: the last entry was changed"]
    return []


def read_latest(log: Path) -> dict:
    """The latest-entry record; MISSING if there is none, {} if it is unreadable."""
    path = latest_path(log)
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return MISSING
    except OSError:
        return UNREADABLE
    if not stat.S_ISREG(mode):
        return UNREADABLE  # a link, folder or pipe in its place is never read (a pipe would wait forever)
    try:
        text = read_text(path)
    except (OSError, ValueError):
        return UNREADABLE
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def write_atomically(path: Path, text: str) -> None:
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temp, 0o644)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def append(log: Path, action: str, target: str, actor: str, outcome: str, confirmed: str,
           refs: dict | None = None, dry_run: bool = False) -> int:
    """Adds one entry to the end of the log and returns its number. With dry_run, only says
    whether it would: the same checks, the number it would get, and nothing written.

    Refuses (writing nothing) if the log already fails its check, or if the new entry would fail
    it: a bad field, a reference to the wrong kind of entry, or a credential in any field. A new
    log is started only where there is no log file and no latest-entry record at all."""
    for name, value in (("action", action), ("target", target), ("actor", actor), ("outcome", outcome),
                        ("confirmed", confirmed)):
        if not isinstance(value, str):
            raise Refused(f"the new entry's {name} is not text")
        if any(c in value for c in "\n\r\x0b\x0c\x1c\x1d\x1e\x85  "):
            raise Refused(f"the new entry's {name} has a line break")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise Refused(f"the new entry's {name} is not valid text") from None
    refs = dict(refs or {})
    if not all(isinstance(k, str) and (is_number(v) or isinstance(v, str)) for k, v in refs.items()):
        raise Refused("the new entry's refs must map names to entry numbers or fingerprints")
    if not log.parent.is_dir():
        raise Refused(f"the folder for {log.name} does not exist")
    if log.exists() and not log.is_file():
        raise Refused(f"{log.name} exists but is not a file")
    if dry_run and not log.exists():
        if latest_path(log).exists():
            raise Refused(f"{log.name} is missing but its latest-entry record exists")
        text = HEADER
        after = problems(text + INDENT + entry_line({
            "n": 1, "time": now(), "action": action, "target": target, "actor": actor, "outcome": outcome,
            "confirmed": confirmed, "refs": refs, "prev": sha(text)}) + "\n", None)
        if after:
            raise Refused(f"will not write this entry: {after[0]}")
        return 1
    if not log.exists() and latest_path(log).exists():
        raise Refused(f"{log.name} is missing but its latest-entry record exists: the log was deleted, "
                      f"so a new one will not be started in its place")
    for _ in range(10):
        existed = os.path.lexists(log)
        if existed and not stat.S_ISREG(os.lstat(log).st_mode):
            raise Refused(f"{log.name} is a link, folder or other non-file; the log must be an ordinary file")
        try:
            # O_NOFOLLOW: a link put in the log's place is refused, never written through to another file
            fd = os.open(log, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o644)
        except OSError as e:
            if e.errno == errno.ELOOP:
                raise Refused(f"{log.name} is a link; the log must be an ordinary file") from None
            raise
        with os.fdopen(fd, "a+b") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                same = os.stat(log).st_ino == os.fstat(f.fileno()).st_ino
            except FileNotFoundError:
                same = False
            if not same:  # another run removed the file while this one waited for it: open it again
                continue
            made_here = not existed and os.fstat(f.fileno()).st_size == 0
            try:
                f.seek(0)
                try:
                    text = f.read().decode("utf-8")
                except UnicodeDecodeError:
                    raise Refused(f"will not add to {log.name}: it is not valid UTF-8 text") from None
                latest = read_latest(log)
                new = not text and latest is MISSING
                if new:
                    text, latest = HEADER, {"entries": 0, "last": ""}
                before = problems(text, latest)
                if before:
                    raise Refused(f"will not add to {log.name}: it fails its check ({before[0]})")
                _, lines = split(text)
                entry = {
                    "n": len(lines) + 1, "time": now(), "action": action, "target": target, "actor": actor,
                    "outcome": outcome, "confirmed": confirmed, "refs": refs,
                    "prev": sha(lines[-1]) if lines else sha(text),
                }
                line = entry_line(entry)
                after = problems(text + INDENT + line + "\n", None)
                if after:
                    raise Refused(f"will not write this entry: {after[0]}")
                if dry_run:
                    return entry["n"]
                size = f.seek(0, os.SEEK_END)
                # From here until the record is written, Ctrl-C and stop signals wait, so neither
                # can land between the two and make a clean log look tampered with.
                blocked = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGHUP, signal.SIGTERM})
                try:
                    try:
                        # Written straight to the file, not through a buffer: after a partial write (a full
                        # disk) no bytes are left waiting to be retried, so the take-back below can cut the
                        # file back to its old size.
                        data = memoryview(((HEADER if new else "") + INDENT + line + "\n").encode("utf-8"))
                        while data:
                            data = data[os.write(f.fileno(), data):]
                        os.fsync(f.fileno())
                        write_atomically(latest_path(log), json.dumps({"log": log.name, "entries": entry["n"],
                                                                       "last": sha(line)}, indent=2) + "\n")
                    except BaseException as e:
                        # Take the line back only if the record was not replaced: an interruption that
                        # lands after the record is written must leave the entry and its record together.
                        done = read_latest(log)
                        if not (isinstance(done, dict) and done.get("entries") == entry["n"]
                                and done.get("last") == sha(line)):
                            os.ftruncate(f.fileno(), size)
                            os.fsync(f.fileno())
                            raise
                        if not isinstance(e, Exception):
                            raise  # Ctrl-C or exit: the entry and its record are both written
                        # Otherwise only a tidy-up step failed after both were written: the entry stands.
                finally:
                    signal.pthread_sigmask(signal.SIG_SETMASK, blocked)
                return entry["n"]
            except BaseException:
                if made_here and os.fstat(f.fileno()).st_size == 0:
                    log.unlink()  # a run that wrote nothing leaves no empty log of its own (still holding the lock)
                raise
    raise Refused(f"{log.name} kept being removed while this run waited for it; nothing was written")


SENTENCE = re.compile(r"[A-Za-z0-9 .,;:()'/\-]+")


NEAR_CREDENTIAL = re.compile(
    r"(?i)\b(?:pass(?:words?|wd|codes?|phrases?)?|pw|pwd|pin|tokens?|secrets?|credentials?|creds|keys?|login)\b"
    r"(?:(?:[^\w-]+[\w-]+){0,3}?[^\w-]+(?=[A-Za-z]*[0-9])(?=[0-9]*[A-Za-z])[A-Za-z0-9]{4,}\b"
    r"|[^\w-]+(?:(?:is|was)\s+)?[0-9]{4,}\b)")


def plain_sentence(text: str) -> None:
    """A sentence a person types into correct or settle: words and plain punctuation only, so a
    pasted setting, JSON, command or address (with = " { @ and the like) is refused, and so is a
    password-like word (8 or more characters mixing letters and digits, other than a marker label)."""
    if not SENTENCE.fullmatch(text):
        raise Refused("the outcome may hold only letters, digits, spaces and . , ; : ( ) ' / - "
                      "(nothing pasted from a setting, command or error body)")
    if re.search(r":[^\s]", re.sub(r"\b[0-9]{1,2}:[0-9]{2}\b", "", text)):
        raise Refused("the outcome has a ':' joined to the next word (like name:password); put a space after it")
    if NEAR_CREDENTIAL.search(text):
        raise Refused("the outcome has a value next to a word like password, token or key; describe what "
                      "happened without the value")
    for word in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", text):
        if (len(word) >= 8 and re.search(r"[A-Za-z]", word) and re.search(r"[0-9]", word)
                and not re.fullmatch(r"gtq-[0-9a-f]{8}|[A-Z][A-Z0-9]{1,9}-[0-9]{1,7}", word)):
            raise Refused("the outcome has a word that mixes letters and digits like a password; describe it instead")


def person() -> str:
    """Who is running this: Git's user.name. Refuses rather than fall back to the login name,
    which is also the home folder's name and has no place in a shared log."""
    try:
        name = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    if not name:
        raise Refused("set your name first (git config user.name \"Your Name\"): the log records who asked")
    return name


def actor(tool: str) -> str:
    """Who asked, as the log records it: the person, or an agent acting for them."""
    if os.environ.get("CLAUDECODE"):
        return f"Claude Code (agent), asked by {person()}"
    return f"{person()} via {tool}"


def why(error: BaseException) -> str:
    """An error's reason without a full path (an OSError names only the file)."""
    if isinstance(error, OSError) and error.strerror:
        return f"{error.strerror}: {Path(error.filename).name}" if error.filename else error.strerror
    return str(error)


def parse_expect(value: str) -> tuple[int, str]:
    match = re.fullmatch(r"([1-9]\d*):([0-9a-f]{12,64})", value)
    if not match:
        raise argparse.ArgumentTypeError("use ENTRY:FINGERPRINT, e.g. 6:3f9a1c2e7b10 (12 to 64 hex characters)")
    return int(match.group(1)), match.group(2)


def shown(log: Path) -> str:
    """The log's path as printed: relative to the current folder when inside it, else as given."""
    try:
        return str(log.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(log)


def cmd_check(log: Path, expect: tuple[int, str] | None) -> int:
    if not log.is_file():
        print(f"CHECK FAILED: {printable(shown(log))} {'is not a file' if log.exists() else 'does not exist'}")
        return 1
    try:
        with reading(log):
            text, latest = read_text(log), read_latest(log)
    except FileNotFoundError:
        print(f"CHECK FAILED: {printable(shown(log))} does not exist")
        return 1
    except (ValueError, OSError) as e:
        print(f"CHECK FAILED: {printable(shown(log))}\n  - {printable(e if isinstance(e, ValueError) else 'it could not be read (check its permissions)')}")
        return 1
    if not text and latest is MISSING:
        print(f"CHECK FAILED: {printable(shown(log))} is empty (a run may be starting it; check again in a moment)")
        return 1
    found = problems(text, latest, expect)
    if found:
        print(f"CHECK FAILED: {printable(shown(log))}")
        for problem in found:
            print(f"  - {printable(problem)}")
        return 1
    _, lines = split(text)
    last = sha(lines[-1])[:12] if lines else "none"
    print(f"CHECK PASSED: {printable(shown(log))}: {len(lines)} entries, chain intact, times in order, references valid, "
          f"matches the latest-entry record, no credential shape found; last entry {len(lines)}:{last}")
    return 0


def fingerprint_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "absent"


def cmd_prove(log: Path) -> int:
    """Tampers with copies of the log in five ways and shows each caught; the log is not touched."""
    local = dt.datetime.now().astimezone()
    print(f"audit-log.py {VERSION} prove-append-only: {printable(shown(log))}")
    print(f"run at {local.strftime('%m-%d-%Y %-I:%M:%S %p')} local ({now()})")
    if not log.is_file() or not latest_path(log).is_file():
        print("STOPPED: the log or its latest-entry record does not exist")
        return 1
    try:
        with reading(log):
            text, latest = read_text(log), read_latest(log)
            before = (fingerprint_file(log), fingerprint_file(latest_path(log)))
    except (ValueError, OSError) as e:
        print(f"STOPPED: {printable(e if isinstance(e, ValueError) else 'the log or its record could not be read')}")
        return 1
    print(f"real log, before:      sha256 {before[0]}")
    print(f"latest-entry record:   sha256 {before[1]}")
    found = problems(text, latest)
    if found:
        print(f"STOPPED: the real log does not check clean to begin with: {printable(found[0])}")
        return 1
    header, lines = split(text)
    if len(lines) < 4:
        print("STOPPED: the proof needs at least 4 entries")
        return 1
    anchor = (len(lines), sha(lines[-1])[:12])
    print(f"1. Check the real log: clean, {len(lines)} entries; last entry {anchor[0]}:{anchor[1]} "
          f"(saved here as the anchor for the last case)")

    def edited(i: int, char: str) -> list[str]:
        """Entry i+1 with the last character of its outcome changed: the bytes a hand edit would leave."""
        copy = list(lines)
        entry = json.loads(copy[i])
        entry["outcome"] = entry["outcome"][:-1] + char
        copy[i] = entry_line(entry)
        return copy

    def rewritten(i: int, char: str) -> tuple[list[str], dict]:
        """Edit entry i+1, then re-compute every later fingerprint and the record, as a careful forger would."""
        copy = edited(i, char)
        for j in range(i + 1, len(copy)):
            entry = json.loads(copy[j])
            entry["prev"] = sha(copy[j - 1])
            copy[j] = entry_line(entry)
        return copy, {"log": log.name, "entries": len(copy), "last": sha(copy[-1])}

    # The forgery must be one the checker would otherwise accept (step 6 shows the limit), so pick a
    # character the checker still accepts in entry 3 (a letter can turn "token: 401" into a credential shape).
    char = None
    for candidate in "XYZQ0123":
        if json.loads(lines[2])["outcome"][-1:] == candidate:
            continue
        copy, record = rewritten(2, candidate)
        if not problems(header + "".join(INDENT + line + "\n" for line in copy), record):
            char = candidate
            break
    if char is None:
        print("STOPPED: no one-character edit of entry 3's outcome leaves it valid, so step 6 cannot be shown")
        return 1
    full, full_latest = rewritten(2, char)
    swapped = list(lines)
    swapped[1], swapped[2] = swapped[2], swapped[1]
    cases = [
        ("Change one character of entry 3's outcome (as a hand edit would)", edited(2, char), None, None),
        ("Delete entry 3", lines[:2] + lines[3:], None, None),
        (f"Delete the last entry (entry {len(lines)})", lines[:-1], None, None),
        ("Swap entries 2 and 3", swapped, None, None),
        ("Change entry 3 and re-compute every later fingerprint and the latest-entry record "
         "(check alone, no saved fingerprint)", full, full_latest, None),
        ("The same forgery, checked against the fingerprint saved in step 1", full, full_latest, anchor),
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="audit-log-proof-") as tmp:
        for number, (title, copy, copy_latest, expect) in enumerate(cases, start=2):
            folder = Path(tmp) / f"case-{number}"
            folder.mkdir()
            target = folder / log.name
            target.write_text(header + "".join(INDENT + line + "\n" for line in copy), encoding="utf-8")
            if copy_latest is None:
                shutil.copyfile(latest_path(log), latest_path(target))
            else:
                latest_path(target).write_text(json.dumps(copy_latest, indent=2) + "\n", encoding="utf-8")
            found = problems(read_text(target), read_latest(target), expect)
            limit = expect is None and copy_latest is not None
            if limit:
                verdict = "NOT CAUGHT, as expected: this is the stated limit" if not found else "CAUGHT"
                results.append(not found)
            else:
                verdict = "CAUGHT" if found else "MISSED"
                results.append(bool(found))
            print(f"{number}. {title} (on a copy): {verdict}")
            for problem in found[:3]:
                print(f"     - {printable(problem)}")
            if number == 2:
                frozen = fingerprint_file(target)
                try:
                    append(target, "read", "KAN-7", "proof run via audit-log.py", "should not be written",
                           "not needed (read)")
                    print("     - the tool ADDED an entry to the tampered copy")
                    results.append(False)
                except Refused as e:
                    unchanged = fingerprint_file(target) == frozen
                    print(f"     - adding an entry through the tool: REFUSED ({printable(e)}); copy "
                          f"{'unchanged' if unchanged else 'CHANGED'}")
                    results.append(unchanged)
    with reading(log):
        after = (fingerprint_file(log), fingerprint_file(latest_path(log)))
        clean = not problems(read_text(log), read_latest(log))
    same = after == before
    print(f"real log, after:       sha256 {after[0]}")
    print(f"latest-entry record:   sha256 {after[1]}")
    print(f"8. The real log and its record are {'UNCHANGED' if same else 'CHANGED'} "
          f"(fingerprints {'match' if same else 'differ'} before and after); the copies were deleted")
    ok = all(results) and same and clean
    print("RESULT: every one of these tamperings was caught or refused except the stated limit (step 6, caught in step 7), "
          "and the log is unchanged" if ok else "RESULT: FAILED (see above)")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check an append-only audit log, or prove that it is one.")
    ap.add_argument("--version", action="version", version=f"audit-log.py {VERSION}")
    sub = ap.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="re-compute the chain and report the first place it breaks")
    check.add_argument("log", type=Path)
    check.add_argument("--expect", type=parse_expect, metavar="ENTRY:FINGERPRINT",
                       help="also require this entry to have this fingerprint (saved earlier, e.g. in evidence)")
    prove = sub.add_parser("prove-append-only", help="tamper with copies and show each tampering caught")
    prove.add_argument("log", type=Path)
    correct = sub.add_parser("correct", help="add a correction: a new read entry that names the entry it corrects")
    correct.add_argument("log", type=Path)
    correct.add_argument("--corrects", type=int, required=True, metavar="N", help="the entry being corrected")
    correct.add_argument("--target", required=True, help="what was re-checked, by identifier (e.g. KAN-9)")
    correct.add_argument("--outcome", required=True, help="what is actually true, in a sentence")
    settle = sub.add_parser("settle", help="record what a person found out about a send whose outcome was unknown")
    settle.add_argument("log", type=Path)
    settle.add_argument("--failure", type=int, required=True, metavar="N", help="the failure entry being settled")
    settle.add_argument("--target", required=True, help="the key found (e.g. KAN-9), or 'KAN (new story from entry N)'")
    settle.add_argument("--outcome", required=True, help="what the person found, in a sentence (no item text)")
    settle.add_argument("--corrects", type=int, metavar="N", help="an earlier recovery of the same failure this replaces")
    args = ap.parse_args(argv)
    if args.command == "settle":
        try:
            if os.path.lexists(args.log) and not stat.S_ISREG(os.lstat(args.log).st_mode):
                raise Refused(f"{args.log.name} exists but is not a file")
            with reading(args.log):  # waits for a run that is part-way through adding an entry
                _, lines = split(read_text(args.log))
            if not 1 <= args.failure <= len(lines):
                raise Refused(f"entry {args.failure} does not exist (the log has entries 1 to {len(lines)})")
            failure = json.loads(lines[args.failure - 1])
            if not isinstance(failure, dict) or failure.get("action") != "failure" or not isinstance(failure.get("refs"), dict):
                raise Refused(f"entry {args.failure} is not a failure")
            refs = {"failure": args.failure, "preview": failure["refs"].get("preview"),
                    "payload": failure["refs"].get("payload")}
            if args.corrects is not None:
                refs["corrects"] = args.corrects
            plain_sentence(args.outcome)
            number = append(args.log, "recovery", args.target, actor("audit-log.py"), args.outcome,
                            "not needed (no new write)", {k: v for k, v in refs.items() if v is not None})
        except (Refused, OSError, ValueError, RecursionError) as e:
            print(f"REFUSED: {printable(why(e))}")
            return 1
        print(f"ADDED: entry {number}, settling entry {args.failure}")
        return 0
    if args.command == "check":
        return cmd_check(args.log, args.expect)
    if args.command == "correct":
        try:
            plain_sentence(args.outcome)
            number = append(args.log, "read", args.target, actor("audit-log.py"), args.outcome, "not needed (read)",
                            {"corrects": args.corrects})
        except (Refused, OSError, ValueError, RecursionError) as e:
            print(f"REFUSED: {printable(why(e))}")
            return 1
        print(f"ADDED: entry {number}, a correction of entry {args.corrects}")
        return 0
    return cmd_prove(args.log)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nSTOPPED (Ctrl-C).")
        sys.exit(130)
    except Exception as e:  # never a traceback: it would print file paths
        print(f"STOPPED: unexpected {type(e).__name__}")
        sys.exit(1)
