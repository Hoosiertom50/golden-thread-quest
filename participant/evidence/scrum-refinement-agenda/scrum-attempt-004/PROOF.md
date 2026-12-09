# Proof · scrum-refinement-agenda

Attempt: `scrum-attempt-004`

## What was built

A refinement agenda that puts the work most in need of discussion first, for an invented product, Kettlebook (a recipe-planning web app), ahead of its sprint 16:

- `participant/context/scrum/refinement/backlog.md`: a synthetic backlog of 18 items (KB-401 to KB-418). Each records its business priority, whether the next sprint goal needs it, its estimate, how many acceptance criteria it has, how many open questions, what it depends on (resolved or unresolved) and its risk. The file also states:
  - the time box (60 minutes);
  - the estimate limit (8 points);
  - one pinned item (KB-405).

  Seven items are ready. Eleven need refinement for different reasons: no criteria, open questions, an unresolved dependency, high risk, an estimate over the limit, and one with no estimate. I wrote the backlog so that each rule (each signal, the pin and the no-skip time box) has at least one case.
- `participant/tools/refinement-agenda.py` reads the backlog and writes `agenda.md`, then `agenda.html` generated from it. Nothing in the agenda comes from the clock, so the same backlog always gives the same bytes.
- `participant/tools/refinement-check.py` is a separate checker with its own reader and its own wording. It checks the backlog is usable input, writes out the whole expected agenda and compares it line by line, section by section, so any missing, extra, reordered or changed line fails the criterion that section carries.
- The checker also reads `agenda.html` on its own: same headings, lists and tables, cell by cell, and nothing else. For AC 6 it runs the generator twice and compares the bytes.
- `participant/tools/agenda-run.sh` writes the run record:
  - it generates the agenda twice and compares the bytes and the order;
  - it copies out the items excluded as ready and runs the check;
  - it plants twelve faults in throwaway copies and shows the check catches each one at the check it breaks.
- `participant/skills/scrum-refinement-agenda/SKILL.md` records the rules so they can be reused.

The scenario's trap is "the one that blocks the sprint is eleventh and never reached". Here, KB-411 "Shared shopping list sync" scores highest:
- the next sprint goal needs it;
- it waits on another team's service (unresolved);
- its risk is High.

It is first in the order without the pin, and second with it, at 8 to 16 minutes.

## Where the important artifacts are

- Backlog: `participant/context/scrum/refinement/backlog.md`
- Agenda: `participant/context/scrum/refinement/agenda.md` (and `agenda.html`)
- Run record: `participant/evidence/scrum-refinement-agenda/scrum-attempt-004/logs/agenda-run.txt`
- Tools: `participant/tools/refinement-agenda.py`, `participant/tools/refinement-check.py`, `participant/tools/agenda-run.sh`
- Rules: `participant/skills/scrum-refinement-agenda/SKILL.md`

The quest file shows `attempt-001` in its example paths. This attempt's files are in `scrum-attempt-004`, the folder the quest app created when I started it (`participant/progress.yaml` points there).

## How to reproduce the behavior

From the repository root:

```
python3 participant/tools/refinement-agenda.py
python3 participant/tools/refinement-check.py
participant/tools/agenda-run.sh scrum-attempt-004
```

- The first command rewrites `agenda.md` and `agenda.html` with identical bytes.
- The second prints one PASS or FAIL line per check (the input check prints only when it fails).
- The third writes the run record.

## Acceptance criteria

