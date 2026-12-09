#!/usr/bin/env python3
"""Check a scope-change report against its snapshots, independently of the tool that wrote it.

This checker has its own reader for snapshots.md, its own copy of the matching and classification rules,
and its own way of writing out what each section of scope-change.md must say. It compares the report with
that line by line, section by section (blank lines, section order and line endings included): a missing,
extra, reordered or changed line fails the section it is in, and so the criteria that section carries.
It also reads scope-change.html on its own. Unless --no-regen is given, it runs the generator twice in a
scratch folder (both files byte-identical to the saved ones), and on an identical pair of snapshots built
from the start table (AC6: no change).
Exit 0 = every check passed, 1 = a check failed, 2 = could not run.
"""
import argparse
import datetime
import hashlib
import html.entities
import html.parser
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "participant" / "context" / "scrum" / "scope"
GENERATOR = ROOT / "participant" / "tools" / "scope-change.py"
S_HEAD = ["ID", "Title", "Points", "Criteria", "Description", "Assignee", "Status"]
L_HEAD = S_HEAD + ["Changed by", "Changed on"]
R_HEAD = ["ID", "Removed by", "Removed on"]
D_HEAD = ["ID", "Decision", "Decided by", "Decided on"]
KNOWN_STATUS = {"To Do", "In Progress", "In Review", "Done"}
PUNCT = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
SETTING_NAMES = ("Sprint", "Sprint goal", "Product owner", "Team capacity", "Data note")
# Formatting that never changes meaning: case, spacing, these marks. Everything else is compared.
FORMAT_MARKS = set(".,;:!?()\"'_\u201c\u201d\u201e\u201f\u00ab\u00bb\u2039\u203a\u2026")
DIGITS = "0123456789"
HTML_SPACE = " \t\n\r\f"  # the only characters a browser treats as blank between tags


def esc(value):
    """How the report writes free text: invisible characters dropped, spaces collapsed, Markdown marks escaped."""
    value = "".join(" " if c.isspace() else c for c in value)  # whitespace still separates words
    kept = "".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    kept = " ".join(kept.split())
    out = re.sub(r"([\\`*_\[\]<>|#!~@&$])", r"\\\1", kept)
    out = re.sub(r":(?=\S)", r"\\:", out)
    return re.sub(r"(?i)(?<![A-Za-z0-9])(www)\.", r"\1\\.", out)


def unpair(v, mark, longest):
    """One pass: a run of the mark (at most `longest` long) right before text, closed later by a run of exactly the same
    length right after text, is formatting; both runs go. Any other run of the mark stays as literal symbols."""
    out, k = [], 0
    while k < len(v):
        if v[k] != mark or (k > 0 and v[k - 1] == mark):
            out.append(v[k])
            k += 1
            continue
        j = k
        while j < len(v) and v[j] == mark:
            j += 1
        n = j - k
        close = None
        if (longest is None or n <= longest) and j < len(v) and not v[j].isspace():
            for e in range(j + 1, len(v) - n + 1):
                if v[e:e + n] == mark * n and v[e - 1] != mark and not v[e - 1].isspace() and (e + n == len(v) or v[e + n] != mark):
                    close = e
                    break
        if close is None:
            out.append(v[k:j])
            k = j
        else:
            out.append(v[j:close])
            k = close + n
    return "".join(out)


def word_list(value):
    """Tokens that carry meaning: runs of letters or digits (any script, apostrophes inside kept) and single
    symbols that aren't formatting marks."""
    value = "".join(" " if c.isspace() else c for c in value)  # whitespace still separates words
    v = "".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    v = unicodedata.normalize("NFC", v).casefold()
    for q in "’‘ʼ":
        v = v.replace(q, "'")
    for q in "–—−":
        v = v.replace(q, "-")
    # paired emphasis or code marks are formatting: drop the pair, keep what is inside (backticks first, then stars)
    for mark, longest in (("`", None), ("*", 3)):
        while True:
            stripped = unpair(v, mark, longest)
            if stripped == v:
                break
            v = stripped
    toks, k = [], 0
    while k < len(v):
        c = v[k]
        if c in DIGITS or (c == "." and k + 1 < len(v) and v[k + 1] in DIGITS and (k == 0 or not v[k - 1].isalnum())):
            # a number keeps a leading point and the points or commas between its digits: 5, .5 and 5.0 differ
            j = k + 1
            while j < len(v) and (v[j] in DIGITS or (v[j] in ".," and j + 1 < len(v) and v[j + 1] in DIGITS)):
                j += 1
            toks.append(v[k:j])
            k = j
        elif c.isalnum():
            j = k
            while j < len(v) and (v[j].isalnum() or (v[j] == "'" and j + 1 < len(v) and v[j + 1].isalnum() and j > k)):
                j += 1
            toks.append(v[k:j])
            k = j
        elif c == "!" and k + 1 < len(v) and v[k + 1] == "=":
            toks.append("!=")  # not equal: "!= 0" and "= 0" mean opposite things
            k += 2
        elif c.isspace() or c in FORMAT_MARKS:
            k += 1
        else:
            toks.append(c)
            k += 1
    return toks


def who_key(name):
    return " ".join(name.split()).casefold().rstrip(".")


def blank(value):
    return value.strip().casefold() == "none"


def as_date(text):
    try:
        return datetime.datetime.strptime(text, "%m-%d-%Y").date() if re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{4}", text) else None
    except ValueError:
        return None


