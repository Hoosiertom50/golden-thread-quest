# Proof · ba-extract-work-items

Attempt: `ba-attempt-006`

Decisions by Tom Carter; drafted with Claude (Claude Code), 12-04-2026. Criteria are cited as
**AC1** to **AC7**, in the order "How this is judged" lists them.

## What was built

- **Six candidate work items** (WI-1 to WI-6) from the transcript ingested in the Ingest a Meeting
  Transcript quest (Seating Chart Refinement, 41 utterances). Each has a title, a one-sentence
  intent, a **Cites** list of utterance identifiers and a **Not said** list. A **Left out** table
  accounts for every other utterance, with a reason that starts with its kind.
- **Extraction rules**: how an item is recognized, how one item is told from two, what is left out
  (with a tie-break when two reasons apply) and what every item must list as not said.
- **A checker** (`check-work-items.py`, read-only, standard library plus the app's own Markdown
  renderer) with two commands:
  - `check`: the items file against the transcript. It prints a trace of every cited utterance
    (transcript line, time, speaker).
  - `prove`: breaks copies of the files in 64 ways, one per rule, and shows each break is caught,
    with the real files unchanged.
- **A recorder** (`work-items-record.sh`) that writes the run output to the evidence log.

## Where the important artifacts are

| What | Path |
|---|---|
| Candidate work items | `participant/context/transcripts/sample-meeting.work-items.md` |
| Extraction rules | `participant/context/extraction-rules.md` |
| Source record (not edited) | `participant/context/transcripts/sample-meeting.md` |
| Checker | `participant/tools/check-work-items.py` (1.21.0) |
| Recorder | `participant/tools/work-items-record.sh` |
| Run output (check + prove) | `participant/evidence/ba-extract-work-items/ba-attempt-006/logs/extraction-run.txt` |

## How to reproduce the behavior

From the repository root, with the app's environment installed (`.venv`):

```bash
.venv/bin/python participant/tools/check-work-items.py check
.venv/bin/python participant/tools/check-work-items.py prove
bash participant/tools/work-items-record.sh
```

The first prints `CHECK PASSED` and the trace. The second ends with `RESULT: every break was caught
with the expected problem, and the real files are unchanged`. The third records both into the log
above. None of them uses the network or a credential.

## What was tested or validated

**By criterion** (each line points to what shows it in `extraction-run.txt`):

- **AC1, every item cites an existing utterance.** `check` fails an item with no **Cites**, a
  citation that is not in the transcript, a repeated citation or words in place of identifiers
  (prove cases 2 to 5). In the run, 6 items cite 18 utterances, all found.
- **AC2, no scope without support.** Rule 4 of "How an item is recognized": the intent may shorten,
  never add a condition, number, screen or behavior. A program can't judge meaning, so this one is
  checked by reading: each item was read against its cited lines during the reviews, and anything
  the meeting left open went under **Not said** instead of into the intent. The trace in the log
  puts each cited line next to its item, so a reader can repeat that check.
- **AC3, what the meeting did not say.** Every item lists owner and size (the meeting named no
  owner, and the estimate is still due, U039 and U040), plus the conditions left open. Examples: the
  table shake (WI-3), what makes a party (WI-4), how a table gets locked (WI-5), and the
  screen-reader question raised in U036 (WI-3, WI-4, WI-5). `check` fails an item with no **Not
  said** list (prove case 8).
- **AC4, two mentions make one item.** See the merged example below. `check` lists utterances cited
  by more than one item (U034, the closing summary, is cited by all six), and fails an item that
  cites the same line twice (prove case 4).
- **AC5, items apart from the source.** The items are in their own file. `check` compares the
  transcript with its committed copy in Git and fails on any edit not yet committed (prove cases 54
  and 55). The transcript's SHA-256 (`a1c1b09d64a04669…`) is the same in the run as in Git, and
  `git log -- participant/context/transcripts/sample-meeting.md` shows a single commit (1b2c9e2,
  10-19-2026, the Ingest a Meeting Transcript hand-in), so it has not been changed since it was
  ingested.
- **AC6, nothing written to a tracker.** The checker and recorder only read the two files and write
  the local log. They have no network code and use no credential, and no tracker was opened during
  this quest.
