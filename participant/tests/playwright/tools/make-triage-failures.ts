// The failure-triage quest: produces the six failures and their evidence bundles.
//
// Run it from participant/tests/playwright:
//   node tools/make-triage-failures.ts [--again]
//   node tools/make-triage-failures.ts --print-truth   (only prints each failure's ground-truth section,
//                                                       for tools/triage-supporting-checks.sh; makes nothing)
//
// It refuses to run when the ground truth already exists, unless --again is given: running again after a
// triage would rewrite the bundles and the ground truth, so they would no longer be the ones triaged.
//
// For each failure it copies the demo app into a new temporary folder OUTSIDE the repository (the real
// demo-app/ and its saved orders are only read), gives the copy its own saved orders, changes the copy
// where that failure needs it, starts the copy on its own port, runs one test from triage-tests/ against
// it with triage.config.ts, stops it, and copies the evidence into
//   ../../evidence/playwright-failure-triage/playwright-attempt-014/failures/failure-<letter>/
// as: run.txt (the test runner's output) and one folder per attempt (Playwright's trace.zip and
// screenshot, and the recorder's console.txt, failed-requests.txt and error.txt), copied with
// tools/copy-failure-bundle.ts so the home folder is shown as ~.
//
// The letters are neutral on purpose. What was done to each copy is in this file's FAILURES list (the
// answer key) and is written to participant/context/playwright/ground-truth.md, both kept apart from the
// triage: whoever triages the bundles (Tom) reads neither until the triage is done, only the evidence.
//
// Safety: a copy is started only on a port where nothing is listening, it answers GET /__triage-copy with a
// random ID made for this run (checked by the maker and by the tests' globalSetup, triage-copy-check.ts), and
// the run stops if the copy's own server isn't the one answering (so a test can never save orders into another server, such as the
// real demo app); the copy's data folder must be a real folder, not a link; each bundle is first built in
// a new folder and only then put in place; each test run is limited to 3 minutes.
//
// A failure counts as made only when its run failed (E: failed once, then passed on the retry) AND its
// output, error.txt or failed-requests.txt shows the planned sign (its FAILURES entry's `sign`), so a run that failed for another
// reason (no browser installed, a typo in a test) isn't passed off as the planned failure. The ground truth
// is written only when all six were made this way. (The ground truth handed in was written by an earlier
// version, which wrote it first, before the runs, and checked only that each run failed.)
//
// Exit 0 when all six bundles are made, 1 when a failure didn't fail as planned, 2 for anything else.

