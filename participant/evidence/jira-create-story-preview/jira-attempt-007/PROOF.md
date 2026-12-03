# Proof · jira-create-story-preview

Attempt: `jira-attempt-007` (the app numbers attempts across all Jira quests, so the quest's `attempt-001/...`
paths are under `jira-attempt-007/` here).

Decisions by Tom Carter, from his answers to one question at a time; the tools and this page drafted with
Claude (Claude Code), 12-03-2026.

## What was built

- **The draft**, `participant/context/jira/new-story/draft.md`: a new story for project KAN, one
  `field: value` line per field, and for each value a `source field:` line saying where it came from:
  a file and line in this repository, or, for the project, the issue type and the reporter, Jira itself
  (checked against Jira's answers during the preview). The draft can set seven fields: project, issue
  type, summary, description, labels, parent and reporter. The story is quest 35's
  "Allergen labels on the menu" proposal, which that quest's duplicate search found no match for.
- **The preview**, `participant/tools/preview-jira-story.py`. It makes GET requests only, and in this order:
  0. finds the site's cloud ID (one GET to the site, not signed in; this is how quest 32's connection
     works, and when the private values are learnt so they can be hidden);
  1. takes a snapshot of KAN in Jira (the item count, the newest key, and every item's last update);
  2. reads the draft and checks it:
     - **Citations.** A cited file line must state the draft's value (labels: the same set) under that
       field's name (a summary may cite a proposal's "title:"; the duplicate-search citation matches the
       title as quest 35 logs it, with an emoji's own marks removed). A draft can't cite itself, anything the
       preview writes, this quest's own evidence folder (where the logs are written), nor a file through a
       link. A label may be listed only once. Only the project, the issue type and the reporter may
       cite Jira; their values are checked against Jira's answers in the later steps. The draft must be
       for a Story.
     - **Field lines in disguise.** Every line is also read as a reader would see it (HTML codes decoded;
       tags, headings, list and table markers and other marks removed; look-alike colons read as
       colons). A line that starts with a field's name and a colon but isn't exactly a field line is
       refused: "Parent:", "### parent:", "**parent:**", "| parent: |", "- [x] parent:", a look-alike
       letter, a hidden character.
     - **Layout.** A field line stands with only its source line under it, with a blank line or a heading
       before and after the pair (a browser shows the two as one short paragraph). So a field never sits
       inside other prose, a quote or a list item, and its value never runs onto a second line. A line
       is blank only if it holds nothing but spaces.
     - **Markdown that GitHub shows differently.** A draft holds no HTML, no HTML character code (such as
       "&#10;", a hidden line break), no code block, no footnote mark ("[^"), no GitHub math ("$...$") or
       emoji code (":name:"), no tab and no unusual space (such as a no-break space), and doesn't start
       with "---" (GitHub shows that as YAML front matter, a table). A field or source value holds no
       "~" (GitHub strikes text through).
     - **The rendered check.** Last, the draft is compared both ways with the draft as Markdown renders it
       (CommonMark, with GitHub's strikethrough and tables). Every field line the preview reads must show
       exactly on a rendered line, and every rendered line that reads as a field must be one the preview
       reads. This catches the remaining marks, such as emphasis or an escape, and "[parent](x): KAN-11",
       which shows as "parent: KAN-11". No field line a reader sees is silently dropped;
  3. reads Jira's own create metadata for a Story in KAN (every field on the create screen, which are
     required, their allowed values and defaults, every page of them), adds two team rules (a non-empty
     summary and description), and
     refuses with the reason if a required field is missing. Then come the checks that need those rules:
     a parent must be an existing epic in KAN, and the draft must cite the duplicate search, which must be
     quest 35's "none" result for the proposal titled as the draft's summary;
  4. reads the signed-in account, which is the reporter, by its opaque account ID;
  5. asks Jira for the account's "Create issues" permission (without it, the preview is refused, as a
     write would be) and "Modify reporter" (without it, the reporter isn't sent and Jira's default sets
     the creating account, or, if Jira gives the reporter no default, the preview is refused). The
     reporter is sent only when the draft gives one; a draft without one is refused today, because Jira
     requires the reporter, so this matters only if Jira stops requiring it. These come before anything
     is written, so a refusal writes nothing;
  6. runs the duplicate search with quest 35's own rules over a fresh catalog of every local record;
  7. builds the exact JSON a later write would send, with every field of Jira's create screen: what is
     sent, and what Jira fills in by default for the rest;
  8. takes the same snapshot again and compares it. Only if Jira's search shows no change and every request
     was a GET are `new-story/payload.md` and the catalog written; otherwise nothing is written, because the payload
     could be stale (the run then ends "not written"). Both files (and the log) must be ordinary files or
     not exist yet, checked before the run; the two are written as a pair, so if the catalog can't be
     written, the earlier payload is put back (if even that fails, the run says the new payload may still
     be there and must not be used).
- **The payload**, `participant/context/jira/new-story/payload.md`: the request (`POST /rest/api/3/issue`),
  the target project and issue type, a field-by-field table (value, the rule that requires it, its
  source), the checks made, and the exact JSON body with its SHA-256.
- **The catalog searched**, `participant/context/jira/new-story/catalog-searched.md`, built with quest 35's
  code from all 14 local records (KAN-1 to KAN-14). It is a new file, so quest 35's verified catalog stays
  exactly as its review approved it.
- **The recording script**, `participant/tools/preview-record.sh`, which records both logs and stops unless
  each step prints exactly the expected whole line.

