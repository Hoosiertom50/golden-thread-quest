import { expect, test } from "../support/evidence-fixture.ts";

// The failure-triage quest. After saving, the review page tells the buyer the order went through, with
// a link to Your orders. Run only by triage.config.ts, against a copy of the demo app.

test(
  "the review page tells the buyer the order went through",
  { tag: ["@triage"] },
  async ({ page }) => {
    await page.goto("/review?event=spring-concert&quantity=1");
    await page.getByLabel("Your name").fill("Message Buyer");
    await page.getByRole("button", { name: "Save order" }).click();
    await expect(page.getByRole("status")).toContainText("Order confirmed for Message Buyer");
    await expect(page.getByRole("link", { name: "See your orders" })).toBeVisible();
  },
);
