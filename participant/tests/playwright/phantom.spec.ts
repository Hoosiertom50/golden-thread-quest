import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

// The Flaky Phantom (trap-flaky-phantom quest). Runs only through phantom.config.ts, against the
// flaky copy of the demo app (demo-app-flaky/), never against the real demo app; the main
// configuration leaves this file out.
//
// Business rule: the total a buyer sees must be the total for the number of tickets they chose,
// quantity x (price + fee). A buyer who changes 1 ticket to 2 and is shown the price of 1 is charged,
// or misled about, the wrong amount.
//
// Test data (made up, nothing saved or sent anywhere):
//   event:    Spring Concert, $25.00 a ticket plus a $2.50 fee per ticket (the server's price list)
//   steps:    open the review page for 1 ticket, then choose 2, as a buyer who changes their mind
//             as soon as the page appears would
//   expected: Tickets 2, Total $55.00
//
// When to check: only once BOTH answers (for 1 ticket and for 2) have reached the browser, so the
// check sees the total the page settles on. Checking as soon as $55.00 appears isn't enough: in a
// first try-out (run 001, 12-11-2026) the page showed $55.00, the check passed, and the answer for 1
// ticket arrived 240 ms later and replaced it with $27.50. Waiting for the two answers is waiting for a
// condition, not for a length of time: no retry, no fixed wait and no longer time limit (Playwright's
// usual 5 seconds for a check).
const EXPECTED_TOTAL = "$55.00";

test(
  "a buyer who changes 1 Spring Concert ticket to 2 on the review page sees the total for 2, $55.00",
  {
    tag: ["@order-review", "@risk-high", "@read-only", "@layer-ui", "@fast"],
    annotation: [
      { type: "id", description: "T-PHANTOM" },
      { type: "purpose", description: "After changing 1 ticket to 2, the review page shows the total for 2 tickets ($55.00) and keeps showing it." },
      { type: "source", description: "trap-flaky-phantom" },
    ],
  },
  async ({ page }, testInfo) => {
    // This run's name, passed to the page (and from there to the total service's log), so the
    // server's record of this run can be found: run-007-try-0 is the 7th repetition, first attempt.
    const run = `run-${String(testInfo.repeatEachIndex + 1).padStart(3, "0")}-try-${testInfo.retry}`;
    // Recorded in the report too (tools/phantom-runs.ts reads it), because the report doesn't number
    // the repetitions itself.
    testInfo.annotations.push({ type: "run", description: run });

    // The browser's side of the evidence: each answer from the total service, in the order the
    // browser received it, with the time since the page was opened.
    const answers: string[] = [];
    let opened = 0;
    page.on("response", (response) => {
      const address = new URL(response.url());
      if (address.pathname !== "/api/total") return;
      const quantity = address.searchParams.get("quantity");
      answers.push(`+${Date.now() - opened} ms: answer for ${quantity} ticket(s) reached the browser (status ${response.status()})`);
    });

    // Both answers this run will get, whatever order they arrive in.
    const totalAnswer = (tickets: string) =>
      page.waitForResponse((response) => {
        const address = new URL(response.url());
        return address.pathname === "/api/total" && address.searchParams.get("quantity") === tickets;
      });
    const bothAnswers = Promise.all([totalAnswer("1"), totalAnswer("2")]);

    opened = Date.now();
    await page.goto(`/review?event=spring-concert&quantity=1&run=${run}`);
    const tickets = page.getByLabel("Tickets");
    await tickets.selectOption("2");
    await expect(tickets).toHaveValue("2");
    // Each answer fully downloaded, not just started: Playwright reports an answer when its headers
    // arrive, and the page reads the total from its body.
    for (const answer of await bothAnswers) await answer.finished();
    // ...and the page has finished handling both (shown or dropped): it marks the total busy until then.
    // A condition, not a length of time.
    const total = page.getByRole("table", { name: "Order summary" }).getByRole("row", { name: /^Total/ }).getByRole("cell");
    await expect(total).toHaveAttribute("aria-busy", "false");

    try {
      await expect(total).toHaveText(EXPECTED_TOTAL);
    } catch (failure) {
      // Kept with the failing run (next to its trace and screenshot): both sides of the timing.
      await testInfo.attach("browser-answer-order.txt", {
        body: answers.length > 0 ? `${answers.join("\n")}\n` : "No answer from the total service reached the browser.\n",
        contentType: "text/plain",
      });
      await testInfo.attach("server-answer-order.txt", { body: serverRecord(run), contentType: "text/plain" });
      throw failure;
    }
  },
);

// The total service's log lines for this run (PHANTOM_LOG, written by demo-app-flaky/server.js), in
// the order the server answered them.
function serverRecord(run: string): string {
  const logFile = process.env.PHANTOM_LOG;
  if (!logFile) return "PHANTOM_LOG isn't set, so the server kept no log for this run.\n";
  let text: string;
  try {
    text = readFileSync(logFile, "utf8");
  } catch {
    return "The server's log couldn't be read.\n";
  }
  const lines = text
    .split("\n")
    .filter((line) => line.trim() !== "")
    .flatMap((line) => {
      try {
        const entry = JSON.parse(line);
        return entry.run === run ? [entry] : [];
      } catch {
        return [];
      }
    })
    .sort((a, b) => a.answeredMs - b.answeredMs)
    .map(
      (entry) =>
        `received ${entry.receivedMs} ms, answered ${entry.answeredMs} ms (waited ${entry.delayMs} ms): total for ${entry.quantity} ticket(s), status ${entry.status}, $${(entry.totalCents / 100).toFixed(2)}`,
    );
  return lines.length > 0
    ? `Server times are milliseconds since the server started; listed in the order the server answered.\n${lines.join("\n")}\n`
    : "The server's log has no line for this run yet.\n";
}
