# Proof · scrum-scope-change

Attempt: `scrum-attempt-005`

## What was built

A scope-change report for an invented product, Kettlebook (a recipe-planning web app), comparing sprint 16 at its start (01-18-2027) with day 5 (01-22-2027):

- `participant/context/scrum/scope/snapshots.md`: two synthetic snapshots with an estimate on every item. The start has 14 items (30 points); the later one has 13 items (30 points). Between them:
  - 3 items added (12 points), each with its latest change by and on, and 4 removed (12 points), each with who removed it and when;
  - 2 re-estimated (KB-411 2 → 5, KB-414 4 → 1);
  - 1 acceptance criterion added (KB-415);
  - 1 renamed (KB-402), 1 reassigned (KB-403), 1 description reformatted (KB-406);
  - 4 descriptions reworded: KB-404 (the product owner recorded it as a clarification), KB-409 (recorded as a scope change), KB-401 (no decision recorded), and KB-414, narrowed along with its re-estimate and recorded as a scope change;
  - 1 status move (KB-401) and 1 item untouched (KB-412).
  - A "Description decisions" table where the product owner, Priya N., records whether each reworded description is a clarification or a scope change.
  I wrote the snapshots so the scenario's trap happens: the total stays at 30 points while 12 points are swapped.
- `participant/tools/scope-change.py` reads the snapshots and writes `scope-change.md`, then `scope-change.html` generated from it. Nothing in the report comes from the clock, so the same snapshots always give the same bytes.
- `participant/tools/scope-check.py` is a separate checker with its own reader and its own copy of the rules. It writes out the whole expected report and compares it line by line, section by section, and reads the HTML on its own. It also runs the generator twice (same bytes) and on an identical pair of snapshots (no change).
- `participant/tools/scope-run.sh` writes the run record: two runs compared, the noise, undecided rewordings and status moves left out, a run on identical snapshots, the check, 17 planted faults, a missing record, and 7 refused inputs.
- `participant/skills/scrum-scope-change/SKILL.md` records the rules so they can be reused.

The headline the report leads with: **the committed total went from 30 to 30 points (net 0), but the gross change was 30 points**: 12 added, 12 removed, and re-estimates of +3 and -3. Without the item lists, the retrospective would see a steady 30 and blame estimation.

## Where the important artifacts are

- Snapshots: `participant/context/scrum/scope/snapshots.md`
- Report: `participant/context/scrum/scope/scope-change.md` (and `scope-change.html`)
- Run record: `participant/evidence/scrum-scope-change/scrum-attempt-005/logs/scope-run.txt`
- Tools: `participant/tools/scope-change.py`, `participant/tools/scope-check.py`, `participant/tools/scope-run.sh`
- Rules: `participant/skills/scrum-scope-change/SKILL.md`

The quest file shows `attempt-001` in its example paths. This attempt's files are in `scrum-attempt-005`, the folder the quest app created when I started it (`participant/progress.yaml` points there).

## How to reproduce the behavior

From the repository root:

```
python3 participant/tools/scope-change.py
python3 participant/tools/scope-check.py
participant/tools/scope-run.sh scrum-attempt-005
```

- The first command rewrites `scope-change.md` and `scope-change.html` with identical bytes.
- The second prints one PASS or FAIL line per check (the input check prints only when it fails).
- The third writes the run record.

## Acceptance criteria

1. **Items are matched by stable identifier, never by title.** The report header states it. KB-402 was renamed from "Share a plan by invite link" to "Invite household members by link"; matched by ID it is one item, listed under noise (section 6). A planted fault that reports the rename the way matching by title would, as one removal plus one addition with the rename gone from the noise list, fails the check.
2. **An item present only in the later snapshot is reported as added.** Section 2: KB-419 (5), KB-420 (5) and KB-421 (2), each with its latest change by and on. All three are still To Do with no other field changed, so as far as the records show, that is the addition.
3. **An item present only in the start snapshot is reported as removed.** Section 3: KB-405, KB-408, KB-413 and KB-417 (3 points each), with their title and status at the start, who removed them and when.
4. **A change to estimate, scope or acceptance criteria is reported as material, with the fields that differ.** Section 4 shows each field with its values: KB-411 "Points: 2 → 5"; KB-414 "Points: 4 → 1" and its reworded description (narrowed to reading saved recipes offline); KB-415 "Criterion added: "Viewer cannot delete a recipe"" (0 points, still counted, with a prompt to check whether it needs a re-estimate); KB-409's reworded description, "...and filter the recipe list by tag.", which the product owner recorded as a scope change (0 points, still counted). A scope change shows up in the description, so a tool can't see it from the words alone: the product owner's recorded decision is what makes it material (see below).
5. **A change to formatting, wording or assignee alone is reported as noise and not counted.** Section 6 lists KB-402 (title), KB-403 (assignee), KB-406 (description formatting only, `PDF` made bold) and KB-404 (wording only: the product owner recorded "A dark colour theme on every screen" as a clarification), each with why it isn't counted. Status moves are progress, not scope (section 7: KB-401). A rewording with no decision recorded (KB-401) is shown in section 5 with its before and after text, not counted, and listed under "Records that need fixing": not counted, as AC 5 requires, but not called noise until the product owner decides it is a clarification.
6. **Identical snapshots report no change.** The run record (step 4) copies the start table as the later snapshot: the report says "No change", every change section says "None", net 0, and the checker passes. The checker also runs this case itself every time.
7. **The report states the net effect on the committed total.** Section 1: 30 at the start, +12 added, -12 removed, 0 from re-estimates (+3, -3), 30 later; net change 0, gross change 30 points. The summary line says both.

