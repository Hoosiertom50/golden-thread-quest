# Proof · scrum-review-agenda

Attempt: `scrum-attempt-002`

## What was built

A sprint review agenda built only from finished work that has evidence, for an invented product, Kettlebook (a recipe-planning web app), sprint 14:

- `participant/context/scrum/review/completed.md`: 12 synthetic work items (KB-201 to KB-212) with status, sprint-goal flag, business priority, acceptance criteria met, what's not met, an evidence link, a minutes allowance and a one-line "what to show". The 9 synthetic evidence files are in `participant/context/scrum/review/evidence/`. The mix: 7 items Done with every criterion met and an evidence file that exists and names the item; 2 Done items without usable evidence (KB-203 has none; KB-207's link points to a file that doesn't exist); 1 partly finished item (KB-209 is marked Done, but only 2 of its 3 criteria are met); and 2 unfinished items (KB-208 is In Progress, and has a draft evidence file; KB-210 is To Do). No item is In Review this sprint; the tool counts In Review as not finished.
- `participant/tools/review-agenda.py` reads that list and writes `agenda.md`, then `agenda.html` generated from `agenda.md`. It applies the rules below and puts no clock time in the output, so the same input always gives the same bytes.
- `participant/tools/agenda-check.py` is a separate checker. It re-reads `completed.md` and the evidence files itself, then checks the agenda against ACs 1 to 7 and checks that regenerating gives identical files.
- `participant/tools/agenda-check-record.sh` builds the agenda, runs the check, then plants six faults in throwaway copies and confirms the check fails on each. It also confirms the generator refuses a duplicate ID or a split table (writing nothing), and does not treat an unknown status as finished.
- Stretch goal: a "What to show" line (a short demo script) for each agenda item. I did not do the "demonstrator from the assignee" stretch.
- The agenda also states the sprint goal's status: 3 of the 6 items that serve the goal are demonstrated, and it names the other 3 and why (KB-203 has no evidence, KB-208 is not finished, KB-209 is partly finished), so stakeholders see which goal-related items were not shown and why. The check confirms those counts.
- `participant/skills/scrum-review-agenda/SKILL.md` records the rules so they can be reused.

## Where the important artifacts are

- Work items: `participant/context/scrum/review/completed.md`, evidence in `participant/context/scrum/review/evidence/`
- Agenda: `participant/context/scrum/review/agenda.md` (and `agenda.html`)
- Check record: `participant/evidence/scrum-review-agenda/scrum-attempt-002/logs/agenda-check.txt`
- Tools: `participant/tools/review-agenda.py`, `participant/tools/agenda-check.py`, `participant/tools/agenda-check-record.sh`
- Rules: `participant/skills/scrum-review-agenda/SKILL.md`

The quest file shows `attempt-001` in its example paths. This attempt's files are in `scrum-attempt-002`, the folder the quest app created when I started it (`participant/progress.yaml` points there).

## How to reproduce the behavior

From the repository root:

```
python3 participant/tools/review-agenda.py
python3 participant/tools/agenda-check.py
participant/tools/agenda-check-record.sh scrum-attempt-002
```

The first command rewrites `agenda.md` and `agenda.html` with identical bytes. The second prints one PASS or FAIL line per acceptance criterion. The third writes the check record.

## Acceptance criteria

1. **Every agenda item is a completed work item.** An item is on the agenda only if its status is Done, its criteria count is n of n, and "Not met" is none. The five agenda items (KB-201, KB-202, KB-211, KB-204, KB-205) all meet that. The check's AC1 line confirms it against `completed.md`, and that each row's outcome is that item's own title. It also confirms no finished item is listed as not finished. A planted unfinished row (KB-208) makes it fail.
2. **Every agenda item links evidence that exists.** Each agenda row links a regular file directly inside `evidence/` (no outside paths, symbolic links or web links), and that file must name the item's ID. The check's AC2 line opens every link and confirms it is the same file `completed.md` links. Deleting KB-201's evidence file makes it fail.
3. **Done items without evidence are in a separate gap section.** "Done, but no evidence (gap)" lists KB-203 (no evidence linked) and KB-207 (the link points to a file that does not exist). The check works out its own list of done items without evidence and compares; removing KB-203 from the gap section makes it fail. The quest's hint is that this is a finding, not a failure to hide, and the section says so.
4. **No unfinished or partly finished item is on the agenda.** KB-208 (In Progress) and KB-210 (To Do) are left out as not finished. KB-209 is left out as partly finished (see below). The check's AC4 line confirms none of them appears in the agenda section.
5. **It fits a stated time box and says what was left out.** The time box is 30 minutes: 2 opening, 22 of demonstrations, and 5 for feedback, so 29 are planned. "Left out" lists the 3 unfinished or partly finished items with what's missing, and the 2 finished, evidenced items that didn't fit in the time box (KB-212 and KB-206), each with its evidence link so someone can still look at it, and the reason: KB-212 needed 2 minutes when only 1 was left, and KB-206 comes after it in the order and needs 4 minutes. A third heading under "Left out", "Record needs fixing before it can be placed", would hold any record that is incomplete or contradicts itself; it is empty for this sprint. The check confirms the minutes fit, that each row's minutes match `completed.md`, and that all 12 work items appear exactly once (on the agenda, in the gap section, or under Left out; its PASS line says "12 of 12"). Shrinking the stated box to 20 minutes makes it fail.
6. **Items follow a stated ordering rule.** The rule is: sprint-goal items first, then business priority (1 first), then ID. Items are added in that order until the next one doesn't fit. That item and everything after it are left out for time, so a lower-ranked item never jumps ahead of a higher-ranked one. The check works out on its own which items the rule should put on the agenda, and in what order, and requires the agenda to match exactly. Swapping two rows makes it fail.
7. **The agenda opens with a one-line summary.** The first line after the title is "**Summary:** 5 finished, evidenced outcomes to demonstrate in a 30-minute review: …", naming each one. The check requires its count and titles to match the agenda exactly, in order.

