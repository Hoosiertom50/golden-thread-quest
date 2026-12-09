#!/usr/bin/env python3
"""Report what changed in a sprint's commitment between a start snapshot and a later one, using recorded fields only.

Reads participant/context/scrum/scope/snapshots.md and writes scope-change.md beside it, then scope-change.html.

Rules (quest scrum-scope-change):
  - Items are matched by ID only, never by title: a renamed item is the same item.
  - Only in the later snapshot = added; only in the start snapshot = removed. Both are counted.
  - A change to the estimate (Points) or to the acceptance criteria is material and counted, with the
    fields that differ.
  - A reworded description (its words changed) is classified by the product owner's recorded decision
    (the Description decisions table): "scope" (a scope change) makes it material and counted, "clarification" makes it
    noise. With no decision by the product owner it "needs a decision": shown, not counted, and listed
    for fixing. A tool can't tell a clarification from a scope change, so it never guesses.
  - A change to the title, the assignee, or formatting only (case, spacing, sentence punctuation,
    emphasis) is noise: listed, not counted. A status change is progress: listed, not counted.
  - The report states the net effect on the committed total, and the gross change a steady total can hide.
  - Stretch: the effect of the counted changes on remaining capacity, day by day (the records have no time of
    day), and every counted change or description needing a decision that was not made by the product owner.
The output has no clock time in it: the same snapshots give the same bytes.
Exit 0 = written, 2 = refused (nothing written).
"""
import argparse
import datetime
import hashlib
import html
import html.entities
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "participant" / "context" / "scrum" / "scope"
START_COLUMNS = ["ID", "Title", "Points", "Criteria", "Description", "Assignee", "Status"]
LATER_COLUMNS = START_COLUMNS + ["Changed by", "Changed on"]
REMOVED_COLUMNS = ["ID", "Removed by", "Removed on"]
DECISION_COLUMNS = ["ID", "Decision", "Decided by", "Decided on"]
STATUSES = ["To Do", "In Progress", "In Review", "Done"]
ID_SHAPE = re.compile(r"KB-[1-9][0-9]{0,5}")
POINTS = re.compile(r"0|[1-9][0-9]?")
SETTINGS = ["Sprint", "Sprint goal", "Product owner", "Team capacity", "Data note"]
ESCAPABLE = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
# A token is a run of letters or digits (any script), or one symbol that can change meaning (- + < > = % $ / ~ ...).
# A number keeps its decimal point or separators (5 and .5 differ; 1,000 and 1.000 differ); a point joins the front of a
# number only when no letter or digit is before it, so "No. 2" and "No.2" are the same. En and em dashes read as hyphens.
# "!=" is one token (not equal), so "!= 0" and "= 0" differ. Emphasis inside a word (Recipe**s**) joins it back up.
# Case, spacing, sentence punctuation (. , ; : ! ? ( ) straight and curly quotes, ellipsis) and _ are formatting; * and ` are formatting only in pairs.
WORD = re.compile(r"!=|(?:(?<![^\W_])\.)?[0-9]+(?:[.,][0-9]+)*|[^\W_]+(?:'[^\W_]+)*|[^\w\s.,;:!?()\"'\u201c\u201d\u201e\u201f\u00ab\u00bb\u2039\u203a\u2026]")
# Paired emphasis or code marks around text (**PDF**, *a*, `code`) are formatting and are removed; any other * or `
# is a literal symbol, so "2 * 3" and "2 ** 3", or "*" and "?", differ.
PAIRED = [re.compile(r"(?<!`)(`+)(?![`\s])(.+?)(?<![`\s])\1(?!`)"),
          re.compile(r"(?<!\*)(\*{1,3})(?![*\s])(.+?)(?<![*\s])\1(?!\*)")]
ENTITY = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'", "\u2013": "-", "\u2014": "-", "\u2212": "-"})
TAG = re.compile(r"<!--|</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")


class Refused(Exception):
    pass


def visible(text):
    """A value as a reader sees it: invisible characters dropped, one normal form for accented letters, spaces collapsed."""
    text = "".join(" " if ch.isspace() else ch for ch in text)  # a tab or line break still separates words
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    return " ".join(unicodedata.normalize("NFC", text).split())


def clean(text):
    """Make free text safe to place in a Markdown table cell or a line of prose (it shows as typed)."""
    text = "".join(" " if ch.isspace() else ch for ch in text)  # a tab or line break still separates words
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    text = " ".join(text.split())
    for ch in "\\`*_[]<>|#!~@&$":
        text = text.replace(ch, "\\" + ch)
    text = re.sub(r":(?=\S)", r"\\:", text)
    text = re.sub(r"(?i)(?<![A-Za-z0-9])(www)\.", r"\1\\.", text)
    return text


