#!/usr/bin/env python3
"""Preview a complete new Jira story without writing anything to Jira.

Part of the jira-create-story-preview quest. Run from the repository root, in a terminal where
GTQ_JIRA_SITE, GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN are loaded (read -rs NAME && export NAME):

  .venv/bin/python participant/tools/preview-jira-story.py <draft.md> [--payload <payload...md>]
      [--log participant/evidence/jira-create-story-preview/<attempt>/logs/<name>.txt [--append]]

What a preview does, in order (decided by Tom Carter):
  1. a snapshot of the project in Jira: how many items, the newest key, and every item's last update;
  2. reads the draft (a local file: one "field: value" line per field, and a "source field:" line
     citing where each value came from) and checks every citation: a file and line in this repository
     whose value is the draft's (labels: the same set), or, for the project, the issue type and the reporter only,
     Jira itself (the value is then checked against Jira's answer); the duplicate-search citation is
     checked after step 3, once the summary is known to be there. A draft over 65,536 characters, or one
     whose check against how GitHub shows it takes more than 3 seconds, is refused;
  3. reads Jira's own create metadata for the project and issue type: which fields exist, which are
     required, their allowed values and defaults. Required = Jira's rule plus two team rules (a
     non-empty summary and description); each requirement says which rule it comes from. A missing required field
     stops the preview with the reason, and nothing is built;
  4. reads who is signed in (the reporter is that account, by its opaque account ID);
  5. asks Jira whether the account has "Create issues" in the project (without it, the preview is
     refused: a write would be), and "Modify reporter" (without it, the reporter isn't sent and Jira
     sets it to the creating account, if Jira says the field has a default; otherwise refused). These
     come before anything is written, so a refusal writes nothing;
  6. searches for likely duplicates: a fresh catalog of every local record is built with quest 35's
     own code (saved, at the end, as participant/context/jira/new-story/catalog-searched.md) and the draft is
     compared with every story by quest 35's rules; Jira's items that aren't in the local records are
     named, because they couldn't be searched. Quest 35's search slows down sharply on some long lines,
     so a timer stops it once a limit is reached: one title or description may take at most 3 seconds
     (the draft's description over that is refused; a saved story's means the run couldn't run), and
     the whole search at most 15 (couldn't run, even if the draft's description was being read then);
  7. builds the exact JSON a later write would send (POST /rest/api/3/issue), with every field of
     Jira's create screen (what is sent, and what Jira fills in by default) and the JSON's SHA-256;
  8. the same snapshot again: only if Jira's search shows no change and every request was a GET are the
     payload file and the catalog written; otherwise nothing is written (the payload could be stale). Jira's
     search can lag a few seconds behind a change, so the snapshot shows that no one else's change was seen;
     that this run changed nothing rests on its requests, all GET.

It makes GET requests only (listed at the end); it never creates, edits or deletes anything in Jira.
Exit codes: 0 previewed; 1 refused (a required field missing, a value or source that doesn't hold, a
draft too long or too slow to check how GitHub shows it, a draft description too slow to search, or a
write Jira would refuse); 2 not finished: it couldn't run
(for example, a saved story or the whole search too slow), Jira changed during the run, or a file or the
log couldn't be written (the output says what, if anything, was written).
"""
import argparse
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import re
import signal
import stat
import sys
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

VERSION = "1.13.7"
HERE = Path(__file__).resolve().parent


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


q32 = _load("read_jira_story", "read-jira-story.py")          # connection, GET only, hiding private values
q35 = _load("find_jira_duplicates", "find-jira-duplicates.py")  # duplicate rules (and quest 34's file helpers)
cat = q35.cat
obj = q35.obj   # a JSON value as an object; anything else (a list, a string, null) as an empty one

PROJECT = "KAN"
NEW_STORY_PARTS = ("participant", "context", "jira", "new-story")
CATALOG_PARTS = NEW_STORY_PARTS + ("catalog-searched.md",)
PAYLOAD_PARTS = NEW_STORY_PARTS + ("payload.md",)
EVIDENCE_PARTS = ("participant", "evidence", "jira-create-story-preview")
API = "https://api.atlassian.com/ex/jira/<cloud id>"
FIELDS = ("project", "issue type", "summary", "description", "labels", "parent", "reporter")
JIRA_ID = {"project": "project", "issue type": "issuetype", "summary": "summary", "description": "description",
           "labels": "labels", "parent": "parent", "reporter": "reporter"}
FROM_JIRA = {"project", "issue type", "reporter"}   # the only fields whose source may be Jira itself
ISSUE_TYPE = "Story"   # this quest previews a story; any other issue type is refused, never shown as a story
TEAM_RULES = {"summary": "a story needs a title", "description": "a story without a description tells the team nothing"}
SIGNED_IN = "the signed-in account"
MAX_SUMMARY = 255
MAX_LABEL = 255          # Jira Cloud's limit for one label
MAX_TEXT = 32767         # Jira Cloud's limit for a text field such as the description
MAX_DRAFT = 65536        # characters (64 KiB): about twice Jira's longest field
RENDER_SECONDS = 3       # the most checking how GitHub shows the draft may take (see read_draft)
# Quest 35's duplicate search slows down sharply on some long lines (see SearchClock).
TEXT_SECONDS = 3         # the most one title or description (a saved story's or the draft's) may take
TOTAL_SECONDS = 15       # the most the whole search may take


class CannotRun(Exception):
    pass


class RollbackFailed(OSError):
    """The catalog couldn't be written, and putting the earlier payload back failed too."""


class Refused(Exception):
    pass


out: list[str] = []


WITHHELD: list[str] = []   # what the lines withheld below held (placeholders only)


def say(line: str = "") -> None:
    """Prints and keeps one line of output, with private values hidden. A line that still holds one in
    another form (a piece of the token, other capitals, look-alike letters) is withheld before it is shown,
    so it never reaches the terminal either; the log is then not saved (see main)."""
    for part in q32.hide(str(line)).split("\n"):
        leaks = q32.leftovers(part)
        if leaks:
            WITHHELD.extend(leaks)
            part = f"[a line was withheld here: it held {', '.join(sorted(set(leaks)))} in another form]"
        out.append(part)
        print(part)


def shown(value) -> str:
    """Text that came from Jira or a file, as it may be printed: one line, control characters escaped."""
    return q32.clean(str(value))


def rel(parts: tuple[str, ...]) -> str:
    return "/".join(parts)


def identity(parts: tuple[str, ...]):
    """A file's or folder's identity on disk (device and inode), or None: two names are the same file or
    folder exactly when their identities match, whatever their letter case or spelling."""
    try:
        info = cat.ROOT.joinpath(*parts).stat()
    except OSError:
        return None
    return (info.st_dev, info.st_ino)


