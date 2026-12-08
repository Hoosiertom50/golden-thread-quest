#!/usr/bin/env python3
"""Build a sprint review agenda from completed, evidenced work items.

Reads the work-item table in participant/context/scrum/review/completed.md and writes
agenda.md beside it, then agenda.html generated from agenda.md.

Rules (quest scrum-review-agenda):
  - On the agenda: status Done, every acceptance criterion met, and an evidence link to a
    file that exists in the evidence/ folder and names the item.
  - Done, every criterion met, but no usable evidence: the separate gap section.
  - Not Done, or Done with a criterion unmet (partly finished): "Left out", with what is missing.
  - Order: sprint-goal items first, then business priority (1 first), then ID.
  - Time box: opening + items + closing must fit. Items are added in order; at the first one
    that does not fit, it and every item after it are left out for time (a lower-ranked item
    never jumps ahead of a higher-ranked one).

The output has no clock time in it: the same completed.md and evidence give the same bytes.
Exit 0 = written, 2 = refused (nothing written).
"""
import argparse
import hashlib
import html
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / "participant" / "context" / "scrum" / "review"
COLUMNS = ["ID", "Title", "Status", "Goal", "Priority", "Criteria met", "Not met",
           "Evidence", "Minutes", "Show"]
STATUSES = {"Done", "In Review", "In Progress", "To Do"}
ID_SHAPE = re.compile(r"KB-\d{1,6}")
LINK_SHAPE = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
EVIDENCE_NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,120}")
MAX_MINUTES = 15


class Refused(Exception):
    pass


