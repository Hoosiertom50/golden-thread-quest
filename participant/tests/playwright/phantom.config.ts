import { defineConfig, devices } from "@playwright/test";

// The Flaky Phantom quest's configuration (trap-flaky-phantom). It runs only phantom.spec.ts, against
// the flaky copy of the demo app, which it starts itself on its own port (PHANTOM_PORT, 4174 unless
// set), so the real demo app (demo-app/) and its saved orders are never touched.
//
// Which copy of the app: PHANTOM_APP, demo-app-flaky unless set. tools/phantom-runs.ts sets it to a
// throwaway copy under test-results/ when it runs the app with the fix taken out again (--reverse-fix).
//
// Retries: none, ever, in this file. A run that passes only on a second try is a failure here.
// (Playwright's --retries option can still override it from the command line; the retry-guard
// demonstration does that on purpose, and tools/retry-guard.ts catches it.)
// Time limits: Playwright's defaults (5 seconds for a check, 30 for a test), never raised.

const portSetting = process.env.PHANTOM_PORT ?? "4174";
if (!/^[1-9][0-9]{0,4}$/.test(portSetting) || Number(portSetting) > 65535) {
  throw new Error(`PHANTOM_PORT must be a whole number from 1 to 65535, not "${portSetting}"`);
}
const port = Number(portSetting);
const app = process.env.PHANTOM_APP ?? "demo-app-flaky";
if (app !== "demo-app-flaky" && !/^test-results\/phantom-app-[a-z0-9-]{1,40}$/.test(app)) {
  throw new Error(`PHANTOM_APP must be demo-app-flaky or a throwaway copy under test-results/phantom-app-..., not "${app}"`);
}
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: ".",
  testMatch: "phantom.spec.ts",
  outputDir: process.env.PHANTOM_OUTPUT ?? "./test-results/phantom",
  retries: 0,
  workers: 1,
  reporter: [["list"], ["json", { outputFile: process.env.PHANTOM_JSON ?? "./test-results/phantom-report.json" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    // Nothing but this computer: any other address goes to a closed port and fails.
    proxy: { server: "http://127.0.0.1:9", bypass: "<-loopback>,localhost,127.0.0.1,[::1]" },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `node ${app}/server.js`,
    url: baseURL,
    reuseExistingServer: false,
    // Stop the app politely, so it removes its lock on its own orders file.
    gracefulShutdown: { signal: "SIGTERM", timeout: 2000 },
    env: { TIXLY_DEMO_PORT: String(port), PHANTOM_LOG: process.env.PHANTOM_LOG ?? "" },
  },
});
