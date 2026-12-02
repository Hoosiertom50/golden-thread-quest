#!/usr/bin/env python3
"""Search the local Jira catalog for likely duplicates before new work is created.

Part of the jira-duplicate-search quest. Run from the repository root:

  .venv/bin/python participant/tools/find-jira-duplicates.py catalog
      build participant/context/jira/duplicates/fixture.md, the catalog the search reads, from the story
      records in participant/context/jira/stories/ (generated; the records are the source of truth)
  .venv/bin/python participant/tools/find-jira-duplicates.py search <proposal.md> [--report <file.md>]
      search that catalog for likely duplicates of a proposed item (a small file in
      participant/context/jira/duplicates/proposals/), and optionally write the report

Any of them can add `--log participant/evidence/jira-duplicate-search/<attempt>/logs/<name>.txt [--append]`.

The signals (decided by Tom Carter), strongest first; the title is the weakest and never counts:
  1. description: the proposal's and the story's descriptions share key words (after dropping common
     words): "strong" when 3 or more are shared and they make up at least 40% of the shorter one's key
     words, "partial" when 2 or more are shared;
  2. labels: at least one label in common;
  3. parent or link: the same parent epic as the proposal, or linked to the proposal's parent epic;
  4. open: the story isn't done yet (a done duplicate is still reported, but weighed lower).
  The title only adds a note ("same title", "title words shared"); it is never one of the signals counted.
  The proposal's own parent epic is never a candidate: a story isn't a duplicate of the epic it belongs to.

A story is reported only when at least three of the four signals match (so at least two of them are
description, labels or parent-or-link: "open" alone says nothing about sameness). Its confidence, by rule:
  High:   description strong AND parent-or-link, and the story still open;
  Medium: any other match that includes the description (strong or partial);
  Low:    three signals without the description.
The recommendation is merge, link or proceed; the search only recommends: a person decides.

The search reads only the catalog (after checking it still matches the records) and the proposal; it
writes only the report and the log. It never changes the catalog: its SHA-256 is printed before and after.
Makes no network request. Exit codes: 0 done (matches found or not), 1 the catalog is out of date (the
search still runs, and says so in its output and its report), 2 couldn't run or the catalog changed.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path

VERSION = "1.23.0"
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("build_jira_catalog", HERE / "build-jira-catalog.py")
cat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cat)   # quest 34's generator: its safe folder walk, file reading, value checks, escaping
spec32 = importlib.util.spec_from_file_location("read_jira_story", HERE / "read-jira-story.py")
q32 = importlib.util.module_from_spec(spec32)
spec32.loader.exec_module(q32)   # quest 32's reader, which wrote the records: its own rule for invisible characters

ROOT = cat.ROOT
FIXTURE_PARTS = ("participant", "context", "jira", "duplicates", "fixture.md")
PROPOSALS_PARTS = ("participant", "context", "jira", "duplicates", "proposals")
EVIDENCE_PARTS = ("participant", "evidence", "jira-duplicate-search")
STOP = set("""a an and are as at be by can for from has have in into is it its of on or our so that the their
them then there these they this to up was we were what when which who will with without you your
each every some any all more most than too very just also only both not no yes own same other such
guests guest user users""".split())
DONE = "done"


class CannotRun(Exception):
    pass


class TooLarge(CannotRun):
    pass


NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,96}\.md")   # proposal and report file names: plain, no Markdown


def key_order(key: str) -> tuple:
    """Sort order for a key as the catalog shows it; a gap or anything that isn't a key goes last."""
    if cat.KEY.fullmatch(key):
        project, number = key.rsplit("-", 1)
        return (0, project, int(number), "")
    return (1, "", 0, key)


def place(path: str, folder: tuple[str, ...], what: str) -> tuple[str, ...]:
    """A .md file directly inside folder, given from the repository root, with a plain file name."""
    rel = os.path.normpath(path)
    parts = tuple(Path(rel).parts)
    if (os.path.isabs(rel) or rel.startswith("..") or parts[:len(folder)] != folder
            or len(parts) != len(folder) + 1 or not NAME.fullmatch(parts[-1])):
        raise CannotRun(f"{what} must be a .md file in {'/'.join(folder)}/ with a plain name "
                        "(letters, digits, '.', '_', '-')")
    return parts


out: list[str] = []


def say(line: str = "") -> None:
    out.append(line)
    print(line)


# ---------------------------------------------------------------- reading records (via quest 34's reader)

# A link in quest 32's Markdown is [text](<address>), the address escaped with backslashes: removed exactly,
# up to its closing ">)", so a word written right after it is kept.
# A whole link, [text](<address>): its visible text joins what is next to it (Re[fund](<...>) reads "Refund"),
# unless that text is itself an address. The story's own brackets are escaped ("\[") and never match.
LINKED = re.compile(r"(?<!\\)\[((?:\\.|[^\[\]\\\n])*)\]\(<(?:\\.|[^\\<>\n])*>\)")
DEST = re.compile(r"\]\(<(?:\\.|[^\\<>\n])*>\)")
# What's left that is an address is dropped as a whole run of non-space text: anything with a scheme
# (https:, file:, smb:...), a path ("/browse/KAN-1"), a domain-like name ("docs.google.com"), or <site>.
ADDRESS = re.compile(r"[^\s\[\]()<>]*(?:[A-Za-z][A-Za-z0-9+.-]*:/|/[^\s\[\]()<>]|\w\.[A-Za-z][\w-]*\.|"
                     r"\w\.(?:com|org|net|io|dev|app|edu|gov|co|uk|us)\b|<site>|<cloud id>)[^\s\[\]()<>]*", re.I)
