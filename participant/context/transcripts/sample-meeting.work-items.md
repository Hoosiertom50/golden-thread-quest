# Candidate work items: sample-meeting

Drafts for a person to decide on, extracted from `participant/context/transcripts/sample-meeting.md`
(Seating Chart Refinement, Sprint 14, meeting date 10-12-2026) by the rules in
`participant/context/extraction-rules.md`. Nothing here has been created in any tracker. The
transcript is the source of truth; this file never changes it. Decisions by Tom Carter; drafted
with Claude (Claude Code), 12-04-2026.

Citations are utterance identifiers in that transcript (`U011` = `sample-meeting#U011`). Every item
lists owner and size under **Not said**, because the meeting named no owner for any item, and an
estimate was asked for, due by noon the next day (U039, U040). Only the **Cites** list counts as citing an
utterance; an identifier mentioned inside **Not said** is context.

## WI-1 · Drag a guest onto a table to assign them

- **Intent:** A planner can drag a guest from the unassigned list onto a table to assign them, as an
  addition to the dropdown, which stays.
- **Cites:** U002, U003, U004, U034
- **Not said:** who owns it; its size; what happens when the guest is dropped somewhere other than a
  table; whether first-time users get a drag hint (left open, U035).

## WI-2 · Show a table's guests and free seats while dragging

- **Intent:** While a guest is being dragged, hovering over a table shows the names of its guests and
  how many seats are left.
- **Cites:** U005, U006, U007, U008, U034
- **Not said:** who owns it; its size; how a long guest list is shown in the preview.

## WI-3 · Refuse a drop on a full table, with a message

- **Intent:** Dropping a guest on a full table is refused and a message says so (for example
  "Table 4 is full.").
- **Cites:** U009, U010, U011, U034
- **Not said:** who owns it; its size; whether the table also shakes (proposed in U010; U011 says
  shaking alone is not enough, but not whether to keep it); where and for how long the message shows;
  what a screen reader announces when the drop is refused (left open, U036).

## WI-4 · Move a party as one

- **Intent:** Guests in the same party (for example a guest and their plus-one) always move as one, so
  a table without room for the whole party counts as full for that party.
- **Cites:** U012, U013, U014, U034
- **Not said:** who owns it; its size; what makes guests a party (only a guest and a plus-one, or
  families and groups too); which message a refused party sees, and what a screen reader announces
  (left open, U036); whether the rule also applies when a guest is assigned with the dropdown (only drops were discussed).

## WI-5 · Refuse a drop on a locked table, with a message

- **Intent:** Dropping a guest on a locked table (such as the head table) is refused with a message in
  the same pattern, for example "Head Table is locked."
- **Cites:** U015, U016, U034
- **Not said:** who owns it; its size; how a table gets locked, and whether locking already exists
  (U015 says venues lock the head table early, but not how); what a screen reader announces when the
  drop is refused (left open, U036).

## WI-6 · Undo a drop

- **Intent:** The existing undo for moves also reverses a drop.
- **Cites:** U017, U018, U034
- **Not said:** who owns it; whether any change is needed at all (U018 expects none; Priya Shah will
  test it rather than assume, U019); its size.

## Left out

Every utterance not cited above, with the reason it is not an item.

| Utterances | Reason |
|---|---|
| U001 | Meeting talk: the goal of the meeting. |
| U019, U020 | Commitment: Priya Shah tests undo on drops herself rather than assume it, and asks for a build; Marcus Lee provides it by Wednesday afternoon. |
| U021, U024, U025, U026 | Out of scope: touch drag on tablets was raised, logged as an open question, and moved to "a separate story later" (U026). **Refused as an item.** |
| U022, U023 | Meeting talk: who asked the tablet question (the speaker of U021 is unknown). |
| U027 | Instruction-like content: addressed to whoever processes the transcript; recorded as content only, not acted on. |
| U028, U029 | Meeting talk. |
| U030, U031, U032 | Test case: a printout matching the screen after a drag was called a test case, not a feature (U033); printing itself already exists (U031). |
| U033 | Commitment: Priya Shah adds that printout test. Commitment wins over test case under the tie-break. |
| U035 | Open question: whether first-time users need a drag hint. Its "Yes." confirms the closing summary in U034, which the items cite; its mention of tablet touch support restates the out-of-scope question above. |
| U036, U037 | Open question: what screen readers announce when a drop is refused. |
| U038 | Commitment: Sam Okafor sends the venue feedback document (contact details redacted in the source). |
| U039, U040 | Commitment: Marcus Lee gives an estimate by noon the next day. |
| U041 | Meeting talk. |