Stretch goals:
- **Effect on remaining capacity** (section 9): capacity 32 points, 30 committed at the start. The records give each change a date but no time, so the report groups the counted changes by day and shows only what the records support: the total at the end of each day. It was 34 on 01-19-2027 and 36 on 01-20-2027 (4 over capacity), then removals and KB-414's re-estimate brought it back to 30 on 01-21-2027. Each change sits on its item's latest-change date (a removal on its Removed on date); KB-414 also had its scope narrowed, so its re-estimate may be older, and it is listed for fixing. It also states the most it could have reached within a day if a day's increases came first: 40 points. I don't pick an order within a day, because that would be a guess.
- **Changes not made by the product owner** (section 10): the product owner is Priya N. Judged by each item's latest change, five counted or undecided changes were made by someone else: KB-420 added, KB-409 scope changed and KB-411 re-estimated, by Dev P.; KB-413 removed by Ema S.; and KB-401's undecided rewording by Chen L. Noise and progress (such as KB-404's clarification, last changed by Ema S.) are not listed, because they don't change the commitment; the stretch is about who changed what the team committed to. A change with no recorded maker is listed as "not judged" rather than guessed.

## What I count as material, and a change I was unsure about

**Material**, and counted: an item added or removed, a change to the estimate, a change to the acceptance criteria (a criterion added or removed; a reworded criterion shows as the old one removed and the new one added), or a reworded description the product owner recorded as a scope change. Criteria are compared by their words, so reordering or reformatting them is not material. **Not counted**: a renamed title, a new assignee, formatting that leaves the words the same, and a status move (that's progress).

**The change I was unsure about:** KB-409 "Recipe tags". Its description went from "Cook can add tags to a recipe." to "Cook can add tags to a recipe and filter the recipe list by tag." The estimate and criteria didn't change, so by the numbers nothing happened. But filtering by tag is a feature, and the record shows Dev P., not the product owner, as the last to change it. A tool can't tell a clarification from new scope by the words, so the product owner's recorded decision settles it: Priya N. recorded KB-409 as a scope change, so it is counted (AC 4), while KB-404's rewording, which she recorded as a clarification, is noise (AC 5). KB-401's rewording has no decision yet, so it is shown, not counted, and listed for fixing.

## What was tested or validated

`logs/scope-run.txt` records:

- The report as found on disk checked before anything is regenerated, so a stale or hand-edited report can't be hidden by the run itself.
- The report generated twice from the same snapshots: identical sha256 for the Markdown and the HTML, and `cmp` finds no difference.
- The items that differed only in noise, the reworded descriptions, and the status moves, copied from the report (AC 5).
- Identical snapshots: "No change", every section "None", and the checker agrees (AC 6).
- The real report passes all 15 checks: summary and rules (AC 1, 7); net effect (AC 7); added (AC 2); removed (AC 3); material (AC 4); needs a decision (AC 4, 5); noise and progress (AC 5); unchanged (AC 1); capacity and product-owner stretches; records that need fixing; the HTML matches the Markdown; regeneration; identical snapshots (AC 6).
- 17 planted faults, each in a throwaway copy, each failing at its intended check: among them a rename reported as one removal and one addition, a peak taken from a guessed order within a day, an added item dropped, a material change shown without its values, KB-409's recorded scope change dropped from the material list, KB-404's recorded clarification dropped from the noise list, a reassignment dropped from the noise list, a net total changed, a summary that hides the swap, snapshots changed without regenerating, and two edits to the HTML only.
- A missing record (KB-420 with no Changed by or Changed on) is still counted as added, shown as "not recorded", listed under "Records that need fixing", never guessed.
- The generator refuses a duplicate ID, an item with no estimate, a removal record for an item that is still present, a decision for a description that wasn't reworded, a row after a blank line inside a table (which would otherwise be lost), a table header without its outer `|`, and an HTML character code such as `&amp;` (its `;` would split a criterion). Each exits 2 with nothing written, and the checker rejects the same input on its own.
- The real snapshots and report are unchanged by the planted-fault runs and still pass.
- The log contains no home, temp or user path.

## How this was reviewed

- **Eight rounds of review by separate AI reviewer agents**, each working on its own copy, reproducing every finding before it was fixed. Each round had a grader reading the work against this quest and a reviewer attacking the tools. Rounds 1-5 fixed every verified finding (cell reading, number and dash rules, which product-owner decisions are usable, capacity by day, refused inputs). Rounds 6-8 fixed only what would fail the quest. Round 6 found that each item records only its latest change, which the report had treated as the counted change's maker and date. The report now says "Latest change by / on" and lists items whose record can't show who made the counted change (KB-401, KB-414). Round 8 was clean.
- **Fuzz tests** feed the generator and the checker thousands of random snapshots, cells and words and compare their results; the last runs found 0 disagreements. These runs are not in the run record; the evidence for the tools is `logs/scope-run.txt`.
- **A final read-through** by Claude, the AI assistant, which I checked, of the report, PROOF and SKILL.md after the last round, which brought a few sentences in line with the latest-change rule.
- **Three rounds of GitHub Copilot review** on a practice pull request that is never merged. Round 1 found three tokenizer issues (`!=` read as `=`, a tab joining two words, bold inside a word splitting it) and round 2 found two (an unpaired `*` ignored, bold inside a number), all fixed in both tools. Round 3 had no open issues, so the rounds stopped.

## Reflection: where does a clarification end and a scope change begin on your team?

On my team, a clarification stops being a clarification when it adds work we didn't plan to test. If the new wording only explains what we already meant to build and check, it's a clarification. If it means a new test case, a new screen state or a new path through the app, it's a scope change, even when the estimate and the criteria don't move. KB-409 is the example: "and filter the recipe list by tag" adds a filter we'd have to test, so it's scope. KB-404's "a dark colour theme on every screen" describes the same thing we planned to check, so it's a clarification.

## Remaining limitations

- The report only knows what the tracker recorded. A change agreed in a conversation and never written into the item is invisible to it.
- Telling a clarification from new scope in a description needs a person. The report relies on the product owner's recorded decision; until there is one, it flags the rewording but can't decide.
- Criteria are compared by their words, so a criterion reworded with the same meaning ("within 10 seconds" → "in under 10 seconds") counts as material. I chose to over-report there: a reworded criterion changes what will be tested.
- Comparing by words over-reports some changes that mean the same: "e-mail" → "email", "1000" → "1,000" or "1,2" → "1, 2" count as a reworded criterion or description. I chose to over-report rather than miss one: a number's decimal point is kept on purpose, so "5 MB" → ".5 MB" is counted.
- `*` and `` ` `` count as formatting only when they pair up around text (`**PDF**`, `` `code` ``); an unpaired one is kept as a literal symbol, so a criterion like `2 * 3` → `2 ** 3` is counted, and a stray, unclosed `**` is counted too (over-reported rather than missed).
- Estimates must be whole points from 0 to 99; a team that uses half points would need the rule widened.
- HTML tags, comments and character codes typed into the snapshots are refused rather than guessed at, because a preview would hide or restyle them.
- Each item records only its latest change (one Changed by and one Changed on). The report labels those columns "Latest change by / on", says so in its header and in sections 9 and 10, and lists an item for fixing when it differs in more than one field (KB-401: reworded and moved to Done; KB-414: re-estimated and its scope narrowed) or was added and has since moved status, because then the record can't show who made the counted change or when. A real tracker's change history would give each change its own person and date. An added item that someone else later edited without moving its status (still To Do) can't be detected, so its "Latest change by" may not be whoever added it.
- The records have a date but no time for each change, so the capacity section can only give end-of-day totals and an upper bound within a day.
- The snapshots are tables I wrote. A real tracker needs a reader that writes them, including who changed each item and when, which most trackers keep in a change history rather than on the item.
- Only two snapshots are compared. An item added and removed again between them would not show up.

## Sensitive values

No secret, token, customer name or private ticket content is here. Kettlebook, every work item, name and date are invented. Nothing was posted to a tracker, chat channel or email.