def same_file(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    ida = identity(a)
    return [x.casefold() for x in a] == [x.casefold() for x in b] or (ida is not None and ida == identity(b))


# ---------------------------------------------------------------- Jira, read-only

def jira(base: str, path: str) -> dict:
    """One GET to Jira's API; the answer as a JSON object, or CannotRun with the answer code."""
    status, raw = q32.get(base + path, API + path)
    if status != 200:
        hint = " (the token may not be allowed to read this)" if status in (401, 403) else ""
        raise CannotRun(f"Jira answered {status} to GET {path.split('?')[0]}{hint}")
    try:
        answer = json.loads(raw)
    except (ValueError, RecursionError):
        raise CannotRun(f"Jira's answer to GET {path.split('?')[0]} wasn't JSON") from None
    if not isinstance(answer, dict):
        raise CannotRun(f"Jira's answer to GET {path.split('?')[0]} wasn't a JSON object")
    return answer


def snapshot(base: str) -> dict:
    """Every item in the project with its last update, page by page."""
    items, types, token = [], {}, None
    for _ in range(100):
        path = f"/rest/api/3/search/jql?jql={quote(f'project = {PROJECT} ORDER BY key ASC')}&fields=updated,issuetype&maxResults=100"
        if token:
            path += f"&nextPageToken={quote(token)}"
        page = jira(base, path)
        issues = page.get("issues") if isinstance(page.get("issues"), list) else []
        for issue in issues:
            key = obj(issue).get("key")
            if isinstance(key, str) and cat.KEY.fullmatch(key):
                fields = obj(obj(issue).get("fields"))
                items.append((key, str(fields.get("updated", ""))))
                types[key] = obj(fields.get("issuetype")).get("name")
        token = page.get("nextPageToken")
        if page.get("isLast", True) is True or not isinstance(token, str) or not token:
            break
    else:
        raise CannotRun("the project has more items than this preview reads (100 pages)")
    items.sort(key=lambda kv: q35.key_order(kv[0]))
    lines = "".join(f"{k} {u}\n" for k, u in items).encode("utf-8")
    newest = max((k for k, _ in items), key=q35.key_order, default="-")
    return {"items": items, "types": types, "count": len(items), "newest": newest, "sha": hashlib.sha256(lines).hexdigest()}


def show_snapshot(snap: dict, when: str) -> None:
    say(f"Jira snapshot {when}: {snap['count']} item(s) in {PROJECT}; newest key {snap['newest']}; "
        f"SHA-256 of every key and last update: {snap['sha']}")


# ---------------------------------------------------------------- the draft

LINE = re.compile(r"(project|issue type|summary|description|labels|parent|reporter):(?: (.*))?")
SOURCE = re.compile(r"source (project|issue type|summary|description|labels|parent|reporter|duplicate search): (.*)")
LOOKS_LIKE_FIELD = re.compile(r"\s*(?:[-*+>]\s*)?[A-Za-z]+(?: [A-Za-z]+){0,2}\s*:")   # "Parent:", "- labels :", ...
FIELD_WORDS = re.compile(r"(?:source\s+)?(?:project|issue\s*type|summary|description|labels?|parent|reporter|duplicate\s+search)\s*:")


COLONS = set(":\u0589\u05c3\u1361\u2236\ua789\u02d0\u02f8\ufe13\ufe55\uff1a")   # colon and look-alikes
FIELD_START = re.compile(r"(?:source )?(?:project|issue ?type|summary|description|labels?|parent|reporter|duplicate search) ?:")
NAME_START = re.compile(r"[a-z?]{1,20}(?: [a-z?]{1,20}){0,2} ?:")


def skeleton(line: str) -> str:
    """A line reduced to what a reader sees as words and colons: HTML character codes decoded, tags and
    every other mark (headings, list and table markers, combining marks) removed (tags, emphasis marks and
    backslashes without leaving a space, so "p<b></b>arent" reads "parent"), any
    colon-like character read as ":", letters lower-cased, and a letter outside a-z written as "?"."""
    text = html.unescape(unicodedata.normalize("NFKC", line))
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"<!--.*?-->|<[^<>]*>", "", text)   # a tag joins the letters around it, as a browser shows them
    text = re.sub(r"[*_~`\\]", "", text)               # so do Markdown's emphasis marks and backslash escapes
    out = []
    for ch in text:
        if ch in COLONS or "COLON" in unicodedata.name(ch, ""):
            out.append(":")
        elif ch.isalpha():
            out.append(ch.lower() if "a" <= ch.lower() <= "z" else "?")
        else:
            out.append(" ")
    return " ".join("".join(out).split())


def shaped_like_field(line: str) -> bool:
    """True when a line, as a reader sees it, starts with a field's name and a colon, or with a short name
    of look-alike letters and a colon: any such line that isn't exactly a field line is refused."""
    bare = skeleton(line)
    return bool(FIELD_START.match(bare)) or (bool(NAME_START.match(bare)) and "?" in bare.split(":")[0])


def folded(line: str) -> str:
    """The line in Unicode's compatibility form: a full-width colon or letter becomes the plain one."""
    return unicodedata.normalize("NFKC", line)


def lookalike_name(line: str) -> bool:
    """A field-like name ("one to three words:") that holds letters outside plain a-z, such as a
    Cyrillic "а" that looks like "a": it could display as a field the preview wouldn't read."""
    m = re.match(r"\s*(?:(?:[-+>]|[0-9]{1,3}[.)]|\[[ xX]\])\s*)*([^\s:]{1,30}(?: [^\s:]{1,30}){0,2})\s*:", folded(line))
    return bool(m) and any(ch.isalpha() and not ("a" <= ch.lower() <= "z") for ch in m.group(1))


def disguised_field(line: str) -> bool:
    """A line that names a field in some other form: bold, code, a list or number marker, other case or
    spacing ("**parent:** x", "1. parent: x", "`parent`: x", "issue  type: x")."""
    bare = re.sub(r"[*_`~]", "", line)
    bare = re.sub(r"^\s*(?:(?:[-+>]|[0-9]{1,3}[.)]|\[[ xX]\])\s*)+", "", bare)   # list, number, task box
    return bool(FIELD_WORDS.match(" ".join(bare.split()).lower()))
CITE = re.compile(r"(participant/[A-Za-z0-9._/-]*\.(?:md|txt)):([1-9][0-9]{0,5})")


