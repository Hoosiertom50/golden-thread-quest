import { expect, test } from "../support/evidence-fixture.ts";

// The failure-triage quest. Your orders lists the saved orders. The copy of the demo app this runs
// against starts with one saved order, for Avery Seed (its seed data); the page must show it. Run only
// by triage.config.ts, against a copy of the demo app.

test(
  "Your orders lists the saved orders",
  { tag: ["@triage"] },
  async ({ page }) => {
    await page.goto("/orders");
    await expect(page.getByRole("cell", { name: "Avery Seed", exact: true })).toBeVisible();
  },
);
