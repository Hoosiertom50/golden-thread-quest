# Proof · jira-duplicate-search

Attempt: `jira-attempt-006` (the app numbers attempts across all Jira quests, so the quest's `attempt-001/...`
paths are under `jira-attempt-006/` here).

Decisions by Tom Carter, from his answers to one question at a time; the tools and this page drafted with
Claude (Claude Code), 12-02-2026.

## What was built

- **The search**, `participant/tools/find-jira-duplicates.py`. `catalog` builds the catalog the search reads,
  `participant/context/jira/duplicates/fixture.md`, from the story records in
  `participant/context/jira/stories/` (with quest 34's generator's safe reading, checks and escaping);
  `search` compares one proposed item, a small file in `participant/context/jira/duplicates/proposals/`,
  with every story in that catalog and reports the likely duplicates, each with the signals that matched, a
  confidence and a recommendation, or reports none. It reads only local files and never changes the catalog.
- **The catalog** (`duplicates/fixture.md`): for each story, its key, title, status and whether it is still
  open, labels, parent epic, linked stories, and the key words of its description (links, Jira keys,
  numbers, common words and words under three letters removed, a plural "s" or "es" trimmed, and a final
  "e" after ch, sh, x or z, so "size" and "sizes" meet); generated, never edited by hand, with the records
  as the source of truth.
- **The stories**: four real stories made by hand in Tom's Jira sandbox for this quest, alongside the earlier
  ones: KAN-11 "Online ordering" (an epic), KAN-12 "Save a favourite order" (labels ordering, favourites;
  parent KAN-11; To Do), KAN-13 "Reorder my last order" (label ordering; parent KAN-11; Done) and KAN-14
  "Favourites list" (label kitchen; To Do), saved read-only with quest 34's `save-jira-story.py`.
