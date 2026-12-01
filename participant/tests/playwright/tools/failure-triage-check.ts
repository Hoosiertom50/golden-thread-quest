// The failure-triage quest's check: every classification in the triage report cites a file in its own
// evidence bundle, and no failure is classified without one.
//
// Run it from participant/tests/playwright:
//   node tools/failure-triage-check.ts [--log <a .txt file in the attempt's logs folder>]
//
// It reads
//   ../../context/playwright/triage-report.md            (the classifications, one "## failure-X" each)
//   ../../evidence/playwright-failure-triage/playwright-attempt-014/failures/   (one folder per failure)
// and checks:
//   0. the report has no HTML comment, HTML tag, code block, HTML entity, backslash escape or invisible
//      format character (each could make text read differently to the check and to a reader); every
//      line of a section is blank, a field written "- **Name:**", or a two-space continuation of one,
//      and no section gives
//      one of its fields (Class, Evidence cited, …) more than once;
//   1a. nothing inside a bundle is a link;
//   1. every failure folder has exactly one section in the report, every section has a failure folder,
//      and nothing else sits in the failures folder;
//   2. each section's class is exactly one of the five (product bug, test defect, environment problem,
//      data problem, inconclusive), not a phrase around one ("not a test defect", "data problem or test
//      defect", "product bug?");
//   3. each section cites at least one file, and every cited file is inside that failure's OWN folder:
//      a relative path, no "..", every name matching what is on disk letter for letter (also on a file
//      system that ignores case), no link anywhere on the way, and an ordinary, non-empty file at the end.
//      Files listed under "Also seen" (other files in the bundle the entry describes) must pass the same
//      test;
//   4. each section names a next action and who takes it, and neither is a placeholder ("-", "TBD",
//      "**TBD**", "&nbsp;", anything without a letter, …);
//   5. an inconclusive section says what would settle it.
// Then, over the whole set: at least six failures. (How many of each class is printed, not checked: a
// triage should give each failure the class its evidence supports, not fill every class.)
//
// Before checking the report it tests itself: it takes the report's own sections and breaks one thing
// at a time (a citation removed, another failure's file cited, a missing file, a path out of the bundle,
// a path in the wrong letter case, two classes, a class not among the five, a negated class, no next
// action, nobody named, a placeholder, an inconclusive with nothing to settle it, a duplicate section,
// a failure left out, a second class line, a class hidden in a comment, a formatted placeholder, a comment
// that ends where it starts, a second class line as another kind of bullet, a class hidden in an HTML
// element, a second class spelled with an entity or an invisible character, a line joined to the class
// without an indent, a second class written with underscores, a second class as a nested bullet, a section
// above the first heading as an indented or underlined heading, or inside a quote or a numbered item), and confirms each broken copy is
// rejected. So a check that passes everything
// can't go unnoticed, whatever the report's wording.
//
// Finally, only for information, it compares each class with the ground truth written before the triage
// (../../context/playwright/ground-truth.md). A difference is reported, not failed: the check is about
// whether every classification is supported by a cited file, not whether it is right.
//
// Output: the home folder is shown as ~. With --log, the same output is also written to that file (never
// through a link: the logs folder and every folder above it up to participant/ must be real folders). Exit 0 when every check passes, 1 when one fails, 2 when it couldn't run.

