#!/usr/bin/env python3
"""Check candidate work items against the meeting record they were extracted from.

    check-work-items.py check  [--items FILE] [--transcript FILE]
    check-work-items.py prove  [--items FILE] [--transcript FILE]

`check` reads both files and reports every problem it finds; it exits 0 only if there are none:
  - the items file has only the expected sections: items headed `## WI-<n> · <title>`, and one
    `## Left out` table; any other heading, or a line inside an item that is not one of its fields,
    is a problem (so a misnamed item or a stray sentence cannot slip past); so are raw HTML, HTML
    entities, links, indented or underlined headings, free text that starts with a Markdown block
    marker (it could render as a fake item), and any character outside printable ASCII and a few
    typographic marks (invisible or look-alike characters could hide text);
  - every item has a title, a one-sentence intent, at least one citation and a "Not said" list;
  - every cited utterance exists in the transcript (criterion 1);
  - every utterance is either cited by an item or listed under "Left out" with a reason that starts
    with one of the kinds in the extraction rules, and never both, so nothing is skipped silently;
  - the transcript is unchanged: its SHA-256 matches the copy committed in Git (criterion 5).
Last, both files are rendered with the quest app's own CommonMark renderer (markdown-it-py) and
compared with what was parsed: the headings, item fields and Left out rows a reader sees, and the
transcript rows' ids, times and speakers, must be exactly the ones that were checked.
It then prints, for each item, the transcript line of every utterance it cites, so a reviewer can
trace it (criterion 7).

`prove` breaks copies of the two files in a temporary folder, one way at a time, and shows that
`check` reports the expected problem for each break. The real files are fingerprinted before and
after and never written.

This tool reads two local files and Git; it makes no network connection and writes to no tracker
(criterion 6). It never prints an utterance's text, only its identifier, time, speaker and line,
because the transcript is untrusted third-party input. It cannot judge meaning: whether an item's
intent adds scope its citations do not support (criterion 2) is for a person to review.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

try:  # the quest app's own CommonMark renderer (pyproject.toml), used to see what a reader sees
    from markdown_it import MarkdownIt
except ImportError:  # pragma: no cover
    MarkdownIt = None

VERSION = "1.21.0"
ITEMS = Path("participant/context/transcripts/sample-meeting.work-items.md")
TRANSCRIPT = Path("participant/context/transcripts/sample-meeting.md")
UTTERANCE_ROW = re.compile(r"^\| (U[0-9]{3}) \| ([0-9]{2}:[0-9]{2}:[0-9]{2}) \| ([^|]+?) \| (.+) \|$")
TRANSCRIPT_HEADER = "| Id | Time | Speaker | Utterance |"
LEFT_OUT_HEADER = "| Utterances | Reason |"
LEFT_OUT_ROW = re.compile(r"^\|\s*(U[0-9]{3}(?:, U[0-9]{3})*)\s*\|\s*(.+?)\s*\|$")  # padding allowed
ITEM_HEADING = re.compile(r"^## (WI-[0-9]{1,4}) · (.*)$")  # up to WI-9999
FIELD = re.compile(r"^- \*\*(Intent|Cites|Not said):\*\* ?(.*)$")
PIPE = re.compile(r"(?<!\\)\|")  # a pipe that is not escaped: it starts a new table cell
UTTERANCE_ID = re.compile(r"\bU[0-9]{3}\b")
FIELDS = ("Intent", "Cites", "Not said")
# Printable ASCII plus a few typographic marks. Anything else (zero-width or other invisible
# characters, look-alike letters, wide or small full stops) could hide or disguise text.
ALLOWED_EXTRA = "\u00b7\u2013\u2014\u2018\u2019\u201c\u201d\u2026"  # · – — ‘ ’ “ ” …
# Free text (the introduction, the sentence before the Left out table, a wrapped field) must be plain
# prose: a line starting with a Markdown block marker could render as a heading, quote, list or table.
BLOCK_MARKER = re.compile(r"^\s*(?:#{1,6}(?:\s|$)|>|(?=.*(?<!\\)\|)|[-*+](?:\s|$)|`{3}|~{3}|[0-9]+[.)](?:\s|$))")
# HTML entities and link syntax can show text the checks never saw, or hide text they did.
INLINE_TRICK = re.compile(r"&(?:#[0-9]+|#[xX][0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]*);|\]\(|!\[|\[\]|^\s*\[[^\]]*\]:")
REASON_KINDS = ("Already exists", "Out of scope", "Open question", "Commitment", "Test case",
                "Instruction-like content", "Meeting talk")
REASON = re.compile(r"^(?:" + "|".join(re.escape(k) for k in REASON_KINDS) + r")[.:](?: \S.*)?$")


def lines_of(text: str) -> list[str]:
    """The lines as Markdown sees them: split at line feeds only (after CR LF and CR become LF).
    str.splitlines() also splits at form feeds, separator and NEL characters, which Markdown does
    not, so a row hidden after one of them would be checked but never shown."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


class Unreadable(Exception):
    """A file could not be read as text."""