LINK = re.compile(r"(?:mailto|tel|urn):\S+|www\.\S+", re.I)
INVISIBLE = re.compile(r"\\{1,2}(?:u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8}))")   # quest 32 writes one as \uXXXX (its \ escaped)


FENCE = re.compile(r"([ \t>]*)(`{3,}|~{3,})(.*)")
PANEL = re.compile(r"[ \t>]*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*")


INLINE_CODE = re.compile(r"(?<![`\\])(`+)(?!`)(.+?)(?<!`)\1(?!`)")


def split_inline_code(text: str) -> tuple[str, list[str]]:
    """Takes inline code (between backticks) out of quest 32's Markdown prose: its contents are the story's
    own text, written unescaped, so formatting rules mustn't touch them ("refund*order*retry" stays three
    words). Each span is replaced by a placeholder in its place (private-use characters, which quest 32
    always escapes, so they can't come from a story), and put back after the prose is cleaned, without a
    space, so "Re`fund`" still reads "Refund". Returns the prose with placeholders, and the contents."""
    spans = []
    def take(m: re.Match) -> str:
        spans.append(m.group(2))
        return f"\ue000{len(spans) - 1}\ue001"
    return INLINE_CODE.sub(take, text), spans


def split_code(text: str) -> tuple[str, str]:
    """Splits quest 32's Markdown into its prose and the contents of its code blocks, dropping the lines it
    writes for Jira formatting: each code block's opening fence (with its language) and its closing fence,
    and a panel's tag. A code block closes only at a fence with exactly the opening fence's prefix (the
    "> " of a quote, a list's indent) and nothing after it, so a line of the story's own code that looks
    like a fence (">  ```", "~~~ x") stays the story's text."""
    prose, code, fence = [], [], None
    for line in text.split("\n"):
        m = FENCE.fullmatch(line)
        if fence is None:
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):   # an opening fence, as CommonMark reads one
                fence = (m.group(1), m.group(2)[0], len(m.group(2)))
            elif not PANEL.fullmatch(line):
                prose.append(line)
        elif (m and m.group(1) == fence[0] and m.group(2)[0] == fence[1] and len(m.group(2)) >= fence[2]
              and not m.group(3).strip()):
            fence = None   # the block's closing fence
        else:
            code.append(line[len(fence[0]):] if line.startswith(fence[0]) else line)
    return "\n".join(prose), "\n".join(code)


def unhide(text: str) -> str:
    """Drops each \\uXXXX that quest 32 wrote for an invisible character, judged by quest 32's own visible()
    (a soft hyphen inside a word doesn't split it); a \\uXXXX naming a visible character is the story's own
    text and stays."""
    def one(m: re.Match) -> str:
        n = int(m.group(1) or m.group(2), 16)
        if n > 0x10FFFF:
            return m.group(0)   # not a character at all: the story's own text
        ch = chr(n)
        return "" if ch not in "\n\t" and q32.visible(ch) != ch else m.group(0)   # what quest 32 itself escapes
    return INVISIBLE.sub(one, text)


# an emoji's own marks, never part of a word: variation selectors, and the tag characters of a flag (🏴 Scotland)
EMOJI_MARK = re.compile("[\ufe00-\ufe0f\U000e0100-\U000e01ef\U000e0020-\U000e007f]")
JOINER = re.compile("[\u200c\u200d]")                              # zero-width (non-)joiners: join, never split
ALL_EMOJI_MARKS = re.compile("[\ufe00-\ufe0f\U000e0100-\U000e01ef\U000e0020-\U000e007f\u200c\u200d]")   # all of the above


def emoji_marks_removed(text: str) -> str:
    """The text without the invisible marks that belong to an emoji: a flag's tag characters (only as one of the
    three subdivision flags, England, Scotland, Wales), a variation selector right after an emoji or keycap
    base, and a zero-width joiner between two emoji. Any other such mark is left in, to be refused."""
    # 🏴 + tag letters + cancel: only the three subdivision flags Unicode defines (England, Scotland, Wales),
    # so no other text can hide in tag characters
    text = re.sub("(\U0001F3F4)(?:\U000E0067\U000E0062(?:\U000E0065\U000E006E\U000E0067|\U000E0073\U000E0063\U000E0074"
                  "|\U000E0077\U000E006C\U000E0073))\U000E007F", r"\1", text)
    out, selector_used = [], False
    for ch in text:
        prev = out[-1] if out else ""
        emoji_base = bool(prev) and (emoji_like(prev) or prev in "0123456789#*")
        if ch in "\ufe0e\ufe0f" and emoji_base and not selector_used:
            selector_used = True   # one selector per base: a run of them could carry hidden bits
            continue
        selector_used = False
        out.append(ch)
    text = "".join(out)
    skin = lambda ch: 0x1F3FB <= ord(ch) <= 0x1F3FF   # a skin-tone modifier, which a joiner may follow (👨🏽‍💻)
    return "".join(ch for i, ch in enumerate(text)
                   if not (ch == "\u200d" and 0 < i < len(text) - 1 and (emoji_like(text[i - 1]) or skin(text[i - 1]))
                           and emoji_like(text[i + 1])))


