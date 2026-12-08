# Proof · scrum-standup-digest

Attempt: `scrum-attempt-001`

Decided by Tom Carter; built with Claude (Claude Code). Recorded in Tom's own terminal on 12-08-2026,
from the real KAN sandbox project and the two public GitHub practice repositories.

## What was built

- **`participant/tools/standup-digest.py`**: the generator. Its only inputs are the local canonical
  work-item model (`participant/context/scrum/model/`) and the synchronization records next to it. It writes
  the gap report first (`standup-gaps.md`), then `standup-digest.md`, `standup-digest.html` and
  `history/digest-<UTC time>.json`, which holds the item list the next digest compares with. The digest time
  is an input (`--as-of`), never read from the clock.
- **`participant/tools/kan-snapshot.py`**: reads every story in the KAN sandbox project with GET requests
  only, after checking the site allowlist. Account IDs are replaced by one-way stand-ins. The site, the
  e-mail address and the token never reach a file.
- **`participant/tools/standup-record.sh`**: records this evidence in two parts. The first is a
  synchronization and digest 1. The second follows a real change in GitHub and produces digest 2, two offline
  regenerations and a next-day check.
- **`participant/skills/scrum-standup-digest/SKILL.md`**: the skill. It covers inputs, thresholds, rules
  1–7, the limit on statements about people, and how to check a digest.
- **`participant/context/scrum/github-scope.json`**: the two public practice repositories the GitHub
  synchronization reads.

The model is built by the verified quest tool `normalize-work-items.mjs` (unchanged). Its inputs are a fresh
KAN snapshot and a fresh GitHub synchronization (`github-sync.mjs`, unchanged).

**Local context only.** The synchronizations are separate steps that run before the generator, with GET
requests only, to refresh the local context. The generator itself reads only local files and makes no call to
any system, which the offline regenerations prove.

## Where the important artifacts are

`logs/` means `participant/evidence/scrum-standup-digest/scrum-attempt-001/logs/`.

| What | Where |
|---|---|
| Generated digest (digest 2, with the changes) | `participant/context/scrum/standup-digest.md` and `standup-digest.html` |
| Gap report (digest 2) | `participant/context/scrum/standup-gaps.md` |
| Digest 1 and its gap report, kept as written | `logs/digest-1.md`, `logs/digest-1.html`, `logs/gaps-1.md` |
| Synchronization logs (every request a GET) | `logs/sync-1.txt`, `logs/sync-2.txt` |
| Digest logs (digest time used, file hashes) | `logs/digest-1.txt`, `logs/digest-2.txt` |
| Regeneration record | `logs/regeneration.txt` |
| Staleness check (the same model judged 25 hours later) | `logs/next-day.txt`, `logs/next-day/` |
| Item lists the change report compares | `participant/context/scrum/history/` |

## How to reproduce the behavior

From the repository root, with the model and synchronization records as committed:

```
.venv/bin/python participant/tools/standup-digest.py --as-of 2026-12-08T12:59:28-05:00
```

This writes digest 2's four files again. With unchanged context they are byte-identical to the committed
ones, which `logs/regeneration.txt` shows three times over. To record the whole thing against the real
sources:
1. `bash participant/tools/standup-record.sh scrum-attempt-NNN first`.
2. Open one GitHub issue assigned to yourself and close one.
3. Run the same command with `second` in place of `first`.

## Staleness threshold, and why

An item is **stale once more than 24 hours have passed** between reading it from its source and the
digest time. A stale item goes into the gap report as stale, with its retrieval time. It is never asserted
as current.

**Why 24 hours (Tom):** it matches a daily stand-up cycle. A status not read since the last stand-up
can't be stated as current at this one.

The next-day check shows the threshold at work. The same model, judged 25 hours later with no new
synchronization, lists all 19 items as stale and names none of them in the digest (`logs/next-day.txt`).

Aging is a separate rule. An open item is **aging at 3 or more calendar days** since its own last
update in the source, and the digest shows the count. For example, KAN-8 is in progress and 6 days old.

## What the generator refused to assert, and why

Digest 2's gap report (`standup-gaps.md`):

- **Missing:** other people's GitHub issues. The GitHub synchronization reads only issues assigned to the
  signed-in account, so their absence is a gap, not a statement that none exist.
- **Unsupported (2):**
  - **gtq-practice-kettlebook-web #7 and #9:** GitHub records no blocking for issues, so whether they
    are blocked isn't said. Sprint health lists #9 under "can't be fully asserted" for the same reason.
    #7 is closed, so it doesn't appear there.
- **Stale:** none at the digest time. All 19 items 25 hours later (`logs/next-day/standup-gaps.md`).

