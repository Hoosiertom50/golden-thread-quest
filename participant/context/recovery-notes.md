# Recovery notes

How `participant/tools/story-pages.py` survives being stopped at any point, and how it resumes
without a half-written page and without redoing finished work. Decided by Tom Carter, 12-07-2026,
for the base-camp-interruption-recovery quest.

The workflow turns each story in a list (the synthetic stories from
`participant/context/rerun/stories.yaml`) into its own Markdown page. Everything it writes is local:
`local-data/story-pages/<name>/`, a folder Git ignores. A page is named by the story's key, its id in
the input (`ST-004.md`), so the same story always lands in the same file. The same story always gives
the same bytes: no dates, labels sorted. Every folder on the way (`local-data`, `story-pages`, `<name>`,
`pages`) must be a real folder, not a link, or the tool stops before doing anything, so it never
writes or deletes outside its own folder.

## How a file is written safely

Every page, and the progress record itself, is written in four steps:

1. Write the whole content to a **temporary file in the same folder**: `pages/.ST-004.md.tmp`. It
   starts with a dot and ends in `.tmp`, so it never looks like a finished page.
2. **Flush it to disk** (`fsync`; on macOS `F_FULLFSYNC`, because a plain `fsync` there can stop at
   the drive's own cache), so the bytes are really written, not just held in memory.
3. **Rename** it to the final name (`pages/ST-004.md`). On the same disk a rename is all or nothing:
   anyone looking sees either the old complete file or the new complete file, never a mixture. **The
   rename is the moment the page becomes real.**
4. **Flush the folder** too, so the rename itself survives a power cut, not just a crash.

So a temporary or partial file is never under a final name. If a run is stopped after step 1 starts
but before step 3, the page exists only as its temporary file (a stop before step 1 leaves nothing of
it at all). The next run says so and removes it ("never under a final name, so it was
never part of the result"); it is never mistaken for a finished page.

If the page already existed (its story changed), a stop before step 3 leaves **the previous complete
page** under the final name, untouched (`replaced.txt`). The new page replaces it only at the rename.

## Where progress is recorded

In `local-data/story-pages/<name>/progress.json`, written the same safe way (temporary file, flush,
rename) **after each page is renamed into place**. It holds:

- `state`: `running` from just before a run's first page (after its checks and the lock), `finished`
  only when it gets to the end;
- `done`: each finished page's key and the SHA-256 of its content;
- when the latest run started (a resume overwrites it) and finished, and the SHA-256 of its input.

For each story, a run compares three things: what the progress record says, what is on disk under the
final name, and what this input would write now.

| Progress record | Page on disk | What the run does |
|---|---|---|
| done, with the same SHA-256 | matches | **SKIPPED**: done in an earlier run |
| not recorded with this content (missing, or an older SHA-256) | already matches what it would write | **RECORDED**: most likely the earlier run stopped after the rename but before the record caught up; recorded as done, not written again |
| anything else | missing, or doesn't match | **WROTE**: written the safe way, then recorded. The run says why: no page under its final name yet; recorded, but missing on disk; this input changed the story; or the page on disk doesn't match |

The second row is Tom's rule, "check, then skip". A page that is whole isn't necessarily the right
one: it could come from an older input. So the run skips it only when its content matches what it
would write now, and it always brings the progress record up to date.

The progress record is never deleted to recover. Only `reset` empties an output folder, by hand; the
recording script never uses it: it refuses to start unless every folder it records into is new. Reset
refuses if the pages folder holds anything not named like a page or a temporary page, or a folder.
Reset checks everything first, then removes the progress record before the pages, so a stopped
reset can't leave a record that claims pages which are gone.

One run at a time: a run holds a lock on `.lock` in the output folder, and a second run started
meanwhile is refused with nothing written. The hold belongs to the running process and ends when it
ends, even when it is killed. The empty `.lock` file stays behind; that is not a held lock, and the
next run takes it normally. `status` says "a run is going now" only while a run really holds it.

## How a person can tell a run was interrupted

- **The next run says so first:** `INTERRUPTED: the last run didn't finish: its progress record says
  4 page(s) done for this input and was never marked finished. Resuming from that record.` "Done" is
  counted against the input: after an input change it says, for example, "10 page(s) recorded, 9 of
  them done for this input".
- **It says if the input changed** since the last run (`INPUT CHANGED`); changed stories are then
  written again, and any page whose key isn't in this input is listed by key and left as it was.
- **It names any leftover temporary file** it removes.
- **Each story says what happened to it:** SKIPPED, RECORDED (with why) or WROTE (with why).
- **The final line** gives the counts and the result checksum.
- **`status`, between runs, shows what is on disk** without changing anything. It compares each page
  with the progress record, not with an input (it reads none), so after the input changes a page can
  show "recorded done, matches" until the next run writes it again. It shows:
  - each page and whether it is recorded and matches;
  - any temporary file, marked `TEMPORARY: not under a final name`;
  - the progress record's state, `running`, which means the last run didn't finish.

## How the result is compared

The **result checksum** is one SHA-256 over every page under its final name: its file name and the
SHA-256 of its content, sorted. It leaves out temporary files, the progress record and the lock, so
it compares only what the run produced. A resumed run's checksum must equal that of a run that was
never interrupted, written into a separate folder from the same input. A `diff -r` of the two folders
must show no difference.

This guarantee holds for **the same input**. If the input changes between the stop and the resume,
the resumed result equals an uninterrupted run of the new input for every story in it; pages left
from stories no longer in the input are left as they were, counted in the result, and named by key in
the output, so they are never counted silently.

## What could still go wrong

- **During the rename:** the rename is all or nothing on one disk, so there is no in-between state to
  find. On a power cut, the folder flush in step 4 is what keeps the rename. Without it, the page could
  come back as missing, or as its old version; the next run would then simply write it again.
- **While writing the progress record:** it is written the safe way too, so an interruption leaves
  the old complete record. In the middle of a run, that old record is one page behind: the page is on
  disk, but not recorded. The next run finds the page whole and matching, and **RECORDs** it instead
  of writing it again (the same state as stop point 3 in `three-points.txt`). At a run's first save
  the old record is the previous run's (marked finished), and at its last save every page is recorded
  but the state is still running; either way the leftover `.progress.json.tmp` or the running state
  makes the next run say INTERRUPTED, and the result is the same. The one exception is the very first
  run in a new folder: a stop during its first save leaves no record at all, so the next run says
  "No progress record yet" and names the leftover temporary file it removes. No page had been written
  yet, so nothing is lost.
- **Still not covered:**
  - a disk that lies about flushing (it says the data is safe while it is still only in its cache);
  - two machines writing to one shared folder (the lock works on one computer);
  - someone hand-editing a page between runs (the next run sees it doesn't match and writes it again).

## How the runs in the evidence were stopped

`--pause-at POINT:N` makes a run wait at an exact point at story N (before the write, before the rename,
or before the progress record) and print its own process number. The recording script then kills that
process, and only that one, with `kill -9`, which gives the program no chance to clean up (exit status
137). The pause only makes the moment exact and repeatable; the kill is real. A kill in the middle of
writing a temporary file leaves an incomplete temporary file, which, like a complete one, is never
under a final name and is removed by the next run.
