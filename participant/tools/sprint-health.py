#!/usr/bin/env python3
"""Build a sprint health report from a sprint snapshot, using recorded fields only.

Reads participant/context/scrum/sprint-snapshot.md (and the previous snapshot it names, for the
"what changed" section) and writes sprint-health.md beside it, then sprint-health.html from it.

Rules (quest scrum-sprint-health):
  - Progress counts recorded statuses; the report lists the items behind every count.
  - Aging: an item In Progress or In Review whose last update is more than the stated number of
    working days before the snapshot date. The threshold is shown.
  - Blocked: only from the recorded Blocked by field, never from words in a title.
  - Work in progress per person: In Progress + In Review, against the stated limit (or "none set").
  - Dependency risk: names both items and what makes the chain risky.
  - A missing or unusable field is listed as a gap and is never estimated.
The output has no clock time in it: the same snapshot gives the same bytes.
Exit 0 = written, 2 = refused (nothing written).
"""
import argparse
import datetime
import hashlib
import html
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRUM = ROOT / "participant" / "context" / "scrum"
COLUMNS = ["ID", "Title", "Status", "Assignee", "Points", "Created", "Updated", "Blocked by", "Depends on"]
STATUSES = ["To Do", "In Progress", "In Review", "Done"]
STARTED = ("In Progress", "In Review")
ID_SHAPE = re.compile(r"KB-[1-9][0-9]{0,5}")
DATE_SHAPE = re.compile(r"([0-9]{2})-([0-9]{2})-([0-9]{4})")
def readable_name(a):
    """Letters (any alphabet), spaces, dots, apostrophes and hyphens, starting with a letter."""
    return 0 < len(a) <= 41 and a[0].isalpha() and all(c.isalpha() or c in " .'-" for c in a)
COMPARED = ["Status", "Assignee", "Points", "Created", "Blocked by", "Depends on"]
PLACEHOLDERS = {"tbd", "tba", "n/a", "na", "none", "unknown", "?", "-", "--", "nobody", "yes", "no", "null"}
NEGATIONS = {"no blocker", "no blockers", "not blocked", "nothing", "nil", "n.a"}
UNKNOWN_STATUS_EFFECT = ("not counted in progress, aging, blocked work or work in progress, and no dependency risk is reported "
                         "from it; items that wait on it are reported as at risk")
def says_not_blocked(text):
    """True when the cell reads as 'not blocked': it starts with none, not blocked, no blocker(s), unblocked,
    no longer blocked, resolved or cleared, or it is only 'nothing' (plus 'yet', 'now', 'on' or digits)."""
    words = re.findall(r"\w+", text.lower())
    if words[:1] in (["none"], ["unblocked"], ["resolved"], ["cleared"]) or \
            words[:2] in (["not", "blocked"], ["no", "blocker"], ["no", "blockers"]) or words[:3] == ["no", "longer", "blocked"]:
        return True
    core = " ".join(w for w in words if not w.isdigit() and w not in ("yet", "now", "on"))
    return core in ("unblocked", "no longer blocked", "resolved", "cleared", "nothing")


ID_LIKE = re.compile(r"(?i)kb\s*-?\s*\d+")  # any digits, so 'KB-３１２' is caught as an ID written wrongly


class Refused(Exception):
    pass


