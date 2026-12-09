# Proof · scrum-sprint-health

Attempt: `scrum-attempt-003`

## What was built

A sprint health report that shows its working, for an invented product, Kettlebook (a recipe-planning web app), on day 7 of its 10-day sprint 15:

- `participant/context/scrum/sprint-snapshot.md`: a synthetic snapshot of 23 work items (KB-301 to KB-323) with status, assignee, story points, created and updated dates, a Blocked by field and a Depends on field. It also states the snapshot date (01-12-2027), the aging threshold (3 working days) and the work-in-progress limit (2 per person). Six items have a missing or unusable field on purpose.
- `participant/context/scrum/sprint-snapshot-day-6.md`: the same sprint one working day earlier (01-11-2027, 22 items), for the "what changed" stretch goal.
- `participant/tools/sprint-health.py` reads the snapshot and writes `sprint-health.md`, then `sprint-health.html` generated from it. The report's date comes from the snapshot, never the clock, so the same snapshot always gives the same bytes.
- `participant/tools/health-check.py` is a separate checker. It has its own reader for the snapshots, its own copy of the rules and its own way of writing out what each section must say; it then compares the report with that, line by line, section by section. A missing, extra or changed line fails the section (and so the criterion) it is in. For the HTML part of AC 7 only, it reuses the generator's Markdown-to-HTML converter and checks that the HTML file matches what that converter makes from the checked Markdown.
- `participant/tools/health-run.sh` writes the run record: it generates the report twice and compares the bytes, copies out the gaps, runs the check, and plants ten faults in throwaway copies to show the check catches each one at the check it breaks.
- `participant/skills/scrum-sprint-health/SKILL.md` records the rules so they can be reused.

The scenario's board "looks green": 14 of the 22 items with a recognized status are In Progress or In Review. The report shows what that hides: four items untouched for 5 or 6 working days, two items (KB-305 and KB-306) waiting on a third (KB-309) that is not started and has no owner, and three people over the limit of 2.

## Where the important artifacts are

- Snapshot: `participant/context/scrum/sprint-snapshot.md` (and `sprint-snapshot-day-6.md`)
- Report: `participant/context/scrum/sprint-health.md` (and `sprint-health.html`)
- Run record: `participant/evidence/scrum-sprint-health/scrum-attempt-003/logs/health-run.txt`
- Tools: `participant/tools/sprint-health.py`, `participant/tools/health-check.py`, `participant/tools/health-run.sh`
- Rules: `participant/skills/scrum-sprint-health/SKILL.md`

The quest file shows `attempt-001` in its example paths. This attempt's files are in `scrum-attempt-003`, the folder the quest app created when I started it (`participant/progress.yaml` points there).

## How to reproduce the behavior

From the repository root:

```
python3 participant/tools/sprint-health.py
python3 participant/tools/health-check.py
participant/tools/health-run.sh scrum-attempt-003
```

The first command rewrites `sprint-health.md` and `sprint-health.html` with identical bytes. The second prints one PASS or FAIL line per check. The third writes the run record.

## Acceptance criteria

