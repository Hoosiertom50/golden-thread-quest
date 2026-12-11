# Tixly sprint 8 update for stakeholders, as of 12-10-2026 (synthetic data)

**Headline:** **FACT:** On day 9 of 10, 7 of 11 sprint 8 items are Done (18 of 26 points), including TX-215, the fix for the wrong total on the review page, whose test passed 100 of 100 runs after the fix; TX-209 is blocked and TX-204 is aging in review. [H-01] [H-02] [H-05] [H-08] [H-09] [H-14] [H-15] [C-02]

## Decisions requested

- **DECISION:** If TX-212 (the checkout price) isn't finished in sprint 8, does it come before gift cards (TX-210) in sprint 9? Decision: Rosa M. (product owner) sets the order of the sprint 9 backlog at planning. Options: (A) TX-212 first, so work on the checkout price risk below starts first, then TX-210; (B) TX-210 first, so gift cards reach buyers earlier, with TX-212 after it and the checkout price risk open longer. Needed by: 12-14-2026.
- **DECISION:** Is the accessible seating filter added to TX-213's description a clarification or new scope? Decision: Rosa M. records which it is. Options: (A) a clarification: TX-213 keeps one item and is estimated with the filter included; (B) a scope change: the filter becomes a new backlog item and TX-213 is estimated without it. Needed by: 12-14-2026.

## Facts: what the sprint reports show

- **FACT:** Sprint 8 runs 11-30-2026 to 12-11-2026; this update uses the snapshot of 12-10-2026, day 9 of 10. [H-01] [H-02]
- **FACT:** 7 of 11 items are Done, 18 of 26 story points. [H-05]
- **FACT:** TX-215 Review page total shows the chosen quantity was added on 12-03-2026 (3 points) after a support ticket about a wrong total, and was Done on 12-09-2026. [C-02] [H-08]
- **FACT:** After the TX-215 fix, the review-page total test passed 100 of 100 runs; before the fix it failed 25 of 100, and with the fix taken out again it failed 22 of 100. [H-09] [H-10]
- **FACT:** The cause was that the review page showed every price answer as it arrived, so a late answer for an earlier quantity replaced the newer total. [H-11]
- **FACT:** TX-210 Pay with a gift card (5 points) was removed from sprint 8 on 12-03-2026 and is now the top backlog item. [C-03] [C-09] [H-01]
- **FACT:** The commitment is 26 points at the start and now: 3 added, 5 removed, 2 re-estimated (TX-212, from 1 to 3 points). [C-01] [C-04] [C-05]
- **FACT:** TX-212 Checkout page shows the final price is In Progress (3 points), assigned to Omar K. [H-07] [H-12]
- **FACT:** TX-212's design note has the checkout page ask the price service for the price each time the buyer changes the ticket type, the same way the review page did before TX-215. [H-13]
- **FACT:** TX-212's acceptance criterion says the price shown is the price of the ticket type chosen last, whatever order the price answers arrive in. [H-19]
- **FACT:** TX-209 Refund button on past orders is In Progress (2 points) and blocked by the payment provider's refund sandbox, which was requested on 12-02-2026 and has not been received. [H-07] [H-15]
- **FACT:** TX-204 Order summary email is In Review and was last updated on 12-03-2026, 5 working days before the snapshot; the aging threshold is 3 working days. [H-14]
- **FACT:** TX-213 Seat map on mobile is To Do with no estimate; on 12-08-2026 its description gained an accessible seating filter, and no decision records whether that is a clarification or a scope change. [H-07] [H-17] [C-07]
- **FACT:** The last three sprints completed 21, 24 and 19 points. [H-18]
- **FACT:** Sprint 9 is planned for 12-14-2026 to 12-24-2026, 9 working days, and one of the 4 developers is away 12-21-2026 to 12-24-2026. [C-10] [H-20]

## Risks: what to watch

- **RISK:** The checkout page could show a wrong price. Trigger: TX-212 is built to its design note without meeting its acceptance criterion, and a buyer changes the ticket type while an earlier price is still loading, so the earlier answer arrives last. Effect: the buyer sees, and may pay, the price of a ticket type they no longer chose.
- **RISK:** TX-209 Refund button could slip past sprint 8 and into sprint 9 or later. Trigger: the refund sandbox hasn't arrived when sprint 8 ends on 12-11-2026. Effect: TX-209's 2 points move into sprint 9, or later if the sandbox still hasn't arrived by sprint 9 planning on 12-14-2026, and buyers can't use the refund button until it ships.
- **RISK:** TX-204 Order summary email could carry into sprint 9. Trigger: nobody finishes its review before sprint 8 ends on 12-11-2026. Effect: the email ships later, and its remaining work takes room from sprint 9.

## Forecasts: estimates, and what they rest on

- **FORECAST:** We expect sprint 9 to complete between 15 and 19 points. Range: 15 to 19 points. Assumes: the last three sprints, which completed 19 to 24 points [H-18], had sprint 8's 4 developers and 10 working days; sprint 9 has 32 developer-days instead of 40 (9 working days, one developer away for 4 of them) [C-10] [H-20], so it does about 32/40 of that work; no new blocker.
- **FORECAST:** We expect TX-212 Checkout page shows the final price to be Done early in sprint 9. Range: 12-15-2026 to 12-18-2026. Assumes: TX-212 isn't finished in sprint 8 and carries into sprint 9; Rosa M. chooses option (A), so Omar K. works on it from the first day, 12-14-2026; finishing it, including its acceptance criterion, takes him 2 to 5 working days, counting 12-14-2026 as the first; for comparison, the same kind of fix on the review page was Done on the 5th working day, counting the day it was added (TX-215, added 12-03-2026, Done 12-09-2026) [C-02] [H-08], though the sources don't say when work on it started. If Rosa M. chooses (B), TX-212 waits behind TX-210 and this range no longer holds.