def clean(text):
    """Make free text safe to place in a Markdown table cell or a line of prose."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    text = " ".join(text.split())
    for ch in "\\`*_[]<>|#!~@":
        text = text.replace(ch, "\\" + ch)
    text = re.sub(r"(?i)(?<=[a-z])://", r"\\://", text)
    text = re.sub(r"(?i)\bwww\.", r"www\\.", text)
    return text


def parse_date(text):
    m = DATE_SHAPE.fullmatch(text)
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    except ValueError:
        return None


def show_date(d):
    return d.strftime("%m-%d-%Y")


def working_days_after(start, end, holidays=()):
    """Monday-to-Friday days after start, up to and including end, leaving out stated holidays."""
    n, d = 0, start
    while d < end:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5 and d not in holidays:
            n += 1
    return n


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def split_row(line):
    """Split one Markdown table row into cells; a backslash-escaped pipe stays inside its cell."""
    line = line.strip()
    if len(line) < 2 or not (line.startswith("|") and line.endswith("|")) or line.endswith("\\|"):
        raise Refused(f"not a table row: {line[:60]!r}")
    cells, cur, escaped = [], [], False
    for ch in line[1:-1]:
        if escaped:
            cur.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if escaped:
        cur.append("\\")
    cells.append("".join(cur).strip())
    return cells


def read_snapshot(path):
    name = path.name
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise Refused(f"cannot read {name} ({e.strerror})")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(f"{name} is not UTF-8 text")
    lines = text.split("\n")
    settings = {}
    for line in lines:
        m = re.fullmatch(r"- (Sprint|Sprint goal|Snapshot date|Working days|Aging threshold|WIP limit|Previous snapshot|Data note): (.*)", line.rstrip())
        if m:
            if m.group(1) in settings:
                raise Refused(f"{name} states '{m.group(1)}' twice")
            settings[m.group(1)] = m.group(2).strip()
    for key in ("Sprint", "Sprint goal", "Snapshot date", "Aging threshold", "WIP limit"):
        if not settings.get(key):
            raise Refused(f"{name} must state '- {key}: ...'")
    sm = re.search(r"\(([0-9]{2}-[0-9]{2}-[0-9]{4}) to ([0-9]{2}-[0-9]{2}-[0-9]{4})", settings["Sprint"])
    start = parse_date(sm.group(1)) if sm else None
    end = parse_date(sm.group(2)) if sm else None
    if not start or not end or end < start:
        raise Refused(f"{name}: the Sprint line must give its dates as (MM-DD-YYYY to MM-DD-YYYY)")
    snap = parse_date(settings["Snapshot date"])
    if not snap or not (start <= snap <= end):
        raise Refused(f"{name}: the snapshot date must be a real MM-DD-YYYY date inside the sprint")
    holidays = set()
    wd = settings.get("Working days", "Monday to Friday")
    wm = re.fullmatch(r"Monday to Friday(?:, except ((?:[0-9]{2}-[0-9]{2}-[0-9]{4})(?:(?:,| and) [0-9]{2}-[0-9]{2}-[0-9]{4})*))?(?: \([^()]*\))?", wd)
    if not wm:
        raise Refused(f"{name}: Working days must be 'Monday to Friday', optionally ', except MM-DD-YYYY, ...' and a note in brackets")
    if wm.group(1):
        for x in re.findall(r"[0-9]{2}-[0-9]{2}-[0-9]{4}", wm.group(1)):
            h = parse_date(x)
            if not h or h.weekday() > 4:
                raise Refused(f"{name}: holiday {x} must be a real weekday (Monday to Friday)")
            holidays.add(h)
    first = 1 if start.weekday() < 5 and start not in holidays else 0
    length = working_days_after(start, end, holidays) + first
    stated = re.search(r"([0-9]+) working days", settings["Sprint"])
    if stated and int(stated.group(1)) != length:
        raise Refused(f"{name}: the Sprint line says {stated.group(1)} working days, but its dates give {length}")
    am = re.fullmatch(r"([1-9]|1[0-9]|20) working days?", settings["Aging threshold"])
    if not am:
        raise Refused(f"{name}: the aging threshold must be like '3 working days' (1 to 20)")
    wip = settings["WIP limit"]
    if wip.lower() == "none":
        wip_limit = None
    elif re.fullmatch(r"[1-9]|1[0-9]|20", wip):
        wip_limit = int(wip)
    else:
        raise Refused(f"{name}: the WIP limit must be a whole number from 1 to 20, or none")
    header_at = None
    for n, line in enumerate(lines):
        if line.strip().startswith("| ID |"):
            if header_at is not None:
                raise Refused(f"more than one work-item table in {name}")
            header_at = n
    if header_at is None:
        raise Refused(f"no work-item table (a row starting '| ID |') in {name}")
    if split_row(lines[header_at]) != COLUMNS:
        raise Refused("the table header must be exactly: " + " | ".join(COLUMNS))
    if header_at + 1 >= len(lines) or not re.fullmatch(r"\|(\s*:?-{3,}:?\s*\|)+", lines[header_at + 1].strip()):
        raise Refused("the table header must be followed by a |---| separator row")
    for line in lines[:header_at]:
        if line.strip().startswith("|"):
            raise Refused(f"a table row before the table's header in {name}: {line.strip()[:60]!r}")
    rows = []
    for line in lines[header_at + 2:]:
        if not line.strip():
            break
        if not line.strip().startswith("|"):
            raise Refused(f"text directly after the table in {name}: {line.strip()[:60]!r}")
        cells = split_row(line)
        if len(cells) != len(COLUMNS):
            raise Refused(f"a row in {name} has {len(cells)} cells, expected {len(COLUMNS)}: {line.strip()[:60]!r}")
        rows.append(dict(zip(COLUMNS, cells)))
    for line in lines[header_at + 2 + len(rows):]:
        if line.strip().startswith("|"):
            raise Refused(f"a table row after the table's end in {name} (a blank line splits the table): {line.strip()[:60]!r}")
    if not rows:
        raise Refused(f"the work-item table in {name} has no rows")
    seen = set()
    for row in rows:
        if not ID_SHAPE.fullmatch(row["ID"]):
            raise Refused(f"work item ID not in the form KB-<number> in {name}: {row['ID'][:30]!r}")
        if row["ID"] in seen:
            raise Refused(f"work item {row['ID']} appears twice in {name}")
        seen.add(row["ID"])
    return {"raw": raw, "settings": settings, "start": start, "end": end, "date": snap, "holidays": holidays,
            "first": first, "length": length, "aging": int(am.group(1)), "wip_limit": wip_limit, "rows": rows}


def odd(text):
    """True if the text holds an invisible character or an unusual space that a reader can't see."""
    return any(unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs", "Zs") and ch != " " for ch in text)


def show(text):
    return clean(text) + (" (with an unusual space or invisible character)" if odd(text) else "")


def quoted(text):
    return f"'{clean(text)}'" + (" (with an unusual space or invisible character)" if odd(text) else "")


def name_key(a):
    return " ".join(re.sub(r"[.]", " ", a.lower()).split())


def read_items(snap):
    """Turn rows into items. Every missing or unusable field becomes a gap; nothing is filled in."""
    ids = {r["ID"] for r in snap["rows"]}
    items, gaps = {}, []
    no_owner = "who owns it is unknown; it is not attributed to anyone"
    no_block = "whether it is blocked is unknown; it is not called blocked or unblocked"
    no_deps = "its dependencies are unknown; no dependency risk is reported for it"

    def gap(item_id, field, problem, effect):
        gaps.append({"id": item_id, "field": field, "problem": problem, "effect": effect})

    def id_list(i, text, field, effect):
        parts = [x.strip() for x in text.split(",")]
        if not all(ID_LIKE.fullmatch(x) for x in parts):
            gap(i, field, f"{quoted(text)} is not none or a list of item IDs separated by commas", effect)
        elif not all(ID_SHAPE.fullmatch(x) for x in parts):
            gap(i, field, f"{quoted(text)} looks like item IDs but is not written as KB-<number>, separated by commas", effect)
        elif len(set(parts)) != len(parts):
            gap(i, field, "names the same item twice", effect)
        elif i in parts:
            gap(i, field, "names the item itself", effect)
        elif any(x not in ids for x in parts):
            gap(i, field, f"names {', '.join(x for x in parts if x not in ids)}, which is not in this snapshot", effect)
        else:
            return sorted(parts, key=lambda x: int(x[3:]))
        return None

    for r in snap["rows"]:
        i = r["ID"]
        it = {"id": i, "title": r["Title"], "status": None, "assignee": None, "unassigned": False, "points": None,
              "created": None, "updated": None, "blocked": None, "blockers": [], "deps": None, "loop": False}
        if not clean(r["Title"]):
            gap(i, "Title", "missing", "shown as (no title); the item is still counted")
        st = r["Status"]
        if not st:
            gap(i, "Status", "missing", UNKNOWN_STATUS_EFFECT)
        elif st not in STATUSES:
            gap(i, "Status", f"{quoted(st)} is not a status this report knows (To Do, In Progress, In Review, Done)",
                UNKNOWN_STATUS_EFFECT)
        else:
            it["status"] = st
        a = r["Assignee"]
        if not a:
            gap(i, "Assignee", "missing (an empty cell, not 'unassigned')", no_owner)
        elif a.lower().rstrip(".").strip() == "unassigned":
            it["unassigned"] = True
        elif a.lower().rstrip(".") in PLACEHOLDERS:
            gap(i, "Assignee", f"{quoted(a)} is a placeholder, not a name or 'unassigned'", no_owner)
        elif readable_name(a):
            it["assignee"] = a
        else:
            gap(i, "Assignee", f"{quoted(a)} is not a readable name", no_owner)
        p = r["Points"]
        pts_effect = ("left out of the story-point totals only; its item count still counts" if it["status"]
                      else "none: the item's status is not recognized, so it is not counted at all")
        if not p:
            gap(i, "Points", "missing", pts_effect)
        elif re.fullmatch(r"0|[1-9][0-9]?", p):
            it["points"] = int(p)
        else:
            gap(i, "Points", "not a whole number from 0 to 99", pts_effect)
        c = r["Created"]
        created_effect = "none on this report (Created is shown for reference only)"
        if not c:
            gap(i, "Created", "missing", created_effect)
        elif not parse_date(c):
            gap(i, "Created", "not a real MM-DD-YYYY date", created_effect)
        elif parse_date(c) > snap["date"]:
            gap(i, "Created", f"{c} is after the snapshot date", created_effect)
        else:
            it["created"] = parse_date(c)
        u = r["Updated"]
        aging_effect = ("aging cannot be judged, so it is neither called aging nor called fine" if it["status"] in STARTED
                        else "none: aging is judged only for In Progress and In Review items" if it["status"]
                        else "none: the item's status is not recognized, so it is not counted at all")
        if not u:
            gap(i, "Updated", "missing", aging_effect)
        elif not parse_date(u):
            gap(i, "Updated", "not a real MM-DD-YYYY date", aging_effect)
        elif parse_date(u) > snap["date"]:
            gap(i, "Updated", f"{u} is after the snapshot date", aging_effect)
        elif it["created"] and parse_date(u) < it["created"]:
            gap(i, "Updated", f"{u} is before the item was created ({c})", aging_effect)
        else:
            it["updated"] = parse_date(u)
        b = r["Blocked by"]
        bl = b.lower().rstrip(".").strip()
        if not clean(b):  # empty, or only invisible characters
            gap(i, "Blocked by", "missing", no_block)
        elif bl == "none":
            it["blocked"] = ""
        elif bl in PLACEHOLDERS or bl in NEGATIONS or says_not_blocked(bl):
            gap(i, "Blocked by", f"{quoted(b)} is not none, an item ID or a recorded reason", no_block)
        # text that is only item IDs and joining words is a list of links; any other words make it a recorded reason
        elif not re.sub(r"(?i)\b(and|or)\b|[,;&/+.\s]", "", ID_LIKE.sub("", b)):
            got = id_list(i, b.rstrip(".").strip(), "Blocked by", no_block)
            if got:
                it["blocked"], it["blockers"] = ", ".join(got), got
        else:
            it["blocked"] = b
        d = r["Depends on"]
        if not d:
            gap(i, "Depends on", "missing", no_deps)
        elif d.lower().rstrip(".").strip() == "none":
            it["deps"] = []
        else:
            it["deps"] = id_list(i, d.rstrip(".").strip(), "Depends on", no_deps)
        if it["status"] == "Done" and it["blocked"]:
            gap(i, "Blocked by", f"records a blocker ({clean(it['blocked'])}) on an item that is Done; the field is probably out of date",
                "not counted as blocked")
            it["blocked"], it["blockers"] = None, []
        items[i] = it
    # the same person written two ways would split their work in progress: flag it, don't merge it
    spellings = {}
    for it in items.values():
        if it["assignee"]:
            spellings.setdefault(name_key(it["assignee"]), []).append(it["assignee"])
    for key, names in spellings.items():
        if len(set(names)) > 1:
            main = sorted(set(names), key=lambda x: (-names.count(x), x))[0]
            for it in items.values():
                if it["assignee"] and name_key(it["assignee"]) == key and it["assignee"] != main:
                    gap(it["id"], "Assignee", f"{quoted(it['assignee'])} looks like {clean(main)} spelled differently",
                        "not counted against anyone's work in progress until the spelling is fixed")
                    it["assignee"], it["looks_like"] = None, main
    for i, it in items.items():
        done_blockers = [b for b in it["blockers"] if items[b]["status"] == "Done"]
        if done_blockers and it["status"] != "Done":
            still = [b for b in it["blockers"] if b not in done_blockers]
            gap(i, "Blocked by", f"names {', '.join(done_blockers)}, which {'is' if len(done_blockers) == 1 else 'are'} Done; "
                "the blocker is probably out of date",
                f"blocked only by {', '.join(still)}" if still else "not counted as blocked; someone should confirm and clear the field")
            it["blockers"] = still
            it["blocked"] = ", ".join(still)  # "" when every named blocker is Done: not blocked, and the gap says why
            it["cleared"] = True
        if it["status"] == "Done" and it["deps"]:
            open_deps = [y for y in it["deps"] if items[y]["status"] != "Done"]
            if open_deps:
                gap(i, "Depends on", f"the item is Done, but it depends on {', '.join(open_deps)}, which "
                    f"{'is' if len(open_deps) == 1 else 'are'} not Done; one of the records is probably out of date",
                    "no effect on the counts; listed for a person to check")
    # a loop in the recorded links can't be ordered or reasoned about: report it, don't guess
    # a Done item waits on nothing (its stale links are already gaps), so it can't close a loop
    links = {i: [] if it["status"] == "Done" else (it["deps"] or []) + it["blockers"] for i, it in items.items()}
    in_loop = set()
    for start in items:
        stack, seen = [start], set()
        while stack:
            node = stack.pop()
            for nxt in links.get(node, []):
                if nxt == start:
                    in_loop.add(start)
                elif nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
    for i in sorted(in_loop, key=lambda x: int(x[3:])):
        gap(i, "Depends on / Blocked by", "part of a loop of items that wait on each other",
            "no dependency risk is reported from it; items that wait on it are reported as at risk")
        items[i]["loop"] = True
    return items, gaps


def num(i):
    return int(i[3:])


def analyse(snap):
    items, gaps = read_items(snap)
    known = [it for it in items.values() if it["status"]]
    by_status = {s: sorted((it["id"] for it in known if it["status"] == s), key=num) for s in STATUSES}
    pts_items = [it for it in known if it["points"] is not None]
    pts_missing = sorted((it["id"] for it in known if it["points"] is None), key=num)
    pts_by_status = {s: sum(it["points"] for it in pts_items if it["status"] == s) for s in STATUSES}
    aging, aging_unjudged = [], []
    for it in known:
        if it["status"] not in STARTED:
            continue
        if it["updated"] is None:
            aging_unjudged.append(it["id"])
            continue
        days = working_days_after(it["updated"], snap["date"], snap["holidays"])
        it["idle"] = days
        if days > snap["aging"]:
            aging.append(it["id"])
    aging.sort(key=lambda i: (-items[i]["idle"], num(i)))
    aging_unjudged.sort(key=num)
    blocked = sorted((it["id"] for it in known if it["status"] != "Done" and it["blocked"]), key=num)
    blocked_unknown = sorted((it["id"] for it in known if it["status"] != "Done" and it["blocked"] is None), key=num)
    title_word = sorted((it["id"] for it in known if re.search(r"(?i)block", it["title"]) and it["blocked"] == "" and not it.get("cleared")), key=num)
    wip, wip_unknown, wip_nobody = {}, [], []
    for it in known:
        if it["status"] in STARTED:
            if it["assignee"]:
                wip.setdefault(it["assignee"], []).append(it["id"])
            elif it["unassigned"]:
                wip_nobody.append(it["id"])
            else:
                wip_unknown.append(it["id"])
    people = sorted(set(it["assignee"] for it in known if it["assignee"]))
    wip = {p: sorted(wip.get(p, []), key=num) for p in people}
    over = [p for p in people if snap["wip_limit"] is not None and len(wip[p]) > snap["wip_limit"]]

    def waits_on(x):
        it = items[x]
        if it["loop"]:
            return []
        out = [(y, "depends on") for y in (it["deps"] or [])]
        out += [(y, "is blocked by") for y in it["blockers"] if y not in (it["deps"] or [])]
        return out

    def own_reasons(y):
        it = items[y]
        if it["status"] is None:
            return [f"{y}'s status is missing or not recognized"]
        if it["status"] == "Done":
            return []
        why = [f"{y} is part of a loop of items that wait on each other"] if it["loop"] else []
        if it["status"] == "To Do":
            why.append(f"{y} is not started (To Do)")
        if it["unassigned"]:
            why.append(f"{y} has no owner (unassigned)")
        elif not it["assignee"]:
            why.append(f"{y}'s owner is unknown (see Gaps)")
        if it["blocked"]:
            why.append(f"{y} is blocked ({clean(it['blocked'])})")
        elif it["blocked"] is None:
            why.append(f"whether {y} is blocked is unknown (see Gaps)")
        if y in aging:
            why.append(f"{y} has had no update in {it['idle']} working days")
        elif it["status"] in STARTED and it["updated"] is None:
            why.append(f"{y}'s last update is missing or unusable (see Gaps)")
        return why

    # an item is at risk for its own recorded reasons, or because it waits on an item at risk
    at_risk = {y for y in items if own_reasons(y)}
    changed = True
    while changed:
        changed = False
        for x, it in items.items():
            if x not in at_risk and it["status"] != "Done" and any(y in at_risk for y, _ in waits_on(x)):
                at_risk.add(x)
                changed = True

    def risk_reasons(y):
        why = own_reasons(y)
        if items[y]["status"] not in (None, "Done"):
            why += [f"{y} itself waits on {z}, which is at risk" for z, _ in waits_on(y) if z in at_risk]
        return why

    risks = []
    for it in sorted(known, key=lambda x: num(x["id"])):
        if it["status"] == "Done":
            continue
        for y, rel in waits_on(it["id"]):
            why = risk_reasons(y)
            if why:
                risks.append({"from": it["id"], "to": y, "rel": rel, "why": why})
    edges = {}
    for r in risks:
        edges.setdefault(r["from"], []).append(r["to"])
    # for each item nothing else waits on, its longest chain of risky links (ties: lower IDs first)
    best = {}

    def longest(x):
        # worked out without recursion, so a very long chain can't overflow the stack
        stack = [x]
        while stack:
            y = stack[-1]
            todo = [z for z in edges.get(y, []) if z not in best]
            if todo:
                stack.extend(todo)
                continue
            stack.pop()
            if y not in best:
                options = [[y] + best[z] for z in sorted(edges.get(y, []), key=num)]
                best[y] = max(options, key=len) if options else [y]
        return best[x]
    targets_of_risk = {r["to"] for r in risks}
    chains = [c for c in (longest(x) for x in sorted(edges, key=num) if x not in targets_of_risk) if len(c) >= 3]
    gap_ids = sorted({g["id"] for g in gaps}, key=num)
    return {"items": items, "gaps": gaps, "gap_ids": gap_ids, "known": known, "by_status": by_status,
            "pts_items": pts_items, "pts_missing": pts_missing, "pts_by_status": pts_by_status,
            "aging": aging, "aging_unjudged": aging_unjudged, "blocked": blocked, "blocked_unknown": blocked_unknown,
            "title_word": title_word, "wip": wip, "wip_unknown": sorted(wip_unknown, key=num),
            "wip_nobody": sorted(wip_nobody, key=num), "over": over, "risks": risks, "chains": chains}


def ids(seq):
    return ", ".join(seq) if seq else "none"


def label(items, i):
    return f"{i} {clean(items[i]['title']) or '(no title)'}"


def build(snapshot_path):
    snap = read_snapshot(snapshot_path)
    a = analyse(snap)
    items = a["items"]
    prev = None
    prev_name = snap["settings"].get("Previous snapshot")
    if prev_name:
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,120}\.md", prev_name) or prev_name == snapshot_path.name:
            raise Refused("the previous snapshot must be another .md file name in the same folder")
        prev_path = snapshot_path.parent / prev_name
        if prev_path.is_symlink() or not prev_path.is_file():
            raise Refused(f"the previous snapshot {prev_name} is not a regular file in the same folder")
        prev = read_snapshot(prev_path)
        if prev["settings"]["Sprint"] != snap["settings"]["Sprint"]:
            raise Refused(f"the previous snapshot {prev_name} is for a different sprint")
        if prev["date"] >= snap["date"]:
            raise Refused(f"the previous snapshot {prev_name} is not from an earlier date")
    day = working_days_after(snap["start"], snap["date"], snap["holidays"]) + snap["first"]
    days = snap["length"]
    known_n = len(a["known"])
    done = a["by_status"]["Done"]
    pts_total = sum(a["pts_by_status"].values())
    limit = snap["wip_limit"]
    out = []
    out.append(f"# Sprint health: {clean(snap['settings']['Sprint'])}")
    out.append("")
    over_txt = (f"{plural(len(a['over']), 'person', 'people')} over the work-in-progress limit of {limit}"
                if limit is not None else "no work-in-progress limit set")
    uncounted = len(snap["rows"]) - known_n
    out.append(f"**Summary:** Day {day} of {days} ({show_date(snap['date'])}): {len(done)} of {known_n} items done "
               + f"({a['pts_by_status']['Done']} of {pts_total} story points"
               + (f"; {len(snap['rows'])} items in the snapshot, {uncounted} with a missing or unrecognized status not counted, see Gaps"
                  if uncounted else "")
               + "); "
               f"{plural(len(a['aging']), 'item', 'items')} aging; {plural(len(a['blocked']), 'item', 'items')} blocked; "
               f"{over_txt}; {plural(len(a['risks']), 'dependency risk', 'dependency risks')}; "
               f"{plural(len(a['gap_ids']), 'item', 'items')} with gaps in the data.")
    out.append("")
    out.append(f"- Sprint goal: {clean(snap['settings']['Sprint goal'])}")
    out.append(f"- Snapshot date: {show_date(snap['date'])} (day {day} of {days} working days). Working days are Monday to Friday"
               + (f", except {', '.join(show_date(h) for h in sorted(snap['holidays']))}" if snap["holidays"] else "") + ".")
    out.append(f"- Aging threshold: {plural(snap['aging'], 'working day', 'working days')}. An item In Progress or In Review is aging "
               f"when its last update is more than {plural(snap['aging'], 'working day', 'working days')} before the snapshot date.")
    out.append(f"- Work-in-progress limit: {limit} per person; In Progress and In Review items count." if limit is not None
               else "- Work-in-progress limit: none set; the counts are shown without a limit.")
    out.append("- Every number below comes from a recorded field and lists the items it counts. "
               "A missing or unusable field is listed under Gaps and is never estimated. Titles are never used to decide anything.")
    if snap["settings"].get("Data note"):
        out.append(f"- Data note: {clean(snap['settings']['Data note'])}")
    src = f"`{snapshot_path.name}` (first 16 hex characters of its sha256: {hashlib.sha256(snap['raw']).hexdigest()[:16]})"
    if prev:
        src += f" and the previous snapshot `{prev_name}` ({hashlib.sha256(prev['raw']).hexdigest()[:16]})"
    out.append(f"- Source: {src}, built by `participant/tools/sprint-health.py`.")
    out.append("")

    unknown = sorted((g["id"] for g in a["gaps"] if g["field"] == "Status"), key=num)
    out.append("## 1. Progress (from Status)")
    out.append("")
    out.append(f"{len(done)} of {known_n} items with a recognized status are Done. "
               f"Story points: {a['pts_by_status']['Done']} of {pts_total} done"
               + (f". {ids(a['pts_missing'])} {'has' if len(a['pts_missing']) == 1 else 'have'} no usable estimate, so "
                  f"{'it is' if len(a['pts_missing']) == 1 else 'they are'} left out of the points" if a["pts_missing"] else "")
               + "."
               + (f" {ids(unknown)}'s status is missing or not recognized, so {'it is' if len(unknown) == 1 else 'they are'} not counted at all."
                  if unknown else ""))
    out.append("")
    out.append("| Status | Items | Story points | Items counted |")
    out.append("|---|---|---|---|")
    for s in STATUSES:
        out.append(f"| {s} | {len(a['by_status'][s])} | {a['pts_by_status'][s]} | {ids(a['by_status'][s])} |")
    out.append(f"| Total | {known_n} | {pts_total} | |")
    out.append("")

    out.append(f"## 2. Aging work (from Status and Updated; threshold {plural(snap['aging'], 'working day', 'working days')})")
    out.append("")
    if a["aging"]:
        for i in a["aging"]:
            it = items[i]
            who = it["assignee"] or ("unassigned" if it["unassigned"] else "owner unknown, see Gaps")
            out.append(f"- {label(items, i)} ({it['status']}, {clean(who)}): last updated {show_date(it['updated'])}, "
                       f"{plural(it['idle'], 'working day', 'working days')} before {show_date(snap['date'])}.")
    else:
        out.append("- None.")
    if a["aging_unjudged"]:
        out.append("")
        out.append(f"Not judged, because Updated is missing or unusable (see Gaps): {ids(a['aging_unjudged'])}.")
    out.append("")

    out.append("## 3. Blocked work (from Blocked by)")
    out.append("")
    if a["blocked"]:
        for i in a["blocked"]:
            b = items[i]["blocked"]
            what = ", ".join(label(items, x) for x in items[i]["blockers"]) if items[i]["blockers"] else clean(b)
            out.append(f"- {label(items, i)} ({items[i]['status']}): Blocked by records {what}.")
    else:
        out.append("- None.")
    notes = []
    if a["blocked_unknown"]:
        notes.append(f"Not judged, because Blocked by is missing or unusable (see Gaps): {ids(a['blocked_unknown'])}.")
    if a["title_word"]:
        notes.append(f"Not counted from titles: {ids(a['title_word'])} "
                     f"{'has' if len(a['title_word']) == 1 else 'have'} a title mentioning blocking, "
                     f"but Blocked by records none, so {'it is' if len(a['title_word']) == 1 else 'they are'} not blocked.")
    for n in notes:
        out.append("")
        out.append(n)
    out.append("")

    out.append("## 4. Work in progress per person (from Status and Assignee)")
    out.append("")
    out.append(f"Limit: {limit} per person. In Progress and In Review count; To Do and Done do not." if limit is not None
               else "Limit: none set. In Progress and In Review count; To Do and Done do not.")
    out.append("")
    out.append("| Person | In progress | Items counted | Over the limit? |")
    out.append("|---|---|---|---|")
    for p in a["wip"]:
        maybe = sorted((it["id"] for it in a["items"].values() if it.get("looks_like") == p and it["status"] in STARTED), key=num)
        flag = "n/a (no limit set)" if limit is None else "yes" if p in a["over"] else \
            (f"not judged: {ids(maybe)} may also be theirs (see Gaps), which would put them over"
             if len(a["wip"][p]) + len(maybe) > limit else "no")
        out.append(f"| {clean(p)} | {len(a['wip'][p])} | {ids(a['wip'][p])} | {flag} |")
    if a["wip_nobody"]:
        out.append(f"| unassigned | {len(a['wip_nobody'])} | {ids(a['wip_nobody'])} | started with nobody recorded as owner |")
    out.append("")
    if a["wip_unknown"]:
        out.append(f"Not counted against anyone, because Assignee is missing or unusable (see Gaps): {ids(a['wip_unknown'])}.")
        out.append("")

    out.append("## 5. Dependency risks (from Depends on, Blocked by, Status, Assignee and Updated)")
    out.append("")
    out.append("A link is a risk when the item waited on is not Done and its record shows a reason it may not arrive in time, "
               "or is missing a field needed to tell.")
    out.append("")
    if a["risks"]:
        for r in a["risks"]:
            f, t = r["from"], r["to"]
            out.append(f"- {f} {r['rel']} {t}: {label(items, f)} ({items[f]['status']}) waits on {label(items, t)}, and "
                       + "; ".join(r["why"]) + f". So {f} cannot finish until {t} is Done.")
    else:
        out.append("- None.")
    out.append("")
    out.append("### Chains of more than two items")
    out.append("")
    out.append("For each item that nothing else waits on, the longest chain of the risky links above that starts there "
               "(if two are equally long, the one through lower IDs).")
    out.append("")
    if a["chains"]:
        for c in a["chains"]:
            out.append(f"- {' → '.join(c)}: a delay at {c[-1]} holds up " + ", which holds up ".join(reversed(c[:-1])) + ".")
    else:
        out.append("- None.")
    out.append("")

    out.append("## 6. Gaps (missing or unusable fields; nothing here is estimated)")
    out.append("")
    if a["gaps"]:
        out.append("| Item | Field | Problem | What the report does instead |")
        out.append("|---|---|---|---|")
        for g in sorted(a["gaps"], key=lambda g: (num(g["id"]), COLUMNS.index(g["field"]) if g["field"] in COLUMNS else 99)):
            out.append(f"| {label(items, g['id'])} | {g['field']} | {g['problem']} | {g['effect']} |")
    else:
        out.append("- None.")
    out.append("")

    if prev:
        out.extend(changes(prev, snap, a))
    return "\n".join(out)