def clean(text):
    """Make free text safe to place in a Markdown table cell or a line of prose."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    text = " ".join(text.split())
    for ch in "\\`*_[]<>|#!~":
        text = text.replace(ch, "\\" + ch)
    # break bare-URL autolinks so agenda.md shows them as text, like agenda.html does
    text = re.sub(r"(?i)(?<=[a-z])://", r"\\://", text)
    text = re.sub(r"(?i)\bwww\.", r"www\\.", text)
    return text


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


def read_settings(lines):
    sprint = goal = None
    note = ""
    for line in lines:
        if line.startswith("- Data note: "):
            note = line[len("- Data note: "):].strip()
        if line.startswith("- Sprint: "):
            sprint = line[len("- Sprint: "):].strip()
        elif line.startswith("- Sprint goal: "):
            goal = line[len("- Sprint goal: "):].strip()
    if not sprint or not goal:
        raise Refused("completed.md must state '- Sprint: ...' and '- Sprint goal: ...'")
    return sprint, goal, note


def read_table(lines):
    header_at = None
    for n, line in enumerate(lines):
        if line.strip().startswith("| ID |"):
            if header_at is not None:
                raise Refused("more than one work-item table in completed.md")
            header_at = n
    if header_at is None:
        raise Refused("no work-item table (a row starting '| ID |') in completed.md")
    if split_row(lines[header_at]) != COLUMNS:
        raise Refused("the table header must be exactly: " + " | ".join(COLUMNS))
    if header_at + 1 >= len(lines) or not re.fullmatch(r"\|(\s*:?-{3,}:?\s*\|)+", lines[header_at + 1].strip()):
        raise Refused("the table header must be followed by a |---| separator row")
    rows = []
    for line in lines[header_at + 2:]:
        if not line.strip():
            break
        if not line.strip().startswith("|"):
            raise Refused(f"text directly after the table: {line.strip()[:60]!r}")
        cells = split_row(line)
        if len(cells) != len(COLUMNS):
            raise Refused(f"a row has {len(cells)} cells, expected {len(COLUMNS)}: {line.strip()[:60]!r}")
        rows.append(dict(zip(COLUMNS, cells)))
    if not rows:
        raise Refused("the work-item table has no rows")
    for line in lines[:header_at]:
        if line.strip().startswith("|"):
            raise Refused(f"a table row before the table's header: {line.strip()[:60]!r}")
    end = header_at + 2 + len(rows)
    for line in lines[end:]:
        if line.strip().startswith("|"):
            raise Refused(f"a table row after the table's end (a blank line splits the table): {line.strip()[:60]!r}")
    seen = set()
    for row in rows:
        if not ID_SHAPE.fullmatch(row["ID"]):
            raise Refused(f"work item ID not in the form KB-<number>: {row['ID'][:30]!r}")
        if row["ID"] in seen:
            raise Refused(f"work item {row['ID']} appears twice")
        seen.add(row["ID"])
    return rows


def check_evidence(item_id, cell, review_dir):
    """Return (link_text, relative_path, None) if usable, else (None, None, reason)."""
    if cell.lower() == "none" or not cell:
        return None, None, "no evidence linked"
    m = LINK_SHAPE.fullmatch(cell)
    if not m:
        return None, None, "evidence cell is not a single Markdown link"
    target = m.group(2)
    parts = target.split("/")
    if len(parts) != 2 or parts[0] != "evidence" or not EVIDENCE_NAME.fullmatch(parts[1]):
        return None, None, (f"evidence link {clean(target)} is not a file name directly inside evidence/ "
                            "(letters, digits, dot, dash and underscore only)")
    path = review_dir / "evidence" / parts[1]
    try:
        listed = parts[1] in os.listdir(review_dir / "evidence")
    except OSError:
        listed = False
    if not listed and path.exists():
        return None, None, f"evidence link {clean(target)} does not match the file name's exact spelling"
    if path.is_symlink():
        return None, None, f"evidence link {clean(target)} is a symbolic link"
    if not path.exists():
        return None, None, f"evidence link {clean(target)} points to a file that does not exist"
    if not path.is_file():
        return None, None, f"evidence link {clean(target)} is not a regular file"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None, None, f"evidence file {clean(target)} cannot be read as text"
    if not re.search(r"(?<![\w-])" + re.escape(item_id) + r"(?![\w-])", text):
        return None, None, f"evidence file {clean(target)} does not name {item_id}"
    return m.group(1), target, None


def classify(row, review_dir):
    item = {"id": row["ID"], "title": row["Title"], "show": row["Show"], "for_goal": row["Goal"].lower() == "yes"}
    status = row["Status"]
    met = re.fullmatch(r"(0|[1-9]\d{0,2})/([1-9]\d{0,2})", row["Criteria met"])
    if status not in STATUSES:
        return "fix", item | {"why": f"status {clean(status)} is not one this tool knows, so it is not assumed finished"}
    if not met or int(met.group(1)) > int(met.group(2)):
        return "fix", item | {"why": "the acceptance-criteria count is missing or not readable, so it is not assumed finished"}
    done_n, all_n = int(met.group(1)), int(met.group(2))
    not_met = clean(row["Not met"])
    says_none = row["Not met"].lower() == "none"
    if (done_n < all_n and (says_none or not not_met)) or (done_n == all_n and not says_none):
        detail = ("does not say which" if done_n < all_n
                  else (f"lists {not_met}" if not_met else "is empty instead of none"))
        return "fix", item | {"why": f"status {status} with {done_n} of {all_n} criteria met, but its Not met column {detail}; "
                                     "the record disagrees with itself, so it is not assumed finished"}
    bad_goal = row["Goal"].lower() not in ("yes", "no")
    if bad_goal and not (status == "Done" and done_n == all_n):
        return "fix", item | {"why": "the Goal column is not yes or no, so it cannot be counted for the sprint goal"}
    if status != "Done" and done_n == all_n:
        crit = "its 1 acceptance criterion is" if all_n == 1 else f"all {all_n} acceptance criteria are"
        return "left", item | {"why": f"not finished: status is {status}, although {crit} recorded as met"}
    if status != "Done":
        return "left", item | {"why": f"not finished: status is {status}, {done_n} of {all_n} acceptance criteria met; still to do: {not_met}"}
    if done_n < all_n:
        return "left", item | {"why": f"partly finished: marked Done, but only {done_n} of {all_n} acceptance criteria met; missing: {not_met}. "
                                      "Decision needed: reopen the item, or agree with the product owner to change the criterion",
                               "partly": True}
    label, target, problem = check_evidence(row["ID"], row["Evidence"], review_dir)
    if problem:
        return "gap", item | {"why": problem}
    goal = row["Goal"].lower()
    if bad_goal:
        return "fix", item | {"why": "finished and evidenced, but the Goal column is not yes or no, so it cannot be placed in order"}
    if not re.fullmatch(r"[1-9]\d{0,2}", row["Priority"]):
        return "fix", item | {"why": "finished and evidenced, but the priority is not a whole number from 1, so it cannot be placed in order"}
    if not re.fullmatch(r"[1-9]\d?", row["Minutes"]) or int(row["Minutes"]) > MAX_MINUTES:
        return "fix", item | {"why": f"finished and evidenced, but it has no usable minutes allowance (a whole number from 1 to {MAX_MINUTES})"}
    return "agenda", item | {"goal": goal == "yes", "priority": int(row["Priority"]),
                             "minutes": int(row["Minutes"]), "link_label": label, "link": target}


def build(review_dir, time_box, opening, closing):
    source = review_dir / "completed.md"
    raw = source.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused("completed.md is not UTF-8 text")
    lines = text.split("\n")
    sprint, goal, note = read_settings(lines)
    rows = read_table(lines)
    if opening + closing >= time_box:
        raise Refused("the opening and closing take the whole time box")

    agenda, gaps, left, fix = [], [], [], []
    for row in rows:
        kind, item = classify(row, review_dir)
        {"agenda": agenda, "gap": gaps, "left": left, "fix": fix}[kind].append(item)
    agenda.sort(key=lambda i: (not i["goal"], i["priority"], int(i["id"][3:])))

    budget = time_box - opening - closing
    shown, timed_out, used = [], [], 0
    for item in agenda:
        if timed_out or used + item["minutes"] > budget:
            timed_out.append(item)
            continue
        shown.append(item)
        used += item["minutes"]
    if not shown:
        raise Refused("no item is completed, evidenced and fits the time box; nothing to demonstrate")

    out = []
    names = "; ".join(clean(i["title"]) for i in shown)
    out.append(f"# Sprint review agenda: {clean(sprint)}")
    out.append("")
    out.append(f"**Summary:** {len(shown)} finished, evidenced outcome{'' if len(shown) == 1 else 's'} to demonstrate in a {time_box}-minute review: {names}.")
    out.append("")
    out.append(f"- Sprint goal: {clean(goal)}")
    goal_items = [i for i in agenda + gaps + left + fix if i["for_goal"]]
    goal_shown = [i for i in shown if i["goal"]]
    why_not = ([f"{i['id']} (done, no evidence)" for i in gaps if i["for_goal"]]
               + [f"{i['id']} (partly finished)" if i.get("partly") else f"{i['id']} (not finished)" for i in left if i["for_goal"]]
               + [f"{i['id']} (record needs fixing)" for i in fix if i["for_goal"]]
               + [f"{i['id']} (over the time box)" for i in timed_out if i["goal"]])
    if goal_items:
        out.append(f"- Sprint goal status: {len(goal_shown)} of {len(goal_items)} "
                   f"{'item that serves' if len(goal_items) == 1 else 'items that serve'} the goal "
                   f"{'is' if len(goal_items) == 1 else 'are'} demonstrated today"
                   + (f"; not demonstrated: {', '.join(why_not)}." if why_not else "."))
    else:
        out.append("- Sprint goal status: no work item is marked as serving the sprint goal.")
    out.append(f"- Time box: {time_box} minutes. Planned: {opening} opening + {used} demonstrations + {closing} feedback = {opening + used + closing} minutes; "
               f"{budget} of the {time_box} are available for demonstrations.")
    out.append("- Ordering rule: items that serve the sprint goal first, then by business priority (1 first), then by ID. "
               "Items are added in that order until the next one does not fit; it and everything after it are left out for time.")
    out.append("- Entry rule: an item is on the agenda only if its status is Done, every acceptance criterion is met, "
               "and its evidence link opens a file in `evidence/` that names the item.")
    if note:
        out.append(f"- Data note: {clean(note)}")
    out.append(f"- Source: `completed.md` (first 16 hex characters of its sha256: {hashlib.sha256(raw).hexdigest()[:16]}), "
               "built by `participant/tools/review-agenda.py`.")
    out.append("")
    out.append("## Agenda")
    out.append("")
    out.append("| # | Minutes | Item | Outcome | Sprint goal | Evidence | What to show |")
    out.append("|---|---|---|---|---|---|---|")
    out.append(f"| 0 | {opening} | Opening | Sprint goal and what is on today's agenda | | | State the sprint goal and how much of it is shown today. |")
    for n, item in enumerate(shown, 1):
        out.append(f"| {n} | {item['minutes']} | {item['id']} | {clean(item['title'])} | {'yes' if item['goal'] else 'no'} | "
                   f"[{clean(item['link_label'])}]({item['link']}) | {clean(item['show'])} |")
    out.append(f"| {len(shown) + 1} | {closing} | Feedback | Questions and feedback from stakeholders | | | Ask what to change next sprint. |")
    out.append("")
    out.append("## Done, but no evidence (gap)")
    out.append("")
    out.append("The tracker records these as Done with every acceptance criterion met, but no evidence shows it, so they are not demonstrated. "
               "This is a finding for the team to fix, not something to hide: the item's owner adds the evidence, or the item is reopened.")
    out.append("")
    if gaps:
        for item in gaps:
            out.append(f"- {item['id']} {clean(item['title'])}: {item['why']}.")
    else:
        out.append("- None.")
    out.append("")
    out.append("## Left out")
    out.append("")
    out.append("### Not finished or partly finished")
    out.append("")
    if left:
        for item in left:
            out.append(f"- {item['id']} {clean(item['title'])}: {item['why']}.")
    else:
        out.append("- None.")
    out.append("")
    out.append("### Finished and evidenced, but over the time box")
    out.append("")
    if timed_out:
        first = timed_out[0]
        for item in timed_out:
            left_min = budget - used
            if item is first:
                what = (f"needs {item['minutes']} min, but only {left_min} of the {budget} demonstration minutes "
                        f"{'was' if left_min == 1 else 'were'} left")
            elif item["minutes"] > left_min:
                what = (f"comes after {first['id']} in the ordering rule, and needs {item['minutes']} min, "
                        f"more than the {left_min} left")
            else:
                what = (f"would fit in the {left_min} min left, but comes after {first['id']}, which did not fit; "
                        "the rule keeps the order rather than letting a lower-ranked item jump ahead")
            out.append(f"- {item['id']} {clean(item['title'])} ({item['minutes']} min, priority {item['priority']}"
                       f"{', sprint goal' if item['goal'] else ''}): {what}. "
                       f"Evidence: [{clean(item['link_label'])}]({item['link']}).")
    else:
        out.append("- None.")
    out.append("")
    out.append("### Record needs fixing before it can be placed")
    out.append("")
    if fix:
        out.append("These records are incomplete or contradict themselves, so the tool does not assume they are finished or guess where they go. "
                   "Fix `completed.md` and rerun.")
        out.append("")
        for item in fix:
            out.append(f"- {item['id']} {clean(item['title'])}: {item['why']}.")
    else:
        out.append("- None.")
    out.append("")
    return "\n".join(out)


INLINE = re.compile(r"\\(.)|\*\*(.+?)\*\*|`([^`]+)`|\[((?:\\.|[^\]\\])+)\]\(([^()\s]+)\)")


def inline_html(text):
    def rep(m):
        if m.group(1) is not None:
            return html.escape(m.group(1))
        if m.group(2) is not None:
            return f"<strong>{inline_html(m.group(2))}</strong>"
        if m.group(3) is not None:
            return f"<code>{html.escape(m.group(3))}</code>"
        href = m.group(5)
        if not re.fullmatch(r"evidence/" + EVIDENCE_NAME.pattern, href):
            return html.escape(m.group(0))
        return f'<a href="{html.escape(href, quote=True)}">{inline_html(m.group(4))}</a>'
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
    """Turn the agenda Markdown (the small subset this tool writes) into a page."""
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
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline_html(lines[i][2:])}</li>")
                i += 1
            body.append("<ul>" + "".join(items) + "</ul>")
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
            "<style>body{font-family:system-ui,sans-serif;max-width:62em;margin:2em auto;padding:0 1em;line-height:1.45;color:#1f1f1f}"
            "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:.35em .5em;text-align:left;vertical-align:top}"
            "th{background:#f3f1ea}code{font-family:Menlo,monospace}h2{margin-top:1.6em}</style></head><body>\n"
            + "\n".join(body) + "\n<p><em>Generated from agenda.md; edit completed.md and rerun the tool instead of editing this page.</em></p>\n</body></html>\n")


def write_whole(path, text):
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--review-dir", default=str(REVIEW), help="folder holding completed.md and evidence/")
    ap.add_argument("--time-box", type=int, default=30)
    ap.add_argument("--opening", type=int, default=2)
    ap.add_argument("--closing", type=int, default=5)
    ap.add_argument("--stdout", action="store_true", help="print agenda.md instead of writing files")
    args = ap.parse_args()
    review_dir = Path(args.review_dir).resolve()
    try:
        if not (1 <= args.time_box <= 240 and 0 <= args.opening <= 60 and 0 <= args.closing <= 60):
            raise Refused("time box must be 1-240 minutes; opening and closing 0-60")
        md = build(review_dir, args.time_box, args.opening, args.closing)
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
        write_whole(review_dir / "agenda.md", md)
        write_whole(review_dir / "agenda.html", page)
    except OSError as e:
        print(f"REFUSED: could not write the agenda ({e.strerror}: {Path(e.filename or '?').name}).", file=sys.stderr)
        return 2
    print(f"written: agenda.md ({md.count(chr(10))} lines) and agenda.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
