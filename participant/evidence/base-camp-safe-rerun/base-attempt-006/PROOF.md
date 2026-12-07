# Proof · base-camp-safe-rerun

Attempt: `base-attempt-006`

Decisions by Tom Carter; the tool and wording were drafted with Claude (Claude Code) on 12-07-2026.
The system is simulated, as the quest requires. The "tracker" is one JSON file in a folder Git
ignores (`local-data/fake-rerun-tracker/`). The 10 stories are made up (a sample café app). No real
tracker was contacted and no credential was used. The app named this attempt's folder
`base-attempt-006` (the brief's example says `attempt-001`). All log line numbers below refer to the
logs Tom recorded at 12:05 PM on 12-07-2026 with the tool at version 1.2.9.

## What was built

- **A rerun-safe sync tool**, `participant/tools/rerun-sync.py`. It writes a list of stories into the
  fake tracker. For each story it looks up the story's key. It **creates** the item if the key is
  new, **skips** it if the stored content fingerprint matches, and **updates it in place** (same
  `FT-n` number, version + 1) if the content changed. It checks the whole input before writing
  anything, and checks the tracker before every run. It saves after each story it writes, so a
  stopped run can simply be run again. Every run ends with a `RESULT:` line giving the created,
  updated and skipped counts and a result fingerprint.
- **The key rules**, `participant/context/rerun-key-rules.md`. They cover:
  - the key and why it is not the title, filename, position or time;
  - what happens to each story;
  - how a rerun is shown to be safe;
  - what a collision looks like.
- **A recording script**, `participant/tools/rerun-record.sh`. A person runs it to write all five
  logs. It stops unless each run prints the exact expected line.
- **Three inputs**, in `participant/context/rerun/`:
  - `stories.yaml`: 10 stories, ST-001 to ST-010.
  - `stories-changed.yaml`: the same 10 in a file with another name; only ST-004's title and
    description differ.
  - `stories-collision.yaml`: story 9 given ST-003.

## Where the important artifacts are

| What | Path |
|---|---|
| Key rules (required) | `participant/context/rerun-key-rules.md` |
| First run (required) | `participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/first-run.txt` |
| Second run, same input (required) | `participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/second-run.txt` |
| One story changed (required) | `participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/changed-input.txt` |
| Stretch: run stopped after 7, then rerun | `participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/interrupted-run.txt` |
| Stretch: two stories with one key | `participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/collision.txt` |
| The tool | `participant/tools/rerun-sync.py` |
| The recording script | `participant/tools/rerun-record.sh` |
| The inputs | `participant/context/rerun/stories.yaml`, `stories-changed.yaml`, `stories-collision.yaml` |

## How to reproduce the behavior

From the repository root (Python virtual environment with PyYAML, as for earlier quests):

```bash
bash participant/tools/rerun-record.sh
```

It takes about 15 seconds and needs no token or network. It refuses to overwrite any of its five log
files unless the file's first line shows the script wrote it. Single steps:

```bash
.venv/bin/python participant/tools/rerun-sync.py run participant/context/rerun/stories.yaml
.venv/bin/python participant/tools/rerun-sync.py show
.venv/bin/python participant/tools/rerun-sync.py run participant/context/rerun/stories.yaml --stop-after 7 --tracker cut
```

## The key choice

**Each story's key is its `id` in the input file (`ST-004`). It is given once, when the story is first
written down, and never changed or reused.** The tracker stores it with each item as `source_key`,
next to the tracker's own number (`FT-4`). The tool finds an item by that key only.

Why not the alternatives:
- **Title:** titles get reworded; ST-004's was, in `changed-input.txt`.
- **Filename:** files get renamed; the changed run read `stories-changed.yaml`.
- **Position in the file:** stories get reordered or removed.
- **Time of the run:** it differs on every run, so every run would look new.
- **The tracker's own number:** it doesn't exist until after the first create.

Content is compared separately, by a SHA-256 of the title, description and labels, after NFC
normalization. That fingerprint decides between skip and update; it never decides identity.
`rerun-key-rules.md` lines 8–29 give the full reasoning.

## How the work meets the criteria

1. **Every item has a key that stays the same across runs.** The same ST keys map to the same FT
   numbers in every run:
   - `first-run.txt` lines 17–26 create ST-001→FT-1 … ST-010→FT-10;
   - `second-run.txt` lines 10–19 skip the same pairs;
   - `changed-input.txt` lines 34–43 (`show`) list the same ten pairs after the update.
2. **The key does not depend on a title, a filename or the run time.** In `changed-input.txt`:
   - ST-004's title changed (lines 4–7);
   - the input file has another name (`stories-changed.yaml`, line 11);
   - the run was at a later time (12:05:41 PM, line 10, against 12:05:37 PM in `first-run.txt`
     line 11).

   ST-004 was still found as **FT-4** (line 19).
3. **A second run on identical input creates and changes nothing.** `second-run.txt`:
   - line 23 reads `created 0, updated 0, skipped 10`;
   - line 21 shows the tracker file's SHA-256 is the same before and after, so the file is
     byte-for-byte unchanged ("the file wasn't touched").
4. **A changed item is updated in place, not added again.**
   - `changed-input.txt` line 19 reads `UPDATED ST-004 (FT-4) in place: title, description changed;
     version 1 -> 2`, and line 29 reads `created 0, updated 1, skipped 9`.
   - The `show` at lines 33–43 still lists 10 items. FT-4 is now version 2, with its original
     created time and a new update time (line 37).
5. **Each run reports what it created, updated and skipped.** Every run ends with a `RESULT:` line:
   - `first-run.txt` line 30;
   - `second-run.txt` line 23;
   - `changed-input.txt` line 29;
   - `interrupted-run.txt` lines 24 and 46;
   - `collision.txt` line 8 (`created 0, updated 0, skipped 0`).

   Each story also gets its own CREATED, SKIPPED or UPDATED line with the reason.
6. **The result of the second run equals the result of the first.** The tracker result fingerprint
   is `440a6b31cae5…` after both runs (`first-run.txt` line 29, `second-run.txt` line 22), and
   `second-run.txt` line 25 says so. The result fingerprint is the SHA-256 of every item's number,
   key, content and version, plus the next free number. It leaves out the write times, so it
   compares what the runs produced, not when.

**Safety constraints:**
- The tracker is simulated.
- It is emptied **once, before the first run only** (`first-run.txt` lines 3–8). Here it didn't
  even exist yet (line 5). Each later run starts from exactly the file the run before it left:
  - `second-run.txt` line 7 equals `first-run.txt` line 28 (`9c415b21…`);
  - `changed-input.txt` line 13 equals `second-run.txt` line 21 (`9c415b21…`);
  - `collision.txt` line 7 equals `changed-input.txt` line 27 (`f8216ad7…`).
- The interrupted run uses a separate tracker (`cut`), so the main one is never reset between
  runs.
- No description is printed by the tool. The only story text in the logs is the synthetic ST-004
  diff in `changed-input.txt` and two synthetic titles in `collision.txt`, where the tool names the
  stories that clash.

## Stretch goals

- **A run killed halfway can be rerun to completion.** In `interrupted-run.txt`:
  - The run stops after story 7 of 10, a simulated timeout (lines 22–24).
  - The rerun skips 1–7 and creates only 8–10 (lines 40–42 and line 46: `created 3, updated 0,
    skipped 7`).
  - It ends on **the same result fingerprint as the uninterrupted first run**, `440a6b31cae5`
    (line 45 and line 48).

  This is exactly the scenario in the brief. Every save writes a temporary file and then renames it
  into place (`rerun-sync.py`, `save_tracker`), so the tracker is never half-written. Not in the
  logs: during review, two reviewers also killed the process mid-save in their own copies, and the
  rerun finished on the same result both times.
- **Two inputs that map to the same key are detected and reported.** In `collision.txt`:
  - The file where story 9 was given ST-003 is refused before anything is written (lines 5–6).
  - Both stories are named by position and title.
  - The tracker file's SHA-256 is the same before and after (line 7).

## What a collision would look like

A collision is two different stories with the same key.

- **In one input file:** refused before any write, as `collision.txt` shows. Without that check,
  the later story would overwrite the earlier one within the same run (an `UPDATED ST-003` line),
  and every rerun would flip it back and forth, so the tracker would never settle.
- **Over time** (an old id reused for a new story after the old one was dropped from the file): the
  tool can't tell, because it only sees one file at a time. It finds a known key with different
  content and **updates** the old item, overwriting it. That would look like an
  `UPDATED ST-0nn (FT-n) in place: title, description, labels changed` line for a story nobody
  edited, usually with every field listed as changed. A test during review (not in the logs) that
  reused ST-003 for a new story printed exactly that.

  The never-reuse rule is what prevents it (`rerun-key-rules.md` lines 66–79).

## Reflection: what would make two different items share a key, and how would you notice?

In Tom's words: someone reuses an old id for a new story, and you'd notice an unexpected UPDATED
line.

Put another way: the key is only as good as the rule that an id is never reused. A second cause is
copying a story block and forgetting to change its id; within one file the tool catches that and
refuses the run (`collision.txt`). Across time it can't. A reused id looks like an
ordinary edit of the old story, so the signal is an UPDATED line for a story nobody changed, usually
with every field changed at once. A real team would back the rule up: ids handed out by one source
(the next free number, never a recycled one), and a person who reads each run's UPDATED lines.

## What was tested or validated

These checks were run during review; their output is not part of this attempt's logs. Only the five
logs above are evidence.

- **Six deep review rounds** by independent reviewers, each in its own copy of the repository,
  reproducing every finding before it was fixed, then **five Copilot review rounds** on a practice
  pull request. Each round's findings were fixed and re-tested until a round came back with nothing
  new.
- **What the reviews caught and fixed:**
  - Input problems are refused before any write: a missing or repeated id; a field written twice;
    hidden or unpaired Unicode characters; YAML tags and merge keys; text that grows past the length
    limit after normalization.
  - Tracker problems stop the run before any write: a malformed tracker, or an item whose stored
    content no longer matches its fingerprint.
  - A planted link is never written through (temporary file and lock file).
  - A save that fails part-way reports what was saved; the rerun then finishes on the clean result.
  - Refusals print no input content except the two clashing titles.
- **Other checks that held:**
  - the same stories in reverse order, or with their labels reordered: all 10 skipped;
  - the same text in another Unicode form: skipped;
  - two runs at once: the second is refused ("one run at a time");
  - each log starts at a later time than the one before (two-second pauses).
- **The app's own scan and proof checks** (`local-data/pre-submit-check.py`) were run before marking
  the evidence ready and reported "app gates: clear".

## Remaining limitations

- **An id reused over time can't be detected** by the tool (see above). The never-reuse rule
  prevents it; a real tracker would need the ids handed out centrally.
- **One machine only.** The lock that allows one run at a time works on this computer. Two machines
  writing to one shared tracker would need the tracker's own locking.
- **Saves are crash-safe for the file, not for the folder entry.** After a power loss (not a
  crash), the last rename could in rare cases be lost. The rerun would then simply redo that one
  story; nothing would be duplicated.
- **Stories dropped from the input are listed and left as they are**, never deleted. Removing work is
  a separate, deliberate decision.
- **A file that isn't valid YAML is refused on its first problem.** Once a file can be read, every
  problem in it is listed together.

## Sensitive values

No secret, token, password, customer name or private ticket content is in this attempt. The stories
are synthetic and the tracker is simulated. No credential is used or needed, and nothing is sent
over the network. The logs hold only repository-relative paths, with no home folder path and no
site name. The tool never prints a story's description; it prints titles only when it refuses a
shared id, to name the stories at fault.
