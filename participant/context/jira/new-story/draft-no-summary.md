# Test draft: the same story with its summary left out on purpose

This copy of draft.md has no summary line (and no source for it). Jira requires a summary, so the preview
must refuse it with that reason and write no payload: the missing-field run records exactly that.

Written from local context for the jira-create-story-preview quest. The story is the proposal that
quest 35's duplicate search checked and found no match for, so the next step is to create it; this
draft is what a preview turns into the exact payload. Nothing here is sent to Jira.

Each field line below is read by `participant/tools/preview-jira-story.py`, and each field with a value
has a source line under it saying where the value came from. A source is either a file and line in this
repository or, for the project, the issue type and the reporter only, Jira itself.

For a file source, the preview checks that the cited line states the same value under that field's name.
A label list must hold the same set, and a summary may cite a proposal's "title:" line. For a Jira
source, the value is checked against Jira's answers, read-only, while the preview runs; the words after
"jira:" only say where to look.

## The fields

project: KAN
source project: jira: the create metadata for KAN, read during the preview (the project must be one Jira allows)

issue type: Story
source issue type: jira: the create metadata for KAN, read during the preview (Story must be an issue type Jira offers there)

description: Show allergen information next to each dish on the menu.
source description: participant/context/jira/duplicates/proposals/allergen-labels.md:2

labels: menu
source labels: participant/context/jira/duplicates/proposals/allergen-labels.md:3

parent:

reporter: the signed-in account
source reporter: jira: GET /rest/api/3/myself during the preview (the account that would create the story, by its account ID)

## Why it can be created

source duplicate search: participant/evidence/jira-duplicate-search/jira-attempt-006/logs/duplicate-run.txt:63

Quest 35 searched for this proposal and reported no likely duplicate (the cited line). The preview
runs the same search again, over every local record, before anything could be created.

## Fields left empty on purpose

The parent is empty: allergen labels belong to the menu, not to the online-ordering epic (KAN-11),
so the story has no parent epic.
