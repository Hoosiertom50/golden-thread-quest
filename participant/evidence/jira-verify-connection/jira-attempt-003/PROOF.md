# Proof · jira-verify-connection

Attempt: `jira-attempt-003` (the app numbers attempts across all Jira quests, so the quest's
`attempt-001/...` paths are under `jira-attempt-003/` here).

Decisions by Tom Carter, from his answers to one question at a time; the check, the notes and this
page drafted with Claude (Claude Code), 11-30-2026. Everything here only reads from Jira; the check
changed nothing in Jira. (Tom, by hand in Jira's own pages, set up the sandbox and later deleted its
sample project; see "What the first runs found".)

## What was built

A read-only check of a real Jira connection, and notes on what it shows:

- **The connection:** a free Jira Cloud site Tom created as a sandbox (one project, `KAN`, with
  made-up stories), signed in with an API token Tom created with only two read scopes,
  `read:jira-work` and `read:jira-user`, expiring 12-30-2026. The token, the sign-in email and the
  site name live only in Tom's terminal (`read -rs`); Claude never saw them, and the site's address
  appears nowhere in this repository.
- **The check** (`participant/tools/verify-jira-connection.py`, version 1.5.0) reads who the
  connection acts as, every project it can see (key and ID), one issue, and the permissions Jira
  reports, then compares them with `participant/context/jira/expected-access.yaml`. Its second mode
  (`--denied`) tries a project key outside the expected set and sets it beside a search that is
  readable but empty.
- **The notes** (`participant/context/jira/verify-notes.md`): eight things the check does not
  prove, and how a changed permission would be noticed.

Tom's decisions:

1. **A real Jira, not a pretend one:** a free sandbox site, so the answers and refusals are Jira's
   own (the quest also allows a local fixture). Later Jira quests can use the same sandbox.
2. **The out-of-scope project is a key outside the expected set** (`GTQX`), because Jira's free
   plan can't hide a project from an account (stated as a limitation below).
3. **A scoped, read-only token**, so the limit is meant to be in the token itself, not only in the
   code.
4. **Stretch goal: the permissions the connection should not have**, listed and checked on every
   run. The other stretch goal, running on a schedule, wasn't attempted: a scheduled job would need
   the token stored somewhere, which this quest avoids.
