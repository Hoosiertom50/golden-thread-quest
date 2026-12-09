# Refinement agenda: Kettlebook sprint 16 (01-18-2027 to 01-29-2027)

**Summary:** 60-minute refinement session: 6 items on the agenda (59 of 60 minutes), starting with the pinned KB-405; 11 items need refinement, 5 left out for time; 7 ready items excluded; 0 records need fixing.

- Next sprint goal: A household can share one week's plan and one shopping list.
- Backlog date: 01-14-2027. Product: Kettlebook.
- Time box: 60 minutes. Items are added in the order below until the next one does not fit; nothing lower in the order jumps ahead to fill the gap.
- Readiness standard: an item is ready, and left off the agenda, when it has acceptance criteria (Criteria above 0), an estimate of 8 points or less, no unresolved dependency, no open questions, and risk not High.
- Order: the pinned item first, then highest score first; ties go to higher priority (High, Medium, Low), then the lower ID.
- Pinned: KB-405 (the product owner wants to agree what to build if the supplier contract slips). See section 6 for its effect.
- Every score, reason and minute count below comes from a recorded field, and each reason shows the value behind it. Titles are never used to decide anything.
- Data note: Synthetic data. Kettlebook and every work item, name and date here are invented.
- Source: `backlog.md` (first 16 hex characters of its sha256: 238a6d45cbad4e94), built by `participant/tools/refinement-agenda.py`.

## 1. Weighting

Each signal adds points to an item's score and minutes to its estimated discussion time. Every item also gets 2 minutes to introduce it. A signal counts only for an item that is not ready.

| Signal | Recorded field and value | Score points | Discussion minutes |
|---|---|---|---|
| needed for the next sprint goal | Sprint goal = yes | 5 | 0 |
| unresolved dependency | Depends on ends in (unresolved) | 4 | 3 |
| no acceptance criteria | Criteria = 0 | 3 | 5 |
| open questions | Open questions above 0 | 2 each, at most 2 counted | 2 each |
| high risk | Risk = High | 2 | 3 |
| estimate missing or above the limit | Points empty or above 8 | 2 | 5 |

Why this weighting: work the next sprint goal needs and an unresolved dependency carry the largest weights, because both can stop the sprint. An item with no acceptance criteria outranks a risky but clear one (3 points against 2): the team can't plan what it can't describe, while a known risk can be planned around. One open question weighs the same as high risk. At most two questions count toward the score, so a long list of questions on a low-priority item can't push it past work the sprint needs; each question still adds discussion minutes.

## 2. Agenda (60-minute time box)

| # | Item | Priority | Score | Why it is here (signal: recorded value, score points) | Minutes | Minutes from start |
|---|---|---|---|---|---|---|
| 1 | KB-405 Nutrition labels from the supplier feed | Medium | 6 | pinned: Pinned = KB-405 (the product owner wants to agree what to build if the supplier contract slips); unresolved dependency: Depends on = Supplier nutrition feed contract (unresolved) (+4); high risk: Risk = High (+2) | 8 | 0-8 |
| 2 | KB-411 Shared shopping list sync | High | 11 | needed for the next sprint goal: Sprint goal = yes (+5); unresolved dependency: Depends on = Household sync service from the Platform team (unresolved) (+4); high risk: Risk = High (+2) | 8 | 8-16 |
| 3 | KB-415 Household roles: who can edit the plan | High | 10 | needed for the next sprint goal: Sprint goal = yes (+5); no acceptance criteria: Criteria = 0 (+3); open questions: Open questions = 1 (+2) | 9 | 16-25 |
| 4 | KB-402 Share a plan by invite link | High | 9 | needed for the next sprint goal: Sprint goal = yes (+5); open questions: Open questions = 1 (+2); estimate missing or above the limit: Points = 13, limit 8 (+2) | 9 | 25-34 |
| 5 | KB-414 Offline mode | Medium | 8 | open questions: Open questions = 2 (+4); high risk: Risk = High (+2); estimate missing or above the limit: Points = 13, limit 8 (+2) | 14 | 34-48 |
| 6 | KB-403 Recipe photo upload | Medium | 7 | no acceptance criteria: Criteria = 0 (+3); open questions: Open questions = 2 (+4) | 11 | 48-59 |

Total: 59 of 60 minutes. The next item, KB-408 (14 minutes), does not fit, so the session stops there with 1 minute unused.

## 3. Left out for time

| Place in order | Item | Priority | Score | Reasons (signal: recorded value, score points) | Minutes |
|---|---|---|---|---|---|
| 7 | KB-408 Pantry tracking | Medium | 7 | no acceptance criteria: Criteria = 0 (+3); open questions: Open questions = 1 (+2); estimate missing or above the limit: Points = 20, limit 8 (+2) | 14 |
| 8 | KB-407 Ingredient substitution hints | Low | 7 | no acceptance criteria: Criteria = 0 (+3); open questions: Open questions = 3 (+4) | 13 |
| 9 | KB-416 Grocery store price comparison | Low | 6 | unresolved dependency: Depends on = Store price API terms (unresolved) (+4); open questions: Open questions = 1 (+2) | 7 |
| 10 | KB-418 Comments on a plan | Low | 5 | no acceptance criteria: Criteria = 0 (+3); estimate missing or above the limit: Points = (not estimated), limit 8 (+2) | 12 |
| 11 | KB-410 Payments for premium plans | Medium | 2 | high risk: Risk = High (+2) | 5 |

## 4. Excluded as ready

Each of these meets all five parts of the readiness standard; the values are shown.

| Item | Criteria | Points | Open questions | Depends on | Risk |
|---|---|---|---|---|---|
| KB-401 Household members list | 3 | 5 | 0 | none | Low |
| KB-404 Dark mode | 2 | 3 | 0 | none | Low |
| KB-406 Weekly plan PDF export | 3 | 5 | 0 | none | Low |
| KB-409 Accessible colour palette | 2 | 2 | 0 | none | Low |
| KB-412 Recipe import from a web page | 2 | 5 | 0 | none | Medium |
| KB-413 Meal plan templates | 1 | 3 | 0 | none | Low |
| KB-417 Notification preferences | 2 | 3 | 0 | none | Low |

## 5. Records that need fixing

A value that can't be read is not guessed: these items are neither ranked nor called ready until the record is fixed.

- None.

## 6. Effect of the pin

Without the pin, the order would start with KB-411 and the agenda would hold 5 items (51 of 60 minutes). The pin changes this:

- KB-405: place 8 → 1.
- KB-411: place 1 → 2.
- KB-415: place 2 → 3.
- KB-402: place 3 → 4.
- KB-414: place 4 → 5.
- KB-403: place 5 → 6.
- KB-408: place 6 → 7.
- KB-407: place 7 → 8.

Time box: nothing drops out; KB-405 now fits.