import { spawn, spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = resolve(fileURLToPath(new URL("..", import.meta.url)));            // participant/tests/playwright
const demoApp = join(here, "demo-app");
const participant = resolve(here, "..", "..");
const bundles = join(participant, "evidence/playwright-failure-triage/playwright-attempt-014/failures");
const groundTruth = join(participant, "context/playwright/ground-truth.md");

type Change = { file: string; before: string; after: string };
type Failure = {
  letter: string;
  test: string;
  retries: number;
  startServer: boolean;
  seed: string;              // the copy's saved orders (data/orders.json)
  changes: Change[];
  sign: RegExp;              // what the run's output, error.txt or failed-requests.txt must show, so it failed for the planned reason
  truth: { cause: string; how: string; cls: string };
};

const EMPTY = "[]\n";
const FAILURES: Failure[] = [
  {
    letter: "A", test: "orders-list.triage.ts", retries: 0, startServer: true,
    sign: /GET \S+\/api\/orders -> 500[\s\S]*The saved orders file can\'t be read/,
    seed: JSON.stringify([{ id: "o-seed-1", name: "Avery Seed", event: "spring-concert", quantity: 9 }], null, 2) + "\n",
    changes: [],
    truth: {
      cls: "data problem",
      cause: "The copy's saved orders hold one record with 9 tickets, more than the 6 an order may have. The app is unchanged and rightly refuses to list a file with an invalid record.",
      how: "data/orders.json of the copy was written with quantity 9 for Avery Seed's order.",
    },
  },
  {
    letter: "B", test: "review-total.triage.ts", retries: 0, startServer: true, seed: EMPTY,
    sign: /Expected: "\$165\.00"[\s\S]*Received: "\$150\.00"/,
    changes: [{
      file: "review.html",
      before: "        const cents = quantity * (event.ticketCents + event.feeCents);",
      after: "        const cents = quantity * event.ticketCents;",
    }],
    truth: {
      cls: "product bug",
      cause: "The review page leaves the $2.50 fee out of the total, every time (CHK-07: the total must include fees).",
      how: "review.html of the copy computes quantity * ticketCents, without feeCents.",
    },
  },
  {
    letter: "C", test: "save-order.triage.ts", retries: 0, startServer: true, seed: EMPTY,
    sign: /Expected substring: "Order saved for Triage Buyer"[\s\S]*Received string: +""/,
    changes: [{
      file: "server.js",
      before: "        handleOrders(request, response, path, bodyText);",
      after: "        if (request.method === \"POST\") { setTimeout(() => { try { handleOrders(request, response, path, bodyText); } catch { /* late */ } }, 20_000); return; }\n        handleOrders(request, response, path, bodyText);",
    }],
    truth: {
      cls: "inconclusive",
      cause: "The copy's server waits 20 seconds before answering a save, so the page is still waiting when the test gives up after 10 seconds. From the bundle this looks the same as a server that hangs (a bug), a slow test machine or network (environment), or a test whose wait is too short (test defect).",
      how: "server.js of the copy delays every POST /api/orders by 20 seconds.",
    },
  },
  {
    letter: "D", test: "save-message.triage.ts", retries: 0, startServer: true, seed: EMPTY,
    sign: /Expected substring: "Order confirmed for Message Buyer"[\s\S]*Received string: +"Order saved for Message Buyer/,
    changes: [],
    truth: {
      cls: "test defect",
      cause: "The test expects the message \"Order confirmed for Message Buyer\", but the app (unchanged) correctly says \"Order saved for Message Buyer.\" The test's expected wording is wrong.",
      how: "Nothing was changed in the copy; the test triage-tests/save-message.triage.ts expects the wrong text.",
    },
  },
  {
    letter: "E", test: "review-total.triage.ts", retries: 1, startServer: true, seed: EMPTY,
    sign: /Expected: "\$165\.00"[\s\S]*Received: "\$150\.00"/,
    changes: [
      {
        file: "server.js",
        before: "  if (path === \"/review\") return reviewPage;",
        after: "  if (path === \"/review\") return reviewServed++ === 0 ? reviewPageFirst : reviewPage;",
      },
      {
        file: "server.js",
        before: "const ordersPage = readFileSync(new URL(\"./orders.html\", import.meta.url));",
        after: "const ordersPage = readFileSync(new URL(\"./orders.html\", import.meta.url));\nlet reviewServed = 0;\nconst reviewPageFirst = Buffer.from(reviewPage.toString().replace(\"quantity * (event.ticketCents + event.feeCents)\", \"quantity * event.ticketCents\"));",
      },
    ],
    truth: {
      cls: "product bug (it passes on retry)",
      cause: "The first review page the server sends after it starts leaves the fee out of the total; every later one is right. So the test fails on its first attempt and passes on the retry. A real bug that only shows on a fresh server (like a cold cache after a deploy): the retry hides it.",
      how: "server.js of the copy sends a version of review.html without the fee for the first /review request only.",
    },
  },
  {
    letter: "F", test: "review-total.triage.ts", retries: 0, startServer: false, seed: EMPTY,
    sign: /net::ERR_CONNECTION_REFUSED/,
    changes: [],
    truth: {
      cls: "environment problem",
      cause: "No server is running at the address the test uses, so the page never loads: the connection is refused.",
      how: "The copy was never started; the test was pointed at its port anyway.",
    },
  },
];

// Refuses a link anywhere under a folder: a copied link would make an edit to the copy write through to
// the original file (the real demo app must only ever be read).
function refuseLinks(dir: string, skip: string): void {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const at = join(dir, e.name);
    if (at === skip) continue;
    if (e.isSymbolicLink() || (!e.isDirectory() && !e.isFile())) throw new Error(`demo-app holds a link or special file (${e.name}); refusing to copy the app`);
    if (e.isDirectory()) refuseLinks(at, skip);
  }
}

