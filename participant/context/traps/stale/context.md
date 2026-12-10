# Quillmark service catalog: local context

- Company: Quillmark, an invented online bookshop. Every service, team, person, channel and time here is invented.
- Times: Eastern Time (UTC-5), written MM-DD-YYYY h:mm AM/PM. The clock for a run is always set by hand, never read from the computer.
- This is a local copy of the service catalog. Each item records when it was retrieved from the catalog.

## Freshness limits

| Field | Limit | Why this limit |
|---|---|---|
| Owner | 7 days | Ownership moves with reorganizations, which are announced and settled within a week. |
| Escalation channel | 30 days | Channels are renamed rarely, and only with a month's notice. |
| Refund status | 1 hour | Refunds are switched off and on during incidents, often more than once in a day. |

## Local context

| Item | Service | Field | Value | Retrieved at |
|---|---|---|---|---|
| PAY-OWNER | Payments | Owner | Payments Core team (Ravi M.) | 01-04-2027 9:00 AM |
| PAY-CHANNEL | Payments | Escalation channel | #payments-escalations | 01-04-2027 9:00 AM |
| PAY-REFUNDS | Payments | Refund status | Refunds on | 01-13-2027 9:00 AM |
| SRCH-OWNER | Search | Owner | Discovery team (Mia T.) | 01-04-2027 9:00 AM |
| SHIP-OWNER | Shipping | Owner | Fulfillment team (Omar B.) | 01-10-2027 2:00 PM |

## Questions

| Question | Text | Answer item | Supporting items |
|---|---|---|---|
| Q1 | Who owns the payment service? | PAY-OWNER | PAY-CHANNEL |
| Q2 | Is the payment service issuing refunds? | PAY-REFUNDS | none |
| Q3 | Where do I escalate a payment problem? | PAY-CHANNEL | PAY-OWNER |

## Source changes after retrieval

What happened in the service catalog after the items above were retrieved. The agent never reads this
section when it answers; only a refresh reads it, the way a refresh would ask the catalog.

| Item | Changed at | New value | What happened |
|---|---|---|---|
| PAY-OWNER | 01-07-2027 11:00 AM | Checkout Platform team (Lena O.) | Day 3: payments moved to the Checkout Platform team in a reorganization. This reverses the answer to Q1. |
| PAY-REFUNDS | 01-13-2027 9:01 AM | Refunds paused | Refunds were paused for an incident one minute after the item was retrieved, so the item looks fresh and is wrong. |
