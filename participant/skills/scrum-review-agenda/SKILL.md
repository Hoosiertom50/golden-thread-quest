---
name: scrum-review-agenda
description: Build a sprint review agenda from finished work that has evidence, list finished work without evidence as a gap, and leave out unfinished or partly finished work with what is missing. Use when asked to plan a sprint review or demo agenda.
---

# Sprint review agenda from evidenced outcomes

Input: `participant/context/scrum/review/completed.md` (one table of work items, no blank lines inside it; IDs like `KB-<number>`; `- Sprint:`, `- Sprint goal:` and optional `- Data note:` lines) and the `evidence/` folder beside it. Synthetic data only; nothing is posted anywhere. Another tracker's data needs its own reader that writes this table.

Run:

```
python3 participant/tools/review-agenda.py            # writes agenda.md, then agenda.html from it
python3 participant/tools/agenda-check.py             # checks ACs 1-7 and regeneration
participant/tools/agenda-check-record.sh <attempt-id> # check + planted faults -> logs/agenda-check.txt
```

Rules:

1. **On the agenda** only if the status is Done, every acceptance criterion is met (`n/n`, Not met = none), and the evidence link opens a regular file directly inside `evidence/` that names the item's ID.
2. **Gap section**: Done with every criterion met, but no evidence link, a broken link (including a link whose spelling doesn't match the file name exactly), or a file that doesn't name the item. A finding to fix, never hidden.
3. **Left out**: not Done (unfinished), or Done with a criterion unmet (partly finished), each with what's missing. A record the tool can't trust goes under "Record needs fixing", never assumed finished and never guessed into place: an unknown status, an unreadable criteria count, a Not met column that contradicts the count (any status: names nothing when some are unmet, or isn't `none` when all are met), a Goal that isn't yes or no (for an item that is Done with every criterion met, only once its evidence passes; without usable evidence it is a gap), and, for an item that would otherwise be on the agenda, a bad Priority or Minutes value. A partly finished item's reason names the decision it needs: reopen it, or change the criterion with the product owner.
4. **Order**: sprint-goal items first, then business priority (1 first), then ID.
5. **Time box** (default 30 min: 2 opening + demos + 5 feedback): add items in order; the first that doesn't fit, and everything after it, is left out for time, with its evidence link and the reason (minutes left, or behind an item that didn't fit).
6. **Summary line** first, naming every outcome on the agenda. No clock time in the output: the same input gives the same bytes.
7. Edit `completed.md` and rerun; never hand-edit `agenda.md` or `agenda.html` (the check catches it). The HTML shows titles as plain text: only links into `evidence/` become links.
8. The check recomputes on its own which items the rule puts on the agenda and over the time box, in order, the gap list and the goal-status counts, and requires the summary's count, time box and titles to match exactly. The wording of each reason is covered by regeneration. It also compares each agenda row's minutes and evidence link with `completed.md`, and regenerates with the time box the agenda states.
