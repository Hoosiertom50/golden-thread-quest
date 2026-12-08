# Kettlebook sprint 14: work items

Synthetic data for the sprint review agenda quest. Kettlebook is an invented recipe-planning web app; every name, date and work item here is made up. Nothing here comes from or is posted to a real tracker.

- Sprint: Kettlebook sprint 14 (11-30-2026 to 12-11-2026)
- Sprint goal: A shopper can save a recipe and turn it into a shopping list.
- Data note: Synthetic data. Kettlebook and every work item, name and date here are invented.

How to read the table:
- **Status** is what the tracker says: Done, In Review, In Progress or To Do.
- **Criteria met** is how many of the item's acceptance criteria were confirmed, out of how many it has. **Not met** names the ones that weren't.
- **Goal** says whether the item serves the sprint goal. **Priority** is the product owner's business priority (1 = most valuable).
- **Evidence** links a file in the `evidence/` folder that shows the item working, or `none`.
- **Minutes** is how long the demonstration would take. **Show** is a one-line script of what to show.

| ID | Title | Status | Goal | Priority | Criteria met | Not met | Evidence | Minutes | Show |
|---|---|---|---|---|---|---|---|---|---|
| KB-201 | Save a recipe to My Recipes | Done | yes | 1 | 4/4 | none | [KB-201 evidence](evidence/kb-201-save-recipe.md) | 5 | Open a recipe, click Save, then open My Recipes and find it there after a page reload. |
| KB-202 | Make a shopping list from a saved recipe | Done | yes | 2 | 5/5 | none | [KB-202 evidence](evidence/kb-202-shopping-list.md) | 6 | From My Recipes, click Make shopping list and show each ingredient with its amount. |
| KB-203 | Share a shopping list by link | Done | yes | 4 | 3/3 | none | none | 4 | Copy the share link and open it in a private window. |
| KB-204 | Search recipes by ingredient | Done | no | 3 | 3/3 | none | [KB-204 evidence](evidence/kb-204-ingredient-search.md) | 5 | Search for "chickpeas" and show that every result uses them. |
| KB-205 | Recipe page loads in under 2 seconds | Done | no | 5 | 2/2 | none | [KB-205 evidence](evidence/kb-205-page-speed.md) | 3 | Show the before and after load times from the timing report. |
| KB-206 | Dark mode | Done | no | 8 | 3/3 | none | [KB-206 evidence](evidence/kb-206-dark-mode.md) | 4 | Switch the theme to dark and open three pages. |
| KB-207 | Switch units between metric and US | Done | no | 6 | 4/4 | none | [KB-207 evidence](evidence/kb-207-unit-switch.md) | 4 | Switch a recipe from grams to cups and back. |
| KB-208 | Weekly meal plan calendar | In Progress | yes | 3 | 2/5 | drag a recipe onto a day; repeat a meal weekly; clear a week | [KB-208 draft](evidence/kb-208-meal-plan-draft.md) | 6 | Drag a recipe onto Tuesday. |
| KB-209 | Printable shopping list | Done | yes | 5 | 2/3 | the list prints on one page | [KB-209 evidence](evidence/kb-209-print.md) | 3 | Print a shopping list. |
| KB-210 | Nutrition per serving | To Do | no | 7 | 0/4 | all four criteria | none | 4 | Show calories per serving. |
| KB-211 | Fix: each ingredient appears once in a shopping list | Done | yes | 2 | 2/2 | none | [KB-211 evidence](evidence/kb-211-duplicate-fix.md) | 3 | Make a list from two recipes that both use onions and show onions once, with the amounts added. |
| KB-212 | Move recipe imports to a background job | Done | no | 7 | 3/3 | none | [KB-212 evidence](evidence/kb-212-background-import.md) | 2 | Import a large recipe file and show the page stays usable while the import runs. |