def show_cell(v):
    return show(v) if v else "(missing)"


def changes(prev, snap, a):
    out = [f"## 7. What changed since {show_date(prev['date'])}", ""]
    p_rows = {r["ID"]: r for r in prev["rows"]}
    c_rows = {r["ID"]: r for r in snap["rows"]}
    pa = analyse(prev)
    lines = []
    for i in sorted(set(c_rows) - set(p_rows), key=num):
        lines.append(f"- {i} {clean(c_rows[i]['Title']) or '(no title)'}: added (not in the previous snapshot).")
    for i in sorted(set(p_rows) - set(c_rows), key=num):
        lines.append(f"- {i} {clean(p_rows[i]['Title']) or '(no title)'}: removed (in the previous snapshot, not in this one).")
    only_updated = []
    for i in sorted(set(c_rows) & set(p_rows), key=num):
        diffs = [f"{k} {show_cell(p_rows[i][k])} → {show_cell(c_rows[i][k])}" for k in COMPARED if p_rows[i][k] != c_rows[i][k]]
        if p_rows[i]["Title"] != c_rows[i]["Title"]:
            diffs.append("Title changed")
        if diffs:
            text = "; ".join(diffs)
            lines.append(f"- {i} {clean(c_rows[i]['Title']) or '(no title)'}: {text}" + ("" if text.endswith(".") else "."))
        elif p_rows[i]["Updated"] != c_rows[i]["Updated"]:
            only_updated.append(i)
    out.extend(lines or ["- No recorded field changed."])
    if only_updated:
        out.append("")
        out.append(f"Only the Updated date changed: {ids(only_updated)}.")
    out.append("")

    def delta(name, before, after, unjudged):
        # an item that can no longer be judged has not stopped aging or being blocked: say so separately
        new = sorted(set(after) - set(before), key=num)
        gone = sorted(set(before) - set(after) - set(unjudged), key=num)
        lost = sorted(set(before) & set(unjudged), key=num)
        return (f"- {name}: {len(before)} → {len(after)}; new: {ids(new)}; no longer: {ids(gone)}"
                + (f"; now not judged (see Gaps): {ids(lost)}" if lost else "") + ".")

    out.append("Findings compared:")
    out.append("")
    if prev["aging"] != snap["aging"]:
        out.append(f"- Note: the aging threshold changed from {prev['aging']} to {snap['aging']} working days, "
                   "so the aging lists below were not judged the same way.")
    if prev["wip_limit"] != snap["wip_limit"]:
        def lim(v):
            return str(v) if v is not None else "none set"
        out.append(f"- Note: the work-in-progress limit changed from {lim(prev['wip_limit'])} to {lim(snap['wip_limit'])}.")
    out.append(f"- Done: {len(pa['by_status']['Done'])} of {len(pa['known'])} → {len(a['by_status']['Done'])} of {len(a['known'])}; "
               f"newly Done: {ids(sorted(set(a['by_status']['Done']) - set(pa['by_status']['Done']), key=num))}.")
    no_status = [i for i, it in a["items"].items() if it["status"] is None]
    out.append(delta("Aging", pa["aging"], a["aging"], a["aging_unjudged"] + no_status))
    out.append(delta("Blocked", pa["blocked"], a["blocked"], a["blocked_unknown"] + no_status))
    pr = {f"{r['from']}→{r['to']}" for r in pa["risks"]}
    cr = {f"{r['from']}→{r['to']}" for r in a["risks"]}
    key = lambda s: (num(s.split("→")[0]), num(s.split("→")[1]))
    out.append(f"- Dependency risks: {len(pr)} → {len(cr)}; new: {ids(sorted(cr - pr, key=key))}; no longer: {ids(sorted(pr - cr, key=key))}.")
    now = ids([clean(p) for p in a["over"]]) if snap["wip_limit"] is not None else "no limit set"
    before = ids([clean(p) for p in pa["over"]]) if prev["wip_limit"] is not None else "no limit was set"
    out.append(f"- Over the work-in-progress limit now: {now} (before: {before}).")
    out.append("")
    return out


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
    body, lines, i = [], md.split("\n"), 0
    title = ""
    while i < len(lines):
        line = lines[i]
        if line.startswith("# "):
            title = line[2:]
            body.append(f"<h1>{inline_html(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{inline_html(line[3:])}</h2>")
        elif line.startswith("### "):
            body.append(f"<h3>{inline_html(line[4:])}</h3>")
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
            "<style>body{font-family:system-ui,sans-serif;max-width:64em;margin:2em auto;padding:0 1em;line-height:1.45;color:#1f1f1f}"
            "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:.35em .5em;text-align:left;vertical-align:top}"
            "th{background:#f3f1ea}code{font-family:Menlo,monospace}h2{margin-top:1.6em}</style></head><body>\n"
            + "\n".join(body) + "\n<p><em>Generated from sprint-health.md; edit the snapshot and rerun the tool instead of editing this page.</em></p>\n</body></html>\n")


def write_whole(path, text):
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=str(SCRUM), help="folder holding sprint-snapshot.md; the report is written there")
    ap.add_argument("--stdout", action="store_true", help="print sprint-health.md instead of writing files")
    args = ap.parse_args()
    folder = Path(args.dir).resolve()
    try:
        md = build(folder / "sprint-snapshot.md")
        page = to_html(md)
    except Refused as e:
        print(f"REFUSED: {e}. Nothing written.", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"REFUSED: could not read the input ({e.strerror}). Nothing written.", file=sys.stderr)
        return 2
    if args.stdout:
        sys.stdout.write(md)
        return 0
    try:
        write_whole(folder / "sprint-health.md", md)
        write_whole(folder / "sprint-health.html", page)
    except OSError as e:
        print(f"REFUSED: could not write the report ({e.strerror}: {Path(e.filename or '?').name}).", file=sys.stderr)
        return 2
    print(f"written: sprint-health.md ({md.count(chr(10))} lines) and sprint-health.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
