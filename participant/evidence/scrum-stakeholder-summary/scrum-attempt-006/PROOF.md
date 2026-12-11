# Proof · scrum-stakeholder-summary

Attempt: `scrum-attempt-006`

The app numbers attempts per region (this is the sixth Scrum Village attempt), so the quest page's
`attempt-001` paths are at `scrum-attempt-006` here.

## What was built

A stakeholder update in which nothing can pass as something else: every statement is labelled **FACT**,
**RISK**, **FORECAST** or **DECISION**, and a checker proves the labels and their required parts. All
data is synthetic: Tixly (an invented online ticket shop), its people, work items, numbers and dates are
made up, and nothing is sent to anyone.

- **The sources** (`participant/context/scrum/stakeholder/sources.md`): a sprint-health report and a
  scope-change report for Tixly sprint 8 (11-30-2026 to 12-11-2026), in the same form as my earlier
  sprint-health and scope-change quests. I chose Tixly because sprint 8 contains the flaky-total fix
  from my Flaky Phantom quest, which gives a real case of a statement that could be a fact or a risk.
  Every line has a fixed ID (`[H-05]`, `[C-02]`), so a fact cites an exact source line and the IDs
  don't shift when a line is added.
- **The summary** (`participant/context/scrum/stakeholder/summary.md`): a labelled headline (stretch
  goal), then **Decisions requested** first, then facts, risks and forecasts. My label format puts the
  tag at the start of each line:
  - `**FACT:** ... [H-05]`: what the sources show, citing the lines;
  - `**RISK:** ... Trigger: ... Effect: ...`;
  - `**FORECAST:** ... Range: <low> to <high>. Assumes: ...`;
  - `**DECISION:** <question>. Decision: <who decides what>. Options: (A) ...; (B) .... Needed by: <date>.`
- **The checker** (`participant/tools/stakeholder-check.py`, standard-library Python): checks every
  statement and the order of the sections against the seven criteria, and runs 83 hand-written
  cases of its own (`--self-test`) so a mistake in a rule shows up.
- **A first draft** (`drafts/summary-draft-1.md`), written the way a busy Scrum Master writes a weekly
  update, kept to show what the checker catches and what it misses.

## Where the important artifacts are

| What | Path |
|---|---|
| Sources | `participant/context/scrum/stakeholder/sources.md` |
| Summary | `participant/context/scrum/stakeholder/summary.md` |
| Label check (final summary, first draft, self-test) | `participant/evidence/scrum-stakeholder-summary/scrum-attempt-006/logs/label-check.txt` |
| Checker | `participant/tools/stakeholder-check.py` |
| First draft | `participant/evidence/scrum-stakeholder-summary/scrum-attempt-006/drafts/summary-draft-1.md` |

## How to reproduce the behavior

From the repository root (Python 3, nothing to install):

```
python3 participant/tools/stakeholder-check.py participant/context/scrum/stakeholder/summary.md participant/context/scrum/stakeholder/sources.md
python3 participant/tools/stakeholder-check.py participant/evidence/scrum-stakeholder-summary/scrum-attempt-006/drafts/summary-draft-1.md participant/context/scrum/stakeholder/sources.md
python3 participant/tools/stakeholder-check.py --self-test
```

Exit code 0 when every check passes, 1 when a problem is found, 2 when a file can't be read.

## Acceptance criteria and where the evidence is

| # | Criterion | How it is met, and the evidence |
|---|---|---|
| 1 | Every statement is labelled | Every line that isn't a heading must start with one of the four labels; `label-check.txt` lists each statement with its label and PASS (23 statements: 16 fact, 3 risk, 2 forecast, 2 decision, none with a problem). |
| 2 | Every fact cites a source | Each fact ends with source-line IDs; the checker fails a fact with no citation or one citing an ID that doesn't exist in `sources.md`. |
| 3 | A forecast states assumptions and a range | Both forecasts have `Range: <low> to <high>` (two dates or two numbers, lower first) and `Assumes:`; promise words ("will", "guarantee") fail. Sprint 9's points forecast scales the last three sprints to sprint 9's shorter, holiday-affected capacity. |
| 4 | A risk states trigger and effect | Each risk has `Trigger:` and `Effect:`. |
| 5 | A decision request states decision, options, deadline | Each has `Decision:` (who decides what), two or more different lettered options, and a real `Needed by:` date (12-14-2026, sprint 9 planning, from `[C-08]`). |
| 6 | No fact the sources don't support | Every number, date, signed change and work-item ID in a fact must appear in the lines it cites, and a fact may not contain forecast words ("on track", "will") or risk words ("could", "may"). Meaning is checked by people too: see "What the checker can't see". |
| 7 | Decisions requested comes first | The first section is "Decisions requested"; only the title and the stretch goal's one-line labelled headline come before it, it holds only decision requests, and no decision request appears anywhere else. |

