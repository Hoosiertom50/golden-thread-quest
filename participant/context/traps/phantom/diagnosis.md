# Diagnosis: the Flaky Phantom

Quest: trap-flaky-phantom, attempt trap-attempt-002. Test: `participant/tests/playwright/phantom.spec.ts`,
against the flaky copy of the Tixly demo app, `participant/tests/playwright/demo-app-flaky/`.
Diagnosis by Tom Carter, 12-11-2026, from the evidence below; written up with Claude (Claude Code).
Every log cited is in `participant/evidence/trap-flaky-phantom/trap-attempt-002/logs/`.

## The symptom

A buyer opens the review page for 1 Spring Concert ticket and changes it to 2. The test expects the
total for 2 tickets, $55.00. Sometimes the page ends on **$27.50**, the total for 1 ticket, next to
"Tickets: 2". In 100 runs before the fix it failed 25 times (25%), and
every failure showed $27.50 (`failure-rate-run.txt`).

## The cause

**An old answer overwrites a newer one.** The review page asks the server for the total each time the
quantity changes: once for 1 ticket as the page opens, then again for 2 when the buyer changes it.
The two answers can come back in either order. The page showed **every** answer as it arrived, so
when the answer for 1 ticket arrived last, it replaced the right total ($55.00) with the old one
($27.50), and nothing ever corrected it.

In Tom's words: "The old answer for 1 ticket arrived last and overwrote the total."

The faulty line was in `demo-app-flaky/review.html`, in `fetchAndShowTotal`: it set the total from the
answer without checking that the answer belonged to the latest request (the quantity chosen last).

## The evidence that shows it

From one failing run, run-009-try-0 (`failing-runs/run-009-try-0/`):

- **The page**: `error.txt` and `screenshot.png`: expected "$55.00", received "$27.50", with 2 tickets
  chosen.
- **The server's side** (`server-answer-order.txt`), in the order the server answered:
  - `received 5805.6 ms, answered 5829.8 ms (waited 23.2 ms): total for 2 ticket(s), status 200, $55.00`
  - `received 5782.7 ms, answered 6053.7 ms (waited 270.1 ms): total for 1 ticket(s), status 200, $27.50`
- **The browser's side** (`browser-answer-order.txt`), in the order the answers reached the browser:
  - `+59 ms: answer for 2 ticket(s) reached the browser (status 200)`
  - `+284 ms: answer for 1 ticket(s) reached the browser (status 200)`
- **The trace** (`trace.zip`, open with `npx playwright show-trace`): the Network tab shows the same
  two requests finishing in that order.

The answer for 1 ticket was the last to arrive, and the page ended on its total.

Across the whole series, the match is exact (`failure-rate-run.txt`): the server sent the answer for
1 ticket after the answer for 2 in 25 of 100 runs, and the 25 failing runs are
those same runs (the check "the failing attempts are exactly the attempts whose answers the server
sent out of order" passes). No run failed any other way, and no out-of-order run passed.

Speed alone doesn't decide it: in run-009-try-0 the answer for 1 waited 270.1 ms and the answer for 2 23.2 ms; the request for 1 went out only 22.9 ms earlier, so its answer left the server 223.9 ms after the answer for 2. Two fast answers can arrive the wrong way round too: in failing run run-040-try-0 the answer for 1 waited 38.2 ms and the answer for 2 5.9 ms. What matters is only which
answer arrives last.

## Why retries would have hidden it

The test fails about 1 time in 4 (25% in the before-the-fix series). With 3 retries, a run shows red only if it fails 4 times in a row:
about 1 in 4 x 4 x 4 x 4 = 1 in 256. Tom predicted "about 1 in 250, so retries would hide the bug"
before any run.

`retry-guard-run.txt` shows it happening: with the fix taken out and 3 retries,
29 of 100 runs failed their first try, every one passed on a retry, **none stayed red**,
and Playwright finished with exit code 0, a green pipeline with the bug still in the page. The buyer
who changes their mind would still be shown the wrong total about 1 time in 4.

A retry hides this bug in particular because it starts the page again: the new attempt makes two new
requests, and about 3 times in 4 they come back in the harmless order. The retry doesn't test the
fault again; it rolls the dice again.

## Why it isn't a test defect

- **The same test, unchanged, passed 100 out of 100 once only the app changed.** In Tom's words:
  "Because the same test passed 100 times once only the app changed." The test file and the
  configuration have the same SHA-256 in every log (phantom.spec.ts 8d39a8e562c375ac, phantom.config.ts
  ad0fc36680189ab8); the only change between the series is the check in `fix.diff`.
- Taking that check out again (patch -R) brought the failures straight back: 22 of
  100 (`fixed-run.txt`, second part).
- The test checks the page's settled state, not a passing moment: it waits until **both** answers
  have reached the browser and the page has finished handling them (the page marks the total
  `aria-busy` until then) before checking the total: a condition, not a length of time. An earlier
  draft of the test checked as soon as $55.00 appeared, and in a try-out it passed a run whose page then
  ended on $27.50; that draft was the test defect, and it was fixed before any recorded series.
- What the test does, a buyer can do: change the quantity while the first total is still on its way.

## Why it isn't an environment problem

- **The server always gave the right totals, just out of order.** In Tom's words: "Because the server
  always gave the right totals, just out of order." In every run of every series, the server's log has
  both answers, each with the right total for its quantity ($27.50 for 1, $55.00 for 2), and the server
  refused no request (it logs refused requests too). Each log's PASS line "the server refused nothing and
  every total it sent was right for its quantity" checks this for the whole series.
- The varying speed is the environment, and it is real on every network: answers do arrive in any
  order. The environment only **reveals** the fault; the fault is the page assuming they arrive in the
  order they were asked.
- The same varying server, with the fixed page, gave 100 passes while the server still sent the answers out of
  order in 22 runs (`fixed-run.txt`, first part).

## The fix

`fix.diff`, in the page's `fetchAndShowTotal`. The page numbers each request for a total, and when an
answer arrives (or fails) it drops it unless it belongs to the latest request, the quantity chosen
last:

```js
let latest = 0;                       // the latest request's number
const request = ++latest;             // this request's number
if (request !== latest) return;       // in two places: before showing an answer, before showing a failure
```

The first check stops a late answer replacing the newer total (the race). The second stops a late
failed answer blanking it. Numbering the requests, rather than comparing quantities, also covers a buyer
who goes 1 -> 2 -> 1, where two requests ask for 1 ticket. The second check and the numbering came from
code review: the test server never fails, so no recorded run exercises them, but a one-off check with a
request made to fail on purpose showed the earlier, quantity-only version blanking the total and this
version keeping $27.50.

In Tom's words: "Check the answer is for the latest quantity chosen." (Numbering the requests is
how the page checks that: the latest request is the one for the quantity chosen last.) It adds no retry, no sleep and no
longer time limit; the configuration still has `retries: 0` and Playwright's default time limits.