1. **Progress from recorded status, items shown.** Section 1 counts the Status field: 3 of the 22 items with a recognized status are Done (KB-301, KB-302, KB-316), 10 of 67 story points. Each status row lists the items it counts. KB-317 has no points, so it is left out of the points total only; KB-323 ("Parked") is not a recognized status, so it is not counted at all and is listed as a gap.
2. **Aging against a stated threshold.** The threshold, 3 working days, is in the snapshot and is shown in the report's header and in section 2's heading. An item In Progress or In Review is aging when its Updated date is more than 3 working days (Monday to Friday) before the snapshot date. KB-304, KB-305 and KB-306 were last updated 01-04-2027, 6 working days before 01-12-2027, and KB-308 on 01-05-2027, 5 working days before. KB-307 (updated 01-07-2027, exactly 3 working days) is not aging. To Do and Done items are outside the aging rule: nothing is expected to move on them.
3. **Blocked only from the Blocked by field.** KB-311 is blocked by KB-312, and KB-312 by "Supplier unit list not received", both recorded in the field. KB-310's title is "Blocked-ingredient warning on a plan", but its Blocked by field says none, so it is not blocked, and the report says so. KB-320's Blocked by is empty, so it is "not judged", never assumed unblocked.
4. **Work in progress per person, limit stated.** In Progress and In Review count. The limit is 2 per person and is stated. Chen L., Dev P. and Ema S. have 3 each, so they are over; each row lists the items counted. KB-319 has no assignee recorded, so it is not counted against anyone and is listed as a gap.
5. **Dependency risk names both items and why.** A link (Depends on, or Blocked by an item) is a risk when the item waited on is not Done and its record shows a reason it may not arrive in time, or is missing a field needed to tell. KB-321 → KB-320 is a risk because KB-320 is not started; its Blocked by is also unrecorded. KB-320 → KB-303 is not a risk: KB-303 is In Review, owned, not blocked and updated on time, so nothing recorded says it may be late. Example: "KB-305 depends on KB-309: … KB-309 is not started (To Do); KB-309 has no owner (unassigned). So KB-305 cannot finish until KB-309 is Done." There are 5 risks. The stretch chain longer than two items is KB-322 → KB-305 → KB-309: a delay at KB-309 holds up KB-305 and, through it, KB-322.
6. **Missing fields are gaps, not estimates.** Section 6 lists six items: KB-315 and KB-319 (no assignee), KB-317 (no points), KB-318 (no Updated date), KB-320 (no Blocked by) and KB-323 (unknown status "Parked"). Each row says what the report does instead, for example "aging cannot be judged, so it is neither called aging nor called fine". Elsewhere, sections 2 and 3 mark KB-318 and KB-320 "not judged", section 4 leaves KB-319 uncounted, and section 1 leaves KB-317 out of the points and KB-323 out of the counts. KB-315 is To Do, so its missing owner affects nothing else.
7. **Same snapshot, identical output.** The run record generates the report twice from the same snapshot and shows the two sha256 hashes match and `cmp` finds no difference. The check also regenerates the report and compares it byte for byte with the saved Markdown and HTML.

## My aging threshold, and one item the report could not classify

**Aging threshold: 3 working days.** In a 10-day sprint, three working days without any update is long enough that normal work (a day of coding, a day in review) still counts as moving, but short enough that a stuck item is caught with most of the sprint left. Counting working days, not calendar days, keeps a weekend from making Monday's work look stale. The scenario's "four items have not changed in six days" are the four the report flags: three at 6 working days and one, KB-308, at 5 working days (7 calendar days) (AC 2).

**An item it could not classify: KB-318 "Undo the last change in the planner".** It is In Progress, but its Updated date is missing from the snapshot. The report cannot tell whether it is moving or stuck, so it neither calls it aging nor calls it fine: it is "not judged" in section 2 and listed as a gap in section 6 (AC 2, AC 6). Guessing a date, for example its created date, would have made it look either stale or fresh with nothing behind it. KB-323 is a second example: its status "Parked" is not one the report knows, so it is not counted in progress at all (AC 1, AC 6).

## What was tested or validated

`logs/health-run.txt` records:

- The report generated twice from the same snapshot: identical sha256 for the Markdown and the HTML, and `cmp` finds no difference (AC 7).
- The gaps section, copied from the report (AC 6).
- The real report passes all 9 checks (header and summary, ACs 1 to 7, and the "what changed" stretch).
- Ten planted faults, each in a throwaway copy, each failing at the check it breaks:
  - an aging item removed (fails AC 2);
  - KB-310 counted as blocked because of its title (fails AC 3);
  - KB-318's missing date guessed and listed as aging (fails AC 2 and AC 6);
  - Dev P.'s work in progress shown as 2 (fails AC 4);
  - a dependency risk removed (fails AC 5);
  - the stated threshold changed to 5 days (fails the header check and AC 2);
  - the summary saying 1 item aging instead of 4 (fails the summary check);
  - an In Review item counted as Done (fails AC 1);
  - an added item dropped from "what changed" (fails the stretch check);
  - `sprint-health.html` hand-edited (fails AC 7).