def count(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def sgn(n):
    return ("+" if n > 0 else "") + str(n)


def idn(i):
    return int(i.split("-")[1])


def seen(value):
    """What a reader sees of a value: no invisible characters, composed accents, single spaces."""
    value = "".join(" " if c.isspace() else c for c in value)  # whitespace still separates words
    kept = "".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    return " ".join(unicodedata.normalize("NFC", kept).split())


def cells_of(line):
    """Cells of a table row; a backslash escapes only punctuation."""
    inner = line.strip()[1:-1]
    cells, buf, k = [], "", 0
    while k < len(inner):
        if inner[k] == "\\" and k + 1 < len(inner) and inner[k + 1] in PUNCT:
            buf += inner[k + 1]
            k += 2
            continue
        if inner[k] == "|":
            cells.append(seen(buf))
            buf = ""
        else:
            buf += inner[k]
        k += 1
    return cells + [seen(buf)]


def table_after(lines, heading_at, head, faults, where):
    """Rows of the table under a heading, as a list (duplicates kept so they can be reported)."""
    k = heading_at + 1
    while k < len(lines) and lines[k].strip() == "":
        k += 1
    if k >= len(lines) or cells_of(lines[k]) != head:
        faults.append(f"the {where} table's header is wrong")
        return []
    h = lines[k].strip()
    if lines[k].startswith(("\t", "    ", " \t", "  \t", "   \t")) or re.search(r"(?<!\\)(?:\\\\)+\|", lines[k]) \
            or not h.startswith("|") or not h.endswith("|") or h.endswith("\\|") or len(h) < 2:
        faults.append(f"the {where} table's header row is indented or has a backslash before a |")
    sep = lines[k + 1].strip() if k + 1 < len(lines) else ""
    if not re.fullmatch(r"\|(\s*:?-{3,}:?\s*\|)+", sep) or sep.count("|") != len(head) + 1:
        faults.append(f"the {where} table has no proper separator row")
    k += 2
    rows = []
    while k < len(lines) and lines[k].strip() and not lines[k].lstrip().startswith("#"):
        raw_line, t = lines[k], lines[k].strip()
        if raw_line.startswith(("\t", "    ", " \t", "  \t", "   \t")) or re.search(r"(?<!\\)(?:\\\\)+\|", raw_line) \
                or len(t) < 2 or not t.startswith("|") or not t.endswith("|") or t.endswith("\\|"):
            faults.append(f"a {where} row is not a plain table row (indented, not | ... |, or a backslash before a |)")
        c = cells_of(lines[k])
        if len(c) != len(head):
            faults.append(f"a {where} row has the wrong number of cells")
        else:
            rows.append(dict(zip(head, c)))
        k += 1
    while k < len(lines) and not lines[k].startswith("## "):
        if lines[k].lstrip().startswith("|"):
            faults.append(f"a row after the end of the {where} table would be lost")
        k += 1
    return rows


def read(path):
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    st, faults = {}, []
    if any(c.group(0)[1] == "#" or c.group(0)[1:] in html.entities.html5
           for c in re.finditer(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);", text)):
        faults.append("an HTML character code instead of the character itself")
    if re.search(r"<!--|</?[A-Za-z][A-Za-z0-9-]*(\s[^<>]*)?/?>", text):
        faults.append("an HTML tag or comment instead of plain text")
    for line in lines:
        m = re.match(r"- (Sprint goal|Sprint|Product owner|Team capacity|Data note): (.+)$", line.strip())
        if m:
            if m.group(1) in st:
                faults.append(f"the setting {m.group(1)} appears twice")
            st[m.group(1)] = seen(m.group(2))
    missing = [n for n in SETTING_NAMES if not st.get(n)]
    if missing:
        faults.append("missing setting(s) " + ", ".join(missing))
        return {"faults": faults}
    sp = re.fullmatch(r"([0-9]+), (\S+) to (\S+)", st["Sprint"])
    cap = re.fullmatch(r"([1-9][0-9]{0,2}) (points?)", st["Team capacity"])
    if cap and (cap.group(1) == "1") != (cap.group(2) == "point"):
        cap = None
    if not sp or not cap or not as_date(sp.group(2)) or not as_date(sp.group(3)) or blank(st["Product owner"]):
        faults.append("a setting can't be read")
        return {"faults": faults}
    at = {}
    for k, line in enumerate(lines):
        t = line.strip()
        for key, lead in (("s", "Start"), ("l", "Later")):
            hit = re.fullmatch(lead + r" snapshot \(([0-9-]{10})\)", t[3:]) if t.startswith("## ") else None
            if hit:
                if key in at:
                    faults.append("a section heading appears twice")
                at[key], st[key + "d"] = k, hit.group(1)
        for key, head in (("r", "## Removed since the start"), ("d", "## Description decisions")):
            if t == head:
                if key in at:
                    faults.append("a section heading appears twice")
                at[key] = k
    if set(at) != {"s", "l", "r", "d"} or not at["s"] < at["l"] < at["r"] < at["d"]:
        faults.append("the four sections are missing or out of order")
        return {"faults": faults}
    rows = {key: table_after(lines, at[key], head, faults, name) for key, head, name in
            (("s", S_HEAD, "start"), ("l", L_HEAD, "later"), ("r", R_HEAD, "removed"), ("d", D_HEAD, "decisions"))}
    for key, name in (("s", "start"), ("l", "later"), ("r", "removed"), ("d", "decisions")):
        ids = [r["ID"] for r in rows[key]]
        for i in sorted(set(ids)):
            if ids.count(i) > 1:
                faults.append(f"{i} appears twice in the {name} table")
    return {"faults": faults, "set": st, "num": sp.group(1), "first": sp.group(2), "last": sp.group(3), "cap": int(cap.group(1)),
            "S": {r["ID"]: r for r in rows["s"]}, "L": {r["ID"]: r for r in rows["l"]},
            "R": {r["ID"]: r for r in rows["r"]}, "D": {r["ID"]: r for r in rows["d"]},
            "sha": hashlib.sha256(raw).hexdigest()[:16]}


def usable(s):
    """Input the generator must refuse; the checker's own list of what makes a snapshot pair unusable."""
    bad = list(dict.fromkeys(s["faults"]))
    if "S" not in s:
        return bad
    d0, d1 = as_date(s["set"].get("sd", "")), as_date(s["set"].get("ld", ""))
    if not d0 or not d1 or not as_date(s["first"]) <= d0 <= d1 <= as_date(s["last"]):
        bad.append("the snapshot dates are not inside the sprint, in order")
        return bad
    inside = lambda t: as_date(t) is not None and d0 <= as_date(t) <= d1
    if not s["S"]:
        bad.append("the start snapshot has no items")
    for rows in (s["S"], s["L"]):
        for i, r in rows.items():
            if not re.fullmatch(r"KB-[1-9][0-9]{0,5}", i):
                bad.append(f"{i!r} is not an ID")
            if not re.fullmatch(r"0|[1-9][0-9]?", r["Points"]):
                bad.append(f"{i} has no usable estimate")
            if r["Status"] not in KNOWN_STATUS:
                bad.append(f"{i} has an unknown status")
            if "" in (r["Title"], r["Criteria"], r["Description"], r["Assignee"]):
                bad.append(f"{i} has an empty field")
    for i, r in s["L"].items():
        if "" in (r["Changed by"], r["Changed on"]) or blank(r["Changed by"]) != blank(r["Changed on"]) \
                or (not blank(r["Changed on"]) and not inside(r["Changed on"])):
            bad.append(f"{i}'s Changed by and Changed on don't agree or the date is outside the snapshots")
    for i, r in s["R"].items():
        if i not in s["S"] or i in s["L"]:
            bad.append(f"the removal record for {i} is for an item that isn't removed")
        if "" in (r["Removed by"], r["Removed on"]) or blank(r["Removed by"]) != blank(r["Removed on"]) \
                or (not blank(r["Removed on"]) and not inside(r["Removed on"])):
            bad.append(f"{i}'s Removed by and Removed on don't agree or the date is outside the snapshots")
    for i, r in s["D"].items():
        if i not in s["S"]:
            bad.append(f"the decision for {i} is for an item not in the start snapshot")
        elif i in s["L"] and word_list(s["S"][i]["Description"]) == word_list(s["L"][i]["Description"]):
            bad.append(f"the decision for {i} has no reworded description to decide on")
        if r["Decision"] not in ("clarification", "scope") or not r["Decided by"] or blank(r["Decided by"]) or not inside(r["Decided on"]):
            bad.append(f"the decision for {i} can't be read")
    return bad


def crit(text):
    if word_list(text) in (["none"], ["n", "/", "a"]):
        return []
    return [c.strip() for c in text.split(";") if word_list(c)]


def classify(a, b, call, po):
    """(kind, field, text) for every difference between the start and later record of one item.
    Kinds: M material, D needs a decision, N noise, P progress."""
    found = []
    if a["Points"] != b["Points"]:
        found.append(("M", "points", "Points: " + a["Points"] + " → " + b["Points"]))
    ca, cb = crit(a["Criteria"]), crit(b["Criteria"])
    ka, kb = [tuple(word_list(c)) for c in ca], [tuple(word_list(c)) for c in cb]
    if sorted(ka) != sorted(kb):
        for label, texts, mine, other in (("removed", ca, ka, kb), ("added", cb, kb, ka)):
            seen = {}
            for text, key in zip(texts, mine):
                seen[key] = seen.get(key, 0) + 1
                if seen[key] > other.count(key):
                    rep = " (a repeat)" if (key in other or mine.count(key) > 1) else ""
                    found.append(("M", "criteria", f'Criterion {label}{rep}: "' + esc(text) + '"'))
    elif esc(a["Criteria"]) != esc(b["Criteria"]):
        found.append(("N", "criteria", 'Criteria formatting or order only: "' + esc(a["Criteria"]) + '" → "' + esc(b["Criteria"]) + '"'))
    da, db = a["Description"], b["Description"]
    pair = '"' + esc(da) + '" → "' + esc(db) + '"'
    if word_list(da) != word_list(db):
        counts = call is not None and who_key(call["Decided by"]) == who_key(po) and not blank(b["Changed on"]) \
            and as_date(call["Decided on"]) >= as_date(b["Changed on"])
        if counts:
            if call["Decision"] == "scope":
                found.append(("M", "scope", f"Description reworded, a scope change (product owner's decision, {call['Decided on']}): " + pair))
            else:
                found.append(("N", "clarification", f"Description reworded, a clarification (product owner's decision, {call['Decided on']}): " + pair))
        else:
            found.append(("D", "description", "Description reworded, "
                          + ("no usable decision (see section 11)" if call is not None else "no decision recorded") + ": " + pair))
    elif esc(da) != esc(db):
        found.append(("N", "description", "Description formatting only: " + pair))
    if esc(a["Title"]) != esc(b["Title"]):
        found.append(("N", "title", 'Title: "' + esc(a["Title"]) + '" → "' + esc(b["Title"]) + '"'))
    if esc(a["Assignee"]) != esc(b["Assignee"]):
        found.append(("N", "assignee", "Assignee: " + esc(a["Assignee"]) + " → " + esc(b["Assignee"])))
    if a["Status"] != b["Status"]:
        found.append(("P", "status", "Status: " + a["Status"] + " → " + b["Status"]))
    return found


NOT_COUNTED = {"title": "a renamed item is the same item", "assignee": "who does the work doesn't change what is committed",
               "description": "the same words, only formatting changed", "criteria": "the same criteria, only formatting or order changed",
               "clarification": "the product owner recorded it as a clarification, which doesn't change what is committed"}


def and_list(parts):
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def expected(s):
    """Every section of the report, written out from the snapshots."""
    S, L, R, D, st = s["S"], s["L"], s["R"], s["D"], s["set"]
    po = st["Product owner"]
    ids = lambda pool: sorted(pool, key=idn)
    new = ids(set(L) - set(S))
    old = ids(set(S) - set(L))
    kept = ids(set(S) & set(L))
    d = {i: classify(S[i], L[i], D.get(i), po) for i in kept}
    kinds = {i: {k for k, _, _ in d[i]} for i in kept}
    mat = [i for i in kept if "M" in kinds[i]]
    dec = [i for i in kept if "D" in kinds[i]]
    noi = [i for i in kept if "M" not in kinds[i] and "N" in kinds[i]]
    prog = [i for i in kept if "P" in kinds[i]]
    same = [i for i in kept if not d[i]]
    p = lambda r: int(r["Points"])
    t0, t1 = sum(map(p, S.values())), sum(map(p, L.values()))
    plus, minus = sum(p(L[i]) for i in new), sum(p(S[i]) for i in old)
    moves = [(i, p(L[i]) - p(S[i])) for i in mat if p(L[i]) != p(S[i])]
    shift = sum(abs(m) for _, m in moves)
    gross = plus + minus + shift
    quiet = [i for i in mat if p(L[i]) == p(S[i])]
    by = lambda i: (L[i]["Changed by"], L[i]["Changed on"]) if i in L else ((R[i]["Removed by"], R[i]["Removed on"]) if i in R else ("none", "none"))
    show_by = lambda i: "not recorded" if blank(by(i)[0]) else esc(by(i)[0])
    show_on = lambda i: "not recorded" if blank(by(i)[1]) else by(i)[1]
    tl = lambda i: i + " " + esc(L[i]["Title"])
    ts = lambda i: i + " " + esc(S[i]["Title"])
    end = lambda t: t if t.endswith(".") else t + "."
    zero = lambda n: sgn(n) if n else "0"
    sec = {}

    if not (new or old or mat or dec or noi or prog):
        summ = (f"No change: the two snapshots record the same commitment, {count(len(S), 'item')} and {count(t0, 'point')}. "
                "Nothing was added, removed or materially changed.")
    elif not (new or old or mat or dec):
        summ = (f"No change to the commitment: nothing was added, removed or materially changed, and the total stays at "
                f"{count(t0, 'point')}. {len(noi)} {'item has' if len(noi) == 1 else 'items have'} noise differences and {count(len(prog), 'item')} moved status (neither is counted).")
    else:
        extra = []
        if quiet:
            extra.append(f"{count(len(quiet), 'more item' if moves else 'item')} changed {'its' if len(quiet) == 1 else 'their'} "
                         "criteria or scope without a re-estimate")
        if dec:
            extra.append(f"{len(dec)} {'description needs' if len(dec) == 1 else 'descriptions need'} the product owner's decision")
        if noi:
            extra.append(f"{len(noi)} {'item has' if len(noi) == 1 else 'items have'} noise differences (not counted)")
        summ = (f"The committed total went from {t0} to {count(t1, 'point')} (net {sgn(t1 - t0)}), {'but' if gross != abs(t1 - t0) else 'and'} the gross change was "
                f"{count(gross, 'point')}: {count(len(new), 'item')} added ({sgn(plus)}); {len(old)} removed ({sgn(-minus)}); {len(moves)} re-estimated "
                f"({', '.join(sgn(m) for _, m in moves) or '0'})." + ("".join([" ", "; ".join(extra), "."]) if extra else ""))
    sec["head"] = [f"# Sprint {s['num']} scope change between the snapshots of {st['sd']} and {st['ld']}", "", "**Summary:** " + summ, "",
                   f"- Snapshots: start {st['sd']}, later {st['ld']}. Sprint {s['num']} runs {s['first']} to {s['last']}.",
                   "- Sprint goal: " + esc(st["Sprint goal"]),
                   f"- Product owner: {end(esc(po))} Team capacity: {count(s['cap'], 'point')}.",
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
                   f"- Source: snapshots.md, sha256 {s['sha']} (first 16 hex characters).",
                   "- Data note: " + esc(st["Data note"]), ""]
    net = t1 - t0
    sec["1"] = ["## 1. Net effect on the committed total", "", "| | Items | Points |", "|---|---|---|",
                f"| Committed at the start ({st['sd']}) | {len(S)} | {t0} |",
                f"| Added | {len(new)} | {zero(plus)} |", f"| Removed | {len(old)} | {zero(-minus)} |",
                f"| Re-estimated: {count(len(moves), 'item')}, still in the sprint | no change | {zero(sum(m for _, m in moves))}" + (" (" + ", ".join(sgn(m) for _, m in moves) + ")" if moves else "") + " |",
                f"| Committed later ({st['ld']}) | {len(L)} | {t1} |", "",
                f"Net change: {sgn(net)} {'point' if abs(net) == 1 else 'points'}. Gross change: {count(gross, 'point')} "
                f"(added {plus} + removed {minus} + re-estimates {shift}). A total that stays the same can hide a swap: compare the items, not just the totals.", ""]
    sec["2"] = ["## 2. Added", ""] + ((["| Item | Points | Latest change by | Latest change on | Why it counts |", "|---|---|---|---|---|"]
                + [f"| {tl(i)} | {L[i]['Points']} | {show_by(i)} | {show_on(i)} | not in the start snapshot: new commitment"
                   + ("; it has 0 points, so check whether it needs an estimate" if p(L[i]) == 0 else "") + " |" for i in new])
                if new else ["- None."]) + [""]
    sec["3"] = ["## 3. Removed", ""] + ((["| Item (title at the start) | Points | Status at the start | Removed by | Removed on | Why it counts |",
                "|---|---|---|---|---|---|"]
                + [f"| {ts(i)} | {S[i]['Points']} | {S[i]['Status']} | {show_by(i)} | {show_on(i)} | not in the later snapshot: commitment dropped"
                   + ("; it had 0 points, so the totals don't show it" if p(S[i]) == 0 else "") + " |" for i in old])
                if old else ["- None."]) + [""]
    rows4 = []
    for i in mat:
        parts = [t + (" (noise)" if k == "N" else "") for k, _, t in d[i] if k != "P"]
        mf = {f for k, f, _ in d[i] if k == "M"}
        why = and_list([w for w, f in (("the estimate changed", "points"), ("the acceptance criteria changed", "criteria"),
                                       ("the product owner recorded the reworded description as a scope change", "scope")) if f in mf])
        if p(L[i]) == p(S[i]):
            why += "; the estimate didn't change, so check whether it needs a re-estimate"
        rows4.append(f"| {tl(i)} | {'; '.join(parts)} | {zero(p(L[i]) - p(S[i]))} | {show_by(i)} | {show_on(i)} | {why} |")
    sec["4"] = ["## 4. Materially changed", ""] + ((["| Item | Fields that differ | Points effect | Latest change by | Latest change on | Why it counts |",
                "|---|---|---|---|---|---|"] + rows4) if mat else ["- None."]) + [""]
    sec["5"] = ["## 5. Needs a decision: description reworded, no usable decision from the product owner", ""] + (
        (["| Item | Description at the start | Description later | Latest change by | Latest change on |", "|---|---|---|---|---|"]
         + [f"| {tl(i)} | {esc(S[i]['Description'])} | {esc(L[i]['Description'])} | {show_by(i)} | {show_on(i)} |" for i in dec]
         + ["", "Not counted in the net total. For each, the product owner records a decision: a clarification (then it is noise), "
            "or a scope change (then it is counted as a material change; re-estimate it if the work changed size)."]) if dec else ["- None."]) + [""]
    rows6 = []
    for i in noi:
        ns = [(f, t) for k, f, t in d[i] if k == "N"]
        why = []
        for f, _ in ns:
            if NOT_COUNTED[f] not in why:
                why.append(NOT_COUNTED[f])
        rows6.append(f"| {tl(i)} | {'; '.join(t for _, t in ns)} | {'; '.join(why)} |")
    sec["6"] = ["## 6. Noise: differences left out of the count", ""] + ((["| Item | What differs | Why it is not counted |", "|---|---|---|"]
                + rows6) if noi else ["- None."]) + [""]
    sec["7"] = ["## 7. Progress only: status changes, not counted", ""] + ((["| Item | Status at the start | Status later |", "|---|---|---|"]
                + [f"| {tl(i)} | {S[i]['Status']} | {L[i]['Status']} |" for i in prog]) if prog else ["- None."]) + [""]
    sec["8"] = ["## 8. Unchanged", ""] + ([f"- {tl(i)}" for i in same] or ["- None."]) + [""]

    cap = s["cap"]
    spare = f"{count(cap - t0, 'point')} spare." if cap >= t0 else f"{count(t0 - cap, 'point')} over."
    sec["9"] = ["## 9. Effect on remaining capacity", "",
                f"Team capacity is {count(cap, 'point')}; {t0} {'was' if t0 == 1 else 'were'} committed at the start, {spare} "
                "Each change is placed on the date of its item's latest change (the records keep no time and no earlier dates), so "
                "changes are grouped by that day and only the total at the end of each day is known.", ""]

    def label(i):
        mf = {f for k, f, _ in d[i] if k == "M"}
        bits = ["re-estimated"] if "points" in mf else []
        bits += [w + " changed" for w in ("criteria", "scope") if w in mf]
        return and_list(bits)
    ev = [(by(i)[1], i, "added", p(L[i])) for i in new] + [(by(i)[1], i, "removed", -p(S[i])) for i in old] \
        + [(by(i)[1], i, label(i), p(L[i]) - p(S[i])) for i in mat]
    groups = []
    for when in sorted({"" if blank(e[0]) else e[0] for e in ev}, key=lambda w: (w == "", as_date(w) or datetime.date.min)):
        groups.append((when, sorted((e for e in ev if ("" if blank(e[0]) else e[0]) == when), key=lambda e: idn(e[1]))))
    late = [e for e in ev if blank(e[0])]
    if late:
        sec["9"][2] += (" Changes with no recorded date are listed last, but they could have happened on any day, so they are "
                        "counted on every day in the highest possible total.")
    if groups:
        sec["9"] += ["| Date | Counted changes that day | Points | Committed at the end of the day | Capacity left |", "|---|---|---|---|---|"]
        run = high = top = t0
        spread = sum(e[3] for e in late if e[3] > 0)
        for when, day in groups:
            ups = sum(e[3] for e in day if e[3] > 0)
            top = max(top, run + ups + (spread if when else 0))
            moved = sum(e[3] for e in day)
            run += moved
            high = max(high, run)
            room = cap - run
            sec["9"].append(f"| {when or 'not recorded (total at the later snapshot)'} | " + "; ".join(f"{e[1]} {e[2]} ({sgn(e[3]) if e[3] else 0})" for e in day)
                            + f" | {zero(moved)} | {run} | " + (str(room) if room >= 0 else f"over by {-room}") + " |")
        tail = lambda n: f", {count(n - cap, 'point')} over capacity." if n > cap else ", within capacity."
        sec["9"] += ["", "Highest end-of-day total, counting the start"
                     + (" (from the dated changes and the later snapshot; the undated changes could move it)" if late else "")
                     + f": {count(high, 'point')}" + tail(high), "",
                     ("Highest it could have been, if the undated increases came before the decreases" if all(not w for w, _ in groups) else
                      "Highest it could have been within a day, if that day's increases came before its decreases"
                      + (" and every undated increase came that day" if late else "")) + f": {count(top, 'point')}" + tail(top)]
    else:
        sec["9"].append("- No counted changes.")
    sec["9"].append("")
    pool = [(i, "added") for i in new] + [(i, "removed") for i in old] + [(i, label(i)) for i in mat] \
        + [(i, "description reworded (needs a decision)") for i in dec if i not in mat]
    unknown = sorted((i for i, _ in pool if blank(by(i)[0])), key=idn)
    others = sorted(((i, w) for i, w in pool if not blank(by(i)[0]) and who_key(by(i)[0]) != who_key(po)), key=lambda x: idn(x[0]))
    sec["10"] = ["## 10. Changes not made by the product owner", "",
                 f"Product owner: {end(esc(po))} Changes that are only noise or progress are not listed, because they don't change the commitment. "
                 "Each item is judged by who changed it last; an earlier change by someone else isn't in the records.", ""]
    sec["10"] += (["| Item | Change | Latest change by |", "|---|---|---|"] + [f"| {i} | {w} | {show_by(i)} |" for i, w in others]) if others \
        else ["- None: there are no counted changes or undecided rewordings." if not pool
              else "- None can be judged: no counted change or undecided rewording has a recorded maker." if len(unknown) == len(pool)
              else "- None: every counted change and undecided rewording with a recorded maker was made by the product owner."]
    if unknown:
        sec["10"] += ["", f"Not judged, because who made the change is not recorded (see section 11): {', '.join(unknown)}."]
    sec["10"].append("")
    fix = []
    for i in dict.fromkeys(new + mat + dec):
        if blank(by(i)[0]):
            fix.append(f"{i}: it changed, but Changed by and Changed on are none in the later snapshot. Record who made the change and when.")
    for i in dict.fromkeys(j for j in noi + prog if j not in mat + dec):
        if blank(by(i)[0]):
            fix.append(f"{i}: it changed (noise or progress only), but Changed by and Changed on are none. Record who changed it and when.")
    for i in old:
        if i not in R:
            fix.append(f"{i}: it is missing from the later snapshot but not listed under \"Removed since the start\". It is reported as removed; record who removed it and when.")
        elif blank(R[i]["Removed by"]):
            fix.append(f"{i}: Removed by and Removed on are none. Record who removed it and when.")
    for i in kept:
        if "D" in kinds[i]:
            note = ""
            if i in D and who_key(D[i]["Decided by"]) != who_key(po):
                note = f" (the recorded decision is by {esc(D[i]['Decided by'])}, not the product owner)"
            elif i in D and blank(L[i]["Changed on"]):
                note = " (a decision is recorded, but the change has no recorded date, so it can't be matched to this wording)"
            elif i in D:
                note = f" (the recorded decision, {D[i]['Decided on']}, is older than the item's latest change, {L[i]['Changed on']})"
            fix.append(f"{i}: its description was reworded and there is no usable decision from the product owner on whether that is a clarification or a scope change"
                       f"{note}. Record the decision under \"Description decisions\".")
    for i in new:
        if not blank(by(i)[0]) and L[i]["Status"] != "To Do":
            fix.append(f"{i}: it was added and is now {L[i]['Status']}, but the record keeps only its latest change "
                       f"({esc(by(i)[0])}, {by(i)[1]}), which may be a later status move rather than the addition. Record who added it and when.")
    for i in dict.fromkeys(mat + dec):
        if not blank(by(i)[0]) and len({f for _, f, _ in d[i]}) > 1:
            fix.append(f"{i}: it changed in more than one way, but the record keeps only its latest change ({esc(by(i)[0])}, "
                       f"{by(i)[1]}), so it can't show which of its changes that was. Record who made each change and when.")
    for i in same:
        if not blank(by(i)[0]):
            fix.append(f"{i}: Changed by says {esc(by(i)[0])}, but nothing in its record differs from the start. Check whether a change was lost.")
    fix = sorted(fix, key=lambda f: idn(f[:f.index(":")]))
    sec["11"] = ["## 11. Records that need fixing", ""] + ([f"- {f}" for f in fix] or ["- None."]) + [""]
    facts = {"new": new, "old": old, "mat": mat, "dec": dec, "noi": noi, "prog": prog, "same": same, "t0": t0, "t1": t1, "gross": gross,
             "others": [i for i, _ in others], "fix": fix}
    return sec, facts


def tag_mark(tag):
    return "\x00" + tag + "\x01"


def marked(md_text):
    out, k, bold, code = [], 0, False, False
    while k < len(md_text):
        c = md_text[k]
        if c == "\\" and k + 1 < len(md_text) and not code:
            out.append(md_text[k + 1])
            k += 2
        elif md_text.startswith("**", k) and not code:
            out.append(tag_mark("/strong" if bold else "strong"))
            bold = not bold
            k += 2
        elif c == "`":
            out.append(tag_mark("/code" if code else "code"))
            code = not code
            k += 1
        else:
            out.append(c)
            k += 1
    return "".join(out)


def plain(md_text):
    return re.sub(r"\x00/?[a-z]+\x01", "", marked(md_text))


STYLE = ("body{font-family:system-ui,sans-serif;max-width:68em;margin:2em auto;padding:0 1em;line-height:1.45;color:#1f1f1f}"
         "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:.35em .5em;text-align:left;vertical-align:top}"
         "th{background:#f3f1ea}code{font-family:Menlo,monospace}h2{margin-top:1.6em}")
FOOTER = "Generated from scope-change.md; edit the snapshots and rerun the tool instead of editing this page."


class PageReader(html.parser.HTMLParser):
    """Reads the page into structure tokens with their visible text, and notes anything the report never has."""
    BLOCKS = ("h1", "h2", "p", "li", "th", "td")
    FRAME = ("html", "head", "meta", "title", "style", "body")
    SHAPES = ("ul", "table", "thead", "tbody", "tr")
    INLINE = ("strong", "code", "em")
    ATTRS = {"html": [("lang", "en")], "meta": [("charset", "utf-8")]}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens, self.odd, self.cur, self.title, self.style, self.where, self.opened = [], [], None, "", "", None, None
        self.frames, self.decls, self.ends = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag in self.FRAME:
            if tag in self.frames:
                self.odd.append(f"a second <{tag}>")
            self.frames.append(tag)
        if tag not in self.BLOCKS + self.FRAME + self.SHAPES + self.INLINE:
            self.odd.append(f"a <{tag}> tag")
        if attrs != self.ATTRS.get(tag, []):
            self.odd.append(f"attributes on <{tag}>")
        if tag in self.INLINE and self.cur is None:
            self.odd.append(f"<{tag}> outside a block")
        if tag in ("title", "style"):
            self.where = tag
        elif tag in self.BLOCKS:
            if self.cur is not None:
                self.odd.append(f"a <{tag}> inside another block")
            self.cur, self.opened = [], tag
        elif tag in self.INLINE and self.cur is not None:
            self.cur.append(tag_mark(tag))
        elif tag in self.SHAPES:
            self.tokens.append((tag, None))

    def handle_startendtag(self, tag, attrs):
        if tag != "meta":
            self.odd.append(f"a self-closing <{tag}/> (a browser reads it as an opening tag)")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag not in self.BLOCKS + self.FRAME + self.SHAPES + self.INLINE or tag == "meta":
            self.odd.append(f"an end tag </{tag}> that the report never writes")
        elif tag in self.BLOCKS and self.cur is None:
            self.odd.append(f"a </{tag}> with nothing open")
        elif tag in self.FRAME:
            self.ends.append(tag)
            if self.ends.count(tag) > 1:
                self.odd.append(f"a second </{tag}>")
        if self.cur is not None and tag in self.BLOCKS and tag != self.opened:
            self.odd.append(f"a <{self.opened}> closed by </{tag}>")
        if tag in ("title", "style"):
            self.where = None
        elif tag in self.BLOCKS and self.cur is not None:
            self.tokens.append((tag, "".join(self.cur)))
            self.cur = None
        elif tag in self.INLINE and self.cur is not None:
            self.cur.append(tag_mark("/" + tag))
        elif tag in self.SHAPES:
            self.tokens.append(("/" + tag, None))

    def handle_comment(self, data):
        self.odd.append("a comment")

    def handle_decl(self, decl):
        self.decls.append(decl)

    def handle_pi(self, data):
        self.odd.append("a processing instruction")

    def unknown_decl(self, data):
        self.odd.append("a CDATA or other declaration")

    def handle_data(self, data):
        if self.where == "title":
            self.title += data
        elif self.where == "style":
            self.style += data
        elif self.cur is not None:
            self.cur.append(data)
        elif data.strip(HTML_SPACE):
            self.odd.append(f"text outside a block ({data.strip(HTML_SPACE)[:30]!r})")


def raw_cells(line):
    inner, cells, buf, k = line.strip()[1:-1], [], "", 0
    while k < len(inner):
        if inner[k] == "\\" and k + 1 < len(inner):
            buf += inner[k:k + 2]
            k += 2
            continue
        if inner[k] == "|":
            cells.append(buf.strip())
            buf = ""
        else:
            buf += inner[k]
        k += 1
    return cells + [buf.strip()]


def page_matches(md, page):
    stray = next((c for c in page if unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs") and c != "\n"), None)
    if stray is not None:
        return f"the page contains an invisible or control character U+{ord(stray):04X}"
    want, title, lines, k = [], "", md.split("\n"), 0
    while k < len(lines):
        line = lines[k]
        if line.startswith("# "):
            title = plain(line[2:])
            want.append(("h1", marked(line[2:])))
        elif line.startswith("## "):
            want.append(("h2", marked(line[3:])))
        elif line.startswith("- "):
            want.append(("ul", None))
            while k < len(lines) and lines[k].startswith("- "):
                want.append(("li", marked(lines[k][2:])))
                k += 1
            want.append(("/ul", None))
            continue
        elif line.startswith("|"):
            want += [("table", None), ("thead", None), ("tr", None)] + [("th", marked(c)) for c in raw_cells(line)]
            want += [("/tr", None), ("/thead", None), ("tbody", None)]
            k += 2
            while k < len(lines) and lines[k].startswith("|"):
                want += [("tr", None)] + [("td", marked(c)) for c in raw_cells(lines[k])] + [("/tr", None)]
                k += 1
            want += [("/tbody", None), ("/table", None)]
            continue
        elif line.strip():
            want.append(("p", marked(line)))
        k += 1
    want.append(("p", tag_mark("em") + FOOTER + tag_mark("/em")))
    reader = PageReader()
    reader.feed(page)
    reader.close()
    if reader.cur is not None:
        reader.odd.append(f"a <{reader.opened}> that is never closed")
    if reader.decls != ["DOCTYPE html"] or not page.startswith("<!DOCTYPE html>"):
        reader.odd.append("no single <!DOCTYPE html> at the start")
    if reader.frames != ["html", "head", "meta", "title", "style", "body"]:
        reader.odd.append("the page frame (html, head, meta, title, style, body) out of order or incomplete")
    if reader.odd:
        return "the page has " + reader.odd[0] + ", which the report never has"
    if reader.title != title:
        return f"the page title is {reader.title[:60]!r}, but scope-change.md's title is {title[:60]!r}"
    if reader.style != STYLE:
        return "the page's style sheet is not the fixed one (styling could hide or reorder what the report says)"
    got = reader.tokens
    if got == want:
        return None
    n = next(n for n in range(max(len(want), len(got))) if n >= len(want) or n >= len(got) or want[n] != got[n])
    w, g = (want[n] if n < len(want) else None), (got[n] if n < len(got) else None)
    a, b = (w[1] or "") if w else "", (g[1] or "") if g else ""
    c = next((c for c in range(min(len(a), len(b))) if a[c] != b[c]), min(len(a), len(b)))
    start = max(0, c - 30)

    def show(t):
        if t is None:
            return "(nothing)"
        if t[1] is None:
            return f"<{t[0]}>"
        text = t[1].replace("\x00", "<").replace("\x01", ">")
        return f"<{t[0]}> \"" + ("..." if start else "") + text[start:start + 80] + "\""
    return f"element {n + 1}: scope-change.md has {show(w)}, the page has {show(g)}"


def split_sections(text):
    sec, order, cur = {"head": []}, ["head"], "head"
    for line in text.split("\n"):
        m = re.match(r"## (\S+)", line)
        if m:
            cur = m.group(1).rstrip(".")
            while cur in sec:
                cur += "-again"
            sec[cur] = []
            order.append(cur)
        sec[cur].append(line)
    return sec, order


def identical_pair(text):
    """The same snapshots with the later table replaced by the start table (nobody changed anything), nothing
    removed and no decisions."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    s_at = next(k for k, l in enumerate(lines) if re.fullmatch(r"## Start snapshot \([0-9-]{10}\)", l.strip()))
    l_at = next(k for k, l in enumerate(lines) if re.fullmatch(r"## Later snapshot \([0-9-]{10}\)", l.strip()))
    k = s_at + 1
    while not lines[k].strip():
        k += 1
    rows = []
    k += 2
    while k < len(lines) and lines[k].strip() and not lines[k].lstrip().startswith("#"):
        rows.append(lines[k].rstrip() + " none | none |")
        k += 1
    later = ["| " + " | ".join(L_HEAD) + " |", "|" + "---|" * len(L_HEAD)] + rows
    settings = [l for l in lines[l_at + 1:] if re.match(r"- (Sprint goal|Sprint|Product owner|Team capacity|Data note): ", l.strip())]
    return "\n".join(lines[:l_at + 1] + [""] + later + ["", "## Removed since the start", "", "| " + " | ".join(R_HEAD) + " |",
                                                       "|" + "---|" * len(R_HEAD), "", "## Description decisions", "",
                                                       "| " + " | ".join(D_HEAD) + " |", "|" + "---|" * len(D_HEAD), ""]
                     + (settings + [""] if settings else []))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=str(FOLDER))
    ap.add_argument("--no-regen", action="store_true", help="skip running the generator (regeneration and identical snapshots)")
    args = ap.parse_args()
    folder = Path(args.dir).resolve()
    try:
        try:
            s = read(folder / "snapshots.md")
        except FileNotFoundError:
            print(f"CANNOT RUN: there is no snapshots.md in {folder.name or folder}")
            return 2
        except OSError as x:
            print(f"CANNOT RUN: snapshots.md can't be read ({type(x).__name__})")
            return 2
        except UnicodeDecodeError as x:
            print(f"FAIL Snapshots are usable input: snapshots.md is not UTF-8 text ({type(x).__name__}). "
                  "The generator must refuse it, so no report is right for it.")
            print("OVERALL: FAIL")
            return 1
        bad = usable(s)
        if bad:
            print("FAIL Snapshots are usable input: " + "; ".join(bad[:5]) + ". The generator must refuse them, so no report is right for them.")
            print("OVERALL: FAIL")
            return 1
        want, f = expected(s)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, IndexError, StopIteration) as x:
        print(f"CANNOT RUN: could not read the snapshots ({type(x).__name__})")
        return 2
    try:
        text = (folder / "scope-change.md").read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as x:
        print(f"FAIL Report readable: scope-change.md is missing or not UTF-8 text ({type(x).__name__}); rerun the generator.")
        print("OVERALL: FAIL")
        return 1
    try:
        got, got_order = split_sections(text)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, IndexError, StopIteration, UnicodeDecodeError) as x:
        print(f"CANNOT RUN: could not read the snapshots or report ({type(x).__name__})")
        return 2
    names = {"head": "Header: summary, rules and source hash (AC1 matched by ID, AC7 net change)",
             "1": "AC7 net effect on the committed total",
             "2": "AC2 added items",
             "3": "AC3 removed items",
             "4": "AC4 material changes with the fields that differ",
             "5": "AC4, AC5 reworded descriptions without a decision shown, not counted",
             "6": "AC5 noise listed and not counted",
             "7": "AC5 status changes listed as progress, not counted",
             "8": "AC1 unchanged items",
             "9": "Stretch: effect on remaining capacity",
             "10": "Stretch: changes not made by the product owner",
             "11": "Records that need fixing are not guessed"}
    good = {"head": f"net {sgn(f['t1'] - f['t0'])}, gross {f['gross']} points; rules and source hash match",
            "1": f"{f['t0']} → {f['t1']} points",
            "2": f"{len(f['new'])} added ({', '.join(f['new']) or 'none'})",
            "3": f"{len(f['old'])} removed ({', '.join(f['old']) or 'none'})",
            "4": f"{len(f['mat'])} materially changed ({', '.join(f['mat']) or 'none'})",
            "5": f"{len(f['dec'])} without a decision ({', '.join(f['dec']) or 'none'})",
            "6": f"{len(f['noi'])} noise only ({', '.join(f['noi']) or 'none'})",
            "7": f"{count(len(f['prog']), 'status change')} ({', '.join(f['prog']) or 'none'})",
            "8": f"{len(f['same'])} unchanged ({', '.join(f['same']) or 'none'})",
            "9": "every step, total and capacity figure matches",
            "10": f"{len(f['others'])} listed ({', '.join(f['others']) or 'none'})",
            "11": f"{len(f['fix'])} listed" if f["fix"] else "none, and none needed"}
    results = []
    for part in want:
        w, g = want[part], got.get(part, [])
        if w == g:
            print(f"PASS {names[part]}: {good[part]}")
            results.append(True)
            continue
        k = next(k for k in range(max(len(w), len(g))) if k >= len(w) or k >= len(g) or w[k] != g[k])
        exp = w[k] if k < len(w) else "(no more lines)"
        fnd = g[k] if k < len(g) else "(no more lines)"
        c = next((c for c in range(min(len(exp), len(fnd))) if exp[c] != fnd[c]), min(len(exp), len(fnd)))
        a = max(0, c - 40)
        print(f"FAIL {names[part]}: line {k + 1} of this section differs from character {c + 1}. "
              f"Expected: \"{exp[a:c + 80]}\". Found: \"{fnd[a:c + 80]}\"")
        results.append(False)
    extra = [p for p in got if p not in want]
    if extra or got_order != list(want) or "\r" in text:
        gone = [p for p in want if p not in got]
        print("FAIL Report structure: " + (f"unexpected section(s) {extra}" if extra else
              f"missing section(s) {gone}" if gone else
              "the sections are out of order" if got_order != list(want) else "the file has Windows (CRLF) line endings"))
        results.append(False)
    try:
        page = (folder / "scope-change.html").read_bytes().decode("utf-8")
        wrong = page_matches(text, page)
    except (OSError, UnicodeDecodeError) as x:
        wrong = f"could not read scope-change.html ({type(x).__name__})"
    print("PASS scope-change.html shows what scope-change.md says: the same headings, paragraphs, lists and tables, cell by cell, "
          "the report's title, the fixed style sheet, and no other tag, attribute or text (read independently)" if wrong is None
          else f"FAIL scope-change.html shows what scope-change.md says: {wrong}")
    results.append(wrong is None)
    if args.no_regen:
        print("SKIP regeneration and identical snapshots (--no-regen)")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            outs, why = [], ""
            for n in (1, 2):
                run_dir = Path(tmp) / f"run{n}"
                run_dir.mkdir()
                shutil.copyfile(folder / "snapshots.md", run_dir / "snapshots.md")
                run = subprocess.run([sys.executable, str(GENERATOR), "--dir", str(run_dir)], capture_output=True)
                if run.returncode != 0:
                    why = "the generator refused the snapshots: " + run.stderr.decode("utf-8", "replace").strip()[:200]
                    break
                outs.append(((run_dir / "scope-change.md").read_bytes(), (run_dir / "scope-change.html").read_bytes()))
            try:
                saved = ((folder / "scope-change.md").read_bytes(), (folder / "scope-change.html").read_bytes())
            except OSError:
                saved = None
            same = len(outs) == 2 and outs[0] == outs[1] == saved
            if not why and saved is None:
                why = "the saved scope-change.html is missing"
            elif not why and not same:
                which = [name for name, k in (("scope-change.md", 0), ("scope-change.html", 1)) if outs[0][k] != saved[k]]
                why = ("two fresh runs differ from each other" if outs[0] != outs[1] else
                       f"a fresh run differs from the saved {' and '.join(which)} (edit the snapshots and rerun; never hand-edit the report)")
            print("PASS Same snapshots, same report: two fresh runs give scope-change.md and scope-change.html byte for byte" if same
                  else f"FAIL Same snapshots, same report: {why}")
            results.append(same)
            pair_dir = Path(tmp) / "identical"
            pair_dir.mkdir()
            pair = identical_pair((folder / "snapshots.md").read_bytes().decode("utf-8"))
            (pair_dir / "snapshots.md").write_text(pair, encoding="utf-8")
            run = subprocess.run([sys.executable, str(GENERATOR), "--dir", str(pair_dir), "--stdout"], capture_output=True)
            ok, why = False, "the generator refused the identical pair: " + run.stderr.decode("utf-8", "replace").strip()[:200]
            if run.returncode == 0:
                ps = read(pair_dir / "snapshots.md")
                sec, ff = expected(ps)
                full = "\n".join(line for part in sec.values() for line in part)
                nothing = not (ff["new"] or ff["old"] or ff["mat"] or ff["dec"] or ff["noi"] or ff["prog"])
                said = run.stdout.decode("utf-8")
                ok = not usable(ps) and nothing and said == full and "**Summary:** No change:" in said
                why = "" if ok else "the report differs from what identical snapshots must give"
            print("PASS AC6 identical snapshots report no change: the start table copied as the later snapshot gives "
                  "\"No change\", nothing added, removed, changed, reworded, noise or progress" if ok
                  else f"FAIL AC6 identical snapshots report no change: {why}")
            results.append(ok)
    print("OVERALL: " + ("PASS" if all(results) else "FAIL"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
