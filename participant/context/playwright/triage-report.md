# Triage report: six failed tests

Classified by Tom Carter on 12-01-2026 (his last answer came at 12:49 PM, by the time stamp of his message
in the Claude Code session, which isn't saved in this repository), **blind**: from the evidence bundles alone,
using the rules in `participant/context/playwright/triage-rules.md`, without opening the ground truth
(`participant/context/playwright/ground-truth.md`) or the tool that made the failures. These are his first
answers, as he gave them: each failure's class, cited file, next action and who takes it (and, for
failure-C, what would settle it) are his, unchanged, except failure-A: after the comparison, prompted by
a reviewer's finding in the fourth review round (Claude Code session, 12-01-2026), Tom changed its class
from data problem to inconclusive, because its bundle can't tell data from the other causes. His first
answer is kept in that section; its new "What would settle it", "Next action" and "Who" lines were drafted
by Claude from his decision, keeping his "the test data owner". Each "What it shows" line is Claude's summary of the
evidence Tom was shown, written with the report at 12:49 PM (Claude Code session); three have been touched
since: failure-B's now quotes requirement CHK-07 exactly instead of paraphrasing it, and failure-C's and
failure-D's quotes now keep error.txt's spacing exactly ("Received string:" followed by four spaces).
Lines marked **Note after the comparison** were added afterwards (12-01-2026, after the review of this
report): they say what the cited evidence can and can't rule out, and never change a class except
failure-A's, where the note says Tom changed it. Lines marked
**Also seen** were added at the same time: they name the other files in the same bundle that the "What it
shows" line describes (Tom was shown them during the triage), so every statement points to its file.

Bundles: `participant/evidence/playwright-failure-triage/playwright-attempt-014/failures/`. Each cited
file is given relative to its failure's own bundle folder.

## failure-A

- **Class:** inconclusive
- **First answer, during the triage:** data problem; next action "reseed the data"; who "the test data
  owner". Changed by Tom after the comparison, as the note below explains.
- **Evidence cited:** `failure-A/orders-list.triage.ts-Your-orders-lists-the-saved-orders-chromium/failed-requests.txt`
- **Also seen:** `failure-A/orders-list.triage.ts-Your-orders-lists-the-saved-orders-chromium/error-context.md` (the page:
  the empty "Saved orders" table and the message)
- **What it shows:** `GET http://127.0.0.1:4300/api/orders -> 500 Internal Server Error`, body
  `{"error":"The saved orders file can't be read."}`; the page loaded and showed that message, with an
  empty table.
- **What would settle it:** the saved orders file the test's copy of the app read (its `data/orders.json`):
  whether its records are valid, and whether it is there and readable at all.
- **Next action:** open that saved orders file, and reseed it if a record is wrong. (Here the file was
  thrown away with the copy of the app, so this means making failure-A again with the data kept.)
