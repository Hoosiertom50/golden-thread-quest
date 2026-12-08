# Design: creating a Jira story at most once, even after an interruption

For the jira-idempotent-create quest. Decided by Tom Carter; built with Claude (Claude Code), 12-08-2026.
The tool is `participant/tools/idempotent-create.py`. The recording script is
`participant/tools/idempotent-record.sh`.

The risk: a create reaches Jira, Jira makes the story, and then the answer is lost. That can be a
timeout, a crash or a closed laptop. A tool that treats "no answer" as "not created" sends it again, and
there are now two stories.

## How a creation is keyed

- **The key is the draft's own id**, for example `DR-001`. It is written in the draft (`draft id: DR-001`),
  given once and never reused.
- **It never comes from the title, the description or the file name.** Those change: fixing a typo in a
  draft keeps the same key, so a rerun still finds the first story instead of making a second.
- **Two drafts must never share an id.** If one did, the second would be "found" as the first. The
  tool refuses a draft with no id or a malformed one. Ids are handed out by the person writing the
  drafts, the next number each time. (`DR-002-changed.md` shares DR-002's id on purpose: it stands for
  DR-002.md after an edit, the same draft, to show a create refused when the draft changes after its
  preview.)

## Where the key is stored

- **In Jira:** the label `gtq-key-DR-001`, sent in the same request that creates the story. The key
  exists in Jira the moment the story does, so the story can be found even if nothing was saved
  locally. Labels starting `gtq-` are kept for this key; a draft may not use them.
- **Locally:** the result record `participant/context/jira/results/idempotent-create.md`. It has one
  row per draft id, holding the key label, the issue key, its identifier, the project, the site
  fingerprint, Jira's created time, when it was recorded, who confirmed it, the payload's SHA-256 and how
  it was recorded.
- **While a create is in flight:** a pending note, `participant/context/jira/idempotent/state/DR-001.pending.json`.
  It is written just before the POST. It holds the exact payload, its SHA-256 and who confirmed it,
  never a site name or token.
- **After it is recorded:** the pending note is kept for good as the sent note (`DR-001.sent.json`),
  with the story's key and identifier added. If the result record is ever lost or reverted, the next run
  reads the story back by that identifier and records it again, instead of creating. A sent note means
  the story exists, so if its label is missing the run stops and asks a person to put it back; it never
  suggests deleting the sent note.

## What a run does, in order

1. **The draft id is in the result record:** read the story back by its identifier, check the key label
   is still on it, search for the label to show only that one story carries it (a second one stops the
   run for a person), and compare it with the draft. Any difference is reported for a person to decide,
   such as a title changed by hand in Jira. Nothing is sent. No new preview is needed, because nothing
   will be sent.
2. **A pending note exists, or a sent note with no row in the result record:** a create was sent and
   its result isn't recorded. See below.
3. **Otherwise:**
   - the preview record must be unchanged, for this site, and at most 5 minutes old;
   - the payload is rebuilt from the draft now and must match the previewed one byte for byte;
   - the key label is searched for once more (found: record it, send nothing);
   - the person types the confirmation code;
   - the pending note is written, and the preview is used up (renamed `DR-001.preview-used.json`), so its
     code works once only;
   - one POST is sent;
   - the key and identifier are recorded at once, the note becomes the sent note, and the story is read back by
     its identifier and compared field for field.

## How an uncertain outcome is resolved

- **Only a clear rejection is certain.** A 400, 401, 403, 404, 413 or 429 answer means Jira turned the
  request down (a bad field, no permission, too large, too many requests), so nothing was created: the
  pending note is removed and the run says so.
- **Any other answer that isn't 201 created is never retried.** That covers no answer, a request timeout
  (408), a redirect (3xx) or a server error (5xx). Jira may have made the story before the
  answer went wrong. The run says the outcome is unknown and stops. The pending note stays, so the next
  run can't send a second create.
