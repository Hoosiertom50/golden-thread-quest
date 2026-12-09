---
name: scrum-refinement-agenda
description: Build a refinement agenda that puts the backlog items most in need of discussion first (ambiguous, risky, dependent or oversized), gives every item its reasons with the recorded values behind them, leaves ready items off, and fits a stated time box. Use when asked to plan a backlog refinement (grooming) session or decide which stories need discussion first.
---

# Refinement agenda from recorded signals

Input: `participant/context/scrum/refinement/backlog.md`. It holds one table of backlog items with no blank lines inside it. IDs look like `KB-<number>`. The columns are ID, Title, Priority, Sprint goal, Points, Criteria, Open questions, Depends on and Risk. The file also states these settings:

- `- Product:`
- `- Backlog date:`
- `- Next sprint:`
- `- Next sprint goal:`
- `- Time box: N minutes`
- `- Estimate limit: N points`
- optional `- Pinned: KB-n (reason)`
- optional `- Data note:`

The backlog date must be a real MM-DD-YYYY date, the time box 10 to 240 minutes and the limit 1 to 99 points. Each setting is written exactly `- Key: value`, once. The generator refuses (writes nothing) a duplicate ID, a pin on an item not in the backlog, an indented table header or separator, a row indented by a tab or 4 spaces, and an even run of backslashes just before a pipe.

Use synthetic data only; nothing is posted anywhere. Another tracker's data needs its own reader that writes this table.

Run:

```
python3 participant/tools/refinement-agenda.py           # writes agenda.md, then agenda.html from it
python3 participant/tools/refinement-check.py            # independent check: backlog input, header, ACs 1-7, records to fix, the pin stretch
participant/tools/agenda-run.sh <attempt-id>              # two runs + ready items + check + planted faults -> logs/agenda-run.txt
```

Rules:

1. **Readiness standard.** An item is ready, and left off the agenda, when all five hold:
   - it has acceptance criteria (Criteria above 0);
   - it has an estimate at or under the limit;
   - it has no unresolved dependency;
   - it has no open questions;
   - its risk is not High.

   An estimate of 0 points counts as an estimate; an empty Points cell means not estimated. Ready items are listed with the values that make them ready.
2. **Signals and weights.** Each signal adds points to an item's score:

   | Signal | Points | Discussion minutes |
   |---|---|---|
   | Needed for the next sprint goal | 5 | 0 |
   | Unresolved dependency | 4 | 3 |
   | No acceptance criteria | 3 | 5 |
   | Each open question (at most 2 count toward the score) | 2 | 2 |
   | High risk | 2 | 3 |
   | Estimate missing or over the limit | 2 | 5 |

   Every item also gets 2 minutes to introduce it.

   The goal signal counts only on an item that isn't ready, so a ready goal item stays off the agenda. An item with no acceptance criteria outranks a risky-but-clear one (3 against 2): the team can't plan what it can't describe, while a known risk can be planned around. One open question weighs the same as high risk. Only two questions count toward the score, so a long list of questions on a low-priority item can't push it past work the sprint needs; every question still adds its 2 minutes.
3. **Every reason names its signal, the field and its value**, for example `Open questions = 3 (+4)`. Titles never decide anything.
4. **Order.** The pinned item comes first (a pin on a ready item, or on one with a value that can't be read, is refused), then the highest score. Ties go to higher priority, then the lower ID number (KB-99 before KB-100). The order rule and the weights are printed in the agenda.
5. **Time box.** Each item gets 2 minutes plus the minutes for each of its signals. Items are added in order until the next one doesn't fit. Nothing lower in the order jumps ahead to fill the gap, and everything left out is listed with its place in the order.
6. **Unreadable values are never guessed.** Values are case-sensitive: Priority High, Medium or Low; Sprint goal yes or no; Risk Low, Medium or High; counts are whole numbers 0 to 99; the Title can't be empty. An unknown priority, a count that isn't a number, or a dependency that is neither `none` nor a description ending once in `(resolved)` or `(unresolved)` puts the item under "Records that need fixing". Such an item is neither ranked nor called ready.
7. **Pin effect** (stretch). The agenda shows the order without the pin, each item that moved, and what dropped out of or came into the time box.
8. **Same input, same bytes.** The agenda's date comes from the backlog, never the clock. Edit the backlog and rerun; never hand-edit the agenda (the check catches it).
9. **The check writes out the whole agenda on its own.** It has its own reader, its own copy of the rules and its own wording, and it compares every line, section by section. Each planted fault in the record must fail at its intended check.
