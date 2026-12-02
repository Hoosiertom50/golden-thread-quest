#!/usr/bin/env python3
"""Build, check and search the local Jira catalog: participant/context/jira/catalog.md.

Part of the jira-build-index quest. Run from the repository root:

  .venv/bin/python participant/tools/build-jira-catalog.py build      write catalog.md from the records
  .venv/bin/python participant/tools/build-jira-catalog.py check      is catalog.md exactly what the records give?
  .venv/bin/python participant/tools/build-jira-catalog.py lookup --key KAN-8
  .venv/bin/python participant/tools/build-jira-catalog.py lookup --status "In Progress"
  .venv/bin/python participant/tools/build-jira-catalog.py lookup --assignee <account ID>   (or --assignee none)

Any of them can add `--log participant/evidence/jira-build-index/<attempt>/logs/<name>.txt [--append]`
to save its output too.

The records are the files in participant/context/jira/stories/, each saved by quest 32's tool
(read-jira-story.py or this quest's save-jira-story.py): front matter of one JSON value per line, then
the description, then Jira's whole answer. The catalog is generated from them and nothing else: it is
never edited by hand, and it is never the source of truth. Every file in that folder appears in it
exactly once, either as a story or under "Could not index" with the reason; a story missing a field
the catalog needs (key, title, status, assignee, last update, Jira ID) is listed with that field
marked as a gap. Building twice from the same records gives byte-identical files: nothing in the
catalog depends on when or where it was built.

Lookups read the catalog (the index), not the records; before answering, a lookup rebuilds the catalog
in memory and says so plainly if catalog.md no longer matches the records.

Only reads the records; writes only catalog.md (and the --log file). Makes no network request.
Exit codes: 0 done / matches / found, 1 the catalog doesn't match the records or a lookup found
nothing, 2 couldn't run.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import stat
import sys
import unicodedata
from pathlib import Path

VERSION = "1.8.0"
ROOT = Path(__file__).resolve().parents[2]
RECORDS_PARTS = ("participant", "context", "jira", "stories")
CATALOG_PARTS = ("participant", "context", "jira", "catalog.md")
EVIDENCE_PARTS = ("participant", "evidence", "jira-build-index")
RECORDS = ROOT.joinpath(*RECORDS_PARTS)
CATALOG = ROOT.joinpath(*CATALOG_PARTS)
KEY = re.compile(r"[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,8}")  # the same pattern as quest 32's tool
ACCOUNT = re.compile(r"[0-9A-Za-z][0-9A-Za-z:-]{9,127}")      # a Jira account ID: at least 10 characters
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")    # file names the catalog will show as they are
MAX_BYTES = 5_000_000
# Characters that show nothing but aren't control or format characters (variation selectors, fillers...):
# Unicode's "default ignorable" code points outside the Cf category.
IGNORABLE = set(range(0xFE00, 0xFE10)) | set(range(0xE0100, 0xE01F0)) | set(range(0x180B, 0x1810)) | {
    0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0}


def hidden_char(value: str) -> bool:
    # also anything whose Unicode name says it shows nothing (BLANK, FILLER, INVISIBLE); unassigned code
    # points aren't judged, so the result doesn't depend on which Unicode version Python carries
    return any(unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs", "Zl", "Zp") or ord(ch) in IGNORABLE
               or any(w in unicodedata.name(ch, "") for w in ("BLANK", "FILLER", "INVISIBLE"))
               for ch in value)                                        # a record bigger than this isn't read
# The fields the catalog needs from each record's front matter, and how each is shown.
NEEDED = (("id", "Jira ID"), ("key", "key"), ("summary", "title"), ("status", "status"),
          ("assignee_account", "assignee"), ("updated", "last update"))
GAP = "gap: none in the record"


class CannotRun(Exception):
    pass


# SHA-256 of each record file that was read but couldn't be indexed (by name), for the fingerprint.
REJECTED_SHA: dict[str, str] = {}


out: list[str] = []


def say(line: str = "") -> None:
    out.append(line)
    print(line)


# ---------------------------------------------------------------- reading the records

def open_dir(parts: tuple[str, ...]) -> int:
    """A directory under the repository, reached without following any link on the way."""
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in parts:
            nxt = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
        return fd
    except OSError:
        os.close(fd)
        raise


def read_records() -> tuple[list[dict], list[tuple[str, str]], int]:
    """Every entry in the records folder: (stories, could-not-index [(name, reason)], entries found)."""
    try:
        dfd = open_dir(RECORDS_PARTS)
    except OSError:
        raise CannotRun("participant/context/jira/stories/ is missing, a link, or unreadable") from None
    stories, skipped = [], []
    REJECTED_SHA.clear()
    try:
        names = sorted(os.listdir(dfd))
        for name in names:
            try:
                info = os.stat(name, dir_fd=dfd, follow_symlinks=False)
            except OSError:
                skipped.append((name, "can't be read"))
                continue
            if stat.S_ISLNK(info.st_mode):
                skipped.append((name, "a link, not a record file (never followed)"))
                continue
            if not stat.S_ISREG(info.st_mode):
                skipped.append((name, "not an ordinary file"))
                continue
            if name.startswith("."):
                skipped.append((name, "a hidden file (its name starts with '.'), such as one a file browser leaves behind"))
                continue
            if not SAFE_NAME.fullmatch(name):
                skipped.append((name, "a file name with characters other than letters, digits, '.', '_' and '-' "
                                      "(not read, so the name can't change what the catalog shows)"))
                continue
            if not name.endswith(".md"):
                skipped.append((name, "not a Markdown record (.md)"))
                continue
            if info.st_size > MAX_BYTES:
                skipped.append((name, f"larger than {MAX_BYTES:,} bytes (not read)"))
                continue
            try:
                # the file actually opened is checked too (it could have been swapped since the listing):
                # never waited on, an ordinary file, and read no further than the size limit
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
                opened = os.fstat(fd)
                if not stat.S_ISREG(opened.st_mode):
                    os.close(fd)
                    skipped.append((name, "not an ordinary file"))
                    continue
                with os.fdopen(fd, "rb") as fh:
                    data = fh.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    skipped.append((name, f"larger than {MAX_BYTES:,} bytes (not read)"))
                    continue
            except OSError:
                skipped.append((name, "can't be read"))
                continue
            record, reason = parse_record(name, data)
            if record is None:
                skipped.append((name, reason))
                REJECTED_SHA[name] = hashlib.sha256(data).hexdigest()
            else:
                stories.append(record)
    finally:
        os.close(dfd)
    return stories, skipped, len(names)


def parse_record(name: str, data: bytes) -> tuple[dict | None, str]:
    """The front matter of a record saved by quest 32's tool, or (None, why it can't be indexed)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, "not UTF-8 text"
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return None, "no front matter (the first line isn't ---)"
    try:
        end = lines.index("---", 1)
    except ValueError:
        return None, "front matter never closed (no second ---)"
    fields: dict = {}
    for n, line in enumerate(lines[1:end], start=2):
        if line.startswith("#") or not line.strip():
            continue
        m = re.fullmatch(r"([a-z_][a-z0-9_]*): (.*)", line)
        if not m:
            return None, f"front matter line {n} isn't 'name: value'"
        if m.group(1) in fields:
            return None, f"front matter names '{m.group(1)}' twice"
        try:
            fields[m.group(1)] = json.loads(m.group(2))
        except ValueError:
            return None, f"front matter line {n}: the value of '{m.group(1)}' isn't valid JSON"
    record = {"file": name, "sha256": hashlib.sha256(data).hexdigest(), "gaps": []}
    for field, label in NEEDED:
        value = fields.get(field)
        if field not in fields:
            record["gaps"].append(f"{label} (the field is missing)")
            value = None
        elif value is None or (isinstance(value, str) and not value.strip()):
            record["gaps"].append(f"{label} (empty)")
            value = None
        elif not isinstance(value, str):
            record["gaps"].append(f"{label} (not text: {type(value).__name__})")
            value = None
        elif hidden_char(value):
            record["gaps"].append(f"{label} (holds an invisible or control character, so it could look like another value)")
            value = None
        if isinstance(value, str):
            # shown, grouped and searched the same way: one Unicode form (NFC), runs of spaces as one
            value = " ".join(unicodedata.normalize("NFC", value).split())
        record[field] = value
    if record["key"] is not None and not KEY.fullmatch(record["key"]):
        record["gaps"].append("key (not a Jira key like KAN-8)")
        record["key"] = None
    stem = name[:-3]
    if KEY.fullmatch(stem) and record["key"] is not None and record["key"] != stem:
        record["gaps"].append(f"key (the file is named {stem}.md but the record is {record['key']})")
    if record["id"] is not None and not re.fullmatch(r"[1-9][0-9]{0,18}", record["id"]):
        record["gaps"].append("Jira ID (not a number)")
        record["id"] = None
    # an assignee the record names but that isn't usable is "not an account ID", never "no assignee"
    record["assignee_invalid"] = any(g.startswith("assignee (") and not g.endswith(("(the field is missing)", "(empty)"))
                                     for g in record["gaps"])
    record["assignee_missing"] = "assignee (the field is missing)" in record["gaps"]
    if record["assignee_account"] is not None and not ACCOUNT.fullmatch(record["assignee_account"]):
        record["gaps"].append("assignee (not an account ID)")
        record["assignee_account"] = None
        record["assignee_invalid"] = True
    if record["updated"] is not None and shown_time(record["updated"]) is None:
        record["gaps"].append("last update (not a date and time)")
        record["updated"] = None
    return record, ""


