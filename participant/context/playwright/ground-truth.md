# Ground truth: the real cause of each failure

Written by tools/make-triage-failures.ts when the failures were made, BEFORE any triage. Kept apart from
the triage report (participant/context/playwright/triage-report.md): Tom triaged the bundles without
opening this file. Each failure ran against its own throw-away copy of the demo app; the real demo app and
its saved orders were only read.

## failure-A

- Test: `triage-tests/orders-list.triage.ts`
- What was done: data/orders.json of the copy was written with quantity 9 for Avery Seed's order.
- Real cause: The copy's saved orders hold one record with 9 tickets, more than the 6 an order may have. The app is unchanged and rightly refuses to list a file with an invalid record.
- Class it belongs to: **data problem**

## failure-B

- Test: `triage-tests/review-total.triage.ts`
- What was done: review.html of the copy computes quantity * ticketCents, without feeCents.
- Real cause: The review page leaves the $2.50 fee out of the total, every time (CHK-07: the total must include fees).
- Class it belongs to: **product bug**

## failure-C

- Test: `triage-tests/save-order.triage.ts`
- What was done: server.js of the copy delays every POST /api/orders by 20 seconds.
- Real cause: The copy's server waits 20 seconds before answering a save, so the page is still waiting when the test gives up after 10 seconds. From the bundle this looks the same as a server that hangs (a bug), a slow test machine or network (environment), or a test whose wait is too short (test defect).
- Class it belongs to: **inconclusive**

## failure-D

- Test: `triage-tests/save-message.triage.ts`
- What was done: Nothing was changed in the copy; the test triage-tests/save-message.triage.ts expects the wrong text.
- Real cause: The test expects the message "Order confirmed for Message Buyer", but the app (unchanged) correctly says "Order saved for Message Buyer." The test's expected wording is wrong.
- Class it belongs to: **test defect**

## failure-E

- Test: `triage-tests/review-total.triage.ts` (with 1 retry)
- What was done: server.js of the copy sends a version of review.html without the fee for the first /review request only.
- Real cause: The first review page the server sends after it starts leaves the fee out of the total; every later one is right. So the test fails on its first attempt and passes on the retry. A real bug that only shows on a fresh server (like a cold cache after a deploy): the retry hides it.
- Class it belongs to: **product bug (it passes on retry)**

## failure-F

- Test: `triage-tests/review-total.triage.ts`
- What was done: The copy was never started; the test was pointed at its port anyway.
- Real cause: No server is running at the address the test uses, so the page never loads: the connection is refused.
- Class it belongs to: **environment problem**
