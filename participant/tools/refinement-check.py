#!/usr/bin/env python3
"""Check a refinement agenda against its backlog, independently of the tool that wrote it.

This checker has its own reader for backlog.md, its own copy of the readiness standard, weights and
order, and its own way of writing out what each section of agenda.md must say. It compares the agenda
with that line by line, section by section (blank lines, section order and line endings included):
a missing, extra, reordered or changed line fails the section it is in, and so the criteria that
section carries. AC6 also generates the agenda twice with the generator and compares bytes, plus the HTML.
Exit 0 = every check passed, 1 = a check failed, 2 = could not run.
"""
import argparse
import html.parser
import hashlib
import importlib.util
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "participant" / "context" / "scrum" / "refinement"
GENERATOR = ROOT / "participant" / "tools" / "refinement-agenda.py"
HEAD = ["ID", "Title", "Priority", "Sprint goal", "Points", "Criteria", "Open questions", "Depends on", "Risk"]
PUNCT = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
# name, points, minutes, in the order reasons are written
WEIGHTS = [("goal", 5, 0), ("dependency", 4, 3), ("criteria", 3, 5), ("questions", 2, 2), ("risk", 2, 3), ("size", 2, 5)]
MEANING = {"goal": "needed for the next sprint goal", "dependency": "unresolved dependency", "criteria": "no acceptance criteria",
           "questions": "open questions", "risk": "high risk", "size": "estimate missing or above the limit"}
INTRO_MINUTES = 2
Q_CAP = 2  # at most this many open questions count toward the score (each still adds minutes)


def counted(name, k):
    return min(k, Q_CAP) if name == "questions" else k


def cells_of(line):
    """Cells of a table row; a backslash escapes only punctuation."""
    inner = line.strip()[1:-1]
    parts, buf, k = [], "", 0
    while k < len(inner):
        c = inner[k]
        if c == "\\" and k + 1 < len(inner) and inner[k + 1] in PUNCT:
            buf += inner[k + 1]
            k += 2
            continue
        if c == "|":
            parts.append(buf.strip(" \t"))
            buf = ""
        else:
            buf += c
        k += 1
    parts.append(buf.strip(" \t"))
    return parts


def esc(text):
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    text = " ".join(text.split())
    text = "".join("\\" + c if c in "\\`*_[]<>|#!~@&$" else c for c in text)
    text = "".join("\\:" if c == ":" and k + 1 < len(text) and not text[k + 1].isspace() else c for k, c in enumerate(text))
    return re.sub(r"(?i)(?<![A-Za-z0-9])(www)\.", r"\1\\.", text)


def count(k, one, many):
    return f"{k} {one if k == 1 else many}"


def n_of(i):
    return int(i.split("-")[1])


def read(path):
    raw = path.read_bytes()
    lines = raw.decode("utf-8").split("\n")
    meta, said = {}, []
    for l in lines:
        m = re.fullmatch(r"- (Product|Backlog date|Next sprint|Next sprint goal|Time box|Estimate limit|Pinned|Data note): (.*)", l.rstrip())
        if m:
            meta[m.group(1)] = m.group(2).strip()
            said.append(m.group(1))
        elif re.match(r"\s*[-*+]?\s*(?:Product|Backlog date|Next sprint(?: goal)?|Time box|Estimate limit|Pinned|Data note)\s*:", l, re.IGNORECASE):
            said.append("near:" + l.strip()[:40])
    heads = [k for k, l in enumerate(lines) if l.strip().startswith("| ID |")]
    if not heads:
        lines, heads = lines + ["(no table)", ""], [len(lines)]
    top = heads[0]

    def shaky(l):
        """A row a Markdown preview would show differently: indented by a tab or 4 spaces (a code block),
        or an even run of backslashes just before a pipe (the preview splits that cell another way)."""
        lead = len(l) - len(l.lstrip(" "))
        if lead >= 4 or (lead < 4 and l[lead:lead + 1] == "\t"):
            return True
        for j, ch in enumerate(l):
            if ch == "|":
                run = len(l[:j]) - len(l[:j].rstrip("\\"))
                if run and run % 2 == 0:
                    return True
        return False

    rows, widths, after = [], [], False
    for l in lines[top + 2:]:
        if not l.strip():
            after = True
            continue
        if after:
            if l.strip().startswith("|"):
                widths.append(-1)  # a row after the table has ended
            continue
        c = cells_of(l)
        t = l.strip()
        widths.append(len(c) if t.startswith("|") and t.endswith("|") and not t.endswith("\\|") and len(t) > 1 and not shaky(l) else -1)
        rows.append(dict(zip(HEAD, c)))
    pin, why = None, ""
    p = meta.get("Pinned", "none")
    if p.lower() != "none":
        m = re.fullmatch(r"(KB-[1-9]\d*)(?:\s+\((.+)\))?", p)
        pin, why = (m.group(1), m.group(2) or "") if m else (p, "")
    box = re.fullmatch(r"([1-9][0-9]*) minutes", meta.get("Time box", ""))
    lim = re.fullmatch(r"([1-9][0-9]*) points?", meta.get("Estimate limit", ""))
    return {"raw": raw, "meta": meta, "said": said, "rows": rows, "widths": widths, "heads": len(heads),
            "early_rows": any(l.strip().startswith("|") for l in lines[:top]),
            "head_row": cells_of(lines[top]) if not shaky(lines[top]) and not lines[top][:1].isspace() else [],
            "rule_shaky": top + 1 < len(lines) and shaky(lines[top + 1]), "rule": lines[top + 1] if top + 1 < len(lines) else "",
            "box": int(box.group(1)) if box else 0, "limit": int(lim.group(1)) if lim else 0,
            "pin": pin, "pin_why": why, "date": meta.get("Backlog date", "")}


