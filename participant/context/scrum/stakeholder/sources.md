# Sources for the Tixly sprint 8 stakeholder summary

Synthetic data. Tixly (an online ticket shop), every work item, person, number and date here is invented.

These are the two reports the summary draws on, produced the same way as the sprint-health and
scope-change reports of earlier quests. Every line a summary may cite starts with a fixed ID in square
brackets: `H-` lines come from the sprint-health report, `C-` lines from the scope-change report. A
fact in the summary cites the IDs of the lines that support it; the IDs never change when a line is
added.

## Report 1: Sprint health, Tixly sprint 8 (snapshot of 12-10-2026)

- [H-01] Sprint 8 runs 11-30-2026 to 12-11-2026: 10 working days, Monday to Friday.
- [H-02] Snapshot date 12-10-2026, day 9 of 10.
- [H-03] Sprint goal: A buyer can review and change an order before paying.
- [H-04] Product owner: Rosa M. Team: 4 developers. Team capacity for sprint 8: 26 points.
- [H-05] Progress: 7 of 11 items are Done, 18 of 26 story points.
- [H-06] Done: TX-201, TX-202, TX-203, TX-205, TX-206, TX-208, TX-215.
- [H-07] Not done: TX-204 (In Review, 3 points), TX-209 (In Progress, 2 points), TX-212 (In Progress, 3 points), TX-213 (To Do, 0 points, not estimated).
- [H-08] TX-215 Review page total shows the chosen quantity: Done on 12-09-2026.
- [H-09] TX-215 evidence: after the fix, the review-page total test passed 100 of 100 runs; before the fix it failed 25 of 100.
- [H-10] TX-215 evidence: with the fix taken out again, the test failed 22 of 100 runs.
- [H-11] TX-215 cause: the review page showed every price answer as it arrived, so a late answer for an earlier quantity replaced the newer total.
- [H-12] TX-212 Checkout page shows the final price: In Progress since 12-07-2026, assigned to Omar K.
- [H-13] TX-212 design note: the checkout page asks the price service for the price each time the buyer changes the ticket type, the same way the review page did before TX-215.
- [H-14] Aging: TX-204 Order summary email (In Review) last updated 12-03-2026, 5 working days before the snapshot; the aging threshold is 3 working days.
- [H-15] Blocked: TX-209 Refund button on past orders is blocked by the payment provider's refund sandbox, requested 12-02-2026 and not received.
- [H-16] Work in progress: no developer is over the limit of 2 items.
- [H-17] Data gap: TX-213 Seat map on mobile has no estimate, so it is left out of the points.
- [H-18] Velocity, last three sprints (points done): sprint 5: 21, sprint 6: 24, sprint 7: 19.
- [H-19] TX-212 acceptance criterion: the price shown is the price of the ticket type chosen last, whatever order the price answers arrive in.
- [H-20] Team calendar: one of the 4 developers is away 12-21-2026 to 12-24-2026.

## Report 2: Scope change, Tixly sprint 8 (snapshots of 11-30-2026 and 12-10-2026)

- [C-01] Committed at the start of sprint 8 (11-30-2026): 11 items, 26 points.
- [C-02] Added: TX-215 Review page total shows the chosen quantity, 3 points, added 12-03-2026 by Rosa M. after a support ticket about a wrong total.
- [C-03] Removed: TX-210 Pay with a gift card, 5 points, removed 12-03-2026 by Rosa M. and moved to the backlog.
- [C-04] Re-estimated: TX-212 Checkout page shows the final price, from 1 to 3 points on 12-07-2026.
- [C-05] Committed at the snapshot of 12-10-2026: 11 items, 26 points (net 0: +3 added, -5 removed, +2 re-estimated).
- [C-06] Gross change: 10 points (3 added, 5 removed, 2 re-estimated).
- [C-07] Needs the product owner's decision: TX-213's description changed on 12-08-2026 from "seat map" to "seat map with accessible seating filter", with no recorded decision on whether that is a clarification or a scope change.
- [C-08] Sprint 9 planning is on 12-14-2026; the sprint 9 backlog must be decided by then.
- [C-09] TX-210 Pay with a gift card is the top backlog item, estimated at 5 points.
- [C-10] Sprint 9 is planned for 12-14-2026 to 12-24-2026: 9 working days, because 12-25-2026 is a company holiday.
