# Proof · base-camp-audit-log

Attempt: `base-attempt-005`

Decisions by Tom Carter; tools and wording drafted with Claude (Claude Code), 12-04-2026. The sample
is simulated work: a fake Jira started inside the run on 127.0.0.1 with made-up data. No real Jira
was contacted and no credential was used. The keys KAN-7, KAN-8 and KAN-9 belong to that fake Jira.
The app named this attempt's folder `base-attempt-005` (the brief's example says `attempt-001`).
Terms such as payload, marker label, fingerprint and latest-entry record are defined at the top of
`participant/context/audit-log-format.md`.

## What was built

- **An append-only audit log tool**, `participant/tools/audit-log.py`. It adds entries (one JSON line
  each, inside a Markdown file), checks a log, and proves on copies that tampering is caught. Each
  entry holds the fingerprint (SHA-256) of the line before it, and a separate latest-entry record
  holds the entry count and the last line's fingerprint. It refuses an entry that is missing a
  field, breaks a link rule, or holds anything shaped like a credential.
- **A simulated Jira workflow**, `participant/tools/audit-log-demo.py`, that writes all five event
  kinds: it reads a story, previews a new one, sends it only after a person types the code shown,
  previews a second one whose send times out (outcome unknown), and recovers by searching for the
  story's marker label instead of sending again.
- **A recording script**, `participant/tools/audit-log-record.sh`, that a person runs at a terminal
  to produce the evidence: the sample log, a practice run where the person declines a send, and the
  append-only proof. It stops unless each step prints the exact expected line, and it never
  replaces an existing log.
- **The format**, `participant/context/audit-log-format.md`: every field, the link rules, the
  credential rules, how to verify a log, and what the log cannot catch, with examples taken from
  this run.

## Where the important artifacts are

| What | Path |
|---|---|
| Format | `participant/context/audit-log-format.md` |
| Sample log (all five event kinds) | `participant/context/audit-log-all-events.md` |
| Its latest-entry record | `participant/context/audit-log-all-events.latest.json` |
| Append-only check | `participant/evidence/base-camp-audit-log/base-attempt-005/logs/append-only.txt` |
| The run that wrote the sample log | `participant/evidence/base-camp-audit-log/base-attempt-005/logs/workflow-run.txt` |
| A declined send (practice run) | `participant/evidence/base-camp-audit-log/base-attempt-005/logs/declined-run.md` (+ `.latest.json`) |
| Tools | `participant/tools/audit-log.py`, `audit-log-demo.py`, `audit-log-record.sh` |

## How to reproduce the behavior

From the repository root:

    .venv/bin/python participant/tools/audit-log.py check participant/context/audit-log-all-events.md --expect 6:4cf06ebc0712
    .venv/bin/python participant/tools/audit-log.py prove-append-only participant/context/audit-log-all-events.md

The first checks the log against the fingerprint of entry 6 saved when it was recorded; the second
tampers with copies in five ways (the last one is checked twice: once on its own, once against the
saved fingerprint) and leaves the real log unchanged. To record a fresh run, delete the
four log files named in the script's header and run `bash participant/tools/audit-log-record.sh` at
a terminal; the codes must be typed by a person.

## How the work meets the criteria

1. **Time, action, target, actor, outcome, confirmation.** Every entry has exactly these fields
   (plus `n`, `refs` and `prev`), in a fixed order; the checker refuses an entry with a field missing,
   added or renamed. Times are UTC. The actor names the person (Git's `user.name`) and the tool, or
   says when an agent ran it. Entry 3 of the sample: `"actor":"Tom Carter via audit-log-demo.py"`,
   `"confirmed":"yes, Tom Carter typed code ed0e772f 27 s after the preview"`.
2. **All five event kinds.** The sample log holds a read (entry 1), two previews (2, 4), a confirmed
   write (3), a failure (5: the send timed out, outcome unknown) and a recovery (6: found KAN-9 by its
   marker label, read back matches the preview, not created again). The practice run adds a declined
   send (`declined-run.md`, entry 3: "not sent: nothing was typed").
3. **Failure reason without private content.** Entry 5 says `create outcome unknown: no answer
   within 2 s (timeout); nothing retried`. The demo writes every outcome from a fixed sentence with
   keys, numbers and fingerprints filled in; an error body, a request header or a story's text never
   goes into an entry.
4. **Never edited; a correction is a new entry.** See "How edits to earlier entries are detected or
   prevented" below. Corrections are added with `correct` (a new read entry naming the entry it
   corrects) or `settle` (a recovery a person records). No entry in this run turned out to be wrong,
so the evidence holds no correction: inventing one would put an unverified claim in the log. The
correction path is shown as an illustration in the format doc (made on a scratch copy, not part of
the evidence); the evidence for this criterion is the append-only check below.
5. **No credential or private record body.** Targets are identifiers only (`KAN-7`, `KAN (new story
   from entry 2)`); the tool refuses anything else. Every field is scanned for credential shapes,
   masked or not, and for any part of a credential set in the environment; the checker reports the
   kind, never the value. `check` reported "no credential shape found" on both logs.
