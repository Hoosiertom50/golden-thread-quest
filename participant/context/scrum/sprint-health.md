# Sprint health: Kettlebook sprint 15 (01-04-2027 to 01-15-2027, 10 working days, after the holiday break)

**Summary:** Day 7 of 10 (01-12-2027): 3 of 22 items done (10 of 67 story points; 23 items in the snapshot, 1 with a missing or unrecognized status not counted, see Gaps); 4 items aging; 2 items blocked; 3 people over the work-in-progress limit of 2; 5 dependency risks; 6 items with gaps in the data.

- Sprint goal: A shopper can plan a week of meals and share the plan.
- Snapshot date: 01-12-2027 (day 7 of 10 working days). Working days are Monday to Friday.
- Aging threshold: 3 working days. An item In Progress or In Review is aging when its last update is more than 3 working days before the snapshot date.
- Work-in-progress limit: 2 per person; In Progress and In Review items count.
- Every number below comes from a recorded field and lists the items it counts. A missing or unusable field is listed under Gaps and is never estimated. Titles are never used to decide anything.
- Data note: Synthetic data. Kettlebook and every work item, name and date here are invented.
- Source: `sprint-snapshot.md` (first 16 hex characters of its sha256: f50c752dd27bcdf9) and the previous snapshot `sprint-snapshot-day-6.md` (90adcb0c045035b8), built by `participant/tools/sprint-health.py`.

## 1. Progress (from Status)

3 of 22 items with a recognized status are Done. Story points: 10 of 67 done. KB-317 has no usable estimate, so it is left out of the points. KB-323's status is missing or not recognized, so it is not counted at all.

| Status | Items | Story points | Items counted |
|---|---|---|---|
| To Do | 5 | 17 | KB-309, KB-314, KB-315, KB-320, KB-321 |
| In Progress | 11 | 30 | KB-304, KB-305, KB-306, KB-307, KB-310, KB-311, KB-312, KB-317, KB-318, KB-319, KB-322 |
| In Review | 3 | 10 | KB-303, KB-308, KB-313 |
| Done | 3 | 10 | KB-301, KB-302, KB-316 |
| Total | 22 | 67 | |

## 2. Aging work (from Status and Updated; threshold 3 working days)

- KB-304 Daily calorie totals on the plan (In Progress, Ana R.): last updated 01-04-2027, 6 working days before 01-12-2027.
- KB-305 Copy last week's plan (In Progress, Dev P.): last updated 01-04-2027, 6 working days before 01-12-2027.
- KB-306 Suggest recipes for empty days (In Progress, Ema S.): last updated 01-04-2027, 6 working days before 01-12-2027.
- KB-308 Plan reminders by email (In Review, Chen L.): last updated 01-05-2027, 5 working days before 01-12-2027.

Not judged, because Updated is missing or unusable (see Gaps): KB-318.

## 3. Blocked work (from Blocked by)

- KB-311 Shopping list from a week's plan (In Progress): Blocked by records KB-312 Ingredient unit conversions.
- KB-312 Ingredient unit conversions (In Progress): Blocked by records Supplier unit list not received.

Not judged, because Blocked by is missing or unusable (see Gaps): KB-320.

Not counted from titles: KB-310 has a title mentioning blocking, but Blocked by records none, so it is not blocked.

## 4. Work in progress per person (from Status and Assignee)

Limit: 2 per person. In Progress and In Review count; To Do and Done do not.

| Person | In progress | Items counted | Over the limit? |
|---|---|---|---|
| Ana R. | 2 | KB-304, KB-310 | no |
| Ben T. | 2 | KB-307, KB-322 | no |
| Chen L. | 3 | KB-303, KB-308, KB-317 | yes |
| Dev P. | 3 | KB-305, KB-311, KB-313 | yes |
| Ema S. | 3 | KB-306, KB-312, KB-318 | yes |

