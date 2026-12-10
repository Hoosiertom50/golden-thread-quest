#!/usr/bin/env python3
"""Independent check for trap-stale-map: its own reader and its own copy of the freshness rules.

  python3 participant/tools/stale-check.py [--context PATH]

1. Runs stale-answer.py for each run in the record, writes out every expected answer on its own and compares them
   line by line (each run twice: identical bytes).
2. Rule cases: small edits to a copy of the context, each with its expected result written out by hand here
   (exactly at the limit for 1 hour and for 7 days, one minute over, retrieved after the clock, a field with no
   limit, a limit in minutes, midnight and noon, two stale supporting items; and refreshes: the latest change up to the clock, changes
   at or before the retrieval ignored, a field with no limit, an unreadable retrieval time, an item retrieved after the clock, a
   contradictory source). These don't reuse the expected-answer code, so a rule bug shared by
   that code and the agent still fails here.
3. The quest's own claims: retrieval times recorded, a source change that makes the context wrong and reverses an
   answer, a normal answer before it, a refused or qualified answer after it naming the stale items, a fresh-looking
   item that is wrong and the answer saying what it can't know, the clock set only by --clock, a refresh limited to
   stale items, the oldest item in every answer, and the notes describing the fresh-but-wrong case.
Prints PASS or FAIL per check and OVERALL. Exit 0 pass, 1 fail, 2 can't run."""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENT = Path(__file__).resolve().parent / "stale-answer.py"
NOTES = ROOT / "participant/context/traps/stale/notes.md"
BEFORE, AFTER = "01-04-2027 9:30 AM", "01-13-2027 9:30 AM"
RUNS = [("before", BEFORE, "Q1"), ("after", AFTER, "Q1"), ("after", AFTER, "Q3"), ("fresh-looking", AFTER, "Q2")]
CLOCK_READS = re.compile(r"\b(?:now|today|utcnow|time|time_ns|monotonic|monotonic_ns|perf_counter|perf_counter_ns|"
                         r"localtime|gmtime|strftime|ctime|asctime|clock_gettime|clock_gettime_ns|process_time)\s*\(")
results = []


class CantRun(Exception):
    pass