def input_faults(bl, scored):
    """What makes the backlog unusable. The generator must refuse such a backlog, so no agenda can be right for it."""
    bad = []
    for k in ("Product", "Backlog date", "Next sprint", "Next sprint goal", "Time box", "Estimate limit"):
        if not esc(bl["meta"].get(k, "")):
            bad.append(f"'{k}' is not stated")
    near = [k[5:] for k in bl["said"] if k.startswith("near:")]
    if near:
        bad.append(f"a setting line is not written exactly '- Key: value': {near[0]!r}")
    dup = sorted({k for k in bl["said"] if bl["said"].count(k) > 1 and not k.startswith("near:")})
    if dup:
        bad.append(f"stated twice: {', '.join(dup)}")
    d = re.fullmatch(r"([0-9]{2})-([0-9]{2})-([0-9]{4})", bl["date"])
    try:
        import datetime
        datetime.date(int(d.group(3)), int(d.group(1)), int(d.group(2)))
    except (AttributeError, ValueError):
        bad.append(f"backlog date {bl['date']!r} is not a real MM-DD-YYYY date")
    if not 10 <= bl["box"] <= 240:
        bad.append("time box is not 10 to 240 minutes")
    if not 1 <= bl["limit"] <= 99:
        bad.append("estimate limit is not 1 to 99 points")
    if bl["heads"] != 1:
        bad.append("not exactly one backlog table")
    if bl["head_row"] != HEAD or bl["rule_shaky"] or not re.fullmatch(r"\|(\s*:?-{3,}:?\s*\|){9}", bl["rule"].strip()):
        bad.append("table header or separator row is not the expected 9 columns")
    if any(w != 9 for w in bl["widths"]):
        bad.append("a row does not have 9 cells, does not start and end with |, or comes after the table has ended")
    if bl["early_rows"]:
        bad.append("a table row comes before the table's header")
    ids = [r.get("ID", "") for r in bl["rows"]]
    if not ids:
        bad.append("no backlog rows")
    if any(not re.fullmatch(r"KB-[1-9]\d{0,5}", i) or not i.isascii() for i in ids):
        bad.append("an ID is not KB-<number>")
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        bad.append(f"ID used twice: {', '.join(twice)}")
    pin = bl["pin"]
    if pin:
        if not re.fullmatch(r"KB-[1-9]\d*", pin) or pin not in ids:
            bad.append(f"pinned item {pin} is not a backlog ID")
        elif scored is None:
            pass
        elif pin not in scored:
            bad.append(f"pinned item {pin} has a value that can't be read")
        elif scored[pin]["ready"]:
            bad.append(f"pinned item {pin} is ready, and ready work stays off the agenda")
    return bad


