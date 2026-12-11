#!/usr/bin/env python3
"""Check a stakeholder summary against its sources (quest scrum-stakeholder-summary).

  python3 participant/tools/stakeholder-check.py <summary.md> <sources.md>
  python3 participant/tools/stakeholder-check.py --self-test

Every line of the summary that isn't a heading or blank is a statement, and must start with a label:

  - **FACT:** <what is known> [H-05] [C-02]
  - **RISK:** <what might happen>. Trigger: <what would set it off>. Effect: <what it would do>.
  - **FORECAST:** <what is expected>. Range: <low> to <high>. Assumes: <what must hold>.
  - **DECISION:** <the question>. Decision: <who decides what>. Options: (A) ...; (B) .... Needed by: MM-DD-YYYY.

The headline (stretch goal) is the line `**Headline:** **FACT:** ...` and is checked like any statement.

Checks, by acceptance criterion:
  1. every statement carries one of the four labels (one statement per line; "- " or "* " bullets);
  2. every fact cites at least one source line, and every cited ID exists in the sources;
  3. every forecast has a range (two dates or two numbers, lower first) and its assumptions, and no
     promise words ("will", "we'll", "guarantee", "commit");
  4. every risk names a trigger and an effect;
  5. every decision request names the decision, two or more different, described options, and a real
     "Needed by" date not before the date in the summary's title;
  6. every number, date, sign (+3, -5), work item and number word in a fact appears in the source lines
     it cites (numbers are found wherever they are written, as in 90k or Sprint9; "seven" is supported by
     "7"), and a fact has no forecast, risk or promise words (it would be a forecast, a risk or a
     commitment passing as a fact; past or noun uses like "the commitment was 26 points" are history);
  7. the first section is "Decisions requested", only the title and one headline come before it, it
     holds only decision requests, and every decision request is in it.
Also: headings make no claims (no forecast, risk or promise words anywhere in them; one # title; ##
sections named only Decisions requested, Facts, Risks or Forecasts, with free text after a colon); a field
(Trigger, Effect, Assumes, Decision) must hold real words, not just punctuation; zero-width characters are
removed and dash-like minus signs read as "-" before checking, and Cyrillic or Greek look-alike letters
fail a statement.

Not checked (a person reads for these): meaning (a fact can use the source's numbers and still say
something else); a known fact inside a risk or forecast; people's names, ordinal and quantity words
("third", "a quarter"); whether a forecast's assumptions are realistic. A fact may not contain "should"
or "will" even when quoting a requirement: write "requires" or "the criterion is" instead.

Prints one line per statement and per rule, then RESULT. Exit 0 when every check passes, 1 when any
fails, 2 when a file can't be read. Prints no path outside the repository. Standard library only.
"""
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

VERSION = "2.6.0"
LABELS = ("FACT", "RISK", "FORECAST", "DECISION")
STATEMENT = re.compile(r"^(?:\*\*Headline:\*\* )?(?:[-*] )?\*\*(?P<label>[A-Z ]+):\*\* (?P<text>.+)$")
CITATION = re.compile(r"\[([HC]-\d{2})\]")
SOURCE_LINE = re.compile(r"^- \[([HC]-\d{2})\] (.+)$")
DATE = re.compile(r"\b\d{2}-\d{2}-\d{4}\b")
ITEM = re.compile(r"\bTX-\d+\b")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
# A number with a sign, written as a change: "+3 added", "-5 removed". A fact that gives a sign must find the
# same sign in its source; a plain number is supported by the number with or without a sign.
SIGNED = re.compile(r"(?<![\w.])[+-]\d+(?:\.\d+)?")
NUMBER_WORDS = re.compile(
    r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|dozen|half|twice|double|triple)\b",
    re.I,
)
# Words that make a sentence about the future (a forecast) or about something that might happen (a risk).
FORECAST_WORDS = re.compile(r"\b(will|won't|\w+'ll|shall|going to|on track|expect(?:s|ed)?|should|likely|forecast|by next)\b", re.I)
RISK_WORDS = re.compile(r"\b(may|might|could|risk)\b", re.I)
PROMISE_WORDS = re.compile(r"\b(will|won't|\w+'ll|shall|guarantee(?:s|d|ing)?|promis(?:e|es|ed|ing)|commit(?:s|ted|ting|ment)?|definitely|for sure)\b", re.I)
# A promise made now, in a fact: past or noun uses ("was committed", "the commitment is 26 points") are history.
FACT_PROMISE = re.compile(r"\b(guarantee(?:s|ing)?|promis(?:e|es|ing)|commit(?:s)? to|committing|definitely|for sure)\b", re.I)
# Number words and the numbers they stand for, so "Seven of 11" is supported by "7 of 11".
WORD_VALUES = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                                 "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORD_VALUES.update({"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90"})
NEEDED_BY = re.compile(r"Needed by: (\d{2}-\d{2}-\d{4})\b")
# The only section headings a summary may use; a heading names a section and makes no claim of its own.
SECTIONS = {"Decisions requested": "DECISION", "Facts": "FACT", "Risks": "RISK", "Forecasts": "FORECAST"}


