// phantom-runs: runs the Flaky Phantom test (phantom.spec.ts) many times in one series and writes a
// redacted record of what happened (trap-flaky-phantom quest).
//
//   node tools/phantom-runs.ts --label "before the fix" --runs 100 --expect flaky \
//     --keep-evidence <folder> --save <log file> [--append]
//
// Options:
//   --label <text>         what this series is, printed at the top (required)
//   --runs <n>             how many times to run the test (Playwright's --repeat-each), 1 to 500; default 100
//   --workers <n>          how many runs at the same time, 1 to 8; default 1 (one after another)
//   --retries <n>          Playwright's --retries, 0 to 3; default 0. Only the retry-guard demonstration
//                          sets it: phantom.config.ts itself never retries.
//   --reverse-fix <diff>   run a throwaway copy of demo-app-flaky with this fix taken out again
//                          (patch -R), instead of demo-app-flaky itself, to show the failure returns
//   --expect flaky|clean|any
//                          flaky: the failure rate must be between 1 in 5 and 1 in 3 (rule 1);
//                          clean: no run may fail (rule 6); any: report only (default)
//   --keep-evidence <dir>  copy each failing run's evidence there (screenshot, both answer-order files,
//                          the error; the trace for the first 3), one folder per run
//   --save <file>          also write the record to this file; --append adds it after what's there
//   --report <file>        also keep Playwright's JSON report there (for tools/retry-guard.ts)
//
// Everything the series makes (test results, traces, the server's log, the JSON report, the throwaway
// copy) goes under test-results/, which Git ignores. Paths in the record are shown from this folder,
// and the home folder as ~. Exit code: 0 when the series meets --expect, 1 when it doesn't, 2 when the
// series couldn't run.

import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, copyFileSync, cpSync, existsSync, mkdirSync, lstatSync, readdirSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const VERSION = "1.5.0";
const project = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repository = resolve(project, "..", "..", "..");

function fail(message: string): never {
  console.error(`phantom-runs: ${message}`);
  process.exit(2);
}