def printable(text: str, limit: int = 80) -> str:
    """Text from a file, safe to print: control and format characters (terminal escape codes)
    replaced."""
    clean = "".join(c if c.isprintable() else "?" for c in str(text))
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unreadable(f"{path.name} could not be read ({type(e).__name__})") from None


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_sha(data: bytes) -> str:
    """SHA-256 of a text file with its line endings read as LF, so a Windows checkout (where Git
    turns LF into CR LF) is not mistaken for an edit; any change to the text itself still shows."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def committed_sha(path: Path) -> str | None:
    """SHA-256 of the copy of `path` committed at HEAD in the repository that holds it, or None.
    Works whatever folder this is run from, and with an absolute path."""
    path = path.resolve()
    try:
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
        if top.returncode != 0:
            return None
        relative = path.relative_to(Path(top.stdout.strip()).resolve()).as_posix()
        shown = subprocess.run(["git", "-C", top.stdout.strip(), "show", f"HEAD:{relative}"],
                               capture_output=True, timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return text_sha(shown.stdout) if shown.returncode == 0 else None


def read_transcript(text: str) -> tuple[dict[str, tuple[int, str, str]], list[str]]:
    """Utterance id -> (line number, time, speaker), and any problems. The utterances are the rows of
    the one table headed `| Id | Time | Speaker | Utterance |`; every row in it must be in that
    form, every id must be new, and no other table row may appear in the file."""
    found: dict[str, tuple[int, str, str]] = {}
    problems: list[str] = []
    state = "before"  # before the table, at its separator, in its rows, or after it
    for number, line in enumerate(lines_of(text), start=1):
        bad = sorted({c for c in line if (ord(c) < 32 and c != "\t") or c in "\x7f\x85\u2028\u2029"})
        if bad:
            problems.append(f"transcript line {number}: a control or line-separator character "
                            f"({', '.join(f'U+{ord(c):04X}' for c in bad)}) that could hide a row")
        is_row = bool(PIPE.search(line))  # a table needs no leading pipe
        if state == "before":
            if line.strip() == TRANSCRIPT_HEADER:
                state = "separator"
            elif is_row:
                problems.append(f"transcript line {number}: a table row outside the utterance table")
        elif state == "separator":
            if not re.fullmatch(r"\|(?:\s*:?-+:?\s*\|){4}", line.strip()):
                problems.append(f"transcript line {number}: the utterance table has no separator row")
            state = "rows"
        elif state == "rows" and not line.strip():
            state = "after"
        elif state == "rows":
            match = UTTERANCE_ROW.match(line)
            if match and len(PIPE.findall(line)) != 5:
                problems.append(f"transcript line {number}: a row with more than four cells (a reader would "
                                f"not see the extra ones)")
            elif not match:
                problems.append(f"transcript line {number}: a row not in the form "
                                f"'| U001 | 00:00:04 | Speaker | Utterance |'")
            elif match.group(1) in found:
                problems.append(f"transcript: {match.group(1)} appears twice (lines {found[match.group(1)][0]} "
                                f"and {number})")
            else:
                found[match.group(1)] = (number, match.group(2), match.group(3).strip())
        elif is_row:
            problems.append(f"transcript line {number}: a table row outside the utterance table")
    if state == "before":
        problems.append(f"the transcript has no utterance table headed '{TRANSCRIPT_HEADER}'")
    if re.search(r"<[A-Za-z/!?]", text):
        problems.append("the transcript holds raw HTML or an autolink (it can hide rows from a reader)")
    table_lines = {line for line, _, _ in found.values()}
    for number, line in enumerate(lines_of(text), start=1):
        if number not in table_lines:
            for uid in sorted(ids_shown(readable(line)) - set(found)):
                problems.append(f"transcript line {number}: mentions {uid} outside the utterance table, "
                                f"which has no such row")
    return found, problems


def read_items(text: str) -> tuple[list[dict], dict[str, int], list[str]]:
    """The items, the utterances listed under "Left out" (id -> line) and any format problems.
    Every line is accounted for: a '# ' title first, free text until the first item, items with
    only their three fields, and last one '## Left out' section (a sentence, then its table)."""
    items: list[dict] = []
    left_out: dict[str, int] = {}
    problems: list[str] = []
    section = "introduction"  # "introduction", "item", "left out" or "unknown"
    table = None  # in Left out: None (before the table), "separator" or "rows"
    last = None  # the field a wrapped line continues
    lines = lines_of(text)
    if text.startswith("\ufeff"):
        problems.append("the items file starts with a byte-order mark (save it as UTF-8 without one)")
        lines[0] = lines[0][1:]
    first = next((line for line in lines if line.strip()), "")
    if not first.startswith("# "):
        problems.append("the items file does not start with a '# ' title")
    if "<!--" in text:
        problems.append("the items file holds an HTML comment (hidden when shown, so not allowed)")
    elif re.search(r"<[A-Za-z/!?]", text):
        problems.append("the items file holds raw HTML or an autolink (it can hide or reshape text, so not "
                        "allowed)")
    for number, line in enumerate(lines, start=1):
        odd = sorted({c for c in line if not (" " <= c <= "~" or c in ALLOWED_EXTRA)})
        if odd == ["\t"]:
            problems.append(f"line {number}: a tab (indent with spaces instead)")
        elif odd:
            problems.append(f"line {number}: a character outside the allowed set "
                            f"({', '.join(f'U+{ord(c):04X}' for c in odd)})")
        if INLINE_TRICK.search(line):
            problems.append(f"line {number}: an HTML entity or link syntax (it can show text the checks "
                            f"never saw, so not allowed)")
        if re.search(r"(?:\\| {2,}|\t)$", line) and line.strip():
            problems.append(f"line {number}: ends with a backslash or spaces, which Markdown shows as a "
                            f"line break (not allowed)")
        if line[:1] in (" ", "\t") and re.match(r"\s*#{1,6}(?:\s|$)", line):
            problems.append(f"line {number}: an indented heading (headings must start the line)")
        if re.fullmatch(r" {0,3}(?:=+|-+) *", line):
            problems.append(f"line {number}: a line of only '-' or '=' (it can turn the line above "
                            f"into a heading)")
    for number, line in enumerate(lines, start=1):
        if line.startswith("#"):
            last = None
            if section == "introduction" and line.startswith("# ") and line == first:
                if re.search(r"\bWI-[0-9]+", line):
                    problems.append(f"line {number}: an item number in the file's title (it could read as an item)")
                continue
            heading = ITEM_HEADING.match(line)
            if section == "left out":
                problems.append(f"line {number}: a heading after '## Left out' (it must be the last section)")
                section = "unknown"
            elif heading:
                items.append({"id": heading.group(1), "title": heading.group(2).strip(), "line": number})
                if heading.group(2) != heading.group(2).strip() or "  " in heading.group(2):
                    problems.append(f"{heading.group(1)}: the title has extra spaces")
                section = "item"
            elif line.strip() == "## Left out":
                section = "left out"
            else:
                problems.append(f"line {number}: an unexpected heading (an item must be headed "
                                f"'## WI-<n> · <title>')")
                section = "unknown"
            continue
        free = section == "introduction" or (section == "left out" and table is None and not line.startswith("|"))
        if free and re.search(r"\bWI-[0-9]+", line):
            problems.append(f"line {number}: an item number outside an item heading (it could read as an item)")
        if free and re.match(r"\s*[*_]", line):
            problems.append(f"line {number}: free text that starts with emphasis (a bold line can read as an "
                            f"item or a field)")
        if section == "introduction" and line.strip() and line != first and BLOCK_MARKER.match(line) \
                and not re.match(r"\s*(?:[02-9]|[1-9][0-9]+)[.)]\s", line):  # a real list shows when rendered
            problems.append(f"line {number}: the introduction must be plain text (this line has "
                            f"a Markdown block marker: a leading #, > or list mark, or a | that makes a table)")
        if section == "item":
            field = FIELD.match(line)
            if field:
                last = field.group(1)
                if last in items[-1]:
                    problems.append(f"{items[-1]['id']}: '{last}' is given twice")
                items[-1][last] = (field.group(2).strip(), number)
            elif line[:1] in (" ", "\t") and line.strip() and last:
                if BLOCK_MARKER.match(line) and not re.match(r"\s*(?:[02-9]|[1-9][0-9]+)[.)]\s", line):
                    problems.append(f"{items[-1]['id']}, line {number}: a wrapped line with "
                                    f"a Markdown block marker: a leading #, > or list mark, or a | that makes a table")
                value, start = items[-1][last]  # a field wrapped onto the next line
                items[-1][last] = ((value + " " + line.strip()).strip(), start)
            elif line.strip():
                problems.append(f"{items[-1]['id']}, line {number}: a line that is not one of the item's "
                                f"fields (Intent, Cites, Not said)")
                last = None
            else:
                last = None
        elif section == "left out" and line.strip():
            if table is None and not line.startswith("|"):
                if BLOCK_MARKER.match(line):
                    problems.append(f"Left out, line {number}: the text before the table must be plain text "
                                    f"(this line has a Markdown block marker: a leading #, > or list mark, or a | that makes a table)")
                continue  # the sentence introducing the table
            if table is None:
                if [c.strip() for c in line.strip().strip("|").split("|")] != ["Utterances", "Reason"]:
                    problems.append(f"Left out, line {number}: the table must be headed '{LEFT_OUT_HEADER}'")
                table = "separator"
            elif table == "separator":
                if not re.fullmatch(r"\|(?:\s*:?-+:?\s*\|){2}", line.strip()):
                    problems.append(f"Left out, line {number}: the table has no separator row")
                table = "rows"
            else:
                row = LEFT_OUT_ROW.match(line)
                if row and len(PIPE.findall(line)) != 3:
                    problems.append(f"Left out, line {number}: a row with more than two cells (a reader would "
                                    f"not see the extra ones)")
                    continue
                if not row:
                    problems.append(f"Left out, line {number}: a line that is not a row of the form "
                                    f"'| U001, U002 | reason |'")
                    continue
                ids = UTTERANCE_ID.findall(row.group(1))
                if not REASON.match(row.group(2).strip()):
                    problems.append(f"Left out, line {number}: {', '.join(ids)} has no reason (it must start "
                                    f"with one of the kinds in the rules: {', '.join(REASON_KINDS)})")
                for uid in ids:
                    if uid in left_out:
                        problems.append(f"Left out: {uid} is listed twice")
                    left_out[uid] = number
    if not any(line.strip() == "## Left out" for line in lines):
        problems.append("the items file has no '## Left out' section")
    return items, left_out, problems


def shown(token) -> str:
    """The text a reader sees for an inline token: emphasis marks dropped, a line break read as a
    space, inline code kept with its backticks. Anything else (an image, a link, HTML) is marked."""
    parts = []
    for child in token.children or []:
        if child.type == "text":
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif child.type == "code_inline":
            parts.append(f"`{child.content}`")
        elif child.type not in ("strong_open", "strong_close", "em_open", "em_close"):
            parts.append(f"<{child.type}>")
    return "".join(parts)


def readable(text_shown: str) -> str:
    """Shown text reduced to what a reader reads: code spans joined to their neighbours, runs of
    spaces as one, dashes alike, lower case."""
    text = unicodedata.normalize("NFKC", text_shown)  # wide letters and digits read as plain ones
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")  # invisible format characters
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text.replace("`", ""))  # every dash reads as a hyphen
    return re.sub(r"\s+", " ", text).lower()


ITEM_LIKE = re.compile(r"\bw[il1|][ \-#._/:]{0,3}[0-9]|\b(?:intent|cites|not said) ?:"
                       r"|\bcit(?:e|es|ed|ing|ation|ations)\b\W{0,3}(?:\w{1,30}\W{1,3})?u ?[-#]? ?[0-9o]{3}\b"
                       r"|\bcites? ?[-:]? ?u ?-? ?[0-9]{3}")
UTTERANCE_LIKE = re.compile(r"\bu ?[-#]? ?(?=[0-9o]*[0-9])([0-9o]{3})\b")  # U042, u 042, U-042, U#042, U0O9


def ids_shown(text_read: str) -> set[str]:
    """Utterance ids in text as a reader reads it (a letter O inside the number read as a zero)."""
    return {"U" + n.replace("o", "0") for n in UTTERANCE_LIKE.findall(text_read)}


def hidden_or_linked(text: str) -> list[str]:
    """Problems with anything the renderer turns into a link, an image or HTML, or a link
    definition (a line a reader never sees), wherever it is in the file."""
    env: dict = {}
    tokens = MarkdownIt("commonmark").enable("table").parse(text, env)
    problems = []
    if env.get("references"):
        problems.append("a link definition (a line a reader never sees, and links are not allowed)")
    kinds = {t.type for token in tokens for t in [token, *(token.children or [])]}
    if kinds & {"link_open", "image", "html_inline", "html_block"}:
        problems.append("a link, image or HTML that the renderer would show (not allowed)")
    return problems


def blocks(text: str) -> list:
    """Top-level blocks as a reader sees them: (kind, detail, tokens)."""
    tokens = MarkdownIt("commonmark").enable("table").parse(text)
    out, i = [], 0
    while i < len(tokens):
        start = tokens[i]
        if start.nesting == 1:  # find the matching close at the same level
            j = i + 1
            while not (tokens[j].nesting == -1 and tokens[j].level == start.level):
                j += 1
            out.append((start.type.replace("_open", ""), start.tag, tokens[i:j + 1]))
            i = j + 1
        else:
            out.append((start.type, start.tag, [start]))
            i += 1
    return out


def table_rows(tokens: list) -> list[list[str]]:
    """The cells of each row of a table, as shown (header row first)."""
    rows, row = [], None
    for token in tokens:
        if token.type == "tr_open":
            row = []
        elif token.type == "inline" and row is not None:
            row.append(shown(token).strip())
        elif token.type == "tr_close":
            rows.append(row)
            row = None
    return rows


def spaced(field: str) -> str:
    """A field as read: one space after its label and between words."""
    return re.sub(r"\s+", " ", re.sub(r"^([^:]{1,12}):\s*", r"\1: ", field)).strip()


def rendered_items_problems(text: str, items: list[dict], left_out: dict[str, int],
                            utterances: dict | None = None) -> list[str]:
    """Render the items file as a reader sees it and compare it with what was parsed: the same
    headings in the same order, each item one list of exactly its three fields with the same text,
    one table holding exactly the Left out rows, and nothing else (no quote, code, rule or HTML)."""
    problems = [f"rendered: {p}" for p in hidden_or_linked(text)]
    if utterances is not None:  # every utterance id a reader sees must exist (emphasis or escapes included)
        shown_ids = {uid for token in MarkdownIt("commonmark").enable("table").parse(text)
                     if token.type == "inline" for uid in ids_shown(readable(shown(token)))}
        for uid in sorted(shown_ids - set(utterances)):
            problems.append(f"rendered: shows {uid}, which is not in the transcript")
    headings, lists, tables = [], [], []
    for kind, tag, tokens in blocks(text):
        if kind in ("paragraph", "heading") and not (kind == "heading" and tag == "h2"):
            if ITEM_LIKE.search(readable(shown(tokens[1]))):  # free text and the title, as read
                problems.append("rendered: free text that shows an item number or a field label "
                                "(it could read as an item)")
        if kind == "heading":
            headings.append((tag, shown(tokens[1]).strip()))
            if tag == "h2" and ITEM_LIKE.search(re.sub(r"^wi-[0-9]+ \u00b7 ", "", readable(shown(tokens[1])))):
                problems.append(f"rendered: the heading of {shown(tokens[1]).split(' ')[0][:8]} shows another item "
                                f"number or a field label")
        elif kind == "bullet_list":
            if not headings or headings[-1][0] != "h2" or headings[-1][1] == "Left out":
                problems.append("rendered: a list outside an item")
                continue
            fields = []
            for token in tokens:
                if token.type == "inline":
                    body = readable(shown(token)).split(":", 1)[-1]
                    if ITEM_LIKE.search(body):
                        problems.append(f"rendered: {headings[-1][1].split(' ')[0]} shows an item number or a "
                                        f"field label inside a field (it could read as another item)")
                if token.type not in ("bullet_list_open", "bullet_list_close", "list_item_open",
                                      "list_item_close", "paragraph_open", "paragraph_close", "inline"):
                    problems.append(f"rendered: {headings[-1][1][:12]} holds a {token.type} inside its fields")
                    break
                if token.type == "inline":
                    fields.append(shown(token).strip())
            lists.append((headings[-1][1], fields))
        elif kind == "table":
            tables.append(table_rows(tokens))
            if any(ITEM_LIKE.search(readable(cell)) for row in tables[-1] for cell in row):
                problems.append("rendered: a Left out cell that shows an item number or a field label "
                                "(it could read as an item)")
        elif kind != "paragraph":
            problems.append(f"rendered: a {kind} block (only headings, paragraphs, item lists and the Left out "
                            f"table are allowed)")
    expected = [("h1", None)] + [("h2", f"{item['id']} \u00b7 {item['title']}") for item in items] + [("h2", "Left out")]
    got = [(tag, None if tag == "h1" else title) for tag, title in headings]
    if got != expected:
        first = next((i for i, (g, e) in enumerate(zip(got, expected)) if g != e), min(len(got), len(expected)))
        where = expected[first][1] if first < len(expected) and expected[first][1] else "the title"
        problems.append(f"rendered: the headings a reader sees differ from the items that were checked "
                        f"(from heading {first + 1}, expected '{where[:40]}'; a trailing '#' or formatting "
                        f"in a title changes what is shown)")
    want_lists = [(f"{item['id']} \u00b7 {item['title']}",
                   [f"{key}: {item[key][0]}" for key in sorted(item, key=lambda k: item[k][1] if k in FIELDS else 0)
                    if key in FIELDS]) for item in items]
    if got != expected:
        pass  # already reported: the item lists cannot be lined up with headings that differ
    elif [name for name, _ in lists] != [name for name, _ in want_lists]:
        problems.append("rendered: an item's fields as a reader sees them differ from what was checked "
                        "(the item lists do not line up with the item headings)")
    else:
        for (name, fields), (_, want) in zip(lists, want_lists):
            for index in range(max(len(fields), len(want))):
                got_field = fields[index] if index < len(fields) else ""
                want_field = want[index] if index < len(want) else ""
                if spaced(got_field) != spaced(want_field):
                    field = (want_field or got_field).split(":", 1)[0][:12]
                    problems.append(f"rendered: an item's fields as a reader sees them differ from what was "
                                    f"checked ({name.split(' ')[0]} {field}: check the space after the label; no "
                                    f"formatting or escapes in fields)")
                    break
    if len(tables) != 1:
        problems.append(f"rendered: {len(tables)} tables where a reader should see exactly one (Left out)")
    else:
        header, *rows = tables[0]
        shown_ids = [uid for row in rows for uid in UTTERANCE_ID.findall(row[0] if row else "")]
        if header != ["Utterances", "Reason"] or sorted(shown_ids) != sorted(left_out) \
                or len(rows) != len(set(left_out.values())) \
                or any(len(row) != 2 or not REASON.match(row[1]) for row in rows):
            problems.append("rendered: the Left out table a reader sees differs from the rows that were checked")
    return problems


def rendered_transcript_problems(text: str, utterances: dict[str, tuple[int, str, str]]) -> list[str]:
    """Render the transcript as a reader sees it: exactly one table, whose rows show the same ids,
    times and speakers, in the same order, as were checked (the utterance text is not compared,
    because the transcript escapes characters Markdown would treat as formatting)."""
    linked = [f"rendered transcript: {p}" for p in hidden_or_linked(text)]
    for kind, _, tokens in blocks(text):
        if kind in ("code_block", "fence"):
            linked.append("rendered transcript: a code block (only the header, notes and the utterance table "
                          "are allowed)")
        elif kind != "table":
            for token in tokens:
                if token.type == "inline":
                    shown_ids = ids_shown(readable(shown(token)))
                    for uid in sorted(shown_ids - set(utterances)):
                        linked.append(f"rendered transcript: {uid} shown outside the utterance table, which has "
                                      f"no such row")
    tables = [table_rows(tokens) for kind, _, tokens in blocks(text) if kind == "table"]
    if linked or len(tables) != 1:
        return linked or [f"rendered transcript: {len(tables)} tables where a reader should see exactly one"]
    header, *rows = tables[0]
    want = [[uid, time, speaker.replace("\\", "")] for uid, (_, time, speaker) in utterances.items()]
    got = [[cells[0], cells[1], cells[2].replace("\\", "")] if len(cells) == 4 else cells for cells in rows]
    if header != ["Id", "Time", "Speaker", "Utterance"] or got != want:
        return ["rendered transcript: the rows a reader sees differ from the utterances that were checked"]
    return []


SENTENCE_END = ".!?\u2026\uff0e\u3002\uff01\uff1f"  # . ! ? and the ellipsis and wide forms


def one_sentence(text: str) -> bool:
    """A single sentence: it ends with . ! or ? (a closing quote or bracket may follow), and no
    sentence end inside it is followed by more words. A quoted example ending in a full stop is
    allowed in double or single quotes (straight or curly) when the sentence carries on in lower
    case after it, past a comma, semicolon, bracket or dash (for example "Table 4 is full." or
    "No room. Pick another table."); "e.g.", "i.e.", "etc." and
    decimals such as 1.5 are not sentence ends when the sentence carries on in lower case (past any
    bracket, quote or dash). Other abbreviations ("Mr.", "p.m.") are read as sentence ends: write
    them without the full stops."""
    text = text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    # e.g., i.e. and etc. are not sentence ends, unless a capital letter follows (a new sentence)
    # a single-quoted example ('Table 4 is full.') reads like a double-quoted one; an apostrophe
    # (guest's) has a letter before it, so it never opens a quote here
    text = re.sub(r"(?:(?<=^)|(?<=[\s(]))'([^'\"]*[.!?])'(?=[\s,;)]|$)", r'"\1"', text)
    whole = re.fullmatch(r'[(\[]*"([^"]*)"[)\]]*', text.strip())
    if whole:  # the whole intent is one quote: its inside must be one sentence too
        text = whole.group(1)
    masked = re.sub(r"\b(?:(?:[Ee]\.g|[Ii]\.e)\.(?=\s*\"|[\s_*()\"'\[\]\-\u2013\u2014]*[a-z0-9,;:])"
                    r"|etc\.(?=[\s_*()\"'\[\]\-\u2013\u2014]*[a-z,;:]))",
                    lambda m: m.group().replace(".", "_"), text)
    masked = re.sub(r"(?<=[0-9])\.(?=[0-9])", "_", masked)
    masked = re.sub(r'"[^"]*"', lambda m: re.sub(r"[.!?](?=.*[.!?]\"$)", "_", m.group()), masked)
    if len(re.findall(r"[A-Za-z]", masked)) < 3 or not re.search(r"[.!?][\"')\]]*$", masked):
        return False
    for end in re.finditer(f"[{SENTENCE_END}]", masked):
        raw = masked[end.end():]
        rest = re.sub(f"^[\"')\\]{SENTENCE_END}]*", "", raw)
        if not re.search(r"[A-Za-z0-9]", rest):
            continue  # nothing but closing marks follows: this is the end
        quoted = masked[: end.end()].count('"') % 2 == 1 and raw.startswith('"')
        if quoted and re.match(r'^"[)\]]*[,;]?\s+(?:[(\-\u2013\u2014]\s*)?[a-z]', raw):
            continue  # a quoted example, and the sentence goes on in lower case
        return False
    return True


MAX_LINE, MAX_FILE, MAX_BRACKETS = 1000, 50_000, 200  # 10x a real record; keeps the renderer fast


def problems_in(items_text: str, transcript_text: str, transcript_sha: str,
                committed: str | None) -> tuple[list[str], list, dict]:
    too_big = [f"the {name} is too large to check ({len(text)} characters, at most {MAX_FILE})"
               for name, text in (("items file", items_text), ("transcript", transcript_text))
               if len(text) > MAX_FILE]
    too_big += [f"{name} line {number} is too long to check (at most {MAX_LINE} characters)"
                for name, text in (("items file", items_text), ("transcript", transcript_text))
                for number, line in enumerate(lines_of(text), start=1) if len(line) > MAX_LINE]
    too_big += [f"the {name} holds more than {MAX_BRACKETS} '[' characters (too many to render quickly)"
                for name, text in (("items file", items_text), ("transcript", transcript_text))
                if text.count("[") > MAX_BRACKETS]
    if too_big:
        return too_big, [], {"utterances": {}, "cited": {}, "left_out": {}}
    utterances, problems = read_transcript(transcript_text)
    items, left_out, item_problems = read_items(items_text)
    problems += item_problems
    if not utterances:
        problems.append("the transcript has no utterance rows")
    if MarkdownIt is None:
        problems.append("markdown-it-py is not installed, so what a reader sees cannot be compared "
                        "(run with the repository's .venv)")
    elif not problems:  # compare with the rendered view only once the source itself is in form
        problems += rendered_transcript_problems(transcript_text, utterances)
        problems += rendered_items_problems(items_text, items, left_out, utterances)
    if not items:
        problems.append("the items file has no items")
    for number, line in enumerate(lines_of(items_text), start=1):
        for uid in sorted(ids_shown(readable(line)) - set(utterances)):
            if utterances:
                problems.append(f"line {number}: names {uid}, which is not in the transcript")
    cited: dict[str, list[str]] = {}
    seen_ids = set()
    for item in items:
        name = item["id"]
        if int(name[3:]) in seen_ids:  # WI-1 and WI-01 are the same number to a reader
            problems.append(f"{name}: the item number is used twice")
        seen_ids.add(int(name[3:]))
        if ids_shown(readable(item.get("Intent", ("", 0))[0])):
            problems.append(f"{name}: the intent shows an utterance identifier (citations belong in 'Cites')")
        if len(re.findall(r"[A-Za-z]", item["title"])) < 3:
            problems.append(f"{name}: no title (a title needs words)")
        for key in FIELDS:
            if not item.get(key, ("", 0))[0]:
                problems.append(f"{name}: no '{key}'")
        for key in FIELDS:
            if "`" in item.get(key, ("", 0))[0]:
                problems.append(f"{name}: '{key}' holds a code span (fields are plain text)")
        intent = item.get("Intent", ("", 0))[0]
        too_long = [key for key in FIELDS if len(item.get(key, ("", 0))[0]) > (400 if key == "Intent" else 1000)]
        if too_long:
            problems.append(f"{name}: '{too_long[0]}' is too long (an intent at most 400 characters, "
                            f"other fields 1000)")
        elif intent and (len(re.findall(r"[A-Za-z]{2,}", intent)) < 2 or not one_sentence(intent)):
            problems.append(f"{name}: the intent is not one sentence")
        cites_text = item.get("Cites", ("", 0))[0]
        citations = UTTERANCE_ID.findall(cites_text)
        if cites_text and not re.fullmatch(r"U[0-9]{3}(?:, U[0-9]{3})*", cites_text):
            problems.append(f"{name}: 'Cites' must hold only utterance identifiers separated by commas")
        for uid in sorted({u for u in citations if citations.count(u) > 1}):
            problems.append(f"{name}: cites {uid} more than once")
        for uid in citations:
            if uid not in utterances:
                problems.append(f"{name}: cites {uid}, which is not in the transcript")
            cited.setdefault(uid, []).append(name)
    for uid in left_out:
        if uid not in utterances:
            problems.append(f"Left out lists {uid}, which is not in the transcript")
    for uid in sorted(set(cited) & set(left_out)):
        problems.append(f"{uid} is both cited ({', '.join(cited[uid])}) and listed as left out")
    for uid in sorted(set(utterances) - set(cited) - set(left_out)):
        problems.append(f"{uid} is neither cited by an item nor listed as left out")
    if committed is None:
        problems.append("the transcript has no committed copy in Git to compare with")
    elif transcript_sha != committed:
        problems.append("the transcript differs from its committed copy: it was edited")
    return problems, items, {"utterances": utterances, "cited": cited, "left_out": left_out}


def cmd_check(items_path: Path, transcript_path: Path) -> int:
    print(f"check-work-items.py {VERSION} check")
    try:
        items_text, transcript_text = read(items_path), read(transcript_path)
    except Unreadable as e:
        print(f"CHECK FAILED: {printable(e, 160)}")
        return 1
    committed, current = committed_sha(transcript_path), text_sha(transcript_path.read_bytes())
    print(f"  items:      {printable(items_path.as_posix(), 120)}")
    print(f"  transcript: {printable(transcript_path.as_posix(), 120)}  sha256 {current[:16]}...")
    print(f"  committed transcript in Git:              sha256 {(committed or 'none')[:16]}...")
    problems, items, data = problems_in(items_text, transcript_text, current, committed)
    utterances, cited, left_out = data["utterances"], data["cited"], data["left_out"]
    print(f"\n{len(items)} items; {len(utterances)} utterances in the transcript: {len(cited)} cited, "
          f"{len(left_out)} left out with a reason")
    print("\nTrace (each cited utterance: transcript line, time, speaker):")
    for item in items:
        print(f"  {item['id']} {printable(item['title'], 70)}")
        for uid in UTTERANCE_ID.findall(item.get("Cites", ("", 0))[0]):
            if uid in utterances:
                line, time, speaker = utterances[uid]
                print(f"      {uid}  line {line:<3} {time}  {printable(speaker, 30)}")
            else:
                print(f"      {uid}  NOT IN THE TRANSCRIPT")
    merged = [uid for uid, names in sorted(cited.items()) if len(names) > 1]
    if merged:
        print(f"\nCited by more than one item: {', '.join(f'{u} ({len(cited[u])} items)' for u in merged)}")
    if problems:
        print(f"\nCHECK FAILED: {len(problems)} problem(s)")
        for problem in problems:
            print(f"  - {printable(problem, 160)}")
        return 1
    print("\nCHECK PASSED: every item has a title, a one-sentence intent, citations and a 'Not said' list; "
          "every cited utterance exists; every utterance is cited or left out with a reason, never both; "
          "the transcript matches its committed copy")
    return 0


def without_field(text: str, field: str) -> str:
    """The text with the first item's `field` removed, including any lines it wrapped onto."""
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith(f"- **{field}:**"))
    end = start + 1
    while end < len(lines) and lines[end][:1] in (" ", "\t") and lines[end].strip():
        end += 1
    return "\n".join(lines[:start] + lines[end:])


