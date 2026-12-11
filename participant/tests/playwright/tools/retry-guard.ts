// retry-guard: fails the build when any test needed a retry (trap-flaky-phantom quest, stretch goal).
//
//   node tools/retry-guard.ts <Playwright JSON report>
//
// Retries turn a test that fails 1 time in 4 into one that shows red about 1 time in 256 (it has to
// fail 4 times in a row with 3 retries), so the bug it catches ships while the dashboard is green.
// This check reads Playwright's JSON report (the "json" reporter) and fails if any test:
//   - passed only after a retry (Playwright marks it "flaky"), or
//   - not as expected on every try (an ordinary failure, or a test.fail() test that passed).
// A run with retries switched off can only pass this check by passing every test first time.
// Exit code: 0 no test needed a retry and none failed; 1 at least one did; 2 the report can't be read.

import { readFileSync } from "node:fs";

const file = process.argv[2];
if (!file || process.argv.length > 3) {
  console.error("Usage: node tools/retry-guard.ts <Playwright JSON report>");
  process.exit(2);
}
let report: any;
try {
  report = JSON.parse(readFileSync(file, "utf8"));
} catch (problem) {
  console.error(`retry-guard: can't read ${file} as a Playwright JSON report: ${problem instanceof Error ? problem.message : problem}`);
  process.exit(2);
}

type Entry = { title: string; status: string; tries: string[]; run: string };
const entries: Entry[] = [];
const walk = (suite: any, path: string[]) => {
  for (const spec of suite.specs ?? []) {
    for (const test of spec.tests ?? []) {
      const results: any[] = test.results ?? [];
      const run = results.flatMap((r) => r.annotations ?? []).find((a: any) => a.type === "run")?.description ?? "";
      entries.push({ title: [...path, spec.title].join(" > "), status: test.status, tries: results.map((r) => r.status), run });
    }
  }
  for (const child of suite.suites ?? []) walk(child, [...path, child.title]);
};
for (const suite of report.suites ?? []) walk(suite, [suite.title]);
// Errors outside any test (the app didn't start, a setup step crashed) fail the build too.
const reportErrors: string[] = (report.errors ?? []).map((e: any) => String(e?.message ?? e).split("\n")[0]);
if (reportErrors.length > 0 && entries.length === 0) {
  // The usual way this happens: the app didn't start, so no test ran. Say why, and fail the build.
  console.log(`retry-guard 1.4.0: no test ran; Playwright reported ${reportErrors.length} error(s) outside the tests:`);
  for (const e of reportErrors) console.log(`    ${e.replace(/\u001b\[[0-9;]*m/g, "")}`);
  console.log("RESULT: BUILD FAILS. No test ran.");
  process.exit(1);
}
if (entries.length === 0) {
  console.error("retry-guard: the report lists no tests, so there is nothing to vouch for");
  process.exit(2);
}

// A test skipped on purpose (test.skip, or a fixme) ran nothing: it is listed but neither passes nor fails.
const skipped = entries.filter((e) => e.status === "skipped");
const ran = entries.filter((e) => e.status !== "skipped");
if (ran.length === 0) {
  console.error(`retry-guard: all ${entries.length} test(s) in the report were skipped, so there is nothing to vouch for`);
  process.exit(2);
}
// Playwright's own verdict for each test: "expected" (passed, or failed when marked test.fail(), on the
// first try), "flaky" (the expected result only after a retry), "unexpected" (not the expected result,
// even after every retry, including a test.fail() test that passed).
const neededRetry = ran.filter((e) => e.status === "flaky");
const failed = ran.filter((e) => e.status !== "expected" && e.status !== "flaky");
const label = (e: Entry) => `${e.run ? `${e.run.replace(/-try-[0-9]+$/, "")}: ` : ""}${e.tries.join(" -> ")}`;

console.log(`retry-guard 1.4.0: ${entries.length} test run(s) in ${file.replace(/^.*\/test-results\//, "test-results/")}`);
console.log(`  as expected the first time: ${ran.length - neededRetry.length - failed.length}`);
console.log(`  skipped on purpose (not run): ${skipped.length}`);
console.log(`  passed only after a retry: ${neededRetry.length}`);
for (const e of neededRetry) console.log(`    ${label(e)}`);
console.log(`  not as expected on every try: ${failed.length}`);
for (const e of failed) console.log(`    ${label(e)}`);
console.log(`  errors outside the tests: ${reportErrors.length}`);
for (const e of reportErrors) console.log(`    ${e.replace(/\u001b\[[0-9;]*m/g, "")}`);
if (neededRetry.length > 0 || failed.length > 0 || reportErrors.length > 0) {
  console.log(
    `RESULT: BUILD FAILS. ${neededRetry.length} run(s) passed only because of a retry, ${failed.length} not as expected and ${reportErrors.length} error(s) came from outside the tests. ` +
      "A pass on a retry means the test can fail: find the cause; don't raise the retries.",
  );
  process.exit(1);
}
console.log("RESULT: BUILD PASSES. Every test that ran passed the first time.");