def read_draft(path: str) -> tuple[tuple[str, ...], dict, dict]:
    """The draft's field values and sources. Every line is checked: an exact field or source line, a
    heading, prose, or blank. Anything that looks like a field but isn't exactly one ("Parent:",
    "- labels:", "labels :") is refused. A field line stands with only its source line under it, a blank
    line or a heading before them and after them: other text straight after either is refused (a field's
    value must fit on its own line), and so is a field line straight after other text (it would show inside
    that paragraph, quote or list item); a line is blank only if it holds nothing but spaces.
    In a browser the field and its source line show as one paragraph. A draft holds no HTML, HTML
    character code, code block, footnote mark ('[^'), tab or unusual space (such as a no-break space), a
    field or source value holds no '~', and no line holds GitHub math ('$...$') or an emoji code (':name:'),
    and what it says is compared both ways with its rendered form, so nothing in it is quietly dropped.
    A draft is at most MAX_DRAFT characters, doesn't start with '---' (YAML front matter), and comparing it
    with its rendered form may take at most RENDER_SECONDS (longer is refused)."""
    parts = q35.place(path, NEW_STORY_PARTS, "the draft")
    data = q35.read_file(parts)
    if data is None:
        raise CannotRun("the draft file doesn't exist")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise CannotRun("the draft isn't UTF-8 text") from None
    if len(text) > MAX_DRAFT:
        raise Refused(f"the draft is {len(text):,} characters long; a draft may be at most {MAX_DRAFT:,} (about "
                      f"twice the description's limit in Jira)")
    if text.split("\n", 1)[0].rstrip("\r").rstrip(" ") == "---":
        raise Refused("the draft starts with '---': GitHub shows such a block as YAML front matter (a table, where "
                      "YAML's tags and comments change what a reader sees), so a draft doesn't start with one")
    fields, sources, after_field, prev = {}, {}, False, "blank"
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if "\t" in line:
            raise Refused(f"the draft's line {number} holds a tab: Markdown reads a tab as up to four spaces, which "
                          "can change what a line is, so a draft uses plain spaces")
        if "[^" in line:
            raise Refused(f"the draft's line {number} holds a footnote mark ('[^'): GitHub shows footnotes at the end "
                          "of the page, where a field line would show but not be read, so a draft holds none")
        if cat.hidden_char(q35.emoji_marks_removed(line)):
            raise Refused(f"the draft's line {number} holds an invisible or control character (it could make a "
                          "field look like another)")
        if re.search(r"<[A-Za-z!?/]", line) or re.match(r"\s{0,3}(?:`{3,}|~{3,})", line):
            raise Refused(f"the draft's line {number} holds HTML (a tag, a comment, a script or similar) or opens a code "
                          "block; a draft holds neither, so every field line a reader sees is a field the preview "
                          "reads, and no other")
        if any(html.unescape(code) != code for code in CHAR_CODE.findall(line)):
            raise Refused(f"the draft's line {number} holds an HTML character code (such as '&#10;', a hidden line "
                          "break, or '&amp;'); a draft holds none, so the text the preview reads is the text a reader sees")
        if PROSE_MARKS.search(line):
            raise Refused(f"the draft's line {number} holds GitHub math ('$...$') or an emoji code (':name:'): GitHub "
                          "shows them as something else, which could show a field the preview doesn't read, so a "
                          "draft holds none")
        if any(unicodedata.category(ch) == "Zs" and ch != " " for ch in line):
            raise Refused(f"the draft's line {number} holds a space other than a plain one (such as a no-break "
                          "space): Markdown doesn't count it as blank, so it could join lines a reader sees as one")
        m, s = LINE.fullmatch(line), SOURCE.fullmatch(line)
        if (m and prev not in ("blank", "heading")) or (s and prev not in ("blank", "heading", "field", "source")):
            raise Refused(f"the draft's line {number} is a field or source line straight after other text: a reader "
                          "sees it inside that paragraph, quote or list item, not on its own, so it needs a blank line "
                          "before it (a source line may follow its field line)")
        if (m or s) and GITHUB_MARKS.search(line.split(": ", 1)[-1]):
            raise Refused(f"the draft's line {number} is a field or source line holding a mark GitHub turns into "
                          "something else ('~' strikes through, ':name:' is an emoji, '$...$' math), so a reader "
                          "wouldn't see the value the preview sends")
        if m:
            if m.group(1) in fields:
                raise Refused(f"the draft has more than one '{m.group(1)}:' line (line {number})")
            fields[m.group(1)] = " ".join(unicodedata.normalize("NFC", m.group(2) or "").split())
        elif s:
            if s.group(1) in sources:
                raise Refused(f"the draft has more than one 'source {s.group(1)}:' line (line {number})")
            sources[s.group(1)] = s.group(2).strip()
        elif (LOOKS_LIKE_FIELD.match(line) or disguised_field(line) or LOOKS_LIKE_FIELD.match(folded(line))
              or disguised_field(folded(line)) or lookalike_name(line) or shaped_like_field(line)):
            raise Refused(f"the draft's line {number} looks like a field but isn't exactly one of: {', '.join(FIELDS)} "
                          "(lower case, 'name: value', at the start of the line) or 'source <field>:'")
        elif after_field and not BLANK.fullmatch(line) and not HEADING.match(line):
            raise Refused(f"the draft's line {number} follows a field or source line without a blank line between: a "
                          "field's value must fit on its own line, so this text would be left out or read as part of it")
        after_field = bool(m or s)
        prev = ("field" if m else "source" if s else "blank" if BLANK.fullmatch(line)
                else "heading" if HEADING.match(line) else "other")
    limit = TimeLimit(RENDER_SECONDS)
    try:
        with limit:
            hidden = [line for line in visible_check(text) if line]
    except TooSlow:
        raise Refused(f"checking how GitHub shows the draft took more than {RENDER_SECONDS} seconds, so it was "
                      "stopped (Markdown slows down sharply on some long runs of lines, such as many link "
                      "definitions, '[name]: address', in a row); shorten the draft or break up such runs") from None
    finally:
        limit.stop()   # also if the timer rang just as the check ended
    if hidden:
        raise Refused(f"the draft's line {shown(hidden[0])!r} differs between the text and the rendered draft: "
                      "Markdown hides or changes a field line the preview reads, or shows a field line the "
                      "preview doesn't read, so the draft can't be used")
    for k, v in list(fields.items()) + list(sources.items()):
        if cat.hidden_char(v if k == "labels" else q35.emoji_marks_removed(v)):
            raise Refused(f"the draft's {k} holds an invisible or control character")
        if q32.hide(v) != v or q32.leftovers(v):
            raise Refused(f"the draft's {k} holds a private value (the site name, the sign-in e-mail or the token), "
                          "which would reach the payload unhidden")
    return parts, fields, sources


CITE_NAMES = {"summary": ("title", "summary"), "description": ("description",), "labels": ("labels",),
              "parent": ("parent",)}   # the names a cited line may give the value it states
DUP_LOG = ("participant", "evidence", "jira-duplicate-search")


BLANK = re.compile(r" *")                         # blank to Markdown: spaces only (a draft holds no tabs)
GITHUB_MARKS = re.compile(r"~|:[A-Za-z+][A-Za-z0-9_+-]*:|\$[^$]*\$")   # strikethrough, emoji shortcode, math
PROSE_MARKS = re.compile(r":[A-Za-z+][A-Za-z0-9_+-]*:|\$[^$]*\$")           # emoji shortcode, math: on any line
HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
CHAR_CODE = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{0,31});")   # as Markdown reads them
BLOCK_TAGS = r"</?(?:p|h[1-6]|li|ul|ol|pre|blockquote|hr|br|table|thead|tbody|tr|td|th|div)\b[^>]*>"


def rendered_lines(text: str) -> list[str]:
    """The draft as Markdown renders it (CommonMark with GitHub's strikethrough and tables), one entry per line a
    reader sees: block tags end a line, inline tags (links, emphasis, code) are removed so their words join
    the line, and an image shows its alt text."""
    from markdown_it import MarkdownIt
    rendered = MarkdownIt("commonmark").enable(["strikethrough", "table"]).render(text)   # as GitHub shows it
    rendered = re.sub(r'<img\b[^>]*?\balt="([^"]*)"[^>]*>', r"\1", rendered)
    rendered = re.sub(BLOCK_TAGS, "\n", rendered)
    rendered = re.sub(r"<[^>]*>", "", rendered)
    lines = [" ".join(html.unescape(line).split()) for line in rendered.split("\n")]
    return [re.sub(r"^\[[ xX]\] ", "", line) for line in lines]   # GitHub shows "[x] " at a line's start as a checkbox


def visible_check(text: str) -> list[str]:
    """Both ways between the draft's text and what a reader of the rendered draft sees. Listed: a field or
    source line the preview reads that doesn't appear, exactly as written, as a line of the rendered text (a
    link reference definition hides it, emphasis or an escape changes it), and a rendered line that reads as a
    field but isn't one the preview reads ("[parent](x): KAN-11" shows "parent: KAN-11")."""
    seen = rendered_lines(text)
    read = {" ".join(l.rstrip("\r").split()) for l in text.split("\n")
            if LINE.fullmatch(l.rstrip("\r")) or SOURCE.fullmatch(l.rstrip("\r"))}
    missing = [l for l in read if l not in set(seen)]
    extra = [l for l in seen if l and l not in read
             and (LINE.fullmatch(l) or SOURCE.fullmatch(l) or shaped_like_field(l))]
    return sorted(missing) + extra


def cited_value(field: str, line: str) -> str | None:
    """The value a cited line states for this field: the text after "name: ", where the name is one the
    field may be cited under (a summary may cite a proposal's "title:"); None if the line names another."""
    m = re.match(r"([A-Za-z][A-Za-z ]{0,30}): (.*)", line.strip())
    if not m or m.group(1).lower() not in CITE_NAMES.get(field, (field,)):
        return None
    return " ".join(unicodedata.normalize("NFC", m.group(2)).split())


