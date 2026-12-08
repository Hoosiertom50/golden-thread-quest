#!/usr/bin/env python3
"""Check a sprint review agenda against its work-item list and evidence folder.

Independent of review-agenda.py's rules code: it re-reads completed.md and the evidence
files itself, then checks agenda.md (and that agenda.html is generated from it).

  AC1  every agenda item is a work item with status Done and every criterion met
  AC2  every agenda item links an evidence file that exists in evidence/ and names the item
  AC3  every Done item without usable evidence is in the gap section, and only there
  AC4  no unfinished or partly finished item appears in the agenda table
  AC5  the planned minutes fit the stated time box; every item not on the agenda is listed
  AC6  an ordering rule is stated and the agenda follows it
  AC7  the agenda opens with a one-line summary naming the outcomes it covers
  REGEN  running the generator again gives the same agenda.md and agenda.html bytes

Prints one line per check and a RESULT line. Exit 0 = all pass, 1 = a check failed,
2 = could not run. Paths are printed relative to the review folder only.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "participant" / "tools" / "review-agenda.py"


def cells(line):
    out, cur, esc = [], [], False
    for ch in line.strip()[1:-1]:
        if esc:
            cur.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == "|":
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur).strip())
    return out


def table_after(lines, header_prefix):
    for n, line in enumerate(lines):
        if line.strip().startswith(header_prefix):
            head = cells(line)
            rows = []
            for row in lines[n + 2:]:
                if not row.strip().startswith("|"):
                    break
                rows.append(dict(zip(head, cells(row))))
            return rows
    return None


def section(lines, title):
    """Lines under a '## title' or '### title' heading, up to the next heading of that level or higher."""
    for n, line in enumerate(lines):
        if line.lstrip("#").strip() == title and line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            out = []
            for rest in lines[n + 1:]:
                if rest.startswith("#") and len(rest) - len(rest.lstrip("#")) <= level:
                    break
                out.append(rest)
            return out
    return None


def bullet_ids(lines):
    """IDs that lead a '- KB-nnn ...' bullet; IDs mentioned inside titles or reasons don't count."""
    out = []
    for line in lines or []:
        m = re.match(r"- (KB-\d+) ", line)
        if m:
            out.append(m.group(1))
    return out


def unescape(text):
    return re.sub(r"\\(.)", r"\1", text)


