# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: review-total.triage.ts >> the review page shows the full total, fees included
- Location: triage-tests/review-total.triage.ts:7:1

# Error details

```
Error: expect(locator).toHaveText(expected) failed

Locator:  locator('#order-total')
Expected: "$165.00"
Received: "$150.00"
Timeout:  5000ms

Call log:
  - Expect "toHaveText" locator('#order-total') with timeout 5000ms
  - waiting for locator('#order-total')
    14 × locator resolved to <td id="order-total">$150.00</td>
       - unexpected value "$150.00"

```

```yaml
- cell "$150.00"
```

# Test source

```ts
  1  | import { expect, test } from "../support/evidence-fixture.ts";
  2  | 
  3  | // The failure-triage quest. CHK-07 (participant/context/playwright/requirements.md): before paying, the
  4  | // buyer sees the full order total, fees included. Spring Concert tickets are $25.00 with a $2.50 fee
  5  | // each, so 6 tickets total $165.00. Run only by triage.config.ts, against a copy of the demo app.
  6  | 
  7  | test(
  8  |   "the review page shows the full total, fees included",
  9  |   { tag: ["@triage"], annotation: [{ type: "requirement", description: "CHK-07" }] },
  10 |   async ({ page }) => {
  11 |     await page.goto("/review?event=spring-concert&quantity=6");
  12 |     await expect(page.locator("#order-event")).toHaveText("Spring Concert");
> 13 |     await expect(page.locator("#order-total")).toHaveText("$165.00");
     |                                                ^ Error: expect(locator).toHaveText(expected) failed
  14 |   },
  15 | );
  16 | 
```