## How I treated the partly finished item

KB-209 "Printable shopping list" is marked Done in the tracker, but only 2 of its 3 acceptance criteria are met: the list does not print on one page. It even has an evidence file, and that file shows the failing criterion. It is not on the agenda (AC 1 and AC 4), because demonstrating it would show stakeholders a feature as finished when it isn't, which is the exact problem in the quest scenario. It is also not in the gap section, because its problem isn't missing evidence (AC 3): the evidence exists and shows it isn't finished. It is listed under "Left out", "Not finished or partly finished", with what's missing ("the list prints on one page") and the decision it needs: reopen the item, or agree with the product owner to change the criterion (AC 5). The tool treats any Done item with fewer than all criteria met the same way. A record the tool can't trust (an unknown status, an unreadable criteria count, or a record that contradicts itself) is never assumed finished either: it goes under "Record needs fixing".

## What was tested or validated

`logs/agenda-check.txt` records:

- The real agenda passes all 8 checks (ACs 1 to 7, plus regeneration).
- Six planted faults, each in a throwaway copy, are each caught (the check exits 1):
  - an agenda item's evidence file deleted;
  - an unfinished item added to the agenda;
  - a gap item removed;
  - two rows swapped;
  - the time box shrunk;
  - `agenda.html` hand-edited.
- The generator refuses a duplicate ID, and a work-item row after a blank line that would otherwise be silently skipped (exit 2, nothing written).
- The generator treats an unknown status ("Shipped") as not finished.
- The real review folder is unchanged by the planted-fault runs (every file's hash is the same before and after), and it still passes.
- The log contains no home, temp or user path.

Before hand-in I had the work reviewed in 6 rounds by independent AI reviewers, then by Copilot on a practice pull request (Hoosiertom50/golden-thread-quest#40, never merged). Rounds 1 to 5 fixed every confirmed finding. None of them made this sprint's agenda wrong; they were gaps in the tools that could have hidden a future mistake, for example:
- untrusted title text could turn into a live link in the HTML;
- a finished item with an odd field value was listed as "not finished";
- the checker could pass an agenda that skipped the top item;
- a row after a blank line was silently ignored;
- the sprint goal's status wasn't stated.

Round 6 found nothing that would fail. Copilot raised 3 points; each was reproduced, and none affects this sprint's data, so they were noted, not fixed:
- an Opening row edited by hand is caught only when the regeneration check is on, which it is by default;
- a work item with a blank title would be scheduled;
- a sprint with nothing finished and evidenced gives no agenda at all, rather than an empty one with the gap list.

## Remaining limitations

- The data is synthetic and typed by hand. With a real tracker, status, criteria and evidence links would come from a sync, like the earlier Jira and GitHub quests, and the evidence check would need to open real links (test reports, recordings) rather than local files.
- An evidence file only has to exist and name the item; nothing checks that it really proves every criterion. That is still a person's judgment.
- The check recomputes the agenda's items, order, gap list, over-the-time-box list, counts and summary on its own. The exact wording of each reason is checked only by regeneration (rebuilding the agenda and comparing bytes), not separately.
- The time box is filled in rule order and stops at the first item that doesn't fit. In this sprint that changes nothing (KB-212 needs 2 minutes, KB-206 needs 4, and only 1 is left), but a later 1-minute item would also be left out. I chose to keep the stated order honest rather than let a lower-ranked item jump ahead; the agenda says so for any such item.
- If nothing in a sprint is finished and evidenced, the tool refuses to build an agenda at all, so that sprint's gap list would not be written either. A work item with a blank title would be scheduled with an empty name. Neither happens with this sprint's data.
- The demonstrator-from-assignee stretch goal was not done; the list has no assignee field.
- The tools are written for this quest's list: IDs must look like KB-<number> and evidence must be files in `evidence/`. Another team's tracker would need its own reader.

## Reflection

Which outcome would be hardest to demonstrate, and what does that tell you about how it was built?

KB-205, "Recipe page loads in under 2 seconds", because speed only shows as numbers, not on screen. It was built as behind-the-scenes work, so it can only be proven if measuring is part of the build. The before/after timing report (3.8 s to 1.4 s median over 20 loads) is what makes it demonstrable at all; without it, "faster" would just be a claim.

## Sensitive values

All names, dates and work items are invented (Kettlebook does not exist). Nothing links to a real tracker or internal system, and nothing was posted anywhere. No secret, token, customer name or private ticket content is in these files. The check record shows paths relative to the repository only.