def check_citation(field: str, value: str, source: str, draft_parts: tuple[str, ...]) -> str:
    """A local source is 'participant/...file:line': a file in this repository, outside the new-story
    folder (a draft can't cite itself or what the preview writes), whose cited line states the
    draft's value (labels: the same set). Only the project, the issue type and the reporter may cite
    Jira ('jira: ...'); their values are then checked against Jira's answer."""
    if source.startswith("jira: "):
        if field not in FROM_JIRA:
            raise Refused(f"the source of {field} says it comes from Jira, but only the {', '.join(sorted(FROM_JIRA))} "
                          f"can: {field} must cite a file and line in this repository")
        return source
    m = CITE.fullmatch(source)
    if not m:
        raise Refused(f"the source of {field} must be 'participant/...file.md:line'; it is {shown(source)!r}")
    path_parts = tuple(m.group(1).split("/"))
    if ".." in path_parts or "." in path_parts or "" in path_parts:
        raise Refused(f"the source of {field} must be a plain path inside participant/")
    for own, what in ((NEW_STORY_PARTS, "the draft and what the preview writes live"),
                      (EVIDENCE_PARTS, "this quest's logs are written")):
        folder = identity(own)
        if any(same_file(path_parts[:i], own) for i in range(1, len(path_parts))) or (
                folder is not None and any(identity(path_parts[:i]) == folder for i in range(1, len(path_parts)))):
            raise Refused(f"the source of {field} is in {rel(own)}/, where {what}: a value can't be its own source "
                          "(and a log written there could overwrite it)")
    try:
        info = (cat.ROOT.joinpath(*path_parts)).lstat()
    except OSError:
        raise Refused(f"the source of {field} ({m.group(1)}) doesn't exist") from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Refused(f"the source of {field} ({m.group(1)}) isn't an ordinary file with one name (a link can make a "
                      "file cite itself)")
    data = q35.read_file(path_parts)
    if data is None:
        raise Refused(f"the source of {field} ({m.group(1)}) doesn't exist")
    lines = data.decode("utf-8", "replace").split("\n")
    n = int(m.group(2))
    if n > len(lines):
        raise Refused(f"the source of {field} cites line {n}, but {m.group(1)} has {len(lines)} lines")
    line = lines[n - 1].rstrip("\r")
    if field == "duplicate search":
        # quest 35's run log, a "none" result, for the proposal whose title is the draft's summary
        proposal = next((l for l in reversed(lines[:n - 1]) if l.startswith("Proposal ")), "")
        logged = " ".join(unicodedata.normalize("NFC", q35.ALL_EMOJI_MARKS.sub("", value)).split())   # as quest 35 logs it
        ok = (path_parts[:len(DUP_LOG)] == DUP_LOG and line.startswith("Likely duplicates: none.")
              and f': "{logged}";' in proposal)
        why = ("isn't quest 35's 'Likely duplicates: none.' result for the proposal titled "
               f"{shown(value)!r} (it must be a line of a run log in {rel(DUP_LOG)}/)")
        if not ok:
            raise Refused(f"the source of {field} ({source}) {why}")
        return source
    stated = cited_value(field, line)
    if stated is None:
        raise Refused(f"the source of {field} ({source}) doesn't state a {field} (it must read "
                      f"'{' or '.join(CITE_NAMES.get(field, (field,)))}: value')")
    if field == "labels":
        ok = set(q35.proposal_labels(stated)) == set(q35.proposal_labels(value))
        why = f"states the labels {shown(stated)!r}, not {shown(value)!r}"
    else:
        ok = stated == value
        why = f"states {shown(stated)!r}, not the draft's {shown(value)!r}"
    if not ok:
        raise Refused(f"the source of {field} ({source}) {why}")
    return source


# ---------------------------------------------------------------- the rules from Jira

def create_rules(base: str, issue_type: str) -> dict:
    found, start = [], 0
    for _ in range(50):   # every page of issue types (Jira pages them)
        types = jira(base, f"/rest/api/3/issue/createmeta/{PROJECT}/issuetypes?maxResults=200&startAt={start}")
        listed = types.get("issueTypes", types.get("values"))
        page = [t for t in (listed if isinstance(listed, list) else []) if isinstance(t, dict)]
        found += page
        total = types.get("total")
        start += len(page)
        if not page or types.get("isLast") is True or not isinstance(total, int) or start >= total:
            break
    else:
        raise CannotRun("Jira's list of issue types had more pages than this preview reads (50)")
    match = [t for t in found if t.get("name") == issue_type]
    if not match:
        raise Refused(f"issue type {shown(issue_type)!r} isn't one Jira offers for creating in {PROJECT} "
                      f"(it offers: {', '.join(shown(t.get('name')) for t in found) or 'none'})")
    type_id = str(match[0].get("id"))
    if not re.fullmatch(r"[0-9]{1,18}", type_id):
        raise CannotRun("Jira's answer had no usable ID for that issue type")
    items, start = [], 0
    for _ in range(50):   # every page of fields (Jira pages them)
        meta = jira(base, f"/rest/api/3/issue/createmeta/{PROJECT}/issuetypes/{quote(type_id)}?maxResults=200&startAt={start}")
        listed = meta.get("fields", meta.get("values"))
        page = [f for f in (listed if isinstance(listed, list) else []) if isinstance(f, dict)]
        items += page
        total = meta.get("total")
        start += len(page)
        if not page or meta.get("isLast") is True or not isinstance(total, int) or start >= total:
            break
    else:
        raise CannotRun("Jira's create metadata had more pages than this preview reads (50)")
    by_id = {str(f.get("fieldId", f.get("key"))): f for f in items if isinstance(f.get("fieldId", f.get("key")), str)}
    return {"type_id": type_id, "fields": by_id,
            "required": sorted(k for k, f in by_id.items() if f.get("required") is True)}


def check_fields(fields: dict, rules: dict) -> list[tuple[str, str, str]]:
    """Every required field present, every given field accepted by Jira. Returns (field, rule, value)."""
    rows = []
    jira_required = set(rules["required"])
    for extra in sorted(jira_required - {JIRA_ID[n] for n in FIELDS}):
        name = shown(obj(rules["fields"].get(extra)).get("name") or extra)
        raise Refused(f"Jira requires the field {name} ({shown(extra)}), which this draft format can't give")
    for name in FIELDS:
        jid = JIRA_ID[name]
        value = fields.get(name, "")
        if jid in jira_required:
            rule = "required by Jira"
        elif name in TEAM_RULES:
            rule = "required by our team rule"
        else:
            rule = "optional"
        if rule != "optional" and not value:
            why = ("Jira's create metadata for a Story in " + PROJECT + " marks it required" if rule == "required by Jira"
                   else "our team rule: " + TEAM_RULES[name])
            raise Refused(f"{name} is required ({why}), and the draft has no {name}")
        if value and jid not in rules["fields"]:
            raise Refused(f"the draft gives {name}, but Jira's create screen for a Story in {PROJECT} has no such field")
        rows.append((name, rule, value))
    return rows


def allowed(rules: dict, jid: str, test) -> bool | None:
    """True or False when Jira lists the allowed values for the field; None when it gives no list."""
    values = obj(rules["fields"].get(jid)).get("allowedValues")
    if not isinstance(values, list):
        return None
    return any(isinstance(v, dict) and test(v) for v in values)


def default_of(field: dict) -> str:
    """What Jira fills in for a field the payload doesn't send, as it may be shown (no person's details)."""
    if field.get("hasDefaultValue") is not True:
        return "no default: left empty"
    value = field.get("defaultValue")
    if isinstance(value, dict):
        label = value.get("name") if isinstance(value.get("name"), str) else value.get("value")
        if isinstance(label, str) and "accountId" not in value:
            return f"Jira's default: {shown(label)}"
        return "Jira's default (an account or an object, not shown)"
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return f"Jira's default: {shown(value)}"
    return "Jira's default"


# ---------------------------------------------------------------- the duplicate search (quest 35's rules)

class TooSlow(BaseException):
    """A time limit is reached. A BaseException, as Ctrl-C's KeyboardInterrupt is, so that code which catches
    every ordinary error (markdown-it does, around each link's address) can't swallow it."""


