# Proof · base-camp-interruption-recovery

Attempt: `base-attempt-007`

Decisions by Tom Carter; the tool and wording were drafted with Claude (Claude Code) on 12-07-2026.
The workflow is a local sandbox: it turns 10 made-up stories (a sample café app, the same ones as the
safe-rerun quest) into one Markdown page per story, in a folder Git ignores
(`local-data/story-pages/`). Nothing is sent over the network and no credential is used. The app
named this attempt's folder `base-attempt-007` (the brief's example says `attempt-001`). All log line
numbers below refer to the logs Tom recorded from 1:20 to 1:21 PM on 12-07-2026 with the tool at
version 1.1.0.

## What was built

- **A resumable page writer**, `participant/tools/story-pages.py`. For each story it writes
  `pages/ST-004.md` safely: to a temporary file in the same folder (`.ST-004.md.tmp`), flushed to
  disk, then renamed to its final name, then the folder is flushed. After each page it updates a
  **progress record** (`progress.json`, written the same way) with the page's key and SHA-256, and
  whether the run has finished. On the next run, for each story:
  - **SKIPPED** if the progress record says it is done and the page on disk matches;
  - **RECORDED** if the page is already whole and matching but not yet recorded (the run stopped
    between the rename and the record);
  - **WROTE** otherwise, with the reason.

  A run that finds the last run unfinished says **INTERRUPTED** first, and names and removes any
  leftover temporary file. A **lock** stops two runs overlapping. Every run ends with a `RESULT:`
  line and a result checksum.
- **The recovery notes**, `participant/context/recovery-notes.md`: how a file is written safely,
  where progress is recorded, how a person can tell a run was interrupted, how the result is
  compared, what could still go wrong, and how the runs in the evidence were stopped.
- **A recording script**, `participant/tools/pages-record.sh`. A person runs it to write all five
  logs. It stops unless each step shows exactly what it should.

## Where the important artifacts are

| What | Path |
|---|---|
| Interrupted run (required) | `participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs/interrupted.txt` |
| Resumed run, compared with an uninterrupted one (required) | `participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs/resumed.txt` |
| Recovery notes (required) | `participant/context/recovery-notes.md` |
| A page being replaced, killed before the rename | `participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs/replaced.txt` |
| Stretch: three stop points | `participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs/three-points.txt` |
| Stretch: the lock | `participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs/lock.txt` |
| The tool | `participant/tools/story-pages.py` |
| The recording script | `participant/tools/pages-record.sh` |
| The inputs | `participant/context/rerun/stories.yaml`, `stories-changed.yaml` (only ST-004 differs) |

Each log ends with `RUN COMPLETE`, which means the recording of that log finished, not the run it
shows. In `replaced.txt`, the folder named `changed` first gets the original stories (line 6); the
name refers to the second step, the changed stories.

## How to reproduce the behavior

From the repository root (Python virtual environment with PyYAML, as for earlier quests), with no
`local-data/story-pages/` folder yet (the script refuses to record into folders that already exist):

```bash
bash participant/tools/pages-record.sh
```

It takes about 25 seconds and needs no token or network. **It writes its five logs into this
attempt's `logs/` folder, replacing the ones handed in** (times and process numbers will differ), so
copy them first to keep them, or use the single steps below, which write no log. Single steps:

```bash
.venv/bin/python participant/tools/story-pages.py run participant/context/rerun/stories.yaml --pause-at before-rename:5
.venv/bin/python participant/tools/story-pages.py status
.venv/bin/python participant/tools/story-pages.py run participant/context/rerun/stories.yaml
.venv/bin/python participant/tools/story-pages.py checksum
```

(The first command waits at the stop point; stop it from another terminal with `kill -9` and the
process number it prints.)

## How the run was stopped

With a **real kill of the run's own process**, never a simulated one.

1. The script starts the run in the background with `--pause-at POINT:N`. The run works normally up
   to that exact point at story N, prints `PAUSED at … process NNNNN is waiting to be stopped`, and
   waits.