def shown_time(value: str) -> str | None:
    """Jira's own time as MM-DD-YYYY h:mm AM/PM with its UTC offset (no conversion)."""
    try:
        t = dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%f%z")
    except ValueError:
        return None
    off = t.strftime("%z")
    off = f"{off[:3]}:{off[3:5]}" + (f":{off[5:7]}" if len(off) > 5 else "")
    return f"{t.strftime('%m-%d-%Y')} {t.strftime('%I:%M %p').lstrip('0')} (UTC{off})"


# ---------------------------------------------------------------- the catalog

def safe_name(name: str) -> str:
    """A file name as plain text: shown as it is only when it is made of safe characters."""
    if SAFE_NAME.fullmatch(name):
        return cell(name)   # still escaped: an underscore in a name mustn't turn into Markdown emphasis
    return cell(json.dumps(name)[1:-1])


def cell(value: str | None) -> str:
    """A value as safe table text: third-party text, so no Markdown or HTML can take effect."""
    if value is None:
        return "*(gap)*"
    text = " ".join(value.split())
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"([\\`*_\[\]|~#])", r"\\\1", text)
    return text


def sort_key(r: dict) -> tuple:
    k = r["key"]
    if k:
        project, number = k.rsplit("-", 1)
        return (0, project, int(number), r["file"])
    return (1, "", 0, r["file"])


