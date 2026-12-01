# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: save-order.triage.ts >> saving an order confirms it
- Location: triage-tests/save-order.triage.ts:7:1

# Error details

```
Error: expect(locator).toContainText(expected) failed

Locator: getByRole('status')
Expected substring: "Order saved for Triage Buyer"
Received string:    ""
Timeout: 10000ms

Call log:
  - Expect "toContainText" getByRole('status') with timeout 10000ms
  - waiting for getByRole('status')
    24 × locator resolved to <p role="status" id="save-message"></p>
       - unexpected value ""

```

```yaml
- banner:
  - heading "Tixly" [level=1]
- main:
  - heading "Review your order" [level=2]
  - table "Order summary":
    - rowgroup:
      - row "Event Spring Concert":
        - rowheader "Event"
        - cell "Spring Concert"
      - row "Tickets 2":
        - rowheader "Tickets"
        - cell "2"
      - row "Total $55.00":
        - rowheader "Total"
        - cell "$55.00"
  - text: Your name
  - textbox "Your name": Triage Buyer
  - button "Save order" [disabled]
  - status
  - paragraph:
    - link "Back to events":
      - /url: /
    - text: ·
    - link "Your orders":
      - /url: /orders
```

# Test source

```ts
  1  | import { expect, test } from "../support/evidence-fixture.ts";
  2  | 
  3  | // The failure-triage quest. Saving an order from the review page confirms it: the page says
  4  | // "Order saved for <name>." with a link to Your orders. Run only by triage.config.ts, against a copy of
  5  | // the demo app (its saved orders are the copy's, thrown away afterwards).
  6  | 
  7  | test(
  8  |   "saving an order confirms it",
  9  |   { tag: ["@triage"] },
  10 |   async ({ page }) => {
  11 |     await page.goto("/review?event=spring-concert&quantity=2");
  12 |     await page.getByLabel("Your name").fill("Triage Buyer");
  13 |     await page.getByRole("button", { name: "Save order" }).click();
> 14 |     await expect(page.getByRole("status")).toContainText("Order saved for Triage Buyer", { timeout: 10_000 });
     |                                            ^ Error: expect(locator).toContainText(expected) failed
  15 |   },
  16 | );
  17 | 
```