def tokens(text):
    """The checkable details of a sentence: dates, work items, signed numbers, then every other number
    (including one written against letters, like 90k or Sprint9)."""
    found = DATE.findall(text)
    rest = DATE.sub(" ", text)
    found += ITEM.findall(rest)
    rest = ITEM.sub(" ", rest)
    signed = SIGNED.findall(rest)
    found += signed
    rest = SIGNED.sub(" ", rest)
    found += NUMBER.findall(rest)
    return found


def supported(token, support_tokens):
    if token[0] in "+-":
        return token in support_tokens
    return token in support_tokens or "+" + token in support_tokens or "-" + token in support_tokens


FIELD_NAMES = "Trigger|Effect|Range|Assumes|Decision|Options|Needed by"


def field(text, name):
    """What a statement gives for one field ("Trigger: ..."), up to the next field or the end; None when the
    field is missing or holds no real words (only punctuation, or a single character)."""
    m = re.search(rf"\b{name}: (.*?)(?=\s*\b(?:{FIELD_NAMES}):|$)", text)
    if not m or not re.search(r"[A-Za-z0-9]{2,}", m.group(1)):
        return None
    return m.group(1)


# Characters that look like plain text but would hide a word from the checks: zero-width characters are
# removed; a minus sign or a dash that looks like "-" becomes "-"; an em dash (punctuation, never a sign)
# and a no-break space become a space.
INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
DASHES = dict.fromkeys(map(ord, "\u2212\u2013\u2010\u2011"), "-")
SPACES = dict.fromkeys(map(ord, "\u2014\u00a0\u202f"), " ")


def plain(text):
    return text.replace("\u2019", "'").replace("\u2018", "'").translate(INVISIBLE).translate(DASHES).translate(SPACES)


def real_date(text):
    try:
        return datetime.strptime(text, "%m-%d-%Y")
    except ValueError:
        return None


def range_value(text):
    """The value at one end of a range: a real date, or a number (any unit after it). None if neither."""
    # The value must start the bound (after "about" or similar), so "TBD (sprint 9)" has no value.
    start = re.match(r"\s*(?:(?:about|around|roughly|approximately|~)\s*)?", text, re.I).end()
    date = DATE.match(text, start)
    if date:
        return real_date(date.group(0))
    number = re.compile(r"([+-])?(\d+(?:\.\d+)?)").match(text, start)
    return float((number.group(1) or "") + number.group(2)) if number else None


def read_sources(text):
    lines = {}
    for line in text.splitlines():
        m = SOURCE_LINE.match(line.strip())
        if m:
            if m.group(1) in lines:
                raise SourcesProblem(f"source line ID {m.group(1)} appears twice")
            lines[m.group(1)] = m.group(2)
    return lines


class SourcesProblem(Exception):
    pass


