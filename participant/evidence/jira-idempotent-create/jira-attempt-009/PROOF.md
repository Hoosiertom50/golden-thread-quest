# Proof · jira-idempotent-create

Attempt: `jira-attempt-009` (the app numbers attempts across all Jira quests, so the quest's
`attempt-001/...` paths are under `jira-attempt-009/` here).

Decisions by Tom Carter, from his answers to one question at a time; the tools and this page drafted with
Claude (Claude Code), 12-08-2026. Criteria are cited as **AC1** to **AC9**, in the quest's order.

## What was built

- **`participant/tools/idempotent-create.py`** (version 1.0.0), two commands. It imports the
  jira-create-story quest's `create-jira-story.py` (and, through it, the jira-create-story-preview and
  jira-read-story quests' tools) as a library, **unchanged**:
  - `preview <draft>`: the sandbox allowlist first, before any request; a snapshot of KAN; Jira's
    required fields; the "Create issues" permission check; the duplicate check (the local result record,
    a search for the key label, and the same title ignoring case and spacing); the exact payload with the
    key label added, its SHA-256, the **preview fingerprint** and its first 8 characters as the
    **confirmation code**; a second snapshot to show Jira unchanged. GET requests only.
  - `create <draft>`: one run at a time (a lock on the state folder), then three rules in order:
    1. **The draft id is already recorded** → read the story back by identifier, check the key label
       is still on it, search the label (exactly one?), compare with the draft. Nothing is sent.
    2. **A pending note, or a sent note without a result row** → an earlier create's outcome is unknown:
       search for the key label (up to 4 times, 10 s apart, because Jira's search lags; with a sent note,
       read the story back by the identifier it names instead), read back by identifier, record it.
       Nothing is sent.
    3. **Otherwise** → the preview record (unedited, at most 5 minutes old), the payload rebuilt and
       compared with the preview, the key label searched once more, the person types the code, the
       **pending note** is written and flushed to disk, the preview is used up, then **one POST** with a
       separate write token. Then the key and identifier are recorded, the story is read back and
       compared field for field.
- **`participant/tools/idempotent-record.sh`**: run by Tom in his own terminal to record the four logs.
  It refuses to run under an agent, without a terminal, or if any log, result record or state file for
  DR-001 or DR-002 already exists. Each step stops the run unless the tool prints the expected result.
- **`participant/context/jira/idempotent/design.md`**: the design (the required `idempotency-design`
  proof).
- **Drafts** in `participant/context/jira/idempotent/drafts/`: `DR-001.md` (interrupted), `DR-002.md`
  (clean), `DR-002-changed.md` (same id, changed description) and `DR-090-demo.md` (project DEMO).

## Choices (Tom's)

1. **The key** is the draft's own id, stored on the story as the label `gtq-key-DR-NNN` (sent in the
   same POST, so the story is never without it) and locally as the result record's row.
2. **The interruption** is a real `kill -9` of the running tool. It lands at a test pause built into the
   tool (`--pause-at after-create`), right after Jira answered 201 and before anything was recorded, so
   the kill hits exactly the dangerous moment.
3. **When the key search finds nothing just after a create:** retry the search (Jira lags), then stop.
   Never create on "not found" while a create's outcome is unknown.
4. **Who writes:** the tool, only in Tom's terminal, with a **new write token** (named "gtq quest 42 write":
   Jira work items read and write, 7-day expiry, revoked once this quest is verified), and only after
   Tom types the code. Claude built and tested it against a fake Jira and never ran it with a real
   token.
5. **Two stories:** DR-001 interrupted, DR-002 clean. The stretch goal: Tom edits DR-002's title in
   the browser.
6. **A new focused tool** with its own preview, and a preview that expires after **5 minutes**.

## Where the important artifacts are

| Quest proof | Path |
| --- | --- |
| idempotency-design | `participant/context/jira/idempotent/design.md` |
| interrupted-run | `participant/evidence/jira-idempotent-create/jira-attempt-009/logs/interrupted-run.txt` |
| idempotent-create-preview | `participant/evidence/jira-idempotent-create/jira-attempt-009/logs/preview.txt` |
| idempotent-create-confirmation | `participant/evidence/jira-idempotent-create/jira-attempt-009/logs/confirmation.txt` |
| idempotent-create-result | `participant/context/jira/results/idempotent-create.md` |
| idempotent-create-rerun | `participant/evidence/jira-idempotent-create/jira-attempt-009/logs/rerun.txt` |
| proof-narrative | this file |

The local state the logs refer to (the sent notes and used-up previews) is in
`participant/context/jira/idempotent/state/`.

## Results, by acceptance criterion

All runs were against the real sandbox (project KAN) on 12-08-2026, 10:54 to 11:02 AM, recorded by
`idempotent-record.sh` in Tom's terminal. The logs overlap in time: `interrupted-run.txt` (10:55 AM) ran
while `confirmation.txt` waited out its 5-minute expiry, as `confirmation.txt:99–100` notes.

