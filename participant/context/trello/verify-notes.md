# Trello connection check: notes

The check is `participant/tools/verify-trello-connection.py`. It reads what the connection is meant
to reach from `expected-access.yaml` and compares what Trello reports with it. The sandbox is a free
Trello account made for this quest: one private board, GTQ Sandbox, with three made-up cards. The
API key and token are loaded into one terminal window with `read -rs` and are never written to a
file.

## What the check proves

- **Who the connection acts as.** The member is read from the connection (`/1/members/me`), not
  typed in. Its username and name are confirmed present but not printed.
- **The token's scope and expiry, as Trello records them.** The token's own record
  (`/1/tokens/<token>`) gives the member it belongs to, its permissions (read and write, per kind of
  thing) and its expiry date. The check fails if the token can write, belongs to another member,
  never expires, or has expired.
- **The boards the member belongs to, by ID.** The list is compared with the expected boards: a lost
  board, an extra board and a closed (archived) expected board are all failures, so a board that
  disappears is noticed instead of looking empty.
- **One safe read.** The sandbox board and its cards are read (counts and lengths only).
- **Inaccessible is not empty.** The made-up board answers 404 "not found" and is reported as
  inaccessible. The check first confirms the token still reads the sandbox board, so the refusal is
  about that board, not a dead token. A 401 or 403 is reported as inaccessible too; a board that
  answered with an empty list would fail.
- **No write was attempted, and no credential was shown.** Every request goes through one GET-only
  function and is listed at the end. The key and token are sent in a header. The token is in one
  address only, the request that asks about the token itself, sent over HTTPS and shown as
  `<token>`. The output is scanned for the key, the token, any 16-character piece of either, and the
  member's details.

## What the check does not prove

- **How Trello answers an expired or revoked token.** No expired or revoked token was tried against
  real Trello; the expected 401 (and the check's "COULDN'T RUN") was shown only against a fake
  Trello.
- **The time left, beyond the computer's clock.** Days and hours left are worked out from this
  computer's clock, so a wrong clock gives a wrong count; the expiry date itself is Trello's.
- **That a write would be refused.** No write is tried, by design. The token's own record says it
  can't write; Trello enforcing that is trusted, not shown. "No write to Member" is inferred: Trello
  lists no Member permission for this token at all.
- **A real permission refusal.** The denied board is a made-up ID, so the run shows Trello's 404 for
  a board that doesn't exist. A real board this member may not see is expected to answer 401 or 403
  (reported as inaccessible too), but that needs a second account and isn't shown.
- **Every board the token can read.** The board list is the boards the member belongs to. Public
  boards, and boards visible through a Workspace the member is in, aren't in it, and the token can
  likely read those too. So "no other board" means no other board of the member's.
- **That an empty board looks different from a missing one, side by side.** The sandbox board has
  cards, so the run shows the inaccessible answer but not a reachable empty board next to it.
- **That the token stays the same after the run.** It can be revoked at any time; the result is true
  for the moment of the run.
- **Anything about other copies of the key or token.** The check knows only the values in its own
  terminal. Where else they were pasted (shell history, a browser, a password manager) is outside
  it.
- **That the board names and card text are trustworthy.** Card text is never printed; only counts,
  lengths and IDs are. Board names are printed, but a name holding the member's username, full name
  or a 4-letter-plus part of either (as a whole word; case, accents, spacing and full-width letters
  ignored) is hidden. A username or name that is very short (such as "Ann") or one of the check's
  own words (such as "Mark") is looked for only in what Trello sends, as a whole word. A short part
  of a longer name (such as "Ann" in "Ann Lee") or a look-alike letter from another alphabet isn't
  caught.

## Is the token's scope broader than needed?

Yes. The check needs to read one board. The token reads **every board and every Workspace this
member can see, including boards added later** (and likely public boards too): Trello's read scope
can't be limited to one board. The check reports this as a FLAG, not a failure, because no narrower
token exists. Two things keep it small: the token can't write anything, and it was made with a
30-day expiry (01-09-2027 10:56 AM EST). An account that holds only the sandbox board, as this one
does, narrows it further to this member's boards (public boards aside).

## How a revoked or expired token would be noticed

- **About to expire:** the token's record gives its expiry date and time. The check warns (WARN,
  still a pass) from 7 days before it, with the date and the days left. A token expiring next week
  shows as `WARN  the token expires in 5 days 1 hour ...` (time left is rounded down), so it is
  noticed while there is still time to make a new one.
- **Expired or revoked:** Trello is expected to refuse the key and token (401), so the check stops
  with "COULDN'T RUN: Trello didn't accept the key and token" and exit code 2, never with an empty
  board list. (If Trello ever still answered with a record whose expiry date had passed, the check
  would fail on that date instead.)
- **A board removed from its reach:** the expected board is listed as LOST ACCESS and the run fails.

The weak point is running the check at all: a token that expires unnoticed only fails the next time
someone runs it. Run it before any job that depends on the connection, and each morning while one
runs.