- **Three proposals** (`duplicates/proposals/`): a duplicate under a different title ("Quick reorder from
  favourites"), a proposal sharing its title with the unrelated KAN-14 ("Favourites list"), and new work
  with no match ("Allergen labels on the menu").
- **The report** for the first proposal, `participant/context/jira/duplicates/report.md`, and the recording
  script, `participant/tools/duplicate-search-record.sh`, which produced the run log.

## Tom's decisions

1. **Real sandbox stories**, made by hand from wording Claude proposed: the true duplicate (KAN-12), the
   near duplicate (KAN-13), and the unrelated story with the same title (KAN-14).
2. **The signals**, strongest first: shared key words in the description; labels in common; the same
   parent epic or a link to that epic; whether the story is still open. The title is the weakest and
   never counts; it only adds a note.
3. **A confidence of High, Medium or Low, by plain rules** a person can check by hand (below).
4. **The search recommends; a person decides**: merge, link or proceed.

## The confidence scale

A story is reported only when **at least three of the four signals match** (description, labels, parent or
link, open). Then:

| Confidence | Rule | What it means |
|---|---|---|
| **High** | the description matches strongly (3 or more key words shared, and at least 40% of the shorter description's key words) AND the same parent epic or a link to that epic AND the story is still open | very likely the same work, still to be done: merge into it, or link if both are really needed |
| **Medium** | any other reported match that includes the description (strong, or partial: 2 or more key words) | related work: link to it; if it is already done, check whether it already covers the proposal |
| **Low** | three signals without the description (labels, parent or link, and open) | same area, maybe not the same work: link to it as related work, then proceed if it is separate |

Fewer than three signals: not reported. A story that came close (two signals matched, or its title
overlaps the proposal's) is listed as "looked at but not reported", with what matched; the rest aren't
listed. The title never counts: two stories can share a title and be unrelated (KAN-14), and a duplicate can have a
different title (KAN-12). The proposal's own parent epic is never a candidate (a story isn't a duplicate
of the epic it belongs to); it is listed as looked at, with that reason. A done story is never High: the
recommendation for it is to link and check whether the done work already covers the proposal.

## Where the important artifacts are

| What | Path |
|---|---|
| The catalog searched | `participant/context/jira/duplicates/fixture.md` |
| The report | `participant/context/jira/duplicates/report.md` |
| The proposals | `participant/context/jira/duplicates/proposals/` |
| The run log | `participant/evidence/jira-duplicate-search/jira-attempt-006/logs/duplicate-run.txt` |
| The search | `participant/tools/find-jira-duplicates.py` |
| The recording script | `participant/tools/duplicate-search-record.sh` |
| The records | `participant/context/jira/stories/` |

## How to reproduce the behavior

From the repository root, with no token:

```
.venv/bin/python participant/tools/find-jira-duplicates.py catalog
.venv/bin/python participant/tools/find-jira-duplicates.py search participant/context/jira/duplicates/proposals/quick-reorder.md
bash participant/tools/duplicate-search-record.sh
```

## What was tested or validated

All from the recorded run, `logs/duplicate-run.txt` (line numbers below), made by
`duplicate-search-record.sh`, which stops the run unless each step prints exactly the expected whole line.

1. **Matching uses at least three signals beyond the title.** Every candidate is reported only with three of
   four signals (description, labels, parent or link, open); the title only adds a note ("title: ...",
   and in the report "Title (weak, never counted)").
   KAN-12 matched 4 of 4 and KAN-13 3 of 4 (lines 30-31); stories with two signals are listed as not
   reported (lines 33-35, 49-52, 65-66).
2. **Each match lists its signals and confidence.** Lines 30-31 and `duplicates/report.md`: each match shows
   its confidence, every signal matched (with the shared key words and labels), the signals not matched,
   the title note and the record it came from. The report states the scale at the top.
3. **The same-title unrelated story isn't reported.** The proposal "Favourites list" shares its title with
   KAN-14 (kitchen suppliers, not guests' events): KAN-14 has two signals, noted "title: same title",
   and isn't reported (line 52); the result is none (lines 47, 54).
4. **A true duplicate with a different title is found.** "Quick reorder from favourites" finds KAN-12 "Save a
   favourite order" at High: 7 key words shared, both labels, the same parent epic, still open (line 30).
   The near duplicate KAN-13 (done) is Medium (line 31).
5. **No match reports none.** "Allergen labels on the menu": "Likely duplicates: none. Recommendation:
   proceed" (lines 63, 68).
6. **A recommendation, and a person decides.** KAN-12: merge into it, or link if both are needed; KAN-13: link
   and check whether the done work already covers this; none: proceed. Every recommendation ends "(a person
   decides)" (lines 30-31, 47, 63), as does the report.
7. **The search doesn't change the catalog.** Its SHA-256 is the same before and after each search (lines 26
   and 37, 44 and 53, 60 and 67) and across the whole run (lines 72-74), and a rebuild from the records
   reports it UNCHANGED (line 77).

## Remaining limitations

- The description signal compares key words, not meaning: two descriptions of the same work in different
  words ("repeat my order" and "buy the same again") share few words and could be missed; the labels and
  the parent epic are there to catch those, and a person still decides.
- "Open" counts as one of the three signals, but on its own it says nothing about whether two items are
  the same work, and most stories are open. So in practice a report needs two similarity signals plus
  "open", and a partial description match needs only 2 shared key words. Example (tried in review): a
  proposal "Order history page" described as "Show the order page." with the label ordering is reported as
  a Medium match for KAN-12 (2 key words, a label, open). Medium only recommends linking as related work,
  and a person decides, but it is a weak match.
- Anything that looks like an address is dropped before comparing, so words joined by a slash
  ("and/or", "24/7") or a dot ("e.g.") are dropped too.
- High needs the "parent or link" signal, which is measured against the proposal's parent epic (the
  same epic, or a link to it). So a proposal written without a parent epic can never get a High: even a
  word-for-word duplicate then gets Medium, "link as related work", never "merge". That keeps "merge"
  for the clearest cases; a person reading a Medium still sees every matching signal.
- The plural rule is a simple one: a plural made by adding "es" to a word that already ends in "s"
  ("statuses", "buses", "lenses") doesn't meet its singular. No suffix rule can fix that safely:
  "-uses" is "status + es" in "statuses" but "cause + s" in "causes", and "causes"/"cause" meet today.
- The common words dropped before comparing are a fixed English list plus four words common in this
  team's stories (guest, guests, user, users; four of the eight stories here use them); a team would tune
  it to its own wording.
- The search reads only local files (the catalog, and the records to check the catalog still matches
  them), so it is only as current as the last save of each story.
- Stretch goals not done: weighting the signals and showing the effect, and reporting each candidate's age.

## The reflection: what is the cost of a missed duplicate compared with a false one?

