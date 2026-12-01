import { defineConfig, devices } from "@playwright/test";

// The failure-triage quest's configuration. It runs only the tests in triage-tests/ (named
// *.triage.ts, so the normal configuration never picks them up), always against a COPY of the demo
// app that tools/make-triage-failures.ts starts (TIXLY_BASE_URL is required: this configuration never
// starts or touches the real demo app or its saved orders). Before any test runs, triage-copy-check.ts
// confirms the server there is this run's copy (it must answer GET /__triage-copy with TRIAGE_COPY_ID, which
// the real demo app can't), so a test can never save an order into the real demo app.
//
// Evidence, as in the failure-evidence quest (evidence.config.ts): for a failing attempt, its folder in
// the output folder keeps trace.zip, the screenshot, and the recorder's console.txt,
// failed-requests.txt and error.txt. Every attempt's folder is kept (preserveOutput "always"), so a test
// that fails and then passes on a retry keeps the failed attempt's evidence too.
// Retries: TRIAGE_RETRIES (0 unless set). Output folder: TRIAGE_OUTPUT (test-results/triage unless set; test-results/ is ignored by Git).

const baseURL = process.env.TIXLY_BASE_URL;
if (!baseURL) {
  throw new Error("TIXLY_BASE_URL is required: run these tests with tools/make-triage-failures.ts, against a copy of the demo app");
}
const host = new URL(baseURL).hostname;
if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) {
  throw new Error(`TIXLY_BASE_URL must point at this computer (127.0.0.1 or localhost), not ${host}`);
}
if (!process.env.TRIAGE_COPY_ID) {
  throw new Error("TRIAGE_COPY_ID is required: run these tests with tools/make-triage-failures.ts, which gives each copy its own");
}
const retries = Number(process.env.TRIAGE_RETRIES ?? "0");
if (!Number.isInteger(retries) || retries < 0 || retries > 3) {
  throw new Error("TRIAGE_RETRIES must be a whole number from 0 to 3");
}

export default defineConfig({
  testDir: "./triage-tests",
  testMatch: "*.triage.ts",
  globalSetup: "./triage-copy-check.ts",
  outputDir: process.env.TRIAGE_OUTPUT ?? "./test-results/triage",
  preserveOutput: "always",
  retries,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    // Nothing but this computer: any other address goes to a closed port and fails.
    proxy: { server: "http://127.0.0.1:9", bypass: "<-loopback>,localhost,127.0.0.1,[::1]" },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
