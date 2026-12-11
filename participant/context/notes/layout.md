# Where synced work items and your notes live

**Short version: write your notes in `notes/<KEY>.md`, for example `notes/SHOP-12.md`. Never edit anything
in `synced/`; the next sync rewrites it.**

All three folders below sit in the **workspace**: the folder the sync is given with `--workspace`, for
example `my-work/`, so your note on SHOP-12 goes in `my-work/notes/SHOP-12.md`. For this quest, the
demonstration workspace is `participant/evidence/context-local-notes-boundary/context-attempt-004/workspace/`:
a **throwaway copy** that `participant/tools/notes-boundary-record.sh` deletes and rebuilds on every run,
so never keep real notes there. This folder (`participant/context/notes/`) holds these rules, the
tracker exports (`tracker/`) and the notes a person wrote for the demonstration (`person-notes/`).

A sync copies work items from the tracker into local files. Your own notes on those items (questions,
test ideas, findings) must survive every sync, even when the tracker changes or drops an item. So the two
live in different folders, and only one side may write each.

## The three folders

| Folder | What is in it | Who writes it | What a sync does to it |
|---|---|---|---|
| `synced/` | One file per work item, `synced/SHOP-12.md`: the tracker's fields (title, status, assignee, priority, updated) and whether the item is still in the tracker. | **Only the sync.** | Rewrites a file when its item changes; adds a file for a new item; marks a file `Missing from the tracker since MM-DD-YYYY` when its item vanishes. Never deletes a file. |
| `notes/` | One file per work item, `notes/SHOP-12.md`: your notes. | **Only people** (and the create-only step below, which makes a new, empty file and nothing else). | **Nothing.** The sync reads notes to find conflicts and never opens one for writing. |
| `archive/` | Dated copies of the notes of items that have been missing from the tracker for 14 days or more. | **Only the sync.** | Adds a copy once; never changes or removes the original in `notes/`. |

Each synced file starts with a comment that names its notes file, and each notes file starts with a
comment saying the sync never writes it, so you can tell which is which from inside either file.

## Writing a note

1. Open `notes/<KEY>.md` (for SHOP-12, `notes/SHOP-12.md`). A new item already has one, holding only a
   heading and a one-line guide: that is its empty notes area.
2. Write below the guide line, in any form. Dating each entry (MM-DD-YYYY) helps the next reader.
3. If your note depends on a value from the tracker, quote it in backticks with the field name, for example
   `` `status: In progress` ``. Then, when the tracker changes that field, the next sync reports a
   **conflict**: it names the item, the field, your quoted value and the tracker's new value. It changes
   neither your note nor the synced file; you decide what the change means for your note.

## What a sync may and may not do

| A sync may | A sync may not |
|---|---|
| Read the tracker export. | Write, rename, move or delete anything in `notes/`. |
| Write files in `synced/` and `archive/`. | Delete a synced file, even for an item the tracker dropped. |
| Read `notes/` to find quoted values that no longer match, and to copy a long-missing item's note into `archive/`. | Change a note to agree with the tracker, or the tracker to agree with a note. |

How this is enforced, not just promised:

1. **The sync runs locked.** It is started with Node's permission mode, allowing writes only in `synced/`
   and `archive/`. A write anywhere else, `notes/` included, is refused by the runtime and the sync stops
   with exit code 3. Node's lock checks a path as written and follows links, so the sync first refuses to
   run (exit code 2) if `synced/`, `notes/` or `archive/` is a link or isn't a real folder in the
   workspace, or if anything inside `synced/` or `archive/` is a link: otherwise a `synced/` that links to
   `notes/` would let a locked write land in a note. Its temporary files get random names and are opened
   "create; fail if it exists", so they can't follow a link either. (The exact command is at the top of `participant/tools/notes-sync.mjs`.)
2. **Every write in the sync's code goes through one guard** that refuses a path outside those two folders.
   The one exception is a test switch, `--simulate-bug`, that writes a note directly on purpose so the
   boundary check (4) can prove the lock in (1) catches such a bug.
3. **New notes files come from a separate create-only step** (`participant/tools/notes-new.mjs`), locked to
   `notes/` and opening each file with "create; fail if it exists", so it can't change an existing note.
4. **A boundary check** runs a sync with a deliberate bug that tries to overwrite a note, and fails if the
   note changed or the sync didn't stop.

## When an item disappears from the tracker, or comes back

- **Disappears:** its synced file stays, marked `Missing from the tracker since <date>` with its last known
  fields; its notes stay exactly as they are; the sync report lists it.
- **Missing 14 days or more:** the sync copies its notes into `archive/<KEY>-notes-missing-since-<date>.md`
  once, with a header saying when and why. The original in `notes/` stays.
- **Comes back:** the Missing mark is cleared, the synced file is updated from the tracker, the notes are
  untouched, and the report lists it as returned.

## What would break this

The boundary holds only while people keep to it. It fails if someone types notes into a `synced/` file (the
next sync overwrites them), runs the sync without its lock and with a bug that writes notes, deletes
`notes/` by hand, or swaps a folder for a link while a sync is running (the folder check runs once, at
the start). The sync refuses to run if `synced/` or `archive/`, or anything in them, is a link. Keep a backup of `notes/` that is newer than your notes.
