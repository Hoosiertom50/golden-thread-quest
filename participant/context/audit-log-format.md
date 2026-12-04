# Audit log format

The format of an append-only audit log: a record that lets someone who wasn't there work out what
an agent or tool did, who asked for it, what came of it, and whether a person confirmed it. It is
written and checked by `participant/tools/audit-log.py`. The sample log is
[audit-log-all-events.md](audit-log-all-events.md).

Four words used below:

- **Payload**: the exact data a tool would send to Jira to create a story (its project, issue
  type, summary, description and labels).
- **Fingerprint**: a SHA-256 hash, a 64-character code computed from a piece of text. The same text
  always gives the same fingerprint; changing even one character gives a completely different one,
  and the text cannot be worked out from it.
- **Hex**: the characters 0-9 and a-f that fingerprints are written in.
- **Marker label**: a label `gtq-<8 hex>` the demo adds to each story it creates, so the story can
  be found again if the answer to the create request is lost.

## The file

- A Markdown file: a short header (the same for every log), then **one entry per line**, oldest
  first. Each entry line is indented four spaces, so Markdown shows the entries as a code block,
  and holds one JSON object with its keys in a fixed order, no extra spaces, and only ASCII
  characters (anything else is written as `\uXXXX`). The tool writes every line in exactly that
  form, so the same entry always gives the same fingerprint, and no character can split a line or
  hide inside one.
- Next to the log, `<log name without .md>.latest.json` (for this sample,
  `audit-log-all-events.latest.json`) holds the number of entries written and the fingerprint
  of the last one. The tool updates it after every entry.