def check(summary_text, sources_text):
    """Returns (statement results, rule results). Each statement result: (line number, label, problems)."""
    summary_text = plain(summary_text)
    sources = read_sources(plain(sources_text))
    as_of = None
    statements = []
    section_index = -1  # -1 until the first ## heading; 0 is the first section
    first_section = None
    titles = 0
    before_decisions = []
    decision_outside = []
    non_decision_in_first = []
    heading_problems = []
    headlines = []
    for number, raw in enumerate(summary_text.splitlines(), start=1):
        line = raw.strip()
        if line == "":
            continue
        if re.match(r"#+(\s|$)", line):
            level = len(line) - len(line.lstrip("#"))
            heading = line[level:].strip()
            if level == 1:
                titles += 1
                title_date = DATE.search(heading)
                as_of = real_date(title_date.group(0)) if title_date else None
                claim = FORECAST_WORDS.search(heading) or RISK_WORDS.search(heading) or PROMISE_WORDS.search(heading)
                if claim:
                    heading_problems.append(f'line {number}: the title makes a claim ("{claim.group(0)}"); put it in a labelled statement')
            elif level == 2:
                section_index += 1
                claim = FORECAST_WORDS.search(heading) or RISK_WORDS.search(heading) or PROMISE_WORDS.search(heading)
                if claim:
                    heading_problems.append(f'line {number}: the section heading makes a claim ("{claim.group(0)}"); put it in a labelled statement')
                name = heading.split(":")[0].strip()
                if first_section is None:
                    first_section = name
                if name not in SECTIONS:
                    heading_problems.append(f"line {number}: section {heading!r} isn't one of {', '.join(SECTIONS)}")
                elif section_index > 0 and name == "Decisions requested":
                    heading_problems.append(f"line {number}: a second 'Decisions requested' section")
            else:
                heading_problems.append(f"line {number}: only one # title and ## sections are allowed")
            continue
        problems = []
        m = STATEMENT.match(line)
        headline = line.startswith("**Headline:**")
        if headline:
            headlines.append(number)
        if not m or m.group("label") not in LABELS:
            statements.append((number, None, ["no label: starts without FACT, RISK, FORECAST or DECISION (rule 1)"]))
            if section_index < 0 and not headline:
                before_decisions.append(number)
            continue
        label, text = m.group("label"), m.group("text")
        # Cyrillic and Greek letters can look exactly like Latin ones and hide a word ("wіll") from the checks;
        # accented Latin letters (José) are ordinary text.
        if re.search(r"\*\*[A-Z][A-Z ]*:\*\*", text):
            problems.append("a second label on the same line: one statement per line, so each gets its own checks (rule 1)")
        odd = sorted({c for c in text if unicodedata.name(c, "").startswith(("CYRILLIC", "GREEK"))})
        if odd:
            problems.append(f"contains Cyrillic or Greek letters ({''.join(odd)}): a look-alike can hide a word from the checks")
        if section_index < 0 and not headline:
            before_decisions.append(number)
        if label == "DECISION" and section_index != 0:
            decision_outside.append(number)
        if label != "DECISION" and section_index == 0:
            non_decision_in_first.append(number)
        cited = CITATION.findall(text)
        if label == "FACT":
            if not cited:
                problems.append("fact cites no source line (rule 2)")
            missing = [c for c in cited if c not in sources]
            if missing:
                problems.append(f"cites source lines that don't exist: {', '.join(missing)} (rule 2)")
            body = CITATION.sub(" ", text)
            support = " ".join(sources.get(c, "") for c in cited)
            support_tokens = (set(tokens(support)) | {d[-4:] for d in DATE.findall(support)}
                              | {WORD_VALUES[w.lower()] for w in NUMBER_WORDS.findall(support) if w.lower() in WORD_VALUES})
            unsupported = [t for t in tokens(body) if not supported(t, support_tokens)]
            words = [w for w in NUMBER_WORDS.findall(re.sub(r"\bno one\b", " ", body, flags=re.I))
                     if not re.search(rf"\b{re.escape(w)}\b", support, re.I) and WORD_VALUES.get(w.lower()) not in support_tokens]
            if cited and not missing and (unsupported or words):
                problems.append(f"not in the cited lines: {', '.join(dict.fromkeys(unsupported + words))} (rule 6)")
            if FACT_PROMISE.search(body):
                problems.append(f'reads as a promise ("{FACT_PROMISE.search(body).group(0)}"): a fact states only what the sources show (rule 6, safety)')
            if FORECAST_WORDS.search(body):
                problems.append(f'reads as a forecast ("{FORECAST_WORDS.search(body).group(0)}"): a fact states only what the sources show (rule 6)')
            if RISK_WORDS.search(body):
                problems.append(f'reads as a risk ("{RISK_WORDS.search(body).group(0)}"): split the known part from the warning (rule 6)')
        elif label == "RISK":
            if not field(text, "Trigger"):
                problems.append("risk names no trigger (rule 4)")
            if not field(text, "Effect"):
                problems.append("risk names no effect (rule 4)")
        elif label == "FORECAST":
            given = field(text, "Range")
            rng = re.search(r"^(.+?) to (.+?)[.;]?\s*$", given) if given else None
            if not rng:
                problems.append("forecast gives no range (Range: <low> to <high>) (rule 3)")
            else:
                low, high = range_value(rng.group(1)), range_value(rng.group(2))
                if low is None or high is None or type(low) is not type(high):
                    problems.append("forecast range needs a date or a number at both ends (rule 3)")
                elif not low < high:
                    problems.append("forecast range must run from a lower to a higher value: a single value is not a range (rule 3)")
            if not field(text, "Assumes"):
                problems.append("forecast states no assumptions (rule 3)")
            # The assumptions may describe existing work ("the 26-point commitment"); everything else may not promise.
            # Check the Assumes span itself (cut out by position, not by matching its text elsewhere) with the
            # promise words minus the history words "commitment" and "committed".
            span = re.search(rf"\bAssumes: (.*?)(?=\s*\b(?:{FIELD_NAMES}):|$)", text)
            rest, assumes = (text[:span.start(1)] + text[span.end(1):], span.group(1)) if span else (text, "")
            promise = PROMISE_WORDS.search(rest) or next(
                (m for m in PROMISE_WORDS.finditer(assumes) if m.group(0).lower() not in ("commitment", "committed")), None)
            if promise:
                problems.append(f'forecast reads as a promise ("{promise.group(0)}") (rule 3, safety)')
        elif label == "DECISION":
            if not field(text, "Decision"):
                problems.append("decision request names no decision (rule 5)")
            options = field(text, "Options")
            parts = re.split(r"\(([A-Z])\)", options) if options else []
            # parts: [text before (A), "A", its description, "B", its description, ...]
            found = list(zip(parts[1::2], parts[2::2]))
            letters = [letter for letter, _ in found]
            texts = [re.sub(r"[\s;.,]+", " ", body).strip().lower() for _, body in found]
            meaningless = [body for body in texts if not re.search(r"[a-z0-9]{2,}", body)]
            if len(found) < 2 or len(set(letters)) != len(letters) or meaningless or len(set(texts)) != len(texts):
                problems.append("decision request needs two or more different options, each lettered (A), (B) and described (rule 5)")
            needed = NEEDED_BY.search(text)
            if not needed:
                problems.append("decision request gives no 'Needed by: MM-DD-YYYY' (rule 5)")
            elif real_date(needed.group(1)) is None:
                problems.append(f"'Needed by' date {needed.group(1)} isn't a real date (rule 5)")
            elif as_of and real_date(needed.group(1)) < as_of:
                problems.append(f"'Needed by' date {needed.group(1)} is before the summary's date (rule 5)")
        statements.append((number, label, problems))

    rules = []
    rules.append(("rule 7: the first section is 'Decisions requested'", first_section == "Decisions requested", f"first section: {first_section!r}"))
    rules.append(("rule 7: nothing but the title and one headline comes before it", not before_decisions and len(headlines) <= 1, f"statements before it on lines {before_decisions}; headlines on lines {headlines}"))
    rules.append(("rule 7: the first section holds only decision requests", not non_decision_in_first, f"other statements on lines {non_decision_in_first}"))
    rules.append(("rule 7: every decision request is in the first section", not decision_outside, f"decision requests elsewhere on lines {decision_outside}"))
    rules.append(("headings make no claims and use only the four sections", not heading_problems and titles <= 1, "; ".join(heading_problems) or f"{titles} titles"))
    rules.append(("the summary has at least one statement", bool(statements), "no statements"))
    return statements, rules