KAN had 15 items (newest KAN-15) before. After the interrupted create it had 16 (newest KAN-16,
`confirmation.txt:120`), so the killed run made exactly one story. After the approved create Tom
checked the board himself: **only KAN-16 and KAN-17 are new** (his check; no log takes a final snapshot).

- **AC1 (a stable key stored on the item).** Each payload carries the label `gtq-key-DR-NNN`
  (`preview.txt:39–42`), and every read-back confirms it is on the story: "key label gtq-key-DR-001 still
  on it" (`interrupted-run.txt:94`), the same for DR-002 (`confirmation.txt:187`).
- **AC2 (after an interruption the rerun searches for the key first).** Tom typed the code, the pending
  note was written, Jira answered 201, and the run was killed with `kill -9` before recording anything
  (`interrupted-run.txt:72–76`, exit status 137). It left a pending note and **no result record**
  (lines 78–81). The rerun's first step was the key search (lines 90–93).
- **AC3 (found by the key, recorded, not created again).** Search 1 found nothing (Jira's search lag,
  seen live); the tool waited 10 s and search 2 found KAN-16. It read KAN-16 back by identifier 10057,
  compared it field for field with what was sent (all the same), and recorded it: "RESULT: no duplicate;
  DR-001 found by its key as KAN-16 and recorded; nothing sent" (`interrupted-run.txt:91–106`). The
  result record says how: "found by its key after an interrupted create".
- **AC4 (preview first, nothing written before confirmation).** `preview.txt` shows the site (masked,
  with its fingerprint, line 8), project KAN, the exact payload byte for byte and its SHA-256 (lines
  18–50), the code (line 53), "Every request was a GET" (line 58), and before and after snapshots with
  the same hash: "Jira unchanged" (lines 9, 55–56).
- **AC5 (permission and duplicate checks recorded).** "'Create issues' in KAN: yes" (`preview.txt:11`).
  The duplicate check: local record, key-label search and same title, all none (lines 12–15). The
  permission check runs with the read-only token; the write uses the separate write token of the **same
  account**, so the answer applies to the identity that writes (design.md explains the two tokens).
- **AC6 (sandbox allowlist).** Every run checks the allowlist before any request (`preview.txt:6`).
  Project DEMO was refused with **no request made** (`confirmation.txt:95–96`).
- **AC7 (confirmation tied to the fingerprint, refused, expires).** Four refusals, nothing sent:
  1. no code typed (`confirmation.txt:75–76`);
  2. a changed draft with the same id: the rebuilt payload's SHA-256 differs from the preview's
     (`confirmation.txt:87–88`);
  3. project DEMO (`confirmation.txt:95–96`);
  4. a preview 5 min 11 s old, past the 5-minute limit (`confirmation.txt:109–110`). The script really
     waited; no clock was faked.

  Then a new preview gave code `3e6248f4` (`confirmation.txt:164`) and Tom typed it in the same terminal
  (the prompt and what is typed go to the screen only, `confirmation.txt:2–3`),
  in the same run as the write: "Tom Carter typed code 3e6248f4 28 s after the preview"
  (`confirmation.txt:183`). One write: "Writes made: 1 (POST …)" (line 196). A code is also **used up**
  once a create is sent (the preview becomes `*.preview-used.json`).
- **AC8 (result record).** `results/idempotent-create.md` has one row per draft id: key label, key
  (KAN-16, KAN-17), identifier (10057, 10058), project KAN, the site fingerprint, Jira's created time,
  the time recorded, the confirmer ("Tom Carter typed code …"), the payload SHA-256 and how it was
  recorded.