## Tom's decisions

1. **The story:** quest 35's allergen proposal, citing it and quest 35's search result.
2. **Required fields from Jira itself:** read from the create metadata, not written down by hand.
3. **A real permission check:** ask Jira, and say plainly that the account's permission and this token's
   reach are different things (the token is used for GET requests only).
4. **Proof that Jira is unchanged:** a before and after snapshot, plus the list of every request made. (The
   request list, all GET, is what proves this run changed nothing; the snapshot shows that no one else's
   change was seen in Jira's search, which can lag: see Remaining limitations.)
5. **A team rule on top of Jira's:** a story must have a description. Jira accepts a story without one,
   which is how a story ends up with the right title and nothing else. A second team rule, a non-empty
   summary, was added in review round 5, so the preview never relies on Jira marking it required. Each
   requirement says which rule it comes from.
6. **The refused run leaves out the summary,** which Jira itself requires.
7. **Save KAN-1 to KAN-6 first** (read-only), so the duplicate search covers every item in KAN, and **build a
   new catalog** for this quest instead of changing quest 35's verified one.
8. **Client skill:** the new safe-work-creation skill (duplicate search, preview, permission check, then a
   write only on approval).

## How the payload equals what a later write would send (criteria 1 and 5)

- **One payload, built once.** The preview builds the JSON from the draft and Jira's answers, serializes it
  one fixed way (sorted keys, two-space indent, UTF-8, a final newline) and writes those bytes, with their
  SHA-256, into `payload.md`. A later write must send the bytes in `payload.md`, not rebuild them, and check
  their SHA-256 first; then the preview and the write can't differ.
- **The recording checks it.** After the preview, the recording script checks that the SHA-256 the run
  logged, the SHA-256 written in `payload.md`, and the hash of the JSON block inside `payload.md` are the
  same value.
- **No permission refusal a write would meet.** The preview stops (and writes no payload) if the account
  can't create issues in KAN; if it can't set the reporter, the payload leaves the reporter out and Jira's
  default sets the creating account. With the required fields and Jira's limits checked too, the payload
  written is one this account may send; it isn't a guarantee that Jira accepts it, since each value isn't
  checked against the field's full schema (see Remaining limitations).
- **Jira's own identifiers.** The issue type is sent by the ID Jira's create metadata gives for Story in KAN,
  the project by its key (checked against Jira's list of allowed values; the log says so, or says Jira gave
  no list), and the reporter by the account ID Jira
  returns for the signed-in account. Nothing is guessed.

## Where the important artifacts are

| What | Path |
|---|---|
| The draft | `participant/context/jira/new-story/draft.md` |
| The draft without its summary (refused) | `participant/context/jira/new-story/draft-no-summary.md` |
| The payload | `participant/context/jira/new-story/payload.md` |
| The catalog searched | `participant/context/jira/new-story/catalog-searched.md` |
| The preview run | `participant/evidence/jira-create-story-preview/jira-attempt-007/logs/preview-run.txt` |
| The refused run | `participant/evidence/jira-create-story-preview/jira-attempt-007/logs/missing-field-run.txt` |
| The preview | `participant/tools/preview-jira-story.py` |
| The recording script | `participant/tools/preview-record.sh` |
| The records | `participant/context/jira/stories/` |

## How to reproduce the behavior

From the repository root, in a terminal where `GTQ_JIRA_SITE`, `GTQ_JIRA_EMAIL` and `GTQ_JIRA_TOKEN` are
loaded (`read -rs NAME && export NAME`; a read-only token is enough):

```
.venv/bin/python participant/tools/preview-jira-story.py participant/context/jira/new-story/draft.md
.venv/bin/python participant/tools/preview-jira-story.py participant/context/jira/new-story/draft-no-summary.md
bash participant/tools/preview-record.sh
```

## What was tested or validated

The final runs were recorded by Tom on 12-03-2026 at 2:21 PM with `preview-record.sh` and
`preview-jira-story.py` 1.13.7, against the real Jira sandbox (project KAN), with a read-only token loaded
in Tom's terminal. Both logs end "RUN COMPLETE". Line numbers below are in those two logs.

1. **The target project, issue type and every field are listed.** `logs/preview-run.txt` line 10 lists Jira's create
   metadata for a Story in KAN (20 fields; required by Jira: issuetype, project, reporter, summary; and our
   team rules), line 11 checks the project KAN and the issue type Story (ID 10009) against Jira's allowed
   values, and line 12 names every required field and the rule it comes from. `new-story/payload.md` shows
   each of the draft's fields with its value, rule and source, and every field on Jira's create screen
   with what happens if it isn't sent.
2. **A missing required field stops the preview with a reason.** `logs/missing-field-run.txt` line 12: "REFUSED: summary is
   required (Jira's create metadata for a Story in KAN marks it required), and the draft has no summary.
   Nothing was built; no payload was written." Lines 5 and 19-20 show `payload.md` had the same SHA-256
   before and after the refused run (the hash of the whole file, not of the JSON body inside it).
3. **A duplicate search result is shown.** `logs/preview-run.txt` line 22: "Likely duplicates: none. Recommendation:
   proceed (create the new item; a person decides)", over a catalog built in the run from all 14 local
   records (line 20), with the near misses listed and every KAN item in Jira covered (line 25: not
   searched: none). Line 13 checks the draft's citation of quest 35's own "none" result for this proposal.
4. **A permission check result is shown.** `logs/preview-run.txt` line 16: Jira's answer for the signed-in account in KAN,
   "'Create issues': yes; 'Modify reporter' (needed to send the reporter field): yes".
5. **The preview contains the exact payload, not a summary.** `logs/preview-run.txt` line 27 gives the SHA-256 and lines 28-60 print the exact request and JSON body a
   later POST would send, with its SHA-256 (81fa121f...); line 66 says `payload.md` was written with the
   same hash, and line 69, checked by the record script after the run, says the hash written in
   `payload.md`, the hash of the JSON block inside it and the logged hash are the same value.
6. **Running the preview changes nothing in Jira.** In both logs every request is listed and every one is
   a GET (`logs/preview-run.txt` lines 64-65, `logs/missing-field-run.txt` lines 16-17). The before and after snapshots of KAN (14 items, newest
   KAN-14, the same SHA-256 of every key and last update) match in both runs (before and after: `logs/preview-run.txt` lines 7 and 62, `logs/missing-field-run.txt` lines 8 and 14; the verdict: `logs/preview-run.txt` line 63, `logs/missing-field-run.txt` line 15),
   with the limit that Jira's search can lag a few seconds behind a change (see Remaining limitations).
7. **Source citations are included.** `draft.md` gives a source line for every field with a value, and
   `logs/preview-run.txt` line 9 shows each file citation was checked against the line it cites; the project, issue type
   and reporter cite Jira and were checked against its answers (lines 10-11 and 14). The same sources are
   in the payload's field table.

## Remaining limitations

- **What Jira does after the write isn't previewed:** fields Jira fills in itself (the key, the status, the
  created time) and anything an automation rule changes when the story is created.
- **The permission check is the account's, at preview time.** Permissions can change before the write, and
  the write quest must check again. The preview makes GET requests only; it doesn't check what the token
  itself could do (the token used here is a scoped, read-only one, but a token that can write would give
  the same output).
- **Jira's search can lag a few seconds behind a change** (Atlassian documents it as eventually
  consistent), so the before-and-after snapshot shows that no change by anyone else was seen, not that none
  happened in those seconds. That this run changed nothing rests on its request list: every request a GET.
