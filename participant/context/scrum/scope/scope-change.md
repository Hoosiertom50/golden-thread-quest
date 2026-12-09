# Sprint 16 scope change between the snapshots of 01-18-2027 and 01-22-2027

**Summary:** The committed total went from 30 to 30 points (net 0), but the gross change was 30 points: 3 items added (+12); 4 removed (-12); 2 re-estimated (+3, -3). 2 more items changed their criteria or scope without a re-estimate; 1 description needs the product owner's decision; 4 items have noise differences (not counted).

- Snapshots: start 01-18-2027, later 01-22-2027. Sprint 16 runs 01-18-2027 to 01-29-2027.
- Sprint goal: Households can plan meals and shop together.
- Product owner: Priya N. Team capacity: 32 points.
- Matching: items are matched by ID only, never by title. A renamed item is the same item.
- Counted: an item only in the later snapshot is added; an item only in the start snapshot is removed; a change to the estimate (Points), to the acceptance criteria (one added, removed or reworded), or a reworded description the product owner recorded as a scope change is a material change.
- Reworded descriptions: a tool can't tell a clarification from a scope change, so the product owner's recorded decision decides. Recorded as a clarification, it is noise. With no decision from the product owner, it needs a decision: shown, not counted, and listed for fixing.
- Noise (not counted): a change to the title, the assignee, or formatting only (case, spacing, sentence punctuation, emphasis) in the description or criteria.
- Progress (not counted): a status change. It is work moving, not the commitment changing.
- Who and when: each item records only its latest change, who made it and on what date. The report shows that one person and date against every change to the item, so an earlier change by someone else, or on an earlier day, isn't in the records. Items that differ in more than one field, and added items no longer To Do, are listed for fixing; an earlier edit the later snapshot no longer shows can't be detected.
- Source: snapshots.md, sha256 bf806248f7036339 (first 16 hex characters).
- Data note: Synthetic data. Kettlebook and every work item, name and date here are invented.

## 1. Net effect on the committed total

| | Items | Points |
|---|---|---|
| Committed at the start (01-18-2027) | 14 | 30 |
| Added | 3 | +12 |
| Removed | 4 | -12 |
| Re-estimated: 2 items, still in the sprint | no change | 0 (+3, -3) |
| Committed later (01-22-2027) | 13 | 30 |

Net change: 0 points. Gross change: 30 points (added 12 + removed 12 + re-estimates 6). A total that stays the same can hide a swap: compare the items, not just the totals.

## 2. Added

| Item | Points | Latest change by | Latest change on | Why it counts |
|---|---|---|---|---|
| KB-419 Meal plan templates | 5 | Priya N. | 01-19-2027 | not in the start snapshot: new commitment |
| KB-420 Share a recipe to social media | 5 | Dev P. | 01-19-2027 | not in the start snapshot: new commitment |
| KB-421 Invite email shows the household name | 2 | Priya N. | 01-20-2027 | not in the start snapshot: new commitment |

## 3. Removed

| Item (title at the start) | Points | Status at the start | Removed by | Removed on | Why it counts |
|---|---|---|---|---|---|
| KB-405 Nutrition labels from the supplier feed | 3 | To Do | Priya N. | 01-19-2027 | not in the later snapshot: commitment dropped |
| KB-408 Pantry tracking | 3 | To Do | Priya N. | 01-19-2027 | not in the later snapshot: commitment dropped |
| KB-413 Print shopping list | 3 | To Do | Ema S. | 01-20-2027 | not in the later snapshot: commitment dropped |
| KB-417 Notification preferences | 3 | To Do | Priya N. | 01-21-2027 | not in the later snapshot: commitment dropped |

## 4. Materially changed

