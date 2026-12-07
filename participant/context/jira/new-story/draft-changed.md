# Draft (changed): the same story without its label

A copy of `draft.md` with one change, for the jira-create-story quest's "change differs from the
preview" refusal: the label line is empty (and its source line removed), so the payload built from it
differs from the one previewed from `draft.md`. It is never created: create refuses it, nothing sent.

The rules for each line are the ones in `draft.md`.

## The fields

project: KAN
source project: jira: the create metadata for KAN, read during the preview (the project must be one Jira allows)

issue type: Story
source issue type: jira: the create metadata for KAN, read during the preview (Story must be an issue type Jira offers there)

summary: Allergen labels on the menu
source summary: participant/context/jira/duplicates/proposals/allergen-labels.md:1

description: Show allergen information next to each dish on the menu.
source description: participant/context/jira/duplicates/proposals/allergen-labels.md:2

labels:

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