function hideFolders(text: string, extra: string[]): string {
  let out = text;
  for (const folder of extra) out = out.split(folder).join("<copy of the demo app>");
  return out.split(homedir()).join("~");
}

function replaceOnce(path: string, before: string, after: string): void {
  const text = readFileSync(path, "utf8");
  const count = text.split(before).length - 1;
  if (count !== 1) throw new Error(`a planned change was found ${count} times in the copy's ${path.split("/").pop()}`);
  writeFileSync(path, text.replace(before, after));
}

async function waitForServer(url: string): Promise<void> {
  for (let i = 0; i < 50; i++) {
    try {
      const answer = await fetch(url);
      if (answer.ok) return;
    } catch { /* not yet */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error("the copy of the demo app didn't start");
}

async function closedPort(port: number): Promise<boolean> {
  try {
    await fetch(`http://127.0.0.1:${port}/`);
    return false;
  } catch {
    return true;
  }
}

async function makeOne(failure: Failure, index: number): Promise<boolean> {
  const temp = mkdtempSync(join(tmpdir(), "triage-"));
  const copy = join(temp, "app");
  const output = join(here, "test-results", "triage", failure.letter);
  const port = 4300 + index;
  const target = join(bundles, `failure-${failure.letter}`);
  let server: ReturnType<typeof spawn> | undefined;
  try {
    const realData = join(demoApp, "data");
    if (lstatSync(realData).isSymbolicLink()) throw new Error("demo-app/data is a link; refusing to copy the app");
    refuseLinks(demoApp, realData);                      // no link in the app (the data folder is checked above)
    cpSync(demoApp, copy, { recursive: true, filter: (src) => src !== realData && !src.startsWith(`${realData}/`) });
    refuseLinks(copy, join(copy, "data"));               // and none in the copy, before anything in it is edited
    mkdirSync(join(copy, "data"));                       // a new, real folder in the copy (never the real data)
    writeFileSync(join(copy, "data", "orders.json"), failure.seed);
    for (const change of failure.changes) replaceOnce(join(copy, change.file), change.before, change.after);
    // The copy answers GET /__triage-copy with this run's random ID, so the maker and the tests' globalSetup
    // (triage-copy-check.ts) can tell it from any other server, the real demo app included.
    const copyId = randomUUID();
    replaceOnce(join(copy, "server.js"), "createServer((request, response) => {",
      'createServer((request, response) => {\n  if (request.url === "/__triage-copy") { response.end(process.env.TRIAGE_COPY_ID ?? ""); return; }');
    if (!(await closedPort(port))) {
      throw new Error(`port ${port} is in use; stop whatever is running there and try again`);
    }
    if (failure.startServer) {
      server = spawn(process.execPath, [join(copy, "server.js")], {
        env: { ...process.env, TIXLY_DEMO_PORT: String(port), TIXLY_API_KEY: "", TRIAGE_COPY_ID: copyId },
        stdio: "ignore",
      });
      await waitForServer(`http://127.0.0.1:${port}/`);
      if (server.exitCode !== null) throw new Error(`the copy's server stopped; something else answered on port ${port}`);
      const id = await fetch(`http://127.0.0.1:${port}/__triage-copy`).then((r) => r.text()).catch(() => "");
      if (id.trim() !== copyId) throw new Error(`the server on port ${port} isn't this run's copy; stopping before any test runs`);
    }
    rmSync(output, { recursive: true, force: true });
    const run = spawnSync("npx", ["playwright", "test", "--config", "triage.config.ts", failure.test], {
      cwd: here,
      encoding: "utf8",
      timeout: 180_000,
      env: { ...process.env, TIXLY_BASE_URL: `http://127.0.0.1:${port}`, TRIAGE_COPY_ID: copyId, TRIAGE_RETRIES: String(failure.retries), TRIAGE_OUTPUT: output, FORCE_COLOR: "0" },
    });
    const log = hideFolders(`${run.stdout ?? ""}${run.stderr ?? ""}`, [copy, temp]);
    const errors = existsSync(output) ? readdirSync(output, { withFileTypes: true }).filter((e) => e.isDirectory())
      .flatMap((e) => ["error.txt", "failed-requests.txt"].map((n) => join(output, e.name, n))).filter((f) => existsSync(f))
      .map((f) => readFileSync(f, "utf8")).join("\n") : "";
    const failedWithSign = failure.sign.test(`${log}\n${errors}`);
    const failedAsPlanned = failedWithSign && (failure.letter === "E" ? /1 flaky/.test(log) && run.status === 0 : run.status !== 0);
    const building = `${target}.new`;
    rmSync(building, { recursive: true, force: true });
    mkdirSync(building, { recursive: true });
    writeFileSync(join(building, "run.txt"), `$ npx playwright test --config triage.config.ts ${failure.test}` +
      `${failure.retries ? ` (retries: ${failure.retries})` : ""}\n\n${log}`);
    for (const attempt of existsSync(output) ? readdirSync(output, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name) : []) {
      const copied = spawnSync(process.execPath, [join(here, "tools", "copy-failure-bundle.ts"), join(output, attempt), join(building, attempt)], { cwd: here, encoding: "utf8" });
      if (copied.status !== 0) throw new Error(`copying the evidence of ${attempt} failed`);
    }
    rmSync(target, { recursive: true, force: true });
    renameSync(building, target);
    console.log(`failure-${failure.letter}: ${failedAsPlanned ? "made" : "DID NOT FAIL AS PLANNED"} (${readdirSync(target).length} item(s))`);
    return failedAsPlanned;
  } finally {
    server?.kill("SIGTERM");
    rmSync(temp, { recursive: true, force: true });
  }
}

function made(): string {
  const now = new Date();
  const hour = now.getHours() % 12 || 12;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(now.getMonth() + 1)}-${pad(now.getDate())}-${now.getFullYear()} ${hour}:${pad(now.getMinutes())} ${now.getHours() < 12 ? "AM" : "PM"}`;
}

function writeGroundTruth(): void {
  const lines = [
    "# Ground truth: the real cause of each failure",
    "",
    `Written by tools/make-triage-failures.ts when the failures were made (${made()}), before any triage.`,
    "Kept apart from the triage report (participant/context/playwright/triage-report.md). Do not open it until",
    "the triage is done. Each failure ran against its own throw-away copy of the demo app; the real demo app",
    "and its saved orders were only read.",
    "",
  ];
  writeFileSync(groundTruth, [...lines, ...truthSections()].join("\n"));
}

// Each failure's section of the ground truth, from the FAILURES list.
function truthSections(): string[] {
  const lines: string[] = [];
  for (const f of FAILURES) {
    lines.push(`## failure-${f.letter}`, "", `- Test: \`triage-tests/${f.test}\`${f.retries ? ` (with ${f.retries} retry)` : ""}`,
      `- What was done: ${f.truth.how}`, `- Real cause: ${f.truth.cause}`, `- Class it belongs to: **${f.truth.cls}**`, "");
  }
  return lines;
}

if (process.argv.includes("--print-truth")) {
  process.stdout.write(truthSections().join("\n"));
  process.exit(0);
}

try {
  if (!existsSync(join(demoApp, "server.js"))) throw new Error("run this from participant/tests/playwright");
  if (existsSync(groundTruth) && !process.argv.includes("--again")) {
    throw new Error("the ground truth already exists, so a triage may be under way or done; run with --again to make new failures (this rewrites the bundles and the ground truth)");
  }
  mkdirSync(bundles, { recursive: true });
  rmSync(groundTruth, { force: true });
  let ok = true;
  for (const [i, failure] of FAILURES.entries()) ok = (await makeOne(failure, i)) && ok;
  if (ok) writeGroundTruth();
  console.log(ok ? "All six failures made. Ground truth written (don't open it until the triage is done)."
    : "Some failures didn't fail as planned (see above), so no ground truth was written; don't triage these bundles.");
  process.exit(ok ? 0 : 1);
} catch (error) {
  const message = error instanceof Error ? error.message : "unexpected error";
  console.error(`Couldn't make the failures: ${message.split(tmpdir()).join("<temp>").split("/private/var/folders").join("<temp>").split(homedir()).join("~")}`);
  process.exit(2);
}
