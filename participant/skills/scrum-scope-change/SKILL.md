---
name: scrum-scope-change
description: Compare a start-of-sprint snapshot with a later one and report scope change from recorded differences only - items added, removed and materially changed (with the fields that differ), noise left out, reworded descriptions settled by the product owner's recorded decision - and the net and gross effect on the committed total. Use when asked what changed in a sprint's commitment, or why a steady total hides churn.
---

# Scope change between two sprint snapshots

Input: `participant/context/scrum/scope/snapshots.md`. It holds setting lines (`- Sprint: N, MM-DD-YYYY to MM-DD-YYYY`, `- Sprint goal:`, `- Product owner:`, `- Team capacity: N points`, `- Data note:`) and four tables under these headings, in this order:
- `## Start snapshot (MM-DD-YYYY)`: ID, Title, Points, Criteria, Description, Assignee, Status (one of To Do, In Progress, In Review, Done).
- `## Later snapshot (MM-DD-YYYY)`: the same columns plus Changed by and Changed on (`none` in both when nothing changed).
- `## Removed since the start`: ID, Removed by, Removed on.
- `## Description decisions`: ID, Decision (`clarification` or `scope`), Decided by, Decided on. One row per reworded description the product owner has ruled on; the table may be empty.

Criteria are separated by semicolons (`none` for no criteria). Every item needs an estimate, a whole number of points from 0 to 99. Cells are read as a reader sees them: invisible characters dropped, accents in one form, spaces collapsed. A table ends at a blank line; a row after that is refused rather than dropped. Synthetic data only; nothing is posted anywhere.

Run:

```
python3 participant/tools/scope-change.py        # writes scope-change.md, then scope-change.html from it
python3 participant/tools/scope-check.py         # independent check, regeneration, and identical snapshots = no change
participant/tools/scope-run.sh <attempt-id>      # report as found + two runs + noise + identical run + check + planted faults + missing record + refused inputs -> logs/scope-run.txt
```

Rules:

1. **Match by ID only, never by title.** A renamed item is the same item; matching by title would show it as one removal and one addition.
2. **Added:** an ID only in the later snapshot. **Removed:** an ID only in the start snapshot. Both are counted, with the latest change by and on from the records (see rule 9).
3. **Material (counted):** a change to the estimate (Points) or to the acceptance criteria. Criteria are compared as a list of word sequences, repeats included (case, spacing, invisible characters, sentence punctuation, straight or curly quotes, ellipses and `_` ignored, paired emphasis or code marks such as `**PDF**`, `Recipe**s**` or `` `code` `` dropped while any other `*` or `` ` `` is a literal symbol (`2 * 3` and `2 ** 3` differ), en or em dashes read as hyphens, a tab or line break read as a space; `!=` stays one symbol, so `!= 0` and `= 0` differ; letters and digits in any script, a number's decimal point or separators (`5` and `.5` differ, while `No. 2` and `No.2` don't), and every other symbol, such as `<` or `%`, are kept), so a criterion added, removed or reworded is material (a reworded one shows as the old removed and the new added), while reordering or reformatting is not. A material change that leaves the estimate unchanged is flagged to check for a re-estimate, and an added item with 0 points to check for an estimate. The report lists every field that differs, with its values.
4. **Reworded descriptions: the product owner's recorded decision decides.** A tool can't tell a clarification from quietly added scope, so it never guesses. Recorded by the product owner as `scope`: material, counted. As `clarification`: noise. No decision, one recorded by someone else, one dated before the item's latest change, or one for an item whose change has no date (it can't be matched to this wording): **needs a decision** - shown with the before and after text, not counted, and listed under "Records that need fixing". The product owner is matched ignoring case, extra spaces and a final full stop.
5. **Noise (not counted):** a change to the title, the assignee, or formatting only (the same words) in the description or criteria. **Progress (not counted):** a status change.
6. **Identical snapshots report no change.**
7. **Net and gross:** the net change to the committed total, and the gross change (added + removed + the size of every re-estimate), because a steady total can hide a swap.
8. **Stretch:** the effect of the counted changes on remaining capacity, grouped by day with the end-of-day total (records have a date, not a time, so never invent an order within a day; give the within-day upper bound instead; a change with no recorded date is listed last and counted on every day in that upper bound); and every counted change or undecided rewording not made by the product owner (a change with no recorded maker is listed as not judged, never guessed; noise and progress are not listed). The peak counts the starting total.
9. **Never guess who or when.** Each item records only its latest change, so label it "latest change", and list for fixing a counted or undecided item that differs in more than one field (estimate, criteria, description, title, assignee or status), or an added item no longer To Do: the record can't show who made the counted change or when. **Never guess a missing record.** A change with no Changed by, or a removed item missing from the removal table, is still counted, shown as "not recorded" and listed under "Records that need fixing". Unusable input (a duplicate ID, an item with no estimate, an unknown status, a removal record for an item still present, a decision for a description that wasn't reworded, a row lost after a blank line, a table header without its outer `|`, an HTML character code such as `&amp;`, an HTML tag or comment, an empty start snapshot) is refused and nothing is written. A decision recorded for an item removed since is accepted and ignored.
10. **Same snapshots, same bytes:** the dates come from the snapshots, never the clock. Edit the snapshots and rerun; never hand-edit the report (the check catches it).
11. **The check writes out the whole report on its own** (its own reader, its own copy of the rules) and compares every line, section by section, plus the HTML. Each planted fault in the record must fail at its intended check.