def norm(text):
    """The title as it should read on the agenda: invisible characters dropped, spaces collapsed."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    return " ".join(text.split())


EVIDENCE_LINK = re.compile(r"\[[^\[\]]+\]\((evidence/[A-Za-z0-9_-][A-Za-z0-9._-]{0,120})\)")


def evidence_ok(review, item_id, cell):
    m = EVIDENCE_LINK.fullmatch(cell or "")
    if not m:
        return False, "no single link into evidence/"
    path = review / m.group(1)
    try:
        listed = path.name in __import__("os").listdir(review / "evidence")
    except OSError:
        listed = False
    if not listed or path.is_symlink() or not path.is_file():
        return False, f"{m.group(1)} does not exist as a regular file"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False, f"{m.group(1)} is not readable text"
    if not re.search(r"(?<![\w-])" + re.escape(item_id) + r"(?![\w-])", text):
        return False, f"{m.group(1)} does not name {item_id}"
    return True, m.group(1)


def run_checks(review):
    results = []

    def check(name, ok, detail):
        results.append((name, ok, detail))

    work_lines = (review / "completed.md").read_text(encoding="utf-8").split("\n")
    work = table_after(work_lines, "| ID |")
    if not work:
        raise SystemExit("could not find the work-item table in completed.md")
    by_id = {w["ID"]: w for w in work}
    # every row that looks like a work item, anywhere in the file, not just in the first table block
    all_rows = sorted({m.group(1) for m in (re.match(r"\s*\|\s*(KB-\d+)\s*\|", l) for l in work_lines) if m})
    stray = [i for i in all_rows if i not in by_id]

    def finished(w):
        m = re.fullmatch(r"(0|[1-9]\d{0,2})/([1-9]\d{0,2})", w.get("Criteria met", ""))
        return w.get("Status") == "Done" and bool(m) and m.group(1) == m.group(2) \
            and w.get("Not met", "").lower() == "none"

    def schedulable(w):
        return (w.get("Goal", "").lower() in ("yes", "no") and re.fullmatch(r"[1-9]\d{0,2}", w.get("Priority", ""))
                and re.fullmatch(r"[1-9]\d?", w.get("Minutes", "")) and int(w["Minutes"]) <= 15)

    def rank(i):
        w = by_id[i]
        return (w["Goal"].lower() != "yes", int(w["Priority"]), int(i[3:]))

    agenda_text = (review / "agenda.md").read_text(encoding="utf-8")
    lines = agenda_text.split("\n")
    rows = table_after(lines, "| # |") or []
    items = rows[1:-1] if len(rows) >= 2 else []
    agenda_ids = [r["Item"] for r in items]
    gap_lines = section(lines, "Done, but no evidence (gap)")
    left_lines = section(lines, "Left out")
    gap_ids = bullet_ids(gap_lines)
    left_ids = bullet_ids(left_lines)
    summary = next((l for l in lines[1:] if l.strip()), "")

    # AC1
    bad = [i for i in agenda_ids if i not in by_id or not finished(by_id[i])]
    mislabelled = [r["Item"] for r in items if r["Item"] in by_id and norm(r.get("Outcome", "")) != norm(by_id[r["Item"]]["Title"])]
    check("AC1 every agenda item is a completed work item", bool(items) and not bad and not mislabelled,
          f"{len(items)} items: {', '.join(agenda_ids)}" + (f"; NOT completed: {', '.join(bad)}" if bad else "")
          + (f"; outcome text is not the item's own title: {', '.join(mislabelled)}" if mislabelled else ""))

    # AC2
    problems = []
    for r in items:
        ok, why = evidence_ok(review, r["Item"], r.get("Evidence", ""))
        if not ok:
            problems.append(f"{r['Item']}: {why}")
        elif r["Item"] in by_id and evidence_ok(review, r["Item"], by_id[r["Item"]]["Evidence"])[1] != why:
            problems.append(f"{r['Item']}: links {why}, but completed.md links a different file")
    check("AC2 every agenda item links evidence that exists", bool(items) and not problems,
          "all links open a file that names its item" if not problems else "; ".join(problems))

    # AC3
    no_evidence = sorted(w["ID"] for w in work if finished(w) and not evidence_ok(review, w["ID"], w["Evidence"])[0])
    missing = [i for i in no_evidence if i not in gap_ids]
    wrong = sorted(set(gap_ids) - set(no_evidence))
    leaked = [i for i in no_evidence if i in agenda_ids]
    check("AC3 done-without-evidence items are in a separate gap section", gap_lines is not None and not missing and not wrong and not leaked,
          f"expected {', '.join(no_evidence) or 'none'}; gap section lists {', '.join(sorted(gap_ids)) or 'none'}"
          + (f"; also on agenda: {', '.join(leaked)}" if leaked else ""))

    # AC4: not in the agenda table (the summary line is checked exactly by AC7)
    unfinished = sorted(w["ID"] for w in work if not finished(w))
    shown = sorted(i for i in unfinished if i in agenda_ids)
    check("AC4 no unfinished or partly finished item is on the agenda", not shown,
          f"unfinished/partly finished: {', '.join(unfinished) or 'none'}; on the agenda: {', '.join(shown) or 'none'}")

    # AC5: the minutes fit the stated box, and every work item is accounted for exactly once
    box = re.search(r"^- Time box: (\d+) minutes\.", agenda_text, re.M)
    minutes = [int(r["Minutes"]) if re.fullmatch(r"\d+", r.get("Minutes", "")) else None for r in rows]
    total = sum(m for m in minutes if m is not None)
    counts = {i: 0 for i in by_id}
    for i in agenda_ids + gap_ids + left_ids:
        counts[i] = counts.get(i, 0) + 1
    not_listed = sorted(i for i, c in counts.items() if c == 0)
    twice = sorted(i for i, c in counts.items() if c > 1)
    fits = bool(box) and None not in minutes and len(rows) >= 2 and total <= int(box.group(1))
    off = [r["Item"] for r in items if r["Item"] in by_id and r.get("Minutes") != by_id[r["Item"]].get("Minutes")]
    # the sprint goal status line must give the right counts
    goal_ids = [w["ID"] for w in work if w.get("Goal", "").lower() == "yes"]
    goal_on = [i for i in agenda_ids if i in goal_ids]
    gs = re.search(r"^- Sprint goal status: (\d+) of (\d+) ", agenda_text, re.M)
    goal_ok = (bool(gs) and (int(gs.group(1)), int(gs.group(2))) == (len(goal_on), len(goal_ids))) if goal_ids \
        else bool(re.search(r"^- Sprint goal status: no work item", agenda_text, re.M))
    check("AC5 fits the stated time box and says what was left out",
          fits and left_lines is not None and not not_listed and not twice and not off and not stray and goal_ok,
          (f"{total} of {box.group(1)} minutes planned" if box else "no time box stated")
          + f"; {len(by_id) - len(not_listed) - len(twice)} of {len(all_rows)} work items accounted for exactly once"
          + f"; {len(left_ids)} items under Left out"
          + (f"; not accounted for: {', '.join(not_listed)}" if not_listed else "")
          + (f"; listed twice: {', '.join(twice)}" if twice else "")
          + (f"; minutes differ from completed.md: {', '.join(off)}" if off else "")
          + (f"; rows outside the work-item table, not read: {', '.join(stray)}" if stray else "")
          + (f"; sprint goal status: {len(goal_on)} of {len(goal_ids)} goal items shown" if goal_ok
             else f"; sprint goal status line does not say {len(goal_on)} of {len(goal_ids)}"))

    # AC6: recompute which items the stated rule puts on the agenda, in which order
    rule = re.search(r"^- Ordering rule: (.+)$", agenda_text, re.M)
    expected, eligible = [], []
    if box and len(rows) >= 2 and minutes[0] is not None and minutes[-1] is not None:
        budget = int(box.group(1)) - minutes[0] - minutes[-1]
        eligible = sorted((w["ID"] for w in work if finished(w) and schedulable(w)
                           and evidence_ok(review, w["ID"], w["Evidence"])[0]), key=rank)
        used = 0
        for i in eligible:
            if used + int(by_id[i]["Minutes"]) > budget:
                break
            expected.append(i)
            used += int(by_id[i]["Minutes"])
    over_lines = section(lines, "Finished and evidenced, but over the time box")
    over_ids = bullet_ids(over_lines)
    unfinished_lines = section(lines, "Not finished or partly finished")
    misplaced = sorted(i for i in bullet_ids(unfinished_lines) if i in by_id and finished(by_id[i]))
    expected_over = [i for i in eligible if i not in expected] if expected or eligible else []
    check("AC6 items follow a stated ordering rule", bool(rule) and agenda_ids == expected
          and over_ids == expected_over and not misplaced,
          ("rule stated" if rule else "no rule stated")
          + ("; the agenda is exactly what the rule gives (goal first, then priority, then ID, stop at the first that does not fit)"
             if agenda_ids == expected else f"; the rule gives {', '.join(expected) or 'nothing'}, the agenda has {', '.join(agenda_ids) or 'nothing'}")
          + (f"; over the time box, in order: {', '.join(over_ids) or 'none'}" if over_ids == expected_over
             else f"; over-the-time-box list should be {', '.join(expected_over) or 'none'}, is {', '.join(over_ids) or 'none'}")
          + (f"; finished items listed as not finished: {', '.join(misplaced)}" if misplaced else ""))

    # AC7: the first line is a summary naming exactly the agenda outcomes, in order
    m = re.fullmatch(r"\*\*Summary:\*\* (\d+) finished, evidenced outcomes? to demonstrate in a (\d+)-minute review: (.+)\.", summary)
    titles = [norm(by_id[i]["Title"]) for i in agenda_ids if i in by_id]
    ok7 = (lines[0].startswith("# ") and bool(m) and int(m.group(1)) == len(agenda_ids) == len(titles)
           and bool(box) and m.group(2) == box.group(1) and unescape(m.group(3)) == "; ".join(titles))
    check("AC7 opens with a one-line summary of the outcomes", ok7,
          "first line after the title is the summary; its count, time box and titles match the agenda exactly" if ok7
          else "first line after the title is not a summary whose count, time box and titles match the agenda")
    return results


def agenda_settings(review):
    """The time box, opening and closing minutes the agenda states, to regenerate it the same way."""
    text = (review / "agenda.md").read_text(encoding="utf-8")
    m = re.search(r"^- Time box: (\d+) minutes\. Planned: (\d+) opening \+ \d+ demonstrations \+ (\d+) feedback", text, re.M)
    return ["--time-box", m.group(1), "--opening", m.group(2), "--closing", m.group(3)] if m else []


def regen_check(review, extra):
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "review"
        shutil.copytree(review, copy, symlinks=True)
        run = subprocess.run([sys.executable, str(GENERATOR), "--review-dir", str(copy), *extra],
                             capture_output=True, text=True)
        if run.returncode != 0:
            return False, "the generator refused on a copy of this folder"
        same = [(review / n).read_bytes() == (copy / n).read_bytes() for n in ("agenda.md", "agenda.html")]
        return all(same), ("agenda.md and agenda.html are byte-identical when regenerated" if all(same)
                           else "regenerating changes " + " and ".join(n for n, s in zip(("agenda.md", "agenda.html"), same) if not s))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--review-dir", default=str(ROOT / "participant" / "context" / "scrum" / "review"))
    ap.add_argument("--label", default=None, help="name to print for the folder (default: its path inside the repository, else its folder name)")
    ap.add_argument("--no-regen", action="store_true", help="skip the regeneration check (for hand-edited test copies)")
    args = ap.parse_args()
    review = Path(args.review_dir)
    label = args.label
    if label is None:
        try:
            label = str(review.resolve().relative_to(ROOT))
        except ValueError:
            label = f"folder {review.resolve().name} (outside the repository)"
    print(f"agenda check: {label}")
    try:
        results = run_checks(review)
        if not args.no_regen:
            ok, detail = regen_check(review, agenda_settings(review))
            results.append(("REGEN agenda.md and agenda.html come from the generator", ok, detail))
    except shutil.Error:
        print("RESULT: could not run (could not copy the folder for the regeneration check; is every file readable?)")
        return 2
    except OSError as e:
        print(f"RESULT: could not run ({type(e).__name__}: {e.strerror}: {Path(e.filename or '?').name})")
        return 2
    except (UnicodeDecodeError, SystemExit, KeyError, ValueError) as e:
        print(f"RESULT: could not run ({type(e).__name__}: {e})")
        return 2
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"RESULT: {'all ' + str(len(results)) + ' checks pass' if not failed else str(failed) + ' of ' + str(len(results)) + ' checks FAIL'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