Tom's answer: a missed duplicate can mean two different issues get created for the same work; a false
one is just more work, checking something that wasn't an issue to begin with.

So the two costs are of different kinds. A missed duplicate is the costlier one: the same work is tracked
twice, can be built twice, and its discussion and decisions split across two places that drift apart, often
found only late. A false duplicate costs a few minutes of a person's time to look and say "not the same".
That is why this search leans towards showing a candidate when the evidence is there (three of four
signals, with "looked at but not reported" listing the near misses), while keeping "merge" for the
clearest case (High) and leaving every decision to a person, so a false match only costs a look.

## Sensitive values

No token, password, e-mail address or person's name is in the stories, the catalog, the report, the
proposals or the log, except the participant's own: Tom Carter and Tom on this page, and the sandbox
project's name, Tom-sandbox-quest, in the records. The records withhold names, e-mails, avatars and time
zones (quest 32's tool), the site name appears only as `<site>`, and the
search reads only local files (the catalog and the records) and makes no network request.

## Reviews

Start times are from the Claude Code session.

| Round | Started | Reviewers | Result |
|---|---|---|---|
| 1 | 12-02-2026 11:13 AM | breaker, grader, secrets | secrets clean; grader 1 Medium, 2 Low; breaker 1 High, 3 Medium, 3 Low. All reproduced in a scratch copy. Fixed: a report named `Fixture.md` could overwrite the catalog on a file system that ignores case (now refused by name and by file identity, and the catalog's SHA-256 is taken after the report is written); a report from an out-of-date catalog now says so; a proposal's file name could add lines or Markdown (now plain names only, checked before anything is shown); a story without a valid key crashed the search; the proposal's own parent epic was reported as a High duplicate; a proposal with two of the same line, a parent that isn't a key, or non-UTF-8 text is now refused; the `--log` message named the wrong folder; PROOF's Low wording now matches the tool. Kept as a limitation: "open" as a weak signal (above). |
| 2 | 12-02-2026 11:18 AM | breaker, grader, secrets | secrets clean; grader 1 Medium, 3 Low; breaker 2 Medium, 1 Low. All reproduced. Fixed: a typo in a proposal line ("Labels:", "parnet:") quietly dropped a signal and turned the High match into "proceed" (any line that isn't one of the four fields is now refused); the recording script accepted a result when the expected text appeared anywhere, even inside a story's title (it now checks whole lines, including a new fixed `RESULT:` line from the tool); a `~~~~json` line inside a story's description dropped that story from the search unannounced (the preserved section is now found at the end of the record, and a search says how many records the catalog left out); a label holding a comma was split into two labels (labels are now separated by spaces in the catalog, and a label with a space is refused); the report now shows the proposal as read; the stop-word note and the round-1 row now say exactly what is true; a stray blank line. From the re-read after the fixes: a preserved section of an unexpected shape (a parent or link that is not an object) crashed the search; now read as missing. |
| 3 | 12-02-2026 11:23 AM | breaker, grader, secrets | secrets clean; grader clean (one trivial note); breaker 1 Medium, 2 Low. All reproduced. Fixed: proposal labels separated by spaces were read as one label that could never match, quietly losing the near duplicate (a proposal label with a space is now refused, as Jira labels can't hold one); two record files with the same key or Jira ID made one story count twice (every such copy now goes to "Not included", and the search says so); a story whose only label is "-" read back as having no labels (no labels is now shown as `*(none)*`). |
| 4 | 12-02-2026 11:27 AM | breaker, grader, secrets | secrets clean (its one note, a `.venv` link that `git add .` could pick up, exists only in the reviewers' scratch copies; here `.venv` is an ignored folder); grader clean, with one optional note taken: the report now states the confidence scale itself; breaker 1 Medium, 1 Low, both reproduced. Fixed: words from links (http, atlassian, wiki, space, page...) counted as shared description words, so two unrelated stories that both link to the team's wiki came out "High: merge" (links, Jira keys and plain numbers are now removed before key words are taken); the same-key rule could be bypassed when one copy was left out for another reason (the key and Jira ID check now runs over every record first). |
| 5 | 12-02-2026 11:32 AM | breaker, grader, secrets | secrets clean; grader clean, with two wording notes taken (the title "never counts", not "never counts alone"; "a link to that epic", not "a link"); breaker 1 Medium, 2 Low, all reproduced. Fixed: quest 32's own markers in a record (`<!-- list break -->`, `[withheld: display name]`) counted as shared description words and could push a story over the line (they are now removed before key words are taken); a catalog damaged into non-UTF-8 text crashed the search (now "couldn't run", exit 2); a proposal title with accents in decomposed form missed the "same title" note (proposal text is now normalized as the catalog's is). Also: the plural rule stopped cutting "status" to "statu" (undone in round 7, when one plural rule for both sides replaced it: "status" shows as "statu" again, the same on both sides, so matching is unaffected). |
| 6 | 12-02-2026 11:36 AM | breaker, grader, secrets | secrets clean; grader clean, with one note taken (a limitation added: a proposal with no parent epic can never get a High); breaker 1 Medium, 1 Low, both reproduced. Fixed: quest 32's marker for an attachment or other element Markdown can't show ("[attachment: ..., kept in the original description]") added its words and pieces of the attachment's ID as key words, which could make a false match or turn a High into a Medium (all such markers are now removed before key words are taken); letters outside a to z were dropped, so a description in another script gave no key words (letters of any script now count). |
| 7 | 12-02-2026 11:39 AM | breaker, grader, secrets | secrets clean; grader clean, with one note taken (a quest 32 marker whose detail held a bracket still counted as words); breaker 2 Medium, 2 Low, all reproduced. Fixed: quest 32's Markdown for Jira formatting (a panel's `[!WARNING]`, `<ins>`, `<sub>`, a code block's language) counted as description words and made a false match (now removed before key words are taken); a proposal label typed with accents in decomposed form missed a matching story label (labels are now normalized on both sides); a catalog over 5,000,000 bytes was read cut short, so the search printed the wrong SHA-256 (now refused whole, and a rebuild replaces it); plurals such as "menus", "tips" and "dishes" didn't meet "menu", "tip" and "dish" (one plural rule now applies to both sides). |
| 8 | 12-02-2026 11:45 AM | breaker, grader, secrets | secrets clean; grader 1 Low (row 5 claimed a fix round 7 had undone; row 5 corrected); breaker 1 Medium, 1 Low, both reproduced. Fixed: an image linked by web address broke quest 32's attachment marker apart (link removal took the comma), so the marker's words counted and could turn a High into a Medium; a status lozenge added the word "status" (all of quest 32's bracketed markers are now removed whole before links, and a status lozenge keeps only its text). Then, instead of one marker per round: quest 32's own converter was run on a description using every Jira element it handles (text styles, mention, emoji, date, status, cards, inline and block media, panel, quote, code, expand, the four kinds of list, tables, an unknown element); no marker or formatting word came out as a key word (round 9 found that a word written right after a link was lost; see row 9). |
| 9 | 12-02-2026 11:50 AM | breaker, grader, secrets | secrets clean; grader 1 Low (row 8 overstated the all-elements check: a word written right after a link was lost; row 8 corrected); breaker 1 Medium, 1 Low, all reproduced. Fixed: a web address typed without "https://" (shown as a link's text, such as docs.google.com/...) and links of other kinds (a path like /browse/KAN-1, file:) became key words, so two unrelated stories that both cite a Google Doc could share four; invisible characters, which quest 32 writes as \uXXXX, became junk words and split real ones. Now each link's address is removed exactly (up to its closing bracket, so the next word is kept), then anything else that is an address, and invisible characters are dropped inside words. The all-elements check, extended with these cases, gives every story word and no other word (only an emoji's short name, which isn't shown as text, is not a key word). |
| 10 | 12-02-2026 11:55 AM | breaker, grader, secrets | secrets clean; grader 1 Low (PROOF implied every story under three signals is listed; only near misses are; corrected); breaker 1 Medium, reproduced, caused by round 9's change: Markdown escapes were undone before quest 32's tags were removed, so a story's own words in angle brackets ("\<customer name\>") or after a typed "<!--" were dropped as if they were formatting, which could turn a strong description match into a partial one. Now only quest 32's own tags (strong, em, del, ins, sub, sup, br), its one comment (`<!-- list break -->`), a panel's tag and a code fence line are removed, and only where quest 32 writes them unescaped, before escapes are undone. Checked with quest 32's converter: the story's own angle-bracket text, a typed "[!WARNING]", backticks, "<ins>" and "<!--" all keep their words, and the all-elements check still gives only story words. |
| 11 | 12-02-2026 11:59 AM | breaker, grader, secrets | secrets clean; grader 1 Low (the no-epic limitation was worded about the story; it is the proposal's parent epic that matters; corrected); breaker 1 Medium, 1 Low, both reproduced. Fixed: words in scripts such as Hindi, Tamil and Thai were cut at their vowel signs and mostly lost, so two such duplicates could never match on the description (letters now include their marks, and accents are folded only on Latin, Greek and Cyrillic letters); a line inside a code block that starts with ``` or ~~~ (a shell or Markdown snippet) was removed as if it were a fence (code blocks are now followed from their opening fence to the matching closing one, and only those two lines are removed). |
| 12 | 12-02-2026 12:04 PM | breaker, grader, secrets | secrets clean; grader clean, with two notes taken (words under three letters are dropped, now said in the catalog header and here; text inside a code block, which quest 32 writes unescaped, was cleaned as if it were quest 32's markup); breaker 1 Medium, 1 Low, reproduced. Fixed: a line of the story's own code such as "> ```" closed its code block early, so the following code lost its words (four story words in the test, turning a High into a Low) and a later panel's tag counted as a word. Code blocks are now split out first, closing only at a fence with exactly the opening fence's prefix; their contents count as the story's own text, with only invisible characters, addresses, Jira keys and plain numbers removed; and a \uXXXX is removed only when it names a character that is really invisible, so a story's own "\u9F9C" stays its text. All earlier word checks (every element, escaped text, angle brackets, code fences, other scripts) still pass. |
| 13 | 12-02-2026 12:08 PM | breaker, grader, secrets | secrets clean; grader clean, with two wording notes taken (a code block also loses Jira keys and numbers, now said; the catalog header now says plurals are trimmed); breaker 2 Low, reproduced, and fixed as corner cases worth it: a story's own backslash right before quest 32's `<sub>` or `<ins>` tag (a Windows path) kept the tag as a word (escapes are now read left to right); one invisible character quest 32 escapes (U+1D159) wasn't removed (unhide now asks quest 32's own visible() which characters it escaped, so the two tools agree). No Critical, High or Medium finding this round. |
| 14 | 12-02-2026 12:12 PM | breaker, grader, secrets | secrets clean; grader 1 Low (row 12 still said code blocks lose "only" invisible characters and addresses; corrected); breaker 1 Medium, 1 Low, reproduced. Fixed: an emoji written right before a word (⚠️Refund) kept its variation selector inside the word, so "refund" never matched and a High fell to Medium (an emoji's variation selector now separates words, and zero-width joiners join); a proposal holding ⚠️ or 👩‍💻 was refused as holding an invisible character (an emoji's own marks are now allowed). |
| 15 | 12-02-2026 12:16 PM | breaker, grader, secrets | secrets clean; grader clean, with one note kept as a limitation (inline code, below); breaker 1 Medium, 1 Low, reproduced. Fixed: a keycap emoji written right before a word (1️⃣Refund) left its enclosing mark on the word, so "refund" was lost and a High fell to Medium; a proposal holding a subdivision flag (🏴 Scotland) was refused. Instead of one emoji at a time: a mark now only continues a word already started, an enclosing mark always separates words, and a flag's tag characters count as emoji marks. |
| 16 | 12-02-2026 12:19 PM | breaker, grader, secrets | secrets clean; grader clean; breaker 1 Medium, reproduced, caused by rounds 14-15's allowance for emoji marks, which was too broad: invisible tag characters and variation selectors were accepted anywhere in a proposal, so hidden text could ride into the report and a label could differ from a story's label invisibly (one test hid a sentence in the title and dropped KAN-13 from the result). Now those marks are accepted only where an emoji uses them (a whole 🏴 tag sequence, a variation selector right after an emoji or keycap base, a joiner between two emoji) and never in a label; every other use is refused. Checked both ways: ⚠️, 1️⃣, 👩‍💻 and 🏴 Scotland are accepted; hidden tag text, a flag without its cancel tag and stray marks are refused. |
| 17 | 12-02-2026 12:21 PM | breaker, grader, secrets | secrets clean (its new scan for hidden characters found only the ones inside the example emoji); grader clean, with two wording notes taken (the search also reads the records, to check the catalog; "Tom" is also in the sandbox project's name); breaker 1 Medium, reproduced: the flag rule from round 16 still accepted any printable text written in tag characters after 🏴, so a hidden sentence could reach the report. Now only the three subdivision flags Unicode defines (England, Scotland, Wales) are accepted; the proposal check now also tries a hidden sentence inside a flag and another region's flag, and both are refused. |
| 18 | 12-02-2026 12:24 PM | breaker, grader, secrets | secrets clean; grader clean; breaker 1 Medium, reproduced: the emoji rule still let any number of variation selectors follow one emoji (or a plain "^"), and they can encode hidden text as bits (a sentence of 216 selectors reached the report). Closed as a class instead of one more pattern: a selector is accepted only once, right after a real emoji or keycap base, and a joiner only between two emoji; and whatever is accepted, the proposal is kept and shown with every emoji mark stripped (⚠️ shows as ⚠), so no invisible character can reach the report, the log or the screen. Checked: the hidden-bits proposal is refused in all three forms, and a proposal with ⚠️, 👩‍💻 and 🏴 Scotland prints and reports with no invisible character. |
| 19 | 12-02-2026 12:26 PM | breaker, grader, secrets | secrets clean; grader clean; no Critical, High or Medium finding. Two Low items, decided with Tom: fix both. (1) A few real emoji pasted into a proposal (‼️, ↔️, a skin-tone sequence such as 👨🏽‍💻) were refused as holding an invisible character: an emoji's mark is now also accepted after the punctuation and math symbols emoji are built on, and a joiner after a skin-tone modifier, still one mark per base and still stripped from what is shown. (2) The plural rule turned "sizes" into "siz" but left "size" as it was: a final "e" after ch, sh, x or z is now dropped too, so "size"/"sizes", "cache"/"caches" and "prize"/"prizes" meet. Also from the breaker: every Unicode character, tried between letters in a proposal, either is refused or never reaches the output as an invisible character. |
| 20 | 12-02-2026 2:04 PM | breaker, grader, secrets | secrets clean; grader clean; breaker found no Critical, High or Medium and confirmed round 19's two fixes reopen no hidden-text channel (a proposal holding ‼️, •︎ and 👨🏽‍💻 printed, logged and reported with no invisible character). One Low, decided with Tom: kept as a limitation (above), "statuses" doesn't meet "status". The deep review ends here; Copilot next. |

### Copilot practice reviews

On a practice pull request on the participant's fork (not the hand-in), after the deep rounds above.

| Round | Started | Result |
|---|---|---|
| C1 | 12-02-2026 2:06 PM | 5 Medium, all reproduced and fixed: an inline style splitting a word ("Re\*\*fund\*\*", "Re&lt;ins&gt;fund&lt;/ins&gt;") lost the word (a style's marks now join what they split); a record without a usable key could be recommended as "merge into \*(gap)\*" (now not included); a proposal couldn't name a Jira label holding a comma (labels are now separated as Jira separates them, by spaces or ", ", so "ordering,favourites" is one label; this replaces round 3's refusal of a space in a label); a proposal's own "&lt;strong&gt;" text lost its words while the same story text kept them (a proposal and every title are now written as quest 32 writes a story before key words are taken); with an out-of-date catalog, the count of records not searched came from the current records, not the catalog searched (now from the catalog searched). |
| C2 | 12-02-2026 2:16 PM | 3 Medium, all reproduced and fixed: a link splitting a word ("Re[fund](...)") lost the word (a link's visible text now joins its neighbours, unless that text is itself an address); inline code such as `refund*order*retry` was read as formatting and fused into one word (inline code is now taken out first and read as the story's own text, like a code block, which also ends round 15's inline-code limitation); a proposal label ending in a comma lost the comma (only the documented separators split labels now). |
| C3 | 12-02-2026 2:25 PM | 1 Medium, reproduced and fixed: round 2's inline-code fix put a space where the code had been, so a word styled half as code ("Re`fund`") lost the word. Inline code now stays in its place as a placeholder (private-use characters, which quest 32 always escapes, so no story text can be one) while the prose is cleaned, and its text is put back without a space. |
| C4 | 12-02-2026 2:33 PM | No open issues: clean. (Copilot's summary also asked for a person to look at parsing edge cases it didn't publish; the deep rounds and Copilot rounds 1-3 covered that area.) |