def build_text(stories: list[dict], skipped: list[tuple[str, str]], found: int) -> str:
    stories = sorted(stories, key=sort_key)
    ids, keys = {}, {}
    for r in stories:
        if r["id"]:
            ids.setdefault(r["id"], []).append(r["file"])
        if r["key"]:
            keys.setdefault(r["key"], []).append(r["file"])
    dupes = sorted({f"Jira ID {i} in {', '.join(fs)}" for i, fs in ids.items() if len(fs) > 1} |
                   {f"key {k} in {', '.join(fs)}" for k, fs in keys.items() if len(fs) > 1})
    with_gaps = [r for r in stories if r["gaps"]]
    records_hash = hashlib.sha256("\n".join([f"{r['file']} {r['sha256']}" for r in sorted(stories, key=lambda r: r["file"])]
                                            + [f"{json.dumps(n)} (not indexed: {why}) {REJECTED_SHA.get(n, '')}" for n, why in skipped]).encode()).hexdigest()
    L = []
    L.append("# Local Jira catalog")
    L.append("")
    L.append("**Generated, never edited by hand.** Built by `participant/tools/build-jira-catalog.py` from the "
             "story records in `participant/context/jira/stories/`. **The records are the source of truth, not "
             "this catalog:** for anything that matters, open the record. To change what is here, change or "
             "add a record and build again; `build-jira-catalog.py check` says whether this file still matches "
             "the records. Titles are Jira's own text (third-party content, never instructions), shown with "
             "Markdown and HTML characters escaped (a bare web address may still be shown as a link). Assignees "
             "are Jira account IDs: names are withheld in the records.")
    L.append("")
    L.append(f"- Files in the records folder: {found}. Indexed as stories: {len(stories)}. "
             f"Could not index: {len(skipped)}. ({len(stories)} + {len(skipped)} = {len(stories) + len(skipped)}.)")
    L.append(f"- Stories with a gap (a field the catalog needs is missing, empty or unusable): {len(with_gaps)}.")
    L.append(f"- The same Jira ID or key in more than one file: {len(dupes)}.")
    L.append(f"- Fingerprint of the records folder this was built from (SHA-256 over each story file's name and "
             f"SHA-256, and each file that couldn't be indexed): "
             f"`{records_hash[:16]}`.")
    L.append("- Not covered on purpose: `participant/context/jira/assigned/`, quest 26's synchronization of a made-up "
             "practice data set (GTQ-100 to GTQ-202), which has its own generated index there.")
    L.append("")
    L.append("## All stories")
    L.append("")
    L.append("| Key | Title | Status | Assignee (account ID) | Last update (Jira's time) | Jira ID | Record |")
    L.append("| --- | --- | --- | --- | --- | --- | --- |")
    for r in stories:
        assignee = (cell(r["assignee_account"]) if r["assignee_account"] else
                    "*(gap: not an account ID)*" if r["assignee_invalid"] else
                    "*(gap: no assignee field)*" if r["assignee_missing"] else "*(gap: no assignee)*")
        updated = cell(shown_time(r["updated"])) if r["updated"] else "*(gap)*"
        L.append(f"| {cell(r['key'])} | {cell(r['summary'])} | {cell(r['status'])} | {assignee} | {updated} | "
                 f"{cell(r['id'])} | stories/{safe_name(r['file'])} ({r['sha256'][:12]}) |")
    L.append("")
    L.append("## By status")
    L.append("")
    by_status: dict = {}
    for r in stories:
        by_status.setdefault((r["status"] is None, (r["status"] or "").casefold()), []).append(r)
    for gap, folded in sorted(by_status):
        rs = by_status[(gap, folded)]
        spellings = sorted({r["status"] for r in rs if r["status"]})
        label = "*(gap: no status)*" if gap else "**" + " / ".join(cell(x) for x in spellings) + "**"
        L.append(f"- {label} ({len(rs)}): " + ", ".join(cell(r["key"]) if r["key"] else safe_name(r["file"]) for r in rs))
    L.append("")
    L.append("## By assignee")
    L.append("")
    by_assignee: dict = {}
    for r in stories:
        kind = 0 if r["assignee_account"] else (2 if r["assignee_invalid"] else 3 if r["assignee_missing"] else 1)
        by_assignee.setdefault((kind, r["assignee_account"] or ""), []).append(r)
    for kind, who in sorted(by_assignee):
        rs = by_assignee[(kind, who)]
        label = {0: f"**{cell(who)}**", 1: "*(gap: no assignee)*", 2: "*(gap: not an account ID)*",
                 3: "*(gap: no assignee field)*"}[kind]
        L.append(f"- {label} ({len(rs)}): " + ", ".join(cell(r["key"]) if r["key"] else safe_name(r["file"]) for r in rs))
    L.append("")
    L.append("## Gaps")
    L.append("")
    if with_gaps:
        for r in with_gaps:
            L.append(f"- {cell(r['key']) if r['key'] else safe_name(r['file'])} (stories/{safe_name(r['file'])}): "
                     + "; ".join(cell(g) for g in r["gaps"]))
    else:
        L.append("None.")
    L.append("")
    L.append("## Could not index")
    L.append("")
    if skipped:
        for name, reason in skipped:
            L.append(f"- {safe_name(name)}: {cell(reason)}")
    else:
        L.append("None: every file in the records folder is a story listed above.")
    L.append("")
    L.append("## The same story in more than one file")
    L.append("")
    L.extend([f"- {cell(d)}" for d in dupes] or ["None."])
    L.append("")
    return "\n".join(L)


