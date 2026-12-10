# Proof · trello-read-board

Attempt: `trello-attempt-002`

## What was built

- **A read-only sync of one Trello board into local Markdown.** It is
  `participant/tools/trello-sync-board.py` (version 1.7.0), used by the skill
  `participant/skills/trello-read-board/SKILL.md`. It writes:
  - a board index;
  - one Markdown file per card, named by the Trello card ID;
  - a reconciliation summary (stretch goal, as JSON);
  - a state file the next run compares against.
- **The sandbox board.** GTQ Sandbox, ID `6b1ac7e88dd7e97937dadbad`, is a private board in a Trello
  account made for these quests. Its content is made up:
  - three cards I added on 12-10-2026, and Trello's own "Start using Trello" card, which I edited
    (label, member, due date, comment);
  - Trello's own sample cards in a "Trello Starter Guide" list, which Trello created and archived
    itself. The sync found and labelled it "(archived list)".
- **Two real runs on 12-10-2026.**
  - The first run was at 3:44:55 PM EST.
  - Between the runs I wrote a note in one card file, then made six edits in Trello, at the times
    shown:

    | # | Edit | Time (PM EST) |
    |---|---|---|
    | 1 | Renamed "Fix typo on the pricing page" to "Fix typo in the pricing page header" | 3:47 |
    | 2 | Moved "Draft welcome email for new readers" from This Week to Blocked | 3:47 |
    | 3 | Added a second comment on "Start using Trello" | 3:48 |
    | 4 | Reordered "Fix typo…" below "Card to delete later" in Later | 3:50 |
    | 5 | Archived "Draft welcome email…" | 3:51 |
    | 6 | Archived and then deleted "Card to delete later" | 3:52 |

  - The second run was at 3:52:30 PM EST, with the comment page size set to 1.
  - Both runs are in one log, under an "appended" separator.

## Where the important artifacts are

| What | Path |
|---|---|
| Skill (configuration, query, paging and rate limits, safety rules) | `participant/skills/trello-read-board/SKILL.md` |
| Sync script | `participant/tools/trello-sync-board.py` |
| Board configuration | `participant/context/trello/board-sync.yaml` |
| Board index | `participant/context/trello/board-index.md` |
| Card records (10 files) | `participant/context/trello/cards/<card ID>.md` |
| Reconciliation summary (stretch: JSON instead of the optional `reconciliation.md`) | `participant/context/trello/reconciliation.json` |
| State for the next run | `participant/context/trello/sync-state.json` |
| Two-run command record | `participant/evidence/trello-read-board/trello-attempt-002/logs/second-run.txt` |
| What a 429 does (**fake server**, clearly labelled) | `participant/evidence/trello-read-board/trello-attempt-002/logs/rate-limit-fake-server.txt` |
| What a board that isn't visible does (**fake server**, clearly labelled) | `participant/evidence/trello-read-board/trello-attempt-002/logs/board-not-visible-fake-server.txt` |

The quest page shows the log under `attempt-001`. This attempt is `trello-attempt-002`, so the log
is at the path above.

## How to reproduce the behavior

1. Make a read-only Trello token for a sandbox board (SKILL.md "Configuration").
2. Load the key and the token in your own terminal, so they never appear on screen or in a file:
   ```bash
   read -rs TRELLO_KEY && export TRELLO_KEY
   read -rs TRELLO_TOKEN && export TRELLO_TOKEN
   ```
3. Put the board's ID in `participant/context/trello/board-sync.yaml`.
4. Run the first sync:
   ```bash
   .venv/bin/python participant/tools/trello-sync-board.py --save participant/evidence/trello-read-board/<attempt>/logs/second-run.txt
   ```
5. Write a note below the marker line in one card file. In Trello, rename, move, reorder, archive and
   delete cards, and add a comment.
6. Run the second sync, added to the same log:
   ```bash
   .venv/bin/python participant/tools/trello-sync-board.py --save participant/evidence/trello-read-board/<attempt>/logs/second-run.txt --append --page-size 1
   ```

SKILL.md "Producing the evidence" has the full steps.

## How card identity is resolved

A card is identified only by its Trello card ID. The file name and the state key are both that ID.
Name, list and position are fields that can change.

The rename shows this:
- In `second-run.txt` line 75, card `6b1ac935c18e5e1bb3e792a5` is reported
  `from "Fix typo on the pricing page" to "Fix typo in the pricing page header"`.