EARLY = 0.001   # seconds: leeway when telling a limit's ring from a late one (clocks differ slightly)
RING_AGAIN = 0.25   # seconds: once a limit is reached, the timer rings again until the work stops


def late_ring(signum, frame) -> None:
    """Takes a ring that arrives after its timer was switched off (it is harmless then)."""


def timer_off(old) -> None:
    """Switches the timer off and puts the earlier SIGALRM handler back with the signal blocked meanwhile, so
    that a ring already on its way is taken here. A timer that runs out just as it is switched off can still
    send its ring a moment later on some systems, so if the earlier handler was the default (which ends the
    program) a harmless one is put in its place instead."""
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
    try:
        signal.setitimer(signal.ITIMER_REAL, 0)
        if signal.SIGALRM in signal.sigpending():
            signal.sigwait({signal.SIGALRM})
        signal.signal(signal.SIGALRM, late_ring if old in (signal.SIG_DFL, None) else old)
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGALRM})


TIMER = all(hasattr(signal, name) for name in ("setitimer", "pthread_sigmask", "sigpending", "sigwait"))


class TimeLimit:
    """Stops the work inside it after the given seconds, wherever it is (TooSlow), even in the middle of a
    pattern (Python stops a running pattern for a signal); once the limit is reached the timer rings again
    every RING_AGAIN seconds until the work stops. Work that ends over its limit all the same is too slow too.
    Stopping part-way needs a timer signal, which macOS and Linux have; elsewhere the work runs to the end and
    is then judged by that last check. On leaving (stop(), safe to call more than once) the timer is switched
    off and the earlier handler put back."""

    def __init__(self, seconds: float) -> None:
        self.seconds, self.active, self.old, self.ends, self.armed = seconds, False, None, 0.0, False
        self.timer = TIMER and threading.current_thread() is threading.main_thread()

    def ring(self, *_) -> None:
        # a timer never rings early, so a ring before the limit is a late one from an earlier timer: ignored
        if self.active and time.perf_counter() >= self.ends - EARLY:
            raise TooSlow()

    def __enter__(self) -> "TimeLimit":
        self.ends = time.perf_counter() + self.seconds
        if self.timer:
            self.old = signal.signal(signal.SIGALRM, self.ring)
            self.active = self.armed = True
            signal.setitimer(signal.ITIMER_REAL, self.seconds, RING_AGAIN)
        return self

    def stop(self) -> None:
        self.active = False   # first: a timer that rings now does nothing
        if self.armed:
            self.armed = False
            timer_off(self.old)

    def __exit__(self, *exc) -> bool:
        self.stop()
        if exc[0] is None and time.perf_counter() > self.ends:   # over the limit all the same: still too slow
            raise TooSlow()
        return False


class SearchClock:
    """Keeps quest 35's duplicate search within time limits, with quest 35's code unchanged. Quest 35 slows
    down sharply on some long lines (a long run of letters without a space, or many "[" markers left
    unclosed), so a timer stops it once a limit is reached, wherever it is, even in the middle of a pattern
    (Python stops a running pattern for a signal): each title or description it reads (a saved story's or
    the draft's) may take at most text_limit seconds, and the whole search at most total_limit. Once a limit
    is reached the timer rings again every RING_AGAIN seconds until the search stops, and a text or a search
    that ends over its limit all the same is too slow too. Stopping part-way needs a timer signal, which macOS
    and Linux have; elsewhere the search runs to the end and is then judged by those last checks. To name what
    was being read, quest 35's words(), preserved() and compare() and quest 34's read_records() are wrapped
    while the clock runs (no file is read for this), and put back when it stops."""

    def __init__(self, text_limit: float, total_limit: float) -> None:
        self.text_limit, self.total_limit = text_limit, total_limit
        self.where = ""          # what is being read: a story's file, a story's title, or the draft's description
        self.draft = False       # the draft's own text is being read
        self.in_text, self.active, self.reason = False, False, ""
        self.started = self.deadline = 0.0
        self.saved = None
        self.timer = TIMER and threading.current_thread() is threading.main_thread()

    def check(self) -> None:
        """Sets the timer for the time that is left (this text's, or the whole search's)."""
        now = time.perf_counter()
        left = self.deadline - now
        if self.in_text:
            left = min(left, self.started + self.text_limit - now)
        if left <= 0:
            self.ring()   # a limit is reached: TooSlow
        elif self.timer:
            signal.setitimer(signal.ITIMER_REAL, left, RING_AGAIN)

    def ring(self, *_) -> None:   # a limit is reached
        if not self.active:
            return
        now = time.perf_counter()
        if now >= self.deadline - EARLY:
            self.reason = "total"
        elif self.in_text and now >= self.started + self.text_limit - EARLY:
            self.reason = "text"
        else:   # no limit reached: a late ring from an earlier timer (a text that just ended is judged in words())
            return
        raise TooSlow()

    def __enter__(self) -> "SearchClock":
        real = (q35.words, q35.preserved, q35.compare, q35.cat.read_records)
        clock, files = self, {}

        def read_records():   # quest 34's list of the story files it accepted: their names, by content
            stories, skipped, found = real[3]()
            for r in stories:
                files.setdefault(r["sha256"], r["file"])
            return stories, skipped, found

        def words(text: str) -> list[str]:   # one title or description: its own time starts now
            clock.in_text, clock.started = True, time.perf_counter()
            clock.check()
            try:
                result = real[0](text)
            finally:
                clock.in_text = False
            if clock.active and time.perf_counter() - clock.started > clock.text_limit:   # over all the same
                clock.reason = "text" if time.perf_counter() < clock.deadline else "total"
                raise TooSlow()
            if clock.active:
                clock.check()   # the timer again, for the whole search
            return result

        def preserved(data: bytes) -> dict:   # quest 35 reads a story file: note which one
            clock.where = files.get(hashlib.sha256(data).hexdigest(), "a saved story")
            return real[1](data)   # (a file quest 34 accepted: its name was noted from quest 34's list)

        def compare(p: dict, r: dict) -> dict:   # the draft against one story: titles are read here
            clock.where = f"the story {r.get('key') or 'without a key'}'s title"
            return real[2](p, r)

        self.saved = (real, signal.signal(signal.SIGALRM, self.ring) if self.timer else None)
        q35.words, q35.preserved, q35.compare, q35.cat.read_records = words, preserved, compare, read_records
        self.deadline = time.perf_counter() + self.total_limit
        self.active = True
        self.check()
        return self

    def stop(self) -> None:
        """Turns the timer off and puts quest 35's functions back (safe to call more than once)."""
        self.active = False   # first: a timer that rings now does nothing
        if self.saved is None:
            return
        real, old = self.saved
        self.saved = None
        try:
            if self.timer:
                timer_off(old)
        finally:
            q35.words, q35.preserved, q35.compare, q35.cat.read_records = real

    def __exit__(self, *exc) -> bool:
        self.stop()
        if exc[0] is None and time.perf_counter() > self.deadline:   # over the limit all the same: still too slow
            self.reason = "total"
            raise TooSlow()
        return False


def duplicate_search(fields: dict) -> tuple[list[str], set, str]:
    clock = SearchClock(TEXT_SECONDS, TOTAL_SECONDS)
    try:
        with clock:
            return search_with(fields, clock)
    except TooSlow:
        slow = (f"took more than {TEXT_SECONDS} seconds on {clock.where or 'one text'} alone, so it was stopped ("
                if clock.reason == "text" else
                f"took more than {TOTAL_SECONDS} seconds in all, so it was stopped (it was reading "
                f"{clock.where or 'the saved stories'} at the time; ")
        why = ("quest 35's search slows down sharply on some long lines, such as a long run of letters without a "
               "space or many '[' markers left unclosed)")
        if clock.draft and clock.reason == "text":
            raise Refused(f"quest 35's duplicate search {slow}{why}; a title or description may take at most "
                          f"{TEXT_SECONDS} seconds. Add spaces to the draft's description, or shorten it") from None
        fix = ("Shorten such text in that record (or leave it out)" if clock.reason == "text" else
               "Shorten such text in the slowest records (or leave them out)")
        raise CannotRun(f"quest 35's duplicate search {slow}{why}. One title or description may take at most "
                        f"{TEXT_SECONDS} seconds and the whole search at most {TOTAL_SECONDS}. {fix}, and run "
                        f"again") from None
    finally:
        clock.stop()   # also if a timer rang just as the search ended


