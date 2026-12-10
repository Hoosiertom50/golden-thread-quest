# Proof · trello-verify-connection

Attempt: `trello-attempt-001` (the app names attempts by region, so the quest's `attempt-001/...`
paths are under `trello-attempt-001/` here).

Decisions by Tom Carter, from his answers to one question at a time; the check, the notes and this
page drafted with Claude (Claude Code), 12-10-2026. The check only reads from Trello and changed
nothing there. (Tom, by hand in Trello's own pages, made the account, the board, the app and the
token.)

## What was built

A read-only check of a real Trello connection, and notes on what it shows:

- **The connection:** a free Trello account Tom created as a sandbox, with one private board, GTQ
  Sandbox, holding three made-up cards. An app registered in Trello's developer portal (GTQ Verify,
  with no Power-Up features) gives the API key; the token was made from Trello's authorize page with
  **read** scope and a **30-day** expiry. The key and token live only in Tom's terminal (`read
  -rs`); Claude never saw them.
- **The check** (`participant/tools/verify-trello-connection.py`, version 1.2.0) reads who the
  connection acts as, the token's own record (its member, permissions and expiry), the boards the
  member belongs to (by ID), and one board's cards, then compares them with
  `participant/context/trello/expected-access.yaml`. Its second mode (`--denied`) tries a board
  outside the expected set.
- **The notes** (`participant/context/trello/verify-notes.md`): what the check proves and doesn't,
  whether the token's scope is broader than needed, and how a revoked or expired token is noticed.

Tom's decisions:

1. **A real Trello sandbox, not a pretend one**, so the answers, the expiry and the refusal are
   Trello's own.
2. **The out-of-reach board is a board ID the account can't find**: Trello answers 404, not found,
   and the check reports it as inaccessible. A real permission refusal (another account's private
   board, expected to answer 401 or 403, which the check also reports as inaccessible) isn't shown,
   because it would need a second account.
3. **A read-only token that expires in 30 days**, so the token itself can't write, and the run shows
   a real expiry date.
4. **Both stretch goals:** the days until the token expires, and the permissions it should not have.
5. **Warn 7 days or fewer before expiry**: a WARN with the date and days left, still a pass; a FAIL
   only once it has expired.

Tom's predictions, made before the runs:

- For a board it can't reach, Trello would send "an error saying not found, not an empty board".
  Right: 404, "The requested resource was not found."
- If a script weren't careful, the key and token would end up "in the logs and the browser history".
  Right; also error messages, terminal history and screenshots. The check sends them in a header;
  the token is in one address only, the token lookup, which is shown and saved as `<token>`.
- If a write were tried with the read-only token, "Trello would refuse it with a permission error".
  Not tested: criterion 5 forbids attempting a write. The token's own record shows it holds no write
  permission.

## Where the important artifacts are

| What | Path |
|---|---|
| Verification run | `participant/evidence/trello-verify-connection/trello-attempt-001/logs/verify-run.txt` |
| Out-of-reach run | `participant/evidence/trello-verify-connection/trello-attempt-001/logs/denied-run.txt` |
| Expiry preview (`--as-of`) | `participant/evidence/trello-verify-connection/trello-attempt-001/logs/expiry-preview.txt` |
| Notes | `participant/context/trello/verify-notes.md` |
| The check | `participant/tools/verify-trello-connection.py` |
| What is expected | `participant/context/trello/expected-access.yaml` |

All three logs were made with the final version of the check (1.2.0), on 12-10-2026, by Tom in his
own terminal, with the check's `--save` option:

| Log | Made | SHA-256 |
|---|---|---|
| `logs/verify-run.txt` | 11:52 AM EST | `810d142f957382956940cf6042322f42d2a38ef5d029e2de506ebc219702a685` |
| `logs/denied-run.txt` | 11:53 AM EST | `5f0892ca10cc4e237b945fee21577414324c85f2b04d800aeab43dbfcd599841` |
| `logs/expiry-preview.txt` | 11:53 AM EST | `3a784070043d8567bf709a35b27445a558e587d446fa486911ec5e2c341df902` |

## How to reproduce the behavior

Load the key and token into the terminal (`read -rs TRELLO_KEY && export TRELLO_KEY`, the same for
`TRELLO_TOKEN`), then from the repository's top folder:

```
.venv/bin/python participant/tools/verify-trello-connection.py
.venv/bin/python participant/tools/verify-trello-connection.py --denied
.venv/bin/python participant/tools/verify-trello-connection.py --as-of 01-04-2027
```

Adding `--save <file>` also writes the checked output to a `.txt` file in this quest's evidence
folder, which is how the three logs were made. `--as-of` pretends today is another date (9:00 AM
Eastern), for the expiry warning only; its output says so on the first line and on the line above
the expiry, and it can't be combined with `--denied`. Exit code 0 means every check passed (a FLAG
or WARN is shown, not a failure), 1 that a check failed, and 2 that the check couldn't run.

## What was tested or validated

- **Against the real Trello sandbox:** the three runs above. Before them, two trial runs (not
  saved): the first failed on purpose because `expected-access.yaml` listed no boards yet, and
  printed the one board the token reaches; its ID was then added.
- **Against a fake Trello** (a local server standing in for api.trello.com, never in the evidence),
  each way the check must fail or stop: a denied board answering with an empty list (FAIL, "it would
  look EMPTY"); a token expiring in 5 days (WARN, still passes), expired (FAIL), never expiring
  (FAIL), able to write (FAIL), belonging to another member (FAIL); a lost or closed expected board
  (FAIL); an empty sample board (FAIL); a rejected key and token, a redirect, a server error and
  garbled or cut-off answers (COULDN'T RUN, exit 2); a board name holding the member's name (shown
  as `<unexpected value>`); and `--save` names that hold a secret or lead outside the evidence
  folder through a link, including one swapped in during the run (refused).
- **Review:** six rounds by independent reviewers (a grader against this quest, and an attacker of
  the check on the fake Trello), then four rounds of GitHub Copilot review on a practice pull
  request. Every finding was reproduced before it was fixed; the last round of each came back clean.
- **The quest app's own gates** (its secret scan and PROOF checks) were run on this folder and came
  back clear.

## How the work meets the criteria

Quotes are from the logs named; where a log lines up columns with extra spaces, the quote shows one
space, except the permission tables, which are copied exactly in code formatting.

1. **The identity is read from the connection, not typed in.** `verify-run.txt`: "1. Identity, read
   from the connection (GET /1/members/me), not typed in: member ID 6b1a… (24 characters)" and "PASS
   the connection acts as one Trello member, read from the connection". No member is written in the
   check or the expected file; the username and full name are confirmed "present, not shown
   (personal)".
2. **The token's scope and expiry are reported.** From the token's own record ("2. The token, as
   Trello records it (GET /1/tokens/<token>)"): `Board         every one (*)  read yes, write no`,
   `Organization  every one (*)  read yes, write no`, "scope: read", "expires: 01-09-2027 10:56 AM
   EST; 29 days 23 hours left" and "warns 7 days or fewer before expiry: from 01-02-2027 10:56 AM
   EST", with "PASS the token's scope is read only (no permission allows writing)" and "PASS the
   token is more than 7 days from expiry (29 days 23 hours left)". The broader-than-needed reach is
   shown, not hidden: "FLAG the token's reach is limited to what it needs (it reads every Board,
   every Organization the member can see, including boards added later; broader than one board)".
3. **The visible boards are listed by stable ID.** "3. Boards the member belongs to (1; GET
   /1/members/me/boards), by ID, with the name (which can change)." and "6b1ac7e88dd7e97937dadbad
   GTQ Sandbox [expected]", compared with `expected-access.yaml`: "PASS every expected board is
   reachable", "PASS no board beyond the expected ones among the boards the member belongs to". A
   lost board would be a FAIL ("LOST ACCESS"), not an empty list. The safe read: "board
   6b1ac7e88dd7e97937dadbad (GTQ Sandbox): 3 card(s) in 3 list(s)" (card text not printed). **Not
   shown:** public boards and boards visible through a Workspace aren't in this list, though the
   token can likely read them (notes, "Every board the token can read").
4. **A board outside scope is reported as inaccessible, not as empty.** `denied-run.txt` first
   checks the token still works ("board 6b1ac7e88dd7e97937dadbad answered 200"), then: "the board:
   404 inaccessible: not found (missing, or no permission); Trello said: The requested resource was
   not found." and the same for its cards, with "PASS board 5f9e3c2a1b4d6e8f0a1b2c3d is reported as
   inaccessible (missing, or no permission), not as an empty board". A 200 with an empty list would
   fail: the check would print "it would look EMPTY" beside it (tried on the fake Trello only, so
   not in these logs). **What this shows, exactly:** the
   board ID is made up, so this is Trello's answer for a board that doesn't exist. A real private
   board of another account is expected to answer 401 or 403, which the check also reports as
   inaccessible, but that would need a second account and isn't shown (notes, "A real permission
   refusal").
5. **No write operation is attempted.** Every request goes through one function that only sends
   GET and never follows a redirect. Each log ends with its requests (5 in the verify run, 4 in the
   denied run) and "Only read operations were issued: yes; no write was attempted." That list is the
   check's own record. The token's record also shows it holds no write permission:

   ```
   write to Board         not held
   write to Organization  not held
   write to Member        not held (inferred: no permission is listed for it at all)
   ```

   That a write would be refused is trusted, not tried.
6. **The key and token appear in no output or saved address.** They are sent in a header. The token
   is in one address only, the request about the token itself, which every log shows as
   `GET api.trello.com/1/tokens/<token>?...`; the denied run puts it in no address. Every log ends
   with "PASS no key, token or private value in this output or in any address shown (scanned 54
   lines with the quest app's patterns, and for the key, the token, any 16-character piece of
   either, the member's username, name and ID: 0 found)" (25 and 55 lines in the other two). Had the
   scan found anything, nothing would have been printed or saved.
7. **The notes say what the check does not prove.** `verify-notes.md`, "What the check does not
   prove": how Trello answers an expired or revoked token; that a write would be refused; a real
   permission refusal; every board the token can read; an empty board next to a missing one; that
   the token stays valid after the run; other copies of the key or token; the time left beyond the
   computer's clock; and board names and card text as third-party input. It also answers whether
   the scope is broader than needed (yes) and how a revoked or expired token is noticed.

## How the check would reveal a token that expires next week

Through criterion 2: the check reads the expiry date from the token's own record, not from when
it was made, and warns 7 days before it. Criterion 6 is what makes reading that record safe: its
address must name the token, and every log shows it only as `<token>`. Criterion 7 covers what the
date can't show: the days left come from this computer's clock (notes, "The time left, beyond the
computer's clock"). Every run prints the date the warning starts:
`verify-run.txt` says "warns 7 days or fewer before expiry: from 01-02-2027 10:56 AM EST".

`expiry-preview.txt` shows what a run that week would say. It is the same real check against the
real token, with `--as-of 01-04-2027` pretending today is 01-04-2027 (its first line says so, and
again above the expiry): "expires: 01-09-2027 10:56 AM EST; 5 days 1 hour left" and "WARN the token
expires in 5 days 1 hour (01-09-2027 10:56 AM EST): make a new one before then", with "RESULT:
PASSED (with 1 FLAG and 1 WARN: read the lines marked so above)". A WARN doesn't fail the run (Tom's
decision 5), so a job relying on the connection keeps working while the warning gives a week to
make a new token.

If nobody runs the check that week and the token expires, Trello is expected to refuse it (401), and
the check stops with its message "COULDN'T RUN: Trello didn't accept the key and token (401): the
token may be expired or revoked" and exit code 2 (from the check itself: no log here shows it;
notes, "How Trello answers an expired or revoked token"). It never reports an empty board list
(criterion 4's rule); that 401 was shown on the fake Trello only (notes, "How Trello answers an
expired or revoked token").

## Reflection: a token that expires in a day, or one that never does?

I'd rather have a token that expires in a day, so a leak can't last: if it's copied somewhere it
shouldn't be, it stops working the next day on its own, even if nobody notices. The cost is making a
new one every day. For this quest I chose 30 days as the balance: it lasts through building, review
and recording, and the check warns 7 days before it expires, so it won't lapse unnoticed. A token
that never expires is the risk this quest is about: a leak would last until someone remembers to
revoke it, and an empty nightly job would never fail on its own.

## Remaining limitations

- **No real permission refusal.** The denied board is a made-up ID, so the run shows Trello's 404
  for a board that doesn't exist, not a 401 or 403 for another account's private board.
- **The board list is the member's own boards.** Public boards and boards seen through a Workspace
  aren't listed, though the token can likely read them.
- **The token's reach is broader than needed** (every board and Workspace the member can see), and
  Trello can't narrow it; reported as a FLAG.
- **An expired or revoked token** was shown only against a fake Trello.
- **Name hiding** covers the member's username and name and any part of 4 or more letters, in any
  form of case, accents or spacing; a short part of a longer name, or a look-alike letter from
  another alphabet, isn't caught. Nothing personal reached these logs.
- **No write was tried**, by design; that Trello would refuse one is trusted from the token's
  record.

## Sensitive values

No key, token, password, email address or private ticket content is here. The member's username and
name are hidden by the check, and the member ID is shortened to its first 4 characters; board IDs
are shown because they open nothing without the key and token. The board's cards are made up.
Nothing was written to Trello.