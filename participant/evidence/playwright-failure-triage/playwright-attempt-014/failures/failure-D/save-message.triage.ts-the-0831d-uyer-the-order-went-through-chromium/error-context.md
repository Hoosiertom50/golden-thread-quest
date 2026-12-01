# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: save-message.triage.ts >> the review page tells the buyer the order went through
- Location: triage-tests/save-message.triage.ts:6:1

# Error details

```
Error: expect(locator).toContainText(expected) failed

Locator: getByRole('status')
Expected substring: "Order confirmed for Message Buyer"
Received string:    "Order saved for Message Buyer. See your orders"
Timeout: 5000ms

Call log:
  - Expect "toContainText" getByRole('status') with timeout 5000ms
  - waiting for getByRole('status')
    - locator resolved to <p role="status" id="save-message"></p>
    - unexpected value ""
    13 × locator resolved to <p role="status" id="save-message">…</p>
       - unexpected value "Order saved for Message Buyer. See your orders"

```

```yaml
- status:
  - text: Order saved for Message Buyer.
  - link "See your orders":
    - /url: /orders
```

# Test source

```ts
  1  | import { expect, test } from "../support/evidence-fixture.ts";
  2  | 
  3  | // The failure-triage quest. After saving, the review page tells the buyer the order went through, with
  4  | // a link to Your orders. Run only by triage.config.ts, against a copy of the demo app.
  5  | 
  6  | test(
  7  |   "the review page tells the buyer the order went through",
  8  |   { tag: ["@triage"] },
  9  |   async ({ page }) => {
  10 |     await page.goto("/review?event=spring-concert&quantity=1");
  11 |     await page.getByLabel("Your name").fill("Message Buyer");
  12 |     await page.getByRole("button", { name: "Save order" }).click();
> 13 |     await expect(page.getByRole("status")).toContainText("Order confirmed for Message Buyer");
     |                                            ^ Error: expect(locator).toContainText(expected) failed
  14 |     await expect(page.getByRole("link", { name: "See your orders" })).toBeVisible();
  15 |   },
  16 | );
  17 | 
```