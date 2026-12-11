# Proof · trap-flaky-phantom

Attempt: `trap-attempt-002`

The app numbers attempts per region; `trap-attempt-001` was the Stale Map quest, so this quest's first
and only attempt is 002. The quest page names the paths with attempt-001; the evidence is at the
trap-attempt-002 paths shown below.

## What was built

A test that fails nondeterministically for a real reason, the reason found from evidence, and a fix
with no retry, sleep, longer time limit or skip. Everything runs on this computer against made-up data
(Tixly, an invented ticket app); nothing is sent anywhere.

- **The flaky app**: `participant/tests/playwright/demo-app-flaky/`, a separate copy of the demo app
  (my choice, so the real demo app and every earlier quest's tests stay as they were). Compared with
  `demo-app/`:
  - the review page has a quantity choice ("Tickets") and asks the server for the total whenever it
    changes;
  - the server's new total service (`/api/total`, marked PHANTOM in `server.js`) answers at a random
    speed with no fixed seed: 28 in 100 answers are slow (250 to 350 ms), the rest fast (5 to 40 ms);
  - the server logs every total request (run, quantity, status, total, delay, when received and
    answered) to a file the run tool names.
- **The race (my choice)**: an old answer overwrites a newer one. The page asks for the total of 1
  ticket as it opens and of 2 when the buyer changes the quantity; when the answer for 1 arrives last,
  the page ends on $27.50 next to "Tickets: 2".
- **The test**: `participant/tests/playwright/phantom.spec.ts`. Open the review page for 1 ticket, choose
  2, wait until both answers have reached the browser and the page has finished handling them (it marks
  the total `aria-busy` while any answer is on its way), expect $55.00. It runs only through its own
  configuration, `phantom.config.ts` (`retries: 0`, Playwright's default time limits, its own port 4174);
  the main `playwright.config.ts` gained one `testIgnore` line so the normal test run leaves it out.
- **The run tool**: `participant/tests/playwright/tools/phantom-runs.ts` runs the test many times in one
  series, matches each run to the server's log, checks the rules, keeps the evidence of every failing
  run and writes the redacted record. With `--reverse-fix` it runs a throwaway copy of the app with
  `fix.diff` taken out again (`patch -R -N`, which refuses rather than guess).
- **The diagnosis**: `participant/context/traps/phantom/diagnosis.md`.
- **The fix**: `fix.diff`. The page numbers each request for a total and drops any answer (or
  failure) that doesn't belong to the latest request: one check, in two places.
- **Stretch goals (both, my choice)**: the failure rate with 4 runs at once, and
  `participant/tests/playwright/tools/retry-guard.ts`, which fails the build when a test needed a retry.

## Where the important artifacts are

| What | Path |
|---|---|
| The test | `participant/tests/playwright/phantom.spec.ts` |
| Its configuration | `participant/tests/playwright/phantom.config.ts` |
| The flaky app (copy) | `participant/tests/playwright/demo-app-flaky/` (`review.html`, `server.js`) |
| The fix | `participant/evidence/trap-flaky-phantom/trap-attempt-002/fix.diff` |
| The diagnosis | `participant/context/traps/phantom/diagnosis.md` |
| 100 runs before the fix | `participant/evidence/trap-flaky-phantom/trap-attempt-002/logs/failure-rate-run.txt` |
| 100 runs after the fix, then 100 with the fix reverted | `participant/evidence/trap-flaky-phantom/trap-attempt-002/logs/fixed-run.txt` |
| Evidence from every failing run before the fix | `participant/evidence/trap-flaky-phantom/trap-attempt-002/failing-runs/` |
| Evidence from every failing run with the fix reverted | `participant/evidence/trap-flaky-phantom/trap-attempt-002/failing-runs-fix-reverted/` |
| Stretch: 4 runs at once | `participant/evidence/trap-flaky-phantom/trap-attempt-002/logs/parallel-run.txt` |
| Stretch: 3 retries, then the retry guard | `participant/evidence/trap-flaky-phantom/trap-attempt-002/logs/retry-guard-run.txt` |
| Run tool, retry guard | `participant/tests/playwright/tools/phantom-runs.ts`, `participant/tests/playwright/tools/retry-guard.ts` |

Each failing run's folder holds `screenshot.png`, `error.txt`, `server-answer-order.txt` and
`browser-answer-order.txt`; the first three failing runs of each series also keep `trace.zip` (three
per series show the same thing, and keep the repository small). Traces are copied through the
failure-evidence quest's `copy-failure-bundle.ts`, which replaces the home folder's address with `~`.

## How to reproduce the behavior

From `participant/tests/playwright`, after `npm ci` (see that folder's README). Each series takes about
3 to 4 minutes; a failing run waits Playwright's usual 5 seconds before it fails.

```
E=../../evidence/trap-flaky-phantom/trap-attempt-002
node tools/phantom-runs.ts --label "before the fix" --runs 100 --expect flaky --reverse-fix "$PWD/$E/fix.diff" --keep-evidence $E/failing-runs --save $E/logs/failure-rate-run.txt
node tools/phantom-runs.ts --label "after the fix" --runs 100 --expect clean --save $E/logs/fixed-run.txt
node tools/phantom-runs.ts --label "fix reverted" --runs 100 --expect flaky --reverse-fix "$PWD/$E/fix.diff" --keep-evidence $E/failing-runs-fix-reverted --save $E/logs/fixed-run.txt --append
node tools/phantom-runs.ts --label "fix reverted, 4 at once" --runs 100 --workers 4 --reverse-fix "$PWD/$E/fix.diff" --save $E/logs/parallel-run.txt
node tools/phantom-runs.ts --label "fix reverted, 3 retries" --runs 100 --retries 3 --reverse-fix "$PWD/$E/fix.diff" --report test-results/retry-demo.json --save $E/logs/retry-guard-run.txt
node tools/retry-guard.ts test-results/retry-demo.json
node tools/retry-guard.ts test-results/phantom-after-the-fix.json
```

The "before the fix" series runs the app with the fix taken out, because the fix is now in
`demo-app-flaky/`. That is the page as it was before the fix: `patch -R` restores the exact lines, and
each log prints the page's SHA-256 (1ed5de6c9a216ebd in every unfixed series).

The numbers differ from series to series: the server's speed is random on purpose.

## Acceptance criteria and where the evidence is

| # | Criterion | Evidence |
|---|---|---|
| 1 | Fails between 1 in 5 and 1 in 3 over at least 30 runs | `failure-rate-run.txt`: 25 of 100 failed (25%); its PASS line "failure rate between 1 in 5 and 1 in 3 … for 100 runs that is 20 to 33". I chose 100 runs, not 30: at a true rate near 1 in 4, 30 runs land inside the range only about 69% of the time, 100 runs about 87%. |
| 2 | Evidence kept from failing runs | `failing-runs/`: one folder per failing run (25), each with the screenshot, the error, and the server's and the browser's answer order; PASS line "evidence kept from every failing attempt (25 of 25)". |
| 3 | The diagnosis names a cause and cites the evidence | `diagnosis.md`, "The cause" and "The evidence that shows it": failing run run-009-try-0's server and browser answer order, and the series-wide match (the failing runs are exactly the runs whose answers the server sent out of order). |
| 4 | Why retries would have hidden it | `diagnosis.md`, "Why retries would have hidden it", and `retry-guard-run.txt`: with 3 retries 29 runs failed their first try, all passed on a retry, none stayed red, Playwright exit code 0. |
| 5 | The fix adds no retry, sleep or longer timeout | `fix.diff`: four added code lines: a request counter, the request's number, and the check `if (request !== latest) return;` in two places. `phantom.config.ts` and `phantom.spec.ts` have the same SHA-256 in every log (ad0fc36680189ab8, 8d39a8e562c375ac): `retries: 0`, default time limits, no skip. |
| 6 | 100 runs after the fix show no failure | `fixed-run.txt`, first part: 0 of 100 failed, RESULT: CLEAN; the server still sent the answers out of order in 22 runs and every one passed. |
| 7 | Reverting the fix brings the failure back | `fixed-run.txt`, second part ("fix reverted"): 22 of 100 failed, again exactly the out-of-order runs; evidence in `failing-runs-fix-reverted/`. |

## How I ruled out a test defect and an environment problem

**Not a test defect.** In my words: "Because the same test passed 100 times once only the app
changed." The test and its configuration are byte-for-byte the same in every series (criterion 5's
SHA-256s); only the page changed, and the result went from 25 failures (criterion 1) to 0
(criterion 6) and back to 22 when that change was taken out (criterion 7). The test also
checks the page's settled total, not a passing moment (it waits until the page has handled both answers). That point came
from a real test defect caught on the way: the first draft checked as soon as $55.00 appeared, and in a
try-out it passed a run whose page then ended on $27.50. It was fixed before any recorded series.

**Not an environment problem.** In my words: "Because the server always gave the right totals, just
out of order." The server's log has both answers for every run, each with the right total for its
quantity, and the server refused no request: each log's PASS line "the server refused nothing and every
total it sent was right for its quantity" (criteria 1 and 3). The varying speed is the
environment, but answers arriving in any order is normal on every network; the fault is the page
assuming they arrive in the order asked. With the fix, the same varying server still delivered answers
out of order in 22 of 100 runs, and every run passed (criterion 6).

## My predictions, made before any run (12-10-2026)

| Prediction | Result |
|---|---|
| About 25 of 100 fail, inside 20 to 33 | 25 of 100: right |
| A failing screenshot shows $27.50, because the old answer arrived last | $27.50 in every failure: right |
| With 4 runs at once, the rate goes up (a busier machine makes timing less predictable) | 22 of 100: within the range of the one-at-a-time series (the same as the fix-reverted series), so no clear change: not as predicted |
| With 3 retries, red about 1 in 250, so retries hide the bug | 0 of 100 red, all 29 first-try failures hidden: right (1 in 4, four times in a row, is 1 in 256) |

## Stretch goals

- **Failure rate under parallel load** (`parallel-run.txt`): with 4 workers, 22 of 100
  failed, against 25 and 22 one at a time (and 29 first-try failures
  in the 3-retry series, also one at a time). Under load the gap between the two requests stretched (longest 112.1 ms, against at most 27.2 ms one at a time). A longer gap gives the first request a head start, which makes the wrong order less likely, not more. With 100 runs a difference of a few runs is also within chance, so the honest conclusion is that a busier machine changes the timing, but not always in the direction you'd expect, which is one more reason a pipeline's flake rate can differ from a laptop's.
- **A check that fails the build when a test needs a retry** (`retry-guard-run.txt`, after the
  "appended" line): `retry-guard.ts` read the 3-retry series' report, listed the 29 runs that
  passed only on a retry and exited 1 ("BUILD FAILS"); on the after-the-fix series' report it exited 0.
  It also fails on a test that failed every try and on errors outside the tests.

## What was tested or validated

- Five series of 100 runs (the logs above), all against the local flaky copy.
- Independent review before hand-in, on the code and the method, each finding reproduced before it was fixed:
  - **four rounds by separate reviewers** (two per round for rounds 1 to 3, one for round 4), each checking the race was real and the fix had no hidden wait. Round 4 found nothing above Low. They found, among others: `patch -R` could silently apply the fix forward; `--keep-evidence` could empty any folder; a failed late answer could blank the total; the server's log couldn't show a refused request.
  - **then three rounds of Copilot** on a practice pull request (never merged); the third had no open issues. Copilot's fixes: the page marks the total busy until every answer is handled, so the test checks the settled total; the page numbers its requests (covering 1 -> 2 -> 1); the retry guard uses Playwright's own verdict per test and leaves out skipped tests; a clean result needs 100 runs.
  - Every series in the logs was run after the last code change.
- The quest app's own gates: `local-data/pre-submit-check.py` reports "app gates: clear".
- The real demo app is untouched (`git diff` shows no change under `demo-app/`); the main configuration
  still lists the same 28 tests in 12 files, without `phantom.spec.ts`.

## Reflection

What would I have concluded if I had run it only three times, and why is a hundred more convincing
than thirty?

With three runs at a 1-in-4 failure rate, all three pass about 42% of the time (3/4 x 3/4 x 3/4). Almost
half the time I'd have concluded "no bug", and the bug would ship. Even when one of the three fails, a
rerun that passes looks like "flaky, move on".

A hundred is more convincing than thirty:

- **The rate.** At a true 1 in 4, 30 runs land inside 20% to 33% only about 69% of the time, 100 runs
  about 87%. Thirty runs can easily say "rarer than 1 in 5" or "worse than 1 in 3" by chance.
- **The fix.** If the fix had changed nothing, 30 clean runs would still happen by luck about 1 time in
  5,600 (3/4 to the 30th power); 100 clean runs about 1 time in 3 million million.
- **Seen today.** During the review, a 30-run try-out with the fix taken out failed 13 times (43%,
  above the 1-in-3 ceiling); the next 100 runs of the same page failed 25 times (25%). Thirty runs alone
  would have said the rate was out of range. (The try-out wasn't kept; it was a check, not evidence.)
- **The pattern.** With 100 runs, the failures lining up exactly with the out-of-order answers
  (25 of 25) is evidence of the cause, not just of a rate.

## Remaining limitations

- **The race is planted.** The server's random speed is a stand-in for a real network; the bug and the
  fix are real code, but a real app's timings would differ.
- **A brief stale total.** Between choosing a new quantity and its answer arriving (up to 350 ms), the
  page still shows the previous total next to the new quantity. That is a loading state, not the race;
  a real page would show "updating" there. The fix guarantees the total the page settles on.
- **The test depends on both answers arriving.** It waits for both before checking; a page that
  cancelled the older request instead of ignoring it would make the test wait until Playwright's
  30-second limit.
- **The busy mark is part of the page.** The test knows the page has finished handling both answers
  because the page marks the total `aria-busy` until then (also useful to a screen reader). It was added
  to the page outside the fix, so the page before and after the fix differs only by the two checks. If a
  run ever passed while out of order, the run tool's "failing runs are exactly the out-of-order runs"
  check would fail; in every series it passed.
- **Traces for three failing runs per series only**; every failing run keeps its screenshot, error and
  both answer orders.
- **Series labels name their files.** Two labels that differ only in punctuation (for example
  "fix reverted" and "fix reverted,") would share files under `test-results/`; the five labels used here
  are all distinct.
- **macOS only.** Written and run on macOS with Chromium; `patch` is the system's (Apple) version.

## Sensitive values

No secret, token, customer name or private ticket content is here. The app, the event, the prices and
the orders are made up. No API key is used (the phantom test never touches the orders service). Every
log and copied text file has the home folder's address replaced by `~`, and traces were copied through
`copy-failure-bundle.ts`; a search of every saved file, including inside each `trace.zip`, found no user
name or home-folder path. Screenshots show only the demo page.
