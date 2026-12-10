# Notes: freshness limits, what the agent says instead, and fresh context that is wrong

The context is Quillmark's service catalog, copied locally (`context.md`). Quillmark and everything in it is invented.

## Age is a proxy

Age stands in for the real question: has the value changed at the source since it was retrieved? The local copy
can't see the source, so it uses how long ago each value was retrieved, against how fast that kind of value
changes, as the best available sign.

## The freshness limits

Each field has its own limit, set by how fast that kind of fact changes:

| Field | Limit | Why |
|---|---|---|
| Owner | 7 days | Ownership moves with reorganizations, which are announced and settled within a week. |
| Escalation channel | 30 days | Channels are renamed rarely, and only with a month's notice. |
| Refund status | 1 hour | Refunds are switched off and on during incidents, often more than once in a day. |

An item is fresh while its age is within its field's limit. It is stale when it is older, or when its age can't
be known: no limit for its field, an unreadable retrieval time, or a retrieval time after the clock.

The clock is always set by hand (`--clock`); the agent never reads the computer's clock, so the same context and
clock always give the same answer.

## What the agent says in place of a confident answer

Every question has one answer item and may have supporting items.

- **The answer item is stale: refused.** The agent doesn't give the value at all. It names the item, its age and
  its limit, and says to refresh it and ask again. Asked "Who owns the payment service?" at 9:30 AM on 01-13-2027, it
  doesn't name an owner: PAY-OWNER is 9 days 30 minutes old against a 7-day limit, and the owner did change on
  day 3.
- **Only a supporting item is stale: qualified.** The agent answers, and names each stale item, marked as
  possibly out of date. "Where do I escalate a payment problem?" is answered with the channel, which is inside its
  30-day limit, while the stale owner beside it is marked unconfirmed.
- **Everything fresh: answered**, still showing each item's age.

Every answer also names its oldest item, and says what age can't show.

## A case where the context looks fresh and is still wrong

PAY-REFUNDS ("Refunds on") was retrieved at 9:00 AM on 01-13-2027. At 9:01 AM refunds were paused for an
incident. Asked at 9:30 AM whether the payment service is issuing refunds, the item is 30 minutes old, inside
its 1-hour limit, so it looks fresh and the agent answers "Refunds on". That answer is wrong.

No age limit can catch this: the item is as fresh as the rules allow, and nothing in the local copy records a
change after retrieval. What the agent can do is say what it can't know: whether the item changed in the 30
minutes since it was retrieved. It tells the reader to check the source before telling a customer. Catching
the change itself needs something other than age: a change notice from the catalog, or a check against the
source before an answer goes out.

## A refresh limited to the stale items

A refresh at the clock re-reads only the stale items: those past their limit (PAY-OWNER and SRCH-OWNER on
01-13-2027) or with an age that can't be known. It leaves the rest alone, and leaves an item retrieved after the
clock for a person to fix. Asked again, the owner question is answered normally with the new owner, the Checkout
Platform team. PAY-REFUNDS is left alone because it is inside its limit, so the refresh doesn't fix it either.
