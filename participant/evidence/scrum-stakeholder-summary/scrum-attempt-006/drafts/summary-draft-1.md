# Tixly sprint 8 update, 12-10-2026 (synthetic data)

**Headline:** **FACT:** Sprint 8 is on track: 7 of 11 items are done. [H-05]

## Decisions requested

- **DECISION:** Should sprint 9 fix the checkout page's price before gift cards? Decision: Rosa M. sets the sprint 9 order. Options: (A) checkout price first; (B) gift cards first. Needed by: 12-14-2026.
- **DECISION:** Is the accessible seating filter on TX-213 new scope? Decision: Rosa M. records which it is. Options: (A) a clarification, kept in sprint 8; (B) a scope change, re-estimated.

## What happened

- **FACT:** 7 of 11 items are Done, 18 of 26 story points. [H-05]
- **FACT:** The wrong-total bug on the review page (TX-215) is fixed: its test passed 100 of 100 runs. [H-09]
- **FACT:** TX-215 was added mid-sprint and gift cards (TX-210) moved out, so the commitment stayed at 26 points. [C-02]
- **FACT:** The refund button (TX-209) has been blocked on the payment provider's sandbox since 12-02-2026. [H-15]
- **FACT:** The order summary email (TX-204) has been in review for 5 working days. [H-14]

## Risks

- **RISK:** The checkout page fetches prices the same way the review page did, so it could show a wrong price. Trigger: a buyer changes the ticket type while a price is loading. Effect: the buyer sees, and may pay, the wrong price.
- **RISK:** Refunds might slip again.

## Forecasts

- **FORECAST:** The checkout price (TX-212) will be done by 12-11-2026. Assumes: Omar K. isn't pulled onto other work.
- **FORECAST:** Sprint 9 completes 19 to 24 points. Range: 19 to 24 points. Assumes: the same 4 developers, and no one out for the holidays.
