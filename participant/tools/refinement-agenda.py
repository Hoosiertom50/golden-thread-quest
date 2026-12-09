#!/usr/bin/env python3
"""Build a refinement agenda from a backlog, ranking what most needs discussion, using recorded fields only.

Reads participant/context/scrum/refinement/backlog.md and writes agenda.md beside it, then agenda.html.

Rules (quest scrum-refinement-agenda):
  - An item that meets the readiness standard is excluded and listed with the values that make it ready.
  - Every other item scores points for each recorded signal (weights below), and every reason names its
    signal, the field and the value behind it.
  - Order: a pinned item first, then highest score, then priority (High, Medium, Low), then ID.
  - Each item gets estimated discussion minutes from its signals. Items are added in order until the
    next one does not fit the time box; nothing lower jumps ahead. The rest are listed as left out.
  - A value that can't be read (an unknown priority, a count that isn't a number) is never guessed:
    the item is listed under "Records that need fixing" and is neither ranked nor called ready.
The output has no clock time in it: the same backlog gives the same bytes.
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
FOLDER = ROOT / "participant" / "context" / "scrum" / "refinement"
COLUMNS = ["ID", "Title", "Priority", "Sprint goal", "Points", "Criteria", "Open questions", "Depends on", "Risk"]
PRIORITIES = ["High", "Medium", "Low"]
RISKS = ["Low", "Medium", "High"]
ID_SHAPE = re.compile(r"KB-[1-9][0-9]{0,5}")
SMALL_COUNT = re.compile(r"0|[1-9][0-9]?")
DEPENDENCY = re.compile(r"(.+?)\s*\((resolved|unresolved)\)")
NEAR_SETTING = re.compile(r"(?i)\s*[-*+]?\s*(product|backlog date|next sprint|next sprint goal|time box|estimate limit|pinned|data note)\s*:")
ESCAPABLE = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")

# signal key: (what it means, points, discussion minutes). The order here is the order reasons are listed.
SIGNALS = {
    "goal": ("needed for the next sprint goal", 5, 0),
    "dependency": ("unresolved dependency", 4, 3),
    "criteria": ("no acceptance criteria", 3, 5),
    "questions": ("open questions", 2, 2),
    "risk": ("high risk", 2, 3),
    "size": ("estimate missing or above the limit", 2, 5),
}
BASE_MINUTES = 2
QUESTION_CAP = 2  # open questions beyond this many add discussion minutes but no more score


def scored_count(key, n):
    """How many of a signal count toward the score: open questions are capped, so one item's long list
    of questions can't push it past work the sprint needs."""
    return min(n, QUESTION_CAP) if key == "questions" else n


class Refused(Exception):
    pass


def clean(text):
    """Make free text safe to place in a Markdown table cell or a line of prose."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    text = " ".join(text.split())
    for ch in "\\`*_[]<>|#!~@&$":
        text = text.replace(ch, "\\" + ch)
    text = re.sub(r":(?=\S)", r"\\:", text)  # :name: shortcodes and :// links; "Roles: who" stays as typed
    text = re.sub(r"(?i)(?<![A-Za-z0-9])(www)\.", r"\1\\.", text)
    return text


def shown(text):
    """A value as typed, with invisible characters and unusual spaces written as U+XXXX so the problem can be seen."""
    return "".join(f"U+{ord(c):04X}" if unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs") or (c.isspace() and c != " ") else c
                   for c in text.strip(" "))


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


def split_row(line):
    """Split one Markdown table row into cells. A backslash escapes only punctuation (so a pipe can sit
    inside a cell); before anything else it is kept as typed, so it can't turn one value into another."""
    if re.match(r" {0,3}\t| {4}", line):
        raise Refused(f"a table row indented by a tab or 4 spaces (a Markdown preview shows it as code, not as a row): {line.strip()[:60]!r}")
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
            cells.append("".join(cur).strip(" \t"))
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip(" \t"))
    return cells