- The same file, `cards/6b1ac935c18e5e1bb3e792a5.md`, now carries the new name. My note is still in
  it.
- No new card was created: the log reports `new: 0`.

## Where participant notes live

Each card file has two parts, divided by a marker line:
`<!-- trello-sync: everything below this line is yours; the sync never changes it -->`.

- **Above the marker:** the synchronized fields, rewritten every run.
- **Below the marker:** my notes. The sync reads this part as bytes and writes it back unchanged.

Evidence that the note survived:
- My note is in `cards/6b1ac935c18e5e1bb3e792a5.md`: "Local note: check the header text first.
  Written 12-10-2026 before the second sync."
- The second run reports `notes kept: 1` (`second-run.txt` lines 92–93): notes section 183 bytes,
  first 16 hex characters of its SHA-256 `6a1d6afacb767fc8`, copied back unchanged.
- To check it yourself, run this from the repository root. It prints `183 6a1d6afacb767fc8`:
  ```bash
  python3 -c "import hashlib;d=open('participant/context/trello/cards/6b1ac935c18e5e1bb3e792a5.md','rb').read();n=d[d.find(b'<!-- trello-sync'):];print(len(n),hashlib.sha256(n).hexdigest()[:16])"
  ```

## What the run does when Trello rate-limits it

1. On a 429, the script waits 10 seconds (Trello counts 100 requests per 10 seconds per token) and
   retries once.
2. A second 429 stops the read. The run reports `RESULT: INCOMPLETE` and exits with code 2. It names:
   - what wasn't retrieved;
   - what was read completely;
   - which read it stopped during;
   - what was never attempted.
3. **No file is changed and no sync time is recorded.** Everything is read before anything is
   written, so the local copy stays at the last complete run. A partial read is never reported as
   success.

Real Trello can't be made to answer 429 on demand: each run made 8 to 11 requests, far below the
limit. So `logs/rate-limit-fake-server.txt` comes from a **local fake server**:
- Its header says so.
- Its request lines show `127.0.0.1`, the address actually used.
- It was made by a test harness that copies the unchanged script, the configuration and the quest
  app's credential patterns into a scratch folder of its own, loads that copy as a module, and
  points its API address at a server answering 429 to every comments request. The copy had no
  earlier sync state, which is why it says "Compared with: nothing", and it changed nothing in this
  repository.
- The 10-second wait was the real one.

## Acceptance criteria and where the evidence is