import { closeSync, constants, existsSync, lstatSync, openSync, readdirSync, readFileSync, realpathSync, writeSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const here = resolve(fileURLToPath(new URL("..", import.meta.url)));
const participant = resolve(here, "..", "..");
const attempt = join(participant, "evidence/playwright-failure-triage/playwright-attempt-014");
const failuresDir = join(attempt, "failures");
const reportPath = join(participant, "context/playwright/triage-report.md");
const truthPath = join(participant, "context/playwright/ground-truth.md");
const CLASSES = ["product bug", "test defect", "environment problem", "data problem", "inconclusive"];
const PLACEHOLDERS = new Set(["", "-", "--", "?", "tbd", "tba", "todo", "n/a", "na", "none", "unknown", "...", "…", "x",
  "nobody", "no one", "noone", "someone", "somebody", "anyone", "nothing", "nothing yet", "not sure", "unsure",
  "later", "pending", "to be decided", "to do"]);
const FIELDS = ["Class", "Evidence cited", "Also seen", "Next action", "Who", "What would settle it"];

type Entry = { id: string; classLine: string; cited: string[]; seen: string[]; next: string; who: string; settle: string; repeated: string[]; stray: number; hidden: boolean; preamble: number };

const out: string[] = [];
const say = (line = "") => out.push(line.split(homedir()).join("~"));

// An HTML comment, any HTML tag, or a code block anywhere in the report: each can show a reader something
// other than what the check reads (a hidden element, a title attribute, a comment Markdown ends early), so
// none is allowed.
function hasHidden(text: string): boolean {
  // Also: an HTML entity (&#97; shows as "a"), a backslash before punctuation (an escape), or an invisible
  // format character (a zero-width space): each lets a line read differently to a reader than to the check.
  // Also any carriage return, form feed or vertical tab (Markdown may end a line there while the check doesn't),
  // strikethrough (~~text~~ and ~text~ show a reader something withdrawn that the check would still count:
  // so no tilde at all), and any
  // Markdown link or image ("[TBD](somewhere)" shows only "TBD", while the check would read the whole line).
  return /<!--|<[A-Za-z/!?]|^[ \t]*(```|~~~)|&[#A-Za-z0-9]+;|\\[!-\/:-@[-`{-~]|\p{Cf}|[\r\f\v]|~|\]\(|\]\[|^ {0,3}\[[^\]]+\]:/mu.test(text);
}

// A field label written any other way than "- **Name:**" at the start of a line (another bullet, an indent,
// "**Name**:"): the check would miss it while a reader sees it.
const LABEL = new RegExp(`\\*\\*\\s*(${FIELDS.join("|")})\\s*(:\\s*\\*\\*|\\*\\*\\s*:)`, "i");
// Every line of a section must be one a reader and the check see the same way: the heading, a blank line, a
// known field written "- **Name:**", or a line indented two spaces that continues the field above it. Any
// other line (an unindented line Markdown would join to the field above, "- __Class:__", "- Class:") counts.
const KNOWN = [...FIELDS, "What it shows", "Note after the comparison", "First answer, during the triage"];
function strayLabels(section: string): number {
  const lines = section.split("\n").slice(1);
  let inField = false;
  let stray = 0;
  for (const line of lines) {
    if (line.trim() === "") { inField = false; continue; }
    if (KNOWN.some((f) => line.startsWith(`- **${f}:**`))) { inField = true; continue; }
    // A continuation is indented exactly two spaces and isn't itself a list item, numbered item, heading
    // or quote (Markdown would show those as their own lines), and names no field.
    if (inField && /^  (?![-*+]\s|\d+[.)]\s|#|>|\s)\S/.test(line) && !LABEL.test(line)) continue;
    stray++;
  }
  return stray;
}

// The text above the first "## " section may hold only the title ("# ..." on its first line), blank lines
// and plain paragraph lines: each must start, unindented, with a letter, a digit, a backtick, "(" or "**"
// followed by text, and not be a numbered item or name a field. Anything else (an indented or underlined
// heading, a quote, a list or numbered item) could show a reader a section the check never reads.
function preambleProblems(preamble: string): number {
  return preamble.split("\n").filter((line, i) => {
    if (line.trim() === "" || (i === 0 && /^# \S/.test(line))) return false;
    const plain = /^([A-Za-z0-9`(]|\*\*\S)/.test(line) && !/^\d{1,9}[.)](\s|$)/.test(line) && !LABEL.test(line) &&
      !new RegExp(`(${KNOWN.join("|")})[*_\\s]*:`, "i").test(line);
    return !plain;
  }).length;
}

function parseReport(text: string): Entry[] {
  const hidden = hasHidden(text);
  const preamble = preambleProblems(text.split(/^## /m)[0]);
  return text.split(/^## /m).slice(1).map((section) => {
    // A field's value runs on over the lines after it that start with two spaces.
    const all = (name: string) => [...section.matchAll(new RegExp(`^- \\*\\*${name}:\\*\\*(.*(?:\\n  .*)*)$`, "gm"))]
      .map((m) => m[1].replace(/\s+/g, " ").trim());
    const field = (name: string) => all(name)[0] ?? "";
    const paths = (name: string) => [...field(name).matchAll(/`([^`]+)`/g)].map((m) => m[1]);
    return {
      id: section.split("\n")[0].trim(),
      classLine: field("Class"),
      cited: paths("Evidence cited"),
      seen: paths("Also seen"),
      next: field("Next action"),
      who: field("Who"),
      settle: field("What would settle it"),
      repeated: FIELDS.filter((name) => all(name).length > 1),
      stray: strayLabels(section),
      hidden,
      preamble,
    };
  });
}

// The class, if the line is exactly one of the five (any letter case, an optional final full stop).
function classOf(line: string): string | null {
  const plain = line.trim().replace(/\.$/, "").trim().toLowerCase();
  return CLASSES.includes(plain) ? plain : null;
}

// The value as a reader sees it: no Markdown emphasis or code marks, HTML tags, entities or backslash
// escapes, and no punctuation at either end. A placeholder is a value with no letter left, or one on the list.
function placeholder(value: string): boolean {
  const plain = value.replace(/<[^>]*>/g, "").replace(/&[#a-z0-9]+;/gi, " ").replace(/\\(.)/g, "$1").replace(/[*_~`]/g, "")
    .trim().replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "").replace(/\s+/g, " ").toLowerCase();
  return !/\p{L}/u.test(plain) || PLACEHOLDERS.has(plain);
}

// Why a cited path isn't a file in the failure's own folder, or null if it is.
function citedProblem(id: string, path: string): string | null {
  if (isAbsolute(path) || path.includes("\\")) return `"${path}" isn't a plain relative path`;
  const parts = path.split("/");
  if (parts.some((p) => p === ".." || p === "." || p === "")) return `"${path}" leaves its bundle or isn't a clean path`;
  if (parts[0] !== id || parts.length < 2) return `"${path}" isn't in ${id}'s own folder`;
  let at = failuresDir;
  for (const [i, name] of parts.entries()) {
    const names = existsSync(at) && lstatSync(at).isDirectory() ? readdirSync(at) : [];
    if (!names.includes(name)) {
      const other = names.find((n) => n.toLowerCase() === name.toLowerCase());
      return other ? `"${path}" doesn't match the name on disk letter for letter ("${other}")` : `"${path}" doesn't exist`;
    }
    at = join(at, name);
    const info = lstatSync(at);
    if (info.isSymbolicLink()) return `"${path}" goes through a link`;
    if (i === parts.length - 1 && !info.isFile()) return `"${path}" isn't an ordinary file`;
    if (i === parts.length - 1 && info.size === 0) return `"${path}" is empty`;
  }
  return null;
}

function folderProblems(folders: string[]): string[] {
  const all = readdirSync(failuresDir, { withFileTypes: true });
  const problems = all.filter((d) => !(d.isDirectory() && folders.includes(d.name))).map((d) => `"${d.name}" in the failures folder isn't a failure folder (failure-A, failure-B, …)`);
  // Nothing inside a bundle may be a link (or anything but a folder or an ordinary file).
  const walk = (dir: string): void => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      const at = join(dir, e.name);
      if (e.isDirectory()) walk(at);
      else if (!e.isFile()) problems.push(`"${relative(failuresDir, at)}" is a link or not an ordinary file`);
    }
  };
  for (const f of folders) walk(join(failuresDir, f));
  return problems;
}

// The problems found (empty when everything passes); writes one line per section if `report` is true.
function check(entries: Entry[], folders: string[], report: boolean): string[] {
  const problems: string[] = [];
  for (const folder of folders) {
    const count = entries.filter((e) => e.id === folder).length;
    if (count === 0) problems.push(`${folder} has no section in the report`);
    if (count > 1) problems.push(`${folder} has ${count} sections in the report (one is allowed)`);
  }
  for (const entry of entries) {
    const own: string[] = [];
    const cls = classOf(entry.classLine);
    if (!folders.includes(entry.id)) own.push("there is no failure folder with this name");
    if (!entry.classLine) own.push("no class");
    else if (!cls) own.push(`the class "${entry.classLine}" isn't exactly one of the five`);
    if (entry.preamble) own.push(`${entry.preamble} line(s) above the first section that could show a heading, a list item or a field`);
    if (entry.hidden) own.push("the report has an HTML comment, an HTML tag or a code block (none is allowed: each can hide text)");
    if (entry.stray) own.push(`${entry.stray} line(s) that aren't a field written "- **Name:**", a two-space continuation of one, or blank`);
    for (const name of entry.repeated) own.push(`"${name}" is given more than once`);
    if (entry.cited.length === 0) own.push("no cited file");
    for (const path of [...entry.cited, ...entry.seen]) {
      const problem = citedProblem(entry.id, path);
      if (problem) own.push(problem);
    }
    if (placeholder(entry.next)) own.push(entry.next ? `the next action is a placeholder ("${entry.next}")` : "no next action");
    if (placeholder(entry.who)) own.push(entry.who ? `who takes it is a placeholder ("${entry.who}")` : "nobody named to take it");
    if (cls === "inconclusive" && placeholder(entry.settle)) own.push("inconclusive, but nothing says what would settle it");
    if (report) {
      say(`${own.length ? "FAIL" : "PASS"}  ${entry.id}: ${cls ?? `(${entry.classLine || "no class"})`}; cites ${entry.cited.length} file(s)` +
        (entry.cited.length ? ` (${entry.cited.map((c) => c.split("/").pop()).join(", ")})` : "") +
        (entry.seen.length ? `; also seen ${entry.seen.length} (${entry.seen.map((c) => c.split("/").pop()).join(", ")})` : "") +
        `; next: ${entry.next || "-"}; who: ${entry.who || "-"}${entry.settle ? `; settled by: ${entry.settle}` : ""}`);
      for (const o of own) say(`        ${o}`);
    }
    problems.push(...own.map((o) => `${entry.id}: ${o}`));
  }
  if (folders.length < 6) problems.push(`only ${folders.length} failures (at least six are needed)`);
  return problems;
}

// Breaks one thing at a time in copies of the report's own sections; each broken copy must be rejected.
function selfTest(text: string, entries: Entry[], folders: string[]): boolean {
  const copy = () => entries.map((e) => ({ ...e, cited: [...e.cited], seen: [...e.seen], repeated: [...e.repeated] }));
  // The first section's class line (searched from the first "## " heading, so text above it can't be picked).
  const firstClass = text.slice(text.search(/^## /m)).match(/^- \*\*Class:\*\*.*$/m)?.[0] ?? "";
  const otherClass = classOf(entries[0]?.classLine ?? "") === "test defect" ? "product bug" : "test defect";
  const first = entries[0];
  const other = entries.find((e) => e.id !== first.id && e.cited.length);
  const inconclusive = entries.findIndex((e) => classOf(e.classLine) === "inconclusive");
  const cases: [string, (c: Entry[]) => void | Entry[]][] = [
    ["a citation removed", (c) => { c[0].cited = []; }],
    ["another failure's file cited", (c) => { c[0].cited = other ? [other.cited[0]] : [`failure-Z/error.txt`]; }],
    ["a cited file that doesn't exist", (c) => { c[0].cited = [`${first.id}/no-such-file.txt`]; }],
    ["a path out of the bundle", (c) => { c[0].cited = [`${first.id}/../../../../context/playwright/ground-truth.md`]; }],
    ["a path in the wrong letter case", (c) => { c[0].cited = first.cited.length ? [first.cited[0].toUpperCase().replace(first.id.toUpperCase(), first.id)] : []; }],
    ["two classes", (c) => { c[0].classLine = "data problem or test defect"; }],
    ["a class not among the five", (c) => { c[0].classLine = "flaky"; }],
    ["a negated class", (c) => { c[0].classLine = `not a ${classOf(first.classLine) ?? "test defect"}`; }],
    ["no next action", (c) => { c[0].next = ""; }],
    ["nobody named", (c) => { c[0].who = ""; }],
    ["a placeholder for who", (c) => { c[0].who = "TBD"; }],
    ["a formatted placeholder for who", (c) => { c[0].who = "**_TBD_**!"; }],
    ["an inconclusive with nothing to settle it", (c) => {
      const i = inconclusive >= 0 ? inconclusive : 0;
      c[i].classLine = "inconclusive";
      c[i].settle = "";
    }],
    ["a duplicate section with another class", (c) => { c.push({ ...c[1], classLine: classOf(c[1].classLine) === "test defect" ? "product bug" : "test defect" }); }],
    ["a failure left out", (c) => { c.pop(); }],
    ["a second class line", () => parseReport(text.replace(firstClass, `${firstClass}\n- **Class:** ${otherClass}`))],
    ["a class hidden in a comment", () => parseReport(text.replace(firstClass, `<!--\n${firstClass}\n-->\nClass: ${otherClass}`))],
    ["a comment that ends where it starts", () => parseReport(text.replace(firstClass, `${firstClass}\n<!-->\n- **Class:** ${otherClass}\n<!-- x -->`))],
    ["a second class line as another kind of bullet", () => parseReport(text.replace(firstClass, `${firstClass}\n* **Class:** ${otherClass}`))],
    ["a class hidden in an HTML element", () => parseReport(text.replace(firstClass, `<div hidden>\n${firstClass}\n</div>\n\n- **Class**: ${otherClass}`))],
    ["a section above the first heading, as an indented heading", () => parseReport(text.replace(/^## /m, ` ## ${entries[0]?.id ?? "failure-A"}\n\n* **Class:** ${otherClass}\n\n## `))],
    ["a section above the first heading, underlined with dashes", () => parseReport(text.replace(/^## /m, `${entries[1]?.id ?? "failure-B"}\n---------\n\n* **Class:** ${otherClass}\n\n## `))],
    ["a section above the first heading, inside a quote", () => parseReport(text.replace(/^## /m, `> ## ${entries[0]?.id ?? "failure-A"}\n>\n> Class: ${otherClass}\n\n## `))],
    ["a section above the first heading, inside a numbered item", () => parseReport(text.replace(/^## /m, `1. ## ${entries[0]?.id ?? "failure-A"}\n   Class: ${otherClass}\n\n## `))],
    ["a citation struck through with single tildes", () => parseReport(text.replace(firstClass, `${firstClass}\n- **Note after the comparison:** ~withdrawn~`))],
    ["an owner hidden behind a link", () => parseReport(text.replace(firstClass, `${firstClass}\n- **Note after the comparison:** [TBD](QA)`))],
    ["a citation struck through", () => parseReport(text.replace(firstClass, `${firstClass}\n- **Note after the comparison:** ~~withdrawn~~`))],
    ["a second class after a bare carriage return", () => parseReport(text.replace(firstClass, `${firstClass}\r* **Class:** ${otherClass}`))],
    ["a field in plain text above the first heading", () => parseReport(text.replace(/^## /m, `${entries[0]?.id ?? "failure-A"} Class: ${otherClass}. Who: nobody.\n\n## `))],
    ["a second class as a nested bullet", () => parseReport(text.replace(firstClass, `${firstClass}\n  - **Class:** ${otherClass}`))],
    ["a line joined to the class line without an indent", () => parseReport(text.replace(firstClass, `${firstClass}\nor maybe ${otherClass}`))],
    ["a second class written with underscores", () => parseReport(text.replace(firstClass, `${firstClass}\n- __Class:__ ${otherClass}`))],
    ["a second class spelled with an entity", () => parseReport(text.replace(firstClass, `${firstClass}\n- **Cl&#97;ss:** ${otherClass}`))],
    ["a second class with an invisible character", () => parseReport(text.replace(firstClass, `${firstClass}\n- **Cl\u200bass:** ${otherClass}`))],
  ];
  say("Self-test: copies of the report's own sections, each with one thing broken, must all be rejected");
  if (entries.length < 2) {
    say("  FAIL  the report has fewer than two sections to break");
    return false;
  }
  let ok = true;
  for (const [name, breakIt] of cases) {
    let broken = copy();
    broken = breakIt(broken) ?? broken;
    const changed = JSON.stringify(broken) !== JSON.stringify(entries);
    const caught = changed && check(broken, folders, false).length > 0;
    ok &&= caught;
    say(`  ${caught ? "PASS" : "FAIL"}  ${name}: ${changed ? (caught ? "rejected" : "NOT rejected") : "the copy couldn't be broken"}`);
  }
  return ok;
}

function compareWithTruth(entries: Entry[]): void {
  if (!existsSync(truthPath)) return;
  const truth = new Map<string, string>();
  for (const section of readFileSync(truthPath, "utf8").split(/^## /m).slice(1)) {
    const m = section.match(/Class it belongs to: \*\*([^*]+)\*\*/);
    if (m) truth.set(section.split("\n")[0].trim(), m[1].toLowerCase());
  }
  say();
  say("For information: each class compared with the ground truth written before the triage (not a check)");
  let same = 0;
  for (const e of entries) {
    const t = truth.get(e.id) ?? "(not in the ground truth)";
    const cls = classOf(e.classLine) ?? e.classLine;
    const agree = t === cls || t.startsWith(`${cls} (`);
    if (agree) same++;
    say(`  ${e.id}: report "${cls}", ground truth "${t}": ${agree ? "same" : "DIFFERENT"}`);
  }
  say(`  ${same} of ${entries.length} the same`);
}

function when(now: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(now.getMonth() + 1)}-${pad(now.getDate())}-${now.getFullYear()} ${now.getHours() % 12 || 12}:${pad(now.getMinutes())} ${now.getHours() < 12 ? "AM" : "PM"}`;
}

function main(): number {
  const args = process.argv.slice(2);
  let log: string | null = null;
  if (args.length) {
    if (args[0] !== "--log" || args.length !== 2) throw new Error("usage: node tools/failure-triage-check.ts [--log <file>]");
    log = resolve(args[1]);
    const logs = join(attempt, "logs");
    const where = relative(logs, log);
    if (!log.endsWith(".txt") || where.startsWith("..") || where.includes(sep)) throw new Error("--log must name a .txt file in the attempt's logs folder");
    // No link on the way: the logs folder, and every folder up to participant/, must be what they say.
    if (!existsSync(dirname(log)) || realpathSync(dirname(log)) !== join(realpathSync(participant), relative(participant, logs))) {
      throw new Error("--log must name a .txt file in the attempt's logs folder (a real folder, not reached through a link)");
    }
  }
  if (!existsSync(reportPath) || !existsSync(failuresDir)) throw new Error("the triage report or the failures folder is missing");
  const reportText = readFileSync(reportPath, "utf8");
  const entries = parseReport(reportText);
  if (entries.length === 0) throw new Error("the report has no failure sections");
  const folders = readdirSync(failuresDir, { withFileTypes: true }).filter((d) => d.isDirectory() && /^failure-[A-Z]$/.test(d.name)).map((d) => d.name).sort();
  say(`failure-triage-check, run ${when(new Date())}`);
  say(`Report: ${relative(participant, reportPath)}; bundles: ${relative(participant, failuresDir)}/ (${folders.length} failure folders)`);
  say();
  const selfOk = selfTest(reportText, entries, folders);
  say();
  say("The report");
  const problems = [...folderProblems(folders), ...check(entries, folders, true)];
  say();
  const used = CLASSES.map((c) => `${c} ${entries.filter((e) => classOf(e.classLine) === c).length}`).join(", ");
  const uncited = entries.filter((e) => e.cited.length === 0).length;
  const citeProblems = entries.flatMap((e) => e.cited.map((p) => citedProblem(e.id, p)).filter(Boolean)).length;
  say(`Failures: ${folders.length} (at least six needed). Classes used: ${used}.`);
  say(`Every classification cites a file in its own bundle: ${uncited === 0 && citeProblems === 0 ? "yes" : "NO"}. Failures classified without a cited file: ${uncited}.`);
  compareWithTruth(entries);
  say();
  for (const p of problems) say(`  problem: ${p}`);
  const passed = selfOk && problems.length === 0;
  say(`RESULT: ${passed ? "PASSED" : "FAILED"}`);
  const text = out.join("\n") + "\n";
  process.stdout.write(text);
  if (log) {
    const fd = openSync(log, constants.O_WRONLY | constants.O_CREAT | constants.O_TRUNC | constants.O_NOFOLLOW, 0o644);
    try {
      writeSync(fd, text);
    } finally {
      closeSync(fd);
    }
    console.log(`Saved: ${relative(participant, log)}`);
  }
  return passed ? 0 : 1;
}

try {
  process.exit(main());
} catch (error) {
  console.error(`COULDN'T RUN: ${error instanceof Error ? error.message.split(homedir()).join("~") : "unexpected error"}`);
  process.exit(2);
}