def report(summary_path, sources_path):
    texts = []
    for path in (summary_path, sources_path):
        try:
            # utf-8-sig: a byte-order mark at the start, which some editors add, is not part of the text.
            texts.append(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError) as problem:
            # Only the file's name as the repository sees it: never a full path.
            print(f"stakeholder-check: can't read {shown(path)}: {type(problem).__name__}")
            return 2
    summary_text, sources_text = texts
    try:
        statements, rules = check(summary_text, sources_text)
    except SourcesProblem as problem:
        print(f"stakeholder-check: the sources can't be used: {problem}")
        return 2
    print(f"stakeholder-check {VERSION}: {shown(summary_path)} against {shown(sources_path)}")
    counts = {label: 0 for label in LABELS}
    failed = 0
    for number, label, problems in statements:
        if label:
            counts[label] += 1
        status = "PASS" if not problems else "FAIL"
        failed += bool(problems)
        print(f"  {status}  line {number:>3}  {label or 'NO LABEL'}" + ("" if not problems else ": " + "; ".join(problems)))
    print(f"Statements: {len(statements)} ({', '.join(f'{counts[k]} {k.lower()}' for k in LABELS)}); with a problem: {failed}")
    rule_failed = 0
    for name, ok, detail in rules:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" ({detail})"))
        rule_failed += not ok
    passed = failed == 0 and rule_failed == 0
    print(f"RESULT: {'ALL CHECKS PASS' if passed else 'PROBLEMS FOUND'}")
    return 0 if passed else 1