- **The duplicate search reads the local records only,** so it is only as current as the last save; the
  preview compares Jira's list of items with the records and names any it couldn't search (none in this run).
- **The description is one plain paragraph.** The draft can't express lists, links or formatting yet, and a
  field's value must fit on one line (a second line is refused, not dropped).
- **Stricter than Jira on the reporter.** Jira marks the reporter required but fills it in by default; the
  preview follows the "required" mark, so a draft must say `reporter: the signed-in account` (a draft
  without it is refused rather than left to Jira's default).
- **Fields the draft can't set get Jira's defaults.** The payload lists every field on Jira's create screen
  and what Jira fills in for those not sent, but the draft format can only set the seven fields listed under
  "What was built"; if
  Jira ever requires another field, the preview refuses rather than guess it.
- **The duplicate search has time limits.** Quest 35's duplicate search, which this preview reuses as it
  was verified, slows down sharply on some long lines: a long run of Latin letters without a space (its
  check for web addresses takes about 1 second on 1,000 letters, about 10 on 2,000, and far longer beyond),
  or many "[" markers left unclosed. Links are not slow, and text in other scripts, such as Japanese,
  slows down far more gently (about 1.5 seconds at 8,000 characters without a space). So, with quest 35's
  code unchanged, a timer stops it once a limit is reached, wherever it is: one title or description may
  take at most 3 seconds (the draft's description over that is refused, exit 1; a saved story's means the
  run couldn't run, exit 2, naming the story) and the whole search at most 15 seconds (couldn't run, exit
  2, even if the draft's description was being read when that limit was reached). The times are measured on the computer running the preview, so a slower one reaches a limit sooner.
  Stopping part-way needs a timer signal, which macOS and Linux have; elsewhere the search and the
  rendered check (below) run to the end and are then refused or stopped if they took longer than their limits.
  A timer signal that arrives late, after its limit was switched off, is ignored.
- **A draft may be at most 65,536 characters** (about twice the description's limit in Jira), and the rendered
  check, which compares the draft with how GitHub shows it, may take at most 3 seconds: Markdown slows
  down sharply on some long runs of lines (16,000 characters of link definitions, "[a]: b", in a row take
  about 5 seconds), so a draft that takes longer is refused with that reason. An ordinary draft takes a
  few hundredths of a second.
- **Some prose is refused that a reader wouldn't take for a field.** A line starting with one to three
  words and a colon (such as "Note: this came from the menu review.") is refused as looking like a field.
  This is on purpose, the safe side: a reader can't then mistake such a line for a field the preview
  ignores. Write it without the colon.
- **The duplicate-search citation may be any file in quest 35's evidence folder,** not only its verified
  run log; the cited line must still be quest 35's exact "Likely duplicates: none." result for the
  proposal titled as the draft's summary.
- **A parent must be an issue type named exactly "Epic"** in Jira's list. A project that renamed its epic
  type would see a valid parent refused (KAN uses "Epic").
- Stretch goals not done: showing the difference from the nearest existing story, and validating each value
  against the field's full schema (beyond the checks the preview makes: required fields, the project, the issue type,
  the parent, and Jira's limits on the summary, a label and the description).

## The reflection: what would a reader of the preview still not be able to predict?

Tom's answer: Jira fills in the key, the status and the created time itself, and the preview wouldn't show
automation rules.

Both come from the same place: what Jira does at and after the moment of creation, which the preview never
sees. It reads Jira's create metadata (which fields exist, which are required, their allowed values and
defaults) and builds exactly what would be sent. The key (likely the next number in KAN), the starting
status (the first step of the project's workflow) and the created time only exist once Jira makes the story.
And an automation rule runs inside Jira after the story is created: one that assigns new stories or adds a
label would change the story a person approved, and nothing the preview reads says such a rule exists. So
the preview predicts the request exactly, but not the finished story; the write quest reads the story back
after creating it and compares it with the preview, which is where any such difference would show.

## Sensitive values

No token, password, e-mail address or person's name is in the draft, the payload, the catalog or the logs.
The site and cloud ID appear only as `<site>` and `<cloud id>`; the reporter appears only by its opaque
account ID, which the saved records already hold; the token is sent only in a request header and never
printed. The payload is saved exactly as built, so the preview refuses any draft value that holds the site
name, the sign-in e-mail or the token, and checks the payload file for them before writing it.
Every line the preview prints is checked before it is printed (the one exception is Python's own error for
a mistyped argument, which repeats only what was just typed: see review round 33), including for a private value in another form (a
piece of the token, other capitals, look-alike letters); such a line is replaced on screen by a note that it
was withheld, and the log is then not saved.
The participant's own name (Tom Carter, Tom) is on this page and in the sandbox project's name,
Tom-sandbox-quest, in the records.

## Reviews

In short: 23 rounds of three independent reviewers ran (a "breaker" that tries to make the
tool fail, a "grader" that checks it against the quest's criteria, and a "secrets" reviewer that hunts for
leaks), until a round came back
with no Critical, High or Medium finding (round 23), then 10 rounds of GitHub Copilot's code review on a practice pull
request (on Tom's own fork, separate from the hand-in) until a round raised nothing new (round 33). Every finding was reproduced in a scratch copy with a
fake Jira before it was fixed. The biggest themes: fields a reader would see but the preview wouldn't read,
quest 35's search slowing down on long lines (now time limits), and private values reaching the screen or a
log (every line is now checked before it is printed).

Start times are from the Claude Code session.

| Round | Started | Reviewers | Result |
|---|---|---|---|
| 1 | 12-03-2026 8:51 AM | breaker, grader, secrets | secrets clean; grader 1 High, 1 Medium, 3 Low; breaker 3 High, 4 Medium, 1 Low. All reproduced in a scratch copy with a fake Jira. Fixed: any field could cite "jira: ..." unchecked (now only the project, issue type and reporter, checked against Jira's answers); a draft could cite itself or a generated file (the new-story folder can't be a source); `--payload` could overwrite the draft (it must now be a payload...md file); citations were checked as substrings ("men" passed for "menu"; a cited line must now state exactly the value); "Parent:" with a capital, "- labels:" and a second description line were silently dropped (now refused); the preview said "previewed" when a write would be refused for lack of "Create issues" (now refused) or kept the reporter without "Modify reporter" (now left out, Jira's default sets it); text from Jira could add fake lines to the log (now escaped onto one line); odd Jira answers crashed (now "couldn't run"); the payload listed 7 fields of Jira's 20 (it now lists every field on the create screen and what Jira fills in by default); the refusal now comes before reading the account, as described; the duplicate-search citation is checked for "Likely duplicates: none."; PROOF cites criteria by number. |
| 2 | 12-03-2026 8:56 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 1 Medium, 2 Low (claims wider than the code); breaker 1 High, 2 Medium, 1 Low. All reproduced. Fixed: a draft naming another issue type (Task, Epic) built that type while the payload said "Story" (now only a Story is previewed); a parent that doesn't exist, or isn't an epic, was accepted (now checked against Jira's list of items and their types); the reporter was sent when the draft gave none (now only when it does); a file could cite itself through a hard link (citations must be ordinary files with one name); the duplicate-search citation accepted any "Likely duplicates: none." line (it must now be quest 35's run log, for the proposal titled as the draft's summary); fields in another form ("**parent:**", "1. parent:", "`parent`:", extra spaces) were silently ignored (now refused); a cited line under another field's name passed ("labels: menu" as a summary; now the line must name the field); wording in the draft and here now says Jira-sourced values are checked against Jira, and lists the seven fields. |
| 3 | 12-03-2026 9:00 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 3 Low (stale prose in the no-summary draft, the order of steps here, the reporter being stricter than Jira: all corrected); breaker 1 Medium, 2 Low, reproduced. Fixed: a line that displays as `parent: KAN-11` but holds a zero-width space, a full-width colon or a Cyrillic letter was silently ignored, so the story would lose its epic (every draft line is now checked for hidden characters, and field-like names are compared in their plain form and refused if they hold look-alike letters); a refused preview still rewrote the searched catalog (the permission check now comes before anything is written); a summary written with a decomposed accent was refused against its own identical source (cited values are now normalized like the draft's). |
| 4 | 12-03-2026 9:03 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 2 Low (wording: the "title:" exception and the no-default case, both added); breaker 1 Medium, 2 Low, reproduced. Fixed: on this Mac's disk, which ignores letter case, a draft could cite itself through `New-Story/`, and `--payload payload-D.md` could overwrite a draft named `payload-d.md` (files and folders are now compared by their identity on disk, not by spelling); a summary of emoji or rare characters could pass the 255 limit by Python's count while Jira, which counts them twice, would refuse it (the limit now counts as Jira does). |
| 5 | 12-03-2026 9:07 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 2 Low (the project check when Jira gives no list of allowed values, and reading only the first page of fields: both handled); breaker 1 Medium, 1 Low, reproduced. Fixed: field lines in still other disguises were read as prose and dropped (a Markdown heading, HTML tags or character codes, a table row, a backslash, colons that look like ":" but aren't, a combining mark first). Rather than add each one, every line is now reduced to what a reader sees, words and colons only, and refused if it starts with a field's name and a colon without being an exact field line. Also: a crash if Jira ever stopped marking the summary required (the summary is now also our own team rule). |
| 6 | 12-03-2026 9:12 AM | breaker, grader, secrets | secrets clean; grader 1 Medium, 3 Low; breaker 1 Medium, 1 Low; all reproduced. Fixed: an HTML tag inside a field's name (`p<b></b>arent:`) was replaced by a space, so the line wasn't recognised while a browser shows "parent:" (tags and Markdown marks are now removed without a space); a draft value holding the site name (or the sign-in e-mail) was hidden in the log but saved in plain text in payload.md (now refused, and the payload is scanned before it is written); a draft named catalog-searched.md was overwritten by the catalog (a draft can't be the catalog or a payload file); the docstring, the payload's checks line and the recording script's comment still said "one team rule" (now two); the no-summary test draft now says it is a test with the summary left out on purpose. |
| 7 | 12-03-2026 9:16 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 1 Low (a limitation understated what is checked; corrected); breaker 1 Medium, 2 Low, reproduced. Fixed: a field line inside a multi-line HTML comment or a code block changed the payload while the draft, as displayed, showed no such field (a draft now holds no comments or code blocks, so every field line a reader sees is one the preview reads, and no other); a `#word` line straight after a field line was skipped as if it were a heading, though Markdown joins it to the field (only a real heading, "#" and a space, is skipped now); a preview refused at its last check had already written the searched catalog (the catalog is now built in memory and written together with the payload, after every check). |
| 8 | 12-03-2026 9:19 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 3 Low (the duplicate-search citation was only checked when present: now required; decision 5 now notes the second team rule; the draft says the words after "jira:" only say where to look); breaker 1 Medium, reproduced: field lines inside other raw-HTML blocks (`<?...?>`, `<script>`, `<details>`) were read while a rendered draft hides them. Rather than refuse each kind, a draft now holds no HTML at all: any line with a tag, comment or similar is refused. |
| 9 | 12-03-2026 9:22 AM | breaker, grader, secrets | secrets clean; breaker 1 Medium and grader 1 Medium, both reproduced: Markdown could hide a field line the preview read (inside a link reference definition) or show a field line it didn't read (`[parent](x): KAN-11` renders as "parent: KAN-11"; the epic was silently dropped). Fixed by comparing both ways with the draft as CommonMark renders it: every field and source line the preview reads must appear exactly on a rendered line, and every rendered line that reads as a field must be one the preview reads; a field line also needs a space after its colon. Grader 2 Low, wording: payload.md now says values are sent in the form the exact payload shows, and the draft says labels are compared as a set. |
| 10 | 12-03-2026 9:29 AM | breaker, grader, secrets | breaker 1 High, reproduced: a link reference definition's title hid a parent and a reporter, and the same lines written into a prose sentence with "&#10;" (a character code for a line break) made the rendered check see them, though a browser shows one sentence; the hidden parent reached the payload. Fixed two ways: a draft holds no HTML character code, and a field line must follow a blank line or a heading (a source line may follow its field line). Grader clean on the 7 criteria with 2 Low, both fixed: a field line straight under prose, a quote or a list item showed inside it (the same blank-line rule now refuses it), and the tool's docstring now says labels compare as a set. Secrets clean with 1 Low, fixed: the catalog is now checked for private values before it is written, as the payload is. |
| 11 | 12-03-2026 9:33 AM | breaker, grader, secrets | secrets clean; breaker 1 High and 1 Medium, both reproduced. High: a line holding only a no-break space counted as blank to the preview but not to Markdown, so text a reader sees as part of the summary was left out of the payload, and prose could again sit right above a field. Fixed: a line is blank only if it holds spaces and tabs, and a draft holds no unusual space. Medium: GitHub's strikethrough (`~~words~~`, also single tildes) wasn't part of the rendered check, so struck-through words were sent. Fixed: the check renders GitHub's strikethrough and tables, and a field line holds no '~'. Breaker 2 Low false refusals, fixed: a character code must end in ';' to be refused (as Markdown reads them), and a heading may start with up to 3 spaces. Grader clean on the 7 criteria with 2 Low wording, fixed: text straight after a source line is now refused too, and the docstring says the duplicate-search citation is checked after the create metadata. |
| 12 | 12-03-2026 9:38 AM | breaker, grader, secrets | secrets clean; grader 1 Medium, reproduced: a footnote (`[^1]: parent: KAN-11`) shows on GitHub as "parent: KAN-11" while the preview didn't read it, so the epic was silently dropped. Fixed: a draft holds no footnote. Grader 1 Low, fixed: round 11 said a blank line may hold tabs, but every tab was already refused as a control character; a tab now has its own refusal, and a blank line holds only spaces. Breaker 2 Medium, reproduced: the same footnote, and GitHub-only marks inside a value (an emoji shortcode such as `:peanuts:`, a footnote reference, `$` math) that GitHub shows differently but the payload sends literally. Fixed: a field or source value holds none of '~', '[^', ':name:' or '$'. |
| 13 | 12-03-2026 9:42 AM | breaker, grader, secrets | secrets clean; grader 1 Medium, reproduced: a footnote inside a quote or list item (`> [^1]: parent: KAN-11`) still showed a field GitHub would list at the end of the page while the preview didn't read it. Fixed: a draft holds no '[^' anywhere. Grader 2 Low, fixed: the marks rule refused ordinary text (a time "10:30:00" and a lone "$5"), so an emoji must start with a letter or '+' and math needs a pair of '$'; PROOF step 2 now names only the marks this rule refuses and says the rendered check catches the rest. Breaker 2 Medium, both reproduced: GitHub math or an emoji code in a prose line (`$\text{parent: KAN-11}$`, `:memo: parent: KAN-11`) shows a field the preview didn't read (now refused on every line); and the payload and catalog were written before the after-snapshot, so a run where Jira changed, or the second read failed, still left a payload behind (they are now written only after the snapshot shows Jira unchanged and every request was a GET, and a --payload that isn't a regular file is refused at the start). |
| 14 | 12-03-2026 9:48 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 3 Low, all fixed: the catalog line said "saved with the payload" even on a run that wrote nothing (it now says saved if the run ends with Jira unchanged); "nothing in Jira was created or changed" followed "Jira unchanged: NO" on such a run (it now says this run created or changed nothing); a --payload that is a link was accepted (harmless, as the write replaces the link, but round 13's row says such a target is refused, and now it is). Two sentences here were also made easier to read (decision 5, step 5). Breaker 1 High and 1 Medium, both reproduced. High: a draft starting with a `---` block is shown by GitHub as YAML front matter, a table, so `!!str parent: KAN-11` showed a parent the preview didn't read, and a ` #...` YAML comment hid part of a value that was sent; a draft now can't start with `---`. Medium: when the catalog couldn't be written after the payload was, a failed run (exit 2) left a new payload behind; the payload, catalog and log targets are now checked before the run, the two files are written as a pair (the earlier payload is put back if the catalog fails), and if only the log can't be saved after a good preview, the output says so. |
| 15 | 12-03-2026 9:52 AM | breaker, grader, secrets | secrets clean; grader 1 Medium and 1 Low, both reproduced in a scratch copy. Medium: round 14's rollback removed a new payload by a path relative to the folder the command was run from, so run from elsewhere it could delete a file outside the repository and leave the new payload in place; it now works through the repository's folder, as every write does. Low: an earlier payload that wasn't UTF-8 made the rollback crash; its bytes are now put back exactly. Grader Low, readability: step 2 above is now split into short parts. Breaker: the same rollback Medium and Low (fixed above), plus 1 Medium, reproduced: a payload Jira would refuse previewed, a 300-character label and a 39,999-character description; Jira's limits (255 for a label, 32,767 for a text field) are now checked like the summary's. Testing that limit found a word without spaces of a few thousand characters made quest 35's duplicate search run for minutes (hours at 32,767); such a word is now refused (replaced in rounds 16-20 by time limits; see Remaining limitations). A failure reading Jira inside the preview now still takes the after-snapshot and prints a RESULT line. |
| 16 | 12-03-2026 10:04 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 3 Low, all fixed: the docstring said exit 2 means nothing was written, though a run whose log alone couldn't be saved has written the payload (it now says the output tells what was written); the rollback left a temporary file behind if putting the old payload back failed (it now removes it); the tool and this page gave different timing examples for long words (now the same), and the stretch-goal sentence pointed to checks not described above it. Breaker 1 Medium and 1 Low, reproduced. Medium: the 255-character word limit covered only the draft, so one long word in a saved story (from Jira, not the draft's writer) made every preview take over a minute (77 seconds for 4,000 letters); such a record now stops the run at once with a refusal naming its file. Low: when the payload and catalog couldn't be written there was no RESULT line; there is one now. |
| 17 | 12-03-2026 10:11 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 3 Low, all fixed: if putting the earlier payload back itself failed, the run still said nothing new was left behind (it now says the new payload may still be there); the 255-character word limit applied to saved stories as well, refusing records that only take about a second (saved stories now allowed 1,000, the draft kept 255; both replaced later in this round by the time estimate below); a long word in a saved story ended the run as "refused" (exit 1), though the draft wasn't at fault (it now ends "couldn't run", exit 2). The draft's opening paragraph was split in two for readability. Breaker 1 Medium and 2 Low, reproduced. Medium: the round 16 limit counted the characters between spaces, so a saved story with an ordinary long link or a paragraph of Japanese (both fast for quest 35) stopped every preview; the preview now estimates how long quest 35 will actually take on each text (measured against quest 35 itself) and allows the link and the Japanese text. Low: a saved story's title wasn't checked (a 4,000-letter title took 76 seconds); every text the search reads is checked now. Low: many stories each just under the limit could add up to minutes; the whole search now has a 15-second limit. |
| 18 | 12-03-2026 10:23 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 6 Low, all fixed: the estimate's accuracy claim now names where it holds (texts over a tenth of a second) and that the seconds are this Mac's; the 3-second limit is per title or description, as the code checks, not per story; the total-limit message now counts the draft too and names it when the slowest text is the draft's; the tool's description of its steps and exit codes now mentions the time limits; row 17 now says its word limits were replaced. Breaker 1 Medium, reproduced: the estimate was made on the text before quest 35 removes formatting and links, which can join short runs of letters into one long run (underlined or bold letters, or letters followed by a web address that quest 35 removes); a saved story ran 77 seconds and a draft 32 seconds while the estimate said under a second. The estimate is now made inside quest 35's search, on the exact text its slow step is about to scan, and the search stops before that step; every case now stops in a tenth of a second. |
| 19 | 12-03-2026 10:36 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 2 Low, both fixed: the draft's description was scanned twice (once when checked, once in the search), so a draft near the 3-second limit added about 6 seconds (the check now only estimates, without scanning); this page said Japanese text is not slow, though it slows down gently (now stated with a measured example). Breaker 1 Medium and 2 Low, reproduced. Medium: only the check for web addresses was timed, but other steps of quest 35's search also slow down on long lines (many "[status: " markers left unclosed): a saved story ran 75 seconds and a draft within Jira's limits about 7; the search now also runs under a real timer that stops quest 35 wherever it is slow, at 3 seconds for one text and 15 for the whole search (each case now stops at about 3 seconds, the draft's is refused). Low: quest 35's search for the description in a story file is also slow on many unclosed markers; the 15-second timer covers it. Low: a story whose title is too slow wasn't named; the story is now named by what quest 35 is reading. |
| 20 | 12-03-2026 10:52 AM | breaker, grader, secrets | secrets clean, with 1 Low, fixed: if the timer rang in the instant the search ended, its handler could stay set and print an error later (the clock is now always stopped when the search ends, however it ends). Grader clean on the 7 criteria with 7 Low, all fixed by one simplification it suggested: with the timer in place, rounds 17-19's estimate of quest 35's time was no longer needed, and it caused four of the Lows (the draft was read twice, so it could add about 6 seconds; the tool and this page disagreed about slower computers; a message said "took more than 3 seconds" on a run that took 1.7; the accuracy claim rested on this Mac's measurements). The estimate is removed: a timer alone now limits each title or description to 3 seconds and the search to 15, and the draft is read once, inside the search (too slow there is refused). The other three: the tool's step 6 and exit codes now describe the timer and read correctly, and the total-limit message no longer points at one record. Breaker (on the version before the simplification) 2 Medium and 1 Low, reproduced on the simplified version too. Medium: to name a slow story, the clock read and hashed every story file itself, so one unreadable file ended the run with no RESULT line, where quest 35 simply leaves it out; the clock now takes the names from quest 34's own list of the files it accepted, and reads no file. Low (same cause): a Finder copy ("KAN-14 copy.md") that quest 34 never reads could be named instead of KAN-14.md; now fixed. Medium: the draft had no size limit, and the rendered check on 512 KB of prose took 39 seconds; a draft may now be at most 65,536 characters. |
| 21 | 12-03-2026 11:11 AM | breaker, grader, secrets | secrets clean; grader 1 Medium and 2 Low, reproduced or confirmed in the code. Medium: round 20's statement that a draft at the size limit renders in under half a second "whatever the text" was wrong: Markdown slows down sharply on many link definitions ("[a]: b") in a row, and such a draft took 85 seconds; the rendered check now has its own 3-second limit and refuses with that reason. Low: a slow draft description read when the whole search's limit is reached ends "couldn't run", not "refused" (now stated). Low: a comment about the search sat above the draft size limit (moved). Breaker 1 Medium, the same as the grader's, reproduced (85 seconds, and 130 with the definition split over two lines); both forms are now refused in about 3 seconds. The breaker found no other slow step outside a time limit in about 50 kinds of text, and the earlier behaviour (Jira changed, rollback, refusals) is unchanged. |
| 22 | 12-03-2026 11:24 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 5 Low, all fixed: the tool's step 2, its exit codes and read_draft's description now name the draft size limit and the render time limit; this page now says the rendered check, too, can't be stopped part-way without a timer signal; row 15 now says its word limit was replaced; "twice" the description's limit is now "about twice" (65,536 is not exactly 2 x 32,767), and "over 5 seconds" is now "about 5" (measured 5.2). Breaker 1 Medium, reproduced: markdown-it catches every ordinary error around each link's address, so when the 3-second timer rang just then, the stop was swallowed and the timer didn't ring again; a slow draft was previewed after 6 to 32 seconds. The stop is now a BaseException (as Ctrl-C is), which such code doesn't catch; the timer rings again every quarter second until the work stops; and the rendered check or the whole search that ends over its limit is still treated as too slow. The same drafts are now refused at 3.2 seconds. |
| 23 | 12-03-2026 11:37 AM | breaker, grader, secrets | secrets clean; grader clean on the 7 criteria with 3 Low, all fixed: since round 22 the rendered check and the whole search are judged on leaving even without a timer signal, so "no limit without a timer signal" was no longer true (this page and the tool now say they run to the end and are then refused or stopped); one title or description that ended over 3 seconds without the timer ringing wasn't caught, and a late ring could be reported as the 15-second limit (both now checked on leaving and by the time); if the timer rang in the instant the rendered check ended, the repeating timer could stay on and stop the run later with an error (it is now always switched off). Breaker clean of Critical, High and Medium, with 1 Low, reproduced and fixed: if a time limit ran out at the very moment it was being switched off, the timer's signal could still arrive a moment later, after the default handler was back, and end the program (exit 142, "Alarm clock"; a stress test of 20,000 near-limit runs hit it within about 800). The default handler is now replaced by a harmless one when the timer is switched off, and a signal that arrives before a limit's own deadline (a late one from an earlier timer) is ignored rather than reported as too slow; the same stress test, used as the tool uses the limits (always switched off in a `finally`), then ran 8 times 20,000 with no failure. |
| 24 | 12-03-2026 12:33 PM | Copilot (practice review, round 1) | 2 High, 2 Medium, 2 Low. High: the before-and-after snapshot uses Jira's search, which Atlassian documents as eventually consistent, so "Jira unchanged: yes" claimed more than was checked (not reproducible on a fake Jira and not tested by writing to the sandbox; confirmed from Atlassian's documentation): it now reads "Jira unchanged in its search", and this page says the proof that the run changed nothing is its GET-only request list. High, reproduced: the record script's payload hash came out empty when shasum failed, so two empty hashes compared equal and the log said "unchanged" and "RUN COMPLETE"; a hash that isn't 64 hex characters now stops the recording. Medium, reproduced: a project, issue type or reporter citing a local line ("project: KAN") was always refused; it may now be cited under its own name. Medium, reproduced: Jira's list of issue types comes in pages, and Story on a later page was refused; every page is now read. Low (both fixed here): "nothing a write would be refused for" now says permission refusals only, and the GET-only preview is kept apart from what the token itself could do. |
| 25 | 12-03-2026 12:47 PM | Copilot (practice review, round 2) | All 6 round-1 findings shown resolved; 1 High and 3 Medium, all reproduced and fixed. High: a draft could cite a .txt file in this quest's evidence folder and name the same file as --log, so the log overwrote the cited source after the payload was written; a citation into that folder is now refused, before anything is written. Medium: "- [x] parent: KAN-11" (a task-list box) previewed with the line ignored, though GitHub shows it as a field; it is now refused. Medium: a summary with an emoji ("⚠️") was refused against its own "none" result, because quest 35 logs the title with the emoji's marks removed; it is now matched the same way. Medium: cited labels were compared with their counts ("menu menu" against "menu"); they are now compared as sets, and a draft that lists a label twice is refused with that reason. |
| 26 | 12-03-2026 12:59 PM | Copilot (practice review, round 3) | Round 2's High shown resolved, no open issues on the new code; 1 High in unchanged code, reproduced and fixed: when the citation into this quest's evidence folder was refused, the refusal log was still saved to --log, so if --log named the cited file it was overwritten all the same. Now that file is left as it was, and the run says the log wasn't saved (exit 2); any other log is saved as before. |
| 27 | 12-03-2026 1:08 PM | Copilot (practice review, round 4) | No open issues; its summary named two concerns without comments, both reproduced and fixed. A draft refused before its citations were checked (for example for a tab) still had its log written over a cited file named as --log, so round 3's guard is replaced by a general one: without --append, a log replaces only a file that is already a log of this tool or its record script, and any other existing file is left as it was (the run says so, exit 2). And "- [x] [parent](address): KAN-11" previewed with the line ignored; the rendered check now reads past a checkbox as GitHub shows it, so such a line is refused. |
| 28 | 12-03-2026 1:18 PM | Copilot (practice review, round 5) | No open issues; its summary named one concern without a comment, reproduced and fixed: the record script emptied its two log files before running, so another file at either name would be wiped even if the preview then refused. The script now stops first (exit 2) unless each is absent, empty, or already a log of the script or the tool. |
| 29 | 12-03-2026 1:23 PM | Copilot (practice review, round 6) | No open issues; its summary named one security concern without a comment, reproduced (with a made-up token) and fixed: a private value in another form, such as a 16-character piece of the token in a draft's file name, was printed to the terminal and caught only at the end (the log wasn't saved, but the line had been shown). Every line is now checked before it is printed and withheld if it fails; the log is still not saved (exit 2). |
| 30 | 12-03-2026 1:34 PM | Copilot (practice review, round 7) | No open issues; its summary named one concern, reproduced and fixed: the one message about the log file that is printed directly ("LOG NOT SAVED: <path> ...") showed a token piece in the --log file's name. That path is now checked first, and withheld if it holds a private value; the other direct messages print fixed text and placeholders only. |
| 31 | 12-03-2026 1:43 PM | Copilot (practice review, round 8) | No open issues; its summary named one concern, reproduced and fixed: after a successful save, quest 34's log code prints "Saved: <path>", so a token piece in the --log file's name was shown (exit 0). Now a --log name holding a private value is never used: the log isn't saved and nothing about it is shown (exit 2). The check runs just before saving, once the private values are known (they are learnt when the run connects to Jira; tested with a fake that learns them the same way); it replaces round 7's narrower fix. |
| 32 | 12-03-2026 1:52 PM | Copilot (practice review, round 9) | No open issues; its summary named one concern, reproduced and fixed: the private values are learnt when the run connects to Jira, but the arguments were checked before that, and one of quest 35's messages names a path ("... isn't an ordinary file"), so a token piece in the --payload path was printed and logged unchecked. The run now connects first (the same requests, earlier), so every line it prints or logs is checked; the other messages before that are fixed text. |
| 33 | 12-03-2026 2:01 PM | Copilot (practice review, round 10) | No open issues. Its summary named one concern, checked and not changed: a mistyped argument is repeated by Python's argument parser before the run connects. It repeats only what was just typed on that same command line (already on the screen), and no log is written, so nothing new is shown or saved. The Copilot rounds end here. |