- **AC9 (the approved workflow again: no duplicate).** `rerun.txt` runs create for DR-002 and DR-001:
  each reads the result record, reads the story back by identifier, compares it with the draft and
  sends nothing (lines 4–40). For DR-001 the key search confirms exactly one (line 30). For DR-002 the
  key search in that run was inconclusive (Jira's lag, see below); the stretch run confirms exactly one
  (line 52). The limit where Jira can't prevent a repeat is stated below and in
  `design.md`.

**About `rerun.txt:11`:** the DR-002 rerun came 1 s after the create, and its label search said "none
(Jira's search may still lag)". The story was still found by the identifier in the result record, and
nothing was sent. Two minutes later the stretch run's search found it: "KAN-17 (exactly one: no
duplicate)" (line 52). Jira's search lagged in both live runs, which is why the tool never treats "not
found" as "not created".

## What happens if the search for the key itself fails

Asked by the quest. A failed search (an error, a refusal, an unreadable or incomplete answer) is **never
read as "not found"**, and nothing is sent (design.md, "What happens if the search for the key itself
fails"):

- **Recovering from a pending note (AC2, AC3):** the run stops with **STOPPED, OUTCOME UNKNOWN** and keeps
  the pending note, so no later run can create again until the outcome is known.
- **Preview (AC5):** the preview stops with **COULDN'T RUN**; nothing is written and no code is given.
- **Just before a create (AC2, AC3):** the run stops with **COULDN'T RUN** before any note is written or
  anything is sent.
- **A sent note already names the story:** the story is read back by that identifier and recorded; the
  result line says "duplicate check not done (the search failed)", and the next run repeats it.
- **Rerunning a draft that is already recorded (AC9):** the story is read back by identifier first; if the
  search for its key then fails, the run stops with **STOPPED, OUTCOME UNKNOWN** (it can't show the story
  is the only one). Nothing is sent.

An answer listing an item with no key, or one Jira doesn't mark as complete (`isLast`), counts as a
failed search too. These paths were tested against a fake Jira that fails searches on demand (not on
the real one: we didn't break Jira on purpose).

## Reflection: what is the safest thing to do when you don't know whether a write happened?

In Tom's words: **"definitely not write it again. You don't want anything duplicate."** Instead, look for
a way to find out whether the write happened: if it did, record it; only once you're sure it isn't
there, create it.

That is exactly the tool's rule: the pending note marks the outcome as unknown, and the next run searches
for the key label instead of sending. The live run proved the point. Seconds after Jira answered 201,
the first search for `gtq-key-DR-001` found nothing (`interrupted-run.txt:91`). A tool that trusted that
search would have created DR-001 a second time. This one waited and searched again, and found it.

## Stretch goals

- **Interrupt at three different points and show each recovers:** not done against the real Jira; only
  one interruption point (after the 201, before recording) was recorded. Against the fake Jira, the tool
  was also tested with a timeout after the create, server errors, a rejected request (400) and search
  failures, and each recovered with exactly one story.
- **Show the key surviving a manual edit of the item:** **done.** Tom changed KAN-17's title in the
  browser to "Let customers save a favourite dish (edited)" (`rerun.txt:43, 56`). The next run found it by
  its key label ("KAN-17 (exactly one: no duplicate)", line 52), reported "summary: DIFFERENT" (line 56)
  and sent nothing: "RESULT: no duplicate; DR-002 is KAN-17; differs: summary; nothing sent" (line 62).
  A person decides which title is right.

## How to reproduce the behavior

With `GTQ_JIRA_SITE`, `GTQ_JIRA_EMAIL`, `GTQ_JIRA_TOKEN` (read) and `GTQ_JIRA_WRITE_TOKEN` loaded with
`read -rs NAME && export NAME`, in a person's own terminal, from the repository root:

```
.venv/bin/python participant/tools/idempotent-create.py preview participant/context/jira/idempotent/drafts/DR-002.md
.venv/bin/python participant/tools/idempotent-create.py create participant/context/jira/idempotent/drafts/DR-002.md
bash participant/tools/idempotent-record.sh jira-attempt-009   # all four logs (about 9 minutes, including the wait)
```

Running `create` again now changes nothing: both drafts are in the result record.

## What was tested or validated

- **The real run** (above): four refusals, one interrupted create recovered by its key, one approved
  create, three reruns and the stretch run, which sent nothing. Exactly two stories were made.
- **A fake Jira**, in a scratch copy of the repository (not part of this hand-in), with the HTTP layer
  replaced. Every path ended with exactly one story per draft: six refusals (no code, a wrong code, a changed
  draft, an expired preview, and a project off the allowlist at both preview and create); the approved create
  and its rerun; the kill after a 201 with search lag; a timeout after the create; a failing search
  during recovery; a title edited in Jira. The full recording script was also run against the fake:
  four logs, two stories, no fake secret in any file.
- **Reviews:** six rounds by independent reviewer agents (rounds 1 to 5 fixed every verified finding;
  round 6 only findings that would break the quest), then five GitHub Copilot review rounds (7, 1, 1, 1
  and 0 open findings). Every
  finding was reproduced before it was fixed; the last round had none open.
- **App gates:** `local-data/pre-submit-check.py` (the app's own secret and proof scans): clear.
- **The jira-create-story, jira-create-story-preview and jira-read-story quests' tools** were not edited.

## Remaining limitations

- **The key relies on the label staying on the story.** If someone removes it and the local record and
  notes are lost too, a second create is possible. The same holds when a run found the story by its key
  before creating (nothing was sent, so no note was written): the result record is then the only local
  trace, and a new preview's same-title check is the last guard.
- **Jira can't refuse a repeat by itself.** Its create API has no idempotency key, so the protection is
  ours (the label, the result record, the pending and sent notes). A create made outside this tool isn't
  covered.
- **Search lag is handled by waiting, not by certainty.** If Jira's search lagged longer than 4 tries,
  the run stops rather than creating. It is safe, but a person has to look.
- **The killed run's own output has no POST line.** The kill came before the request summary was
  printed; the proof that Jira created it is the "Jira answered 201 (created)" line
  (`interrupted-run.txt:74`) and the rerun finding KAN-16.
- **The key is unique only within this project and these drafts.** Another tool using the same
  `gtq-key-` labels on KAN could collide.

## Sensitive values

No token, password, session cookie, site name, sign-in e-mail or cloud ID is in this repository or these
logs. Tokens were loaded only in Tom's terminal (`read -rs`). The site appears as `<site>.atlassian.net`
and its fingerprint. The confirmer is named because the result record requires it. The stories are
synthetic (menu features for the sample app). The write token is revoked once this quest is verified.