- **The next run searches for the key label before anything else** (or, when a sent note already names
  the story, reads it back by that identifier; a story moved since then is recorded under its new key).
  Jira's search can lag a few seconds behind a create (seen live in the jira-create-story quest and again
  in this quest's recording), so a search that finds nothing is repeated: four searches, about 10 seconds
  apart.
  - **Found once:** the earlier create landed. The story is read back by identifier, compared with the
    payload that was sent, and recorded, and the note becomes the sent note. Nothing is sent.
  - **Found more than once:** stop with **STOPPED, A PERSON MUST LOOK**; nothing is sent.
  - **Still not found:** stop and send nothing. The person looks for the label in Jira by hand. Only
    if it truly isn't there do they delete the pending note, then preview and create again (the earlier
    preview was used up when the create was sent).

## What happens if the search for the key itself fails

A failed search (an error, a refusal or no answer) is never read as "not found", and nothing is sent.

- **Preview:** the preview stops with **COULDN'T RUN**; nothing is written and no code is given.
- **Recovering from a pending note:** the run stops with **STOPPED, OUTCOME UNKNOWN** and keeps the pending
  note. The person runs it again later or checks Jira by hand.
- **Just before a create:** the run stops with **COULDN'T RUN** before any note is written or anything is
  sent.
- **A sent note already names the story:** the story is read back by that identifier and recorded; the
  failed double-check search is reported, and the next run repeats it.
- **Rerunning a draft that is already recorded:** the story is read back by identifier first; if the search
  for its key then fails, the run stops with **STOPPED, OUTCOME UNKNOWN**, because it can't show the story
  is the only one. Nothing is sent.

The rule throughout: **when you can't tell whether a write happened, don't write
again; find out first.** A duplicate is harder to undo than a short wait.

## The controls around the one write (as in the jira-create-story quest)

- **Preview first:** GET requests only. It shows the site (masked as `<site>.atlassian.net` with its
  fingerprint; the name is shown on the person's screen only), the project, the exact payload, Jira's
  required fields, the "Create issues" permission and the duplicate check (local record, key search, same
  title). It also takes a before-and-after snapshot of the project to show nothing changed.
- **Confirmation:** the first 8 characters of the preview's fingerprint (SHA-256 of the site
  fingerprint, project, draft id, payload SHA-256 and preview time), typed in the same terminal, in the
  same run as the write. A create is refused, with nothing sent, when:
  - no code is typed;
  - the code is wrong;
  - the draft changed after the preview;
  - the preview is more than 5 minutes old;
  - the project isn't on the sandbox allowlist (`participant/context/jira/sandbox-allowlist.md`). This
    is checked before any request to Jira.
- **One at a time:** a lock on the state folder refuses a second preview or create while one is running.
- **The permission check and the write use two tokens of the same account.** The preview checks
  "Create issues" with the read-only token; the write uses the separate write token. The write token's
  own scope is proven only by the write itself, and if it lacked the right, Jira's 401 or 403 is a clean
  rejection: nothing created.

## Limits

- **The key relies on the label staying on the story.** If someone removes `gtq-key-DR-001` in Jira, a
  rerun with a local record still finds the story by its identifier. It then stops and asks a person
  instead of guessing. Without a local record, a removed label means the story can't be found by
  search, so the pending or sent note is what prevents a second create: the run stops rather than
  sending (a sent note also names the story by its identifier). If the local record and notes were
  lost as well, a second create would be possible; that is the limit. The same holds when a run found
  the story by its key before creating: nothing was sent, so no note was written, and the result record
  is then the only local trace (a new preview's same-title check is the last guard).
- **The search lag is handled by waiting, not by certainty.** If Jira's search lagged longer than the
  retries, the run stops instead of creating. It is safe, but a person has to look.
- **The key is unique only within this project and these drafts.** Another tool using the same label
  scheme on the same project could collide; the label's `gtq-key-` prefix makes that unlikely, not
  impossible.