def search_with(fields: dict, clock: SearchClock) -> tuple[list[str], set, str]:
    rows, skipped, found = q35.read_story_rows()
    clock.where, clock.draft = "the draft's description", True
    text = q35.fixture_text(rows, skipped, found)
    say(f"Catalog searched: {rel(CATALOG_PARTS)} (built just now, and saved with the payload if the run ends with no change in Jira's search, from every record in participant/context/jira/stories/ "
        f"with quest 35's own code), SHA-256 {q35.sha(text.encode('utf-8'))}: {len(rows)} stor(ies), "
        f"{len(skipped)} file(s) not included.")
    p = {"name": "draft.md", "description": fields["description"],
         "title": " ".join(unicodedata.normalize("NFC", q35.ALL_EMOJI_MARKS.sub("", fields["summary"])).split()),
         "labels": sorted({unicodedata.normalize("NFC", l).casefold() for l in q35.proposal_labels(fields.get("labels", ""))}),
         "parent": fields.get("parent") or None, "words": q35.plain_words(fields["description"])}
    clock.draft = False
    say(f"Draft as searched: \"{p['title']}\"; labels {', '.join(p['labels']) or '(none)'}; parent {p['parent'] or '-'}; "
        f"description key words: {' '.join(p['words'])}")
    results = [q35.compare(p, r) for r in q35.parse_fixture(text)]
    order = {"High": 0, "Medium": 1, "Low": 2}
    matches = sorted([m for m in results if m["confidence"]], key=lambda m: (order[m["confidence"]], q35.key_order(m["row"]["key"])))
    if not matches:
        say("Likely duplicates: none. Recommendation: proceed (create the new item; a person decides).")
    for m in matches:
        r = m["row"]
        say(f"  {r['key']} \"{shown(r['title'])}\" ({shown(r['status'])}): confidence {m['confidence']}; signals matched "
            f"{len(m['matched'])} of 4: {'; '.join(m['signals'][k] for k in m['matched'])}. "
            f"Recommendation: {q35.recommendation(m)}.")
    near = [m for m in results if not m["confidence"] and (m["title"] or m["epic"] or len(m["matched"]) >= 2)]
    for m in sorted(near, key=lambda m: q35.key_order(m["row"]["key"])):
        note = ("the draft's own parent epic" if m["epic"] else f"{len(m['matched'])} signal(s): {', '.join(m['matched']) or 'none'}")
        say(f"  looked at, not reported: {m['row']['key']} \"{shown(m['row']['title'])}\": {note}"
            + (f"; title: {m['title']}" if m["title"] else ""))
    return [f"{m['row']['key']}={m['confidence']}" for m in matches], {r["key"] for r in rows}, text


# ---------------------------------------------------------------- the payload