def read_backlog(path):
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
        m = re.fullmatch(r"- (Product|Backlog date|Next sprint|Next sprint goal|Time box|Estimate limit|Pinned|Data note): (.*)", line.rstrip())
        if m:
            if m.group(1) in settings:
                raise Refused(f"{name} states '{m.group(1)}' twice")
            settings[m.group(1)] = m.group(2).strip()
        elif NEAR_SETTING.match(line):
            raise Refused(f"{name}: a setting line must be written exactly '- Key: value' (found {line.strip()[:60]!r})")
    for key in ("Product", "Backlog date", "Next sprint", "Next sprint goal", "Time box", "Estimate limit"):
        if not clean(settings.get(key, "")):
            raise Refused(f"{name} must state '- {key}: ...'")
    date = parse_date(settings["Backlog date"])
    if not date:
        raise Refused(f"{name}: the backlog date must be a real MM-DD-YYYY date")
    tm = re.fullmatch(r"([1-9][0-9]{1,2}) minutes", settings["Time box"])
    if not tm or not 10 <= int(tm.group(1)) <= 240:
        raise Refused(f"{name}: the time box must be like '60 minutes' (10 to 240)")
    lm = re.fullmatch(r"([1-9][0-9]?) points?", settings["Estimate limit"])
    if not lm:
        raise Refused(f"{name}: the estimate limit must be like '8 points' (1 to 99)")
    header_at = None
    for n, line in enumerate(lines):
        if line.strip().startswith("| ID |"):
            if header_at is not None:
                raise Refused(f"more than one backlog table in {name}")
            header_at = n
    if header_at is None:
        raise Refused(f"no backlog table (a row starting '| ID |') in {name}")
    if split_row(lines[header_at]) != COLUMNS:
        raise Refused("the table header must be exactly: " + " | ".join(COLUMNS))
    if lines[header_at][:1].isspace():
        raise Refused("the table header must start at the beginning of its line (an indented header can be read as part of the list above it)")
    if header_at + 1 < len(lines) and re.match(r" {0,3}\t| {4}", lines[header_at + 1]):
        raise Refused("the |---| separator row is indented by a tab or 4 spaces (a Markdown preview shows no table)")
    if header_at + 1 >= len(lines) or not re.fullmatch(r"\|(\s*:?-{3,}:?\s*\|){%d}" % len(COLUMNS), lines[header_at + 1].strip()):
        raise Refused(f"the table header must be followed by a |---| separator row with {len(COLUMNS)} cells")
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
        raise Refused(f"the backlog table in {name} has no rows")
    seen = set()
    for row in rows:
        if not ID_SHAPE.fullmatch(row["ID"]):
            raise Refused(f"backlog item ID not in the form KB-<number> in {name}: {row['ID'][:30]!r}")
        if row["ID"] in seen:
            raise Refused(f"backlog item {row['ID']} appears twice in {name}")
        seen.add(row["ID"])
    pinned, pin_note = None, ""
    if settings.get("Pinned") and settings["Pinned"].lower() != "none":
        pm = re.fullmatch(r"(KB-[1-9][0-9]{0,5})(?:\s+\((.+)\))?", settings["Pinned"])
        if not pm:
            raise Refused(f"{name}: Pinned must be one item ID, optionally with a reason in brackets, or none")
        if pm.group(1) not in seen:
            raise Refused(f"{name}: the pinned item {pm.group(1)} is not in the backlog")
        pinned, pin_note = pm.group(1), pm.group(2) or ""
    return {"raw": raw, "settings": settings, "date": date, "time_box": int(tm.group(1)), "limit": int(lm.group(1)),
            "pinned": pinned, "pin_note": pin_note, "rows": rows}


def num(i):
    return int(i[3:])