## My rule for a statement that could be a risk or a fact

**Split it**, in my words: "split it so a warning can't pass as a report." The part a source shows
becomes a FACT with its citation (criteria 2 and 6); the part that might happen becomes a separate RISK
with its trigger and effect (criterion 4). One sentence never carries both.

The case that needed it: the first draft said *"The checkout page fetches prices the same way the
review page did, so it could show a wrong price."* My answer for what could go wrong: "the result could
be where a customer sees the wrong price. If they're constantly making changes, the updates may not
occur quick enough." In the summary it became:

- **FACT:** TX-212's design note has the checkout page ask the price service for the price each time the
  buyer changes the ticket type, the same way the review page did before TX-215. [H-13]
- **RISK:** The checkout page could show a wrong price. Trigger: TX-212 is built to its design note
  without meeting its acceptance criterion, and a buyer changes the ticket type while an earlier price is
  still loading, so the earlier answer arrives last. Effect: the buyer sees, and may pay, the price of a
  ticket type they no longer chose.

(The trigger is an earlier answer arriving last, not answers being slow: in the Flaky Phantom quest,
failing run 040 had two fast answers, 38.2 ms and 5.9 ms, arrive the wrong way round; see
`participant/evidence/trap-flaky-phantom/trap-attempt-002/logs/failure-rate-run.txt`.) Labelled RISK as a whole, the proven design would be
downgraded to a maybe; labelled FACT, the guess would be upgraded to proof.

## The first draft, and my predictions (made before it was checked)

The checker run on the first draft (`label-check.txt`, part 2) flagged 5 of its 12 statements, and its section heading "What happened":

| Draft line | What it said | What the checker found |
|---|---|---|
| 3 (FACT) | Sprint 8 is on track: 7 of 11 items are done. [H-05] | not in the cited lines: 8 (rule 6); reads as a forecast ("on track"): a fact states only what the sources show (rule 6) |
| 8 (DECISION) | Is the accessible seating filter on TX-213 new scope? Decision: Rosa M. records which i... | decision request gives no 'Needed by: MM-DD-YYYY' (rule 5) |
| 10 (heading) | section 'What happened' isn't one of Decisions requested, Facts, Risks, Forecasts | a rule added in review: sections may be named only Decisions requested, Facts, Risks or Forecasts |
| 14 (FACT) | TX-215 was added mid-sprint and gift cards (TX-210) moved out, so the commitment stayed... | not in the cited lines: TX-210, 26 (rule 6) |
| 21 (RISK) | Refunds might slip again. | risk names no trigger (rule 4); risk names no effect (rule 4) |
| 25 (FORECAST) | The checkout price (TX-212) will be done by 12-11-2026. Assumes: Omar K. isn't pulled o... | forecast gives no range (Range: <low> to <high>) (rule 3); forecast reads as a promise ("will") (rule 3, safety) |

| Prediction | Result |
|---|---|
| P1: the checker flags 2 to 4 of about 15 statements in the first draft, "a few slips like missing sources" | 5 of 12 flagged: more than predicted. Two of them were facts the cited lines didn't support, as I expected. |
| P2: forecasts passing as facts are the most common mistake, because "forecasts sound like facts in updates" | Right in spirit: the worst line was the scenario's own mistake, the headline "Sprint 8 is on track". The forecast "will be done by 12-11-2026" was the same habit the other way round, a hope worded as a promise. |
| P3: putting decisions first makes a stakeholder act, because "they see the ask right away" | Not measurable here; it is my reasoning. The scenario's stakeholder approved a budget thinking it was a report; with the request first, labelled and dated, it can't be read as news. |