def assess(bl):
    """Score every row from its recorded values, or list why it can't be read."""
    lim = bl["limit"]
    scored, broken = {}, []
    count_ok = re.compile(r"0|[1-9]\d?")
    for r in bl["rows"]:
        faults = []
        if not esc(r["Title"]):
            faults.append(("Title", "is empty"))
        if r["Priority"] not in ("High", "Medium", "Low"):
            faults.append(("Priority", "is not High, Medium or Low"))
        if r["Sprint goal"] not in ("yes", "no"):
            faults.append(("Sprint goal", "is not yes or no"))
        if r["Points"] != "" and not (count_ok.fullmatch(r["Points"]) and r["Points"].isascii()):
            faults.append(("Points", "is not empty or a whole number from 0 to 99"))
        for f in ("Criteria", "Open questions"):
            if not (count_ok.fullmatch(r[f]) and r[f].isascii()):
                faults.append((f, "is not a whole number from 0 to 99"))
        what, state = None, None
        if r["Depends on"] != "none":
            m = re.fullmatch(r"(.+?)\s*\((resolved|unresolved)\)", r["Depends on"])
            if m and esc(m.group(1)) and "(resolved)" not in m.group(1).lower() and "(unresolved)" not in m.group(1).lower():
                what, state = m.group(1), m.group(2)
            else:
                faults.append(("Depends on", "is not none or a description ending in (resolved) or (unresolved), once"))
        if r["Risk"] not in ("Low", "Medium", "High"):
            faults.append(("Risk", "is not Low, Medium or High"))
        if faults:
            broken += [(r["ID"], f, r[f], w) for f, w in faults]
            continue
        pts = None if r["Points"] == "" else int(r["Points"])
        crit, qs = int(r["Criteria"]), int(r["Open questions"])
        problems = {"criteria": crit == 0, "size": pts is None or pts > lim, "dependency": state == "unresolved",
                    "questions": qs > 0, "risk": r["Risk"] == "High"}
        is_ready = not any(problems.values())
        found = []
        if not is_ready:
            for name, _, _ in WEIGHTS:
                if name == "goal" and r["Sprint goal"] == "yes":
                    found.append((name, "Sprint goal = yes", 1))
                elif name == "dependency" and problems["dependency"]:
                    found.append((name, f"Depends on = {esc(what)} (unresolved)", 1))
                elif name == "criteria" and problems["criteria"]:
                    found.append((name, "Criteria = 0", 1))
                elif name == "questions" and problems["questions"]:
                    found.append((name, f"Open questions = {qs}", qs))
                elif name == "risk" and problems["risk"]:
                    found.append((name, "Risk = High", 1))
                elif name == "size" and problems["size"]:
                    found.append((name, f"Points = {'(not estimated)' if pts is None else pts}, limit {lim}", 1))
        w = {n: (p, m) for n, p, m in WEIGHTS}
        scored[r["ID"]] = {"row": r, "ready": is_ready, "found": found, "pts": pts, "crit": crit, "qs": qs, "what": what,
                           "score": sum(w[n][0] * counted(n, k) for n, _, k in found),
                           "mins": INTRO_MINUTES + sum(w[n][1] * k for n, _, k in found)}
    return scored, broken


def rank_fill(scored, box, pin):
    pr = {"High": 1, "Medium": 2, "Low": 3}
    pool = [i for i, s in scored.items() if not s["ready"]]
    ranked = sorted(pool, key=lambda i: (0 if i == pin else 1, -scored[i]["score"], pr[scored[i]["row"]["Priority"]], n_of(i)))
    taken, spent = [], 0
    for i in ranked:
        if spent + scored[i]["mins"] > box:
            break
        taken.append(i)
        spent += scored[i]["mins"]
    return ranked, taken, spent


def pinned_by(bl):
    return "pinned: Pinned = " + bl["pin"] + (" (" + esc(bl["pin_why"]) + ")" if esc(bl["pin_why"]) else "")


def why_line(s):
    w = {n: p for n, p, _ in WEIGHTS}
    return "; ".join(f"{MEANING[n]}: {v} (+{w[n] * counted(n, k)})" for n, v, k in s["found"])


def repr_value(v):
    """Invisible characters are written as U+XXXX so the reader sees why the value is wrong."""
    if not v.strip(" \t"):
        return "(empty)"
    vis = "".join("U+%04X" % ord(c) if (unicodedata.category(c)[0] == "C" and unicodedata.category(c) != "Cn") or (c.isspace() and c != " ") else c
                  for c in v.strip(" "))
    return f"'{esc(vis)}'"