def adf(text: str) -> dict:
    return {"type": "doc", "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]}


def build_payload(fields: dict, rules: dict, reporter: str | None) -> dict:
    f = {"project": {"key": fields["project"]}, "issuetype": {"id": rules["type_id"]},
         "summary": fields["summary"], "description": adf(fields["description"])}
    if reporter:
        f["reporter"] = {"id": reporter}
    labels = q35.proposal_labels(fields.get("labels", ""))
    if labels:
        f["labels"] = labels
    if fields.get("parent"):
        f["parent"] = {"key": fields["parent"]}
    return {"fields": f}


def payload_bytes(payload: dict) -> bytes:
    """The exact request body a later write sends: this JSON, these bytes (sorted keys, two-space indent)."""
    return (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def payload_text(rows, sources, rules, sent: dict, body: bytes, checks: list[str]) -> str:
    L = ["# Payload preview: the exact story a later write would create", "",
         "**Generated by `participant/tools/preview-jira-story.py`. Nothing was sent: this preview makes GET "
         "requests only.** A later, approved write sends exactly the JSON at the end, byte for byte (its SHA-256 "
         "is given, so the write can prove it sends the same bytes).", "",
         f"- **Request:** `POST {API}/rest/api/3/issue` (the site and cloud ID are withheld here)",
         f"- **Target project:** {PROJECT}", f"- **Issue type:** {ISSUE_TYPE} (Jira's ID {rules['type_id']})", "",
         "The description is sent in Jira's document format (one paragraph holding the text below), as the "
         "exact payload at the end shows; every other value is sent in the form the exact payload shows (for "
         "example, the project as its key and a label list as a list).", "",
         "## The draft's fields", "", "| Field | Jira field | Value sent | Rule | Source |", "| --- | --- | --- | --- | --- |"]
    for name, rule, value in rows:
        jid = JIRA_ID[name]
        if jid in sent:
            shown_value = cat.cell(sent[jid])
        elif name == "reporter":
            shown_value = "not sent: Jira sets the creating account (see the checks)"
        else:
            shown_value = "-"
        L.append("| " + " | ".join([name, f"`{jid}`", shown_value, rule, cat.cell(sources.get(name, "-"))]) + " |")
    L += ["", f"## Every field on Jira's create screen for a Story in {PROJECT}", "",
          "From Jira's create metadata, read during this preview. A field the payload doesn't send is filled in by "
          "Jira: with its default if it has one, otherwise left empty.", "",
          "| Jira field | Name | Required by Jira | In the payload | If not sent |", "| --- | --- | --- | --- | --- |"]
    for jid in sorted(rules["fields"]):
        f = obj(rules["fields"][jid])
        L.append("| " + " | ".join([f"`{cat.cell(shown(jid))}`", cat.cell(shown(f.get("name") or "-")),
                                    "yes" if f.get("required") is True else "no",
                                    "yes" if jid in sent else "no",
                                    "-" if jid in sent else cat.cell(default_of(f))]) + " |")
    L += ["", "## Checks made for this preview", ""] + [f"- {cat.cell(c)}" for c in checks]
    L += ["", f"## The exact payload (SHA-256 `{hashlib.sha256(body).hexdigest()}`)", "", "```json"]
    L += body.decode("utf-8").rstrip("\n").split("\n") + ["```", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- the preview

def write_pair(payload_parts: tuple[str, ...], payload: str, catalog: str) -> None:
    """Writes the payload, then the catalog. If the catalog can't be written (or the run is stopped
    between the two), the payload is put back as it was, so a failed run leaves no new payload behind."""
    old = q35.read_file(payload_parts)
    q35.write_file(payload_parts, payload)
    try:
        q35.write_file(CATALOG_PARTS, catalog)
    except BaseException:
        try:
            restore(payload_parts, old)
        except BaseException as error:
            raise RollbackFailed("the earlier payload couldn't be put back") from error
        raise


def restore(payload_parts: tuple[str, ...], old: bytes | None) -> None:
    """Puts the earlier payload back exactly (or removes the new one if there was none)."""
    dfd = cat.open_dir(payload_parts[:-1])   # through the repository's folder, as every write is
    try:
        if old is None:
            os.unlink(payload_parts[-1], dir_fd=dfd)
        else:   # the earlier bytes exactly as they were, whatever their encoding
            temp = f"{payload_parts[-1]}.{os.getpid()}.{os.urandom(8).hex()}.tmp"
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(old)
                os.replace(temp, payload_parts[-1], src_dir_fd=dfd, dst_dir_fd=dfd)
            except BaseException:
                try:
                    os.unlink(temp, dir_fd=dfd)
                except OSError:
                    pass
                raise
    finally:
        os.close(dfd)


def preview(draft: str, payload_parts: tuple[str, ...], base: str) -> int:
    before = snapshot(base)
    show_snapshot(before, "before the preview")
    result, pending = "refused", None
    try:
        draft_parts = q35.place(draft, NEW_STORY_PARTS, "the draft")
        if draft_parts[-1].casefold().startswith("payload") or same_file(draft_parts, CATALOG_PARTS):
            raise CannotRun("the draft can't be a payload file or the catalog the preview writes")
        parts, fields, sources = read_draft(draft)
        if same_file(payload_parts, parts) or same_file(payload_parts, CATALOG_PARTS):
            raise CannotRun("--payload can't be the draft or the catalog")
        say(f"Draft: {rel(parts)}")
        cited = {}
        for name in FIELDS:
            value = fields.get(name, "")
            if value and name not in sources:
                raise Refused(f"the draft's {name} has no source line ('source {name}: ...')")
            if name in sources:
                cited[name] = check_citation(name, value, sources[name], parts)
        say(f"Field citations checked: {len(cited)}. Each file citation states the same value it is cited for (labels: the same set), "
            "under that field's name (a summary may cite a proposal's 'title:'); the project, issue type and reporter "
            "are checked against Jira's answers below.")
        if fields.get("project") != PROJECT:
            raise Refused(f"this preview is for project {PROJECT}; the draft says {shown(fields.get('project') or '(none)')}")
        if fields.get("issue type") != ISSUE_TYPE:
            raise Refused(f"this preview builds a {ISSUE_TYPE}; the draft's issue type is {shown(fields.get('issue type') or '(none)')!r}")
        if fields.get("reporter") and fields["reporter"] != SIGNED_IN:
            raise Refused(f"the reporter must be '{SIGNED_IN}' (the account that would create it)")
        rules = create_rules(base, ISSUE_TYPE)
        say(f"Jira's create metadata for a {shown(fields.get('issue type') or 'Story')} in {PROJECT}: "
            f"{len(rules['fields'])} field(s); required by Jira: {', '.join(shown(r) for r in rules['required'])}; "
            f"required by our team rules too: {', '.join(TEAM_RULES)} ({'; '.join(TEAM_RULES.values())}).")
        rows = check_fields(fields, rules)
        project_ok = allowed(rules, "project", lambda v: v.get("key") == PROJECT)
        type_ok = allowed(rules, "issuetype", lambda v: str(v.get("id")) == rules["type_id"])
        if project_ok is False:
            raise Refused(f"Jira doesn't list {PROJECT} as an allowed project for this issue type")
        if type_ok is False:
            raise Refused("Jira doesn't list this issue type as allowed")
        say(f"Allowed values: project {PROJECT} "
            + ("is in Jira's list" if project_ok else "(Jira gave no list to check against)")
            + f"; issue type {ISSUE_TYPE} (ID {rules['type_id']}) "
            + ("is in Jira's list." if type_ok else "(Jira gave no list to check against)."))
        units = len(fields["summary"].encode("utf-16-le")) // 2   # Jira counts UTF-16 units: some characters count twice
        if units > MAX_SUMMARY:
            raise Refused(f"the summary is {units} characters long as Jira counts them (some emoji and rare characters "
                          f"count as two); Jira takes at most {MAX_SUMMARY}")
        listed = q35.proposal_labels(fields.get("labels", ""))
        twice = sorted({label for label in listed if listed.count(label) > 1})
        if twice:
            raise Refused(f"the draft lists the label {shown(twice[0])!r} more than once; list each label once")
        for label in listed:
            if any(ch.isspace() for ch in label):
                raise Refused(f"the label {label!r} holds a space, which Jira doesn't allow")
            if len(label.encode("utf-16-le")) // 2 > MAX_LABEL:
                raise Refused(f"a label is longer than Jira takes ({MAX_LABEL} characters)")
        units = len(fields.get("description", "").encode("utf-16-le")) // 2
        if units > MAX_TEXT:
            raise Refused(f"the description is {units} characters long as Jira counts them; Jira takes at most {MAX_TEXT}")
        if fields.get("parent"):
            if not cat.KEY.fullmatch(fields["parent"]):
                raise Refused(f"the parent {shown(fields['parent'])!r} isn't a Jira key")
            if fields["parent"] not in before["types"]:
                raise Refused(f"the parent {fields['parent']} isn't an item in {PROJECT} (Jira's list, read just now)")
            if before["types"][fields["parent"]] != "Epic":
                raise Refused(f"the parent {fields['parent']} is a {shown(before['types'][fields['parent']] or 'item')}, "
                              "not an epic: a story's parent must be an epic")
        say("Required fields: all present (" + "; ".join(f"{n}: {r}" for n, r, v in rows if r != "optional") + ").")
        if "duplicate search" not in sources:
            raise Refused("the draft has no 'source duplicate search:' line: it must cite quest 35's 'none' result for "
                          "this proposal (the preview also searches again below)")
        # checked once the summary is known to be there: it names the proposal
        cited["duplicate search"] = check_citation("duplicate search", fields["summary"], sources["duplicate search"], parts)
        say(f"Duplicate search citation checked: {cited['duplicate search']} is quest 35's 'Likely duplicates: none.' "
            f"result for the proposal titled \"{fields['summary']}\".")
        account = jira(base, "/rest/api/3/myself").get("accountId")
        if not isinstance(account, str) or not cat.ACCOUNT.fullmatch(account):
            raise CannotRun("Jira's answer for the signed-in account had no usable account ID")
        say(f"Signed-in account (the reporter): {account}")

        say("")
        perms = obj(jira(base, f"/rest/api/3/mypermissions?projectKey={PROJECT}&permissions=CREATE_ISSUES,MODIFY_REPORTER").get("permissions"))
        have = obj(perms.get("CREATE_ISSUES")).get("havePermission")
        modify = obj(perms.get("MODIFY_REPORTER")).get("havePermission")
        yn = lambda v: "yes" if v is True else "no" if v is False else "unknown"
        say(f"Permission check (Jira's answer for the signed-in account in {PROJECT}): 'Create issues': {yn(have)}; "
            f"'Modify reporter' (needed to send the reporter field): {yn(modify)}.")
        say("This preview's token is used for GET requests only: it reads, and a later write (with a person's "
            "approval, in another quest) is what would send the payload.")
        if have is not True:
            raise Refused(f"the account's 'Create issues' permission in {PROJECT} is {yn(have)}: a write would be refused")
        reporter = account if fields.get("reporter") else None
        if reporter and modify is not True:
            if obj(rules["fields"].get("reporter")).get("hasDefaultValue") is not True:
                raise Refused("the account can't set the reporter ('Modify reporter': " + yn(modify) + "), and Jira "
                              "gives the required reporter field no default: a write would be refused")
            reporter = None
            say("The reporter isn't sent: without 'Modify reporter', Jira would refuse it; Jira's default sets the "
                "creating account instead.")

        say("")
        say("Duplicate search (quest 35's rules), before anything is created:")
        dupes, searched, catalog = duplicate_search(fields)
        unsearched = sorted({k for k, _ in before["items"]} - searched, key=q35.key_order)
        say(f"Jira's {PROJECT} items not in the local records, so not searched: {', '.join(unsearched) or 'none'}.")

        payload = build_payload(fields, rules, reporter)
        body = payload_bytes(payload)
        sent = {"project": fields["project"], "issuetype": f"{ISSUE_TYPE} (ID {rules['type_id']})", "summary": fields["summary"],
                "description": fields["description"]}
        if reporter:
            sent["reporter"] = reporter
        if fields.get("labels"):
            sent["labels"] = ", ".join(q35.proposal_labels(fields["labels"]))
        if fields.get("parent"):
            sent["parent"] = fields["parent"]
        checks = [f"Duplicate search: {'none, recommendation proceed' if not dupes else ', '.join(dupes)} "
                  f"(catalog {rel(CATALOG_PARTS)}; not searched: {', '.join(unsearched) or 'none'})",
                  f"Permission in {PROJECT}: 'Create issues': {yn(have)}; 'Modify reporter': {yn(modify)}"
                  + ("" if reporter else " (so the reporter isn't sent; Jira sets the creating account)"),
                  f"Required fields: Jira's ({', '.join(rules['required'])}) and our team rules ({', '.join(TEAM_RULES)}): all present",
                  f"Duplicate search source: {cited.get('duplicate search', '-')}"]
        text = payload_text(rows, sources, rules, sent, body, checks)
        if q32.leftovers(text) or q32.hide(text) != text:   # the payload is saved as it is, so nothing private may be in it
            raise Refused("the payload would hold a private value (the site name, the sign-in e-mail or the token)")
        if q32.leftovers(catalog) or q32.hide(catalog) != catalog:   # the catalog is saved too: the same rule
            raise Refused("the catalog would hold a private value (the site name, the sign-in e-mail or the token)")
        pending = (catalog, text, hashlib.sha256(body).hexdigest())   # written only once Jira's search shows no change
        say("")
        say(f"Payload built; SHA-256 of the exact JSON body: {pending[2]}")
        say(f"POST {API}/rest/api/3/issue would send:")
        for line in body.decode("utf-8").rstrip("\n").split("\n"):
            say("  " + line)
        result = (f"previewed; duplicates {'none' if not dupes else ' '.join(dupes)}; "
                  f"create permission {yn(have)}; reporter {'sent' if reporter else 'not sent (Jira default)'}")
        code = 0
    except Refused as error:
        say(f"REFUSED: {error}. Nothing was built; no payload was written.")
        result = f"refused ({error})"
        code = 1
    except (CannotRun, cat.CannotRun, q32.CannotRun, q35.CannotRun) as error:   # still compare Jira and report
        say(f"COULDN'T RUN: {shown(error)}. Nothing was built; no payload was written.")
        result, pending = f"couldn't run ({shown(error)})", None
        code = 2
    say("")
    after = snapshot(base)
    show_snapshot(after, "after the preview")
    same = before["sha"] == after["sha"] and before["count"] == after["count"] and before["newest"] == after["newest"]
    say(f"Jira unchanged in its search: {'yes' if same else 'NO'} (item count, newest key and every last update "
        "compared; Jira's search can lag a few seconds behind a change, so a change made by someone else in "
        "those seconds may not show).")
    say("Requests made: " + "; ".join(q32.REQUESTS))
    bad = [r for r in q32.REQUESTS if not r.startswith("GET ")]
    say("Only GET requests were made; this run created or changed nothing in Jira." if not bad else f"NOT ONLY GET: {bad}")
    if pending and same and not bad:   # every check passed and Jira's search shows no change: now, and only now, files are written
        try:
            write_pair(payload_parts, pending[1], pending[0])
        except RollbackFailed:
            say(f"COULDN'T WRITE the catalog, and putting the earlier payload back failed too: the new payload may "
                f"still be in {rel(payload_parts)}. Don't use it; run the preview again.")
            say(f"RESULT: not written (a file couldn't be written); Jira unchanged in its search: {'yes' if same else 'NO'}")
            return 2
        except OSError:
            say("COULDN'T WRITE the payload and catalog; nothing new was left behind (the earlier payload is as it was).")
            say(f"RESULT: not written (a file couldn't be written); Jira unchanged in its search: {'yes' if same else 'NO'}")
            return 2
        say(f"Payload: {rel(payload_parts)} written; SHA-256 of the exact JSON body: {pending[2]}")
        say(f"Catalog: {rel(CATALOG_PARTS)} written.")
    elif pending:
        say("Nothing was written: Jira changed during the run, or a request wasn't a GET, so the payload may be stale.")
        result = "not written (Jira changed during the run, or a request wasn't a GET)"
    say(f"RESULT: {result}; Jira unchanged in its search: {'yes' if same else 'NO'}")
    return code if same and not bad else 2


LOG_STARTS = (b"preview-jira-story ", b"jira-create-story-preview: ")   # this tool's log, or the record script's


def overwritable(log: tuple[str, ...]) -> bool:
    """A log may replace a file only if there is none yet, or it is a log of this tool (or of its record
    script): never another file, such as one a draft cites, whatever stopped the run."""
    try:
        data = q35.read_file(log)
    except (OSError, cat.CannotRun, q35.CannotRun):   # not readable as an ordinary file: left alone
        return False
    return data is None or data.startswith(LOG_STARTS)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("draft")
    parser.add_argument("--payload", default=rel(PAYLOAD_PARTS))
    parser.add_argument("--log")
    parser.add_argument("--append", action="store_true")
    try:
        args = parser.parse_args()
    except SystemExit as stop:
        return 0 if stop.code in (0, None) else 2
    code, log = 2, None
    try:
        cat.EVIDENCE_PARTS = EVIDENCE_PARTS
        # first of all, so the private values are known (and hidden) before anything is printed or logged,
        # even a message about the arguments (some name a path)
        base = q32.connect()
        if args.append and not args.log:
            raise CannotRun("--append needs --log")
        try:
            log = cat.log_parts(args.log)
        except cat.CannotRun as error:
            raise CannotRun(str(error).replace("jira-build-index", EVIDENCE_PARTS[-1])) from None
        payload_parts = q35.place(args.payload, NEW_STORY_PARTS, "--payload")
        if not payload_parts[-1].startswith("payload"):
            raise CannotRun("--payload must be a file named payload...md in the new-story folder, so it can never "
                            "be the draft, the catalog or any other file there")
        for target in (payload_parts, CATALOG_PARTS) + ((log,) if log else ()):
            q35.read_file(target)   # each must be absent or an ordinary file (not a folder or a link), checked now
        now = dt.datetime.now().astimezone()
        off = now.strftime("%z")
        say(f"preview-jira-story {VERSION}, run {now.strftime('%m-%d-%Y')} {now.strftime('%I:%M %p').lstrip('0')} "
            f"(UTC{off[:3]}:{off[3:]})")
        code = preview(args.draft, payload_parts, base)
    except (CannotRun, cat.CannotRun, q32.CannotRun, q35.CannotRun) as error:
        say(f"COULDN'T RUN: {shown(error)}")
        code = 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written")
        code = 2
    written = "the payload and catalog were written and checked; only the log wasn't saved" if code == 0 else ""
    leaks = sorted(set(WITHHELD) | set(q32.leftovers("\n".join(out))))
    if leaks:
        print(f"NOT SAVED: the output held {', '.join(leaks)}" + (f" ({written})" if written else ""))
        return 2
    if log is not None and (q32.hide(rel(log)) != rel(log) or q32.leftovers(rel(log))):
        # checked here, once the private values are known (they are learnt when the run connects to Jira):
        # the log's name is printed when it is saved, so such a name is never used or shown
        print("LOG NOT SAVED: the --log file's name holds a private value (such as a piece of the token); name it "
              "something else")
        return 2
    if log is not None and not args.append and not overwritable(log):
        print(f"LOG NOT SAVED: {rel(log)} already exists and isn't a log this tool wrote, so it was left as it "
              "was (name a new file, or a log of this tool's, or use --append)")
        return 2
    if log is not None:
        try:
            cat.out[:] = out
            cat.save_log(log, args.append)
        except OSError:
            print("COULDN'T SAVE the log" + (f" ({written})" if written else ""))
            code = 2
    return code


if __name__ == "__main__":
    sys.exit(main())
