#!/usr/bin/env python3
"""Check a sprint health report against its snapshot, independently of the tool that wrote it.

This checker has its own reader for sprint-snapshot.md (and the previous snapshot it names), its own
copy of the rules, and its own way of writing out what each section of the report must say. It then
compares sprint-health.md with that, line by line, section by section: a missing, extra, reordered
or changed line fails the section it is in. One result per acceptance criterion (AC1-AC7), plus the
header and summary and the "what changed" stretch section. AC7 also regenerates the report with the
generator and compares bytes.
Exit 0 = every check passed, 1 = a check failed, 2 = could not run.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRUM = ROOT / "participant" / "context" / "scrum"
GENERATOR = ROOT / "participant" / "tools" / "sprint-health.py"
STATUSES = ["To Do", "In Progress", "In Review", "Done"]
STARTED = ("In Progress", "In Review")
FIELDS = ["ID", "Title", "Status", "Assignee", "Points", "Created", "Updated", "Blocked by", "Depends on"]
GOOD_ID = re.compile(r"KB-[1-9][0-9]{0,5}")
ANY_ID = re.compile(r"(?i)kb\s*-?\s*\d+")
NOT_A_VALUE = {"tbd", "tba", "n/a", "na", "none", "unknown", "?", "-", "--", "nobody", "yes", "no", "null"}
SAYS_NO_BLOCKER = {"no blocker", "no blockers", "not blocked", "nothing", "nil", "n.a"}
DATE = r"[0-9]{2}-[0-9]{2}-[0-9]{4}"


def block_is_over(low):
    w = re.findall(r"\w+", low)
    if w and (w[0] in ("none", "unblocked", "resolved", "cleared") or w[:2] in (["not", "blocked"], ["no", "blocker"], ["no", "blockers"])
              or w[:3] == ["no", "longer", "blocked"]):
        return True
    rest = [x for x in w if x not in ("yet", "now", "on") and not x.isdigit()]
    return rest in (["unblocked"], ["no", "longer", "blocked"], ["resolved"], ["cleared"], ["nothing"])


class CannotRun(Exception):
    pass


# ---------- reading ----------

def to_date(text):
    if not re.fullmatch(DATE, text):
        return None
    try:
        return dt.date(int(text[6:]), int(text[:2]), int(text[3:5]))
    except ValueError:
        return None


def mdy(d):
    return f"{d.month:02d}-{d.day:02d}-{d.year}"


def weekdays_between(a, b, off):
    """Working days after a, up to and including b."""
    return sum(1 for k in range(1, (b - a).days + 1)
               if (a + dt.timedelta(days=k)).weekday() < 5 and (a + dt.timedelta(days=k)) not in off)


def row_cells(line):
    body = line.strip()[1:-1]
    out, cur, k = [], "", 0
    while k < len(body):
        if body[k] == "\\" and k + 1 < len(body):
            cur += body[k + 1]
            k += 2
            continue
        if body[k] == "\\":
            cur += "\\"
        elif body[k] == "|":
            out.append(cur.strip())
            cur = ""
        else:
            cur += body[k]
        k += 1
    out.append(cur.strip())
    return out


def read(path):
    raw = path.read_bytes()
    lines = raw.decode("utf-8").split("\n")
    meta = {}
    for line in lines:
        m = re.fullmatch(r"- (Sprint|Sprint goal|Snapshot date|Working days|Aging threshold|WIP limit|Previous snapshot|Data note): (.*)",
                         line.rstrip())
        if m:
            meta[m.group(1)] = m.group(2).strip()
    dates = re.search(rf"\(({DATE}) to ({DATE})", meta["Sprint"])
    start, end, on = to_date(dates.group(1)), to_date(dates.group(2)), to_date(meta["Snapshot date"])
    off = set()
    wd = re.sub(r" \([^()]*\)$", "", meta.get("Working days", ""))  # a note in brackets at the end is only a note
    if wd.startswith("Monday to Friday, except "):
        off = {to_date(x) for x in re.findall(DATE, wd)}
    head = [k for k, l in enumerate(lines) if l.strip().startswith("| ID |")][0]
    rows = []
    for l in lines[head + 2:]:
        if not l.strip():
            break
        rows.append(dict(zip(FIELDS, row_cells(l))))
    lim = meta["WIP limit"]
    first = 1 if start.weekday() < 5 and start not in off else 0
    return {"raw": raw, "meta": meta, "start": start, "end": end, "on": on, "off": off, "first": first,
            "aging": int(meta["Aging threshold"].split()[0]), "limit": None if lim.lower() == "none" else int(lim),
            "rows": rows, "previous": meta.get("Previous snapshot")}


# ---------- text, the way the report writes it ----------

def esc(text):
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    text = " ".join(text.split())
    out = "".join("\\" + c if c in "\\`*_[]<>|#!~@" else c for c in text)
    out = re.sub(r"(?i)(?<=[a-z])://", r"\\://", out)
    return re.sub(r"(?i)\bwww\.", r"www\\.", out)


def hidden(text):
    return any(unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Zs") and c != " " for c in text)


def note(text):
    return " (with an unusual space or invisible character)" if hidden(text) else ""


def q(text):
    return f"'{esc(text)}'" + note(text)


def count(k, one, many):
    return f"{k} {one if k == 1 else many}"


def joined(seq):
    return ", ".join(seq) if seq else "none"


def key(i):
    return int(i[3:])


# ---------- the rules, worked out again ----------

def work_out(s):
    rows = {r["ID"]: r for r in s["rows"]}
    order = list(rows)
    gaps = []
    it = {i: {"status": None, "who": None, "nobody": False, "pts": None, "made": None, "upd": None,
              "blk": None, "blockers": [], "deps": None, "loop": False} for i in order}
    who_unknown = "who owns it is unknown; it is not attributed to anyone"
    blk_unknown = "whether it is blocked is unknown; it is not called blocked or unblocked"
    deps_unknown = "its dependencies are unknown; no dependency risk is reported for it"

    def ids_in(i, text, field, effect):
        parts = [x.strip() for x in text.split(",")]
        if any(not ANY_ID.fullmatch(x) for x in parts):
            gaps.append((i, field, f"{q(text)} is not none or a list of item IDs separated by commas", effect))
        elif any(not GOOD_ID.fullmatch(x) for x in parts):
            gaps.append((i, field, f"{q(text)} looks like item IDs but is not written as KB-<number>, separated by commas", effect))
        elif len(parts) != len(set(parts)):
            gaps.append((i, field, "names the same item twice", effect))
        elif i in parts:
            gaps.append((i, field, "names the item itself", effect))
        elif any(x not in rows for x in parts):
            gaps.append((i, field, f"names {', '.join(x for x in parts if x not in rows)}, which is not in this snapshot", effect))
        else:
            return sorted(parts, key=key)
        return None

    for i in order:
        r, x = rows[i], it[i]
        if not esc(r["Title"]):
            gaps.append((i, "Title", "missing", "shown as (no title); the item is still counted"))
        if not r["Status"]:
            gaps.append((i, "Status", "missing", ("not counted in progress, aging, blocked work or work in progress, and no dependency risk is reported from it; "
                         "items that wait on it are reported as at risk")))
        elif r["Status"] not in STATUSES:
            gaps.append((i, "Status", f"{q(r['Status'])} is not a status this report knows (To Do, In Progress, In Review, Done)",
                         ("not counted in progress, aging, blocked work or work in progress, and no dependency risk is reported from it; "
                         "items that wait on it are reported as at risk")))
        else:
            x["status"] = r["Status"]
        a = r["Assignee"]
        if not a:
            gaps.append((i, "Assignee", "missing (an empty cell, not 'unassigned')", who_unknown))
        elif a.lower().rstrip(".").strip() == "unassigned":
            x["nobody"] = True
        elif a.lower().rstrip(".") in NOT_A_VALUE:
            gaps.append((i, "Assignee", f"{q(a)} is a placeholder, not a name or 'unassigned'", who_unknown))
        elif a[0].isalpha() and len(a) <= 41 and all(c.isalpha() or c in " .'-" for c in a):
            x["who"] = a
        else:
            gaps.append((i, "Assignee", f"{q(a)} is not a readable name", who_unknown))
        pe = ("left out of the story-point totals only; its item count still counts" if x["status"]
              else "none: the item's status is not recognized, so it is not counted at all")
        if not r["Points"]:
            gaps.append((i, "Points", "missing", pe))
        elif re.fullmatch(r"0|[1-9][0-9]?", r["Points"]):
            x["pts"] = int(r["Points"])
        else:
            gaps.append((i, "Points", "not a whole number from 0 to 99", pe))
        c = r["Created"]
        if not c:
            gaps.append((i, "Created", "missing", "none on this report (Created is shown for reference only)"))
        elif not to_date(c):
            gaps.append((i, "Created", "not a real MM-DD-YYYY date", "none on this report (Created is shown for reference only)"))
        elif to_date(c) > s["on"]:
            gaps.append((i, "Created", f"{c} is after the snapshot date", "none on this report (Created is shown for reference only)"))
        else:
            x["made"] = to_date(c)
        u, why = r["Updated"], None
        if not u:
            why = "missing"
        elif not to_date(u):
            why = "not a real MM-DD-YYYY date"
        elif to_date(u) > s["on"]:
            why = f"{u} is after the snapshot date"
        elif x["made"] and to_date(u) < x["made"]:
            why = f"{u} is before the item was created ({c})"
        if why:
            gaps.append((i, "Updated", why, "aging cannot be judged, so it is neither called aging nor called fine"
                         if x["status"] in STARTED else "none: aging is judged only for In Progress and In Review items"
                         if x["status"] else "none: the item's status is not recognized, so it is not counted at all"))
        else:
            x["upd"] = to_date(u)
        b = r["Blocked by"]
        low = b.lower().rstrip(".").strip()
        if not esc(b):
            gaps.append((i, "Blocked by", "missing", blk_unknown))
        elif low == "none":
            x["blk"] = ""
        elif low in NOT_A_VALUE or low in SAYS_NO_BLOCKER or block_is_over(low):
            gaps.append((i, "Blocked by", f"{q(b)} is not none, an item ID or a recorded reason", blk_unknown))
        elif not re.sub(r"(?i)\band\b|\bor\b|[\s,;&/+.]", "", ANY_ID.sub("", b)):
            # nothing but IDs and joining words: a list of links (anything more is a written reason)
            got = ids_in(i, b.rstrip(".").strip(), "Blocked by", blk_unknown)
            if got:
                x["blk"], x["blockers"] = ", ".join(got), got
        else:
            x["blk"] = b
        d = r["Depends on"]
        if not d:
            gaps.append((i, "Depends on", "missing", deps_unknown))
        elif d.lower().rstrip(".").strip() == "none":
            x["deps"] = []
        else:
            x["deps"] = ids_in(i, d.rstrip(".").strip(), "Depends on", deps_unknown)
        if x["status"] == "Done" and x["blk"]:
            gaps.append((i, "Blocked by", f"records a blocker ({esc(x['blk'])}) on an item that is Done; the field is probably out of date",
                         "not counted as blocked"))
            x["blk"], x["blockers"] = None, []
    # spellings of one person
    groups = {}
    for i in order:
        if it[i]["who"]:
            groups.setdefault(" ".join(it[i]["who"].lower().replace(".", " ").split()), []).append(it[i]["who"])
    for g, names in groups.items():
        if len(set(names)) > 1:
            main = min(set(names), key=lambda nm: (-names.count(nm), nm))
            for i in order:
                w = it[i]["who"]
                if w and " ".join(w.lower().replace(".", " ").split()) == g and w != main:
                    gaps.append((i, "Assignee", f"{q(w)} looks like {esc(main)} spelled differently",
                                 "not counted against anyone's work in progress until the spelling is fixed"))
                    it[i]["who"], it[i]["alias_of"] = None, main
    for i in order:
        x = it[i]
        done_b = [b for b in x["blockers"] if it[b]["status"] == "Done"]
        if done_b and x["status"] != "Done":
            open_b = [b for b in x["blockers"] if b not in done_b]
            gaps.append((i, "Blocked by", f"names {', '.join(done_b)}, which {'is' if len(done_b) == 1 else 'are'} Done; "
                         "the blocker is probably out of date",
                         f"blocked only by {', '.join(open_b)}" if open_b else "not counted as blocked; someone should confirm and clear the field"))
            x["blockers"] = open_b
            x["blk"] = ", ".join(open_b)
            x["was_cleared"] = True
        if x["status"] == "Done" and x["deps"]:
            still = [y for y in x["deps"] if it[y]["status"] != "Done"]
            if still:
                gaps.append((i, "Depends on", f"the item is Done, but it depends on {', '.join(still)}, which "
                             f"{'is' if len(still) == 1 else 'are'} not Done; one of the records is probably out of date",
                             "no effect on the counts; listed for a person to check"))
    nxt = {i: [] if it[i]["status"] == "Done" else (it[i]["deps"] or []) + it[i]["blockers"] for i in order}

    def reach(a, target):
        seen, todo = set(), list(nxt[a])
        while todo:
            y = todo.pop()
            if y == target:
                return True
            if y not in seen:
                seen.add(y)
                todo.extend(nxt[y])
        return False
    for i in sorted(order, key=key):
        if reach(i, i):
            gaps.append((i, "Depends on / Blocked by", "part of a loop of items that wait on each other",
                         "no dependency risk is reported from it; items that wait on it are reported as at risk"))
            it[i]["loop"] = True

    o = {"it": it, "rows": rows, "gaps": gaps}
    known = [i for i in order if it[i]["status"]]
    o["known"] = known
    o["by"] = {st: sorted((i for i in known if it[i]["status"] == st), key=key) for st in STATUSES}
    o["pts"] = {st: sum(it[i]["pts"] for i in o["by"][st] if it[i]["pts"] is not None) for st in STATUSES}
    o["no_pts"] = sorted((i for i in known if it[i]["pts"] is None), key=key)
    idle = {i: weekdays_between(it[i]["upd"], s["on"], s["off"]) for i in known if it[i]["status"] in STARTED and it[i]["upd"]}
    o["idle"] = idle
    o["aging"] = sorted((i for i in idle if idle[i] > s["aging"]), key=lambda i: (-idle[i], key(i)))
    o["unjudged"] = sorted((i for i in known if it[i]["status"] in STARTED and not it[i]["upd"]), key=key)
    o["blocked"] = sorted((i for i in known if it[i]["status"] != "Done" and it[i]["blk"]), key=key)
    o["blk_unknown"] = sorted((i for i in known if it[i]["status"] != "Done" and it[i]["blk"] is None), key=key)
    o["decoys"] = sorted((i for i in known if re.search(r"(?i)block", rows[i]["Title"]) and it[i]["blk"] == "" and not it[i].get("was_cleared")), key=key)
    people = sorted({it[i]["who"] for i in known if it[i]["who"]})
    o["wip"] = {p: sorted((i for i in known if it[i]["status"] in STARTED and it[i]["who"] == p), key=key) for p in people}
    o["wip_nobody"] = sorted((i for i in known if it[i]["status"] in STARTED and it[i]["nobody"]), key=key)
    o["wip_unknown"] = sorted((i for i in known if it[i]["status"] in STARTED and not it[i]["who"] and not it[i]["nobody"]), key=key)
    o["over"] = [p for p in people if s["limit"] is not None and len(o["wip"][p]) > s["limit"]]

    def waits(x):
        if it[x]["loop"]:
            return []
        return [(y, "depends on") for y in (it[x]["deps"] or [])] + \
               [(y, "is blocked by") for y in it[x]["blockers"] if y not in (it[x]["deps"] or [])]

    def reasons(y):
        z = it[y]
        if z["status"] is None:
            return [f"{y}'s status is missing or not recognized"]
        if z["status"] == "Done":
            return []
        w = [f"{y} is part of a loop of items that wait on each other"] if z["loop"] else []
        if z["status"] == "To Do":
            w.append(f"{y} is not started (To Do)")
        if z["nobody"]:
            w.append(f"{y} has no owner (unassigned)")
        elif not z["who"]:
            w.append(f"{y}'s owner is unknown (see Gaps)")
        if z["blk"]:
            w.append(f"{y} is blocked ({esc(z['blk'])})")
        elif z["blk"] is None:
            w.append(f"whether {y} is blocked is unknown (see Gaps)")
        if y in o["aging"]:
            w.append(f"{y} has had no update in {idle[y]} working days")
        elif z["status"] in STARTED and z["upd"] is None:
            w.append(f"{y}'s last update is missing or unusable (see Gaps)")
        return w
    risky = {y for y in order if reasons(y)}
    more = True
    while more:
        more = False
        for x in order:
            if x not in risky and it[x]["status"] != "Done" and any(y in risky for y, _ in waits(x)):
                risky.add(x)
                more = True
    o["risks"] = []
    for x in sorted(known, key=key):
        if it[x]["status"] == "Done":
            continue
        for y, rel in waits(x):
            w = reasons(y) + ([f"{y} itself waits on {z}, which is at risk" for z, _ in waits(y) if z in risky]
                              if it[y]["status"] not in (None, "Done") else [])
            if w:
                o["risks"].append((x, rel, y, w))
    links = {}
    for x, _, y, _ in o["risks"]:
        links.setdefault(x, []).append(y)
    # every chain from each root, then keep the longest per root; ties go to lower IDs, compared item by item
    memo = {}

    def depth(x):
        # how many items the longest risky chain from x holds, counted bottom-up without recursion
        todo = [x]
        while todo:
            y = todo[-1]
            waiting = [z for z in links.get(y, []) if z not in memo]
            if waiting:
                todo += waiting
            else:
                memo[todo.pop()] = 1 + max((memo[z] for z in links.get(y, [])), default=0)
        return memo[x]
    o["chains"] = []
    ends = {y for _, _, y, _ in o["risks"]}
    for root in sorted(links, key=key):
        if root in ends:
            continue
        top = [root]
        while links.get(top[-1]):
            # step to the lowest ID among those that leave the longest way still to go
            far = max(depth(y) for y in links[top[-1]])
            top.append(min((y for y in links[top[-1]] if depth(y) == far), key=key))
        if len(top) >= 3:
            o["chains"].append(top)
    o["gap_items"] = sorted({g[0] for g in gaps}, key=key)
    return o


# ---------- what the report must say ----------

def expected_report(s, o, prev, po, snap_name):
    it, rows = o["it"], o["rows"]

    def lab(i):
        return f"{i} {esc(rows[i]['Title']) or '(no title)'}"
    known, done = len(o["known"]), o["by"]["Done"]
    total_pts = sum(o["pts"].values())
    day = weekdays_between(s["start"], s["on"], s["off"]) + s["first"]
    days = weekdays_between(s["start"], s["end"], s["off"]) + s["first"]
    lim = s["limit"]
    left = len(rows) - known
    sec = {}
    h = [f"# Sprint health: {esc(s['meta']['Sprint'])}",
         f"**Summary:** Day {day} of {days} ({mdy(s['on'])}): {len(done)} of {known} items done "
         f"({o['pts']['Done']} of {total_pts} story points"
         + (f"; {len(rows)} items in the snapshot, {left} with a missing or unrecognized status not counted, see Gaps" if left else "")
         + f"); {count(len(o['aging']), 'item', 'items')} aging; {count(len(o['blocked']), 'item', 'items')} blocked; "
         + (f"{count(len(o['over']), 'person', 'people')} over the work-in-progress limit of {lim}" if lim is not None
            else "no work-in-progress limit set")
         + f"; {count(len(o['risks']), 'dependency risk', 'dependency risks')}; {count(len(o['gap_items']), 'item', 'items')} with gaps in the data.",
         f"- Sprint goal: {esc(s['meta']['Sprint goal'])}",
         f"- Snapshot date: {mdy(s['on'])} (day {day} of {days} working days). Working days are Monday to Friday"
         + (f", except {', '.join(mdy(d) for d in sorted(s['off']))}" if s["off"] else "") + ".",
         f"- Aging threshold: {count(s['aging'], 'working day', 'working days')}. An item In Progress or In Review is aging when its last "
         f"update is more than {count(s['aging'], 'working day', 'working days')} before the snapshot date.",
         f"- Work-in-progress limit: {lim} per person; In Progress and In Review items count." if lim is not None
         else "- Work-in-progress limit: none set; the counts are shown without a limit.",
         "- Every number below comes from a recorded field and lists the items it counts. A missing or unusable field is listed under "
         "Gaps and is never estimated. Titles are never used to decide anything."]
    if s["meta"].get("Data note"):
        h.append(f"- Data note: {esc(s['meta']['Data note'])}")
    src = f"`{snap_name}` (first 16 hex characters of its sha256: {hashlib.sha256(s['raw']).hexdigest()[:16]})"
    if prev:
        src += f" and the previous snapshot `{s['previous']}` ({hashlib.sha256(prev['raw']).hexdigest()[:16]})"
    h.append(f"- Source: {src}, built by `participant/tools/sprint-health.py`.")
    sec["head"] = h

    unknown = sorted((g[0] for g in o["gaps"] if g[1] == "Status"), key=key)
    np = o["no_pts"]
    sec["1"] = ["## 1. Progress (from Status)",
                f"{len(done)} of {known} items with a recognized status are Done. Story points: {o['pts']['Done']} of {total_pts} done"
                + (f". {joined(np)} {'has' if len(np) == 1 else 'have'} no usable estimate, so {'it is' if len(np) == 1 else 'they are'} "
                   "left out of the points" if np else "") + "."
                + (f" {joined(unknown)}'s status is missing or not recognized, so {'it is' if len(unknown) == 1 else 'they are'} not counted at all."
                   if unknown else ""),
                "| Status | Items | Story points | Items counted |", "|---|---|---|---|"] + \
        [f"| {st} | {len(o['by'][st])} | {o['pts'][st]} | {joined(o['by'][st])} |" for st in STATUSES] + \
        [f"| Total | {known} | {total_pts} | |"]

    a = [f"## 2. Aging work (from Status and Updated; threshold {count(s['aging'], 'working day', 'working days')})"]
    for i in o["aging"]:
        w = it[i]["who"] or ("unassigned" if it[i]["nobody"] else "owner unknown, see Gaps")
        a.append(f"- {lab(i)} ({it[i]['status']}, {esc(w)}): last updated {mdy(it[i]['upd'])}, "
                 f"{count(o['idle'][i], 'working day', 'working days')} before {mdy(s['on'])}.")
    if not o["aging"]:
        a.append("- None.")
    if o["unjudged"]:
        a.append(f"Not judged, because Updated is missing or unusable (see Gaps): {joined(o['unjudged'])}.")
    sec["2"] = a

    b = ["## 3. Blocked work (from Blocked by)"]
    for i in o["blocked"]:
        what = ", ".join(lab(y) for y in it[i]["blockers"]) if it[i]["blockers"] else esc(it[i]["blk"])
        b.append(f"- {lab(i)} ({it[i]['status']}): Blocked by records {what}.")
    if not o["blocked"]:
        b.append("- None.")
    if o["blk_unknown"]:
        b.append(f"Not judged, because Blocked by is missing or unusable (see Gaps): {joined(o['blk_unknown'])}.")
    if o["decoys"]:
        b.append(f"Not counted from titles: {joined(o['decoys'])} {'has' if len(o['decoys']) == 1 else 'have'} a title mentioning "
                 "blocking, but Blocked by records none, so " + ("it is" if len(o["decoys"]) == 1 else "they are") + " not blocked.")
    sec["3"] = b

    w4 = ["## 4. Work in progress per person (from Status and Assignee)",
          f"Limit: {lim} per person. In Progress and In Review count; To Do and Done do not." if lim is not None
          else "Limit: none set. In Progress and In Review count; To Do and Done do not.",
          "| Person | In progress | Items counted | Over the limit? |", "|---|---|---|---|"]
    for p, its in o["wip"].items():
        also = sorted((i for i in o["known"] if it[i].get("alias_of") == p and it[i]["status"] in STARTED), key=key)
        if lim is None:
            verdict = "n/a (no limit set)"
        elif p in o["over"]:
            verdict = "yes"
        elif len(its) + len(also) > lim:
            verdict = f"not judged: {joined(also)} may also be theirs (see Gaps), which would put them over"
        else:
            verdict = "no"
        w4.append(f"| {esc(p)} | {len(its)} | {joined(its)} | {verdict} |")
    if o["wip_nobody"]:
        w4.append(f"| unassigned | {len(o['wip_nobody'])} | {joined(o['wip_nobody'])} | started with nobody recorded as owner |")
    if o["wip_unknown"]:
        w4.append(f"Not counted against anyone, because Assignee is missing or unusable (see Gaps): {joined(o['wip_unknown'])}.")
    sec["4"] = w4

    r5 = ["## 5. Dependency risks (from Depends on, Blocked by, Status, Assignee and Updated)",
          "A link is a risk when the item waited on is not Done and its record shows a reason it may not arrive in time, "
          "or is missing a field needed to tell."]
    for x, rel, y, w in o["risks"]:
        r5.append(f"- {x} {rel} {y}: {lab(x)} ({it[x]['status']}) waits on {lab(y)}, and " + "; ".join(w)
                  + f". So {x} cannot finish until {y} is Done.")
    if not o["risks"]:
        r5.append("- None.")
    r5 += ["### Chains of more than two items",
           "For each item that nothing else waits on, the longest chain of the risky links above that starts there "
           "(if two are equally long, the one through lower IDs)."]
    r5 += [f"- {' → '.join(c)}: a delay at {c[-1]} holds up " + ", which holds up ".join(reversed(c[:-1])) + "."
           for c in o["chains"]] or ["- None."]
    sec["5"] = r5

    order6 = FIELDS + ["Depends on / Blocked by"]
    g6 = ["## 6. Gaps (missing or unusable fields; nothing here is estimated)"]
    if o["gaps"]:
        g6 += ["| Item | Field | Problem | What the report does instead |", "|---|---|---|---|"]
        g6 += [f"| {lab(i)} | {f} | {pr} | {ef} |" for i, f, pr, ef in sorted(o["gaps"], key=lambda g: (key(g[0]), order6.index(g[1])))]
    else:
        g6.append("- None.")
    sec["6"] = g6

    if prev:
        pr_rows, cr_rows = {r["ID"]: r for r in prev["rows"]}, rows
        c7 = [f"## 7. What changed since {mdy(prev['on'])}"]
        ch = [f"- {i} {esc(cr_rows[i]['Title']) or '(no title)'}: added (not in the previous snapshot)." for i in sorted(set(cr_rows) - set(pr_rows), key=key)]
        ch += [f"- {i} {esc(pr_rows[i]['Title']) or '(no title)'}: removed (in the previous snapshot, not in this one)." for i in sorted(set(pr_rows) - set(cr_rows), key=key)]
        same = []
        for i in sorted(set(cr_rows) & set(pr_rows), key=key):
            def cell(v):
                return (esc(v) + note(v)) if v else "(missing)"
            dif = [f"{f} {cell(pr_rows[i][f])} → {cell(cr_rows[i][f])}" for f in ["Status", "Assignee", "Points", "Created", "Blocked by", "Depends on"]
                   if pr_rows[i][f] != cr_rows[i][f]] + (["Title changed"] if pr_rows[i]["Title"] != cr_rows[i]["Title"] else [])
            if dif:
                t = "; ".join(dif)
                ch.append(f"- {i} {esc(cr_rows[i]['Title']) or '(no title)'}: {t}" + ("" if t.endswith(".") else "."))
            elif pr_rows[i]["Updated"] != cr_rows[i]["Updated"]:
                same.append(i)
        c7 += ch or ["- No recorded field changed."]
        if same:
            c7.append(f"Only the Updated date changed: {joined(same)}.")
        c7.append("Findings compared:")
        if prev["aging"] != s["aging"]:
            c7.append(f"- Note: the aging threshold changed from {prev['aging']} to {s['aging']} working days, "
                      "so the aging lists below were not judged the same way.")
        if prev["limit"] != lim:
            def lm(v):
                return str(v) if v is not None else "none set"
            c7.append(f"- Note: the work-in-progress limit changed from {lm(prev['limit'])} to {lm(lim)}.")
        c7.append(f"- Done: {len(po['by']['Done'])} of {len(po['known'])} → {len(done)} of {known}; "
                  f"newly Done: {joined(sorted(set(done) - set(po['by']['Done']), key=key))}.")

        def moved(name, before, after, cannot_tell):
            stopped = [i for i in before if i not in after and i not in cannot_tell]
            unknown_now = [i for i in before if i in cannot_tell]
            return (f"- {name}: {len(before)} → {len(after)}; new: {joined(sorted(set(after) - set(before), key=key))}; "
                    f"no longer: {joined(sorted(stopped, key=key))}"
                    + (f"; now not judged (see Gaps): {joined(sorted(unknown_now, key=key))}" if unknown_now else "") + ".")
        status_unknown = {i for i in o["it"] if o["it"][i]["status"] is None}
        c7.append(moved("Aging", po["aging"], o["aging"], set(o["unjudged"]) | status_unknown))
        c7.append(moved("Blocked", po["blocked"], o["blocked"], set(o["blk_unknown"]) | status_unknown))
        pk = {(x, y) for x, _, y, _ in po["risks"]}
        ck = {(x, y) for x, _, y, _ in o["risks"]}

        def pairs(ps):
            return joined([f"{x}→{y}" for x, y in sorted(ps, key=lambda p: (key(p[0]), key(p[1])))])
        c7.append(f"- Dependency risks: {len(pk)} → {len(ck)}; new: {pairs(ck - pk)}; no longer: {pairs(pk - ck)}.")
        c7.append(f"- Over the work-in-progress limit now: {joined([esc(p) for p in o['over']]) if lim is not None else 'no limit set'} "
                  f"(before: {joined([esc(p) for p in po['over']]) if prev['limit'] is not None else 'no limit was set'}).")
        sec["7"] = c7
    return sec


def laid_out(lines):
    """Lines as the report lays them out: a blank line between blocks (a heading, a paragraph,
    a run of list lines, a table) and after the last one."""
    out = []
    for k, line in enumerate(lines):
        kind = "-" if line.startswith("- ") else "|" if line.startswith("|") else None
        prev_kind = None if k == 0 else ("-" if lines[k - 1].startswith("- ") else "|" if lines[k - 1].startswith("|") else None)
        if k and not (kind and kind == prev_kind):
            out.append("")
        out.append(line)
    return out + [""]


def report_sections(text):
    """Split the report at its '## ' headings, keeping every line, blank or not, exactly as written."""
    sec, order, cur = {"head": []}, ["head"], "head"
    for line in text.split("\n"):
        m = re.match(r"## (\S+)", line)
        if m:
            cur = m.group(1).rstrip(".")
            while cur in sec:
                cur = cur + "-again"
            sec[cur] = []
            order.append(cur)
        sec[cur].append(line)
    return sec, order


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=str(SCRUM))
    ap.add_argument("--no-regen", action="store_true", help="skip AC7 (regenerating and comparing bytes)")
    args = ap.parse_args()
    folder = Path(args.dir).resolve()
    try:
        s = read(folder / "sprint-snapshot.md")
        o = work_out(s)
        prev = po = None
        if s["previous"]:
            prev = read(folder / s["previous"])
            po = work_out(prev)
        want = {k: laid_out(v) for k, v in expected_report(s, o, prev, po, "sprint-snapshot.md").items()}
        text = (folder / "sprint-health.md").read_bytes().decode("utf-8")
        got, got_order = report_sections(text)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, IndexError, UnicodeDecodeError) as x:
        print(f"CANNOT RUN: could not read the snapshot or report ({type(x).__name__})")
        return 2
    results = []
    names = {"head": "Header and summary line", "1": "AC1 progress from recorded status", "2": "AC2 aging against a stated threshold",
             "3": "AC3 blocked only from the Blocked by field", "4": "AC4 work in progress per person, limit stated",
             "5": "AC5 dependency risks name both items and why", "6": "AC6 missing fields listed as gaps, not estimated",
             "7": "Stretch: what changed since the previous snapshot"}
    good = {"head": "the title, summary counts, sprint goal, snapshot date, threshold, limit, data note and source hashes match the snapshot",
            "1": f"{len(o['by']['Done'])} of {len(o['known'])} items and {o['pts']['Done']} of {sum(o['pts'].values())} points done; "
                 "every status row lists exactly the items counted",
            "2": f"threshold {s['aging']} working days shown; aging {joined(o['aging'])}, each with its date and day count; "
                 f"not judged {joined(o['unjudged'])}",
            "3": f"blocked {joined(o['blocked'])}, each with its recorded blocker; title-only mentions not counted ({joined(o['decoys'])}); "
                 f"not judged {joined(o['blk_unknown'])}",
            "4": f"limit {s['limit'] if s['limit'] is not None else 'none'} stated; {len(o['wip'])} people counted; "
                 f"over the limit: {joined(o['over'])}",
            "5": f"{len(o['risks'])} risks, each naming both items, the link and every recorded reason; chains: "
                 + ("; ".join(" → ".join(c) for c in o["chains"]) or "none"),
            "6": f"{len(o['gaps'])} gaps listed, each with what the report does instead "
                 f"({', '.join(f'{g[0]} {g[1]}' for g in sorted(o['gaps'], key=lambda g: key(g[0])))}); none estimated",
            "7": "every line matches comparing the two snapshots by ID (field changes, added items, and how each finding moved)"}
    for part in want:
        w, g = want[part], got.get(part, [])
        problems = []
        if w != g:
            k = next((k for k in range(max(len(w), len(g))) if k >= len(w) or k >= len(g) or w[k] != g[k]), 0)
            exp = w[k] if k < len(w) else "(no more lines)"
            fnd = g[k] if k < len(g) else "(no more lines)"
            c = next((c for c in range(min(len(exp), len(fnd))) if exp[c] != fnd[c]), min(len(exp), len(fnd)))
            a = max(0, c - 40)
            problems.append(f"line {k + 1} of this section differs from character {c + 1}. "
                            f"Expected: {exp[a:c + 80]!r}. Found: {fnd[a:c + 80]!r}")
        print(f"{'PASS' if not problems else 'FAIL'} {names[part]}: " + (good[part] if not problems else problems[0]))
        results.append(not problems)
    extra = [p for p in got if p not in want]
    if extra or got_order != list(want) or "\r" in text:
        print("FAIL Report structure: " + (f"unexpected section(s) {extra}" if extra else
              "the sections are out of order" if got_order != list(want) else "the file has Windows (CRLF) line endings"))
        results.append(False)
    if args.no_regen:
        print("SKIP AC7 regeneration (--no-regen)")
    else:
        runs = [subprocess.run([sys.executable, str(GENERATOR), "--dir", str(folder), "--stdout"], capture_output=True) for _ in range(2)]
        same = runs[0].returncode == 0 and runs[0].stdout == runs[1].stdout == (folder / "sprint-health.md").read_bytes()
        html_ok = False
        if same:
            spec = importlib.util.spec_from_file_location("sprint_health", GENERATOR)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            html_ok = mod.to_html(runs[0].stdout.decode("utf-8")) == (folder / "sprint-health.html").read_text(encoding="utf-8")
        ok = same and html_ok
        print(f"{'PASS' if ok else 'FAIL'} AC7 same snapshot gives identical output: "
              + ("two fresh runs are byte-identical to each other and to sprint-health.md; sprint-health.html matches" if ok
                 else f"runs identical to the file: {same}; html matches: {html_ok}"))
        results.append(ok)
    print("OVERALL: " + ("PASS" if all(results) else "FAIL"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
