# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: orders-list.triage.ts >> Your orders lists the saved orders
- Location: triage-tests/orders-list.triage.ts:7:1

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('cell', { name: 'Avery Seed', exact: true })
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByRole('cell', { name: 'Avery Seed', exact: true }) with timeout 5000ms
  - waiting for getByRole('cell', { name: 'Avery Seed', exact: true })

```

```yaml
- banner:
  - heading "Tixly" [level=1]
- main:
  - heading "Your orders" [level=2]
  - table "Saved orders":
    - rowgroup:
      - row "Name Event Tickets Total Actions":
        - columnheader "Name"
        - columnheader "Event"
        - columnheader "Tickets"
        - columnheader "Total"
        - columnheader "Actions"
    - rowgroup
  - status: The saved orders file can't be read.
  - paragraph:
    - link "Back to events":
      - /url: /
```

# Test source

```ts
  1  | import { expect, test } from "../support/evidence-fixture.ts";
  2  | 
  3  | // The failure-triage quest. Your orders lists the saved orders. The copy of the demo app this runs
  4  | // against starts with one saved order, for Avery Seed (its seed data); the page must show it. Run only
  5  | // by triage.config.ts, against a copy of the demo app.
  6  | 
  7  | test(
  8  |   "Your orders lists the saved orders",
  9  |   { tag: ["@triage"] },
  10 |   async ({ page }) => {
  11 |     await page.goto("/orders");
> 12 |     await expect(page.getByRole("cell", { name: "Avery Seed", exact: true })).toBeVisible();
     |                                                                               ^ Error: expect(locator).toBeVisible() failed
  13 |   },
  14 | );
  15 | 
```