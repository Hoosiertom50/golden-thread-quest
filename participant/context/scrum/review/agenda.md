# Sprint review agenda: Kettlebook sprint 14 (11-30-2026 to 12-11-2026)

**Summary:** 5 finished, evidenced outcomes to demonstrate in a 30-minute review: Save a recipe to My Recipes; Make a shopping list from a saved recipe; Fix: each ingredient appears once in a shopping list; Search recipes by ingredient; Recipe page loads in under 2 seconds.

- Sprint goal: A shopper can save a recipe and turn it into a shopping list.
- Sprint goal status: 3 of 6 items that serve the goal are demonstrated today; not demonstrated: KB-203 (done, no evidence), KB-208 (not finished), KB-209 (partly finished).
- Time box: 30 minutes. Planned: 2 opening + 22 demonstrations + 5 feedback = 29 minutes; 23 of the 30 are available for demonstrations.
- Ordering rule: items that serve the sprint goal first, then by business priority (1 first), then by ID. Items are added in that order until the next one does not fit; it and everything after it are left out for time.
- Entry rule: an item is on the agenda only if its status is Done, every acceptance criterion is met, and its evidence link opens a file in `evidence/` that names the item.
- Data note: Synthetic data. Kettlebook and every work item, name and date here are invented.
- Source: `completed.md` (first 16 hex characters of its sha256: a7fc3e7f99b0ec46), built by `participant/tools/review-agenda.py`.

## Agenda

| # | Minutes | Item | Outcome | Sprint goal | Evidence | What to show |
|---|---|---|---|---|---|---|
| 0 | 2 | Opening | Sprint goal and what is on today's agenda | | | State the sprint goal and how much of it is shown today. |
| 1 | 5 | KB-201 | Save a recipe to My Recipes | yes | [KB-201 evidence](evidence/kb-201-save-recipe.md) | Open a recipe, click Save, then open My Recipes and find it there after a page reload. |
| 2 | 6 | KB-202 | Make a shopping list from a saved recipe | yes | [KB-202 evidence](evidence/kb-202-shopping-list.md) | From My Recipes, click Make shopping list and show each ingredient with its amount. |
| 3 | 3 | KB-211 | Fix: each ingredient appears once in a shopping list | yes | [KB-211 evidence](evidence/kb-211-duplicate-fix.md) | Make a list from two recipes that both use onions and show onions once, with the amounts added. |
| 4 | 5 | KB-204 | Search recipes by ingredient | no | [KB-204 evidence](evidence/kb-204-ingredient-search.md) | Search for "chickpeas" and show that every result uses them. |
| 5 | 3 | KB-205 | Recipe page loads in under 2 seconds | no | [KB-205 evidence](evidence/kb-205-page-speed.md) | Show the before and after load times from the timing report. |
| 6 | 5 | Feedback | Questions and feedback from stakeholders | | | Ask what to change next sprint. |

## Done, but no evidence (gap)

The tracker records these as Done with every acceptance criterion met, but no evidence shows it, so they are not demonstrated. This is a finding for the team to fix, not something to hide: the item's owner adds the evidence, or the item is reopened.

- KB-203 Share a shopping list by link: no evidence linked.
- KB-207 Switch units between metric and US: evidence link evidence/kb-207-unit-switch.md points to a file that does not exist.

## Left out

### Not finished or partly finished

- KB-208 Weekly meal plan calendar: not finished: status is In Progress, 2 of 5 acceptance criteria met; still to do: drag a recipe onto a day; repeat a meal weekly; clear a week.
- KB-209 Printable shopping list: partly finished: marked Done, but only 2 of 3 acceptance criteria met; missing: the list prints on one page. Decision needed: reopen the item, or agree with the product owner to change the criterion.
- KB-210 Nutrition per serving: not finished: status is To Do, 0 of 4 acceptance criteria met; still to do: all four criteria.

### Finished and evidenced, but over the time box

- KB-212 Move recipe imports to a background job (2 min, priority 7): needs 2 min, but only 1 of the 23 demonstration minutes was left. Evidence: [KB-212 evidence](evidence/kb-212-background-import.md).
- KB-206 Dark mode (4 min, priority 8): comes after KB-212 in the ordering rule, and needs 4 min, more than the 1 left. Evidence: [KB-206 evidence](evidence/kb-206-dark-mode.md).

### Record needs fixing before it can be placed

- None.