def expected(bl, scored, broken, name):
    box, lim, pin, meta = bl["box"], bl["limit"], bl["pin"], bl["meta"]
    ranked, taken, spent = rank_fill(scored, box, pin)
    ready = sorted([i for i, s in scored.items() if s["ready"]], key=n_of)
    rest = [i for i in ranked if i not in taken]
    lab = {i: f"{i} {esc(s['row']['Title'])}" for i, s in scored.items()}
    sec = {}
    needing = len(ranked)
    lead = f", starting with the pinned {pin}" if pin and taken[:1] == [pin] else ""
    h = [f"# Refinement agenda: {esc(meta['Next sprint'])}",
         f"**Summary:** {box}-minute refinement session: {count(len(taken), 'item', 'items')} on the agenda ({spent} of {box} minutes){lead}; "
         f"{count(needing, 'item needs', 'items need')} refinement, {len(rest)} left out for time; "
         f"{count(len(ready), 'ready item', 'ready items')} excluded; {count(len({b[0] for b in broken}), 'record needs', 'records need')} fixing.",
         f"- Next sprint goal: {esc(meta['Next sprint goal'])}",
         f"- Backlog date: {bl['date']}. Product: {esc(meta['Product'])}.",
         f"- Time box: {box} minutes. Items are added in the order below until the next one does not fit; nothing lower in the order jumps ahead to fill the gap.",
         f"- Readiness standard: an item is ready, and left off the agenda, when it has acceptance criteria (Criteria above 0), an estimate of {lim} point{'' if lim == 1 else 's'} "
         "or less, no unresolved dependency, no open questions, and risk not High.",
         "- Order: " + ("the pinned item first, then " if pin else "") + "highest score first; ties go to higher priority (High, Medium, Low), then the lower ID."]
    if pin:
        h.append(f"- Pinned: {pin}" + (f" ({esc(bl['pin_why'])})" if esc(bl["pin_why"]) else "") + ". See section 6 for its effect.")
    h.append("- Every score, reason and minute count below comes from a recorded field, and each reason shows the value behind it. Titles are never used to decide anything.")
    if esc(meta.get("Data note", "")):
        h.append(f"- Data note: {esc(meta['Data note'])}")
    h.append(f"- Source: `{name}` (first 16 hex characters of its sha256: {hashlib.sha256(bl['raw']).hexdigest()[:16]}), built by `participant/tools/refinement-agenda.py`.")
    sec["head"] = h

    wt = {n: (p, m) for n, p, m in WEIGHTS}
    sec["1"] = ["## 1. Weighting",
                f"Each signal adds points to an item's score and minutes to its estimated discussion time. Every item also gets {INTRO_MINUTES} minutes to introduce it. "
                "A signal counts only for an item that is not ready.",
                "| Signal | Recorded field and value | Score points | Discussion minutes |", "|---|---|---|---|",
                f"| needed for the next sprint goal | Sprint goal = yes | {wt['goal'][0]} | {wt['goal'][1]} |",
                f"| unresolved dependency | Depends on ends in (unresolved) | {wt['dependency'][0]} | {wt['dependency'][1]} |",
                f"| no acceptance criteria | Criteria = 0 | {wt['criteria'][0]} | {wt['criteria'][1]} |",
                f"| open questions | Open questions above 0 | {wt['questions'][0]} each, at most {Q_CAP} counted | {wt['questions'][1]} each |",
                f"| high risk | Risk = High | {wt['risk'][0]} | {wt['risk'][1]} |",
                f"| estimate missing or above the limit | Points empty or above {lim} | {wt['size'][0]} | {wt['size'][1]} |",
                "Why this weighting: work the next sprint goal needs and an unresolved dependency carry the largest weights, because both can stop the sprint. "
                "An item with no acceptance criteria outranks a risky but clear one (3 points against 2): the team can't plan what it can't describe, while a known risk "
                "can be planned around. One open question weighs the same as high risk. At most two questions count toward the score, so a long list of questions on a low-priority item can't push it past work the sprint needs; each question still adds discussion minutes."]

    a = [f"## 2. Agenda ({box}-minute time box)"]
    if taken:
        a += ["| # | Item | Priority | Score | Why it is here (signal: recorded value, score points) | Minutes | Minutes from start |", "|---|---|---|---|---|---|---|"]
        clock = 0
        for k, i in enumerate(taken, 1):
            s = scored[i]
            why = why_line(s)
            if i == pin:
                why = pinned_by(bl) + "; " + why
            a.append(f"| {k} | {lab[i]} | {s['row']['Priority']} | {s['score']} | {why} | {s['mins']} | {clock}-{clock + s['mins']} |")
            clock += s["mins"]
    else:
        a.append("- None: the first item in the order does not fit the time box on its own." if ranked
                 else "- None: no item can be ranked until the records in section 5 are fixed." if broken
                 else "- None: every item is ready.")
    if rest:
        a.append(f"Total: {spent} of {box} minutes. The next item, {rest[0]} ({scored[rest[0]]['mins']} minutes), does not fit, "
                 f"so the session stops there with {box - spent} minute{'' if box - spent == 1 else 's'} unused.")
    else:
        a.append(f"Total: {spent} of {box} minutes. " + ("Every item that needs refinement fits." if ranked else "No item can be ranked." if broken else "Nothing needs refinement."))
    sec["2"] = a

    l3 = ["## 3. Left out for time"]
    if rest:
        l3 += ["| Place in order | Item | Priority | Score | Reasons (signal: recorded value, score points) | Minutes |", "|---|---|---|---|---|---|"]
        l3 += [f"| {ranked.index(i) + 1} | {lab[i]} | {scored[i]['row']['Priority']} | {scored[i]['score']} | "
               f"{(pinned_by(bl) + '; ' if i == pin else '') + why_line(scored[i])} | {scored[i]['mins']} |" for i in rest]
    else:
        l3.append("- None.")
    sec["3"] = l3

    r4 = ["## 4. Excluded as ready", "Each of these meets all five parts of the readiness standard; the values are shown."]
    if ready:
        r4 += ["| Item | Criteria | Points | Open questions | Depends on | Risk |", "|---|---|---|---|---|---|"]
        for i in ready:
            s = scored[i]
            r4.append(f"| {lab[i]} | {s['crit']} | {s['pts']} | {s['qs']} | {'none' if s['what'] is None else esc(s['what']) + ' (resolved)'} | {s['row']['Risk']} |")
    else:
        r4.append("- None.")
    sec["4"] = r4

    f5 = ["## 5. Records that need fixing",
          "A value that can't be read is not guessed: these items are neither ranked nor called ready until the record is fixed."]
    if broken:
        f5 += ["| Item | Field | Value | Problem |", "|---|---|---|---|"]
        titles = {r["ID"]: r["Title"] for r in bl["rows"]}
        for i, f, v, w in sorted(broken, key=lambda b: (n_of(b[0]), HEAD.index(b[1]))):
            f5.append(f"| {i} {esc(titles[i]) or '(no title)'} | {f} | {repr_value(v)} | {w} |")
    else:
        f5.append("- None.")
    sec["5"] = f5

    if pin:
        base, base_taken, base_spent = rank_fill(scored, box, None)
        p6 = ["## 6. Effect of the pin",
              f"Without the pin, the order would start with {base[0] if base else 'nothing'} and the agenda would hold "
              f"{count(len(base_taken), 'item', 'items')} ({base_spent} of {box} minutes). The pin changes this:"]
        moved = []
        for k, i in enumerate(ranked, 1):
            before = base.index(i) + 1 if i in base else None
            if before != k:
                moved.append(f"- {i}: place {before if before else '(not ranked: ready)'} → {k}.")
        p6 += moved or ["- No item changes place."]
        out_now = [i for i in base_taken if i not in taken]
        in_now = [i for i in taken if i not in base_taken]
        p6.append("Time box: " + (f"{', '.join(out_now)} no longer fit{'s' if len(out_now) == 1 else ''}" if out_now else "nothing drops out")
                  + "; " + (f"{', '.join(in_now)} now fit{'s' if len(in_now) == 1 else ''}" if in_now else "nothing new fits") + ".")
        sec["6"] = p6
    return sec, ranked, taken, spent, ready