- Only the tool adds entries, always at the end. Nothing edits or removes an entry. A **correction
  is a new entry** that names the one it corrects (see [Corrections](#corrections)).
- Times are UTC, written like `2026-12-04T14:05:00Z`, so entries sort in time order whatever the
  reader's time zone. Each entry's time is a real date and time, the same as or later than the
  entry before.
- Several runs may add to one log at once: each waits its turn (a file lock), and `check` waits for
  a run that is in the middle of adding an entry, so it never reads half of one.

## The fields every entry carries

| Field | What it holds | Example |
|---|---|---|
| `n` | The entry's number: 1 for the first, then one more each time. | `3` |
| `time` | When it happened (UTC, to the second). | `2026-12-04T14:09:22Z` |
| `action` | One of the five event kinds below. | `write` |
| `target` | What it acted on, **by identifier only**, in one of four forms: a key (`KAN-8`), `<project> (new story)`, `<project> (new story from entry N)` or `<project> (marker label gtq-<8 hex>)`. The tool refuses anything else, so an item's title or text cannot be put here. A write's target is always the key of the story it created, and `from entry N` must name an earlier preview. At most 80 characters. | `KAN-8` |
| `actor` | Who asked: `<name> via <tool>` when a person ran it, or `Claude Code (agent), asked by <name>` when an agent did. The tool refuses any other form. The name is Git's `user.name` (letters in any language, spaces, `.`, `'` and `-` only); the tools refuse to run without one rather than fall back to a login name. At most 160 characters. | `Tom Carter via audit-log-demo.py` |
| `outcome` | What came of it, in a sentence: what was read, shown, created or found, or why it failed. At most 240 characters. The demo writes every outcome from a fixed sentence with keys, numbers and fingerprints filled in, never an item's text or a service's raw error message. The `correct` and `settle` commands store the sentence a person types: it is scanned for credentials (below), but the checker cannot tell a private sentence from a description, so the person must write identifiers and facts, not an item's text. | `created KAN-8 (id 10008) from the payload previewed in entry 2` |
| `confirmed` | Whether a person confirmed it (see below). At most 200 characters. | `yes, Tom Carter typed code ed0e772f 27 s after the preview` |
| `refs` | Links to earlier entries (see below). `{}` when there are none. | `{"preview":2,"payload":"ed0e772f82d3"}` |
| `prev` | The SHA-256 fingerprint of the line before this one (its exact text, without the indent). For entry 1, the fingerprint of the header. | 64 hex characters |

### `confirmed`, by event kind

| Event kind | Allowed values |
|---|---|
| read | `not needed (read)` |
| preview | `waiting for a person` (a preview sends nothing; it asks) |
| write | `yes, <name> typed code <code> <n> s after the preview`. The name must be the person in `actor`; an entry whose actor is an agent cannot say yes. The code must be the one its preview showed (the first 8 characters of the payload's fingerprint). The seconds show how long the person took to read the preview; they cannot be more than the time between the preview's entry and this one (plus 1 second for rounding). |
| failure | `yes, <name> typed code ...` in the same form and with the same rules (a confirmed send that failed), `no, <why>` (a send not made because the person did not confirm: nothing typed, the wrong code, piped input, input ended, Ctrl-C, or an agent running it), or `not needed (read)` (a failed read) |
| recovery | `not needed (no new write)`: a recovery finds out what happened; it does not send again |

### `refs`

| Name | Allowed on | Means |
|---|---|---|
| `payload` | preview (required), write, failure, recovery | The first 12 hex characters of the SHA-256 of the exact payload. |
| `preview` | write, `yes`/`no` failure, recovery (required on each) | The entry number of the preview it came from. That entry must be a preview **with the same payload fingerprint**, for the same project, and a target `<project> (new story from entry N)` must name that preview (N is its number). The demo sends the same payload object it showed, and records the fingerprint taken at the preview (of the payload with its keys sorted) on both entries; the checker confirms the two match. The payload itself is not stored, so the checker relies on the tool for that. Each preview is acted on once (one write, or one `yes`/`no` failure); a second send needs a new preview. |
| `failure` | recovery (required); a failed read (when it was a recovery's own check) | The entry number of the failure being recovered from. It must be a confirmed send that failed (`yes, ...`); a recovery must also come from the same preview. A failure has one standing answer: a second recovery of the same failure must correct the first (`refs.corrects`). |
| `corrects` | read, recovery | The entry number of an earlier entry this one corrects. A `read` may only correct an earlier read (or failed read) with the same target. A recovery may only correct an earlier recovery of the same failure. Previews, writes and failed sends are never corrected: what was shown and sent stays as it was, and a send's outcome is changed only by `settle`. |

Any other name is refused, and so is a reference that is not the number of an earlier entry, or
that points at the wrong kind of entry.

## The five event kinds, with one example each

The read, preview, write, failure and recovery examples are entries 1, 2, 3, 5 and 6 of the
sample log. The declined send is entry 3 of the practice run saved with the evidence
(`participant/evidence/base-camp-audit-log/base-attempt-005/logs/declined-run.md`), so its
numbering starts again.

**read**: something was looked at; nothing changed.

    {"n":1,"time":"2026-12-04T17:27:46Z","action":"read","target":"KAN-7","actor":"Tom Carter via audit-log-demo.py","outcome":"read KAN-7 (status To Do); its text was shown on screen, not put in this log","confirmed":"not needed (read)","refs":{},"prev":"d041aff62605b8093b1c4128dfa1d76b5025c3b456b091827674ac12f2fd63f1"}

**preview**: the exact change was shown to a person, with a code to confirm it; nothing was sent.

    {"n":2,"time":"2026-12-04T17:27:46Z","action":"preview","target":"KAN (new story)","actor":"Tom Carter via audit-log-demo.py","outcome":"showed the payload for a new KAN story with marker label gtq-94a82063; code ed0e772f; nothing sent","confirmed":"waiting for a person","refs":{"payload":"ed0e772f82d3"},"prev":"7bbb678fc6d9477681fb5b725457702a459bb2910ed3f60c3f6c8af089ba093c"}

**write**: the change a person confirmed was made. It names the preview it came from.

    {"n":3,"time":"2026-12-04T17:28:13Z","action":"write","target":"KAN-8","actor":"Tom Carter via audit-log-demo.py","outcome":"created KAN-8 (id 10008) from the payload previewed in entry 2","confirmed":"yes, Tom Carter typed code ed0e772f 27 s after the preview","refs":{"preview":2,"payload":"ed0e772f82d3"},"prev":"457ba2f02dd603639b0a45f22b9eb7bdab2afcd78010df2c7c111626766dd32d"}

**failure**: something did not work. The reason comes from the kind of error only (a timeout, an
HTTP status), never from the service's answer, which can repeat the private text that was sent.
Here a confirmed create got no answer, so nobody yet knows whether the story exists:

    {"n":5,"time":"2026-12-04T17:29:31Z","action":"failure","target":"KAN (new story from entry 4)","actor":"Tom Carter via audit-log-demo.py","outcome":"create outcome unknown: no answer within 2 s (timeout); nothing retried","confirmed":"yes, Tom Carter typed code df42bded 76 s after the preview","refs":{"preview":4,"payload":"df42bded4472"},"prev":"f80879af9a12b521b074c96f1c46fe0b3f71f80d605e4fc365ee9256e3bf57fd"}

A send the person did not confirm is a failure too, saying why:

    {"n":3,"time":"2026-12-04T17:29:58Z","action":"failure","target":"KAN (new story from entry 2)","actor":"Tom Carter via audit-log-demo.py","outcome":"not sent: nothing was typed","confirmed":"no, nothing was typed","refs":{"preview":2,"payload":"ed0e772f82d3"},"prev":"90c85df706ef65ae8adb83ab5328e3e2207faf08c2a6ddfc754ddbd064575ca2"}

**recovery**: after a failure, finding out what really happened and settling it, without sending
again. It names the failure and the preview whose payload it compared against.

    {"n":6,"time":"2026-12-04T17:29:31Z","action":"recovery","target":"KAN-9","actor":"Tom Carter via audit-log-demo.py","outcome":"found KAN-9 by marker label gtq-326b7692; read back matches the payload previewed in entry 4; key recorded; not created again","confirmed":"not needed (no new write)","refs":{"failure":5,"preview":4,"payload":"df42bded4472"},"prev":"073f5bdcbd37ebba6ff5b35ace67e43b56fda8ff17d4c1ff71cbfa2539365daa"}

If the recovery's own check cannot reach the service, that is logged as a failed read that names
the failure in `refs.failure` (`recovery check for entry 5 failed: ...; nothing sent again; a
person decides what next`), and the run ends "not settled". The person then looks in Jira and
records what they found with `settle`, which adds the recovery entry, linked to the failure and
its preview:

    .venv/bin/python participant/tools/audit-log.py settle <log> --failure 5 --target KAN-9 \
        --outcome "checked Jira by hand: KAN-9 exists and matches the preview; not sent again"

`settle` is for a real tracker that a person can still look in. The demo's fake Jira starts empty
and ends with the run, so after a demo run there is nothing left to check: leave that log "not
settled" (which is true) rather than record an answer nobody could verify.

If the person later finds a different answer, a second `settle` with `--corrects <the first
recovery's number>` replaces it; without that, the tool refuses a second answer for the same failure.

A Ctrl-C, a closed terminal window or a stop signal while a send is under way takes effect once
the send's entry is written (the send gives up after 2 seconds). Before sending, the tool also
checks that the log will accept the entry. If the entry still cannot be written after Jira has
answered (the log refuses it, or the disk is full), the run stops at once with a WARNING to record
the new key, or the marker label to search for, by hand. If a read, preview or recovery entry
cannot be written, or a stop lands before it is, the stop message names that step and says it is
not in the log. A forced kill (`kill -9`) or a power cut
at that exact moment could still leave a story without its entry; nothing inside the run can catch
those.

## Corrections

An entry is never changed, even when it turns out to be wrong. The correction is a new `read`
entry with the same target: the person looks again and records what is actually true, naming the
entry it corrects (the outcome is the sentence they type):

    .venv/bin/python participant/tools/audit-log.py correct <log> --corrects 1 --target KAN-7 \
        --outcome "re-read KAN-7: status is In Progress; entry 1 said To Do"

which adds an entry like this one (an illustration added to a scratch copy of the declined-run
log, not part of the evidence; it was run by an agent, so the actor says so):

    {"n":4,"time":"2026-12-04T17:30:22Z","action":"read","target":"KAN-7","actor":"Claude Code (agent), asked by Tom Carter","outcome":"re-read KAN-7: status is In Progress; entry 1 said To Do","confirmed":"not needed (read)","refs":{"corrects":1},"prev":"356c529f66597f31f355c0ebf14a24dc5db3b1a40dae34edc949b5e4437cb07a"}

The sentence typed into `correct` or `settle` may hold only:

- the letters A-Z (no accented letters), digits and spaces;
- the punctuation `. , ; : ( ) ' / -`, with a space after every `:` (a clock time like 3:15 is fine).

No word of 8 or more characters may contain both letters and digits, the way a password does (keys
like `KAN-12` and marker labels are fine), and no value may sit next to a word like password,
token, key, PIN or login: a value mixing letters and digits (4 or more characters) within three
words of it, or 4 or more digits right after it or after "is"/"was" ("password changed to
hunter2" and "the PIN is 4829" are refused; "token KAN-12 linked" and "secrets: 2 found in 2026"
are fine). So pasted JSON, a command line, an address, or a setting written with `=` is refused
before the credential scan runs; a `name: value` setting is left to the scan.

## How an edit or removal is caught

`audit-log.py check <log>` re-computes everything and names the first place the log stops being
what was written:

| Someone... | The check reports, for example |
|---|---|
| edits an entry other than the last (even one character, or a trailing space) | `chain broken at entry N+1`: the next entry's `prev` no longer matches |
| edits the last entry | `the last entry was changed` (its fingerprint no longer matches the latest-entry record) |
| edits the header | `chain broken at entry 1` |
| removes an entry in the middle | the numbering skips (`says it is entry 4`) and the chain breaks |
| removes the last entry | `the log ends at entry 5, but the latest-entry record says 6 entries were written` |
| reorders entries | the numbering and the chain break, and a write may point at a later preview |
| sets a time earlier than the entry before, or an impossible date | `out of order`, or `not a real UTC time` |
| removes the latest-entry record | `the latest-entry record is missing` |
| changes the line endings (an editor, or Git's line-ending setting) | `the log has a carriage return` |
| puts in bytes that are not UTF-8 text | `not valid UTF-8 text` |

The tool also **refuses to add** an entry to a log that fails its check, so a tampered log cannot
be quietly extended. It refuses an entry that is missing a field, breaks a rule above, or holds a
credential. Anything the checker prints from the log itself is shown with escapes, so a tampered
log cannot send control codes to the terminal to fake a result. An edit that breaks an entry's JSON
or a field name is reported as that first ("not valid JSON", "does not have exactly the fields"),
rather than as a broken chain. A line longer than 2000 characters is refused before anything else
is checked (the tool never writes one), and the latest-entry record is read only if it is an
ordinary file. The tool adds entries only to an ordinary file: a link put in the log's place is
refused, so an entry can never be written through it into some other file.

### Credentials

Every field of every entry is checked, on its own, for these shapes, masked or not. The message
names the kind, never the value.

**Caught:**

- **Known token and key shapes:** Atlassian, GitHub, Slack and AWS tokens and keys (an AWS key id
  has a digit after AKIA or ASIA), JSON Web Tokens, private keys, `sk-` API keys.
- **Authorization values:** an `Authorization:` header with a value (a scheme such as Bearer or
  Basic, or a value with a digit or symbol). A Bearer value of 6 or more characters that has a digit
  or one of `+ / = * _ ~ -`, or a `.` followed by more characters, or two capitals, or 16 or more
  characters. A Basic value that looks like base64 (8 or more characters with a digit or `+`; or
  mixing upper and lower case with two capitals; or ending in `=`).
- **Settings:** `NAME=value` or `NAME: value`, quoted or not (so JSON counts too), where the name is
  or contains, joined by `_` or `-`, token, secret, pass, password, passcode, passphrase, pwd, pw,
  credential(s), api key, access key or private key, or ends in password, passwd, token or secret
  after other letters. Examples: `JIRA_API_TOKEN=...`, `DB_PASS=...`, `dbPassword=...`,
  `"password": "..."`. After `:` the value must have a digit or symbol and not be 1 to 3 digits
  alone, or a list of such numbers (an HTTP status or a small count, as in "token: 401 from Jira",
  "Credentials: 401/403", "Tokens: 1,200 used"), and a bare `pass:` does not count. Also `key=` and `pass=`.
- **Passwords in sentences and addresses:** the word password or secret followed (or after `:`,
  "is" or "was") by a value mixing letters and digits, or by 4 or more digits; a user name and
  password together in a web address (the name, a colon and the password just before the `@` and
  the host, with or without `https://` in front), or after `-u` on a command line.
- **Masked or shortened values:** `***`, `ab12**`, `••`, `ab12...` (but a number with a unit, as in
  "after 120s...", is a cut-off sentence and passes).
- **Private values:** a Jira site address; any 6 characters in a row of a token set in the
  environment (`GTQ_JIRA_TOKEN` and others).
- **Random-looking runs** (target, actor, outcome and confirmed only): 20 or more letters and digits
  mixed, with or without `+ / = _ -`, or 32 or more upper- and lower-case letters. This is what keys
  and tokens look like, including AWS secret keys.

**Passes** (ordinary words): "HTTP 401 (bearer token rejected)", "Jira rejected the bearer token.",
"HTTP 401 (Basic Authentication refused)", "did a basic read/write check", "Authorization: denied by
Jira", "Credentials: rejected by Jira", "Token: invalid", "the secret was 3 days old", "tests pass:
12 of 12", "token: 401 from Jira", "Tokens: 1,200 used", "the ASIAPAC team", "password reset story",
"key: KAN-9 recorded", "timed out after 120s...".

**Limits:**

- A full Git commit hash is refused as a random-looking value, because some real keys look exactly
  like one. Write the short 7-character form instead.
- A letters-only password after `NAME:` passes (`pass: hunter`), because a single word after a
  colon is usually ordinary text ("Token: invalid"). So does a passphrase made only of words
  (`correct-horse-battery-staple`).
- A sentence that describes part of a credential in words gets through the scan (in a typed
  `correct` or `settle` sentence, "the token ends in 9fZq" is refused only because a value sits next
  to the word token; "it ends in nine f" would pass). That is why the demo never puts anything that could hold one (an error body, a request
  header, an item's text) into an entry, and why a person typing a `correct` or `settle` sentence
  must not describe a credential at all.

### How to verify

From the repository root:

    .venv/bin/python participant/tools/audit-log.py check participant/context/audit-log-all-events.md

checks the whole log and its record and ends `CHECK PASSED` with the last entry's number and
fingerprint (for example `last entry 6:4cf06ebc0712`). Save that pair; later,

    .venv/bin/python participant/tools/audit-log.py check participant/context/audit-log-all-events.md --expect 6:4cf06ebc0712

also fails if entry 6 or anything before it was rewritten, even with the record rewritten to match.

    .venv/bin/python participant/tools/audit-log.py prove-append-only participant/context/audit-log-all-events.md

tampers with copies in the ways above, shows each one caught or refused, and shows the real log's
fingerprint unchanged (its output is saved as the evidence file `append-only.txt`).

## What it cannot catch alone

- **Someone who changes the latest-entry record along with the log.** For example, they cut off
  the last entry and rewrite the record to match, or edit an entry, re-compute every later `prev`
  and rewrite the record. The log then checks clean.
- **Someone who deletes both files and starts a new log.** Every log has the same header, so a new
  log looks like a first one.

To catch either, keep the last entry's number and fingerprint somewhere they could not change: the
append-only proof prints it, Git keeps the committed copy, and `check --expect N:<fingerprint>`
compares against it.

- **A run that stops between writing an entry and its record.** The tool takes the entry back if
  the record cannot be written, but a crash or power cut at that exact moment leaves one entry the
  record doesn't know. The check then fails, and the tool refuses to add more (it cannot tell a
  crash from an entry added by hand). It fails closed: a person keeps that log as it is and starts
  a new one.
- **Fingerprints of short, guessable content.** Previews and writes carry the payload's fingerprint,
  and the marker label is one too. A fingerprint cannot be turned back into the payload, but someone
  who could guess a short payload exactly could check a guess against it. The sample's payloads are
  made up.
- **Whether a marker label belongs to its payload.** The marker label is a fingerprint of the
  story's fields, taken before the label is added, so the checker cannot recompute it from the log;
  it relies on the demo, which builds both from the same story.
- **Who typed the code.** The demo asks for the code at a terminal and refuses piped input and a run
  by Claude Code. A program that fakes a terminal and hides that it is an agent could still type
  it. The wait recorded with each `yes` (a person takes seconds to read a preview; a script takes
  none) is what lets a reader judge that; the checker refuses a wait longer than the entries' times
  allow, but it cannot tell a slow script from a person.
