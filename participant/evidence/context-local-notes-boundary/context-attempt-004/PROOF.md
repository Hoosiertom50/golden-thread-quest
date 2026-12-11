# Proof · context-local-notes-boundary

Attempt: `context-attempt-004`

The app numbers attempts per region (this is the fourth Context Library attempt), so the quest page's
`attempt-001` paths are at `context-attempt-004` here.

## What was built

A line between what the sync owns and what the person owns, enforced rather than promised, and proven
with checksums. All data is synthetic: the shop, its work items (SHOP-11 to SHOP-18), people and dates are
made up, and no live system is touched.

- **The layout** (`participant/context/notes/layout.md`): three folders in a workspace. `synced/` is
  written only by the sync, `notes/` only by people, and `archive/` only by the sync, for dated copies
  of the notes of long-missing items. The layout says where to write a note in its first line, and each
  synced file and each notes file starts with a comment saying who owns it.
- **The sync** (`participant/tools/notes-sync.mjs`, Node 22, no packages): reads a tracker export and
  writes `synced/`. It reports new, changed and unchanged items; flags, but never deletes, an item missing
  from the tracker; reports a returned item; reports a conflict when a note quotes a tracker value that
  has since changed; and archives the notes of an item missing 14 days or more.
- **The create-only step** (`participant/tools/notes-new.mjs`): gives a new item its empty notes file.
  It is a separate step because the sync may not write `notes/` at all. It opens each file with "create;
  fail if it exists", so it can never change a note.
- **The recorder** (`participant/tools/notes-boundary-record.sh`): rebuilds a fresh workspace (a copy,
  never real notes, as the safety rules ask), runs five tracker snapshots from 11-02-2026 to 12-07-2026,
  and writes the three logs. Every log ends with RESULT, and the recorder exits non-zero if any check
  fails.

