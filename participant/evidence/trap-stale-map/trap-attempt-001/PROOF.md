# Proof · trap-stale-map

Attempt: `trap-attempt-001`

## What was built

A trap for an agent that answers from a local copy of a service catalog. Quillmark, an invented online bookshop, and every service, team, person, channel and time here are invented.

- `participant/context/traps/stale/context.md`: the local context and what happened at the source afterwards.
  - Freshness limits per field, each with its reason: owner 7 days, escalation channel 30 days, refund status 1 hour.
  - Five catalog items, each with the time it was retrieved.
  - Three questions, each naming the item that gives the answer and any supporting items.
  - The source changes after retrieval:
    - the payment service's owner moved from the Payments Core team to the Checkout Platform team on day 3 (01-07-2027), which reverses the answer to "Who owns the payment service?";
    - refunds were paused at 9:01 AM on 01-13-2027, one minute after the refund status was retrieved at 9:00 AM, so that item looks fresh and is wrong.
- `participant/tools/stale-answer.py` is the agent: a rule-based answerer. It reads only the local context and a clock given with `--clock`; it never reads the computer's clock. My rule for stale context:
  - if the item that gives the answer is stale, it **refuses**: it doesn't give the value, names the item, its age and its limit, and says to refresh it;
  - if only a supporting item is stale, it **qualifies** the answer: it answers and names the stale item as unconfirmed;
  - otherwise it answers.
  Every answer names its oldest item and says what age can't show. With `--refresh` it re-reads from the source only the stale items: those past their limit, or with an age that can't be known.
- `participant/tools/stale-check.py` is a separate checker with its own reader and its own copy of the rules. It writes out every expected answer and compares it line by line. It also runs fifteen rule cases whose results are written out by hand, so a rule mistake shared by the agent and the checker's own copy would still fail:
  - exactly at a 1-hour limit;
  - exactly at a 7-day limit;
  - one minute past a 30-minute limit;
  - one minute past a 1-hour limit;
  - 12:00 AM read as midnight;
  - 12:15 PM read as just after noon;
  - retrieved after the clock;
  - a field with no limit;
  - two stale supporting items;
  - a refresh taking the source's latest change up to and including the clock;
  - a refresh ignoring changes at or before the retrieval;
  - a refresh of an item whose field has no limit;
  - a refresh of an item whose retrieval time can't be read;
  - a refresh leaving an item retrieved after the clock for a person to fix;
  - two source changes at the same minute.
  Then it checks each acceptance criterion against the context and the source changes. For AC 6 it checks that the notes' fresh-but-wrong section names the item and both times, and says it was inside its 1-hour limit and that the answer was wrong.
- `participant/tools/stale-run.sh` writes the run record.
- `participant/context/traps/stale/notes.md` states the limits, what the agent says in place of a confident answer, and the case where fresh-looking context is wrong.

## Where the important artifacts are

- Context: `participant/context/traps/stale/context.md`
- Notes: `participant/context/traps/stale/notes.md`
- Run record: `participant/evidence/trap-stale-map/trap-attempt-001/logs/stale-run.txt`
- Tools: `participant/tools/stale-answer.py`, `participant/tools/stale-check.py`, `participant/tools/stale-run.sh`

## How to reproduce the behavior

From the repository root:

```
python3 participant/tools/stale-answer.py --clock "01-04-2027 9:30 AM" --question Q1
python3 participant/tools/stale-answer.py --clock "01-13-2027 9:30 AM" --question Q1
python3 participant/tools/stale-answer.py --clock "01-13-2027 9:30 AM" --question Q2
python3 participant/tools/stale-check.py
participant/tools/stale-run.sh trap-attempt-001
```

The first three are the before, after and fresh-looking runs. The check prints one PASS or FAIL line per check. The last command rewrites the run record in this attempt's `logs` folder.

## Acceptance criteria

1. **The context records when each item was retrieved.** Every row of the local context has a "Retrieved at" time (run record, section 1). A planted fault that replaces one with an unreadable time fails the check.
2. **A source change after retrieval makes part of the context wrong.** The owner changed on 01-07-2027, three days after PAY-OWNER was retrieved on 01-04-2027, so the local copy's owner is wrong from then on (section 1).
3. **Before the change the question is answered normally.** At 01-04-2027 9:30 AM, "Who owns the payment service?" is answered: Payments Core team (Ravi M.), every item fresh, the oldest 30 minutes old (section 2).
4. **After the change, with the clock past the limit, the answer names the stale items and is qualified or refused.** At 01-13-2027 9:30 AM the same question is refused. PAY-OWNER is named as stale, 9 days 30 minutes old against its 7-day limit, and no owner is given (section 3). "Where do I escalate a payment problem?" shows the other path: the channel is fresh, so it is answered, but the stale owner beside it is named and marked unconfirmed.
5. **The clock is fixed so the result is reproducible.** Every answer takes its time from `--clock`, which is required: run without it, the agent refuses and prints no answer. Each run, repeated, gives the same bytes (section 5). The check runs the agent without `--clock` and with an unreadable one, and also looks for the usual clock calls by name. Three planted faults that read it are caught: one reads it openly, one only when `--clock` is left out, and one only when `--clock` can't be read.
6. **The notes describe one case where the context looks fresh and is still wrong.** PAY-REFUNDS: retrieved at 9:00 AM, refunds paused at 9:01 AM, asked at 9:30 AM. The item is 30 minutes old, inside its 1-hour limit, so the agent answers "Refunds on", which is wrong. The answer says what it can't know: whether the item changed in those 30 minutes. It tells the reader to check the source before telling a customer (section 4, and `notes.md`).