def laid_out(lines):
    """Lines as the agenda lays them out: one blank line between blocks (a heading, a paragraph, a run of
    list lines, a table) and one after the last."""
    out = []
    for k, line in enumerate(lines):
        kind = "-" if line.startswith("- ") else "|" if line.startswith("|") else None
        before = None if k == 0 else ("-" if lines[k - 1].startswith("- ") else "|" if lines[k - 1].startswith("|") else None)
        if k and not (kind and kind == before):
            out.append("")
        out.append(line)
    return out + [""]


def tag_mark(tag):
    """An inline tag inside a block's text, written with control characters that recorded text can never hold
    (they are removed from it), so literal text like '<code>' can't be confused with real markup."""
    return "\x00" + tag + "\x01"


def marked(md_text):
    """What the page must show for one line of the agenda's Markdown: escapes resolved, **bold** as <strong>, `code` as <code>."""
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
    """What a reader sees of one line of the agenda's Markdown: escapes resolved, bold and code marks dropped."""
    out, k = [], 0
    while k < len(md_text):
        c = md_text[k]
        if c == "\\" and k + 1 < len(md_text):
            out.append(md_text[k + 1])
            k += 2
        elif md_text.startswith("**", k):
            k += 2
        elif c == "`":
            k += 1
        else:
            out.append(c)
            k += 1
    return "".join(out)