| # | Criterion | Evidence |
|---|---|---|
| 1 | Member resolved from the API | `second-run.txt` lines 3 and 60: read from `GET /1/members/me`, shown only as `6b1a… (24 characters)`. No name or member ID is written in the skill or config. |
| 2 | Board from configuration, clear failure if not visible | `board-sync.yaml` holds `board_id`; log lines 2 and 59 show it was used. A board that isn't visible ends `COULDN'T RUN`, naming the board and pointing at board_id: `logs/board-not-visible-fake-server.txt` (fake server, labelled, made the same way as the 429 log; SKILL.md "Reading the result"). |
| 3 | Lists with ID, name, position, in board order | Log lines 7–12 and 64–69; `board-index.md` headings in board order, each with its list ID and position. |
| 4 | Card fields | Every card file's table: ID, short link, name, list, position, labels, members, due (with complete state), state (open/archived/inaccessible), last activity; description in a fenced block. |
| 5 | Checklists with items and checked state, kept separate | `cards/6b1ac91c10c0d9040488fbbb.md` lines 23–28: "Steps (1 of 2 done)", `[x] Write the plan`, `[ ] Check the result`, in their own section, not in the description. |
| 6 | Comments with author and time; no duplicates on a second run | `cards/6b1ac7efd3d68a471baa4123.md` lines 29 and 35: two comments, each with `member-1`, time and comment ID. Log line 72: "2 on the board, 1 already stored, 1 new … of them duplicates: 0". The count is made from the card files about to be written. |
| 7 | Identity by card ID; rename updates the existing record | Log lines 74–75 (see "How card identity is resolved"). |
| 8 | Notes survive and are separate from synced fields | Log lines 92–93 and the hash check above. |
| 9 | Archived and inaccessible cards reported, last state kept | Log lines 80–81 (archived) and 89–90 (`not found (probably deleted)`); `board-index.md` sections "Archived cards" and "Inaccessible cards"; `cards/6b1afe8fd31b631cdf526c96.md` is kept and marked "INACCESSIBLE since 12-10-2026 3:52:30 PM EST … last known state, from … 3:44:55 PM EST". Nothing was deleted (10 card files remain). |
| 10 | Pagination and rate limits | Comments are paged by `before=<oldest comment ID so far>`: log lines 104–106 show 3 requests at page size 1. Open cards, archived cards and labels are each read in one request of up to 1000, and a full 1000 is treated as incomplete (SKILL.md "What it reads"). The 429 is in `rate-limit-fake-server.txt` (fake server, as above). |
| 11 | Last successful sync time per board and per card | `board-index.md` line 7: "Last successful synchronization of this board: 12-10-2026 3:52:30 PM EST". Each card file has a "Last synchronized" row. The deleted card keeps its last real sync, 3:44:55 PM. |
| 12 | No key, token or raw response committed; no personal names | Log lines 53 and 110: a PASS line scanned every file written and the output. The key and token were loaded with `read -rs`, sent only in a header and never written. Raw responses are never stored. People are `member-1`; the placeholder map is in `local-data/`, which Git ignores. Trello's per-account inbox email addresses in the sample cards became `<email>` (3 replaced). |

## What was tested or validated

- **Two real runs against Trello.** Both ended `RESULT: SYNCHRONIZED` (log lines 54 and 111), with
  only read operations (lines 51 and 108). The second run's summary matched all six edits.
- **Regression tests against a local fake Trello:** more than 90 cases, run from a scratch folder
  (the test harness isn't part of this submission). They cover:
  - notes surviving (CRLF line endings, a renamed card, a missing marker);
  - archived, deleted and moved-away cards;
  - paging, and a 429 once and twice;
  - malformed answers;
  - hiding the member's name, emails and @mentions, including tricks such as HTML codes and a name
    split over two lines;
  - linked files and folders.
- **Reviews:** five independent reviewer rounds, then three Copilot review rounds; the last came
  back with no open issues.
- **The quest app's own gates:** `local-data/pre-submit-check.py` reports "app gates: clear".

## Reflection

Trello lets a human express state by moving a card. My normalization lost **when** the card was
moved and **who** moved it, and a reader of the local Markdown **wouldn't notice**.

- The card file for "Draft welcome email for new readers" says only "List: Blocked" (and now
  "archived"). The file looks complete, so nothing tells a reader that a move ever happened.
- Where the card came from survives only in that run's summary ("from This Week to Blocked"), and
  `reconciliation.json` is replaced on the next run.
- If a card moved twice between runs, the local copy would show one move, or none if it ended where
  it started.
- "Last activity in Trello" changes, but doesn't say what the activity was.

What I would do next: keep a short per-card history of list changes, with the date seen. The
member, time and source list come from Trello's `updateCard` actions, which this read-only quest
doesn't read.

## Remaining limitations

- **The log's list of lists doesn't say which list is archived.** `board-index.md` and the card
  files mark "Trello Starter Guide (archived list)"; the printed list (log lines 8 and 65) doesn't.
- **Other people's names inside card text can't be detected.** Only the signed-in member's name,
  emails and @mentions are. The board must hold made-up content.
- **No checklist or comment history.** An archived checklist item and the history of comment edits
  aren't kept; a comment deleted in Trello is kept with its last known text and marked.
- **At most 999 of each.** Open cards, archived cards and labels are each read in one request; a
  board with 1000 or more of any of them ends `INCOMPLETE` rather than syncing part of it.
- **One board per folder.** Synchronizing a different board needs the old copy moved aside first.

## Sensitive values

- **The token.** It is read-only (`scope: read`; quest 49 showed it holds no write permission) and
  expires 01-09-2027. It was loaded with `read -rs` in my own terminal and never typed into a file,
  a command or an address. It will be revoked once this quest is reviewed.
- **Personal values.** No key, token, member ID, username or full name appears in any file here: the
  sync's PASS lines scanned each file before it was written, and I read the logs and the card files
  through. People appear only as `member-1`.
- **The shared content.** The board's content is made up (my test cards plus Trello's own sample
  cards). The links in the sample cards, including the Loom video links with their `sid=` values,
  are Trello's stock tutorial links, the same on every new board.
- **No customer names, real tickets or organization identifiers** are in this evidence.