def emoji_like(ch: str) -> bool:
    """A character an emoji is built on: a symbol (So), or a punctuation mark or math symbol from the ranges
    emoji also use (‼, ⁉, ↔, ⤴...); never a letter, digit or ordinary ASCII punctuation."""
    c = unicodedata.category(ch)
    return c == "So" or (c in ("Po", "Sm") and 0x2000 <= ord(ch) < 0x3300)


def word_runs(text: str) -> list[str]:
    """Runs of letters, digits and marks of any script: a vowel sign or virama (Hindi, Tamil, Thai...)
    belongs to its word; an underscore, an emoji and its marks separate words. A mark only continues a word
    already started (a keycap's or a circle's enclosing mark, which ends an emoji, never starts or joins one)."""
    text = EMOJI_MARK.sub(" ", JOINER.sub("", text))
    runs, cur = [], []
    for ch in text:
        c = unicodedata.category(ch)
        if c[0] in "LN" or (c in ("Mn", "Mc") and cur):
            cur.append(ch)
        elif cur:
            runs.append("".join(cur)); cur = []
    if cur:
        runs.append("".join(cur))
    return runs


def fold(text: str) -> str:
    """Lower-case; accents dropped from Latin, Greek and Cyrillic letters only (other scripts' marks are
    part of their letters)."""
    out = []
    for ch in unicodedata.normalize("NFKD", text.casefold()):
        if unicodedata.combining(ch) and out and ord(out[-1]) < 0x0530:
            continue
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def words(text: str) -> list[str]:
    """Key words of quest 32's Markdown (letters of any script). Removed first: quest 32's markers,
    placeholders and formatting (a style's marks join what they split: "Re**fund**" is "Refund"), invisible
    characters, links and anything else that is an address (two descriptions that both link to the team's
    wiki say nothing about being the same work), Jira keys and plain numbers. Then: lower-case, accents
    folded, common words and words under three letters dropped, a plural "s" or "es" dropped and a final
    "e" after ch, sh, x or z (the same way on both sides, so "status" may show as "statu" and "size" as
    "siz"). The contents of a code block are the story's own text (quest 32 writes them unescaped): only
    invisible characters, links and other addresses, Jira keys and plain numbers are removed from them."""
    prose, code = split_code(text)
    prose, inline = split_inline_code(prose)
    code = ADDRESS.sub(" ", LINK.sub(" ", unhide(code)))
    text = prose
    # quest 32's bracketed markers come first, whole, before a link inside one (an image's web address) can
    # be taken apart: what Markdown can't show (an attachment, an unsupported element, an empty table)...
    text = re.sub(r"\\?\[(?:attachment|unsupported Jira element|empty table)(?:: [^\n]*?)?, kept in the original "
                  r"description\\?\]", " ", text)
    text = re.sub(r"\\?\[withheld: [^\]\n]*\\?\]", " ", text)   # ...a withheld name...
    text = re.sub(r"\\?\[status: ([^\]\n]*?)\\?\]", r" \1 ", text)   # ...a status lozenge: its text stays, not "status"
    text = unhide(text)   # an invisible character inside a word (a soft hyphen...) doesn't split it
    text = LINKED.sub(lambda m: " " if ADDRESS.fullmatch(re.sub(r"\\(.)", r"\1", m.group(1))) else m.group(1), text)
    text = DEST.sub("] ", text)       # any address left over, exactly
    # quest 32's own formatting, which it writes unescaped (the story's own "<" or "*" is written "\<", "\*"), is
    # removed before escapes are undone, so "\<customer name\>" in a story stays words. Escapes are read left
    # to right, so in "C:\\\\<sub>" the "\\\\" is the story's backslash and the tag is quest 32's. A style's tags and
    # marks join what they split ("Re<ins>fund</ins>", "Re**fund**"); a line break separates.
    def unstyle(m: re.Match) -> str:
        t = m.group(0)
        if t.startswith("\\"):
            return t   # an escape: the story's own character, undone below
        return " " if t.lower().startswith(("<br", "<!--")) else ""
    text = re.sub(r"\\.|</?(?:strong|em|del|ins|sub|sup)>|<br\s*/?>|<!-- list break -->|\*+|~~", unstyle, text,
                  flags=re.I | re.S)
    text = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)   # then Markdown's backslash escapes (\<site\> -> <site>)
    text = re.sub("\ue000([0-9]+)\ue001", lambda m: unhide(inline[int(m.group(1))]), text)   # inline code, back in place
    text = LINK.sub(" ", text)
    text = ADDRESS.sub(" ", text)     # then anything left that is an address, even shown as a link's text
    text = re.sub(r"\b[A-Z][A-Z0-9_]{1,9}-[0-9]+\b", " ", text + "\n" + code)
    text = fold(text)
    found = set()
    for w in word_runs(text):
        if len(w) < 3 or w in STOP or w.isdigit():
            continue
        if len(w) > 4 and w.endswith(("ches", "shes", "sses", "xes", "zes")):
            w = w[:-2]   # matches -> match, boxes -> box, sizes -> siz
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if len(w) > 3 and w.endswith(("che", "she", "xe", "ze")):
            w = w[:-1]   # so the singular meets its plural: size -> siz, cache -> cach
        found.add(w)
    return sorted(found)