6. **Order from the log alone.** Entries are numbered and timed, and the checker refuses one out of
   order. Each write names the preview it came from (`refs.preview`) and its payload fingerprint; the
   failure names its preview; the recovery names the failure. Reading entries 4 to 6 in order tells
   the whole story of the second send without any other file.

## How edits to earlier entries are detected or prevented

- **Prevented in normal use.** The tool only ever appends; it has no edit or delete command, and it
  refuses to add to a log that fails its check, so a tampered log cannot be extended (criterion 4).
- **Detected if done by hand.** Each entry's `prev` is the fingerprint of the line before it, so
  changing even one character of an entry breaks the link at the next entry. Deleting or swapping
  entries breaks the numbering and the chain. Deleting the last entry, which nothing links to, is
  caught by the latest-entry record.
- **The append-only check** (`append-only.txt`) shows all of this on copies: a one-character edit,
  a deleted middle entry, a deleted last entry and a swap are each CAUGHT, and adding through the tool
  to the edited copy is REFUSED. Step 6 is the stated limit: someone who edits an entry and
  recomputes every later fingerprint and the record passes the check on its own. Step 7 catches the
  same forgery with the fingerprint saved at step 1 (`6:4cf06ebc0712`), which is why that pair is
  saved outside the log. The real log's fingerprints are the same before and after.

## What was tested or validated

- `check` passed on the sample log (6 entries, also against the saved fingerprint) and on the
  declined-run log (3 entries). `prove-append-only` reported every tampering caught or refused except
  the stated limit, and the log unchanged.
- During development (not saved in this evidence), the tools were reviewed in 10 rounds by
  independent reviewer agents (9:02 to 10:43 AM) and then 8 Copilot rounds on a practice pull request
  on my fork (10:50 AM to 12:05 PM, the last one clean). Every finding
  was reproduced before it was fixed. Fixes covered, among others: a send with no log entry if Ctrl-C
  landed at the wrong moment; a partial write on a full disk; a link put in the log's place; check
  messages repeating a value from the log; and the recorder claiming "Saved" when a file could not
  be written.
- Also during development and not included here: a regression list of 104 cases (42 credential
  shapes that must be caught, 38 ordinary phrases that must pass, 24 typed sentences), and tests
  for concurrent writers, Ctrl-C and stop signals, and a full disk, all passing.
- Before hand-in, the quest app's own submission checks (secret, link and size scan; required files
  detected) were run on this attempt and were clear; the app runs them again at submission.
- Stretch goals: the checker fails on a missing, malformed or out-of-order time, and every confirmed
  write is linked to the preview it came from.

## Remaining limitations

- **A full rewrite passes the check on its own.** Someone who edits an entry and recomputes every
  later fingerprint and the record is caught only against a fingerprint saved elsewhere (step 7).
- **Whether a marker label belongs to its payload.** The checker cannot recompute it from the log;
  it relies on the demo, which builds both from the same story.
- **Who typed the code.** The tools refuse when an agent runs them or when the answer is piped in,
  and record how long after the preview the code was typed, but they cannot prove a person, not a
  program at a terminal, typed it.
- **A forced kill or power cut** at the exact moment between a send and its entry could leave a story
  without its entry; nothing inside the run can catch that.
- **Credentials described in words** can get through the scan; that is why the demo never puts free
  text into an entry and a person typing a correction must not describe one.
- **The log only covers its own tools.** A change made by hand in Jira, or by any tool that does not
  write to this log, leaves no entry.

## Reflection: what question about last week's work could your log not answer?

*Who approved a change, and when.* Last week's work (quests 35 and 36) left a trail in Git: commits,
hand-ins and evidence files. Git records who **committed** each change and when, but not who
**approved** it. Two examples:

- During the quest 36 Copilot rounds, snapshots were pushed to the practice branch under my Git name.
  Some were pushed by Claude under an exception I approved in chat. Nothing in the repo shows which
  pushes those were, or when I said yes. The approval lived only in the conversation.
- "Did a person look at this before it was sent?" had no answer at all outside of memory.

This log answers it for sends made through its tools (the quest 36 pushes still would not appear,
because they did not go through them). Every write carries `confirmed: yes, <name> typed code <code> <n> s after the
preview`, linked to the preview entry that showed exactly what would be sent (with its time). An
agent run says so in `actor`, and an agent cannot confirm. What the log still can't answer is
anything that happened *outside* the tools that write to it. A change made by hand in Jira's web
page, or a commit made directly, leaves no entry. A log only covers the doors it stands at.

## Sensitive values

No credential, password, customer name or private ticket content is in this attempt. The Jira was a
fake on this machine with made-up stories; entries hold identifiers, fingerprints and fixed
sentences only. Both logs report "no credential shape found", and the quest app's secret scan of the
evidence is clear.