- **Who:** the test data owner.
- **Note after the comparison:** Tom, asked in the Claude Code session why data rather than environment
  or product bug: "my eyes were drawn to that saved orders file can't be read, so I right away went to
  data." The message rules out an environment problem as Tom's rule defines it (the app never loaded): the
  server answered and the page loaded. On its own it fits a damaged or wrong saved file (data), a file
  that's missing or can't be opened on that machine (a setup fault, which no rule here names), or an app
  that can't read a good file (product bug). Opening the saved orders file would settle it, and that file
  isn't in the bundle. So by Tom's own rules (inconclusive: "none of the four classes above has the
  evidence it needs, or two classes fit equally well") and the quest's ("A
  classification you cannot support is inconclusive"), the honest class from this bundle is inconclusive,
  and Tom changed it. The ground truth shows the cause was the data: a record for 9 tickets, more than the
  demo app accepts in one order (6; requirement CHK-01 allows up to 8, so 9 is over both). His first
  answer named the real cause, but the bundle alone couldn't support it.

## failure-B

- **Class:** product bug
- **Evidence cited:** `failure-B/review-total.triage.ts-the-6aafb-he-full-total-fees-included-chromium/error.txt`
- **Also seen:** `failure-B/run.txt` (one attempt, "1 failed", and the test's "quantity=6"),
  `failure-B/review-total.triage.ts-the-6aafb-he-full-total-fees-included-chromium/trace.zip` (the event's
  price and fee)
- **What it shows:** `Expected: "$165.00"`, `Received: "$150.00"`, 14 times in 5 seconds, on a single
  attempt; CHK-07: "checkout shows the refund policy and the full order total, fees included" ($25.00 +
  $2.50 fee, 6 tickets).
- **Next action:** file the bug.
- **Who:** the developers.
- **Note after the comparison:** the requirements are CHK-07 (the total includes fees) and CHK-09 ("A service
  fee of $2.50 per ticket"); the $25.00 ticket price is the event's own, in the page the browser received
  (in this bundle's `trace.zip`: `"spring-concert": { name: "Spring Concert", ticketCents: 2500, feeCents:
  250 }`). So the page has the fee and still shows 6 × $25.00 = $150.00 instead of 6 × ($25.00 + $2.50) =
  $165.00: the test's expectation is right, the app's total is wrong.

## failure-C

- **Class:** inconclusive
- **Evidence cited:** `failure-C/save-order.triage.ts-saving-an-order-confirms-it-chromium/error.txt`
- **Also seen:** `failure-C/save-order.triage.ts-saving-an-order-confirms-it-chromium/error-context.md` (the
  disabled button), `failure-C/save-order.triage.ts-saving-an-order-confirms-it-chromium/failed-requests.txt`
  (no request reported failed or unanswered),
  `failure-C/save-order.triage.ts-saving-an-order-confirms-it-chromium/console.txt` (the silent console)
- **What it shows:** after Save order, the status message stayed empty for the whole 10 seconds
  (`Received string:    ""`, 24 times); the button was disabled, no request failed and none was reported
  unanswered, and the console was silent.
- **What would settle it:** the server's log for the save request.
- **Next action:** get the server's log.
- **Who:** the developers.
- **Note after the comparison:** the recorder's `failed-requests.txt` lists only requests that failed or got
  no answer before it wrote the file; this bundle's `trace.zip` shows the save request (`POST /api/orders`)
  still waiting for an answer when the test gave up. That supports inconclusive: a hung server, a slow one,
  and a test that doesn't wait long enough all leave exactly this evidence. The ground truth: the server
  waited 20 seconds before answering; the test waited 10.

## failure-D

- **Class:** test defect
- **Evidence cited:** `failure-D/save-message.triage.ts-the-0831d-uyer-the-order-went-through-chromium/error.txt`
- **What it shows:** `Expected substring: "Order confirmed for Message Buyer"`,
  `Received string:    "Order saved for Message Buyer. See your orders"`: the order was saved and
  confirmed, in different words from the test's.
- **Next action:** fix the test.
- **Who:** QA.
- **Note after the comparison:** no requirement fixes the wording of this message, so "right" here means
  the app's own message, which the test was meant to check: the page says "Order saved for Message Buyer."
  and links to the orders, as the demo app's review page writes it (`participant/tests/playwright/demo-app/review.html`: "Order saved
  for ${result.name}."), and failure-C's test expects exactly "Order saved for". The test's expected words
  are the only thing that differs.

## failure-E

- **Class:** product bug
- **Evidence cited:** `failure-E/run.txt`
- **Also seen:** `failure-E/review-total.triage.ts-the-6aafb-he-full-total-fees-included-chromium/error.txt`
  (the failed attempt's wrong total)
- **What it shows:** `✘ 1 … (5.1s)` then `✓ 2 … (retry #1)`, summary `1 flaky`; the failed attempt's
  `error.txt` shows the same wrong total as failure-B (`Received: "$150.00"` for `"$165.00"`). Passing
  on retry is a symptom to explain, not a reason to close it.
- **Next action:** file the bug.
- **Who:** the developers.
- **Note after the comparison:** the same requirements as failure-B (CHK-07 and CHK-09). Tom's rule for a
  product bug said "every time" when he wrote it; this failure didn't fail every time, and he called it a
  product bug anyway. The rule now says "even once" (triage-rules.md).

## failure-F

- **Class:** environment problem
- **Evidence cited:** `failure-F/review-total.triage.ts-the-6aafb-he-full-total-fees-included-chromium/error.txt`
- **What it shows:** `page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:4305/review?…`, after
  0.1 seconds: the page never loaded.
- **Next action:** restore the server.
- **Who:** the environment owner.
