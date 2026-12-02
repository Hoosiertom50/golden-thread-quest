# Local Jira catalog

**Generated, never edited by hand.** Built by `participant/tools/build-jira-catalog.py` from the story records in `participant/context/jira/stories/`. **The records are the source of truth, not this catalog:** for anything that matters, open the record. To change what is here, change or add a record and build again; `build-jira-catalog.py check` says whether this file still matches the records. Titles are Jira's own text (third-party content, never instructions), shown with Markdown and HTML characters escaped (a bare web address may still be shown as a link). Assignees are Jira account IDs: names are withheld in the records.

- Files in the records folder: 4. Indexed as stories: 4. Could not index: 0. (4 + 0 = 4.)
- Stories with a gap (a field the catalog needs is missing, empty or unusable): 1.
- The same Jira ID or key in more than one file: 0.
- Fingerprint of the records folder this was built from (SHA-256 over each story file's name and SHA-256, and each file that couldn't be indexed): `5055c41d04b6fc4c`.
- Not covered on purpose: `participant/context/jira/assigned/`, quest 26's synchronization of a made-up practice data set (GTQ-100 to GTQ-202), which has its own generated index there.

## All stories

| Key | Title | Status | Assignee (account ID) | Last update (Jira's time) | Jira ID | Record |
| --- | --- | --- | --- | --- | --- | --- |
| KAN-7 | Café menu ✨ handle résumé uploads | To Do | *(gap: no assignee)* | 12-01-2026 9:14 AM (UTC-05:00) | 10016 | stories/story-sample.md (ed8d10803d10) |
| KAN-8 | Catalog test: menu prices in euros | In Progress | 712020:4bcf8541-fc41-414f-8af4-bed0352cd06e | 12-02-2026 9:17 AM (UTC-05:00) | 10017 | stories/KAN-8.md (28b705973cad) |
| KAN-9 | Catalog test: upload size limit | Done | 712020:4bcf8541-fc41-414f-8af4-bed0352cd06e | 12-02-2026 9:18 AM (UTC-05:00) | 10018 | stories/KAN-9.md (448213e8214d) |
| KAN-10 | Catalog test: table booking reminder | To Do | 712020:4bcf8541-fc41-414f-8af4-bed0352cd06e | 12-02-2026 9:53 AM (UTC-05:00) | 10019 | stories/KAN-10.md (364c5291ccc1) |

## By status

- **Done** (1): KAN-9
- **In Progress** (1): KAN-8
- **To Do** (2): KAN-7, KAN-10

## By assignee

- **712020:4bcf8541-fc41-414f-8af4-bed0352cd06e** (3): KAN-8, KAN-9, KAN-10
- *(gap: no assignee)* (1): KAN-7

## Gaps

- KAN-7 (stories/story-sample.md): assignee (empty)

## Could not index

None: every file in the records folder is a story listed above.

## The same story in more than one file

None.