def words(text):
    """The words and meaningful symbols of a text, ignoring case, spacing, sentence punctuation and emphasis:
    what formatting can't change."""
    seen = "".join(" " if ch.isspace() else ch for ch in text)
    seen = "".join(ch for ch in seen if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    seen = unicodedata.normalize("NFC", seen).casefold().translate(APOSTROPHES)
    for pair in PAIRED:
        while True:
            unpaired = pair.sub(r"\2", seen)
            if unpaired == seen:
                break
            seen = unpaired
    return WORD.findall(seen)


def person(name):
    """A name as compared: case, extra spaces and a final full stop don't make a different person."""
    return " ".join(name.split()).casefold().rstrip(".")


def is_none(value):
    return value.strip().casefold() == "none"


def parse_date(text):
    m = re.fullmatch(r"([0-9]{2})-([0-9]{2})-([0-9]{4})", text)
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    except ValueError:
        return None


def show_date(d):
    return d.strftime("%m-%d-%Y")


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def sentence(text):
    """End a sentence after a value that may already end in a full stop (a name like Priya N.)."""
    return text if text.endswith(".") else text + "."


def signed(n):
    return f"+{n}" if n > 0 else str(n)


def num(i):
    return int(i[3:])


def split_row(line):
    """Split one Markdown table row into cells. A backslash escapes only punctuation."""
    if re.match(r" {0,3}\t| {4}", line):
        raise Refused(f"a table row indented by a tab or 4 spaces (a Markdown preview shows it as code): {line.strip()[:60]!r}")
    if re.search(r"(?<!\\)(?:\\\\)+\|", line):
        raise Refused(f"a backslash written just before a | (a Markdown preview splits that cell differently): {line.strip()[:60]!r}")
    line = line.strip()
    if len(line) < 2 or not (line.startswith("|") and line.endswith("|")) or line.endswith("\\|"):
        raise Refused(f"not a table row: {line[:60]!r}")
    body, cells, cur, i = line[1:-1], [], [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body) and body[i + 1] in ESCAPABLE:
            cur.append(body[i + 1])
            i += 2
            continue
        if ch == "|":
            cells.append(visible("".join(cur)))
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append(visible("".join(cur)))
    return cells


def read_table(lines, i, columns, where):
    """Read the table starting at lines[i] (blank lines before it skipped); return (rows, next index)."""
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or split_row(lines[i]) != columns:
        raise Refused(f"the {where} table must have the columns {' | '.join(columns)}")
    if i + 1 >= len(lines) or not re.fullmatch(r"\|(\s*:?-{3,}:?\s*\|)+", lines[i + 1].strip()) \
            or lines[i + 1].strip().count("|") != len(columns) + 1:
        raise Refused(f"the {where} table's second line must be its separator row")
    rows, i = [], i + 2
    while i < len(lines) and lines[i].strip() and not lines[i].lstrip().startswith("#"):
        cells = split_row(lines[i])
        if len(cells) != len(columns):
            raise Refused(f"a row in the {where} table has {len(cells)} cells, not {len(columns)}: {lines[i].strip()[:60]!r}")
        rows.append(dict(zip(columns, cells)))
        i += 1
    k = i
    while k < len(lines) and not lines[k].startswith("## "):
        if lines[k].lstrip().startswith("|"):
            raise Refused(f"a table row after the end of the {where} table (a blank line ends a table, so this row would be silently lost): {lines[k].strip()[:60]!r}")
        k += 1
    return rows, i


def check_item(r, where, later):
    if not ID_SHAPE.fullmatch(r["ID"]):
        raise Refused(f"{where}: {r['ID'][:20]!r} is not an ID like KB-401")
    for f in ("Title", "Criteria", "Description", "Assignee"):
        if not r[f]:
            raise Refused(f"{where}: {r['ID']} has an empty {f} (write none for no criteria)")
    if not POINTS.fullmatch(r["Points"]):
        raise Refused(f"{where}: {r['ID']} has no estimate" if not r["Points"] else
                      f"{where}: {r['ID']} Points {r['Points'][:20]!r} must be a whole number of points from 0 to 99")
    if r["Status"] not in STATUSES:
        raise Refused(f"{where}: {r['ID']} Status {r['Status'][:20]!r} is not one of {', '.join(STATUSES)}")
    if later:
        by, on = r["Changed by"], r["Changed on"]
        if not by or not on or is_none(by) != is_none(on):
            raise Refused(f"{where}: {r['ID']} needs both Changed by and Changed on, or none in both")
        if not is_none(on) and parse_date(on) is None:
            raise Refused(f"{where}: {r['ID']} Changed on {on[:20]!r} is not a date MM-DD-YYYY")


def read_snapshots(path):
    try:
        data = path.read_bytes()
        text = data.decode("utf-8")
    except FileNotFoundError:
        raise Refused(f"{path.name} not found")
    except UnicodeDecodeError:
        raise Refused(f"{path.name} is not UTF-8 text")
    except OSError as x:
        raise Refused(f"{path.name} can't be read ({type(x).__name__})")
    for m in ENTITY.finditer(text):
        if m.group(0)[1] == "#" or m.group(0)[1:] in html.entities.html5:
            raise Refused(f"an HTML character code {m.group(0)!r}: write the character itself (a ; inside it would split a criterion)")
    m = TAG.search(text)
    if m:
        raise Refused(f"an HTML tag or comment {m.group(0)[:30]!r}: write plain text (a preview hides or restyles it, so it isn't what a reader sees)")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    s = {}
    for line in lines:
        m = re.fullmatch(r"- (Sprint|Sprint goal|Product owner|Team capacity|Data note): (.+)", line.strip())
        if m:
            if m.group(1) in s:
                raise Refused(f"the setting {m.group(1)} is stated twice")
            s[m.group(1)] = visible(m.group(2))
    missing = [k for k in SETTINGS if not s.get(k)]
    if missing:
        raise Refused(f"missing setting line(s): {', '.join(missing)}")
    m = re.fullmatch(r"([1-9][0-9]{0,2}) (points?)", s["Team capacity"])
    if not m or (m.group(1) == "1") != (m.group(2) == "point"):
        raise Refused("Team capacity must read like '32 points' (1 to 999)")
    s["capacity"] = int(m.group(1))
    if is_none(s["Product owner"]):
        raise Refused("Product owner must name a person")
    m = re.fullmatch(r"([0-9]+), ([0-9-]{10}) to ([0-9-]{10})", s["Sprint"])
    if not m or not parse_date(m.group(2)) or not parse_date(m.group(3)) or parse_date(m.group(2)) > parse_date(m.group(3)):
        raise Refused("Sprint must read like '16, 01-18-2027 to 01-29-2027'")
    s["number"], s["first"], s["last"] = m.group(1), parse_date(m.group(2)), parse_date(m.group(3))

    heads = {}
    for i, line in enumerate(lines):
        for key, pat in (("start", r"## Start snapshot \(([0-9-]{10})\)"), ("later", r"## Later snapshot \(([0-9-]{10})\)"),
                         ("removed", r"## Removed since the start()"), ("decisions", r"## Description decisions()")):
            if re.fullmatch(pat, line.strip()):
                if key in heads:
                    raise Refused(f"the {key} heading appears twice")
                heads[key] = (i, re.fullmatch(pat, line.strip()).group(1))
    for key, name in (("start", "## Start snapshot (MM-DD-YYYY)"), ("later", "## Later snapshot (MM-DD-YYYY)"),
                      ("removed", "## Removed since the start"), ("decisions", "## Description decisions")):
        if key not in heads:
            raise Refused(f"missing the heading {name}")
    if not heads["start"][0] < heads["later"][0] < heads["removed"][0] < heads["decisions"][0]:
        raise Refused("the sections must come in the order: start snapshot, later snapshot, removed since the start, description decisions")
    s["start_date"], s["later_date"] = parse_date(heads["start"][1]), parse_date(heads["later"][1])
    if not s["start_date"] or not s["later_date"]:
        raise Refused("a snapshot date is not a date MM-DD-YYYY")
    if not s["first"] <= s["start_date"] <= s["later_date"] <= s["last"]:
        raise Refused("the snapshot dates must fall inside the sprint, the start no later than the later snapshot")

    start, _ = read_table(lines, heads["start"][0] + 1, START_COLUMNS, "start snapshot")
    later, _ = read_table(lines, heads["later"][0] + 1, LATER_COLUMNS, "later snapshot")
    removed, _ = read_table(lines, heads["removed"][0] + 1, REMOVED_COLUMNS, "removed")
    decided, _ = read_table(lines, heads["decisions"][0] + 1, DECISION_COLUMNS, "description decisions")
    if not start:
        raise Refused("the start snapshot has no items, so there is no commitment to compare")
    out = {}
    for name, rows, is_later in (("start", start, False), ("later", later, True)):
        seen = {}
        for r in rows:
            check_item(r, f"{name} snapshot", is_later)
            if r["ID"] in seen:
                raise Refused(f"{name} snapshot: {r['ID']} appears twice")
            if is_later and not is_none(r["Changed on"]) and not s["start_date"] <= parse_date(r["Changed on"]) <= s["later_date"]:
                raise Refused(f"later snapshot: {r['ID']} Changed on {r['Changed on']} is outside {show_date(s['start_date'])} to {show_date(s['later_date'])}")
            seen[r["ID"]] = r
        out[name] = seen
    gone = {}
    for r in removed:
        if not ID_SHAPE.fullmatch(r["ID"]) or r["ID"] not in out["start"] or r["ID"] in out["later"]:
            raise Refused(f"removed table: {r['ID'][:20]!r} must be an item in the start snapshot and not in the later one")
        if r["ID"] in gone:
            raise Refused(f"removed table: {r['ID']} appears twice")
        if not r["Removed by"] or not r["Removed on"] or is_none(r["Removed by"]) != is_none(r["Removed on"]):
            raise Refused(f"removed table: {r['ID']} needs both Removed by and Removed on, or none in both")
        if not is_none(r["Removed on"]):
            d = parse_date(r["Removed on"])
            if d is None or not s["start_date"] <= d <= s["later_date"]:
                raise Refused(f"removed table: {r['ID']} Removed on {r['Removed on'][:20]!r} is not a date from {show_date(s['start_date'])} to {show_date(s['later_date'])}")
        gone[r["ID"]] = r
    out["removed"] = gone
    calls, seen_calls = {}, set()
    for r in decided:
        i = r["ID"]
        if not ID_SHAPE.fullmatch(i) or i not in out["start"]:
            raise Refused(f"description decisions: {i[:20]!r} must be an item in the start snapshot")
        if i in seen_calls:
            raise Refused(f"description decisions: {i} appears twice")
        seen_calls.add(i)
        if i in out["later"] and words(out["start"][i]["Description"]) == words(out["later"][i]["Description"]):
            raise Refused(f"description decisions: {i}'s description wasn't reworded, so there is nothing to decide")
        if r["Decision"] not in ("clarification", "scope"):
            raise Refused(f"description decisions: {i} Decision must be clarification or scope")
        d = parse_date(r["Decided on"])
        if not r["Decided by"] or is_none(r["Decided by"]) or d is None or not s["start_date"] <= d <= s["later_date"]:
            raise Refused(f"description decisions: {i} needs who decided and a date from {show_date(s['start_date'])} to {show_date(s['later_date'])}")
        if i in out["later"]:
            calls[i] = r  # a decision on an item removed since is accepted, and no longer matters
    out["decisions"] = calls
    out["settings"] = s
    out["hash"] = hashlib.sha256(data).hexdigest()[:16]
    return out


def criteria(text):
    """The criteria as a list; none or n/a means no criteria, and a piece with no words is not a criterion."""
    if words(text) in (["none"], ["n", "/", "a"]):
        return []
    return [c.strip() for c in text.split(";") if words(c)]


def usable_call(call, b, po):
    """The product owner's decision counts only if the product owner made it and it is no older than the item's latest change."""
    return (person(call["Decided by"]) == person(po) and not is_none(b["Changed on"])
            and parse_date(call["Decided on"]) >= parse_date(b["Changed on"]))


def listing(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def compare(a, b, call, po):
    """Every difference between one item's start and later records, labelled material, decision, noise or progress.
    call is the product owner's recorded decision on a reworded description, if any."""
    diffs = []
    if a["Points"] != b["Points"]:
        diffs.append(("material", "points", f"Points: {a['Points']} → {b['Points']}"))
    ca, cb = criteria(a["Criteria"]), criteria(b["Criteria"])
    ka, kb = [tuple(words(c)) for c in ca], [tuple(words(c)) for c in cb]
    if sorted(ka) != sorted(kb):
        for side, mine, theirs, texts in (("removed", ka, kb, ca), ("added", kb, ka, cb)):
            used = {}
            for c, k in zip(texts, mine):
                used[k] = used.get(k, 0) + 1
                if used[k] > theirs.count(k):
                    again = " (a repeat)" if k in theirs or mine.count(k) > 1 else ""
                    diffs.append(("material", "criteria", f"Criterion {side}{again}: \"{clean(c)}\""))
    elif clean(a["Criteria"]) != clean(b["Criteria"]):
        diffs.append(("noise", "criteria", f"Criteria formatting or order only: \"{clean(a['Criteria'])}\" → \"{clean(b['Criteria'])}\""))
    if words(a["Description"]) != words(b["Description"]):
        change = f"\"{clean(a['Description'])}\" → \"{clean(b['Description'])}\""
        if call and usable_call(call, b, po):
            kind = "material" if call["Decision"] == "scope" else "noise"
            diffs.append((kind, "scope" if kind == "material" else "clarification",
                          f"Description reworded, {'a scope change' if kind == 'material' else 'a clarification'} "
                          f"(product owner's decision, {call['Decided on']}): {change}"))
        else:
            diffs.append(("decision", "description", f"Description reworded, {'no usable decision (see section 11)' if call else 'no decision recorded'}: {change}"))
    elif clean(a["Description"]) != clean(b["Description"]):
        diffs.append(("noise", "description", f"Description formatting only: \"{clean(a['Description'])}\" → \"{clean(b['Description'])}\""))
    if clean(a["Title"]) != clean(b["Title"]):
        diffs.append(("noise", "title", f"Title: \"{clean(a['Title'])}\" → \"{clean(b['Title'])}\""))
    if clean(a["Assignee"]) != clean(b["Assignee"]):
        diffs.append(("noise", "assignee", f"Assignee: {clean(a['Assignee'])} → {clean(b['Assignee'])}"))
    if a["Status"] != b["Status"]:
        diffs.append(("progress", "status", f"Status: {a['Status']} → {b['Status']}"))
    return diffs


WHY_NOISE = {"title": "a renamed item is the same item", "assignee": "who does the work doesn't change what is committed",
             "description": "the same words, only formatting changed", "criteria": "the same criteria, only formatting or order changed",
             "clarification": "the product owner recorded it as a clarification, which doesn't change what is committed"}


def build(path):
    snap = read_snapshots(path)
    s, start, later, removed, calls = snap["settings"], snap["start"], snap["later"], snap["removed"], snap["decisions"]
    po = s["Product owner"]
    sd, ld = show_date(s["start_date"]), show_date(s["later_date"])
    order = lambda ids: sorted(ids, key=num)
    added_ids = order(i for i in later if i not in start)
    removed_ids = order(i for i in start if i not in later)
    both = order(i for i in start if i in later)
    diffs = {i: compare(start[i], later[i], calls.get(i), po) for i in both}
    material = [i for i in both if any(k == "material" for k, _, _ in diffs[i])]
    decision = [i for i in both if any(k == "decision" for k, _, _ in diffs[i])]
    noise = [i for i in both if i not in material and any(k == "noise" for k, _, _ in diffs[i])]
    progress = [i for i in both if any(k == "progress" for k, _, _ in diffs[i])]
    unchanged = [i for i in both if not diffs[i]]
    pts = lambda r: int(r["Points"])
    t_start, t_later = sum(pts(r) for r in start.values()), sum(pts(r) for r in later.values())
    add_sum, rem_sum = sum(pts(later[i]) for i in added_ids), sum(pts(start[i]) for i in removed_ids)
    reest = [(i, pts(later[i]) - pts(start[i])) for i in material if pts(later[i]) != pts(start[i])]
    re_sum = sum(d for _, d in reest)
    gross = add_sum + rem_sum + sum(abs(d) for _, d in reest)
    no_reest = [i for i in material if pts(later[i]) == pts(start[i])]

    def who(i):
        if i in later:
            return later[i]["Changed by"], later[i]["Changed on"]
        r = removed.get(i)
        return (r["Removed by"], r["Removed on"]) if r else ("none", "none")

    def by_text(i):
        b = who(i)[0]
        return "not recorded" if is_none(b) else clean(b)

    def on_text(i):
        d = who(i)[1]
        return "not recorded" if is_none(d) else d

    fixes = []
    for i in dict.fromkeys(added_ids + material + decision):
        if is_none(who(i)[0]):
            fixes.append(f"{i}: it changed, but Changed by and Changed on are none in the later snapshot. Record who made the change and when.")
    for i in dict.fromkeys(j for j in noise + progress if j not in material + decision):
        if is_none(who(i)[0]):
            fixes.append(f"{i}: it changed (noise or progress only), but Changed by and Changed on are none. Record who changed it and when.")
    for i in removed_ids:
        if i not in removed:
            fixes.append(f"{i}: it is missing from the later snapshot but not listed under \"Removed since the start\". It is reported as removed; record who removed it and when.")
        elif is_none(removed[i]["Removed by"]):
            fixes.append(f"{i}: Removed by and Removed on are none. Record who removed it and when.")
    for i in both:
        if any(k == "decision" for k, _, _ in diffs[i]):
            c = calls.get(i)
            note = ""
            if c and person(c["Decided by"]) != person(po):
                note = f" (the recorded decision is by {clean(c['Decided by'])}, not the product owner)"
            elif c and is_none(later[i]["Changed on"]):
                note = " (a decision is recorded, but the change has no recorded date, so it can't be matched to this wording)"
            elif c:
                note = f" (the recorded decision, {c['Decided on']}, is older than the item's latest change, {later[i]['Changed on']})"
            fixes.append(f"{i}: its description was reworded and there is no usable decision from the product owner on whether that is a clarification or a scope change"
                         + note
                         + ". Record the decision under \"Description decisions\".")
    for i in added_ids:
        if not is_none(who(i)[0]) and later[i]["Status"] != "To Do":
            fixes.append(f"{i}: it was added and is now {later[i]['Status']}, but the record keeps only its latest change "
                         f"({clean(who(i)[0])}, {who(i)[1]}), which may be a later status move rather than the addition. "
                         "Record who added it and when.")
    for i in dict.fromkeys(material + decision):
        if not is_none(who(i)[0]) and len({f for _, f, _ in diffs[i]}) > 1:
            fixes.append(f"{i}: it changed in more than one way, but the record keeps only its latest change ({clean(who(i)[0])}, "
                         f"{who(i)[1]}), so it can't show which of its changes that was. Record who made each change and when.")
    for i in unchanged:
        if not is_none(who(i)[0]):
            fixes.append(f"{i}: Changed by says {clean(who(i)[0])}, but nothing in its record differs from the start. Check whether a change was lost.")

    def change_words(i):
        """What a material change was, in words: re-estimated, criteria changed, scope changed."""
        kinds = {f for k, f, _ in diffs[i] if k == "material"}
        return listing((["re-estimated"] if "points" in kinds else []) + [x + " changed" for x in ("criteria", "scope") if x in kinds])

    lab_s = lambda i: f"{i} {clean(start[i]['Title'])}"
    lab_l = lambda i: f"{i} {clean(later[i]['Title'])}"
    changed_any = added_ids or removed_ids or material or decision
    out = [f"# Sprint {s['number']} scope change between the snapshots of {sd} and {ld}", ""]
    if not changed_any and not noise and not progress:
        summary = (f"No change: the two snapshots record the same commitment, {plural(len(start), 'item', 'items')} and "
                   f"{plural(t_start, 'point', 'points')}. Nothing was added, removed or materially changed.")
    else:
        parts = [f"{plural(len(added_ids), 'item', 'items')} added ({signed(add_sum)})", f"{len(removed_ids)} removed ({signed(-rem_sum)})",
                 f"{len(reest)} re-estimated ({', '.join(signed(d) for _, d in reest) or '0'})"]
        tail = ([f"{plural(len(no_reest), 'more item' if reest else 'item', 'more items' if reest else 'items')} changed "
                 f"{'its' if len(no_reest) == 1 else 'their'} criteria or scope without a re-estimate"] if no_reest else []) \
            + ([f"{plural(len(decision), 'description needs', 'descriptions need')} the product owner's decision"] if decision else []) \
            + ([f"{plural(len(noise), 'item has', 'items have')} noise differences (not counted)"] if noise else [])
        summary = (f"The committed total went from {t_start} to {plural(t_later, 'point', 'points')} (net {signed(t_later - t_start)}), "
                   f"{'but' if gross != abs(t_later - t_start) else 'and'} the gross change was {plural(gross, 'point', 'points')}: {'; '.join(parts)}."
                   + (" " + "; ".join(tail) + "." if tail else ""))
        if not changed_any:
            summary = (f"No change to the commitment: nothing was added, removed or materially changed, and the total stays at "
                       f"{plural(t_start, 'point', 'points')}. {plural(len(noise), 'item has', 'items have')} noise differences and "
                       f"{plural(len(progress), 'item', 'items')} moved status (neither is counted).")
    out += [f"**Summary:** {summary}", "",
            f"- Snapshots: start {sd}, later {ld}. Sprint {s['number']} runs {show_date(s['first'])} to {show_date(s['last'])}.",
            f"- Sprint goal: {clean(s['Sprint goal'])}",
            f"- Product owner: {sentence(clean(po))} Team capacity: {plural(s['capacity'], 'point', 'points')}.",
            "- Matching: items are matched by ID only, never by title. A renamed item is the same item.",
            "- Counted: an item only in the later snapshot is added; an item only in the start snapshot is removed; a change to the "
            "estimate (Points), to the acceptance criteria (one added, removed or reworded), or a reworded description the product owner "
            "recorded as a scope change is a material change.",
            "- Reworded descriptions: a tool can't tell a clarification from a scope change, so the product owner's recorded decision "
            "decides. Recorded as a clarification, it is noise. With no decision from the product owner, it needs a decision: "
            "shown, not counted, and listed for fixing.",
            "- Noise (not counted): a change to the title, the assignee, or formatting only (case, spacing, sentence punctuation, emphasis) "
            "in the description or criteria.",
            "- Progress (not counted): a status change. It is work moving, not the commitment changing.",
            "- Who and when: each item records only its latest change, who made it and on what date. The report shows that one "
            "person and date against every change to the item, so an earlier change by someone else, or on an earlier day, "
            "isn't in the records. Items that differ in more than one field, and added items no longer To Do, are listed for "
            "fixing; an earlier edit the later snapshot no longer shows can't be detected.",
            f"- Source: snapshots.md, sha256 {snap['hash']} (first 16 hex characters).",
            f"- Data note: {clean(s['Data note'])}", ""]

    out += ["## 1. Net effect on the committed total", "",
            "| | Items | Points |", "|---|---|---|",
            f"| Committed at the start ({sd}) | {len(start)} | {t_start} |",
            f"| Added | {len(added_ids)} | {signed(add_sum) if add_sum else '0'} |",
            f"| Removed | {len(removed_ids)} | {signed(-rem_sum) if rem_sum else '0'} |",
            f"| Re-estimated: {plural(len(reest), 'item', 'items')}, still in the sprint | no change | {signed(re_sum) if re_sum else '0'}"
            + (f" ({', '.join(signed(d) for _, d in reest)})" if reest else "") + " |",
            f"| Committed later ({ld}) | {len(later)} | {t_later} |", "",
            f"Net change: {signed(t_later - t_start)} {'point' if abs(t_later - t_start) == 1 else 'points'}. "
            f"Gross change: {plural(gross, 'point', 'points')} (added {add_sum} + removed {rem_sum} + re-estimates {sum(abs(d) for _, d in reest)}). "
            "A total that stays the same can hide a swap: compare the items, not just the totals.", ""]

    out += ["## 2. Added", ""]
    if added_ids:
        out += ["| Item | Points | Latest change by | Latest change on | Why it counts |", "|---|---|---|---|---|"]
        out += [f"| {lab_l(i)} | {later[i]['Points']} | {by_text(i)} | {on_text(i)} | not in the start snapshot: new commitment"
                + ("; it has 0 points, so check whether it needs an estimate" if not pts(later[i]) else "") + " |" for i in added_ids]
    else:
        out.append("- None.")
    out += ["", "## 3. Removed", ""]
    if removed_ids:
        out += ["| Item (title at the start) | Points | Status at the start | Removed by | Removed on | Why it counts |", "|---|---|---|---|---|---|"]
        out += [f"| {lab_s(i)} | {start[i]['Points']} | {start[i]['Status']} | {by_text(i)} | {on_text(i)} | not in the later snapshot: commitment dropped"
                + ("; it had 0 points, so the totals don't show it" if not pts(start[i]) else "") + " |"
                for i in removed_ids]
    else:
        out.append("- None.")
    out += ["", "## 4. Materially changed", ""]
    if material:
        out += ["| Item | Fields that differ | Points effect | Latest change by | Latest change on | Why it counts |", "|---|---|---|---|---|---|"]
        for i in material:
            fields = "; ".join(t if k != "noise" else f"{t} (noise)" for k, _, t in diffs[i] if k != "progress")
            kinds = [f for k, f, _ in diffs[i] if k == "material"]
            why = listing([x for x in ("the estimate changed" if "points" in kinds else "",
                                       "the acceptance criteria changed" if "criteria" in kinds else "",
                                       "the product owner recorded the reworded description as a scope change" if "scope" in kinds else "") if x])
            d = pts(later[i]) - pts(start[i])
            if not d:
                why += "; the estimate didn't change, so check whether it needs a re-estimate"
            out.append(f"| {lab_l(i)} | {fields} | {signed(d) if d else '0'} | {by_text(i)} | {on_text(i)} | {why} |")
    else:
        out.append("- None.")
    out += ["", "## 5. Needs a decision: description reworded, no usable decision from the product owner", ""]
    if decision:
        out += ["| Item | Description at the start | Description later | Latest change by | Latest change on |", "|---|---|---|---|---|"]
        out += [f"| {lab_l(i)} | {clean(start[i]['Description'])} | {clean(later[i]['Description'])} | {by_text(i)} | {on_text(i)} |" for i in decision]
        out += ["", "Not counted in the net total. For each, the product owner records a decision: a clarification (then it is noise), "
                "or a scope change (then it is counted as a material change; re-estimate it if the work changed size)."]
    else:
        out.append("- None.")
    out += ["", "## 6. Noise: differences left out of the count", ""]
    if noise:
        out += ["| Item | What differs | Why it is not counted |", "|---|---|---|"]
        for i in noise:
            ds = [(f, t) for k, f, t in diffs[i] if k == "noise"]
            out.append(f"| {lab_l(i)} | {'; '.join(t for _, t in ds)} | {'; '.join(dict.fromkeys(WHY_NOISE[f] for f, _ in ds))} |")
    else:
        out.append("- None.")
    out += ["", "## 7. Progress only: status changes, not counted", ""]
    if progress:
        out += ["| Item | Status at the start | Status later |", "|---|---|---|"]
        out += [f"| {lab_l(i)} | {start[i]['Status']} | {later[i]['Status']} |" for i in progress]
    else:
        out.append("- None.")
    out += ["", "## 8. Unchanged", ""]
    out += [f"- {lab_l(i)}" for i in unchanged] or ["- None."]

    cap = s["capacity"]
    out += ["", "## 9. Effect on remaining capacity", "",
            f"Team capacity is {plural(cap, 'point', 'points')}; {t_start} {'was' if t_start == 1 else 'were'} committed at the start, "
            + (f"{plural(cap - t_start, 'point', 'points')} spare." if cap >= t_start else f"{plural(t_start - cap, 'point', 'points')} over.")
            + " Each change is placed on the date of its item's latest change (the records keep no time and no earlier dates), so "
            "changes are grouped by that day and only the total at the end of each day is known.", ""]
    events = [(who(i)[1], i, "added", pts(later[i])) for i in added_ids] + \
             [(who(i)[1], i, "removed", -pts(start[i])) for i in removed_ids] + \
             [(who(i)[1], i, change_words(i), pts(later[i]) - pts(start[i])) for i in material]
    days = {}
    for d, i, what, p in events:
        days.setdefault("none" if is_none(d) else d, []).append((i, what, p))
    keys = sorted(days, key=lambda d: (d == "none", parse_date(d) if d != "none" else datetime.date.min))
    undated = days.get("none", [])
    if undated:
        out[-2] += (" Changes with no recorded date are listed last, but they could have happened on any day, so they are "
                    "counted on every day in the highest possible total.")
    if keys:
        out += ["| Date | Counted changes that day | Points | Committed at the end of the day | Capacity left |", "|---|---|---|---|---|"]
        total = peak = most = t_start
        loose = sum(p for _, _, p in undated if p > 0)
        for d in keys:
            day = sorted(days[d], key=lambda e: num(e[0]))
            most = max(most, total + sum(p for _, _, p in day if p > 0) + (loose if d != "none" else 0))
            total += sum(p for _, _, p in day)
            peak = max(peak, total)
            left = cap - total
            net = sum(p for _, _, p in day)
            out.append(f"| {'not recorded (total at the later snapshot)' if d == 'none' else d} | {'; '.join(f'{i} {w} ({signed(p) if p else 0})' for i, w, p in day)} | "
                       f"{signed(net) if net else '0'} | {total} | {left if left >= 0 else f'over by {-left}'} |")
        over = lambda n: f", {plural(n - cap, 'point', 'points')} over capacity." if n > cap else ", within capacity."
        out += ["", f"Highest end-of-day total, counting the start{' (from the dated changes and the later snapshot; the undated changes could move it)' if undated else ''}: "
                f"{plural(peak, 'point', 'points')}" + over(peak), "",
                ("Highest it could have been, if the undated increases came before the decreases" if keys == ["none"] else
                 f"Highest it could have been within a day, if that day's increases came before its decreases"
                 f"{' and every undated increase came that day' if undated else ''}") + f": {plural(most, 'point', 'points')}" + over(most)]
    else:
        out.append("- No counted changes.")

    out += ["", "## 10. Changes not made by the product owner", ""]
    others = [(i, w) for i, w in [(i, "added") for i in added_ids] + [(i, "removed") for i in removed_ids]
              + [(i, change_words(i)) for i in material] + [(i, "description reworded (needs a decision)") for i in decision if i not in material]]
    others_all = list(others)
    unknown = sorted((i for i, _ in others if is_none(who(i)[0])), key=num)
    others = sorted(((i, w) for i, w in others if not is_none(who(i)[0]) and person(who(i)[0]) != person(po)), key=lambda x: num(x[0]))
    out += [f"Product owner: {sentence(clean(po))} Changes that are only noise or progress are not listed, because they don't change the commitment. "
            "Each item is judged by who changed it last; an earlier change by someone else isn't in the records.", ""]
    if others:
        out += ["| Item | Change | Latest change by |", "|---|---|---|"]
        out += [f"| {i} | {w} | {by_text(i)} |" for i, w in others]
    else:
        if not others_all:
            out.append("- None: there are no counted changes or undecided rewordings.")
        elif len(unknown) == len(others_all):
            out.append("- None can be judged: no counted change or undecided rewording has a recorded maker.")
        else:
            out.append("- None: every counted change and undecided rewording with a recorded maker was made by the product owner.")
    if unknown:
        out += ["", f"Not judged, because who made the change is not recorded (see section 11): {', '.join(unknown)}."]
    out += ["", "## 11. Records that need fixing", ""]
    fixes.sort(key=lambda f: num(f.split(":")[0]))
    out += [f"- {f}" for f in fixes] or ["- None."]
    return "\n".join(out) + "\n"


INLINE = re.compile(r"\\(.)|\*\*(.+?)\*\*|`([^`]+)`")


def inline_html(text):
    def rep(m):
        if m.group(1) is not None:
            return html.escape(m.group(1))
        if m.group(2) is not None:
            return f"<strong>{inline_html(m.group(2))}</strong>"
        return f"<code>{html.escape(m.group(3))}</code>"
    out, pos = [], 0
    for m in INLINE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        out.append(rep(m))
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


def split_raw(line):
    """Split a table row this tool wrote, keeping backslash escapes for inline_html to resolve."""
    cells, cur, i, body = [], [], 0, line.strip()[1:-1]
    while i < len(body):
        if body[i] == "\\" and i + 1 < len(body):
            cur.append(body[i:i + 2])
            i += 2
            continue
        if body[i] == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(body[i])
        i += 1
    cells.append("".join(cur).strip())
    return cells


def to_html(md):
    """Turn the report Markdown (the small subset this tool writes) into a page. No links are made."""
    body, lines, i, title = [], md.split("\n"), 0, ""
    while i < len(lines):
        line = lines[i]
        if line.startswith("# "):
            title = line[2:]
            body.append(f"<h1>{inline_html(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{inline_html(line[3:])}</h2>")
        elif line.startswith("- "):
            rows = []
            while i < len(lines) and lines[i].startswith("- "):
                rows.append(f"<li>{inline_html(lines[i][2:])}</li>")
                i += 1
            body.append("<ul>" + "".join(rows) + "</ul>")
            continue
        elif line.startswith("|"):
            head = split_raw(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append("<tr>" + "".join(f"<td>{inline_html(c)}</td>" for c in split_raw(lines[i])) + "</tr>")
                i += 1
            body.append("<table><thead><tr>" + "".join(f"<th>{inline_html(c)}</th>" for c in head)
                        + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>")
            continue
        elif line.strip():
            body.append(f"<p>{inline_html(line)}</p>")
        i += 1
    plain = re.sub(r"\\(.)", r"\1", title)
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<title>{html.escape(plain)}</title>"
            "<style>body{font-family:system-ui,sans-serif;max-width:68em;margin:2em auto;padding:0 1em;line-height:1.45;color:#1f1f1f}"
            "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:.35em .5em;text-align:left;vertical-align:top}"
            "th{background:#f3f1ea}code{font-family:Menlo,monospace}h2{margin-top:1.6em}</style></head><body>\n"
            + "\n".join(body) + "\n<p><em>Generated from scope-change.md; edit the snapshots and rerun the tool instead of editing this page.</em></p>\n</body></html>\n")


def write_both(folder, files):
    """Write every file to a temporary name first; only when all are written are they moved into place.
    If moving one fails, the files already moved are put back, and no temporary file is left behind."""
    tmps, old, moved = {}, {}, []
    try:
        for name, text in files.items():
            if (folder / name).is_dir():
                raise IsADirectoryError(21, f"{name} is a folder")
            tmp = folder / f".{name}.tmp-{os.getpid()}"
            tmps[name] = tmp
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
        for name in tmps:
            old[name] = (folder / name).read_bytes() if (folder / name).exists() else None
        try:
            for name, tmp in tmps.items():
                os.replace(tmp, folder / name)
                moved.append(name)
        except OSError:
            for name in moved:
                if old[name] is None:
                    (folder / name).unlink()
                else:
                    (folder / name).write_bytes(old[name])
            raise
    finally:
        for tmp in tmps.values():
            if tmp.exists():
                tmp.unlink()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=str(FOLDER), help="folder holding snapshots.md; the report is written there")
    ap.add_argument("--stdout", action="store_true", help="print scope-change.md instead of writing files")
    args = ap.parse_args()
    folder = Path(args.dir).resolve()
    try:
        md = build(folder / "snapshots.md")
        page = to_html(md)
    except Refused as e:
        print(f"REFUSED: {e}. Nothing written.", file=sys.stderr)
        return 2
    if args.stdout:
        sys.stdout.write(md)
        return 0
    try:
        write_both(folder, {"scope-change.md": md, "scope-change.html": page})
    except OSError as e:
        print(f"REFUSED: could not write the report ({e.strerror}). Nothing written.", file=sys.stderr)
        return 2
    print(f"written: scope-change.md ({md.count(chr(10))} lines) and scope-change.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