2. The script checks that the printed process number is the one it started itself (`$!`), then
   kills it with `kill -9`. That signal can't be caught, so the program gets no chance to tidy up,
   finish a write, or update its record: for the program, the same as a crash or a power cut.
3. The script checks that the exit status was 137 (killed by signal 9), and stops if it wasn't.

The pause only makes the moment exact and repeatable; the stop itself is real. In `interrupted.txt`
the run pauses at line 15 (`process 34451`) and line 16 shows `kill -9 34451 … exit status 137`.
While waiting for the PAUSED line, the script also checks that the process is still running and is
a story-pages run. The run it kills is its own child and hasn't ended, so its process number can't
have been given to any other process before the kill.

## How the work meets the criteria

1. **An interruption leaves the previous complete file or the new complete file.** `replaced.txt`
   tests the hard case, a page that already exists being replaced:
   - a complete run writes all 10 pages; ST-004.md's SHA-256 is `a4e82a88…` (lines 26–27);
   - a run with ST-004 changed is killed after the new version's temporary file is complete, before
     the rename (lines 40–41);
   - ST-004.md still has the same SHA-256, `a4e82a88…` (lines 73–75): the previous complete page.
     The new version exists only as `.ST-004.md.tmp`, 138 bytes (line 59);
   - the resume writes the new version (line 89). The new page replaced the old one only at the
     rename.

   For a new page, `interrupted.txt` shows the other outcome: no page under the final name at all.
2. **A temporary or partial file is never left under the final name.** In `interrupted.txt`, after
   the kill before story 5's rename:
   - the listing (lines 19–24) and `status` (line 29) show `.ST-005.md.tmp`, marked
     `TEMPORARY: not under a final name`, and no `ST-005.md`;
   - ST-001.md to ST-004.md are each whole and recorded (`status`, lines 30–33).

   The same holds at the other stop points: before a rename only the temporary file exists
   (`three-points.txt` line 77, `replaced.txt` line 59); before a write nothing of that page exists
   yet (`three-points.txt` lines 17–19); before the record the page is already whole under its final
   name (`three-points.txt` line 146).
   The next run names and removes the leftover temporary file (`resumed.txt` line 10).
3. **Progress is recorded durably as each item finishes.** The progress record is saved the safe way
   (temporary file, flush, rename, flush the folder) right after each page is renamed into place.
   `interrupted.txt` lines 37–48 show the record the killed run left: exactly the 4 finished pages,
   each with its SHA-256, and `"state": "running"`. Stop point 3 shows the record and the page being
   one step apart: killed after ST-008's rename but before its record, `status` shows ST-008 as
   `whole page, not recorded yet` (`three-points.txt` line 146).
4. **A resumed run skips finished items and completes the rest.** `resumed.txt` resumes the same
   folder the killed run used (`main` is the default output folder; line 8 names it): ST-001 to ST-004
   are SKIPPED (lines 12–15), ST-005 to ST-010 are WROTE (lines 16–21), and line 24 reads
   `wrote 6, recorded 0, skipped 4`. At the three stop points the counts (wrote/recorded/skipped)
   are 8/0/2, 5/0/5 and 2/1/7 (`three-points.txt` lines 47, 105 and 168), each matching where the run stopped. ST-008 is
   RECORDED, not written again (line 163).
5. **The resumed result equals an uninterrupted run's result.** In `resumed.txt`, an uninterrupted
   run writes the same stories into a separate, new folder (`clean`, lines 42–61). Then:
   - the **result checksums are identical**, `470c9bb4682c…` (lines 63–66);
   - **`diff -r` of the two page folders shows no differences** (lines 67–68).

   The result checksum is one SHA-256 over every page under its final name: the file name and the
   SHA-256 of its content, sorted. It leaves out temporary files, the progress record and the lock,
   so it compares only what the runs produced. Pages contain no dates or run details, so the same
   story always gives the same bytes. After each of the three stop points, the resumed result
   checksum matches this uninterrupted run's (`three-points.txt` lines 49, 107 and 170). For the
   changed stories, `replaced.txt` lines 121–126 compare with their own uninterrupted run, by checksum
   (`7819fb4495ef…`) and `diff -r`.
