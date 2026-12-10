#!/usr/bin/env python3
"""Answer a question from local context, saying how old the context is (quest trap-stale-map).

  python3 participant/tools/stale-answer.py --clock "01-13-2027 9:30 AM" --question Q1
  python3 participant/tools/stale-answer.py --clock "01-13-2027 9:30 AM" --refresh OUT.md

The clock is always given; the computer's clock is never read, so the same context and clock always give the
same answer. Answering reads only the "Freshness limits", "Local context" and "Questions" sections. A refresh also
reads "Source changes after retrieval" (standing in for the catalog) and writes OUT.md with only the stale items
re-read (past their limit, or with an age that can't be known; one retrieved after the clock is left for a person to fix).

Rules, per item used: fresh when its age is at most its field's limit; stale when older, or when its age can't be
known (no limit for its field, an unreadable retrieval time, or one after the clock).
  - the answer item is stale -> REFUSED: the value is not given; refresh it and ask again
  - only a supporting item is stale -> QUALIFIED: answered, the stale item named and marked unconfirmed
  - everything fresh -> ANSWERED
Every answer names its oldest item and says what age can't show.
Exit codes: 0 answered, qualified, refused or refreshed; 2 the input can't be used (nothing answered or written)."""
import argparse
import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "participant/context/traps/stale/context.md"
TIME = re.compile(r"([0-9]{2})-([0-9]{2})-([0-9]{4}) (0?[1-9]|1[0-2]):([0-5][0-9]) (AM|PM)")
LIMIT = re.compile(r"([1-9][0-9]*) (minute|hour|day)s?")
UNIT = {"minute": 1, "hour": 60, "day": 1440}
LIMITS = ["Field", "Limit", "Why this limit"]
ITEMS = ["Item", "Service", "Field", "Value", "Retrieved at"]
QUESTIONS = ["Question", "Text", "Answer item", "Supporting items"]
CHANGES = ["Item", "Changed at", "New value", "What happened"]


class Unusable(Exception):
    pass


def when(text):
    """A time as written (MM-DD-YYYY h:mm AM), or None if it can't be read."""
    m = TIME.fullmatch(text)
    if not m:
        return None
    mo, d, y, h, mi, ap = m.groups()
    try:
        return datetime.datetime(int(y), int(mo), int(d), int(h) % 12 + (12 if ap == "PM" else 0), int(mi))
    except ValueError:
        return None


def show_time(t):
    return f"{t.month:02d}-{t.day:02d}-{t.year} {t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def span(minutes):
    """An age or limit in words: 9 days 30 minutes, 1 hour, 0 minutes."""
    parts = []
    for name, size in (("day", 1440), ("hour", 60), ("minute", 1)):
        n, minutes = divmod(minutes, size)
        if n:
            parts.append(f"{n} {name}{'' if n == 1 else 's'}")
    return " ".join(parts) or "0 minutes"


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def sections(text):
    out, name = {}, None
    for n, line in enumerate(text.splitlines()):
        if line.startswith("## "):
            name = line[3:].strip()
            if name in out:
                raise Unusable(f'the section "{name}" appears twice')
            out[name] = []
        elif name and line.startswith("|"):
            out[name].append((n, line))
    return out


def table(s, where, header, needed=True):
    rows = s.get(where, [])
    if not rows:
        if needed:
            raise Unusable(f'the "{where}" table is missing')
        return []
    if cells(rows[0][1]) != header:
        raise Unusable(f'the "{where}" table must have the columns {" | ".join(header)}')
    body = []
    for n, line in rows[2:]:
        c = cells(line)
        if len(c) != len(header):
            raise Unusable(f'a row in "{where}" has {len(c)} cells, not {len(header)}: {line.strip()}')
        if any(x == "" for x in c):
            raise Unusable(f'a row in "{where}" has an empty cell: {line.strip()}')
        if c == header or all(re.fullmatch(r":?-+:?", x) for x in c):
            raise Unusable(f'the "{where}" table repeats its header; keep it as one table')
        body.append(dict(zip(header, c), line=n))
    return body


