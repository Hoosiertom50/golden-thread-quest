# Kettlebook sprint 15: sprint snapshot, day 7

Synthetic data for the sprint health quest, for Kettlebook, a recipe-planning web app. Nothing here comes from or is posted to a real tracker.

- Sprint: Kettlebook sprint 15 (01-04-2027 to 01-15-2027, 10 working days, after the holiday break)
- Sprint goal: A shopper can plan a week of meals and share the plan.
- Snapshot date: 01-12-2027
- Working days: Monday to Friday (no holidays fall in this sprint)
- Aging threshold: 3 working days
- WIP limit: 2
- Previous snapshot: sprint-snapshot-day-6.md
- Data note: Synthetic data. Kettlebook and every work item, name and date here are invented.

How to read the table:
- **Status** is what the tracker says: To Do, In Progress, In Review or Done. Any other value is listed as a gap.
- **Assignee** is who owns the item; `unassigned` means the tracker records nobody. An empty cell means the field is missing from the export.
- **Points** is the story-point estimate. **Created** and **Updated** are the dates the item was created and last changed (MM-DD-YYYY).
- **Blocked by** is the tracker's blocker field: `none`, an item ID, or the recorded reason. **Depends on** lists items this one needs before it can finish, or `none`.
- An empty cell is a missing field. The report lists it as a gap and never fills it in.

| ID | Title | Status | Assignee | Points | Created | Updated | Blocked by | Depends on |
|---|---|---|---|---|---|---|---|---|
| KB-301 | Weekly meal planner grid | Done | Ana R. | 5 | 01-04-2027 | 01-08-2027 | none | none |
| KB-302 | Drag a recipe onto a day | Done | Ben T. | 3 | 01-04-2027 | 01-12-2027 | none | KB-301 |
| KB-303 | Share a meal plan by link | In Review | Chen L. | 5 | 01-04-2027 | 01-11-2027 | none | KB-301 |
| KB-304 | Daily calorie totals on the plan | In Progress | Ana R. | 3 | 01-04-2027 | 01-04-2027 | none | none |
| KB-305 | Copy last week's plan | In Progress | Dev P. | 3 | 01-04-2027 | 01-04-2027 | none | KB-309 |
| KB-306 | Suggest recipes for empty days | In Progress | Ema S. | 5 | 01-04-2027 | 01-04-2027 | none | KB-309 |
| KB-307 | Print the week's plan | In Progress | Ben T. | 2 | 01-05-2027 | 01-07-2027 | none | none |
| KB-308 | Plan reminders by email | In Review | Chen L. | 3 | 01-04-2027 | 01-05-2027 | none | none |
| KB-309 | Leftovers in the meal-plan data model | To Do | unassigned | 5 | 01-04-2027 | 01-04-2027 | none | none |
| KB-310 | Blocked-ingredient warning on a plan | In Progress | Ana R. | 3 | 01-06-2027 | 01-11-2027 | none | none |
| KB-311 | Shopping list from a week's plan | In Progress | Dev P. | 5 | 01-05-2027 | 01-12-2027 | KB-312 | none |
| KB-312 | Ingredient unit conversions | In Progress | Ema S. | 3 | 01-05-2027 | 01-11-2027 | Supplier unit list not received | none |
| KB-313 | Export a plan to a calendar | In Review | Dev P. | 2 | 01-06-2027 | 01-12-2027 | none | none |
| KB-314 | Plans for two households | To Do | Ben T. | 3 | 01-04-2027 | 01-04-2027 | none | none |
| KB-315 | Dietary filters in the planner | To Do |  | 3 | 01-05-2027 | 01-05-2027 | none | none |
| KB-316 | Fix: planner loses Sunday after saving | Done | Chen L. | 2 | 01-05-2027 | 01-08-2027 | none | none |
| KB-317 | Accessible labels on the plan page | In Progress | Chen L. |  | 01-06-2027 | 01-12-2027 | none | none |
| KB-318 | Undo the last change in the planner | In Progress | Ema S. | 2 | 01-07-2027 |  | none | none |
| KB-319 | Loading placeholder for the planner | In Progress |  | 1 | 01-07-2027 | 01-11-2027 | none | none |
| KB-320 | Who can edit a shared plan | To Do | Ben T. | 3 | 01-06-2027 | 01-06-2027 |  | KB-303 |
| KB-321 | Guest view of a shared plan | To Do | Ana R. | 3 | 01-12-2027 | 01-12-2027 | none | KB-320 |
| KB-322 | Weekly plan summary email | In Progress | Ben T. | 3 | 01-06-2027 | 01-12-2027 | none | KB-305 |
| KB-323 | Tidy up recipe tags | Parked | Chen L. | 1 | 01-04-2027 | 01-06-2027 | none | none |