6. **A person can tell from the output that a run was interrupted and how it recovered.** The
   resumed run's output says, in order:
   - `INTERRUPTED: the last run didn't finish: its progress record says 4 page(s) done for this
     input and was never marked finished. Resuming from that record.` (`resumed.txt` line 9);
   - which leftover temporary file it removed, and why that is safe (line 10);
   - for every story, SKIPPED, RECORDED or WROTE, with the reason (lines 12–21);
   - the counts and result checksum (line 24).

   Between runs, `status` shows the same without changing anything (`interrupted.txt` lines 26–34:
   `state running … (the last run didn't finish)`). If the input changed in between, the run says
   `INPUT CHANGED` (`replaced.txt` line 35) and counts "done" against the new input (line 83:
   `10 page(s) recorded, 9 of them done for this input`).

**Safety constraints:**
- **Only the sandbox workflow's own run is interrupted.** Every kill is of the process the script
  started itself, checked against the number the run printed, while that run is paused and still
  running (see "How the run was stopped").
- **No crash is simulated by killing an unrelated process.**
- **Nothing recovers by deleting the progress record.** The resume in `resumed.txt` starts from
  exactly the record the killed run left. The second line of every log says every output folder is
  new: the script checks this before it starts and never resets anything. The only files ever
  removed are leftover temporary files, each named in the output.
- The tool writes only under `local-data/story-pages/<name>/`. It refuses if any folder on the way is
  a link, and it prints story keys only, never a title or description.

## Stretch goals

- **Interrupted at three different points, each recovering** (`three-points.txt`):

  | Stop point | Killed | What the kill left | Resume | Result |
  |---|---|---|---|---|
  | before the write, story 3 | lines 14–15 | 2 pages, recorded (line 26) | wrote 8, skipped 2 (line 47) | same as uninterrupted (line 49) |
  | before the rename, story 6 | lines 63–64 | 5 pages, and `.ST-006.md.tmp` (line 77) | wrote 5, skipped 5 (line 105) | same (line 107) |
  | before the progress record, story 8 | lines 123–124 | ST-008 whole, not recorded (line 146) | wrote 2, **recorded 1**, skipped 7 (line 168) | same (line 170) |

  Each resume also says INTERRUPTED (lines 33, 90 and 154).
- **A lock so two runs can't overlap** (`lock.txt`):
  - a first run is left waiting at story 2 (line 12);
  - a second run on the same output is refused: `another run is writing to this output … (one run
    at a time)`, with nothing written (lines 17–18);
  - the first run is then killed (line 20); the next run says INTERRUPTED (line 26) and resumes it
    to the same result checksum as the uninterrupted run in `resumed.txt`, `470c9bb4682c` (lines
    39–40).

  The lock belongs to the running process, so it ends when the process ends, even when it's killed.
  The empty `.lock` file left behind doesn't block the next run (lines 22–40 run normally).

## Reflection: what could still go wrong if the interruption came during the rename, or while writing the progress record?

In Tom's words:
- **During the rename:** either the old page or the new one, never half.
- **While writing the progress record:** the progress record would be one page behind.

More on the progress-record half: the record is itself written the safe way, so a stop while
writing it leaves the old complete record, never a broken one. That old record is one page behind:
the page is on disk under its final name, but not recorded. The next run finds the page whole and
matching what it would write, and RECORDs it instead of writing it again. Stop point 3 shows exactly
this state (`three-points.txt` lines 146 and 163).