def preserved(data: bytes) -> dict:
    text = data.decode("utf-8")
    # the preserved section is the last thing in the record: a "~~~~json" line inside the description
    # (Jira text) must not be taken for it, so look for the last one, closed at the very end
    m = re.search(r"\n~~~~json\n((?:(?!\n~~~~json\n).)*)\n~~~~\n*\Z", text, re.S)
    if not m:
        raise ValueError("no preserved section")
    return json.loads(m.group(1))


def obj(x) -> dict:
    """A JSON value as an object; anything else (a string, a list, null) as an empty one."""
    return x if isinstance(x, dict) else {}


def description(data: bytes) -> str:
    text = data.decode("utf-8")
    m = re.search(r"<!-- description ([0-9a-f]{16}):[^\n]*-->\n(.*?)\n<!-- description \1 ends -->", text, re.S)
    return m.group(2) if m else ""


def read_story_rows() -> tuple[list[dict], list[tuple[str, str]], int]:
    stories, skipped, found = cat.read_records()   # every file accounted for, as in quest 34
    rows = []
    clash = set()   # the same key or Jira ID in more than one file: checked over every record read, first
    for field in ("key", "id"):
        seen: dict = {}
        for r in stories:
            if r.get(field):
                seen.setdefault(r[field], []).append(r["file"])
        clash.update(f for files in seen.values() if len(files) > 1 for f in files)
    dfd = cat.open_dir(cat.RECORDS_PARTS)
    try:
        for r in stories:
            if not r["key"]:   # nothing to recommend merging into or linking to
                skipped.append((r["file"], "no usable Jira key, so it can't be named in a recommendation"))
                continue
            if r["file"] in clash:   # which copy is right can't be told from here: leave them all out
                skipped.append((r["file"], "the same key or Jira ID as another record file; which one is right "
                                "can't be told, so none of them is searched"))
                continue
            fd = os.open(r["file"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
            with os.fdopen(fd, "rb") as fh:
                data = fh.read(cat.MAX_BYTES + 1)
            if hashlib.sha256(data).hexdigest() != r["sha256"]:
                raise CannotRun(f"stories/{r['file']} changed while it was being read; run again")
            try:
                f = obj(obj(preserved(data)).get("fields"))
            except (ValueError, UnicodeDecodeError):
                skipped.append((r["file"], "no readable preserved section (labels, parent and links are read from it)"))
                continue
            raw = [l for l in (f.get("labels") if isinstance(f.get("labels"), list) else []) if isinstance(l, str)]
            if any(cat.hidden_char(l) or not l or any(ch.isspace() for ch in l) for l in raw):
                skipped.append((r["file"], "a label that is empty or holds a space or an invisible character "
                                "(Jira labels can't), so its labels can't be shown safely"))
                continue
            labels = sorted({unicodedata.normalize("NFC", l) for l in raw})
            parent = obj(f.get("parent")).get("key")
            links = set()
            for link in f.get("issuelinks") if isinstance(f.get("issuelinks"), list) else []:
                for side in ("inwardIssue", "outwardIssue"):
                    k = obj(obj(link).get(side)).get("key")
                    if isinstance(k, str) and cat.KEY.fullmatch(k):
                        links.add(k)
            category = obj(obj(f.get("status")).get("statusCategory")).get("key")
            rows.append({
                "key": r["key"], "title": r["summary"], "status": r["status"],
                "open": "no" if category == DONE else ("yes" if category else None),
                "labels": labels, "parent": parent if isinstance(parent, str) and cat.KEY.fullmatch(parent) else None,
                "links": sorted(links), "words": words(description(data)), "file": r["file"], "sha256": r["sha256"],
                "gaps": r["gaps"],
            })
    finally:
        os.close(dfd)
    return rows, skipped, found


# ---------------------------------------------------------------- the catalog the search reads

def fixture_text(rows, skipped, found) -> str:
    rows = sorted(rows, key=cat.sort_key)
    L = ["# Local Jira catalog for the duplicate search", "",
         "**Generated, never edited by hand.** Built by `participant/tools/find-jira-duplicates.py catalog` from the "
         "story records in `participant/context/jira/stories/`; **the records are the source of truth, not this "
         "catalog.** It holds what the duplicate search compares: each story's key, title, status (and whether it is "
         "still open), labels (separated by spaces), parent epic, linked stories and the key words of its description (links, "
         "Jira keys, numbers, common words and words under three letters dropped; a plural \"s\" or \"es\" and a final \"e\" "
         "after ch, sh, x or z trimmed, so \"previous\" shows as \"previou\" and \"size\" as \"siz\"). Titles are Jira's own text, shown escaped.", "",
         f"- Files in the records folder: {found}. In this catalog: {len(rows)}. Not included: {len(skipped)} "
         f"({len(rows)} + {len(skipped)} = {len(rows) + len(skipped)}).", "",
         "| Key | Title | Status | Open | Labels | Parent | Links | Description key words | Record |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        L.append("| " + " | ".join([
            cat.cell(r["key"]), cat.cell(r["title"]), cat.cell(r["status"]),
            r["open"] or "*(unknown)*", cat.cell(" ".join(r["labels"])) if r["labels"] else "*(none)*",
            cat.cell(r["parent"]) if r["parent"] else "-", cat.cell(", ".join(r["links"])) if r["links"] else "-",
            cat.cell(" ".join(r["words"])) if r["words"] else "-",
            f"stories/{cat.safe_name(r['file'])} ({r['sha256'][:12]})"]) + " |")
    L += ["", "## Not included", ""]
    L += [f"- {cat.safe_name(n)}: {cat.cell(why)}" for n, why in skipped] or ["None."]
    L.append("")
    return "\n".join(L)