def shown(path):
    """A path as the repository sees it, never the home folder."""
    full = Path(path).resolve()
    repository = Path(__file__).resolve().parents[2]
    try:
        return str(full.relative_to(repository))
    except ValueError:
        return full.name


# Hand-written cases: each summary line, with the problem the checker must find (None = must pass).
SELF_TEST_SOURCES = """- [H-01] Sprint 8 runs 11-30-2026 to 12-11-2026.
- [H-05] Progress: 7 of 11 items are Done, 18 of 26 story points.
- [C-02] Added: TX-215, 3 points, added 12-03-2026.
- [C-05] Net 0: +3 added, -5 removed.
- [H-18] Velocity, last three sprints: 21, 24, 19 points.
"""
SELF_TEST_CASES = [
    ("- **FACT:** 7 of 11 items are Done, 18 of 26 points. [H-05]", None),
    ("- **FACT:** TX-215 was added on 12-03-2026. [C-02]", None),
    ("- **FACT:** TX-215 was added on 12-04-2026. [C-02]", "not in the cited lines: 12-04-2026"),
    ("- **FACT:** 8 of 11 items are Done. [H-05]", "not in the cited lines: 8"),
    ("- **FACT:** 7 of 11 items are Done.", "fact cites no source line"),
    ("- **FACT:** 3 points were added and 5 removed. [C-05]", None),
    ("- **FACT:** 3 points were added and 6 removed. [C-05]", "not in the cited lines: 6"),
    ("- **FACT:** 7 of 11 items are Done. [H-99]", "cites source lines that don't exist: H-99"),
    ("- **FACT:** The sprint is on track. [H-05]", "reads as a forecast"),
    ("- **FACT:** TX-215 could break checkout. [C-02]", "reads as a risk"),
    ("- 7 of 11 items are Done. [H-05]", "no label"),
    ("- **NOTE:** 7 of 11 items are Done. [H-05]", "no label"),
    ("- **RISK:** Checkout may show a wrong price. Trigger: a late answer. Effect: a wrong charge.", None),
    ("- **RISK:** Checkout may show a wrong price. Effect: a wrong charge.", "risk names no trigger"),
    ("- **RISK:** Checkout may show a wrong price. Trigger: a late answer.", "risk names no effect"),
    ("- **FORECAST:** Sprint 9 finishes TX-212. Range: 12-16-2026 to 12-18-2026. Assumes: no new blocker.", None),
    ("- **FORECAST:** Sprint 9 finishes TX-212. Range: 12-18-2026 to 12-18-2026. Assumes: no new blocker.", "single value is not a range"),
    ("- **FORECAST:** Sprint 9 finishes TX-212 by 12-18-2026. Assumes: no new blocker.", "gives no range"),
    ("- **FORECAST:** Sprint 9 finishes TX-212. Range: 12-16-2026 to 12-18-2026.", "states no assumptions"),
    ("- **FORECAST:** We will finish TX-212. Range: 12-16-2026 to 12-18-2026. Assumes: no new blocker.", "reads as a promise"),
    ("- **DECISION:** Audit first? Decision: Rosa M. picks the order. Options: (A) audit; (B) gift cards. Needed by: 12-14-2026.", None),
    ("- **DECISION:** Audit first? Options: (A) audit; (B) gift cards. Needed by: 12-14-2026.", "names no decision"),
    ("- **DECISION:** Audit first? Decision: Rosa M. picks. Options: (A) audit. Needed by: 12-14-2026.", "two or more different options"),
    ("- **DECISION:** Audit first? Decision: Rosa M. picks. Options: (A) audit; (B) gift cards.", "no 'Needed by"),
    ("- **FACT:** The budget is 90k and Sprint9 is done. [H-05]", "not in the cited lines: 90, 9"),
    ("- **FACT:** eight of 11 items are Done. [H-05]", "not in the cited lines: eight"),
    ("- **FACT:** The net change is -3 points. [C-05]", "not in the cited lines: -3"),
    ("- **FORECAST:** Done soon. Range: 12-18-2026 to 12-18-2026 at the latest. Assumes: no new blocker.", "single value is not a range"),
    ("- **FORECAST:** Done soon. Range: 12-18-2026 to 12-18-2026; Assumes: no new blocker.", "single value is not a range"),
    ("- **FORECAST:** Done soon. Range: soon to soon-ish. Assumes: no new blocker.", "needs a date or a number at both ends"),
    ("- **FORECAST:** Done soon. Range: 12-18-2026 to 12-16-2026. Assumes: no new blocker.", "lower to a higher"),
    ("- **DECISION:** Audit? Decision: Rosa M. picks. Options: (A) audit; (A) audit. Needed by: 12-14-2026.", "two or more different options"),
    ("- **DECISION:** Audit? Decision: Rosa M. picks. Options: (A) audit; (B). Needed by: 12-14-2026.", "two or more different options"),
    ("- **DECISION:** Audit? Decision: Rosa M. picks. Options: (A) audit; (B) wait. Needed by: 13-45-2026.", "isn't a real date"),
    ("- **FACT:** We'll ship TX-215 on 12-03-2026. [C-02]", "reads as a forecast"),
    ("- **FACT:** TX-215 won\u2019t make it. [C-02]", "reads as a forecast"),
    ("- **FORECAST:** We'll deliver TX-215, we commit. Range: 12-16-2026 to 12-18-2026. Assumes: no new blocker.", "reads as a promise"),
    ("- **FACT:** The net change:-3 points. [C-05]", "not in the cited lines: -3"),
    ("- **FACT:** No one is blocked; 7 of 11 are Done. [H-05]", None),
    ("- **FORECAST:** Done soon. Range: about 3 to 5 points. Assumes: no new blocker.", None),
    ("- **RISK:** Checkout may break. Trigger: Effect: .", "risk names no trigger"),
    ("- **FORECAST:** Done soon. Range: 3 points to TBD (sprint 9). Assumes: no new blocker.", "needs a date or a number at both ends"),
    ("##Facts: 99 of 100 items are Done.", "no label"),
    ("- **FACT:** The last 3 sprints completed 21, 24 and 19 points. [H-18]", None),
    ("- **FORECAST:** Done soon. Range: 15 to 19 points. Assumes: the sprint 8 commitment of 26 points stays the same.", None),
    ("- **FORECAST:** Done soon. Range: 15 to 19 points. Assumes: we commit to no new work.", "reads as a promise"),
    ("- **FORECAST:** We expect net scope growth. Range: +3 to +5 points. Assumes: no new blocker.", None),
    ("- **FORECAST:** Done soon. Range: 15 to 19 points. Assumes: no new blocker. We will deliver TX-212.", "reads as a promise"),
    ("- **FORECAST:** We will deliver TX-212. Range: 15 to 19 points. Assumes: We will deliver TX-212.", "reads as a promise"),
    ("- **DECISION:** Order? Decision: Rosa M. picks. Options: (A) prioritize TX-212; (B)\tNeeded by: 12-14-2026.", "two or more different options"),
    ("- **FORECAST:** We are committing to finish TX-212. Range: 12-15-2026 to 12-18-2026. Assumes: no new blocker.", "reads as a promise"),
    ("- **FACT:** 7 of 11 items are Done. [H-05] **DECISION:** Please approve the budget.", "a second label"),
    ("- **FACT:** Seven of 11 items are Done, 18 of 26 story points. [H-05]", None),
    ("- **FACT:** We guarantee delivery of TX-215. [C-02]", "reads as a promise"),
    ("- **FORECAST:** Done soon. Range: 12-15-2026 to TBD Assumes: staff available on 12-18-2026.", "needs a date or a number at both ends"),
    ("- **DECISION:** Order? Decision: Rosa M. picks. Options: (A) prioritize (TX-212); (B) prioritize (TX-210). Needed by: 12-14-2026.", None),
    ("- **DECISION:** Order? Decision: Rosa M. picks. Options: (A) ???; (B) !!!. Needed by: 12-14-2026.", "two or more different options"),
    ("- **RISK:** Checkout may break. Trigger: . Effect: .", "risk names no effect"),
    ("- **FORECAST:** Done soon. Range: 15 to 19 points. Assumes: .", "states no assumptions"),
    ("- **DECISION:** Audit? Decision: . Options: (A) audit; (B) wait. Needed by: 12-14-2026.", "names no decision"),
    ("- **FACT:** The net change was \u22123 points. [C-05]", "not in the cited lines: -3"),
    ("- **FACT:** The net change was \u22125 points. [C-05]", None),
    ("- **FACT:** Velocity was sixty points. [H-05]", "not in the cited lines: sixty"),
    ("- **FACT:** The sprint wi\u200bll end. [H-01]", "reads as a forecast"),
    ("- **FACT:** The sprint w\u0456ll end. [H-01]", "look-alike"),
    ("- **FACT:** Sprint 8 ends in 2026. [H-01]", None),
    ("* **FACT:** Sprint 8 ends in 2026. [H-01]", None),
    ("- **FORECAST:** The change lands. Range: -5 to 3 points. Assumes: no new blocker.", None),
    ("- **FACT:** TX-215 was added on 12-03-2026, reviewed by Jos\u00e9. [C-02]", None),
    ("- **FACT:** TX-215 was added \u2014 3 points \u2014 on 12-03-2026. [C-02]", None),
    ("- **RISK:** Checkout may break. Trigger:\u00a0a late answer. Effect: a wrong charge.", None),
]


