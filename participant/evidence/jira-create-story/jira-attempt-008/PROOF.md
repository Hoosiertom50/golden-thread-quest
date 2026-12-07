# Proof · jira-create-story

Attempt: `jira-attempt-008` (the app numbers attempts across all Jira quests, so the quest's
`attempt-001/...` paths are under `jira-attempt-008/` here).

Decisions by Tom Carter, from his answers to one question at a time; the tools and this page drafted with
Claude (Claude Code), 12-07-2026. Criteria are cited as **AC1** to **AC9**, in the quest's order.

## What was built

- **`participant/tools/create-jira-story.py`** (version 1.4.0), three commands:
  - `site-fingerprint`: the first 12 hex characters of the SHA-256 of the site name, for the allowlist.
    No request.
  - `preview <draft>`: the sandbox allowlist first, before any request; then quest 36's verified preview
    (`preview-jira-story.py`, **imported unchanged**): field citations, Jira's required fields and our
    team rules, the permission check, the duplicate search, the exact payload, a before-and-after
    snapshot of KAN, GET requests only. Then one label added by this tool, the **marker**
    `gtq-<8 hex>`, so the story can be found again if its key is never recorded; then the final payload,
    its SHA-256 and the **preview fingerprint** (SHA-256 of the site fingerprint, project, payload SHA-256
    and preview time). Its first 8 characters are the **confirmation code**. Saved locally as
    `new-story/create-preview.json`. Nothing is sent.
  - `create <draft>`: one create at a time (a lock on the new-story folder); the allowlist; the preview
    record (unedited, at most 15 minutes old); the local result record (a rerun stops here); the payload
    rebuilt now and compared with the preview; a read-only search for the marker; the person types the
    code at the terminal; **one POST** with a separate write token; the key and identifier written at
    once; the story read back **by identifier** and compared field for field.
- **`participant/tools/create-story-record.sh`**: run by Tom in his own terminal to record the three
  logs. Each step stops the run unless the tool prints the expected result line. It refuses to run
  under an agent, without a terminal, or once a story is recorded.
- **`participant/context/jira/sandbox-allowlist.md`**: one row, Tom's site fingerprint + KAN. Only Tom
  edits it (he pasted the fingerprint himself).
- Two test drafts: `new-story/draft-changed.md` (no label, so a different payload) and
  `new-story/draft-demo.md` (project DEMO, not on the allowlist).

## Choices (Tom's)

1. **Who writes:** the tool, only in Tom's terminal, with a **new write token** Tom made for this quest
   (Jira work items read and write only, 7-day expiry, revoked once this quest is verified), and only
   after Tom types the code. Claude built and tested it against a fake Jira and never ran it with a real
   token. The read-only token from the earlier quests is unchanged and does every read.
2. **Confirmation:** two steps, preview then create. The code is tied to the preview fingerprint and
   expires after **15 minutes**.
3. **The site** is shown on Tom's screen only (written to the terminal, never to the output the logs
   keep); logs and files show `<site>.atlassian.net` and the site fingerprint.
4. **Allowlist** rows are site fingerprint and project together, so the same key on another site is
   refused.
5. **No duplicate:** the local result record first, then the marker label searched in Jira.
6. **The marker** is added after quest 36's preview, shown in the preview, and covered by the code.

## Where the important artifacts are

| Quest proof | Path |
| --- | --- |
| local-link | `participant/context/jira/new-story/linked.md` |
| create-story-preview | `participant/evidence/jira-create-story/jira-attempt-008/logs/preview.txt` |
| create-story-confirmation | `participant/evidence/jira-create-story/jira-attempt-008/logs/confirmation.txt` |
| create-story-result | `participant/context/jira/results/create-story.md` |
| create-story-rerun | `participant/evidence/jira-create-story/jira-attempt-008/logs/rerun.txt` |
| proof-narrative | this file |

## Results, by acceptance criterion

All runs were against the real sandbox (project KAN) on 12-07-2026, 10:15 to 10:32 AM, recorded by
`create-story-record.sh` in Tom's terminal.

- **AC4 (preview, nothing written before confirmation).** `preview.txt` shows the site (line 8), the
  project and target (lines 74 onward), the exact payload byte for byte and its SHA-256 `7cc1e347…`
  (line 111), the fingerprint and code (lines 113–114), and "Only GET requests were made" (line 69).
  The before-and-after snapshots of KAN are the same (lines 11, 66–67).