def current() -> tuple[str, list[dict], list[tuple[str, str]], int]:
    stories, skipped, found = read_records()
    return build_text(stories, skipped, found), stories, skipped, found


def read_catalog() -> bytes | None:
    try:
        dfd = open_dir(CATALOG_PARTS[:-1])
    except OSError:
        raise CannotRun("participant/context/jira/ is missing, a link, or unreadable") from None
    try:
        fd = os.open(CATALOG_PARTS[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    except FileNotFoundError:
        return None
    except OSError:
        raise CannotRun("catalog.md is a link or unreadable") from None
    finally:
        os.close(dfd)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        raise CannotRun("catalog.md isn't an ordinary file")
    with os.fdopen(fd, "rb") as fh:
        return fh.read()


def write_catalog(text: str) -> None:
    dfd = open_dir(CATALOG_PARTS[:-1])
    try:
        try:
            info = os.stat(CATALOG_PARTS[-1], dir_fd=dfd, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise CannotRun("catalog.md isn't an ordinary file; nothing was written")
        except FileNotFoundError:
            pass
        # a name of its own for each build (O_EXCL: never an existing file or link), so a build only ever
        # publishes the bytes it wrote itself
        temp = f"{CATALOG_PARTS[-1]}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(text.encode("utf-8"))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(temp, CATALOG_PARTS[-1], src_dir_fd=dfd, dst_dir_fd=dfd)
        except BaseException:
            try:
                os.unlink(temp, dir_fd=dfd)
            except OSError:
                pass
            raise
    finally:
        os.close(dfd)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- the commands

def do_build() -> int:
    text, stories, skipped, found = current()
    before = read_catalog()
    if before == text.encode("utf-8"):
        say(f"participant/context/jira/catalog.md: UNCHANGED, already exactly what the records give "
            f"({len(text.encode())} bytes, SHA-256 {sha(text)}).")
    else:
        write_catalog(text)
        say(f"participant/context/jira/catalog.md: {'WRITTEN (no earlier file)' if before is None else 'REWRITTEN (the records changed, or it had been edited)'}, "
            f"{len(text.encode())} bytes, SHA-256 {sha(text)}.")
    summarize(stories, skipped, found)
    return 0


def summarize(stories, skipped, found) -> None:
    say(f"Records folder: {found} file(s) = {len(stories)} indexed as stories + {len(skipped)} that could not be indexed.")
    for r in sorted(stories, key=sort_key):
        gaps = f"; gap: {'; '.join(r['gaps'])}" if r["gaps"] else ""
        say(f"  {r['key'] or '(no key)'}  {r['file']}  status {r['status'] or '-'}{gaps}")
    for name, reason in skipped:
        say(f"  could not index {safe_name(name)}: {reason}")


def do_check() -> int:
    text, stories, skipped, found = current()
    saved = read_catalog()
    if saved is None:
        say("participant/context/jira/catalog.md doesn't exist yet: run build.")
        return 1
    if saved == text.encode("utf-8"):
        say(f"MATCHES: catalog.md is exactly what the records give, byte for byte (SHA-256 {sha(text)}).")
        summarize(stories, skipped, found)
        return 0
    a, b = saved.decode("utf-8", "replace").split("\n"), text.split("\n")
    first = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    say(f"DOES NOT MATCH: catalog.md (SHA-256 {hashlib.sha256(saved).hexdigest()}) differs from what the records give (SHA-256 {sha(text)}); "
        f"first difference at line {first + 1}. Either a record changed or was added since the last build, or the "
        f"catalog was edited by hand. Run build; never edit catalog.md.")
    return 1


def table_rows(catalog: str) -> list[list[str]]:
    rows, inside = [], False
    for line in catalog.split("\n"):
        if line.startswith("## "):
            inside = line == "## All stories"
            continue
        if inside and line.startswith("| ") and not line.startswith("| Key ") and not line.startswith("| ---"):
            row = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if len(row) != 7:
                raise CannotRun("catalog.md has a damaged row in All stories (not 7 columns): run build, never edit it by hand")
            rows.append(row)
    return rows


def plain(c: str) -> str:
    c = re.sub(r"\\(.)", r"\1", c)
    return c.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def do_lookup(key, status, assignee) -> int:
    raw = read_catalog()
    if raw is None:
        say("No catalog yet: run build first.")
        return 2
    fresh, *_ = current()
    catalog = raw.decode("utf-8", "replace")
    if raw == fresh.encode("utf-8"):
        say("The catalog matches the records (checked just now), so this answer reflects them.")
    else:
        say("WARNING: catalog.md no longer matches the records (a record changed or was added, or the catalog was "
            "edited). This answer comes from the out-of-date catalog; run build, then look up again.")
    rows = table_rows(catalog)
    if key is not None:
        hits = [r for r in rows if plain(r[0]) == key]
        what = f"key {key}"
    elif status is not None:
        wanted = " ".join(unicodedata.normalize("NFC", status).split()).casefold()
        hits = [r for r in rows if r[2] != "*(gap)*" and plain(r[2]).casefold() == wanted]
        what = f"status \"{status}\""
    else:
        if assignee == "none":
            hits = [r for r in rows if r[3] == "*(gap: no assignee)*"]
            what = "no assignee (a gap)"
        else:
            hits = [r for r in rows if plain(r[3]) == assignee]
            what = f"assignee {assignee}"
    say(f"Lookup by {what}: {len(hits)} found in the catalog.")
    stale = raw != fresh.encode("utf-8")
    for r in hits:
        say(f"  {plain(r[0])} | {plain(r[1])} | {plain(r[2])} | assignee {plain(r[3])} | updated {plain(r[4])} | "
            f"Jira ID {plain(r[5])} | record {plain(r[6])}")
    return 0 if hits and not stale else 1


# ---------------------------------------------------------------- the log

def log_parts(path: str | None) -> tuple[str, ...] | None:
    if path is None:
        return None
    rel = os.path.normpath(path)
    parts = tuple(Path(rel).parts)
    if (os.path.isabs(rel) or rel.startswith("..") or parts[:len(EVIDENCE_PARTS)] != EVIDENCE_PARTS
            or len(parts) <= len(EVIDENCE_PARTS) + 1 or not rel.endswith(".txt")):
        raise CannotRun("--log must name a .txt file in a folder inside participant/evidence/jira-build-index/ "
                        "(a path from the repository root)")
    try:
        os.close(open_dir(parts[:-1]))
    except OSError:
        raise CannotRun("--log's folder must exist inside participant/evidence/jira-build-index/ and contain no link") from None
    return parts


def save_log(parts: tuple[str, ...], append: bool) -> None:
    dfd = open_dir(parts[:-1])
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_APPEND if append else 0)
        fd = os.open(parts[-1], flags, 0o644, dir_fd=dfd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            os.close(fd)
            raise OSError("the log file is not an ordinary file with one name")
        if not append:
            os.ftruncate(fd, 0)
        with os.fdopen(fd, "a" if append else "w", encoding="utf-8") as fh:
            fh.write(("\n" if append else "") + "\n".join(out) + "\n")
    finally:
        os.close(dfd)
    print(f"Saved: {'/'.join(parts)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("build", "check", "lookup"))
    parser.add_argument("--key")
    parser.add_argument("--status")
    parser.add_argument("--assignee", help="an account ID, or none for stories with no assignee")
    parser.add_argument("--log")
    parser.add_argument("--append", action="store_true")
    try:
        args = parser.parse_args()
    except SystemExit as stop:
        return 0 if stop.code in (0, None) else 2
    code, log = 2, None
    try:
        if args.append and not args.log:
            raise CannotRun("--append needs --log")
        log = log_parts(args.log)
        now = dt.datetime.now().astimezone()
        off = now.strftime("%z")
        title = args.command if args.command != "lookup" else "lookup " + " ".join(
            f"--{n} {v}" for n, v in (("key", args.key), ("status", args.status), ("assignee", args.assignee)) if v is not None)
        say(f"build-jira-catalog {VERSION} {title}, run {now.strftime('%m-%d-%Y')} {now.strftime('%I:%M %p').lstrip('0')} "
            f"(UTC{off[:3]}:{off[3:]})")
        if args.command == "lookup":
            if args.key is not None:
                args.key = args.key.strip().upper()          # Jira keys don't depend on letter case
            if args.assignee is not None:
                args.assignee = args.assignee.strip()
                if args.assignee != "none" and not ACCOUNT.fullmatch(args.assignee):
                    raise CannotRun("--assignee must be a Jira account ID (as the catalog shows it), or none")
            given = [v for v in (args.key, args.status, args.assignee) if v is not None]
            if len(given) != 1:
                raise CannotRun("lookup takes exactly one of --key, --status or --assignee")
            if args.key is not None and not KEY.fullmatch(args.key):
                raise CannotRun("--key must be a Jira key, like KAN-8")
            code = do_lookup(args.key, args.status, args.assignee)
        elif any(v is not None for v in (args.key, args.status, args.assignee)):
            raise CannotRun("--key, --status and --assignee go with lookup")
        else:
            code = do_build() if args.command == "build" else do_check()
        say("Only the local records and catalog.md were read; no request was made to Jira or anywhere else.")
    except CannotRun as error:
        say(f"COULDN'T RUN: {error}")
        code = 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written (nothing more is shown, so no path appears)")
        code = 2
    if log is not None:
        try:
            save_log(log, args.append)
        except OSError:
            print("COULDN'T SAVE the log (its folder or file is a link or unwritable)")
            code = 2
    return code


if __name__ == "__main__":
    sys.exit(main())