def self_test():
    failures = 0
    for line, expected in SELF_TEST_CASES:
        section = "## Decisions requested\n" if line.startswith("- **DECISION") else "## Decisions requested\n## Update\n"
        statements, _ = check(section + line + "\n", SELF_TEST_SOURCES)
        problems = "; ".join(statements[0][2])
        ok = (expected is None and problems == "") or (expected is not None and expected in problems)
        failures += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {'must pass' if expected is None else 'must find: ' + expected}" + ("" if ok else f"  (got: {problems or 'no problem'})"))
    # Rule 7 cases: order of sections, built from a passing decision request and a passing fact.
    decision = next(line for line, want in SELF_TEST_CASES if want is None and line.startswith("- **DECISION"))
    fact = next(line for line, want in SELF_TEST_CASES if want is None and line.startswith("- **FACT"))
    good = "## Decisions requested\n" + decision + "\n## Facts\n" + fact + "\n"
    late = "## Facts\n" + fact + "\n## Decisions requested\n" + decision + "\n"
    mixed = "## Decisions requested\n" + decision + "\n" + fact + "\n"
    stray = "## Decisions requested\n" + decision + "\n## Facts\n" + decision + "\n"
    for name, text, rule, want in [
        ("decisions first", good, 0, True), ("decisions not first", late, 0, False),
        ("a fact in the decisions section", mixed, 2, False), ("a decision outside the first section", stray, 3, False),
        ("a fact above the first section", "# Title\n" + fact + "\n" + good, 1, False),
        ("a second 'Decisions requested' section", good + "## Decisions requested\n" + decision + "\n", 3, False),
        ("a promise in the title", "# Sprint 9 will ship for sure\n" + good, 4, False),
        ("a section that isn't one of the four", good + "## Good news\n" + fact + "\n", 4, False),
        ("a claim after a section's colon", good + "## Facts: on track, guaranteed\n" + fact + "\n", 4, False),
        ("a note after the first section's colon", good.replace("## Decisions requested", "## Decisions requested: for the product owner"), 0, True),
        ("two headlines above the decisions", "**Headline:** " + fact[2:] + "\n**Headline:** " + fact[2:] + "\n" + good, 1, False),
    ]:
        _, rules = check(text, SELF_TEST_SOURCES)
        ok = rules[rule][1] == want
        failures += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  rule 7: {name}")
    # A "Needed by" date before the date in the summary's title.
    past = "# Update as of 12-10-2026\n## Decisions requested\n" + decision.replace("12-14-2026", "01-01-2001") + "\n"
    statements, _ = check(past, SELF_TEST_SOURCES)
    ok = "before the summary's date" in "; ".join(statements[0][2])
    failures += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  rule 5: a 'Needed by' date before the summary's date")
    total = len(SELF_TEST_CASES) + 12
    print(f"Self-test: {total - failures} of {total} cases as expected")
    print(f"RESULT: {'SELF-TEST PASSES' if failures == 0 else 'SELF-TEST FAILS'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if len(sys.argv) != 3:
        print(__doc__.split("\n\n")[1])
        sys.exit(2)
    sys.exit(report(sys.argv[1], sys.argv[2]))