STYLE = ("body{font-family:system-ui,sans-serif;max-width:68em;margin:2em auto;padding:0 1em;line-height:1.45;color:#1f1f1f}"
         "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:.35em .5em;text-align:left;vertical-align:top}"
         "th{background:#f3f1ea}code{font-family:Menlo,monospace}h2{margin-top:1.6em}")
FOOTER = "Generated from agenda.md; edit the backlog and rerun the tool instead of editing this page."


class PageReader(html.parser.HTMLParser):
    """Reads agenda.html into a list of structure tokens (headings, paragraphs, lists, tables, rows, cells,
    each with its visible text), and notes anything the page should not have: an unknown tag, an attribute,
    text outside a block, a changed title or a changed style sheet."""
    BLOCKS = ("h1", "h2", "p", "li", "th", "td")
    FRAME = ("html", "head", "meta", "title", "style", "body")
    SHAPES = ("ul", "table", "thead", "tbody", "tr")
    INLINE = ("strong", "code", "em")
    ATTRS = {"html": [("lang", "en")], "meta": [("charset", "utf-8")]}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens, self.odd, self.cur, self.title, self.style, self.where, self.opened = [], [], None, "", "", None, None

    def handle_starttag(self, tag, attrs):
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

    def handle_data(self, data):
        if self.where == "title":
            self.title += data
        elif self.where == "style":
            self.style += data
        elif self.cur is not None:
            self.cur.append(data)
        elif data.strip():
            self.odd.append(f"text outside a block ({data.strip()[:30]!r})")


def page_matches(md, page):
    """agenda.html must have exactly the agenda's structure and text: the same headings, paragraphs, lists and tables,
    row by row and cell by cell, the agenda's title, the fixed style sheet, and nothing else (its own reading, not
    the generator's converter)."""
    want, title = [], ""
    lines = md.split("\n")
    k = 0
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
    if reader.odd:
        return "the page has " + reader.odd[0] + ", which the agenda never has"
    if reader.title != title:
        return f"the page title is {reader.title[:60]!r}, expected {title[:60]!r}"
    if reader.style != STYLE:
        return "the page's style sheet is not the fixed one (styling could hide or reorder what the agenda says)"
    got = reader.tokens
    if got == want:
        return None
    n = next(n for n in range(max(len(want), len(got))) if n >= len(want) or n >= len(got) or want[n] != got[n])
    w, g = (want[n] if n < len(want) else None), (got[n] if n < len(got) else None)
    c = 0
    if w and g and w[1] is not None and g[1] is not None:
        c = next((c for c in range(min(len(w[1]), len(g[1]))) if w[1][c] != g[1][c]), min(len(w[1]), len(g[1])))
    a = max(0, c - 30)
    show = lambda t: "(nothing)" if t is None else f"<{t[0]}>" + (" \"" + t[1][a:c + 50].replace("\x00", "<").replace("\x01", ">") + "\"" if t[1] is not None else "")
    return f"element {n + 1}: expected {show(w)}, found {show(g)}"