The generator also refuses each of the following (SKILL.md, rules 1–7). The rehearsals exercised each case;
none of them occurred in this run:
- an item from an earlier synchronization run, marked not refreshed, or refused by the model builder;
- an item read after the digest time;
- a status the mapping doesn't recognize;
- a Blocks link that only one item records, that names an item outside the model, or that names the item
  itself;
- a title that uses state words like "blocked" or "URGENT" with no recorded field behind it;
- a change (or "no change") for an item not read again since the previous digest.

## Acceptance criteria covered, by number

1. **Local context only:** `logs/regeneration.txt`. Two regenerations ran with networking, other programs
   and native code switched off inside Python. Each ended with "offline check passed" and its own random
   run value. The header of each digest says "no live call to any source system".
2. **Each statement cites its item by identifier:** every row and line of `standup-digest.md`, for example
   `` `jira:KAN-10` ``.
3. **Retrieval time shown:** every row has a "Retrieved" column, and every line has "retrieved <time>".
4. **Observed facts and inference kept apart:** the "Observed (from recorded fields)" section is separate
   from the "Inference" section. Each of its 2 lines starts with **Inference:**, under a note saying nothing
   in the source records it.
5. **Documented staleness threshold:** 24 hours, set out in SKILL.md and the digest header.
   `logs/next-day.txt` shows that 25 hours later, 0 items are asserted and 19 are listed as stale.
6. **Unsupported items in the gap report with a reason, never asserted:** `standup-gaps.md`, as above.
7. **Blocked from recorded fields only:** KAN-10 is blocked by KAN-12 comes from a real Jira "is blocked by"
   link, recorded in `logs/sync-2.txt`. Both items' records agree. Titles are never used: a title that
   uses state words with no recorded field goes to the gap report instead (SKILL.md, rule 4; rehearsed).
8. **Aging, with the day count:** the "Aging" section, for example "KAN-8: 6 days since its last update".
9. **Changes by stable identifier:** digest 2's "Changes" section. Issue #7 (closed by Tom) shows
   "status changed from todo to done" and #9 (opened by Tom) shows "added", both matched by GitHub node ID.
10. **Byte-identical regeneration:** `logs/regeneration.txt` compares digest 2 with run 1 and run 2 for all
    three files. The SHA-256 values are the same and `cmp` agrees. The combined hash of the local context is
    the same before and after the runs.
11. **Time window and synchronization run stated:** the digest header gives the window "12-08-2026 12:56:46 PM
    EST to 12:59:28 PM EST (since the previous digest)" and the jira-sync and github-sync runs it was built
    from.
12. **No statement about a person, and the limit documented:** the digest is grouped by state and item, and
    assignees are never shown. Its last section, "What this digest does not say", states the limit, and
    SKILL.md documents it.

**Stretch goal: sprint health.** The section reports work in progress (1, KAN-8), open items blocked by an
open item (1, KAN-10), and open items whose blocking can't be fully asserted, all from the same context.

## What was tested or validated

- The real recording on 12-08-2026: part 1 at 12:56 PM; Tom's GitHub changes; part 2 at 12:59 PM.
  Every request to Jira and GitHub was a GET, as both synchronization logs show.
- Byte-identical regeneration, done three ways (above), and the next-day staleness check.
- Privacy scans of the evidence and the local context found 0 occurrences of the Jira site name, 0 e-mail
  addresses and 0 account IDs.
- Before the real run, the tools went through 10 rounds of independent review and one Copilot round.
  Every finding was reproduced before it was fixed. A full rehearsal against a fake Jira and a fake GitHub
  passed after the last change.
- The quest app's own checks: `local-data/pre-submit-check.py`, run before hand-in.

## Reflection

**Which sentence would be hardest to defend?** (Tom) The inference line "KAN-8 is in progress but hasn't
changed in 6 days; worth asking at stand-up whether the item is still moving." It is a guess, not a
recorded fact. That is why it sits under **Inference** and is labeled.

**What would make it defensible?** (Tom) A status update or a comment on KAN-8 saying it is still active.
That recorded fact would replace the guess, and the digest could cite it with its retrieval time like every
other line.

## Remaining limitations

- **First thing to add (Tom):** read Jira comments, so inference lines can cite real updates instead of
  only the absence of one.
- GitHub coverage is only issues assigned to the signed-in account. Other people's GitHub issues are a stated
  gap.
- GitHub records no blocking for issues, so blocking is asserted only for Jira stories.
- The offline check guards, inside Python, against the generator using the network or another program by
  accident. It isn't a wall against code written to get around it.

## Sensitive values

No token, password, Jira site name, e-mail address or account ID is in any file here or in the local context.
The scans above checked this. The site appears only as a fingerprint, and accounts only as one-way stand-ins.
The repositories named are the public practice repositories, which hold made-up issues.