def read_file(parts: tuple[str, ...]) -> bytes | None:
    try:
        dfd = cat.open_dir(parts[:-1])
    except OSError:
        return None
    try:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    except FileNotFoundError:
        return None
    except OSError:
        raise CannotRun(f"{'/'.join(parts[1:])} is a link or unreadable") from None
    finally:
        os.close(dfd)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise CannotRun(f"{'/'.join(parts[1:])} isn't an ordinary file")
    with os.fdopen(fd, "rb") as fh:
        data = fh.read(cat.MAX_BYTES + 1)
    if len(data) > cat.MAX_BYTES:
        raise TooLarge(f"{'/'.join(parts[1:])} is larger than {cat.MAX_BYTES:,} bytes; it isn't read cut short")
    return data


def write_file(parts: tuple[str, ...], text: str) -> None:
    dfd = cat.open_dir(parts[:-1])
    try:
        temp = f"{parts[-1]}.{os.getpid()}.{os.urandom(8).hex()}.tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(text.encode("utf-8"))
            os.replace(temp, parts[-1], src_dir_fd=dfd, dst_dir_fd=dfd)
        except BaseException:
            try:
                os.unlink(temp, dir_fd=dfd)
            except OSError:
                pass
            raise
    finally:
        os.close(dfd)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def parse_fixture(text: str) -> list[dict]:
    rows = []
    for line in text.split("\n"):
        if line.startswith("| ") and not line.startswith(("| Key ", "| ---")):
            raw = [x.strip() for x in re.split(r"(?<!\\)\|", line)[1:-1]]
            c = [cat.plain(x) for x in raw]
            if len(c) != 9:
                raise CannotRun("fixture.md has a damaged row: run catalog, never edit it by hand")
            rows.append({"key": c[0], "title": c[1], "status": c[2], "open": c[3],
                         "labels": [] if raw[4] == "*(none)*" else c[4].split(" "),   # raw: a label "*(none)*" is escaped
                         "parent": None if c[5] == "-" else c[5],
                         "links": [] if c[6] == "-" else [x.strip() for x in c[6].split(",")],
                         "words": [] if c[7] == "-" else c[7].split(), "record": c[8]})
    return rows


# ---------------------------------------------------------------- the proposal and the search

def read_proposal(parts: tuple[str, ...]) -> dict:
    data = read_file(parts)
    if data is None:
        raise CannotRun("the proposal file doesn't exist")
    if len(data) > cat.MAX_BYTES:
        raise CannotRun("the proposal file is too large")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise CannotRun("the proposal file isn't UTF-8 text") from None
    fields = {}
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if not line.strip():
            continue
        m = re.fullmatch(r"(title|description|labels|parent): (.*)", line)
        if not m:   # a typo ("Labels:", "parnet:") must not quietly drop a signal
            raise CannotRun(f"the proposal's line {number} isn't one of 'title: ', 'description: ', 'labels: ', "
                            "'parent: ' (lower case, a space after the colon)")
        if m.group(1) in fields:
            raise CannotRun(f"the proposal has more than one '{m.group(1)}:' line")
        fields[m.group(1)] = m.group(2).strip()
    if not fields.get("title") or not fields.get("description"):
        raise CannotRun("the proposal needs at least a 'title:' and a 'description:' line")
    for k, v in fields.items():
        # an emoji's own marks are allowed only where an emoji uses them (⚠️, 1️⃣, 👩‍💻, 🏴 Scotland), never in a
        # label: anywhere else they could hide text in the report, or make a label differ from a story's invisibly
        if cat.hidden_char(v if k == "labels" else emoji_marks_removed(v)):
            raise CannotRun(f"the proposal's {k} holds an invisible or control character")
    parent = fields.get("parent", "").upper()
    if parent and not cat.KEY.fullmatch(parent):
        raise CannotRun("the proposal's parent isn't a Jira key (like KAN-11)")
    nfc = lambda v: " ".join(unicodedata.normalize("NFC", v).split())   # as the catalog stores titles
    # and what is kept and shown never holds an invisible character: emoji marks are stripped (⚠️ shows as ⚠)
    shown = lambda v: nfc(ALL_EMOJI_MARKS.sub("", v))
    return {"name": parts[-1], "title": shown(fields["title"]),
            "description": shown(fields["description"]),
            "labels": sorted({unicodedata.normalize("NFC", l).casefold() for l in proposal_labels(fields.get("labels", ""))}),
            "parent": parent if cat.KEY.fullmatch(parent) else None, "words": plain_words(shown(fields["description"]))}


