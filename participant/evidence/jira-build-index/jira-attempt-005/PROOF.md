# Proof · jira-build-index

Attempt: `jira-attempt-005` (the app numbers attempts across all Jira quests, so the quest's
`attempt-001/...` paths are under `jira-attempt-005/` here).

Decisions by Tom Carter, from his answers to one question at a time; the tools and this page drafted with
Claude (Claude Code), 12-02-2026.

## What was built

- **The generator**, `participant/tools/build-jira-catalog.py`, described for use in
  `participant/skills/jira-build-index/SKILL.md`. It reads every file in
  `participant/context/jira/stories/` and writes `participant/context/jira/catalog.md`; `check` says
  whether the catalog still matches the records, byte for byte; `lookup` finds stories by key, by status
  or by assignee from the catalog, after checking the catalog is current. It reads only local files and
  makes no network request.
- **The catalog**, `participant/context/jira/catalog.md`: a header (generated, never edited by hand; the
  records, not the catalog, are the source of truth; the counts of files, indexed and not indexed;
  stories with a gap; the records' fingerprint), a table of every story (key, title, status, assignee,
  last update, Jira ID, the record it came from), and sections by status, by assignee, gaps, files that
  couldn't be indexed, and the same story in more than one file.
- **The records**: three real stories from Tom's Jira sandbox (project KAN), plus a fourth added during
  the recorded run. KAN-7 was saved in quest 32 (`stories/story-sample.md`); KAN-8 and KAN-9 were made by
  hand for this quest (In Progress and Done, both assigned to Tom) and saved with
  `participant/tools/save-jira-story.py`, a small wrapper that runs quest 32's verified tool unchanged
  but saves each story to `stories/<KEY>.md`.
- **The recording script**, `participant/tools/jira-index-record.sh`, which produced the run log
  (`logs/index-run.txt`, 12-02-2026, 10:29 AM to 10:30 AM).

## Tom's decisions

1. **Real sandbox stories**, not made-up ones: KAN-7 (already saved, with no assignee), KAN-8 and KAN-9
   made by hand, and KAN-10, created in Jira before the run but saved locally only between the run's two
   parts, to show a record being added.
2. **Lookups in the catalog itself**: the main table plus sections by status and by assignee, and a
   lookup command.
3. **List, never drop**: a file that can't be indexed is listed with the reason, and the header's counts
   always add up.
4. **Only `stories/`**: `participant/context/jira/assigned/` holds quest 26's synchronization of a made-up
   practice data set (GTQ-100 to GTQ-202) with its own generated index; it is deliberately left out, and
   the catalog's header says so.
5. **A wrapper, not a change to quest 32's verified tool**, so each story gets its own file.
6. **Assignees as account IDs, exactly as saved**: the records withhold names, so the catalog has none.
   Tom predicted the assignee column would show "something else, because display names are withheld":
   right. KAN-7's empty assignee is the gap of an empty field; the run's step 4b also shows a field
   that's genuinely missing (Tom chose to show both).
7. Tom predicted that a lookup after adding KAN-10, before rebuilding, "will warn that the catalog
   doesn't match the records": right. The run log's step 7 shows "WARNING: catalog.md no longer matches
   the records" and "Lookup by key KAN-10: 0 found in the catalog."

## Where the important artifacts are

| What | Path |
|---|---|
| The generator, as a skill | `participant/skills/jira-build-index/SKILL.md` |
| The generator's code | `participant/tools/build-jira-catalog.py` |
| The catalog | `participant/context/jira/catalog.md` |
| The records | `participant/context/jira/stories/` |
| The run log | `participant/evidence/jira-build-index/jira-attempt-005/logs/index-run.txt` |
| Where KAN-8's and KAN-9's records come from | step 0 of the run log saves both again from Jira ("UNCHANGED", the same SHA-256) |
| The recording script | `participant/tools/jira-index-record.sh` |
| The save wrapper | `participant/tools/save-jira-story.py` |

## How to reproduce the behavior

From the repository root, with no token:

```
.venv/bin/python participant/tools/build-jira-catalog.py build
.venv/bin/python participant/tools/build-jira-catalog.py check
.venv/bin/python participant/tools/build-jira-catalog.py lookup --key KAN-8
```

The whole recorded run: `bash participant/tools/jira-index-record.sh part1`, then create a story in the
sandbox and save it with `save-jira-story.py` (this needs the read-only token loaded in the terminal),
then `bash participant/tools/jira-index-record.sh part2`.

## How the work meets the criteria

The run log is `logs/index-run.txt`, recorded on 12-02-2026 from 10:29 AM to 10:30 AM by
`jira-index-record.sh` (part 1, KAN-10 saved, part 2). Every step stops the run unless it gives the
expected result; the log shows "PART 1 COMPLETE", then steps 7 and 8, ending with check's "MATCHES" and
KAN-10's row in the catalog.