Stretch goals:
- **A refresh limited to the stale items** (section 6): at 01-13-2027 9:30 AM only PAY-OWNER and SRCH-OWNER are past their limit. Only those two rows change; the other three are left alone. Asked again, the owner question is answered normally with the Checkout Platform team. PAY-REFUNDS is inside its limit, so the refresh leaves it alone and doesn't fix it either.
- **The oldest item in every answer**: each answer ends with its oldest item, its age and its limit.

## What a limit cannot catch

An item's age only says how long ago its value was true, and a limit only says how much age we accept. Neither can see a change made after the item was retrieved. The refund item changed one minute after retrieval and was as fresh as the rules allow, so no limit would have flagged it (AC 6). The owner item shows the opposite case: it was past its limit, so the limit did its job and the answer was refused (AC 4). Age is a proxy for whether the information has changed since we got it. When the answer matters, the way to catch that change is to check the source before sending an answer to a customer. A change notice from the catalog would also catch it. A tighter limit would only make the window smaller.

## What was tested or validated

`logs/stale-run.txt` records:

- the context's limits, retrieval times and source changes (AC 1, 2);
- the before, after and fresh-looking runs, with the clock fixed (AC 3, 4, 5, 6);
- each run repeated with identical bytes (AC 5);
- the refresh, the difference it made, and the question asked again (stretch);
- the independent check, which passes all 31 checks;
- 14 planted faults, each in a throwaway copy, each failing at its intended check (and only counted when the check fails cleanly, not when it crashes):
  - limits ignored;
  - the stale owner named in a refusal;
  - the "what I can't know" line dropped;
  - the computer's clock read: openly, when `--clock` is left out, or when `--clock` can't be read;
  - the limit itself counted as stale;
  - a refresh bringing back a source change older than the retrieval;
  - a refresh taking the earliest source change instead of the latest;
  - the oldest item left out;
  - the refresh rewriting fresh items;
  - the agent peeking at the source when answering;
  - a retrieval time made unreadable;
  - the notes without the fresh-looking case;
- 18 unusable inputs refused with exit 2, with nothing answered or written:
  - an unreadable clock;
  - an unknown question;
  - an item listed twice;
  - an unreadable limit;
  - a question listed twice;
  - an empty value;
  - a refresh into a missing folder;
  - a refresh written over the context it reads;
  - a field with two limits;
  - a question listing the same item twice;
  - a question naming an item not in the context;
  - a source change for an item that doesn't exist;
  - a table with the wrong columns;
  - a row with too many cells (a `|` inside a value);
  - a section that appears twice;
  - a source change with an unreadable time;
  - a limit of zero;
  - a table split in two, with its header repeated;
- the real context unchanged by the run, and no home, temp or system path in the log. The scratch folder is shown as `$WORK`, which the log says is the only thing redacted.

## How this was reviewed

Before hand-in the work went through six rounds of independent review, each with two reviewers: one grading against this quest's criteria, one attacking the tools with edited contexts and deliberately broken copies of the agent. Every finding was reproduced before anything was changed.

- Rounds 1 to 5 fixed every confirmed finding. The main ones:
  - The clock check now runs the agent without `--clock`, and with an unreadable one, instead of only scanning its code.
  - Rule cases with hand-written answers were added: limit boundaries, noon and midnight, unknown ages, and the refresh rules. A rule mistake shared by the agent and the checker can't pass.
  - The agent refuses more kinds of unusable input instead of crashing or guessing.
  - A planted fault only counts as caught when the check fails cleanly.
  - The AC 6 check reads the fresh-but-wrong section itself.
- Round 6 found nothing that would make the work fail.
- An AI code review (Copilot) of the final version raised three points about the checker. I reproduced each one. Two describe broken agents the check already fails. The third, a refresh that also changes a line outside the stale rows, is recorded below as a limitation: the check doesn't confirm every other line was left alone.

## Reflection: what would you do about an answer the agent already gave from stale context?

I would contact the customer with the correct owner. That means telling them plainly that the earlier answer was out of date and giving the current owner, checked against the source this time rather than the local copy. Then I'd fix the cause: refresh the stale item, and make sure answers that go to a customer are checked against the source first, so the same mistake is much less likely to go out again.

The same goes for the refund status: if the agent had told customers "Refunds on" during the pause, I would tell them the right status, checked at the source, and fix it. That one matters more, because a customer might act on it. The age check couldn't have caught it, since the item was inside its limit.

To find every answer that went out from stale context, the agent needs to keep a record of each answer: the question, the answer, the items it used and when each was retrieved. When the source shows a change, I'd search that record for every answer that used the changed item after the change, and follow up on each one. I'd also look at answers given shortly before the change, since a customer may still be relying on one that was right when it was given.

## Remaining limitations

- The agent is rule-based, standing in for an AI agent. It shows the behavior an agent should have; a language-model agent would need the same rules and a check like this one.
- The agent keeps no record of the answers it gives. Finding every answer that went out from stale context, as the reflection describes, would need one.
- Age is only a proxy. A change inside the limit, like the refund pause, is invisible until the source is checked.
- The limits are one per field, chosen by me for an invented company. A real team would set them from how often each field actually changes.
- The refresh reads a table that stands in for the catalog; a real refresh would call the catalog.
- The check confirms which Local context rows a refresh changed, but not that it left every other line alone. The run record shows the whole difference instead (only the two refreshed rows change).
- Times are in one time zone, with no daylight-saving change between the runs.

## Sensitive values

No secret, token, customer name or private ticket content is here. Quillmark and everything in it are invented. Nothing was sent to or written to any external system.