My setup choices: notes in a separate folder, one file per item (the quest's hint: "keep it in a file the
sync never opens"); a small tracker file standing in for Jira; a missing item kept and flagged; conflicts
reported from notes that quote tracker values in a marked form; both stretch goals. When I saw that
criterion 4 needs an empty notes area but the sync may not write `notes/`, I chose a separate
create-only step rather than having no file at all.

## Where the important artifacts are

| What | Path |
|---|---|
| Layout rules | `participant/context/notes/layout.md` |
| Sync run | `participant/evidence/context-local-notes-boundary/context-attempt-004/logs/sync-run.txt` |
| Missing record and conflict | `participant/evidence/context-local-notes-boundary/context-attempt-004/logs/missing-record.txt` |
| Boundary check (stretch goal) | `participant/evidence/context-local-notes-boundary/context-attempt-004/logs/boundary-check.txt` |
| The workspace after the runs | `participant/evidence/context-local-notes-boundary/context-attempt-004/workspace/` |
| Sync, create-only step, recorder | `participant/tools/notes-sync.mjs`, `notes-new.mjs`, `notes-boundary-record.sh` |
| Tracker exports, the person's notes | `participant/context/notes/tracker/`, `participant/context/notes/person-notes/` |

## How to reproduce the behavior

From the repository root (Node 22, nothing to install):

```
bash participant/tools/notes-boundary-record.sh participant/evidence/context-local-notes-boundary/context-attempt-004
```

It rebuilds `workspace/` and the three logs and prints each log's RESULT; exit code 0 only when every
check passes. The exact locked commands are at the top of `notes-sync.mjs` and `notes-new.mjs`, and each
log shows them, with the workspace's full path shortened to `<workspace>`.

## Acceptance criteria and where the evidence is

| # | Criterion | How it is met, and the evidence |
|---|---|---|
| 1 | Synced data and notes in different files the sync never edits | `synced/SHOP-12.md` and `notes/SHOP-12.md` are different files in different folders (`layout.md`, "The three folders"). |
| 2 | A sync never writes to the notes | The sync runs under Node's permission mode, allowed to write only `synced/` and `archive/`; its code sends every write through one guard (except the `--simulate-bug` test switch the boundary check uses); it refuses to run if a folder is a link. `sync-run.txt` step 5 shows the sync did not even create SHOP-18's notes file. `boundary-check.txt` shows a sync with a deliberate bug stopped by the lock (ERR_ACCESS_DENIED, exit code 3), a linked `synced/` refused, and the same bug, run without the lock, overwriting a throwaway note. |
| 3 | Notes byte-identical after a sync that changes data, by checksum | `sync-run.txt` steps 3 to 5: checksums of all 7 notes files before and after the sync that changed SHOP-12's priority and added SHOP-18; 7 of 7 identical. `missing-record.txt` repeats it across three more syncs (8 of 8). |
| 4 | A new record gets an empty notes area | `sync-run.txt` step 6: the create-only step makes `notes/SHOP-18.md` holding only its heading and guide line; a check confirms there is no other text, and that no existing note changed. |
| 5 | A missing record is flagged, not deleted, notes kept | `missing-record.txt` step 2: SHOP-15 vanishes; its synced file stays, marked `Missing from the tracker since 11-16-2026`; its notes file stays, byte-identical. |
| 6 | A conflict is reported, not resolved silently | `missing-record.txt` step 2: the note on SHOP-13 quotes `` `status: In progress` ``, the tracker changes to Done, and the sync reports both values; a check confirms the note still says In progress and the synced file says Done. |
| 7 | Another person can tell where to write a note | `layout.md` opens with "write your notes in `notes/<KEY>.md`", says where the workspace is, and has a step-by-step "Writing a note"; each file's first line says who owns it. |

## How the sync is prevented from touching notes

The quest asks for this explanation. Four layers, each covering a different failure:

1. **Different files** (criterion 1): notes are never inside a file the sync rewrites, so a sync that
   rewrites its files whole, as in the scenario, can't wipe a note.
2. **The lock** (criterion 2): Node's permission mode, given write access only to `synced/` and
   `archive/`. It catches a bug in my code: `boundary-check.txt` runs one on purpose.
3. **The folder and link checks**: the lock checks a path as written and follows links, so a `synced/`
   that links to `notes/` would let a locked write land in a note. The sync refuses to run unless all
   three folders are real folders in the workspace with no links inside them, and it
   writes through temporary files with random names opened "create; fail if it exists". Both link
   cases are in the boundary check.

## Predictions (made before the build)

| Prediction | Result |
|---|---|
| P1: with the lock on, a buggy write to a note is blocked, the sync stops with an error, and the note is unchanged | Right: `boundary-check.txt` step 1, exit code 3, 8 of 8 notes identical. |
| P2: a note quoting an old status gets a conflict report naming the item and both values, with nothing changed | Right: `missing-record.txt` step 2. |
| P3: a returning item has its Missing mark cleared, its synced file updated and its notes untouched | Right: `missing-record.txt` step 4. |

## Stretch goals

- **A check that fails if a sync step opens a notes file for writing:** `boundary-check.txt`. (There is
  no build pipeline in this quest, so "fails the build" is the recorder's exit code, ready to run as a CI
  step.)
  It runs the sync with a deliberate bug that writes a note, under the same lock the real runs use, and
  fails if the note changes or the sync doesn't stop; it also tries a linked `synced/` folder. The
  recorder exits non-zero if any check fails.
- **Archive notes for deleted records:** after 14 days missing, the sync copies the note into
  `archive/SHOP-15-notes-missing-since-11-16-2026.md` with a one-line header; a check confirms the copy
  matches the note exactly and the original is unchanged (`missing-record.txt` step 3).

## What was tested or validated

- **The three logs** (`logs/`): 26 checks, each printing CHECK PASS or CHECK FAIL, and each log ending
  `RESULT: ALL CHECKS PASS`; the recorder exits 0 only when every check passes. The checksum comparisons
  require the same set of notes files with the same checksums (only the create-only step may add files).
- **Independent review before hand-in**: three rounds by separate reviewers, then three Copilot rounds on
  a practice pull request (never merged), until a round found nothing above Low; every finding was
  reproduced before it was fixed. The most serious, now fixed and in the boundary check: Node's lock
  follows links, so a linked `synced/` folder or a linked file could have let a locked write reach a note.

## Reflection

What would a person have to do for the boundary to fail? In my words: **"typing notes into the synced
files instead of the notes folder."** The sync owns those files and rewrites them, so the note is gone
after the next run, silently, which is the scenario's own mistake. None of the code's protections can
stop it, because a person did the writing, not the sync. What defends against it is the layout
(criterion 7): every synced file opens with "Don't edit: the next sync rewrites this file. Your notes go
in notes/<KEY>.md", and `layout.md` opens with where notes go. Other ways it fails are rarer: running
the sync without its lock and with a bug, deleting `notes/` by hand, or swapping a folder for a link
during a run (`layout.md`, "What would break this").

## Remaining limitations

- **The lock is Node's, not the operating system's.** Someone who runs the sync without
  `--permission` loses that layer; the guard in the code and the folder check remain.
  `boundary-check.txt` step 4 shows what the lock adds.
- **The folder and link checks run once, at the start.** Someone swapping a folder for a link while a
  sync runs could get past them; the lock and the guard still apply. `layout.md` names this.
- **Notes on an item missing from the tracker aren't checked for conflicts**: there is no current value
  to compare with. The item is reported as missing instead.
- **The tracker is a file**, not a live system, as the quest allows; a real tracker would need its own
  read-only connection.

## Sensitive values

No secret, token or real work item is here. The shop, the SHOP items, the people (Priya S., Ben T.,
Mara L.) and the dates are invented. The logs print repository- or workspace-relative paths only.