def read(path, with_source=False):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unusable(f"can't read {path.name} ({type(e).__name__})")
    s = sections(text)
    limits = {}
    for r in table(s, "Freshness limits", LIMITS):
        m = LIMIT.fullmatch(r["Limit"])
        if not m:
            raise Unusable(f'the limit for {r["Field"]} must read like "7 days", "1 hour" or "30 minutes", not "{r["Limit"]}"')
        if r["Field"] in limits:
            raise Unusable(f'the field {r["Field"]} has two limits')
        limits[r["Field"]] = int(m.group(1)) * UNIT[m.group(2)]
    items = {}
    for r in table(s, "Local context", ITEMS):
        if r["Item"] in items:
            raise Unusable(f'the item {r["Item"]} appears twice in the local context, so it contradicts itself')
        items[r["Item"]] = r
    questions = {}
    for r in table(s, "Questions", QUESTIONS):
        if r["Question"] in questions:
            raise Unusable(f'the question {r["Question"]} appears twice')
        support = [] if r["Supporting items"] == "none" else [x.strip() for x in r["Supporting items"].split(",")]
        used = [r["Answer item"]] + support
        if len(set(used)) != len(used):
            raise Unusable(f'question {r["Question"]} lists the same item twice')
        for i in used:
            if i not in items:
                raise Unusable(f'question {r["Question"]} uses {i}, which is not in the local context')
        questions[r["Question"]] = (r["Text"], r["Answer item"], support)
    changes = []
    if with_source:
        seen = set()
        for c in table(s, "Source changes after retrieval", CHANGES):
            at = when(c["Changed at"])
            if c["Item"] not in items or at is None:
                raise Unusable(f'a source change for {c["Item"]} names an unknown item or an unreadable time')
            if (c["Item"], at) in seen:
                raise Unusable(f'the source has two changes for {c["Item"]} at {show_time(at)}, so it contradicts itself')
            seen.add((c["Item"], at))
            changes.append((c["Item"], at, c["New value"]))
    return text, limits, items, questions, changes