def not_included(fixture: str) -> int:
    """How many record files the given catalog lists under "Not included"."""
    part = fixture.split("\n## Not included\n", 1)
    return sum(1 for line in part[1].split("\n") if line.startswith("- ")) if len(part) == 2 else 0


def proposal_labels(value: str) -> list[str]:
    """A proposal's labels, separated as Jira separates them: by spaces (a Jira label can't hold one), or by a
    comma and a space, so "ordering, favourites" is two labels and "ordering,favourites" is one."""
    return [l for l in re.split(r",\s+|\s+", value.strip()) if l]


def plain_words(text: str) -> list[str]:
    """Key words of plain text (a proposal, a title): written as quest 32 writes a story's text first, so its
    own "<strong>" or "**" is escaped text, not formatting, exactly as in a saved story."""
    md, _ = q32.translate({"type": "doc", "version": 1,
                           "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}] if text else []})
    return words(md)


def compare(p: dict, r: dict) -> dict:
    shared = sorted(set(p["words"]) & set(r["words"]))
    shorter = min(len(p["words"]), len(r["words"])) or 1
    desc = "strong" if len(shared) >= 3 and len(shared) / shorter >= 0.4 else ("partial" if len(shared) >= 2 else None)
    labels = sorted(set(p["labels"]) & {unicodedata.normalize("NFC", l).casefold() for l in r["labels"]})
    family = []
    if p["parent"] and r["parent"] == p["parent"]:
        family.append(f"same parent epic ({p['parent']})")
    if p["parent"] and p["parent"] in r["links"]:
        family.append(f"linked to {p['parent']}")
    signals = {
        "description": f"{desc}: {len(shared)} key words shared ({', '.join(shared)})" if desc else None,
        "labels": f"labels in common: {', '.join(labels)}" if labels else None,
        "parent or link": "; ".join(family) if family else None,
        "open": "still open" if r["open"] == "yes" else None,
    }
    matched = [k for k, v in signals.items() if v]
    tw_p, tw_r = set(plain_words(p["title"])), set(plain_words(r["title"]))
    same = lambda t: unicodedata.normalize("NFC", ALL_EMOJI_MARKS.sub("", t)).casefold()   # as the proposal is kept
    title = ("same title" if same(p["title"]) == same(r["title"])
             else f"title words shared: {', '.join(sorted(tw_p & tw_r))}" if tw_p & tw_r else None)
    epic = bool(p["parent"]) and r["key"] == p["parent"]
    if epic or len(matched) < 3:
        confidence = None
    elif desc == "strong" and signals["parent or link"] and r["open"] == "yes":
        confidence = "High"
    elif desc:
        confidence = "Medium"
    else:
        confidence = "Low"
    return {"row": r, "signals": signals, "matched": matched, "title": title, "confidence": confidence, "desc": desc,
            "epic": epic}


def recommendation(m: dict) -> str:
    key = m["row"]["key"]
    if m["confidence"] == "High":
        return f"merge into {key}, or link to it if both pieces of work are really needed (a person decides)"
    if m["row"]["open"] == "no":
        return f"link to {key} and check whether the done work already covers this (a person decides)"
    return f"link to {key} as related work, then proceed if it is separate (a person decides)"


def search(pparts: tuple[str, ...], rparts: tuple[str, ...] | None) -> int:
    before = read_file(FIXTURE_PARTS)
    if before is None:
        raise CannotRun("no catalog yet: run catalog first")
    rows, skipped, found = read_story_rows()
    current = fixture_text(rows, skipped, found).encode("utf-8")
    stale = before != current
    say(f"Catalog: participant/context/jira/duplicates/fixture.md, SHA-256 {sha(before)} before the search.")
    if stale:
        say("WARNING: the catalog no longer matches the records; run catalog first. This search reads the out-of-date catalog.")
    else:
        say("The catalog matches the records (checked just now).")
    p = read_proposal(pparts)
    try:
        text = before.decode("utf-8")
    except UnicodeDecodeError:
        raise CannotRun("fixture.md isn't UTF-8 text: run catalog, never edit it by hand") from None
    left_out = not_included(text)   # from the catalog searched, which may be out of date
    if left_out:
        say(f"NOTE: {left_out} record file(s) aren't in the catalog (listed under 'Not included' in fixture.md), "
            "so they weren't searched.")
    say(f"Proposal {p['name']}: \"{p['title']}\"; labels {', '.join(p['labels']) or '(none)'}; parent {p['parent'] or '-'}; "
        f"description key words: {' '.join(p['words'])}")
    results = [compare(p, r) for r in parse_fixture(text)]
    matches = sorted([m for m in results if m["confidence"]], key=lambda m: ({"High": 0, "Medium": 1, "Low": 2}[m["confidence"]],
                                                                             key_order(m["row"]["key"])))
    lines = [f"# Duplicate search: {cat.cell(p['title'])}", "",
             "Generated by `participant/tools/find-jira-duplicates.py search`; the search only recommends, a person decides.",
             f"Proposal: `duplicates/proposals/{p['name']}`. Catalog searched: `duplicates/fixture.md` "
             f"(SHA-256 `{sha(before)[:16]}`), {len(results)} stories.", ""]
    if stale:
        lines += ["**WARNING: the catalog was out of date with the records when this search ran, so these results "
                  "may be wrong. Run `find-jira-duplicates.py catalog` and search again before relying on them.**", ""]
    if left_out:
        lines += [f"**NOTE: {left_out} record file(s) aren't in the catalog (see 'Not included' in fixture.md), so they "
                  "weren't searched.**", ""]
    lines += ["Confidence scale (a story is reported only when at least three of the four signals match: description, "
              "labels, parent or link, open; the title never counts): **High** = description strong (3 or more key "
              "words shared, at least 40% of the shorter list) and the same parent epic or a link to that epic, and the story still "
              "open; **Medium** = any other match that includes the description; **Low** = three signals without the "
              "description.", "",
              "The proposal as read:", "",
             f"- **Title:** {cat.cell(p['title'])}", f"- **Description:** {cat.cell(p['description'])}",
             f"- **Labels:** {cat.cell(', '.join(p['labels'])) if p['labels'] else '-'}",
             f"- **Parent:** {cat.cell(p['parent']) if p['parent'] else '-'}",
             f"- **Description key words:** {cat.cell(' '.join(p['words'])) if p['words'] else '-'}", ""]
    if not matches:
        say("Likely duplicates: none. Recommendation: proceed (create the new item; a person decides).")
        lines += ["## Likely duplicates", "", "None: no story matched at least three signals.", "",
                  "**Recommendation: proceed** (create the new item; a person decides)."]
    else:
        say(f"Likely duplicates: {len(matches)}.")
        lines += ["## Likely duplicates", ""]
        for m in matches:
            r = m["row"]
            say(f"  {r['key']} \"{r['title']}\" ({r['status']}): confidence {m['confidence']}; signals matched "
                f"{len(m['matched'])} of 4: {'; '.join(m['signals'][k] for k in m['matched'])}"
                f"{'; title: ' + m['title'] if m['title'] else ''}. Recommendation: {recommendation(m)}.")
            lines += [f"### {cat.cell(r['key'])}: {cat.cell(r['title'])} ({cat.cell(r['status'])})", "",
                      f"- **Confidence:** {m['confidence']}",
                      f"- **Signals matched ({len(m['matched'])} of 4):**"]
            lines += [f"  - {k}: {cat.cell(m['signals'][k])}" for k in m["matched"]]
            lines += [f"- **Not matched:** {', '.join(k for k in m['signals'] if not m['signals'][k]) or 'none'}",
                      f"- **Title (weak, never counted):** {cat.cell(m['title']) if m['title'] else 'nothing in common'}",
                      f"- **Recommendation:** {recommendation(m)}", f"- **Record:** {cat.cell(r['record'])}", ""]
    near = [m for m in results if not m["confidence"] and (m["title"] or m["epic"] or len(m["matched"]) >= 2)]
    if near:
        say("Looked at but not reported (fewer than three signals, or the proposal's own parent epic):")
        lines += ["## Looked at but not reported (fewer than three signals, or the proposal's own parent epic)", ""]
        for m in sorted(near, key=lambda m: key_order(m["row"]["key"])):
            r = m["row"]
            note = ("the proposal's own parent epic, never a duplicate candidate" if m["epic"] else
                    f"{len(m['matched'])} signal(s): {', '.join(m['matched']) or 'none'}") + (f"; title: {m['title']}" if m["title"] else "")
            say(f"  {r['key']} \"{r['title']}\": {note}")
            lines.append(f"- {cat.cell(r['key'])} ({cat.cell(r['title'])}): {cat.cell(note)}")
    if rparts:
        not_catalog(rparts)
        write_file(rparts, "\n".join(lines) + "\n")
        say(f"Report written: {'/'.join(rparts)}")
    after = read_file(FIXTURE_PARTS)   # taken after the report is written, so it covers that write too
    say(f"Catalog SHA-256 after the search: {sha(after) if after is not None else '(no catalog)'}; "
        f"unchanged: {'yes' if after == before else 'NO'}.")
    say(f"RESULT: {len(matches)} likely duplicate(s)" + "".join(f" {m['row']['key']}={m['confidence']}" for m in matches)
        + (" (catalog out of date)" if stale else "") + (" (catalog CHANGED)" if after != before else ""))
    if after != before:
        return 2
    return 1 if stale else 0


def not_catalog(rparts: tuple[str, ...]) -> None:
    """The report must never be the catalog, under any spelling (this file system may ignore case)."""
    if rparts[-1].casefold() == FIXTURE_PARTS[-1]:
        raise CannotRun("--report can't be the catalog (fixture.md)")
    dfd = cat.open_dir(FIXTURE_PARTS[:-1])
    try:
        try:
            target = os.stat(rparts[-1], dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if not stat.S_ISREG(target.st_mode) or target.st_nlink != 1:
            raise CannotRun("--report names something that isn't an ordinary file with one name")
        try:
            fixture = os.stat(FIXTURE_PARTS[-1], dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if (target.st_dev, target.st_ino) == (fixture.st_dev, fixture.st_ino):
            raise CannotRun("--report can't be the catalog (fixture.md)")
    finally:
        os.close(dfd)


def build_fixture() -> int:
    rows, skipped, found = read_story_rows()
    text = fixture_text(rows, skipped, found)
    if len(text.encode("utf-8")) > cat.MAX_BYTES:   # the search couldn't read it back whole
        raise CannotRun(f"the catalog would be larger than {cat.MAX_BYTES:,} bytes; split the records folder")
    try:
        before = read_file(FIXTURE_PARTS)
    except TooLarge:   # an oversized catalog on disk is simply replaced
        before = b""
    if before == text.encode("utf-8"):
        say(f"participant/context/jira/duplicates/fixture.md: UNCHANGED (SHA-256 {sha(before)}).")
    else:
        try:
            os.close(cat.open_dir(FIXTURE_PARTS[:-1]))
        except FileNotFoundError:
            dfd = cat.open_dir(FIXTURE_PARTS[:-2])
            try:
                os.mkdir(FIXTURE_PARTS[-2], 0o755, dir_fd=dfd)
            finally:
                os.close(dfd)
        write_file(FIXTURE_PARTS, text)
        say(f"participant/context/jira/duplicates/fixture.md: {'WRITTEN' if before is None else 'REWRITTEN'}, "
            f"SHA-256 {sha(text.encode('utf-8'))}.")
    say(f"Records folder: {found} file(s) = {len(rows)} in the catalog + {len(skipped)} not included.")
    for r in sorted(rows, key=cat.sort_key):
        say(f"  {r['key']}  {r['title']}  | {r['status']} | open {r['open']} | labels {' '.join(r['labels']) or '(none)'} | "
            f"parent {r['parent'] or '-'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("catalog", "search"))
    parser.add_argument("proposal", nargs="?")
    parser.add_argument("--report")
    parser.add_argument("--log")
    parser.add_argument("--append", action="store_true")
    try:
        args = parser.parse_args()
    except SystemExit as stop:
        return 0 if stop.code in (0, None) else 2
    code, log = 2, None
    try:
        cat.EVIDENCE_PARTS = EVIDENCE_PARTS
        if args.append and not args.log:
            raise CannotRun("--append needs --log")
        try:
            log = cat.log_parts(args.log)
        except cat.CannotRun as error:   # quest 34's message names its own folder
            raise CannotRun(str(error).replace("jira-build-index", EVIDENCE_PARTS[-1])) from None
        pparts = rparts = None
        if args.command == "search":   # checked before anything is shown, so a name can't add lines or Markdown
            if not args.proposal:
                raise CannotRun("search needs a proposal file")
            pparts = place(args.proposal, PROPOSALS_PARTS, "the proposal")
            if args.report:
                rparts = place(args.report, FIXTURE_PARTS[:-1], "--report")
        now = dt.datetime.now().astimezone()
        off = now.strftime("%z")
        say(f"find-jira-duplicates {VERSION} {args.command}{' ' + '/'.join(pparts) if pparts else ''}, run "
            f"{now.strftime('%m-%d-%Y')} {now.strftime('%I:%M %p').lstrip('0')} (UTC{off[:3]}:{off[3:]})")
        if args.command == "catalog":
            if args.proposal or args.report:
                raise CannotRun("catalog takes no proposal or --report")
            code = build_fixture()
        else:
            code = search(pparts, rparts)
        say("Only local files were read; no request was made to Jira or anywhere else.")
    except (CannotRun, cat.CannotRun) as error:
        say(f"COULDN'T RUN: {error}")
        code = 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written")
        code = 2
    if log is not None:
        try:
            cat.out[:] = out
            cat.save_log(log, args.append)
        except OSError:
            print("COULDN'T SAVE the log")
            code = 2
    return code


if __name__ == "__main__":
    sys.exit(main())