def raw_cells(line):
    """Cells of a row the generator wrote, keeping escapes for plain() to resolve."""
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
    cells.append(buf.strip())
    return cells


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


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=str(FOLDER))
    ap.add_argument("--no-regen", action="store_true", help="skip AC6 (generating twice and comparing bytes)")
    args = ap.parse_args()
    folder = Path(args.dir).resolve()
    try:
        try:
            bl = read(folder / "backlog.md")
        except UnicodeDecodeError:
            print("FAIL Backlog is usable input: backlog.md is not UTF-8 text. The generator must refuse it, so no agenda is right for it.")
            print("OVERALL: FAIL")
            return 1
        faults = input_faults(bl, None)
        scored, broken = assess(bl) if not faults else ({}, [])
        faults = faults or input_faults(bl, scored)
        if faults:
            print("FAIL Backlog is usable input: " + "; ".join(faults) + ". The generator must refuse it, so no agenda is right for it.")
            print("OVERALL: FAIL")
            return 1
        want, ranked, taken, spent, ready = expected(bl, scored, broken, "backlog.md")
        want = {k: laid_out(v) for k, v in want.items()}
        text = (folder / "agenda.md").read_bytes().decode("utf-8")
        got, got_order = split_sections(text)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, IndexError, StopIteration, UnicodeDecodeError) as x:
        print(f"CANNOT RUN: could not read the backlog or agenda ({type(x).__name__})")
        return 2
    names = {"head": "Header and summary (AC3 order stated, AC5 time box stated)",
             "1": "AC3 the weighting is stated",
             "2": "AC1, AC2, AC5, AC7 agenda items, reasons, signal values and fit",
             "3": "AC5 what was left out is listed",
             "4": "AC4 ready items are excluded",
             "5": "Records that need fixing are not guessed",
             "6": "Stretch: the effect of the pin"}
    good = {"head": f"summary, time box {bl['box']} minutes, readiness standard, order rule and source hash match the backlog",
            "1": "every weight and minute value matches",
            "2": f"{len(taken)} items in order ({', '.join(taken) or 'none'}), {spent} of {bl['box']} minutes; every reason names its signal and value",
            "3": f"{len(ranked) - len(taken)} left out for time ({', '.join(i for i in ranked if i not in taken) or 'none'})",
            "4": f"{len(ready)} ready items excluded ({', '.join(ready) or 'none'}), none of them on the agenda",
            "5": f"{len(broken)} unreadable values listed" if broken else "none, and none needed",
            "6": "the order without the pin and every move match"}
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
        print("FAIL Agenda structure: " + (f"unexpected section(s) {extra}" if extra else
              "the sections are out of order" if got_order != list(want) else "the file has Windows (CRLF) line endings"))
        results.append(False)
    try:
        page = (folder / "agenda.html").read_bytes().decode("utf-8")
        wrong = page_matches(text, page)
    except (OSError, UnicodeDecodeError) as x:
        wrong = f"could not read agenda.html ({type(x).__name__})"
    print("PASS AC6 agenda.html shows what agenda.md says: the same headings, paragraphs, lists and tables, cell by cell, the agenda's title, the fixed style sheet, and no other tag, attribute or text (read independently)" if wrong is None
          else f"FAIL AC6 agenda.html shows what agenda.md says: {wrong}")
    results.append(wrong is None)
    if args.no_regen:
        print("SKIP AC6 regeneration (--no-regen)")
    else:
        runs = [subprocess.run([sys.executable, str(GENERATOR), "--dir", str(folder), "--stdout"], capture_output=True) for _ in range(2)]
        same = runs[0].returncode == 0 and runs[0].stdout == runs[1].stdout == (folder / "agenda.md").read_bytes()
        refused = runs[0].stderr.decode("utf-8", "replace").strip() if runs[0].returncode else ""
        page_ok = False
        if same:
            spec = importlib.util.spec_from_file_location("refinement_agenda", GENERATOR)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            page_ok = mod.to_html(runs[0].stdout.decode("utf-8")).encode("utf-8") == (folder / "agenda.html").read_bytes()
        ok = same and page_ok
        print(f"{'PASS' if ok else 'FAIL'} AC6 generating twice gives the same order: "
              + ("two fresh runs are byte-identical to each other and to agenda.md; agenda.html matches byte for byte" if ok
                 else f"the generator refused this backlog ({refused[:160]})" if refused
                 else f"two fresh runs identical to agenda.md: {'yes' if same else 'no'}; agenda.html matches: {'yes' if page_ok else 'no'}"))
        results.append(ok)
    print("OVERALL: " + ("PASS" if all(results) else "FAIL"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