- **AC5 (permission and duplicate checks).** Jira's answer for the signed-in account: "Create issues: yes;
  Modify reporter: yes" (`preview.txt:20`). Quest 35's duplicate search: "Likely duplicates: none"
  (`preview.txt:26`). Before the write, the create also searched Jira for the marker: none
  (`confirmation.txt:340`).
- **AC6 (sandbox allowlist).** Every run checks the allowlist before any request
  (`preview.txt:7`). Project DEMO was refused with **no request made** (`confirmation.txt:151–152`).
- **AC7 (confirmation tied to the fingerprint, refused, expires).** Four refusals, nothing sent:
  1. no code typed, refused (`confirmation.txt:79–80`);
  2. a changed draft: the rebuilt payload's SHA-256 differs from the preview's, refused
     (`confirmation.txt:147–148`);
  3. project DEMO, refused (`confirmation.txt:151–152`);
  4. the preview older than 15 minutes, refused with no request made (`confirmation.txt:156–157`). The
     script really waited; no clock was faked.

  Then a new preview gave code `342aa721` (`confirmation.txt:267`), and Tom typed it in the same
  terminal, in the same run as the write: "Tom Carter typed code 342aa721 85 s after the preview"
  (`confirmation.txt:343`).
- **AC1 (created story equals the preview, field for field).** See the next section.
- **AC2 (key and identifier written locally).** "CREATED: KAN-15 (identifier 10056)", then the result
  record was written **before** the read-back (`confirmation.txt:344–345`). Exactly one write: "Writes
  made: 1 (POST …)" (`confirmation.txt:357`).
- **AC3 (matched by identifier).** The story was read back with `GET /rest/api/3/issue/10056`, and Jira
  returned KAN-15 with id 10056 (`confirmation.txt:346`). `linked.md` records the match by identifier.
- **AC8 (result record).** `results/create-story.md` holds the key KAN-15, identifier 10056, project
  KAN, the site fingerprint, Jira's created time (2026-12-07T10:32:02.453-0500), the time recorded,
  the confirmer ("Tom Carter typed code 342aa721 85 s after the preview"), the payload SHA-256 and the
  marker.
- **AC9 (no duplicate on rerun).** The whole approved workflow ran again (`rerun.txt`): preview, then
  create. Create read the result record, asked for no code, read KAN-15 back by identifier (all fields
  the same), and made two GET requests and no write: "RESULT: no duplicate; KAN-15 already created and
  matches the preview; nothing sent" (`rerun.txt:123–135`).

## How the created story was verified to equal the preview (AC1)

1. **The payload sent is the payload previewed.** Create rebuilt the payload with quest 36's unchanged
   code and compared its SHA-256 with the preview record's: the same, `7cc1e347…`
   (`confirmation.txt:339`). The code Tom typed is derived from that SHA (through the fingerprint), so
   an approved code can't send a different payload (refusal 2 shows the opposite case).
2. **What Jira stored equals what was sent.** Straight after the create, the tool read the story back by
   its identifier and compared every field the payload sends: project, issue type, summary,
   description, labels and reporter. All six were "same" (`confirmation.txt:347–353`; the table in
   `linked.md`). Labels are compared as a set. The description is compared as the **whole document**
   (formatting and links too, not only its words), leaving out only node IDs Jira may add itself.
3. **It still matched later.** The rerun read it back again a few seconds later: all six fields the same
   (`rerun.txt:124–131`).

Fields the payload doesn't send (key, status, created time) are filled in by Jira and aren't compared.

## Reflection: what happens locally if the write succeeds but recording the key fails?

In Tom's words: **the story exists in Jira, but locally there's no key.** That's the scenario this quest
warns about: a tool that trusts only its local files would see no key and create the story again.

What this tool does next (Tom predicted it before seeing the code path): the next `create` reads the
empty result record, then **searches Jira for the marker label**. If Jira's search shows the story, the
tool writes its key and identifier into the result record ("reconciled") and sends nothing. **If Jira's
search is still lagging, it refuses** until Jira catches up. A local note (`create-pending.json`),
written just before the POST and cleared only once the key is recorded, blocks a second POST, so the
tool never mistakes "not searchable yet" for "not created".

This run showed the lag is real. In `rerun.txt`, seconds after the create, Jira's search still reported
"14 item(s) in KAN; newest key KAN-14" (lines 12 and 67), without KAN-15. A search alone would have
said the story didn't exist. The rerun was safe because it read the local result record first.

## Stretch goals