More on the rename half (Claude's addition): a rename on one disk is all or nothing, so there is no
moment when a reader could see half of the old page and half of the new one. What a rename can't promise on
its own is surviving a **power cut**, as opposed to a crash: the rename could still be only in
memory. That is why the folder is flushed after every rename (on macOS with `F_FULLFSYNC`). Even if
it were lost, the next run would find the old page or no page, and write it again. The worst case is
redoing one page, never a half page or a duplicate.

What could still go wrong is a disk that says it has saved data that is still only in its cache, or
two computers writing to one shared folder (the lock works on one computer). `recovery-notes.md`
lines 101–119 cover this.

## What was tested or validated

These checks were run during review; their output is not part of this attempt's logs. Only the five
logs above are evidence.

- **Six deep review rounds** with two independent reviewers each (one on the code, one grading the
  evidence as a skeptical reviewer would), each working in its own copy and reproducing every
  finding before it was fixed. The reviewers were independent Claude reviewer agents, not people.
  Then **one Copilot review round** on a practice pull request: it found nothing that would affect
  these criteria (its points are covered under Remaining limitations).
- **Kills at random moments, not just at the pause points** (not in these logs). The reviewer agents
  killed unpaused runs with
  `kill -9` at random times (5, 40 and 60 runs in different rounds), including partway through
  writing a temporary file and during a progress save. Every resume finished on the uninterrupted
  result `470c9bb4682c`, and no partial page was ever found under a final name. One reviewer also
  killed a run at every stop point of every story (30 cases): all 30 matched.
- **What the reviews caught and fixed** (all before these logs were recorded):
  - a link in place of the output or pages folder could make the tool write or delete outside its
    own folder: it now refuses before doing anything;
  - on a disk that ignores letter case (the macOS default), a file named `st-001.md` would keep its
    lowercase name after the rename: the run now refuses before writing;
  - after an input change, "done" was overstated: it is now counted against the input;
  - reset now checks everything first and removes the progress record before the pages;
  - the recording script's checks were tightened so none can pass for the wrong reason, and it
    never kills a process number that has been reused.
- **The app's own scan and proof checks** (`local-data/pre-submit-check.py`) were run before marking
  the evidence ready and reported "app gates: clear".

## Remaining limitations

- **No log shows a kill partway through writing a file.** Every logged kill is at a pause point, so
  the temporary file there is complete. A kill mid-write leaves an incomplete temporary file instead,
  which is equally never under a final name and is removed the same way. This is not shown in these
  logs; the reviewer agents' random-moment kills during development (above) found no partial page.
- **A few rare stop moments resume correctly but don't say INTERRUPTED:**
  - a stop during the very first progress save in a brand-new folder: the next run says "No
    progress record yet" and names the leftover temporary file it removes (no page had been
    written);
  - a stop right after the final "finished" save: all the work was done, so the next run skips all
    10.
- **The same input is assumed.** If the input changes between the stop and the resume, the result
  equals an uninterrupted run of the *new* input; the run says `INPUT CHANGED` and names any pages
  whose story is no longer in the input.
- **The recording script's clean-up kill trusts a process number.** If the script itself stops early
  while a run is paused, its exit trap kills that run, after checking it is still running and is a
  story-pages run. If that run had already ended and another story-pages run had taken its process
  number within that fraction of a second, the wrong run would be stopped. Every kill in the logs is
  the deliberate one, made while the script's own run is paused and verified.
- **Power cuts are covered less fully than crashes.** When a run RECORDs a page an earlier run had
  already renamed into place, it doesn't flush the pages folder again first, so after a power cut
  (not a crash) that page could be lost; the next run would then simply write it again.
- **One computer only.** The lock works on this machine; two machines writing to one shared folder
  would need a shared lock.
- **A disk that lies about flushing** (reports data saved while it is still in its own cache) can
  still lose the last rename after a power cut. The next run would then redo that one page.

## Sensitive values

No secret, token, password, customer name or private ticket content is in this attempt. The stories
are synthetic, nothing is sent over the network, and no credential is used or needed. The logs hold
only repository-relative paths, story keys, SHA-256 checksums, times and process numbers, with no
home folder path and no site name. The tool never prints a story's title or description.