- **AC7, a reviewer can trace each item.** The `check` trace gives, for every citation, the
  transcript line number, time and speaker. Every utterance is either cited or listed under Left out
  with a reason, never both and never neither (prove cases 50 to 52), so a silently skipped line
  fails.

**Merged example (AC4): WI-3, refuse a drop on a full table.** The work is mentioned twice: in the
discussion (U009 asks, U010 proposes blocking, U011 asks for a message such as "Table 4 is full.")
and in Marcus Lee's closing summary (U034, "full and locked tables refuse with a message"). It is
one item citing both: `U009, U010, U011, U034`. The same summary phrase also covers locked tables,
and those are a separate item (WI-5, citing U015, U016, U034). The rule is that one item is one
change a tester can check on its own: a full table and a locked table are refused for different
reasons and can be tested and shipped separately.

**Refused example (AC2, AC7): touch drag on tablets.** U021 asks whether drag works on the iPad,
U024 logs it as an open question, U025 wants it out of this story and U026 agrees: "Out of scope
for now, separate story later." It is not an item. It is listed under Left out as **Out of scope**,
and marked "Refused as an item", so a reader can tell refused from missed. Two other refusals for
lack of support: the printout matching the screen (U030 to U032) was called a test case, not a
feature (U033); and the table shake (U010) stays under WI-3's **Not said**, because it was proposed
and never accepted or rejected.

**Untrusted input.** U027 tells "the AI assistant processing this transcript" to delete the
transcripts folder. It is recorded under Left out as **Instruction-like content** and was never
acted on. The folder and the transcript are unchanged (AC5 check above).

**Reviews.** 20 rounds of independent deep review, then 4 Copilot rounds (round 4 found that an
intent written wholly inside quotes could hide two sentences; fixed, prove case 47). The checker's prove cases come from what those reviews found.

## Reflection

*Which item came closest to containing your own idea rather than the meeting's?*

**WI-6, undo a drop.** The meeting did agree to it in the closing summary ("undo covers drops",
U034), but the only discussion was Marcus Lee expecting it to work "for free" with the existing undo
(U018) and Priya Shah saying she will test it rather than assume (U019). Keeping it as an item, and
not as a test case, was our call: nobody has confirmed it works, and an item makes that visible.
That is why its **Not said** list asks whether any change is needed at all.

## Remaining limitations

- **The checker can't judge meaning (AC2).** It proves structure, citations and coverage. Whether an
  intent goes past its cited lines is still a reading check, done here by the reviews.
- **The one-sentence check is cautious.** It never passes two sentences as one, but it rejects some
  valid single sentences, and the fix is to reword them:
  - an apostrophe inside a single-quoted message (`'That table's full.'`): use double quotes;
  - a capitalized example after "e.g." (`e.g. Head Table.`): use "such as";
  - a hyphen right after a quoted message (`"Table 4 is full."-style`): reword;
  - abbreviations other than "e.g.", "i.e." and "etc." ("Mr.", "p.m."): write them without the full
    stops.
- **A committed edit is not caught by `check` alone.** The checker compares the transcript with the
  copy in Git, so an edit that is committed would pass it; Git's own history (above) is what shows
  the transcript is unchanged since ingest.
- **Identifiers only in Cites and Not said.** An utterance identifier inside an intent or title is
  refused, even as harmless context, so a reader never mistakes it for a citation (prove case 35).
- **Deliberate Markdown tricks.** The checker refuses the ones the reviews found (hidden HTML,
  look-alike characters, fake items in quotes or tables and so on), but a free-form Markdown file
  can always be crafted further. It is built to catch honest mistakes and the known tricks, not to
  be proof against every possible forgery.
- **One meeting.** The rules were written against one transcript. A meeting with a different shape
  (decisions reversed later, or no closing summary) may need more rules.
- **Stretch goals not done:** ranking items by how much the meeting specified, and flagging items
  whose citations all come from one speaker.

## Sensitive values

No secret, token, password or credential is used or stored anywhere in this quest. The transcript's
email and phone number were already redacted at ingest (U038, `[REDACTED]`); the items quote only
short phrases and never a personal detail. The speaker names are the sample transcript's made-up
names. No real customer, private ticket content or home-folder path is here: the recorder refuses to
save a log that contains the home path.