- **Compare the stored story with the preview automatically:** done (the field-for-field read-back
  above).
- **Handle a timeout where the creation may or may not have happened:** done. A timeout or a server
  error (5xx) is reported as "outcome unknown" and never retried; the pending note blocks another POST,
  and the next run reconciles by marker. Tested against a fake Jira only (we didn't break the real one
  on purpose).

## How to reproduce the behavior

With `GTQ_JIRA_SITE`, `GTQ_JIRA_EMAIL`, `GTQ_JIRA_TOKEN` (read) and `GTQ_JIRA_WRITE_TOKEN` loaded with
`read -rs NAME && export NAME`, in a person's own terminal, from the repository root:

```
.venv/bin/python participant/tools/create-jira-story.py site-fingerprint   # paste it into the allowlist
.venv/bin/python participant/tools/create-jira-story.py preview participant/context/jira/new-story/draft.md
.venv/bin/python participant/tools/create-jira-story.py create participant/context/jira/new-story/draft.md
bash participant/tools/create-story-record.sh   # all three logs (about 17 minutes, including the wait)
```

Running `create` again now changes nothing: it finds KAN-15 in the result record.

## What was tested or validated

- **The real run** (above): four refusals, one create (KAN-15; KAN had 14 items, newest KAN-14, before it),
  one rerun that sent nothing.
- **A fake Jira**, in a scratch copy of the repository (not part of this hand-in), with the HTTP layer,
  the code prompt and the clock replaced. Every path ended with exactly one story:
  - preview; wrong, empty and expired codes; a changed draft; a project off the allowlist;
  - the approved create, then a rerun;
  - a timeout, a 503 and a 400; a failure writing the result record (reconciled by marker on the next
    run); search lag (refused until found);
  - two creates at once (the second refused);
  - a pending note for another site or project;
  - a story changed after the create, including bold formatting in the description (reported as
    different);
  - a fake e-mail or token echoed back by Jira (hidden in every file).

  The full recording script was also run against the fake: three logs, no fake secret in any file.
- **Reviews:** three rounds by independent reviewer agents, then three Copilot rounds (4, 3 and 0
  findings). Every finding was reproduced before it was fixed; the last round had none open.
- **App gates:** `local-data/pre-submit-check.py` (the app's own secret and proof scans): clear.
- **Quest 36's files** (`preview-jira-story.py` and its imports) were not edited.

## Remaining limitations

- **The code prompt can land mid-line on screen.** The tool writes the prompt straight to the terminal
  (so it never enters the logs) while the rest of its output goes through the logging pipe, so the
  prompt can appear in the middle of other text. In this run Tom didn't spot the first prompt for about 13
  minutes (refusal 1 started at 10:15 AM, refusal 2 at 10:28 AM). It affects the screen only, not the
  logs or what is sent; refusal 2 still ran inside the 15 minutes (13 min 46 s after the preview), so it
  was refused for the changed payload, not for age. It wasn't changed after the
  recording, because the logs must come from the code handed in. The fix would be to flush the output
  before prompting, and repeat the prompt on its own line.
- **Recovery needs the same permissions as the preview.** The rerun rebuilds the payload with quest 36's
  preview before it searches for the marker. If the account loses "Create issues" (or "Modify
  reporter") after a create whose outcome is unknown, the rerun is refused before it can find and
  record the story. Nothing is sent and the pending note keeps blocking; recovery waits until the
  permission is back, or a person records the key by hand.
- **Jira can't refuse a repeat by itself.** Its create API has no idempotency key, so the protection is
  ours (the result record, the marker, the pending note). A create made outside this tool isn't
  covered.
- **What the preview can't show:** values Jira fills in (key, status, created time) and what automation
  rules do afterwards. If automation changed the story before the read-back, the comparison would show
  it as different.
- **The local duplicate search** covers the saved records only. Jira items not saved locally are named
  as "not searched" (quest 36's rule).
- **Hand-edited local files** (the preview record, the result record, the pending note) are checked
  where it matters (an edited preview record is refused by its fingerprint), but not guarded against
  every edit.

## Sensitive values

No token, password, session cookie, site name, sign-in e-mail or cloud ID is in this repository or these
logs. Tokens were loaded only in Tom's terminal (`read -rs`). The site appears as `<site>.atlassian.net`
and its fingerprint. People appear by their opaque account ID, except the confirmer, who is named
because the result record requires it. The story is synthetic (a menu feature for the sample app). The
write token is revoked once this quest is verified.