def read_items(backlog):
    """Read each row's values. A value that can't be read is a problem to fix, never guessed."""
    items, problems = {}, []
    limit = backlog["limit"]
    for r in backlog["rows"]:
        i = r["ID"]
        bad = []
        if not clean(r["Title"]):
            bad.append(("Title", r["Title"], "is empty"))
        if r["Priority"] not in PRIORITIES:
            bad.append(("Priority", r["Priority"], "is not High, Medium or Low"))
        if r["Sprint goal"] not in ("yes", "no"):
            bad.append(("Sprint goal", r["Sprint goal"], "is not yes or no"))
        if r["Points"] and not SMALL_COUNT.fullmatch(r["Points"]):
            bad.append(("Points", r["Points"], "is not empty or a whole number from 0 to 99"))
        for f in ("Criteria", "Open questions"):
            if not SMALL_COUNT.fullmatch(r[f]):
                bad.append((f, r[f], "is not a whole number from 0 to 99"))
        dep = None
        if r["Depends on"] != "none":
            dep = DEPENDENCY.fullmatch(r["Depends on"])
            if not dep or not clean(dep.group(1)) or re.search(r"(?ai)\((?:un)?resolved\)", dep.group(1)):
                bad.append(("Depends on", r["Depends on"], "is not none or a description ending in (resolved) or (unresolved), once"))
        if r["Risk"] not in RISKS:
            bad.append(("Risk", r["Risk"], "is not Low, Medium or High"))
        if bad:
            problems += [{"id": i, "field": f, "value": v, "why": w} for f, v, w in bad]
            continue
        points = int(r["Points"]) if r["Points"] else None
        it = {"id": i, "title": r["Title"], "priority": r["Priority"], "goal": r["Sprint goal"] == "yes",
              "points": points, "criteria": int(r["Criteria"]), "questions": int(r["Open questions"]),
              "dep": dep.group(1) if dep else None, "dep_open": bool(dep and dep.group(2) == "unresolved"),
              "risk": r["Risk"]}
        # the readiness standard: all five must hold
        it["ready"] = (it["criteria"] > 0 and points is not None and points <= limit and not it["dep_open"]
                       and it["questions"] == 0 and it["risk"] != "High")
        signals = []
        if not it["ready"]:
            if it["goal"]:
                signals.append(("goal", "Sprint goal = yes", 1))
            if it["dep_open"]:
                signals.append(("dependency", f"Depends on = {clean(it['dep'])} (unresolved)", 1))
            if it["criteria"] == 0:
                signals.append(("criteria", "Criteria = 0", 1))
            if it["questions"]:
                signals.append(("questions", f"Open questions = {it['questions']}", it["questions"]))
            if it["risk"] == "High":
                signals.append(("risk", "Risk = High", 1))
            if points is None or points > limit:
                signals.append(("size", f"Points = {'(not estimated)' if points is None else points}, limit {limit}", 1))
        it["signals"] = signals
        it["score"] = sum(SIGNALS[k][1] * scored_count(k, n) for k, _, n in signals)
        it["minutes"] = BASE_MINUTES + sum(SIGNALS[k][2] * n for k, _, n in signals)
        items[i] = it
    return items, problems


def order_and_fit(items, time_box, pinned):
    """Rank the items that need refinement and fill the time box in that order, stopping at the first
    item that does not fit."""
    rank = {"High": 0, "Medium": 1, "Low": 2}
    todo = [it for it in items.values() if not it["ready"]]
    todo.sort(key=lambda it: (it["id"] != pinned, -it["score"], rank[it["priority"]], num(it["id"])))
    order = [it["id"] for it in todo]
    used, agenda = 0, []
    for i in order:
        if used + items[i]["minutes"] > time_box:
            break
        agenda.append(i)
        used += items[i]["minutes"]
    return order, agenda, used


def reasons(it):
    out = []
    for k, value, n in it["signals"]:
        meaning, pts, _ = SIGNALS[k]
        out.append(f"{meaning}: {value} (+{pts * scored_count(k, n)})")
    return "; ".join(out)


def pin_reason(b):
    note = clean(b["pin_note"])
    return f"pinned: Pinned = {b['pinned']}" + (f" ({note})" if note else "")


def label(it):
    return f"{it['id']} {clean(it['title'])}"