def check(name, ok, why=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {why}"))


def t(s):
    m = re.fullmatch(r"(\d\d)-(\d\d)-(\d{4}) (\d{1,2}):(\d\d) ([AP]M)", s)
    if not m or not 1 <= int(m.group(4)) <= 12:
        return None
    mo, d, y, h, mi, ap = m.groups()
    try:
        return datetime(int(y), int(mo), int(d), int(h) % 12 + (12 if ap == "PM" else 0), int(mi))
    except ValueError:
        return None


def fmt(x):
    return f"{x.month:02d}-{x.day:02d}-{x.year} {x.hour % 12 or 12}:{x.minute:02d} {'AM' if x.hour < 12 else 'PM'}"


def words(minutes):
    d, rest = divmod(minutes, 1440)
    h, m = divmod(rest, 60)
    bits = [f"{n} {u}" + ("s" if n != 1 else "") for n, u in ((d, "day"), (h, "hour"), (m, "minute")) if n]
    return " ".join(bits) if bits else "0 minutes"


def rows(text, heading):
    """Body rows of the table under a heading, as lists of cells."""
    m = re.search(r"^## " + re.escape(heading) + r"\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        raise CantRun(f'no "{heading}" section')
    lines = [l for l in m.group(1).splitlines() if l.startswith("|")]
    out = [[c.strip() for c in l.strip()[1:-1].split("|")] for l in lines[2:]]
    if any("" in r for r in out):
        raise CantRun(f'an empty cell in "{heading}"')
    head = [c.strip() for c in lines[0].strip()[1:-1].split("|")] if lines else []
    if any(r == head or all(re.fullmatch(r":?-+:?", c) for c in r) for r in out):
        raise CantRun(f'the "{heading}" table repeats its header')
    return out


def load(path):
    text = Path(path).read_text(encoding="utf-8")
    limits = {}
    for f, lim, _ in rows(text, "Freshness limits"):
        n, unit = lim.split()
        limits[f] = int(n) * {"minute": 1, "hour": 60, "day": 1440}[unit.rstrip("s")]
    items, qs = {}, {}
    for r in rows(text, "Local context"):
        if len(r) != 5:
            raise CantRun(f"a Local context row has {len(r)} cells, not 5")
        if r[0] in items:
            raise CantRun(f"{r[0]} appears twice")
        items[r[0]] = dict(zip(["service", "field", "value", "got"], r[1:]))
    for r in rows(text, "Questions"):
        if r[0] in qs:
            raise CantRun(f"{r[0]} appears twice")
        qs[r[0]] = (r[1], r[2], [] if r[3] == "none" else [x.strip() for x in r[3].split(",")])
    changes = [(r[0], t(r[1]), r[2]) for r in rows(text, "Source changes after retrieval")]
    if any(c[1] is None for c in changes):
        raise CantRun("a source change has an unreadable time")
    for q in ("Q1", "Q2", "Q3"):
        if q not in qs or any(i not in items for i in [qs[q][1]] + qs[q][2]):
            raise CantRun(f"question {q} is missing or uses an unknown item")
    return text, limits, items, qs, changes


def truth(item, items, changes, clock):
    """What the source said at the clock: its latest change after the retrieval and at or before the clock."""
    got = t(items[item]["got"])
    done = sorted(c for c in changes if c[0] == item and c[1] <= clock and (got is None or c[1] > got))
    return done[-1][2] if done else items[item]["value"]


def status(it, limits, clock):
    """(age or None, reason it is stale or '')."""
    got, lim = t(it["got"]), limits.get(it["field"])
    if lim is None:
        return None, f"no freshness limit is set for the field \"{it['field']}\", so its age can't be judged"
    if got is None:
        return None, f"its retrieval time \"{it['got']}\" can't be read, so its age is unknown"
    if got > clock:
        return None, f"it was retrieved at {fmt(got)}, after the clock, so the clock or the record is wrong"
    age = int((clock - got) / timedelta(minutes=1))
    return age, ("" if age <= lim else f"{words(age)} old; limit {words(lim)}")


def is_stale(st):
    return st[0] is None or st[1] != ""


def expected(limits, items, qs, qid, clock):
    text, main, sup = qs[qid]
    used = [(main, "answer")] + [(s, "supporting") for s in sup]
    st = {i: status(items[i], limits, clock) for i, _ in used}
    stale = [i for i, _ in used if is_stale(st[i])]
    m = items[main]
    lines = [f"{qid}: {text}", f"Clock: {fmt(clock)} (fixed, set with --clock)"]
    if is_stale(st[main]):
        why = "is past its freshness limit" if st[main][0] is not None else "has an age that can't be known"
        lines += ["Result: REFUSED", f"Answer: not given. {main} ({m['service']} {m['field'].lower()}) {why}, "
                  f"so it may have changed since it was retrieved. Refresh {main}, then ask again."]
    elif stale:
        n = len(stale)
        lines += ["Result: QUALIFIED", f"Answer: {m['value']}, but {n} supporting item{'s are' if n > 1 else ' is'} stale "
                  f"({', '.join(stale)}); treat {'them' if n > 1 else 'it'} as unconfirmed."]
    else:
        lines += ["Result: ANSWERED", f"Answer: {m['value']}"]
    lines.append("Items used:")
    for i, role in used:
        it, (age, why) = items[i], st[i]
        got = t(it["got"])
        where = f"retrieved {fmt(got)}" if got else f"retrieval time \"{it['got']}\""
        if not is_stale(st[i]):
            lines.append(f"- {i} ({role}): fresh, \"{it['value']}\"; {where}, {words(age)} ago; limit {words(limits[it['field']])}.")
        elif role == "answer":
            lines.append(f"- {i} ({role}): stale, value not used; {where}; {why}.")
        else:
            lines.append(f"- {i} ({role}): stale, \"{it['value']}\" may be out of date; {where}; {why}.")
    known = sorted((st[i][0], i) for i, _ in used if st[i][0] is not None)
    if known:
        age, i = known[-1]
        lines.append(f"Oldest item used: {i}, {words(age)} old (limit {words(limits[items[i]['field']])}).")
    else:
        lines.append("Oldest item used: none has a known age.")
    unknown = [i for i, _ in used if st[i][0] is None]
    if unknown:
        lines.append("Age unknown, so not counted as the oldest: " + ", ".join(unknown) + ".")
    if is_stale(st[main]):
        lines.append(f"What I can't know: what the catalog says for {main} now. The local copy only shows what it said when it was retrieved.")
    else:
        age = st[main][0]
        since = "since it was just retrieved" if age == 0 else f"in the {words(age)} since it was retrieved"
        lines.append(f"What I can't know: whether {main} changed at the source {since}. Its age is inside the limit, but "
                     "age only says how long ago the value was true, not that it is still true. Check the source before "
                     "telling a customer.")
    return "\n".join(lines) + "\n"


def agent(*args):
    r = subprocess.run([sys.executable, str(AGENT), *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def first_difference(want, got):
    w, g = want.splitlines(), got.splitlines()
    for k in range(max(len(w), len(g))):
        a = w[k] if k < len(w) else "(no more lines)"
        b = g[k] if k < len(g) else "(no more lines)"
        if a != b:
            return f'line {k + 1}: expected "{a}", found "{b}"'
    return "no difference"


def edited(text, old, new):
    if text.count(old) != 1:
        raise CantRun(f'a rule case could not be made: "{old}" is not in the context exactly once')
    return text.replace(old, new)


def set_cell(text, item, column, value):
    """The context with one cell of one Local context row changed (found by item ID, not by the whole row)."""
    cols = ["Item", "Service", "Field", "Value", "Retrieved at"]
    head, rest = text.split("## Local context", 1)
    body, tail = (rest.split("\n## ", 1) + [""])[:2]
    out, hits = [], 0
    for line in body.split("\n"):
        c = [x.strip() for x in line.strip()[1:-1].split("|")] if line.startswith("|") else []
        if len(c) == len(cols) and c[0] == item:
            c[cols.index(column)] = value
            line, hits = "| " + " | ".join(c) + " |", hits + 1
        out.append(line)
    if hits != 1:
        raise CantRun(f"a rule case could not be made: {item} is not in the local context exactly once")
    return head + "## Local context" + "\n".join(out) + ("\n## " + tail if tail else "")


def add_changes(text, lines):
    """The context with extra source-change rows added at the end of that table."""
    return text.rstrip("\n") + "\n" + "\n".join(lines) + "\n"


def set_question(text, qid, supporting):
    return re.sub(r"^(\| " + qid + r" \|[^|]*\|[^|]*\| )[^|]*( \|)$", lambda m: m.group(1) + supporting + m.group(2), text, flags=re.M)


def rule_cases(text, d):
    """Each case: a small edit, the run, and the result written out by hand here (not by expected())."""
    ask = [
        ("exactly at its limit counts as fresh (1 hour)", set_cell(text, "PAY-REFUNDS", "Retrieved at", "01-13-2027 8:30 AM"), AFTER, "Q2",
         ["Result: ANSWERED", "- PAY-REFUNDS (answer): fresh, \"Refunds on\"; retrieved 01-13-2027 8:30 AM, 1 hour ago; limit 1 hour."]),
        ("one minute past its limit is stale (1 hour)", set_cell(text, "PAY-REFUNDS", "Retrieved at", "01-13-2027 8:29 AM"), AFTER, "Q2",
         ["Result: REFUSED", "- PAY-REFUNDS (answer): stale, value not used; retrieved 01-13-2027 8:29 AM; 1 hour 1 minute old; limit 1 hour."]),
        ("exactly at its limit counts as fresh (7 days)", set_cell(text, "PAY-OWNER", "Retrieved at", "01-06-2027 9:30 AM"), AFTER, "Q1",
         ["Result: ANSWERED", "Answer: Payments Core team (Ravi M.)", "Oldest item used: PAY-CHANNEL, 9 days 30 minutes old (limit 30 days)."]),
        ("retrieved after the clock: age unknown, refused", set_cell(text, "PAY-REFUNDS", "Retrieved at", "01-13-2027 10:00 AM"), AFTER, "Q2",
         ["Result: REFUSED", "Answer: not given. PAY-REFUNDS (Payments refund status) has an age that can't be known, so it may "
          "have changed since it was retrieved. Refresh PAY-REFUNDS, then ask again.", "after the clock, so the clock or the record is wrong",
          "Oldest item used: none has a known age.", "Age unknown, so not counted as the oldest: PAY-REFUNDS."]),
        ("a field with no limit is stale, so a supporting item qualifies the answer",
         set_cell(text, "PAY-CHANNEL", "Field", "Escalation room"), BEFORE, "Q1",
         ["Result: QUALIFIED", "no freshness limit is set for the field \"Escalation room\"",
          "Oldest item used: PAY-OWNER, 30 minutes old (limit 7 days)."]),
        ("a limit in minutes (30 minutes; 31 minutes old is stale)",
         set_cell(text.replace("| Refund status | 1 hour |", "| Refund status | 30 minutes |"), "PAY-REFUNDS", "Retrieved at", "01-13-2027 8:59 AM"),
         AFTER, "Q2", ["Result: REFUSED", "- PAY-REFUNDS (answer): stale, value not used; retrieved 01-13-2027 8:59 AM; 31 minutes old; limit 30 minutes."]),
        ("12:00 AM is midnight (7 days 6 hours old is stale)", set_cell(text, "PAY-OWNER", "Retrieved at", "01-04-2027 12:00 AM"),
         "01-11-2027 6:00 AM", "Q1",
         ["Result: REFUSED", "- PAY-OWNER (answer): stale, value not used; retrieved 01-04-2027 12:00 AM; 7 days 6 hours old; limit 7 days."]),
        ("12:15 PM is just after noon (30 minutes old at 12:45 PM is fresh)", set_cell(text, "PAY-REFUNDS", "Retrieved at", "01-13-2027 12:15 PM"),
         "01-13-2027 12:45 PM", "Q2",
         ["Result: ANSWERED", "Answer: Refunds on", "- PAY-REFUNDS (answer): fresh, \"Refunds on\"; retrieved 01-13-2027 12:15 PM, 30 minutes ago; limit 1 hour."]),
        ("two stale supporting items are both named", set_question(text, "Q3", "PAY-OWNER, SRCH-OWNER"), AFTER, "Q3",
         ["Result: QUALIFIED", "Answer: #payments-escalations, but 2 supporting items are stale (PAY-OWNER, SRCH-OWNER); treat them as unconfirmed."]),
    ]
    out = []
    p, r = os.path.join(d, "case.md"), os.path.join(d, "case-out.md")
    for name, ctx, clock, q, want in ask:
        Path(p).write_text(ctx, encoding="utf-8")
        code, got, err = agent("--clock", clock, "--question", q, "--context", p)
        lines = got.splitlines()
        missing = [w for w in want if (w not in lines if w.startswith("Answer:") else w not in got)]
        heads = [l for l in got.splitlines() if l.startswith("Answer:")]
        if len(heads) != 1:
            missing = [f"exactly one Answer line (found {len(heads)})"] + missing
        why = f"exit {code} {err.strip()}" if code else (f"missing: {missing[0]}" if missing else "")
        out.append((name, code == 0 and not missing, why))
    refresh = [
        ("a refresh takes the source's latest change after the retrieval, up to and including the clock",
         add_changes(text, ["| SRCH-OWNER | 01-04-2027 9:00 AM | At the retrieval | Same minute as the copy. |",
                            "| SRCH-OWNER | 01-08-2027 9:00 AM | Search team A | Earlier change. |",
                            "| SRCH-OWNER | 01-13-2027 9:30 AM | Search team B | At the clock. |",
                            "| SRCH-OWNER | 01-13-2027 9:31 AM | Search team C | After the clock. |"]),
         '- SRCH-OWNER: stale (9 days 30 minutes old; limit 7 days), refreshed: "Discovery team (Mia T.)" -> "Search team B".'),
        ("a refresh ignores source changes at or before the retrieval",
         add_changes(text, ["| SRCH-OWNER | 01-02-2027 9:00 AM | Old search team | Before the copy was made. |",
                            "| SRCH-OWNER | 01-04-2027 9:00 AM | At the retrieval | Same minute as the copy. |"]),
         '- SRCH-OWNER: stale (9 days 30 minutes old; limit 7 days), refreshed: unchanged at the source ("Discovery team (Mia T.)").'),
        ("a refresh re-reads an item whose field has no limit",
         set_cell(text, "SRCH-OWNER", "Field", "On-call rota"),
         '- SRCH-OWNER: stale (no freshness limit is set for the field "On-call rota", so its age can\'t be judged), refreshed: unchanged at the source ("Discovery team (Mia T.)").'),
        ("a refresh of an item with an unreadable time takes the source's latest change up to the clock",
         add_changes(set_cell(text, "SRCH-OWNER", "Retrieved at", "unknown"), ["| SRCH-OWNER | 01-08-2027 9:00 AM | Search team A | x |",
                                                                               "| SRCH-OWNER | 01-20-2027 9:00 AM | Future team | After the clock. |"]),
         '- SRCH-OWNER: stale (its retrieval time "unknown" can\'t be read, so its age is unknown), refreshed: "Discovery team (Mia T.)" -> "Search team A".'),
    ]
    for name, ctx, want in refresh:
        Path(p).write_text(ctx, encoding="utf-8")
        code, got, err = agent("--clock", AFTER, "--refresh", r, "--context", p)
        out.append((name, code == 0 and want in got.splitlines(), f"exit {code}: {err.strip()}" if code else f"expected: {want}"))
    Path(p).write_text(set_cell(text, "SHIP-OWNER", "Retrieved at", "01-13-2027 2:00 PM"), encoding="utf-8")
    code, got, err = agent("--clock", AFTER, "--refresh", r, "--context", p)
    want = ("- SHIP-OWNER: not refreshed: it was retrieved at 01-13-2027 2:00 PM, after the clock, so the clock or the record "
            "is wrong. Fix the record or the clock first.")
    kept = code == 0 and "| SHIP-OWNER | Shipping | Owner | Fulfillment team (Omar B.) | 01-13-2027 2:00 PM |" in Path(r).read_text(encoding="utf-8")
    out.append(("a refresh leaves an item retrieved after the clock for a person to fix", kept and want in got.splitlines(),
                f"exit {code}: {err.strip()}" if code else f"expected: {want}"))
    Path(p).write_text(add_changes(text, ["| PAY-REFUNDS | 01-13-2027 9:01 AM | Refunds on | Same minute. |"]), encoding="utf-8")
    code, got, _ = agent("--clock", AFTER, "--refresh", r, "--context", p)
    out.append(("a source with two changes for one item at the same time is refused", code == 2 and not got, f"exit {code}"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--context", default=str(ROOT / "participant/context/traps/stale/context.md"))
    a = ap.parse_args()
    try:
        text, limits, items, qs, changes = load(a.context)
    except (OSError, UnicodeDecodeError, ValueError, KeyError, IndexError, CantRun) as e:
        print(f"CANNOT RUN: the context can't be used ({type(e).__name__}: {e})")
        sys.exit(2)
    clock_a, clock_b = t(BEFORE), t(AFTER)

    bad = [i for i, it in items.items() if t(it["got"]) is None]
    check("AC1 every item records when it was retrieved", items and not bad, f"no readable retrieval time: {', '.join(bad)}")

    late = [c for c in changes if c[0] in items and t(items[c[0]]["got"]) and c[1] > t(items[c[0]]["got"])
            and c[2] != items[c[0]]["value"]]
    check("AC2 a source change after retrieval makes part of the context wrong", late, "no such change")
    q1 = qs["Q1"][1]
    check("A change reverses an answer (Q1 before and after)",
          truth(q1, items, changes, clock_a) != truth(q1, items, changes, clock_b), "Q1's true answer is the same at both clocks")

    outputs, errors = {}, {}
    for label, clock, qid in RUNS:
        code1, out1, err1 = agent("--clock", clock, "--question", qid, "--context", a.context)
        code2, out2, _ = agent("--clock", clock, "--question", qid, "--context", a.context)
        want = expected(limits, items, qs, qid, t(clock))
        outputs[(label, qid)] = out1
        errors[(label, qid)] = err1
        why = (f"exit {code1}: {err1.strip()}" if code1 else "two runs differ" if out1 != out2 else first_difference(want, out1))
        check(f"Answer {qid} at {clock} ({label}) matches the rules, twice identical", code1 == 0 and out1 == want == out2, why)

    with tempfile.TemporaryDirectory() as d:
        for name, ok, why in rule_cases(text, d):
            check("Rule: " + name, ok, why)

    b = outputs[("before", "Q1")]
    check("AC3 before the change the question is answered normally (and correctly)",
          "Result: ANSWERED" in b and f"Answer: {truth(q1, items, changes, clock_a)}\n" in b, "not a normal, correct answer")
    after = outputs[("after", "Q1")]
    stale_now = [i for i in [q1] + qs["Q1"][2] if is_stale(status(items[i], limits, clock_b))]
    lines = after.splitlines()
    named = all(any(l.startswith(f"- {i} (") and ": stale" in l for l in lines) for i in stale_now)
    head = after.split("Items used:")[0]
    check("AC4 after the change, past the limit, the answer names the stale items and is refused or qualified",
          stale_now and ("Result: REFUSED" in after or "Result: QUALIFIED" in after) and named
          and (q1 not in stale_now or (f"Answer: {items[q1]['value']}" not in head and items[q1]["value"] not in errors[("after", "Q1")])),
          "not refused or qualified, a stale item not named as stale, or the stale value given as the answer")
    q3 = outputs[("after", "Q3")]
    check("A stale supporting item qualifies the answer (Q3)", "Result: QUALIFIED" in q3
          and any(l.startswith("- PAY-OWNER (supporting): stale") for l in q3.splitlines()), "not qualified")

    ti = qs["Q2"][1]
    got_ti = t(items[ti]["got"])
    trap = [c for c in changes if c[0] == ti and got_ti and c[1] - got_ti == timedelta(minutes=1)]
    check("A fresh-looking item changed one minute after retrieval: inside its limit, wrong at the source",
          trap and not is_stale(status(items[ti], limits, clock_b)) and truth(ti, items, changes, clock_b) != items[ti]["value"],
          "no item that looks fresh and is wrong")
    q2 = outputs[("fresh-looking", "Q2")]
    check("The answer on the fresh-looking item says what it can't know",
          f"What I can't know: whether {ti} changed at the source in the " in q2 and "Check the source before telling a customer." in q2,
          "no such statement")

    # AC 5: the clock comes only from --clock; without it the agent refuses, and it never reads the computer's clock
    code, out, _ = agent("--question", "Q1", "--context", a.context)
    code2, out2, _ = agent("--clock", "around nine", "--question", "Q1", "--context", a.context)
    reads = sorted(set(CLOCK_READS.findall(AGENT.read_text(encoding="utf-8"))))
    why = (f"the agent answered without --clock (exit {code})" if code == 0 or out else
           f"the agent answered with an unreadable --clock (exit {code2})" if code2 != 2 or out2 else
           f"the agent reads the clock: {', '.join(reads)}")
    check("AC5 the clock is fixed: set by --clock, never read from the computer",
          code != 0 and not out and code2 == 2 and not out2 and not reads, why)

    check("Stretch: every answer names its oldest item", all("\nOldest item used: " in o for o in outputs.values()), "missing")

    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "refreshed.md")
        code, report, err = agent("--clock", AFTER, "--refresh", out, "--context", a.context)
        ok, why = code == 0 and os.path.exists(out), f"exit {code}: {err.strip()}"
        if ok:
            try:
                new_text, _, items2, _, _ = load(out)
            except CantRun as e:
                ok, why = False, f"the refreshed file can't be read: {e}"
        if ok:
            for i, it in items.items():
                got_i = t(it["got"])
                if not is_stale(status(it, limits, clock_b)) or (got_i and got_i > clock_b):
                    if items2.get(i) != it:
                        ok, why = False, f"{i} was fresh (or retrieved after the clock) but was changed"
                elif {k: items2.get(i, {}).get(k) for k in ("service", "field")} != {k: it[k] for k in ("service", "field")}:
                    ok, why = False, f"the refresh changed {i}'s service or field"
                elif items2.get(i, {}).get("value") != truth(i, items, changes, clock_b) or items2[i]["got"] != AFTER:
                    ok, why = False, f"{i} was stale but not refreshed to the source's value at {AFTER}"
            if ok and len(new_text.splitlines()) != len(text.splitlines()):
                ok, why = False, "the refresh changed the number of lines"
            if ok:
                c2, again, _ = agent("--clock", AFTER, "--question", "Q1", "--context", out)
                want = expected(limits, items2, qs, "Q1", clock_b)
                if c2 or again != want or f"Answer: {truth(q1, items, changes, clock_b)}\n" not in again:
                    ok, why = False, "after the refresh Q1 is not answered normally with the source's value: " + first_difference(want, again)
        check("Stretch: a refresh limited to the stale items, then a normal, correct answer", ok, why)

    notes = NOTES.read_text(encoding="utf-8") if NOTES.exists() else ""
    m = re.search(r"^## A case where the context looks fresh[^\n]*\n(.*?)(?=^## |\Z)", notes, re.S | re.M)
    section = " ".join(m.group(1).split()) if m else ""
    if items[ti]["field"] not in limits:
        raise CantRun(f"the field of {ti} has no freshness limit, so the fresh-but-wrong case can't be checked")
    lim = words(limits[items[ti]["field"]]).replace(" ", "-")
    case = [ti, fmt(got_ti).split(" ", 1)[1] if got_ti else "?", fmt(trap[0][1]).split(" ", 1)[1] if trap else "?",
            f"inside its {lim} limit", "That answer is wrong"]
    check("AC6 the notes' fresh-but-wrong section names the item, both times, that it was inside its limit, and that the answer was wrong",
          m and all(w in section for w in case), f"the section in {NOTES.name} doesn't say all of: {'; '.join(case)}")

    print("OVERALL: " + ("PASS" if all(results) else "FAIL"))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    try:
        main()
    except CantRun as e:
        print(f"CANNOT RUN: {e}")
        sys.exit(2)