// ---- Options ---------------------------------------------------------------------------------------
const args = process.argv.slice(2);
const options = new Map<string, string>();
const flags = new Set<string>();
const valueOptions = new Set(["--label", "--runs", "--workers", "--retries", "--reverse-fix", "--expect", "--keep-evidence", "--save", "--report"]);
for (let i = 0; i < args.length; i++) {
  const name = args[i];
  if (name === "--append") {
    flags.add(name);
    continue;
  }
  if (!valueOptions.has(name)) fail(`unknown option ${name}`);
  const value = args[i + 1];
  if (value === undefined || value.startsWith("--")) fail(`${name} needs a value`);
  if (options.has(name)) fail(`${name} given twice`);
  options.set(name, value);
  i++;
}
const label = options.get("--label") ?? fail("--label is required");
// The label is printed into the record, so it may hold only ordinary characters (no line breaks that
// could add lines that look like the tool's own PASS or RESULT lines).
if (!/^[A-Za-z0-9 ,.()'-]{1,60}$/.test(label)) fail("--label may hold only letters, digits, spaces and , . ( ) ' - (at most 60)");
const whole = (name: string, fallback: number, low: number, high: number) => {
  const text = options.get(name) ?? String(fallback);
  if (!/^[0-9]{1,3}$/.test(text) || Number(text) < low || Number(text) > high) fail(`${name} must be a whole number from ${low} to ${high}`);
  return Number(text);
};
const runs = whole("--runs", 100, 1, 500);
const workers = whole("--workers", 1, 1, 8);
const retries = whole("--retries", 0, 0, 3);
const expectation = options.get("--expect") ?? "any";
if (!["flaky", "clean", "any"].includes(expectation)) fail("--expect must be flaky, clean or any");
if (flags.has("--append") && !options.has("--save")) fail("--append needs --save");

function lstatSafe(path: string) {
  try {
    return lstatSync(path);
  } catch {
    return null;
  }
}
// Where a path really is: its nearest existing folder with every symbolic link followed, plus the rest.
function realLocation(path: string) {
  let existing = resolve(path);
  const rest: string[] = [];
  while (!existsSync(existing)) {
    // A symbolic link whose target is missing doesn't "exist", but writing to it would follow it.
    if (lstatSafe(existing)?.isSymbolicLink()) fail(`${path} goes through a symbolic link that points nowhere`);
    rest.unshift(basename(existing));
    existing = dirname(existing);
  }
  return join(realpathSync(existing), ...rest);
}
// Files this tool writes outside test-results/ must really be in this quest's evidence folder.
mkdirSync(resolve(project, "test-results"), { recursive: true });
const evidenceRoot = realpathSync(resolve(repository, "participant", "evidence", "trap-flaky-phantom"));
// Both places this tool writes must really be inside the repository, not links to somewhere else.
const realRepository = realpathSync(repository);
for (const root of [evidenceRoot, realpathSync(resolve(project, "test-results"))]) {
  if (!root.startsWith(realRepository + "/")) fail(`${root.replace(homedir(), "~")} is outside the repository (a symbolic link?)`);
}
const insideEvidence = (path: string) => {
  const full = realLocation(path);
  if (!full.startsWith(evidenceRoot + "/")) fail(`${path} must be inside participant/evidence/trap-flaky-phantom/`);
  return full;
};
const saveFile = options.has("--save") ? insideEvidence(options.get("--save")!) : null;
// A record goes in a logs/ folder as a .txt file, so --save can never overwrite PROOF.md, fix.diff or the
// manifest; checked before anything is run or emptied.
if (saveFile) {
  if (basename(dirname(saveFile)) !== "logs" || !/^[a-z0-9-]{1,60}\.txt$/.test(basename(saveFile))) fail("--save must name a .txt file in a logs/ folder");
  if (existsSync(saveFile) && !statSync(saveFile).isFile()) fail(`--save names something that isn't a file: ${options.get("--save")}`);
}
const keepFolder = options.has("--keep-evidence") ? insideEvidence(options.get("--keep-evidence")!) : null;
// The evidence folder is emptied of earlier runs' folders before each series, so it must be a folder of
// its own (named failing-runs...) holding nothing but run folders: never the attempt folder itself.
if (keepFolder) {
  if (!/^failing-runs[a-z0-9-]{0,40}$/.test(basename(keepFolder))) fail("--keep-evidence must name a folder called failing-runs or failing-runs-<something>");
  if (existsSync(keepFolder)) {
    const others = readdirSync(keepFolder).filter((entry) => !/^run-[0-9]{3}-try-[0-9]$/.test(entry) || !statSync(join(keepFolder, entry)).isDirectory());
    if (others.length > 0) fail(`--keep-evidence folder holds something other than run folders (${others.length} item(s)); it would be emptied, so it isn't used`);
  }
}
const reportCopy = options.has("--report") ? realLocation(options.get("--report")!) : null;
if (reportCopy && !reportCopy.startsWith(realpathSync(resolve(project, "test-results")) + "/")) fail("--report must be inside test-results/");

// ---- Display helpers ---------------------------------------------------------------------------------
const home = homedir();
const shown = (path: string) => {
  const inProject = relative(project, path);
  if (!inProject.startsWith("..")) return inProject;
  const inRepository = relative(repository, path);
  if (!inRepository.startsWith("..")) return inRepository;
  return path.startsWith(home) ? `~${path.slice(home.length)}` : path;
};
const redact = (text: string) => text.split(project).join(".").split(repository).join("<repository>").split(home).join("~");
const stripColour = (text: string) => text.replace(/\u001b\[[0-9;]*m/g, "");
function clock(when: Date) {
  const parts = new Intl.DateTimeFormat("en-US", {
    month: "2-digit", day: "2-digit", year: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit", hour12: true, timeZoneName: "short",
  }).formatToParts(when);
  const part = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${part("month")}-${part("day")}-${part("year")} ${part("hour")}:${part("minute")}:${part("second")} ${part("dayPeriod")} ${part("timeZoneName")}`;
}
const sha16 = (path: string) => createHash("sha256").update(readFileSync(path)).digest("hex").slice(0, 16);

// ---- Prepare the app under test ------------------------------------------------------------------
const slug = label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 30) || "series";
const results = join(project, "test-results");
mkdirSync(results, { recursive: true });
let appSetting = "demo-app-flaky";
let appNote = "demo-app-flaky/ as it is now";
const reviewPage = join(project, "demo-app-flaky", "review.html");
if (options.has("--reverse-fix")) {
  const diff = resolve(options.get("--reverse-fix")!);
  if (!existsSync(diff)) fail(`no diff at ${shown(diff)}`);
  appSetting = `test-results/phantom-app-${slug}`;
  const copy = join(project, appSetting);
  rmSync(copy, { recursive: true, force: true });
  cpSync(join(project, "demo-app-flaky"), copy, { recursive: true });
  for (const leftover of ["orders.json.lock"]) rmSync(join(copy, "data", leftover), { force: true });
  // The fix taken out again: the diff applied in reverse, refusing to guess if it doesn't fit exactly.
  // -N: if the fix is already out (the diff looks applied in reverse), patch refuses instead of offering
  // to apply it forward, which would put the fix IN while this record said it was taken out.
  const reverse = spawnSync("patch", ["-R", "-N", "-p1", "--fuzz=0", "--no-backup-if-mismatch", "-d", copy, "-i", diff], { encoding: "utf8", input: "" });
  if (reverse.status !== 0) fail(`the fix couldn't be taken out of the copy: ${redact((reverse.stdout + reverse.stderr).trim())}`);
  if (sha16(join(copy, "review.html")) === sha16(reviewPage)) fail("taking the fix out changed nothing in review.html");
  appNote = `a throwaway copy of demo-app-flaky/ (${appSetting}/) with ${shown(diff)} taken out again (patch -R)`;
}
const appReview = join(project, appSetting, "review.html");
// How often the server answers slowly, read from the server itself so the record can't drift from it.
const slowSetting = /^const SLOW_CHANCE = (0\.[0-9]{1,2});$/m.exec(readFileSync(join(project, appSetting, "server.js"), "utf8"));
if (!slowSetting) fail("couldn't find SLOW_CHANCE in the server");
const slowChance = Math.round(Number(slowSetting[1]) * 100);

// ---- Run the series -----------------------------------------------------------------------------------
const output = join(results, `phantom-${slug}`);
const report = join(results, `phantom-${slug}.json`);
const serverLog = join(results, `phantom-${slug}-server.jsonl`);
for (const old of [output, report, serverLog]) rmSync(old, { recursive: true, force: true });
writeFileSync(serverLog, "");
const command = ["playwright", "test", "-c", "phantom.config.ts", "--repeat-each", String(runs), "--workers", String(workers), "--retries", String(retries)];
const started = new Date();
const run = spawnSync("npx", command, {
  cwd: project,
  encoding: "utf8",
  maxBuffer: 64 * 1024 * 1024,
  env: { ...process.env, PHANTOM_APP: appSetting, PHANTOM_LOG: serverLog, PHANTOM_OUTPUT: output, PHANTOM_JSON: report, CI: "" },
});
const finished = new Date();
if (!existsSync(report)) fail(`Playwright wrote no report (exit ${run.status}): ${redact(stripColour(run.stderr || run.stdout).trim().split("\n").slice(-5).join(" | "))}`);
if (reportCopy) copyFileSync(report, reportCopy);

// ---- Read the report and the server's log ------------------------------------------------------------
type Attempt = { status: string; retry: number; errors: { message?: string }[]; attachments: { name: string; path?: string; body?: string; contentType: string }[]; annotations: { type: string; description?: string }[] };
type Test = { status: string; results: Attempt[]; annotations: { type: string; description?: string }[] };
let json: any;
try {
  json = JSON.parse(readFileSync(report, "utf8"));
} catch {
  fail(`Playwright's report ${shown(report)} isn't readable JSON`);
}
const tests: Test[] = [];
const walk = (suite: any) => {
  for (const spec of suite.specs ?? []) for (const test of spec.tests ?? []) tests.push(test);
  for (const child of suite.suites ?? []) walk(child);
};
for (const suite of json.suites ?? []) walk(suite);
if (json.errors?.length) fail(`Playwright reported errors outside the test: ${redact(stripColour(json.errors.map((e: any) => e.message).join(" | ")))}`);
if (tests.length !== runs) fail(`expected ${runs} runs in the report, found ${tests.length}`);
// Every run must have at least one attempt (an interrupted series can list a test that never ran).
if (tests.some((test) => test.results.length === 0)) fail("a run in the report has no attempt: the series was interrupted");

const runName = (attempt: Attempt) => attempt.annotations.find((a) => a.type === "run")?.description ?? "";
// Every attempt must have named itself; one that failed before it could (a browser that didn't start)
// would have no server record and nowhere to keep its evidence.
for (const test of tests) for (const attempt of test.results) {
  if (!/^run-[0-9]{3}-try-[0-9]$/.test(runName(attempt))) fail(`an attempt has no run name (status ${attempt.status}): it failed before the test began`);
}
const repetition = (attempt: Attempt) => runName(attempt).replace(/^run-([0-9]+)-try-[0-9]+$/, "$1");
type Answer = { run: string; quantity: number; status: number; totalCents?: number; delayMs: number; receivedMs: number; answeredMs: number };
const answers = new Map<string, Answer[]>();
const refused: Answer[] = [];
for (const line of readFileSync(serverLog, "utf8").split("\n")) {
  if (line.trim() === "") continue;
  let entry: Answer;
  try {
    entry = JSON.parse(line);
  } catch {
    fail(`a line of the server's log ${shown(serverLog)} isn't readable JSON`);
  }
  if (entry.status !== 200) {
    refused.push(entry);
    continue;
  }
  if (!answers.has(entry.run)) answers.set(entry.run, []);
  answers.get(entry.run)!.push(entry);
}
// For one attempt: did the server send the answer for 1 ticket last, and how long between the requests?
// The send order is the order of the log's lines (the server writes each line as it sends the answer, one
// at a time), not the times in them, which are rounded to 0.1 ms and can be equal.
function order(name: string) {
  const list = answers.get(name) ?? [];
  const one = list.find((a) => a.quantity === 1);
  const two = list.find((a) => a.quantity === 2);
  if (!one || !two || list.length !== 2) return null;
  return { oneLast: list.indexOf(one) > list.indexOf(two), gap: Math.round((two.receivedMs - one.receivedMs) * 10) / 10, one, two };
}

// ---- Classify each run ------------------------------------------------------------------------------
const lines: string[] = [];
const say = (text = "") => lines.push(text);
const finalStatus = (test: Test) => (test.results.length > 0 ? test.results[test.results.length - 1].status : "none");
const firstTryFailed = tests.filter((t) => t.results[0]?.status !== "passed");
const passedFirstTry = tests.filter((t) => t.results[0]?.status === "passed");
const passedOnRetry = tests.filter((t) => t.results[0]?.status !== "passed" && finalStatus(t) === "passed");
const failedEveryTry = tests.filter((t) => finalStatus(t) !== "passed");
const allAttempts = tests.flatMap((t) => t.results);
const outOfOrder = allAttempts.filter((a) => order(runName(a))?.oneLast === true);
const failedAttempts = allAttempts.filter((a) => a.status !== "passed");
const missingOrder = allAttempts.filter((a) => order(runName(a)) === null);
const gaps = allAttempts.map((a) => order(runName(a))?.gap).filter((g): g is number => typeof g === "number").sort((a, b) => a - b);
const names = (list: Attempt[]) => (list.length === 0 ? "none" : list.map(runName).join(", "));
const sameSet = (a: Attempt[], b: Attempt[]) => names(a) === names(b);

// ---- The record -----------------------------------------------------------------------------------------
say(`phantom-runs ${VERSION}, series started ${clock(started)}, finished ${clock(finished)}`);
say(`Series: ${label}`);
say(`App under test: ${appNote}; its review.html: SHA-256 first 16 hex ${sha16(appReview)}`);
say(`Server: answers ${slowChance} in 100 total requests slowly (250 to 350 ms) and the rest in 5 to 40 ms, at random with no fixed seed (SLOW_CHANCE in demo-app-flaky/server.js).`);
say("Test: phantom.spec.ts (open the review page for 1 ticket, choose 2, wait for both totals to arrive, expect $55.00).");
say(`Command, from participant/tests/playwright: npx ${command.join(" ")}`);
say(`Configuration phantom.config.ts: retries 0 in the file${retries > 0 ? ` (overridden to ${retries} on the command line for this series)` : ""}; ${workers} worker(s); Playwright's default time limits (5 s a check, 30 s a test), none raised.`);
say(`Files that must not change between series (SHA-256 first 16 hex): phantom.config.ts ${sha16(join(project, "phantom.config.ts"))}, phantom.spec.ts ${sha16(join(project, "phantom.spec.ts"))}, demo-app-flaky/server.js ${sha16(join(project, appSetting, "server.js"))}`);
say(`Playwright exit code: ${run.status}`);
say();
const rate = (n: number) => `${n} of ${runs} (${Math.round((n / runs) * 1000) / 10}%)`;
say(`Runs: ${runs}   failed on the first try: ${rate(firstTryFailed.length)}   passed on the first try: ${passedFirstTry.length}`);
if (retries > 0) say(`With ${retries} retries: passed only on a retry (Playwright calls this "flaky"): ${passedOnRetry.length}; failed every try (red): ${failedEveryTry.length}`);
say();
say("Each run's first try, in order (. passed, F failed):");
for (let i = 0; i < tests.length; i += 50) {
  const slice = tests.slice(i, i + 50).map((t) => (t.results[0]?.status === "passed" ? "." : "F")).join("");
  say(`  ${String(i + 1).padStart(3, "0")}-${String(Math.min(i + 50, tests.length)).padStart(3, "0")}  ${slice}`);
}
say();
say(`Gap between the request for 1 ticket and the request for 2 (server's log), every attempt: shortest ${gaps[0] ?? "?"} ms, median ${gaps[Math.floor(gaps.length / 2)] ?? "?"} ms, longest ${gaps[gaps.length - 1] ?? "?"} ms`);
say(`Attempts where the server sent the answer for 1 ticket AFTER the answer for 2 (out of order): ${outOfOrder.length} of ${allAttempts.length}`);
say(`Attempts that failed: ${failedAttempts.length} of ${allAttempts.length}`);
if (missingOrder.length > 0) say(`Attempts without both answers in the server's log: ${names(missingOrder)}`);
const wrongTotals = [...answers.values()].flat().filter((a) => a.totalCents !== a.quantity * 2750);
say(`Server: total requests refused (not status 200): ${refused.length}; answers with a total other than quantity x $27.50: ${wrongTotals.length}`);
say();

// Failing attempts, with what they showed and the evidence kept. The keep folder is emptied of earlier
// series' run folders first (checked above to hold nothing else), so it shows this series only.
const kept: string[] = [];
if (keepFolder) {
  if (existsSync(keepFolder)) for (const entry of readdirSync(keepFolder)) rmSync(join(keepFolder, entry), { recursive: true, force: true });
  mkdirSync(keepFolder, { recursive: true });
}
if (failedAttempts.length > 0) {
  say("Failing attempts, with what the page showed and the evidence kept:");
  let tracesKept = 0;
  for (const attempt of failedAttempts) {
    const name = runName(attempt);
    const message = stripColour(attempt.errors.map((e) => e.message ?? "").join("\n"));
    const received = /Received: "([^"]*)"/.exec(message)?.[1];
    const expected = /Expected: "([^"]*)"/.exec(message)?.[1];
    const showed = received !== undefined ? `showed ${received === "" ? "no total" : received} (expected ${expected ?? "?"})` : `failed: ${redact(message.split("\n")[0] ?? "")}`;
    say(`  ${name}: ${showed}`);
    const timing = order(name);
    if (timing) {
      const later = Math.round((timing.one.answeredMs - timing.two.answeredMs) * 10) / 10;
      say(
        `     server: asked for 1 ticket at ${timing.one.receivedMs} ms (waited ${timing.one.delayMs} ms), for 2 at ${timing.two.receivedMs} ms (waited ${timing.two.delayMs} ms); ` +
          (timing.oneLast ? `the answer for 1 went out ${later} ms AFTER the answer for 2` : "the answers went out in order"),
      );
    }
    if (keepFolder) {
      const folder = join(keepFolder, name);
      mkdirSync(folder, { recursive: true });
      const files: string[] = [];
      for (const attachment of attachmentsOf(attempt)) {
        if (attachment.name === "trace" && tracesKept >= 3) continue;
        const target = join(folder, attachment.fileName);
        if (attachment.name === "trace" && attachment.path) {
          // A trace records the test file's full address (the home folder included), so it is copied
          // through the failure-evidence quest's tool, which replaces the home folder with ~ inside it.
          const scratch = join(results, `phantom-trace-copy-${slug}-${name}`);
          rmSync(scratch, { recursive: true, force: true });
          const copied = spawnSync("node", ["tools/copy-failure-bundle.ts", dirname(attachment.path), scratch], { cwd: project, encoding: "utf8" });
          if (copied.status !== 0 || !existsSync(join(scratch, basename(attachment.path)))) {
            fail(`couldn't copy ${name}'s trace with the home folder hidden: ${redact((copied.stdout + copied.stderr).trim())}`);
          }
          copyFileSync(join(scratch, basename(attachment.path)), target);
          rmSync(scratch, { recursive: true, force: true });
        } else if (attachment.path) copyFileSync(attachment.path, target);
        else if (attachment.body !== undefined) writeFileSync(target, Buffer.from(attachment.body, "base64"));
        else continue;
        files.push(attachment.fileName);
        if (attachment.name === "trace") tracesKept++;
      }
      writeFileSync(join(folder, "error.txt"), `${redact(message).trim()}\n`);
      files.push("error.txt");
      kept.push(name);
      say(`     kept: ${shown(folder)}/ (${files.join(", ")})`);
    }
  }
  say();
}