def build(backlog_path):
    b = read_backlog(backlog_path)
    items, problems = read_items(b)
    pinned = b["pinned"]
    if pinned and pinned not in items:
        raise Refused(f"the pinned item {pinned} has a value that can't be read; fix its record first")
    if pinned and items[pinned]["ready"]:
        raise Refused(f"the pinned item {pinned} meets the readiness standard, and a ready item stays off the agenda; unpin it or record what it still needs")
    order, agenda, used = order_and_fit(items, b["time_box"], pinned)
    ready = sorted((i for i, it in items.items() if it["ready"]), key=num)
    left = [i for i in order if i not in agenda]
    box = b["time_box"]
    s = b["settings"]
    out = [f"# Refinement agenda: {clean(s['Next sprint'])}", ""]
    need = len(order)
    out.append(f"**Summary:** {box}-minute refinement session: {plural(len(agenda), 'item', 'items')} on the agenda "
               f"({used} of {box} minutes)"
               + (f", starting with the pinned {pinned}" if pinned and agenda and agenda[0] == pinned else "")
               + f"; {plural(need, 'item needs', 'items need')} refinement, {len(left)} left out for time; "
               f"{plural(len(ready), 'ready item', 'ready items')} excluded; "
               f"{plural(len({p['id'] for p in problems}), 'record needs', 'records need')} fixing.")
    out.append("")
    out.append(f"- Next sprint goal: {clean(s['Next sprint goal'])}")
    out.append(f"- Backlog date: {show_date(b['date'])}. Product: {clean(s['Product'])}.")
    out.append(f"- Time box: {box} minutes. Items are added in the order below until the next one does not fit; "
               "nothing lower in the order jumps ahead to fill the gap.")
    out.append(f"- Readiness standard: an item is ready, and left off the agenda, when it has acceptance criteria (Criteria above 0), "
               f"an estimate of {plural(b['limit'], 'point', 'points')} or less, no unresolved dependency, no open questions, and risk not High.")
    out.append("- Order: " + ("the pinned item first, then " if pinned else "") +
               "highest score first; ties go to higher priority (High, Medium, Low), then the lower ID.")
    if pinned:
        out.append(f"- Pinned: {pinned}" + (f" ({clean(b['pin_note'])})" if clean(b["pin_note"]) else "") + ". See section 6 for its effect.")
    out.append("- Every score, reason and minute count below comes from a recorded field, and each reason shows the value behind it. "
               "Titles are never used to decide anything.")
    if clean(s.get("Data note", "")):
        out.append(f"- Data note: {clean(s['Data note'])}")
    out.append(f"- Source: `{backlog_path.name}` (first 16 hex characters of its sha256: {hashlib.sha256(b['raw']).hexdigest()[:16]}), "
               "built by `participant/tools/refinement-agenda.py`.")
    out.append("")

    out += ["## 1. Weighting", "",
            "Each signal adds points to an item's score and minutes to its estimated discussion time. "
            f"Every item also gets {BASE_MINUTES} minutes to introduce it. A signal counts only for an item that is not ready.", "",
            "| Signal | Recorded field and value | Score points | Discussion minutes |", "|---|---|---|---|",
            f"| needed for the next sprint goal | Sprint goal = yes | {SIGNALS['goal'][1]} | {SIGNALS['goal'][2]} |",
            f"| unresolved dependency | Depends on ends in (unresolved) | {SIGNALS['dependency'][1]} | {SIGNALS['dependency'][2]} |",
            f"| no acceptance criteria | Criteria = 0 | {SIGNALS['criteria'][1]} | {SIGNALS['criteria'][2]} |",
            f"| open questions | Open questions above 0 | {SIGNALS['questions'][1]} each, at most {QUESTION_CAP} counted | {SIGNALS['questions'][2]} each |",
            f"| high risk | Risk = High | {SIGNALS['risk'][1]} | {SIGNALS['risk'][2]} |",
            f"| estimate missing or above the limit | Points empty or above {b['limit']} | {SIGNALS['size'][1]} | {SIGNALS['size'][2]} |",
            "",
            "Why this weighting: work the next sprint goal needs and an unresolved dependency carry the largest weights, because both can stop "
"the sprint. An item with no acceptance criteria outranks a risky but clear one (3 points against 2): the team can't plan what it can't describe, while a known risk "
            "can be planned around. One open question weighs the same as high risk. At most two questions count toward the score, so a long list of questions on a low-priority item can't push it past work the sprint needs; each question still adds discussion minutes.", ""]

    out += [f"## 2. Agenda ({box}-minute time box)", "",
            "| # | Item | Priority | Score | Why it is here (signal: recorded value, score points) | Minutes | Minutes from start |", "|---|---|---|---|---|---|---|"]
    t = 0
    for n, i in enumerate(agenda, 1):
        it = items[i]
        why = reasons(it)
        if i == pinned:
            why = pin_reason(b) + "; " + why
        out.append(f"| {n} | {label(it)} | {it['priority']} | {it['score']} | {why} | {it['minutes']} | {t}-{t + it['minutes']} |")
        t += it["minutes"]
    if not agenda:
        out = out[:-2] + ["- None: the first item in the order does not fit the time box on its own." if order
                          else "- None: no item can be ranked until the records in section 5 are fixed." if problems
                          else "- None: every item is ready."]
    out.append("")
    if left:
        nxt = items[left[0]]
        out.append(f"Total: {used} of {box} minutes. The next item, {nxt['id']} ({nxt['minutes']} minutes), does not fit, "
                   f"so the session stops there with {plural(box - used, 'minute', 'minutes')} unused.")
    else:
        out.append(f"Total: {used} of {box} minutes. " + ("Every item that needs refinement fits." if order else "No item can be ranked." if problems else "Nothing needs refinement."))
    out.append("")

    out += ["## 3. Left out for time", ""]
    if left:
        out += ["| Place in order | Item | Priority | Score | Reasons (signal: recorded value, score points) | Minutes |", "|---|---|---|---|---|---|"]
        for i in left:
            it = items[i]
            why = (pin_reason(b) + "; " if i == pinned else "") + reasons(it)
            out.append(f"| {order.index(i) + 1} | {label(it)} | {it['priority']} | {it['score']} | {why} | {it['minutes']} |")
    else:
        out.append("- None.")
    out.append("")

    out += ["## 4. Excluded as ready", "", "Each of these meets all five parts of the readiness standard; the values are shown.", ""]
    if ready:
        out += ["| Item | Criteria | Points | Open questions | Depends on | Risk |", "|---|---|---|---|---|---|"]
        for i in ready:
            it = items[i]
            dep = "none" if not it["dep"] else f"{clean(it['dep'])} (resolved)"
            out.append(f"| {label(it)} | {it['criteria']} | {it['points']} | {it['questions']} | {dep} | {it['risk']} |")
    else:
        out.append("- None.")
    out.append("")

    out += ["## 5. Records that need fixing", "",
            "A value that can't be read is not guessed: these items are neither ranked nor called ready until the record is fixed.", ""]
    if problems:
        out += ["| Item | Field | Value | Problem |", "|---|---|---|---|"]
        rows = {r["ID"]: r for r in b["rows"]}
        for p in sorted(problems, key=lambda p: (num(p["id"]), COLUMNS.index(p["field"]))):
            title = clean(rows[p["id"]]["Title"]) or "(no title)"
            value = f"'{clean(shown(p['value']))}'" if p["value"].strip(" \t") else "(empty)"
            out.append(f"| {p['id']} {title} | {p['field']} | {value} | {p['why']} |")
    else:
        out.append("- None.")
    out.append("")

    if pinned:
        out += ["## 6. Effect of the pin", ""]
        p_order, p_agenda, p_used = order_and_fit(items, box, None)
        out.append(f"Without the pin, the order would start with {p_order[0] if p_order else 'nothing'} and the agenda would hold "
                   f"{plural(len(p_agenda), 'item', 'items')} ({p_used} of {box} minutes). The pin changes this:")
        out.append("")
        moves = []
        for i in order:
            was = p_order.index(i) + 1 if i in p_order else None
            now = order.index(i) + 1
            if was != now:
                moves.append(f"- {i}: place {was if was else '(not ranked: ready)'} → {now}.")
        out += moves or ["- No item changes place."]
        dropped = [i for i in p_agenda if i not in agenda]
        added = [i for i in agenda if i not in p_agenda]
        out.append("")
        out.append("Time box: " + (f"{', '.join(dropped)} no longer fit{'s' if len(dropped) == 1 else ''}" if dropped else "nothing drops out")
                   + "; " + (f"{', '.join(added)} now fit{'s' if len(added) == 1 else ''}" if added else "nothing new fits") + ".")
        out.append("")
    return "\n".join(out)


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
    """Turn the agenda Markdown (the small subset this tool writes) into a page. No links are made."""
    body, lines, i = [], md.split("\n"), 0
    title = ""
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
            + "\n".join(body) + "\n<p><em>Generated from agenda.md; edit the backlog and rerun the tool instead of editing this page.</em></p>\n</body></html>\n")


def write_both(folder, files):
    """Write every file to a temporary name first; only when all are written are they moved into place.
    If moving one fails, the files already moved are put back as they were, so a refused run never leaves
    a new agenda.md beside an old agenda.html, and no temporary file is left behind."""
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
    ap.add_argument("--dir", default=str(FOLDER), help="folder holding backlog.md; the agenda is written there")
    ap.add_argument("--stdout", action="store_true", help="print agenda.md instead of writing files")
    args = ap.parse_args()
    folder = Path(args.dir).resolve()
    try:
        md = build(folder / "backlog.md")
        page = to_html(md)
    except Refused as e:
        print(f"REFUSED: {e}. Nothing written.", file=sys.stderr)
        return 2
    if args.stdout:
        sys.stdout.write(md)
        return 0
    try:
        write_both(folder, {"agenda.md": md, "agenda.html": page})
    except OSError as e:
        print(f"REFUSED: could not write the agenda ({e.strerror}). Nothing written.", file=sys.stderr)
        return 2
    print(f"written: agenda.md ({md.count(chr(10))} lines) and agenda.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