def with_sentence_added(text: str) -> str:
    """The text with a second sentence added at the end of the first item's intent."""
    lines = text.split("\n")
    last = next(i for i, line in enumerate(lines) if line.startswith("- **Intent:**"))
    while last + 1 < len(lines) and lines[last + 1][:1] in (" ", "\t") and lines[last + 1].strip():
        last += 1
    lines[last] += " It also deletes the guest list."
    return "\n".join(lines)


def cmd_prove(items_path: Path, transcript_path: Path) -> int:
    """Break copies one way at a time; each break must be reported as expected. The real files are
    never written."""
    print(f"check-work-items.py {VERSION} prove")
    try:
        items_text, transcript_text = read(items_path), read(transcript_path)
        before = (sha(items_path), sha(transcript_path))
    except (Unreadable, OSError) as e:
        print(f"STOPPED: {printable(e, 160)}")
        return 1
    committed = committed_sha(transcript_path)
    first, items, data = problems_in(items_text, transcript_text, text_sha(transcript_path.read_bytes()), committed)
    if first:
        print(f"STOPPED: the real files do not check clean to begin with ({printable(first[0], 120)})")
        return 1
    print("1. The real files: clean")
    one = items[0]
    cited_one = UTTERANCE_ID.findall(one["Cites"][0])[0]
    item_lines = items_text.split("\n")
    left_numbers = sorted(set(data["left_out"].values()))
    left_row, last_row = item_lines[left_numbers[0] - 1], item_lines[left_numbers[-1] - 1]
    left_first = UTTERANCE_ID.findall(left_row)[0]  # the first row's first id
    heading = item_lines[one["line"] - 1]
    cites_line = item_lines[one["Cites"][1] - 1]
    intent_line = item_lines[one["Intent"][1] - 1]
    quoted_lines = list(item_lines)  # the intent wrapped in one quote, with a second sentence inside
    first, last = one["Intent"][1] - 1, one["Cites"][1] - 2
    quoted_lines[first] = quoted_lines[first].replace("- **Intent:** ", '- **Intent:** "Go. ', 1)
    quoted_lines[last] += '"'
    whole_intent_quoted = "\n".join(quoted_lines)
    row = next(line for line in transcript_text.split("\n") if UTTERANCE_ROW.match(line))
    row_id = UTTERANCE_ROW.match(row).group(1)
    cases = [
        ("An item cites an utterance that does not exist (U999)", "cites U999, which is not in the transcript",
         items_text.replace(cites_line, cites_line + ", U999", 1), transcript_text),
        ("An item has no citation", f"{one['id']}: no 'Cites'", without_field(items_text, "Cites"),
         transcript_text),
        ("An item cites the same utterance twice", f"cites {cited_one} more than once",
         items_text.replace(cites_line, cites_line + f", {cited_one}", 1), transcript_text),
        ("An item's citations include words", "only utterance identifiers",
         items_text.replace(cites_line, cites_line + " (and the summary)", 1), transcript_text),
        ("An item has no title", f"{one['id']}: no title",
         items_text.replace(heading, f"## {one['id']} · ", 1), transcript_text),
        ("An item has no intent", f"{one['id']}: no 'Intent'", without_field(items_text, "Intent"), transcript_text),
        ("An item's 'Not said' list is removed", f"{one['id']}: no 'Not said'",
         without_field(items_text, "Not said"), transcript_text),
        ("The intent of an item is two sentences", f"{one['id']}: the intent is not one sentence",
         with_sentence_added(items_text), transcript_text),
        ("An item is added under a misspelled heading", "an unexpected heading",
         items_text.replace("\n## Left out", "\n## WI-99 - Export the chart\n\n- **Cites:** U034\n\n## Left out", 1),
         transcript_text),
        ("An item's title is only an invisible character", "outside the allowed set",
         items_text.replace(heading, f"## {one['id']} \u00b7 \u200b", 1), transcript_text),
        ("A second sentence is written in look-alike wide letters", "outside the allowed set",
         items_text.replace(intent_line, intent_line + " \uff24elete the guest list", 1), transcript_text),
        ("A second sentence is hidden after 'etc.'", f"{one['id']}: the intent is not one sentence",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", "- **Intent:** Fix it, etc. ", 1), 1),
         transcript_text),
        ("A heading is indented so it reads as part of a field", "an indented heading",
         items_text.replace(cites_line, cites_line + "\n   ## WI-98 \u00b7 Export the chart", 1), transcript_text),
        ("A line is underlined with '---' so it shows as a heading", "only '-' or '='",
         items_text.replace(heading, "WI-97 \u00b7 Export the chart\n---\n\n" + heading, 1), transcript_text),
        ("Raw HTML is added that would hide the Left out table", "raw HTML",
         items_text.replace(LEFT_OUT_HEADER, "<details>\n" + LEFT_OUT_HEADER, 1), transcript_text),
        ("A Left out reason is not one of the kinds in the rules", "has no reason",
         items_text.replace(left_row, f"| {left_first} | xx xx |", 1), transcript_text),
        ("A fake item is added in a quote before the Left out table", "must be plain text",
         items_text.replace(LEFT_OUT_HEADER, f"> ## WI-96 \u00b7 Export the chart\n> - **Cites:** {left_first}\n\n"
                            + LEFT_OUT_HEADER, 1), transcript_text),
        ("A fake item is added as a list in the introduction", "the introduction must be plain text",
         items_text.replace(heading, f"- ## WI-95 \u00b7 Export the chart\n\n" + heading, 1), transcript_text),
        ("A fake item is added in a quote inside a wrapped field", "a wrapped line with a Markdown block marker",
         items_text.replace(cites_line, cites_line + "\n  > ## WI-94 \u00b7 Export the chart", 1), transcript_text),
        ("A second sentence is hidden behind an HTML entity", "an HTML entity or link syntax",
         items_text.replace(intent_line, intent_line + "&#46; It also deletes the guest list", 1), transcript_text),
        ("An item's title is an empty link", f"{one['id']}: no title",
         items_text.replace(heading, f"## {one['id']} \u00b7 [](x)", 1), transcript_text),
        ("A Left out row is hidden after a separator character", "outside the allowed set",
         items_text.replace(left_row + "\n", "", 1).replace(last_row, last_row + "\x1c" + left_row, 1),
         transcript_text),
        ("A second sentence follows 'etc.' in emphasis", f"{one['id']}: the intent is not one sentence",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", "- **Intent:** Fix it, etc. _Then_ ", 1), 1),
         transcript_text),
        ("A field ends in a hard line break", "line break",
         items_text.replace(intent_line, intent_line + "\\", 1), transcript_text),
        ("A table without leading pipes shows a fake item in the introduction", "must be plain text",
         items_text.replace(heading, "Item | Cites\n--- | ---\nWI-93 | U001\n\n" + heading, 1), transcript_text),
        ("A Left out row has an extra cell a reader would not see", "more than two cells",
         items_text.replace(left_row, left_row + " Hidden words. |", 1), transcript_text),
        ("An intent uses emphasis, so a reader sees different text from what was checked",
         "an item's fields as a reader sees them differ",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", "- **Intent:** _Never_ ", 1), 1),
         transcript_text),
        ("A link definition is added and used in a Left out reason", "a link definition",
         items_text.replace(heading, "[a\\]b]: https://example.invalid/x\n\n" + heading, 1)
         .replace(last_row, last_row[:-2] + " See [a\\]b]. |", 1), transcript_text),
        ("A second sentence follows 'etc.)'", f"{one['id']}: the intent is not one sentence",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", "- **Intent:** Fix it (and so on, etc.) Then ", 1), 1),
         transcript_text),
        ("A fake item is written as bold lines before the Left out table", "an item number outside an item heading",
         items_text.replace(LEFT_OUT_HEADER, "**WI-92 \u00b7 Export the chart**\n\n**Cites:** U041\n\n" + LEFT_OUT_HEADER, 1),
         transcript_text),
        ("A fake item number is escaped so only a reader sees it", "an item number or a field label",
         items_text.replace(heading, "WI\\-91 \u2013 Export the chart.\n\n\u2013 Cites U041.\n\n" + heading, 1),
         transcript_text),
        ("A fake item number is split by a code span in the title", "an item number or a field label",
         items_text.replace(item_lines[0], item_lines[0] + " WI-`90`", 1), transcript_text),
        ("A Left out reason shows a fake item", "a Left out cell that shows an item number",
         items_text.replace(last_row, last_row[:-2] + " WI\u20137 Cites: U001. |", 1), transcript_text),
        ("A field cites an utterance in its text (not in Cites)", "inside a field",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", "- **Intent:** (Cites: U041) ", 1), 1),
         transcript_text),
        ("An item heading shows a second item number", "shows another item number",
         items_text.replace(heading, heading + "; WI 89", 1), transcript_text),
        ("A Left out reason shows an item number written with '#'", "a Left out cell that shows an item number",
         items_text.replace(last_row, last_row[:-2] + " Drafted as WI#88. |", 1), transcript_text),
        ("A Not said list names an utterance that does not exist", "names U997, which is not in the transcript",
         items_text.replace(intent_line, intent_line, 1).replace("- **Not said:** ", "- **Not said:** U997; ", 1),
         transcript_text),
        ("A Left out reason shows an utterance that does not exist, split by emphasis", "shows U996, which is not",
         items_text.replace(last_row, last_row[:-2] + " So is U*996*. |", 1), transcript_text),
        ("A Left out reason shows an item number with a spaced dash", "a Left out cell that shows an item number",
         items_text.replace(last_row, last_row[:-2] + " Drafted as WI \u2013 87. |", 1), transcript_text),
        ("A field claims a citation in words", "an item number or a field label inside a field",
         items_text.replace("- **Not said:** ", "- **Not said:** cited too, U041; ", 1), transcript_text),
        ("Two items share a number written differently", "the item number is used twice",
         items_text.replace("\n## Left out", "\n" + heading.replace(one["id"], "WI-0" + one["id"][3:], 1) + "\n\n"
                            + cites_line + "\n\n## Left out", 1), transcript_text),
        ("An intent is made very long", "too long to check",
         items_text.replace(intent_line, intent_line + "!" * (MAX_LINE + 1), 1), transcript_text),
        ("A second sentence follows a quoted two-sentence message", f"{one['id']}: the intent is not one sentence",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", '- **Intent:** Show "No room. Pick one." Then ', 1), 1),
         transcript_text),
        ("An intent is wrapped over many lines of dots", "is too long",
         items_text.replace(intent_line, intent_line + ("\n  " + "." * 200) * 3, 1), transcript_text),
        ("A second sentence follows a single-quoted example", f"{one['id']}: the intent is not one sentence",
         items_text.replace(intent_line, intent_line.replace("- **Intent:** ", "- **Intent:** Show 'Go.' Then ", 1), 1),
         transcript_text),
        ("The whole intent is one quote holding two sentences", f"{one['id']}: the intent is not one sentence",
         whole_intent_quoted, transcript_text),
        ("A line that is not a field is added inside an item", "a line that is not one of the item's fields",
         items_text.replace(cites_line, cites_line + "\nIt also deletes the guest list.", 1), transcript_text),
        ("Two items share a number", "the item number is used twice",
         items_text.replace("\n## Left out", "\n" + heading + "\n\n" + cites_line + "\n\n## Left out", 1),
         transcript_text),
        ("An utterance is dropped from the Left out list (skipped silently)",
         f"{left_first} is neither cited by an item nor listed as left out",
         items_text.replace(left_row, "", 1), transcript_text),
        ("A Left out row has no reason", "has no reason",
         items_text.replace(left_row, f"| {left_first} | - |", 1), transcript_text),
        (f"A cited utterance ({cited_one}) is also listed as left out",
         f"{cited_one} is both cited",
         items_text.replace(last_row, last_row + f"\n| {cited_one} | Added for this case. |", 1), transcript_text),
        ("A hidden HTML comment is added", "HTML comment",
         items_text.replace(left_row, f"<!--\n{left_row}\n-->", 1), transcript_text),
        ("The transcript is edited (one character added to an utterance)",
         "the transcript differs from its committed copy",
         items_text, transcript_text.replace(row, row[:-2] + "! |", 1)),
        (f"An utterance ({row_id}) is deleted from the transcript", "which is not in the transcript",
         items_text, transcript_text.replace(row + "\n", "", 1)),
        ("A transcript row is added in a slightly different form", "a row not in the form",
         items_text, transcript_text.replace(row + "\n", row + "\n| U998 |  00:00:05 | Someone | Added. |\n", 1)),
        (f"An utterance id ({row_id}) appears twice in the transcript", f"{row_id} appears twice",
         items_text, transcript_text.replace(row + "\n", row + "\n" + row + "\n", 1)),
        ("A second utterance table without leading pipes is added to the transcript", "outside the utterance table",
         items_text, transcript_text + "\nId | Time | Speaker | Utterance\n--- | --- | --- | ---\nU042 | 00:09:00 | Someone | Added.\n"),
        ("The utterance table is hidden in an HTML comment", "raw HTML",
         items_text, transcript_text.replace(TRANSCRIPT_HEADER, "<!--\n" + TRANSCRIPT_HEADER, 1) + "\n-->\n"),
        ("A transcript row has an extra cell a reader would not see", "more than four cells",
         items_text, transcript_text.replace(row, row + " hidden words |", 1)),
        ("An utterance is added outside the transcript table", "outside the utterance table, which has no such row",
         items_text, transcript_text.replace(TRANSCRIPT_HEADER, "- U042 at 00:09:00, someone: added.\n\n" + TRANSCRIPT_HEADER, 1)),
        ("An utterance outside the transcript table is written as a code span", "U042 outside the utterance table",
         items_text, transcript_text.replace(TRANSCRIPT_HEADER, "- U`042` at 00:09:00, someone: added.\n\n" + TRANSCRIPT_HEADER, 1)),
        ("A fake utterance id outside the table is split by an invisible character", "U042 outside the utterance table",
         items_text, transcript_text.replace(TRANSCRIPT_HEADER, "Also said: U\u200b042.\n\n" + TRANSCRIPT_HEADER, 1)),
        ("A code block is added after the transcript table", "a code block",
         items_text, transcript_text + "\n```\nA late addition, said after the close.\n```\n"),
        ("A transcript row is hidden after a separator character", "line-separator character",
         items_text, transcript_text.replace(row + "\n", row + "\x1c", 1)),
    ]
    caught_all = True
    with tempfile.TemporaryDirectory(prefix="work-items-proof-") as tmp:
        for number, (title, expected, items_copy, transcript_copy) in enumerate(cases, start=2):
            copy = Path(tmp) / f"case-{number}.md"
            copy.write_text(transcript_copy, encoding="utf-8")
            found, _, _ = problems_in(items_copy, transcript_copy, text_sha(copy.read_bytes()), committed)
            hit = [p for p in found if expected in p]
            print(f"{number}. {title} (on a copy): {'CAUGHT' if hit else 'MISSED'}")
            for problem in (hit or found)[:2]:
                print(f"     - {printable(problem, 150)}")
            caught_all = caught_all and bool(hit)
    after = (sha(items_path), sha(transcript_path))
    unchanged = after == before
    print(f"{len(cases) + 2}. The real items file and transcript are {'UNCHANGED' if unchanged else 'CHANGED'} "
          f"(fingerprints before and after); the copies were deleted")
    if caught_all and unchanged:
        print("RESULT: every break was caught with the expected problem, and the real files are unchanged")
        return 0
    print("RESULT: FAILED (see above)")
    return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check candidate work items against their meeting record.")
    ap.add_argument("command", choices=["check", "prove"])
    ap.add_argument("--items", type=Path, default=ITEMS)
    ap.add_argument("--transcript", type=Path, default=TRANSCRIPT)
    ap.add_argument("--version", action="version", version=f"check-work-items.py {VERSION}")
    args = ap.parse_args(argv)
    for path in (args.items, args.transcript):
        if not path.is_file():
            print(f"STOPPED: {printable(path.as_posix(), 120)} is not a file (run this from the repository root)")
            return 2
    try:
        return cmd_check(args.items, args.transcript) if args.command == "check" else cmd_prove(args.items, args.transcript)
    except (StopIteration, IndexError, KeyError, ValueError):
        print("STOPPED: the items file is not in the expected form (no item, citation or Left out row to work with)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
