import { expect, test } from "../support/evidence-fixture.ts";

// The failure-triage quest. CHK-07 (participant/context/playwright/requirements.md): before paying, the
// buyer sees the full order total, fees included. Spring Concert tickets are $25.00 with a $2.50 fee
// each, so 6 tickets total $165.00. Run only by triage.config.ts, against a copy of the demo app.

test(
  "the review page shows the full total, fees included",
  { tag: ["@triage"], annotation: [{ type: "requirement", description: "CHK-07" }] },
  async ({ page }) => {
    await page.goto("/review?event=spring-concert&quantity=6");
    await expect(page.locator("#order-event")).toHaveText("Spring Concert");
    await expect(page.locator("#order-total")).toHaveText("$165.00");
  },
);