1. **Every agenda item lists at least one reason.** Each row of section 2 has a "Why it is here" cell with two or three reasons. The pinned KB-405 starts with the pin and then lists two signals of its own, so the pin is not its only reason.
2. **Each reason names its recorded signal.** A reason reads `signal: field = value (+score points)`; the pin reason has no score points, because a pin sets the place but does not add to the score. For example, "unresolved dependency: Depends on = Household sync service from the Platform team (unresolved) (+4)", or "estimate missing or above the limit: Points = 13, limit 8 (+2)". Titles never decide anything.
3. **The order and weighting are stated.**
   - Section 1 is the weighting table: each signal, the field and value that trigger it, its points and its discussion minutes.
   - It is followed by why an item with no acceptance criteria outranks a risky-but-clear one (the quest's hint), that one open question weighs the same as high risk, and that at most two questions count toward the score. In this backlog, KB-410 (risky but clear: High risk, 4 criteria) scores 2 and is 11th, while KB-403 (vague but low risk: no criteria, 2 open questions) scores 7 and is 6th.
   - The header states the order rule: the pinned item first, then highest score; ties go to higher priority, then the lower ID.
4. **Ready items are excluded.** Section 4 lists the seven items that meet the readiness standard (KB-401, 404, 406, 409, 412, 413, 417), with the five values that make each ready. None of them is on the agenda or in "Left out".
5. **Fits a stated time box and says what was left out.**
   - The time box is 60 minutes.
   - The agenda holds 6 items, 59 minutes, each with its time slot.
   - The next item, KB-408 (14 minutes), doesn't fit, so the session stops there with 1 minute unused. The rule is that nothing lower ever jumps ahead to fill a gap (the agenda follows the stated order, so what gets discussed is what matters most); here no lower item would fit the 1 minute anyway.
   - Section 3 lists the 5 items left out, with their place in the order, scores and reasons.
6. **Generating twice gives the same order.** The run record generates the agenda twice. It shows the same order both times and the same sha256 for the Markdown and the HTML, and `cmp` finds no difference. The check also regenerates the agenda twice and compares the bytes with the saved files.
7. **Each item shows the signal values behind its position.** Every reason carries its recorded value and the points it adds, and the score is the sum. For example, KB-403 is sixth with score 7: "no acceptance criteria: Criteria = 0 (+3); open questions: Open questions = 2 (+4)". It sits above KB-408 and KB-407 (also 7) because ties go to higher priority (Medium before Low), then the lower ID number (KB-403 before KB-408). KB-407 shows the cap: "Open questions = 3 (+4)", not +6.

Stretch goals:
- **Pin.** The backlog pins KB-405 (the product owner wants to agree what to build if the supplier contract slips). Section 6 shows the effect:
  - without the pin KB-405 would be 8th and out of the time box;
  - with it, every item from KB-411 to KB-407 moves down one place;
  - nothing drops out of the time box: without the pin the agenda would hold 5 items in 51 minutes, and the pin adds KB-405 (8 minutes).
- **Minutes.** Each item gets 2 minutes plus minutes per signal (section 1).

## My readiness standard, and one item I moved after a second look

**Readiness standard.** An item is ready, and stays off the agenda, when all five of these hold:
- it has acceptance criteria;
- it has an estimate of 8 points or less;
- no unresolved dependency;
- no open questions;
- risk is not High.

This is the readiness standard I set for this team, stated in the agenda header. Each part is a recorded field, so whether an item is ready is never a judgment call (AC 4). The goal signal does not make a ready item need refinement: KB-401 is needed for the sprint goal but is ready, so it is left off.

**One item I moved after a second look:** KB-407 "Ingredient substitution hints". In my first ordering it was fifth and took 13 of the 60 minutes. It is Low priority and outside the sprint goal; it ranked that high only because its three open questions scored 2 points each with no limit. On a second look I capped open questions at two for the score (each question still adds 2 minutes of discussion time, because the questions still need answering). KB-407 now scores 7 and is 8th, left out for time. KB-414 "Offline mode" (High risk, 13 points against a limit of 8, 2 open questions) and KB-403 "Recipe photo upload" (no criteria, 2 open questions) come into the session in its place. The agenda went from 5 items in 47 minutes to 6 items in 59 (AC 5); the first ordering can be recomputed from the same backlog with the cap removed. The cap is stated in the weighting table and its note (AC 3), and KB-407's row now shows "Open questions = 3 (+4)", so the value behind its new place is visible (AC 7).

## What was tested or validated

`logs/agenda-run.txt` records:

- The agenda as found on disk checked before anything is regenerated, so a stale or hand-edited agenda can't be hidden by the run itself.
- The agenda generated twice from the same backlog: the same order, identical sha256 for the Markdown and the HTML, and `cmp` finds no difference (AC 6).
- The items excluded as ready, copied from the agenda (AC 4).
- The real agenda passes all 9 checks: header and summary; weighting (AC 3); agenda rows (AC 1, 2, 5, 7); left out (AC 5); ready excluded (AC 4); records that need fixing; pin effect; the HTML matches the Markdown (supports AC 6); regeneration (AC 6).
- Twelve planted faults, each in a throwaway copy, each failing at its intended check (log section 5), including a fault made only in `agenda.html` and a backlog the generator would refuse.
- A value that can't be read (Priority "Urgent", Criteria "a few") is listed under "Records that need fixing", never guessed, and the item is neither ranked nor called ready.
- The generator refuses a duplicate ID, a pinned item that isn't in the backlog, and a pin on a ready item (exit 2, nothing written).
- The real backlog and agenda are unchanged by the planted-fault runs and still pass.
- The log contains no home, temp or user path.

## How this was reviewed

- Six rounds of review by separate AI reviewer agents (fresh sessions that were not shown my conclusions) before any outside review. Each round had separate reviewers: one tried to break the generator, one tried to make the checker pass a wrong agenda (or fail a right one), and one graded the evidence the way a quest reviewer would. Rounds 1 to 5 fixed every confirmed finding. Round 6 looked only for anything that would fail the quest and found none; one reviewer recomputed the whole agenda with its own script.
- Then three rounds of Copilot review on a practice pull request. Rounds 1 and 2 found six edge cases, all reproduced and fixed (a Linux-only difference in the run script, restoring both files if a write fails, and four ways a hand-edited `agenda.html` could slip past the check without regenerating). Round 3 found nothing new.
- After the review above, the open-questions cap went in (the item I moved). That change had its own review: a separate AI reviewer agent recomputed the whole agenda with its own script and checked every figure in this PROOF against it (all matched), followed by Copilot review of the change. Copilot's round 4 summary pointed at one more edge case, which I reproduced and fixed: a paragraph opened at the very end of `agenda.html` and never closed used to pass the check without regenerating; it now fails. Updating the planted faults for the new agenda also showed that a fault whose target text was missing used to be skipped silently; the run record now fails if any planted fault can't be made. Copilot round 5, on the final code, had no open issues. Its summary hinted at broken table markup; I tried 12 broken versions of the weighting table and the check failed every one, so I stopped there. A final quest-reviewer-style pass found nothing that would fail.

## Reflection: what would make the team stop trusting the ordering?

I think the team would stop trusting the ordering if the backlog data was stale. The order is only as good as the recorded values behind it. If a dependency was resolved last week but the backlog still says "(unresolved)", or two open questions were answered but the count still says 3, an item takes minutes it no longer needs while something that matters waits. After a session or two like that, people would stop reading the reasons and go back to arguing the order by feel. The tools can't tell that a value is out of date; only the team can. So every reason shows the value it rests on, and the agenda shows the backlog's date, so anyone in the meeting can say "that dependency was resolved last week" (AC 2, AC 7). The backlog's hash in the agenda guards a different thing: it shows the agenda was regenerated from the backlog as it is now, not hand-edited or left behind after an update. The fix for stale data is to update the backlog before the session and regenerate.

## Remaining limitations

- The weights are a team decision, not a measured truth. A different team could reasonably put high risk above missing criteria. The weights are stated so they can be argued with.
- Minutes per signal are an estimate for planning, not a measurement.
- Business priority only breaks ties. The cap on open questions stops the worst case (a Low-priority item riding a long list of questions into the session), but a Low-priority item can still outrank a Medium one on signals alone.
- The backlog is a table I wrote. A real tracker needs a reader that writes this table, including the count of acceptance criteria and open questions, which trackers rarely store as numbers.
- The checker is independent in its code and wording, but it carries the same rules by design (the weights, the readiness standard, the order). If a rule itself were wrong, both would agree; recomputing scores by hand (see AC 7's KB-403 example) is what checks the rules.
- Only one item can be pinned, and a pin on a ready item is refused, because ready work stays off the agenda (AC 4).
- An estimate of 0 points counts as an estimate, so a 0-point item with criteria can be ready. A team that uses 0 for "not sized yet" would need to leave the cell empty instead.
- If the first item in the order needs more minutes than the whole time box, the agenda is empty and says so ("the first item in the order does not fit the time box on its own"). The team would then split that item or lengthen the session; the tool does not skip ahead.

## Sensitive values

No secret, token, customer name or private ticket content is here. Kettlebook, every work item and every date are invented. Nothing was posted to a tracker, chat channel or email.