// A failing attempt's files: the screenshot, the trace and the two answer-order files the test attached.
function attachmentsOf(attempt: Attempt) {
  const list: { name: string; fileName: string; path?: string; body?: string }[] = [];
  for (const a of attempt.attachments) {
    if (a.name === "screenshot" && a.path) list.push({ name: a.name, fileName: "screenshot.png", path: a.path });
    else if (a.name === "trace" && a.path) list.push({ name: a.name, fileName: "trace.zip", path: a.path });
    else if (a.name.endsWith("-answer-order.txt")) list.push({ name: a.name, fileName: a.name, path: a.path, body: a.body });
  }
  return list;
}

// ---- Checks -------------------------------------------------------------------------------------------------
const checks: [boolean, string][] = [];
const check = (ok: boolean, text: string) => checks.push([ok, text]);
check(runs >= 30, `at least 30 runs (${runs})`);
check(missingOrder.length === 0, "the server's log has both answers for every attempt");
check(refused.length === 0 && wrongTotals.length === 0, "the server refused nothing and every total it sent was right for its quantity");
if (expectation === "flaky") {
  const low = Math.ceil(runs / 5);
  const high = Math.floor(runs / 3);
  check(firstTryFailed.length >= low && firstTryFailed.length <= high, `failure rate between 1 in 5 and 1 in 3: ${rate(firstTryFailed.length)}; for ${runs} runs that is ${low} to ${high}`);
  check(sameSet(failedAttempts, outOfOrder), "the failing attempts are exactly the attempts whose answers the server sent out of order");
  if (keepFolder) check(kept.length === failedAttempts.length && failedAttempts.length > 0, `evidence kept from every failing attempt (${kept.length} of ${failedAttempts.length})`);
}
if (expectation === "clean") {
  check(failedAttempts.length === 0, `no attempt failed (${failedAttempts.length} failed)`);
  check(retries === 0, "no retries were allowed");
  // The rule for a fix is 100 runs without a failure, more than the 30 that are enough to measure a rate.
  check(runs >= 100, `at least 100 runs to show a fix (${runs})`);
  const outOfOrderPassed = outOfOrder.filter((a) => a.status === "passed").length;
  const outcome =
    outOfOrder.length === 0
      ? "so none came up to test the fix"
      : outOfOrderPassed === outOfOrder.length
        ? "and every one of them passed: the page ignored the late answer"
        : `and ${outOfOrderPassed} of them passed; ${outOfOrder.length - outOfOrderPassed} failed`;
  say(`Out-of-order answers happened in ${outOfOrder.length} of ${allAttempts.length} attempts, ${outcome}.`);
  say();
}
for (const [ok, text] of checks) say(`${ok ? "PASS" : "FAIL"}  ${text}`);
const passed = checks.every(([ok]) => ok);
say(`RESULT: ${expectation === "any" ? "REPORTED" : passed ? (expectation === "flaky" ? "FLAKY AS REQUIRED" : "CLEAN") : "NOT AS EXPECTED"}`);

const text = redact(`${lines.join("\n")}\n`);
process.stdout.write(text);
if (saveFile) {
  mkdirSync(dirname(saveFile), { recursive: true });
  if (flags.has("--append") && existsSync(saveFile)) appendFileSync(saveFile, `\n===== appended =====\n\n${text}`);
  else writeFileSync(saveFile, text);
  console.log(`Saved: ${shown(saveFile)}`);
}
process.exit(expectation === "any" || passed ? 0 : 1);
