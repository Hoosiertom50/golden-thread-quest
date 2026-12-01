import { expect, test } from "../support/evidence-fixture.ts";

// The failure-triage quest. Saving an order from the review page confirms it: the page says
// "Order saved for <name>." with a link to Your orders. Run only by triage.config.ts, against a copy of
// the demo app (its saved orders are the copy's, thrown away afterwards).

test(
  "saving an order confirms it",
  { tag: ["@triage"] },
  async ({ page }) => {
    await page.goto("/review?event=spring-concert&quantity=2");
    await page.getByLabel("Your name").fill("Triage Buyer");
    await page.getByRole("button", { name: "Save order" }).click();
    await expect(page.getByRole("status")).toContainText("Order saved for Triage Buyer", { timeout: 10_000 });
  },
);
