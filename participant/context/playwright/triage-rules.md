# Triage rules: classifying a failed test

Tom Carter's signs for each class, given on 12-01-2026 **before** he saw any of the failures in
`participant/evidence/playwright-failure-triage/playwright-attempt-014/failures/`; the product-bug sign was
revised after the triage, and its first version is kept below it (this file was first saved
at 11:27 AM, by the Claude Code session's time stamps; the failures were recorded from 12:45 PM to
12:46 PM, `logs/supporting-checks.txt` in the attempt folder). Tom's own words
are quoted. Each "Evidence needed" list was drafted by Claude from Tom's sign, to say what a bundle must
show before that class is used.

Every failure gets **exactly one** of the five classes, cites **at least one file in its own bundle**,
and states the **next action** and **who takes it**.

## Product bug

Tom: "The app gives the wrong result per the requirement, even once."

*Revised on 12-01-2026, after the triage.* The first version, written before the triage, said: "The app
gives the wrong result per the requirement, every time." Failure-E failed on
its first attempt and passed on the retry; Tom still called it a product bug, but the rule as written
would have kept it out. A wrong result that the evidence shows even once is a bug: passing on retry is a
symptom to explain, not a reason to close it.

Evidence needed:
- the app's actual result (screenshot, page text in the trace, or the answer in the network log);
- the requirement it breaks (participant/context/playwright/requirements.md), quoted;
- that it isn't the test's fault: the test asked for the right thing in the right place.

Next action: file the bug with the cited evidence. Who: the developers.

## Test defect

Tom: "The app did right, but the test looked for the wrong thing."

Evidence needed:
- the page or answer was correct per the requirement (screenshot or trace);
- the test's expectation or locator doesn't match what a correct page shows (the error message, the
  test's code).

Next action: fix the test. Who: the test's owner (QA).

## Environment problem

Tom: "The app never even loaded, like the server was down."

Evidence needed:
- the failure happened before the app could answer: a connection refused or reset, a timeout reaching
  the address, a browser that didn't start (error message, failed requests);
- nothing in the evidence shows the app answering wrongly.

Next action: restore the environment and run again. Who: whoever runs the test environment.

## Data problem

Tom: "The saved records were wrong or missing, not the app."

Evidence needed:
- the stored records themselves, or the bad value in them, shown in the bundle (the saved file or the
  answer that returns the records, quoted): an error that only names the data isn't enough, since a
  missing file (environment) or an app that can't read a good file (product bug) gives the same error;
- the app answered as designed for those records.

*Revised on 12-01-2026, after the comparison (failure-A), in the fifth review round; the revised list
above was also drafted by Claude (Claude Code session).* The first version of this list, drafted by
Claude, said: "the app answered as designed for the data it was given (an error that names the data, or an
answer that matches the stored records); the stored records themselves are wrong or missing (the answer or
message quoted)." It let an error message that names the data count as proof that the records are wrong,
which is how failure-A first got "data problem". Tom's sign above is unchanged.

Next action: correct or reseed the data, then run again. Who: whoever owns the test data.

## Inconclusive

Tom: "When the evidence can't tell, and say what would settle it."

Evidence needed:
- none of the four classes above has the evidence it needs, or two classes fit equally well.

Next action: name what would settle it (for example a trace, the server's log, a rerun with timing)
and who gets it. Saying "inconclusive" is a result, not a failure to triage.
