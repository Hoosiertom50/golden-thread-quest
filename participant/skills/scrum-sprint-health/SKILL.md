---
name: scrum-sprint-health
description: Build a sprint health report (progress, aging work, blocked work, work in progress per person, dependency risk) from recorded fields only, with every number listing the items it counts and missing fields reported as gaps. Use when asked for a sprint health check or a mid-sprint status report.
---

# Sprint health report from recorded fields

Input: `participant/context/scrum/sprint-snapshot.md` (one table of work items, no blank lines inside it; IDs like `KB-<number>`; `- Sprint:` with its dates, `- Sprint goal:`, `- Snapshot date:`, `- Aging threshold:`, `- WIP limit:` and optional `- Working days:` (Monday to Friday, optionally `, except MM-DD-YYYY` holidays), `- Previous snapshot:` and `- Data note:` lines). Synthetic data only; nothing is posted anywhere. Another tracker's data needs its own reader that writes this table.

Run:

```
python3 participant/tools/sprint-health.py          # writes sprint-health.md, then sprint-health.html from it
python3 participant/tools/health-check.py           # checks the header and summary, ACs 1-7 and the what-changed stretch
participant/tools/health-run.sh <attempt-id>        # two runs + gaps + check + planted faults -> logs/health-run.txt
```

Rules:

1. **Every number lists its items** and names the field it comes from. A finding with no field behind it is an opinion, and is left out.
2. **Progress** counts recorded statuses (To Do, In Progress, In Review, Done), by items and by story points. An item with no usable points is left out of the points only.
3. **Aging**: an item In Progress or In Review whose Updated date is more than the stated threshold (working days, Monday to Friday, less any stated holidays, which may fall before the sprint too) before the snapshot date. The threshold is shown. To Do and Done items are not aging.
4. **Blocked** only from the Blocked by field (`none`, one or more item IDs separated by commas, or a recorded reason; `n/a`, `no blocker`, anything starting `None`, `Not blocked`, `No blocker`, `Unblocked`, `No longer blocked`, `Resolved` or `Cleared` (like `None yet` or `Resolved by Ema`), and a cell that is only `Nothing` (optionally with `yet`, `now`, `on` or numbers) are gaps, not reasons, because they suggest the block may be over; a reason that merely contains such a word later on, like `Waiting on cleared funds` or `Nothing works until the supplier replies`, is a reason; IDs joined by words like `and` are a gap; a written reason that mentions an ID, like `Waiting on KB-312 API change`, is a reason, not a link). Words in a title never count; a title that mentions blocking is named as "not counted from titles".
5. **Work in progress** per person = In Progress + In Review, against the stated limit, or "none set". `unassigned` (any capitalization, with or without a final full stop) is a recorded value meaning nobody owns it; an empty Assignee, a placeholder such as `TBD` or `none`, or the same person spelled two ways, is a gap (never merged by guessing); if the other spelling's items would put that person over the limit, their row says "not judged" instead of "no".
6. **Dependency risk** (a Done item waits on nothing, so its out-of-date links are gaps and never form a loop): X waits on Y (Depends on, or Blocked by an item) and Y is not Done and something recorded says it may not arrive: not started, nobody owns it, owner not recorded, blocked, blocked field missing, aging, last update not recorded, status unknown, or Y itself waits on an item at risk. The line names both items, and each reason names its item. For each item nothing else waits on, the longest chain of risky links from it is listed when it has three or more items (ties go to lower IDs), so the list stays short however the links branch.
7. **Gaps**: a missing or unusable field (empty cell including an empty Title, a placeholder like `n/a` or `TBD`, digits other than 0-9, unknown status, bad date, Updated after the snapshot or before Created, an item ID written wrongly or not in the snapshot, a loop, a blocker on a Done item, a blocker that is itself Done (other, open blockers in the same cell still count), a Done item that depends on unfinished work, a Created date after the snapshot) is listed with what the report does instead (for a field the item's status makes irrelevant, such as Updated on a Done item, that is "none"). It is never estimated, and the item is "not judged" for anything that needs that field.
8. **Same input, same bytes**: the report's date comes from the snapshot, never the clock. Edit the snapshot and rerun; never hand-edit the report (the check catches it).
9. **What changed** (if a previous snapshot is named): matched by ID; field changes, added and removed items, how each finding moved, and a note if the threshold or limit changed.
10. **The check writes out the whole report on its own** (its own reader, its own copy of the rules, its own wording) and compares every line, section by section; any missing, extra or changed line fails that section. Each planted fault in the record must fail at its intended check.