Not counted against anyone, because Assignee is missing or unusable (see Gaps): KB-319.

## 5. Dependency risks (from Depends on, Blocked by, Status, Assignee and Updated)

A link is a risk when the item waited on is not Done and its record shows a reason it may not arrive in time, or is missing a field needed to tell.

- KB-305 depends on KB-309: KB-305 Copy last week's plan (In Progress) waits on KB-309 Leftovers in the meal-plan data model, and KB-309 is not started (To Do); KB-309 has no owner (unassigned). So KB-305 cannot finish until KB-309 is Done.
- KB-306 depends on KB-309: KB-306 Suggest recipes for empty days (In Progress) waits on KB-309 Leftovers in the meal-plan data model, and KB-309 is not started (To Do); KB-309 has no owner (unassigned). So KB-306 cannot finish until KB-309 is Done.
- KB-311 is blocked by KB-312: KB-311 Shopping list from a week's plan (In Progress) waits on KB-312 Ingredient unit conversions, and KB-312 is blocked (Supplier unit list not received). So KB-311 cannot finish until KB-312 is Done.
- KB-321 depends on KB-320: KB-321 Guest view of a shared plan (To Do) waits on KB-320 Who can edit a shared plan, and KB-320 is not started (To Do); whether KB-320 is blocked is unknown (see Gaps). So KB-321 cannot finish until KB-320 is Done.
- KB-322 depends on KB-305: KB-322 Weekly plan summary email (In Progress) waits on KB-305 Copy last week's plan, and KB-305 has had no update in 6 working days; KB-305 itself waits on KB-309, which is at risk. So KB-322 cannot finish until KB-305 is Done.

### Chains of more than two items

For each item that nothing else waits on, the longest chain of the risky links above that starts there (if two are equally long, the one through lower IDs).

- KB-322 → KB-305 → KB-309: a delay at KB-309 holds up KB-305, which holds up KB-322.

## 6. Gaps (missing or unusable fields; nothing here is estimated)

| Item | Field | Problem | What the report does instead |
|---|---|---|---|
| KB-315 Dietary filters in the planner | Assignee | missing (an empty cell, not 'unassigned') | who owns it is unknown; it is not attributed to anyone |
| KB-317 Accessible labels on the plan page | Points | missing | left out of the story-point totals only; its item count still counts |
| KB-318 Undo the last change in the planner | Updated | missing | aging cannot be judged, so it is neither called aging nor called fine |
| KB-319 Loading placeholder for the planner | Assignee | missing (an empty cell, not 'unassigned') | who owns it is unknown; it is not attributed to anyone |
| KB-320 Who can edit a shared plan | Blocked by | missing | whether it is blocked is unknown; it is not called blocked or unblocked |
| KB-323 Tidy up recipe tags | Status | 'Parked' is not a status this report knows (To Do, In Progress, In Review, Done) | not counted in progress, aging, blocked work or work in progress, and no dependency risk is reported from it; items that wait on it are reported as at risk |

## 7. What changed since 01-11-2027

- KB-321 Guest view of a shared plan: added (not in the previous snapshot).
- KB-302 Drag a recipe onto a day: Status In Review → Done.
- KB-311 Shopping list from a week's plan: Blocked by none → KB-312.
- KB-313 Export a plan to a calendar: Status In Progress → In Review.
- KB-322 Weekly plan summary email: Depends on none → KB-305.

Only the Updated date changed: KB-317.

Findings compared:

- Done: 2 of 21 → 3 of 22; newly Done: KB-302.
- Aging: 4 → 4; new: none; no longer: none.
- Blocked: 1 → 2; new: KB-311; no longer: none.
- Dependency risks: 2 → 5; new: KB-311→KB-312, KB-321→KB-320, KB-322→KB-305; no longer: none.
- Over the work-in-progress limit now: Chen L., Dev P., Ema S. (before: Ben T., Chen L., Dev P., Ema S.).
