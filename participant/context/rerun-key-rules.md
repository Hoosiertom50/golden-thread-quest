# Rerun key rules

How `participant/tools/rerun-sync.py` recognizes a story it has already written, so that running it
again creates nothing twice. Decided by Tom Carter, 12-07-2026, for the base-camp-safe-rerun quest.
"The tracker" here is a simulated one: a JSON file in a folder Git ignores,
`local-data/fake-rerun-tracker/main.json`. Nothing real is written.

## The key

**Each story's key is its `id` in the stories file**, for example `ST-004`.

- It is **given once**, by whoever first writes the story into the file, and **never changed or
  reused**, even if the story is later renamed, rewritten, relabelled, moved or deleted.
- Its form is `ST-` and three digits. A story without an id, or with an id of another form, is
  refused.
- **Two stories with the same id refuse the whole run** before anything is written. Both stories are
  named (their position and title) so a person can give one of them a new, unused id.
- The tracker stores the key with each item (`source_key`), next to its own number (`FT-n`). The
  tool finds an item by its key, never by its title or number.

## What the key does not depend on

| Not this | Why not |
| --- | --- |
| The title | Titles change ("Order ahead for pickup" became "Order ahead and choose a pickup window" in the changed-input run); a renamed story would look new and be created again. Two different stories can also share a title, and would collide. |
| The description or labels | They are the story's content: they are expected to change. If the key were a fingerprint of the content, every edit would give a new key, and an edited story would be created again instead of updated. |
| The file's name | The same stories may be saved under another name (the changed-input run reads `stories-changed.yaml`, not `stories.yaml`); the key travels inside the file, with the story. |
| The story's position | Inserting or reordering stories would shift every key after the change. |
| The time of the run | A key made from the time is new on every run, so every rerun would create everything again. |

## What happens to each story

| The tracker has... | Then | Reported as |
| --- | --- | --- |
| no item with this key | create one (the tracker gives it the next `FT-n` number) | `CREATED` |
| an item with this key and the same content | nothing is written | `SKIPPED ... already done` |
| an item with this key and different content | the same item is updated in place (same `FT-n`, version + 1) | `UPDATED ... <fields> changed` |

"The same content" is decided by a SHA-256 of the title, the description and the labels (labels as a
set, so their order doesn't matter), with the text in one Unicode form (NFC), so the same words
typed another way aren't a change. The key is not part of that fingerprint.

The tracker is checked before every run: each stored item must have the form this tool writes, no
two items may share a key or a number, and each item's stored fingerprint must match its stored
content. A hand edit that leaves an item's content out of step with its fingerprint stops the run
("COULDN'T RUN", exit 2) before anything is written, so it is never trusted as "unchanged". A hand
edit that also recomputes the fingerprint looks like ordinary stored content: the next run puts the
input's version back and reports it as UPDATED.

Items in the tracker whose key isn't in this input are listed and left as they were: an input that
leaves a story out is not a request to delete it.

## How a rerun is shown to be safe

- Every run prints the number created, updated and skipped, and the tracker's **result
  fingerprint**: a SHA-256 of every item's number, key, content and version, and the next number the
  tracker will give out (not the times of the writes). A rerun on the same input must give the same
  result fingerprint and leave the tracker file byte for byte the same.
- The tracker is saved after each story it writes (a temporary file, then renamed into place), so a
  run that stops partway leaves everything it finished, and a rerun skips those and finishes the
  rest. The result is the same as a run that never stopped.
- The fake tracker is emptied only at the start of the first recorded run, never between runs. (The
  interrupted-run demonstration uses a second fake tracker, `cut`, emptied at the start of its own
  log.)

## What a collision would look like, and how it is noticed

A collision is two different stories with the same key.

- **In one input file:** the tool refuses the run and names both stories (`collision.txt`).
- **Across files or over time** (an id reused for a new story after the old one was dropped from the
  file): the tool can't tell; it sees a known key with different content and **updates** the old
  item, overwriting it. A person would notice an `UPDATED` line for a story they didn't change,
  usually with every field listed as changed (`title, description, labels changed`), and the item's
  version going up; `show` then lists that item with the new update time. A normal run doesn't
  print titles or descriptions (titles appear only when an input is refused for a shared id), so
  confirming it means opening the tracker file and comparing
  the item with the story it was meant to be. The rule that an id is never reused is
  what prevents it; the tool can't enforce it, because it only sees one file at a time.