| Item | Fields that differ | Points effect | Latest change by | Latest change on | Why it counts |
|---|---|---|---|---|---|
| KB-409 Recipe tags | Description reworded, a scope change (product owner's decision, 01-21-2027): "Cook can add tags to a recipe." → "Cook can add tags to a recipe and filter the recipe list by tag." | 0 | Dev P. | 01-21-2027 | the product owner recorded the reworded description as a scope change; the estimate didn't change, so check whether it needs a re-estimate |
| KB-411 Shared shopping list sync | Points: 2 → 5 | +3 | Dev P. | 01-20-2027 | the estimate changed |
| KB-414 Offline mode | Points: 4 → 1; Description reworded, a scope change (product owner's decision, 01-21-2027): "Use the app without a connection." → "Open saved recipes without a connection; editing offline moves to a later sprint." | -3 | Priya N. | 01-21-2027 | the estimate changed and the product owner recorded the reworded description as a scope change |
| KB-415 Household roles: who can edit the plan | Criterion added: "Viewer cannot delete a recipe" | 0 | Priya N. | 01-19-2027 | the acceptance criteria changed; the estimate didn't change, so check whether it needs a re-estimate |

## 5. Needs a decision: description reworded, no usable decision from the product owner

| Item | Description at the start | Description later | Latest change by | Latest change on |
|---|---|---|---|---|
| KB-401 Household members list | List the people in a household. | List the people in a household, with the date each one joined. | Chen L. | 01-20-2027 |

Not counted in the net total. For each, the product owner records a decision: a clarification (then it is noise), or a scope change (then it is counted as a material change; re-estimate it if the work changed size).

## 6. Noise: differences left out of the count

| Item | What differs | Why it is not counted |
|---|---|---|
| KB-402 Invite household members by link | Title: "Share a plan by invite link" → "Invite household members by link" | a renamed item is the same item |
| KB-403 Recipe photo upload | Assignee: Ana R. → Chen L. | who does the work doesn't change what is committed |
| KB-404 Dark mode | Description reworded, a clarification (product owner's decision, 01-21-2027): "Dark theme for all screens." → "A dark colour theme on every screen." | the product owner recorded it as a clarification, which doesn't change what is committed |
| KB-406 Weekly plan PDF export | Description formatting only: "Export the week's plan as a PDF." → "Export the week's plan as a \*\*PDF\*\*." | the same words, only formatting changed |

## 7. Progress only: status changes, not counted

| Item | Status at the start | Status later |
|---|---|---|
| KB-401 Household members list | In Progress | Done |

## 8. Unchanged

- KB-412 Unit conversion

## 9. Effect on remaining capacity

Team capacity is 32 points; 30 were committed at the start, 2 points spare. Each change is placed on the date of its item's latest change (the records keep no time and no earlier dates), so changes are grouped by that day and only the total at the end of each day is known.

| Date | Counted changes that day | Points | Committed at the end of the day | Capacity left |
|---|---|---|---|---|
| 01-19-2027 | KB-405 removed (-3); KB-408 removed (-3); KB-415 criteria changed (0); KB-419 added (+5); KB-420 added (+5) | +4 | 34 | over by 2 |
| 01-20-2027 | KB-411 re-estimated (+3); KB-413 removed (-3); KB-421 added (+2) | +2 | 36 | over by 4 |
| 01-21-2027 | KB-409 scope changed (0); KB-414 re-estimated and scope changed (-3); KB-417 removed (-3) | -6 | 30 | 2 |

Highest end-of-day total, counting the start: 36 points, 4 points over capacity.

Highest it could have been within a day, if that day's increases came before its decreases: 40 points, 8 points over capacity.

## 10. Changes not made by the product owner

Product owner: Priya N. Changes that are only noise or progress are not listed, because they don't change the commitment. Each item is judged by who changed it last; an earlier change by someone else isn't in the records.

| Item | Change | Latest change by |
|---|---|---|
| KB-401 | description reworded (needs a decision) | Chen L. |
| KB-409 | scope changed | Dev P. |
| KB-411 | re-estimated | Dev P. |
| KB-413 | removed | Ema S. |
| KB-420 | added | Dev P. |

## 11. Records that need fixing

- KB-401: its description was reworded and there is no usable decision from the product owner on whether that is a clarification or a scope change. Record the decision under "Description decisions".
- KB-401: it changed in more than one way, but the record keeps only its latest change (Chen L., 01-20-2027), so it can't show which of its changes that was. Record who made each change and when.
- KB-414: it changed in more than one way, but the record keeps only its latest change (Priya N., 01-21-2027), so it can't show which of its changes that was. Record who made each change and when.