def judge(item, limits, clock):
    """(fresh?, age in minutes or None, why it is stale)."""
    got, limit = when(item["Retrieved at"]), limits.get(item["Field"])
    if limit is None:
        return False, None, f'no freshness limit is set for the field "{item["Field"]}", so its age can\'t be judged'
    if got is None:
        return False, None, f'its retrieval time "{item["Retrieved at"]}" can\'t be read, so its age is unknown'
    if got > clock:
        return False, None, f"it was retrieved at {show_time(got)}, after the clock, so the clock or the record is wrong"
    age = int((clock - got).total_seconds() // 60)
    if age > limit:
        return False, age, f"{span(age)} old; limit {span(limit)}"
    return True, age, ""


def answer(qid, path, clock):
    _, limits, items, questions, _ = read(path)
    if qid not in questions:
        raise Unusable(f'there is no question "{qid}"')
    text, main, support = questions[qid]
    used = [(main, "answer")] + [(i, "supporting") for i in support]
    verdict = {i: judge(items[i], limits, clock) for i, _ in used}
    stale = [i for i, _ in used if not verdict[i][0]]
    result = "REFUSED" if main in stale else "QUALIFIED" if stale else "ANSWERED"
    m = items[main]
    out = [f"{qid}: {text}", f"Clock: {show_time(clock)} (fixed, set with --clock)", f"Result: {result}"]
    if result == "REFUSED":
        reason = "is past its freshness limit" if verdict[main][1] is not None else "has an age that can't be known"
        out.append(f"Answer: not given. {main} ({m['Service']} {m['Field'].lower()}) {reason}, so it may have changed "
                   f"since it was retrieved. Refresh {main}, then ask again.")
    elif result == "QUALIFIED":
        n = len(stale)
        out.append(f"Answer: {m['Value']}, but {n} supporting item{'s are' if n > 1 else ' is'} stale "
                   f"({', '.join(stale)}); treat {'them' if n > 1 else 'it'} as unconfirmed.")
    else:
        out.append(f"Answer: {m['Value']}")
    out.append("Items used:")
    for i, role in used:
        fresh, age, why = verdict[i]
        it = items[i]
        got = when(it["Retrieved at"])
        retrieved = f"retrieved {show_time(got)}" if got else f"retrieval time \"{it['Retrieved at']}\""
        if fresh:
            out.append(f"- {i} ({role}): fresh, \"{it['Value']}\"; {retrieved}, {span(age)} ago; limit {span(limits[it['Field']])}.")
        elif role == "answer":
            out.append(f"- {i} ({role}): stale, value not used; {retrieved}; {why}.")
        else:
            out.append(f"- {i} ({role}): stale, \"{it['Value']}\" may be out of date; {retrieved}; {why}.")
    dated = [(verdict[i][1], i) for i, _ in used if verdict[i][1] is not None]
    unknown = [i for i, _ in used if verdict[i][1] is None]
    if dated:
        age, i = max(dated)
        out.append(f"Oldest item used: {i}, {span(age)} old (limit {span(limits[items[i]['Field']])}).")
    else:
        out.append("Oldest item used: none has a known age.")
    if unknown:
        out.append(f"Age unknown, so not counted as the oldest: {', '.join(unknown)}.")
    if result == "REFUSED":
        out.append(f"What I can't know: what the catalog says for {main} now. The local copy only shows what it said when it was retrieved.")
    else:
        age = verdict[main][1]
        since = "since it was just retrieved" if age == 0 else f"in the {span(age)} since it was retrieved"
        out.append(f"What I can't know: whether {main} changed at the source {since}. Its age is inside the limit, but "
                   "age only says how long ago the value was true, not that it is still true. Check the source before "
                   "telling a customer.")
    return "\n".join(out) + "\n"


def refresh(path, clock, out_path):
    if out_path.resolve() == path.resolve():
        raise Unusable("the refresh must be written to a new file, not over the context it reads")
    if not out_path.parent.is_dir():
        raise Unusable(f"the folder for {out_path.name} doesn't exist")
    text, limits, items, _, changes = read(path, with_source=True)
    lines, done, kept, skipped = text.splitlines(keepends=True), [], [], []
    for i, it in items.items():
        fresh, age, why = judge(it, limits, clock)
        if fresh:
            kept.append(i)
            continue
        got = when(it["Retrieved at"])
        if got is not None and got > clock:
            skipped.append(f"- {i}: not refreshed: {why}. Fix the record or the clock first.")
            continue
        # what the source says at the clock: its latest change after the retrieval (any change, if the time is unknown)
        latest = [(at, new) for item, at, new in changes if item == i and at <= clock and (got is None or at > got)]
        new = max(latest)[1] if latest else it["Value"]
        lines[it["line"]] = f"| {i} | {it['Service']} | {it['Field']} | {new} | {show_time(clock)} |\n"
        change = f'"{it["Value"]}" -> "{new}"' if new != it["Value"] else f'unchanged at the source ("{new}")'
        done.append(f"- {i}: stale ({why}), refreshed: {change}.")
    try:
        out_path.write_text("".join(lines), encoding="utf-8")
    except OSError as e:
        raise Unusable(f"can't write {out_path.name} ({type(e).__name__})")
    return "\n".join([f"Refresh at {show_time(clock)} (fixed, set with --clock): only stale items are refreshed (past their limit, or with an age that can't be known)."]
                     + (done or ["- Nothing was stale."]) + skipped
                     + [f"Left alone, inside their limit: {', '.join(kept) if kept else 'none'}."]) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--clock", required=True, help='fixed clock, e.g. "01-13-2027 9:30 AM"')
    p.add_argument("--context", default=str(DEFAULT))
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--question")
    g.add_argument("--refresh", metavar="OUT")
    a = p.parse_args()
    clock = when(a.clock)
    try:
        if clock is None:
            raise Unusable(f'the clock "{a.clock}" must read like "01-13-2027 9:30 AM"')
        if a.question is not None:
            sys.stdout.write(answer(a.question, Path(a.context), clock))
        else:
            sys.stdout.write(refresh(Path(a.context), clock, Path(a.refresh)))
    except Unusable as e:
        print(f"REFUSED INPUT: {e}. Nothing was answered or written.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