**What the checker can't see.** Four lines of the first draft passed the checker but were wrong or unrealistic:

1. "The refund button (TX-209) has been blocked … **since 12-02-2026**": the source says the sandbox was
   **requested** on 12-02-2026. The date matched; the meaning didn't.
2. "The order summary email (TX-204) has been **in review for 5 working days**": the source says it was
   **last updated** 5 working days ago.
3. The checkout sentence above: a fact and a warning in one RISK line.
4. The forecast assumed "no one out for the holidays". Nothing in the sources contradicted that when
   the draft was written; reading for meaning, a reviewer pointed out that sprint 9 runs into Christmas,
   so I added the team calendar and sprint 9's dates as source lines (`[H-20]`, `[C-10]`), and the final
   forecast scales to the shorter sprint. The checker can't judge whether an assumption is realistic.

The checker proves structure and numbers; meaning still needs a person. Independent reviewers read the
summary for meaning in every round, and their findings are fixed (below).

## Stretch goal

- **A labelled headline:** `**Headline:** **FACT:** On day 9 of 10, 7 of 11 sprint 8 items are Done
  (18 of 26 points), including TX-215 …` with its eight source lines. It replaces the scenario's "on track",
  which was a forecast passing as a fact. The checker treats the headline like any statement.
- Not done: comparing two weeks to show which forecasts held. The forecasts here state their range and
  assumptions so that next week's update can check them line by line.

## What was tested or validated

- `label-check.txt`: the final summary (RESULT: ALL CHECKS PASS), the first draft (the problems above),
  and the self-test (83 of 83 cases as expected).
- Independent review before hand-in; each finding was reproduced before it was fixed.
  - **Four rounds by separate reviewers:** one read the checker for bypasses, one read the sources,
    the summary and this PROOF for meaning (round 4 combined both and found nothing above Low).
  - **What they caught that the checker let through** (each now a self-test case): a fact placed above
    the decisions, a promise in a heading or a contraction ("we'll"), a "range" with the same date at
    both ends, a field holding only a full stop.
  - **What they caught in meaning:** a risk stating a fact no source gives, a design note worded as
    current behaviour, and a sprint 9 forecast that ignored the holidays.
  - **Copilot, on a practice pull request (never merged), four rounds:** 9, 6, 2 and 0 points (one of
    round 3's was a gap opened by a round-2 fix). 16 fixed, each with a self-test case; 1 kept as a
    limitation (see below). The checker ends at version 2.6.0 with 83 hand-written cases.
- The quest app's own gates: `local-data/pre-submit-check.py` reports "app gates: clear".

## Reflection

Which sentence in a real update I have read would fail this standard? **"Testing is complete"**, when
only part had been tested. It is a fact with no source (criterion 2) that claims more than the evidence
shows (criterion 6). Under my split rule it becomes a FACT naming what was tested, citing the test
report, and a RISK for the untested part, with its trigger (a defect in the untested part reaches
users) and its effect.

## Remaining limitations

- **The checker checks tokens, not meaning:** a fact with the right numbers can still say the wrong
  thing (the four draft lines above). People reading for meaning are part of the method.
- **It can't find a fact hidden inside a risk or a forecast**: a RISK may say "could", so a sentence that
  also states a known fact passes. My split rule is applied by hand.
- **People's names and words like "blocked" aren't checked** against the sources; only numbers, dates,
  signs, number words and work-item IDs are.
- **A fact may not say "should" or "will"**, even when quoting a requirement ("the criterion says the
  price should match"); the writer says "requires" instead. Telling a quoted requirement from a
  prediction needs a reader, so the checker fails safe.
- **Forecasts aren't checked against the sources**: their numbers come from stated assumptions, which
  the reader judges.
- **Sources are written by hand** in the form of my earlier reports, not generated by those tools.

## Sensitive values

No secret, token, customer name or private ticket content is here. Tixly, Rosa M., Omar K., the work
items, numbers and dates are invented. The checker prints only repository-relative paths, and the log
has no home-folder path.