1. **The catalog is generated, never hand-edited.** Step 1 removes catalog.md and builds it: "WRITTEN (no
   earlier file)". The header says "Generated, never edited by hand." Step 6 appends one line by hand;
   `check` answers "DOES NOT MATCH: catalog.md ... differs from what the records give ... Run build; never
   edit catalog.md.", and the next build ("REWRITTEN") restores it, after which `check` says "MATCHES".
2. **Every local record appears once.** Each build and check counts the files in the records folder:
   "Records folder: 3 file(s) = 3 indexed as stories + 0 that could not be indexed." and, after KAN-10,
   "4 file(s) = 4 indexed as stories + 0". In step 4b, with a test copy of KAN-9 and a file that isn't a
   record added, every file is still accounted for ("5 file(s) = 4 indexed as stories + 1 that could not
   be indexed"); the copy repeats KAN-9's key and Jira ID on purpose, and the catalog flags it ("Jira ID
   10018 in KAN-9.md, test-missing-field.md") rather than hiding either file. Both test files are then
   removed.
3. **Lookup by key, status and assignee from the index.** Step 5: "Lookup by key KAN-8: 1 found",
   "Lookup by status "In Progress": 1 found", "Lookup by assignee 712020:4bcf8541-...: 2 found", and
   "Lookup by no assignee (a gap): 1 found" (KAN-7). Each lookup reads the catalog and first confirms "The
   catalog matches the records (checked just now)".
4. **A record with a missing field is listed as a gap.** Step 4b: a copy of KAN-9 with its `updated`
   line removed is listed with "gap: last update (the field is missing)", in the table ("*(gap)*") and
   in the Gaps section. Step 4a shows the other kind, an empty field: KAN-7, whose assignee Jira sends
   empty, appears as "*(gap: no assignee)*". Tom chose to show both.
5. **Two builds from the same records are identical.** Step 1: the SHA-256 after the first build
   and after the second build are both c8fe4702..., "identical: yes"; the second build reports
   "UNCHANGED, already exactly what the records give".
6. **Adding a record changes the index without a hand edit.** KAN-10 is saved between the two parts
   ("stories/KAN-10.md: WRITTEN (no earlier file)"). Step 7, before rebuilding: `check` says "DOES NOT
   MATCH" and the lookup warns and finds nothing. Step 8: `build` says "REWRITTEN", `check` says
   "MATCHES", and "Lookup by key KAN-10: 1 found"; KAN-10's row is in catalog.md. Nobody edited the
   catalog.
7. **The index is not treated as the source of truth.** The catalog's header says "The records are the
   source of truth, not this catalog" and "for anything that matters, open the record." Each row names the
   record it came from and the start of its SHA-256; `check` and every lookup compare the catalog with
   the records before trusting it (step 7's warning), and the skill says to open the record for
   anything that matters.

## How I know every record was indexed

Three things, all in the run log:
- **The counts add up and are checked.** Every build lists every file in the records folder, once,
  either as a story or under "Could not index" with the reason, and prints the total: files = indexed +
  could not index ("4 file(s) = 4 indexed as stories + 0"). Files that aren't records, hidden files,
  links and unreadable files are listed, never skipped silently (step 4b shows one).
- **The catalog is compared with the records byte for byte.** `check` rebuilds the catalog in memory
  from the records and compares it with catalog.md: "MATCHES: catalog.md is exactly what the records
  give, byte for byte". A record added (step 7), changed, or a hand edit (step 6) shows as DOES NOT
  MATCH; the header's fingerprint covers every file in the folder.
- **Each row points back to its record.** The table names each record file and the first 12 characters
  of its SHA-256, so a reader can confirm a row against its record; the four rows here are KAN-7
  (story-sample.md), KAN-8, KAN-9 and KAN-10, the four files in the folder.

What this doesn't prove: that the records themselves are current with Jira. A story changed in Jira
but not saved again is out of date in its record and in the catalog alike (see the reflection).

## Remaining limitations

- The catalog is only as current as the last save of each record: a story changed in Jira but not
  re-saved is out of date in both the record and the catalog, and nothing local can tell.
- Assignees are account IDs: readable to a machine, not to a person.
- The catalog reads each record's front matter, not the copy of Jira's answer kept below it in the same
  file; quest 32's tool writes both from the same answer, and its own check compares them, but a record
  edited by hand so the two disagree would be indexed from the front matter.
- Lookups find stories by their values; a story whose key, status or assignee is a gap is reached
  through the Gaps section (or `--assignee none` for an empty assignee), not by a lookup on that field.
- Stretch goals not done: a text search over titles, and showing the index age (a build time in the
  catalog would also break identical rebuilds; the records' fingerprint in the header is the stand-in).

## The reflection: what would make the index disagree with the records without anyone noticing?

Tom: "Someone could edit a record and never rebuild the catalog." The catalog would then show the old
values while looking authoritative. Here that can't stay unnoticed for long: `check` and every `lookup`
first rebuild the catalog in memory and compare, so a record changed or added since the last build shows
as "DOES NOT MATCH" or a warning before any answer. The case nothing local can catch is one step earlier:
the story changes in Jira and nobody saves it again, so the record and the catalog are both out of date
and still agree with each other. Only saving the story from Jira again brings that to light.

## Sensitive values

No token, password or e-mail address is in the records, the catalog, the log or this page, and no
person's name either, except the participant's own (Tom Carter, Tom) on this page and in the skill, and
the sandbox project's name, "Tom-sandbox-quest", which the records keep (Tom's decision in quest 32): the
records withhold names, e-mails, avatars and time zones (quest 32's tool), the site name and cloud ID
appear only as placeholders, and the catalog shows assignees as opaque account IDs. Jira's times are kept
exactly, so their UTC offset (-05:00) shows the time zone in general terms, as in quest 32's record. The
generator makes no network request.

## Reviews

Start times are from the Claude Code session.

| Round | Started | Reviewers | Result |
|---|---|---|---|
| 1 | 12-02-2026 9:30 AM | breaker, secrets, grader | fixed: a file name could add a forged row; check compared decoded text, not bytes; keys with an underscore treated as gaps; writes through hard links; KAN-7's empty assignee isn't a missing field (Tom: also show a genuinely missing one in the run); the run script could pass with no catalog or without KAN-10 saved; a claim about names on this page; Lows: invisible characters in values, a size cap, file names shown safely, the log's redaction statement, a key-vs-file-name check; secrets: nothing |
| 2 | 12-02-2026 9:34 AM | breaker, grader and secrets | fixed: the run script could record steps 7 and 8 without showing them (every step now stops unless it gives the expected result), a rerun of part1 or part2 could spoil the KAN-10 step (now refused); statuses differing only in spaces grouped apart; Lows: an invalid assignee shown as no assignee, a hidden file's reason, a stale lookup exiting 0, the test files' cleanup, a claim written before the run, the stretch goals; secrets: nothing |
| 3 | 12-02-2026 9:40 AM | breaker, grader and secrets | fixed: invisible characters outside the control and format categories (variation selectors, fillers) and statuses in another Unicode form or letter case grouped apart; an assignee that isn't text labelled as no assignee; Lows: the run stops if two builds differ, part2 needs part1 to have finished, the log may not be a link, UTC offsets with seconds, two claims in this page; secrets: nothing |
| 4 | 12-02-2026 9:43 AM | breaker, grader and secrets | fixed: a blank-looking character (U+2800) still passed as a value (characters named BLANK, FILLER or INVISIBLE are now gaps too); Lows: the step-7 lookup now must warn and find nothing, the header's gap wording, the skill's description of normalizing and grouping, two limitations; grader and secrets: no High or Medium |
| 5 | 12-02-2026 9:45 AM | breaker, grader and secrets | no High or Medium; Lows fixed: lookups accept a lowercase key and an assignee ID with spaces around it, refuse anything else that isn't an account ID, and the run script finds the assignee ID in the catalog whatever its form; a sentence about names on this page |

Copilot (GitHub's reviewer) then reviewed a copy of these files on a practice pull request:

| Copilot round | Started | Result |
|---|---|---|
| 1 | 12-02-2026 9:47 AM | fixed: (High) a crafted file name could write a fake "part 1 complete" line into the run log; (High) the run script's own writes didn't check for linked folders above them or a hard-linked log; (High) the catalog could be removed through a linked folder; a missing assignee field shown as "no assignee"; a file name that isn't UTF-8 could stop every command; a special file in place of the catalog or log could make a command wait forever; a damaged catalog row could crash a lookup |
| 2 | 12-02-2026 9:58 AM | all eight round-1 issues confirmed resolved; fixed: (High) two builds at once shared one temporary file (each build now writes its own; tested with 20 at once); a broken record's bytes weren't in the fingerprint; the run script could take a status for the assignee ID; the save wrapper's --help and --log messages |
| 3 | 12-02-2026 10:06 AM | no open issues; the shared-temporary-file fix confirmed; it also noted two issues in code it hadn't flagged before, both fixed: (rated High) a record swapped between the folder listing and the read could make a command wait or pass the size limit (the opened file is now checked and read no further than the limit); a file name with underscores shown as emphasis |