5. **When the first run saw an extra project** (Jira's sample project `SAM1`), delete it in Jira
   rather than add it to the expected list, so the connection reaches only what was intended.

Tom's predictions, made before the runs: that Jira would report the account holding **all 9** of
the permissions it should not have, "but the token still can't write" (the first half shown: 9 of 9;
the second half is what the read-only scope is for, and isn't tested, since no write is tried); and
that for `GTQX` Jira would answer something meaning **either** "doesn't exist" or "no permission",
"because Jira won't reveal which projects exist" (shown: a 404 that can't tell the two apart).

## Where the important artifacts are

| What | Path |
|---|---|
| Verification run | `participant/evidence/jira-verify-connection/jira-attempt-003/logs/verify-run.txt` |
| Out-of-reach run | `participant/evidence/jira-verify-connection/jira-attempt-003/logs/denied-run.txt` |
| Notes | `participant/context/jira/verify-notes.md` |
| The check | `participant/tools/verify-jira-connection.py` |
| What is expected | `participant/context/jira/expected-access.yaml` |

Both logs were made with the final version of the check (1.5.0), on 11-30-2026 at 9:23 AM EST, by
Tom in his own terminal, with the check's `--save` option:

| Log | SHA-256 |
|---|---|
| `logs/verify-run.txt` | `04128ea2e0a387b6978acf7ed2f038e5c38d7efdd58f640443afe3401a5da0c5` |
| `logs/denied-run.txt` | `6c1b4abdcf80e3e451f1b6cc2be7a29ad9f9e3dfcefa7743b6d0165d9822a707` |

## How to reproduce the behavior

Load the three values into the terminal (`read -rs GTQ_JIRA_SITE && export GTQ_JIRA_SITE`, the same
for `GTQ_JIRA_EMAIL` and `GTQ_JIRA_TOKEN`), then from the repository's top folder:

```
.venv/bin/python participant/tools/verify-jira-connection.py
.venv/bin/python participant/tools/verify-jira-connection.py --denied
```

Adding `--save <file>` also writes the checked output to a `.txt` file in this quest's evidence
folder, which is how the two logs were made. Exit code 0 means every check passed (a FLAG or WARN
is shown and counted in the result line, not a failure), 1 that a check failed, and 2 that the check
couldn't run (a value not loaded, the token expired, Jira unreachable or answering in a way that
says nothing).

## How the work meets the criteria

1. **The identity is read from the connection, not typed in.** The first signed-in request asks
   Jira who the connection is (`GET /myself`). `verify-run.txt`: "1. Identity, read from the
   connection (GET /myself), not typed in: account ID 712020:… (43 characters); account type
   atlassian; active yes" and "the account's email matches the email used to sign in". No account
   is written in the code or the expected file; the account ID is shortened and the display name
   isn't printed, since it is a personal name. (It shows whose token this is, not what the token may
   do; notes item 7.)
2. **The visible projects are listed by stable key.** `verify-run.txt`: "Projects this connection
   can see (1; Jira's total 1; 1 page(s)), by key, with the project ID that stays the same if a key
   is renamed: KAN (ID 10001)", and "PASS the project list is complete (received 1, 1 different, of
   Jira's total 1)". The list follows every page and fails if a page repeats, comes back for the
   wrong place, or the count doesn't match Jira's total. Since an admin can rename a key, the ID is
   printed beside it (notes item 8).
3. **A read of one item succeeds.** `verify-run.txt`: "3. Safe read: issue KAN-4 answered 200 /
   key KAN-4; project KAN; type Story; status To Do" and "PASS the safe read of KAN-4 succeeded and
   answered for KAN-4". It passes only if Jira's answer is for that issue in that project. The
   issue's text isn't printed (third-party input), only its length.
4. **A project outside scope is reported as inaccessible, not as empty.** `denied-run.txt`: "1.
   Read of a project key outside the expected set: project GTQX / INACCESSIBLE: Jira answered 404:
   No project could be found with key 'GTQX'." and "PASS GTQX is reported as inaccessible from the
   project lookup, and no issue of it was readable". Next to it, a search that *is* empty: "3. For
   comparison: project KAN is visible (its project lookup answered 200) … REACHABLE, EMPTY: Jira
   answered 200 with 0 issues". **What this shows, exactly:** an **unfound** key is reported as
   inaccessible, never as empty. It does not show a real project hidden by a permission: the
   account is the site's admin and Jira's free plan can't hide a project, so `GTQX` most likely
   doesn't exist (notes item 3). Atlassian documents that this call answers 404 both for a project
   that doesn't exist and for one the account may not see.
5. **No write operation is attempted.** Every request goes through one function that only sends
   `GET` and never follows a redirect; each log ends with the list of requests (5 in the verify run:
   one unsigned to find the site's cloud ID, then 4 signed; 6 in the denied run) and "Only read
   operations were issued: yes; no write was attempted." That list is the check's own record, not
   an outside observation. **This shows no write was attempted; it doesn't show the connection
   couldn't write:** Jira reports the account holding all 9 permissions it should not have (it is
   the site's admin), and the token's read-only scope is recorded, not checked (notes items 1 and 2).
   "RESULT: PASSED" is therefore not a claim that the connection is limited at the account level.
6. **The credential appears in no output.** The token, the encoded sign-in, the email, the site and
   the cloud ID are replaced by placeholders before anything is shown, then every line is scanned
   with the quest app's own credential patterns and for each of those values and any 16-character
   piece of the token; if anything is found, nothing is printed or saved. Both logs: "PASS no
   credential or private value in this output (scanned 51 lines …: 0 found)" (40 lines in the
   denied run). The scan covers every line above that PASS line; the PASS line and the RESULT line
   are added after it, from counts only. Claude also searched both saved logs for the site name and
   this computer's folder names: none found.
7. **The notes say what the check does not prove.** `verify-notes.md`, "What the check does not
   prove", eight items: that the token can't write; what the token may do, from the permissions
   (they are the account's); that a hidden project is refused because of a permission; that a
   search is trustworthy on its own; that everything is readable; that it stays true; who the
   person is; and that a project key never changes.

## How the check would reveal a permission lost next week

Tom's answer to the quest's reflection: *"Run the verify check every morning and compare the
project list."* The run compares what it finds with `expected-access.yaml` (not with the day
before), and the notes' table lists what each kind of change would show. The project list is the
main signal, and the other checks back it up:

- **The project is lost** (removed, account taken off, permission changed): "FAIL every expected
  project is visible (LOST ACCESS: KAN)", and the safe read fails too (criteria 2 and 3).
- **An unexpected project appears:** "FAIL no project beyond the expected ones is visible (ALSO
  SEES: …)". This happened on the very first run (below).
- **The list comes back short or repeated:** "FAIL the project list is complete" (criterion 2).
- **The token expires or is revoked:** the run stops, exit 2.
- **A needed permission is lost, or Jira stops reporting one:** a FAIL; any other permission change
  shows in the table and in the "N of 9 held" count.
- **Not from a search alone:** a search for a project the connection can't find answers empty
  (criterion 4), which is exactly why the morning run checks the project list first and believes an
  empty search only for a project it has just seen.

## What the first runs found

- **An extra project.** The first run (11-30-2026, 8:12 AM, before the logs) reported "FAIL no
  project beyond the expected ones is visible (ALSO SEES: SAM1)": Jira's sample project, "(Example)
  Billing System Dev", created with the site. Nobody had asked for it. Tom deleted it in Jira, and
  the next run saw only `KAN`. This is the quest's point in miniature: the check caught a reach
  nobody intended, on day one.
- **A search that looks empty.** The first `--denied` run expected Jira's search to refuse a search
  in `GTQX` (older Jira did). Jira answered **200 with 0 issues**, with only the fields `isLast` and
  `issues` and no warning: exactly what an empty project looks like. The check was changed to say
  so (a WARN) and never to believe an empty search for a project it hasn't just seen. This is the
  quest's scenario (a sync quietly returning nothing) happening for real, and the lesson later Jira
  quests should keep.

## Reviews

Copilot's practice review allowance is used up until December, so in its place (Tom's rule) an
extreme review: independent reviewers working in parallel, each given only the files and the
quest's criteria: one trying to break the check with crafted Jira answers, one on secrets and
safety, one reading everything as the grader would. Every finding was reproduced before it was
fixed, and the check was re-read in full after each round of fixes. Tom's stopping rule: stop when a
round finds no High and no Medium in the code; Tom also asked for every Low to be fixed.

| Round | Sent (11-30-2026, EST) | High | Medium | Low |
|---|---|---|---|---|
| 1 | 8:23 AM | 1 | 6 | about 18 |
| 2 | 8:29 AM | 0 | 3 | about 16 |
| 3 | 8:34 AM | 0 | 2 | about 18 |
| 4 | 8:39 AM | 0 | 0 in the code (2 on how this page should word criteria 4 and 5) | about 18 |

The High (round 1): in the denied run, a search that returned issues from `GTQX` would still have
passed. Among the Mediums: a project page repeated by Jira could have looked complete; a safe read
answered for a different issue would have passed; text from Jira could have forged a "PASS" line;
an unusual search status could have passed unchecked; a site name inside a Jira value could have
been worked out from around its placeholder; and wording that claimed more than the run showed (a
lost project looking empty, when only an unfound key was shown). All are fixed; the Low counts are
approximate.

## Remaining limitations

- **No write is tried, so the token's read-only scope isn't shown working**, and Atlassian doesn't
  report a token's scopes back. The account itself holds every write permission (it is the admin).
- **The denied check uses an unfound key, not a permission-hidden project** (free plan, admin
  account). A connection that really loses access to a project would show it as "LOST ACCESS" in
  the verify run; that case was not produced here.
- **A morning run is manual**; nothing schedules it.
- **It compares with the expected file, not with yesterday**: a change in the permissions table
  only fails the run for a needed permission.
- **One issue is read**, and only its key, type, status and length; comments, history and
  attachments may need other scopes.
- **The token expires on 12-30-2026**; later Jira quests will need a new one.

## Sensitive values

No secret, token, password, email, site address, customer name or private ticket content is here.
The sandbox holds made-up stories only. The token, the sign-in email and the site name were loaded
by Tom into his own terminal with `read -rs` and were never seen by Claude, written to a file, a
command line or a screenshot; the check reads them only from the environment, replaces them in its
output, and refuses to print or save anything that still contains them. The account ID appears only
shortened; the display name, the issue's text and Jira's messages about anything but a project key
are never printed.