- The generator refuses a duplicate ID and a work-item row after a blank line (exit 2, nothing written).
- The real snapshots and report are unchanged by the planted-fault runs (same hashes before and after) and still pass.
- The log contains no home, temp or user path.

## How this was reviewed

- Eight rounds of independent review before any outside review. Each round had separate reviewers: one tried to break the generator, one tried to make the checker pass a wrong report (or fail a right one), and one graded the evidence the way a quest reviewer would. The last four graders' verdicts were "would pass" or VERIFIED.
- Every finding was reproduced on a throwaway copy before anything was changed. Rounds 1 to 5 fixed every confirmed finding; from round 6 on, only what could make a criterion fail was fixed.
- What the reviews changed, in short: the checker was rewritten to write out the whole expected report on its own and compare every line, including blank lines, section order and line endings. The generator learned holidays, loops, several blockers in one cell, blockers that are already Done, written reasons that mention an item, wording that says a block is over, the same person spelled two ways, digits other than 0-9, empty titles, and very long chains (a test chain of 1,200 linked items ran in under a second during review).
- Each fixed case was kept as a local regression test during review (not included in this evidence): 31 hand-damaged reports that the checker must fail, and 86 unusual but valid snapshots that both tools must handle the same way. All of them passed on the final tools. The planted faults in `logs/health-run.txt` are the handed-in part of that testing.
- Two rounds of Copilot review on a practice pull request. Round 1's three findings were reproduced and fixed. Round 2's five findings were all edge cases that cannot change this report (for example a backslash typed inside a Status cell); they were reproduced and recorded rather than fixed, and the closest one is listed under Remaining limitations.

## Remaining limitations

- The data is synthetic and typed by hand. With a real tracker the fields would come from a sync, as in the earlier Jira and GitHub quests; "last updated" would then include comments and other edits, which can make an item look active when nobody is working on it.
- Working days are Monday to Friday, minus any holidays listed in the snapshot (none fall in this sprint). The report doesn't know about people's time off, so an item owned by someone on leave would show as aging.
- The work-in-progress count credits review work to the assignee, not the reviewer, because the snapshot has no reviewer field (see the reflection).
- A written Blocked by reason is judged by fixed wording rules (SKILL.md rule 4): a cell starting with words like "None", "Unblocked" or "Resolved" is listed as a gap, and any other text counts as blocked. Unusual phrasing, such as "Supplier list arrived, all good", would be counted as blocked until someone corrects the field.
- A dependency risk says a link may delay the waiting item; it does not estimate by how much or forecast the sprint's end.
- Cells are read as Markdown, so a backslash is treated as an escape: a hand-typed `Do\ne` in a Status cell would be read as Done. The tracker export this would come from doesn't write backslashes into field values.
- The tools are written for this quest's snapshot: IDs must look like KB-<number>. Another team's tracker would need its own reader that writes this table.

## Reflection

**Which number in your report would a team most want to argue with, and what would settle it?**

The work-in-progress count, because people would say review work isn't really theirs. The report counts In Review items against the person assigned, so Chen L.'s 3 includes two items waiting in review (one of them, KB-308, untouched for 5 working days). While an item is in review the work is usually someone else's. A reviewer field would settle it, so review work counts for the reviewer: then the over-limit list shows who is actually overloaded, and an item sitting in review with no reviewer becomes its own visible finding.

## Sensitive values

All names, dates and work items are invented (Kettlebook does not exist). Nothing links to a real tracker or internal system, and nothing was posted anywhere. No secret, token, customer name or private ticket content is in these files. The run record shows paths relative to the repository only.
