#!/usr/bin/env node
// Sync work items from a (pretend) tracker into synced/, never touching notes/ (quest context-local-notes-boundary).
//
//   node --permission --allow-fs-read=<workspace> --allow-fs-read=<tracker.json> --allow-fs-read=<this tools folder> \
//        --allow-fs-write=<workspace>/synced --allow-fs-write=<workspace>/archive \
//        participant/tools/notes-sync.mjs --tracker <tracker.json> --workspace <workspace> --today MM-DD-YYYY
// (Node 22: one --allow-fs-* flag per path, absolute paths.)
//
// The workspace holds three folders (see participant/context/notes/layout.md):
//   synced/   one file per item, written only by this sync; rewritten from the tracker every run
//   notes/    one file per item, written only by people; this sync only reads it (to find conflicts)
//   archive/  dated copies of the notes of items missing from the tracker for a long time (written by this sync)
//
// What a run does:
//   - every tracker item: write synced/<KEY>.md, counting it as new, changed or unchanged;
//   - an item in synced/ but not in the tracker: keep its file, mark it "Missing from the tracker since <date>"
//     (the first date it was missed), keep its fields as they were; never delete anything;
//   - an item that was missing and is back: clear the mark and report it as returned;
//   - a note that quotes a tracker value in the marked form `status: In progress` while the tracker now says
//     something else: report a conflict naming the item, the field and both values; change neither;
//   - an item missing for --archive-after days or more: copy its note into archive/ with the date (once);
//     the note itself stays where it is.
// Two guards keep it out of notes/: every write goes through writeOwned(), which refuses any path outside
// synced/ and archive/; and the run is started with Node's permission mode, so the Node runtime refuses
// a write to notes/ even if a bug bypasses writeOwned(). The one write that bypasses writeOwned() on purpose
// is --simulate-bug, which exists only so the boundary check can prove the lock catches such a bug.
//
// Exit 0 when the sync finished (conflicts and missing items are reported, not errors); 2 for bad input
// (including a workspace folder that is a symlink, or a link inside synced/, notes/ or archive/); 3 when the lock or the guard refused an access; 4 for any
// other error (for example a folder where a file should be). Prints only workspace-relative paths. Node 22, no packages.
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const VERSION = "1.4.0";
const FIELDS = ["title", "status", "assignee", "priority", "updated"];
const KEY = /^[A-Z][A-Z0-9]{1,9}-\d{1,6}$/;
const DATE = /^(\d{2})-(\d{2})-(\d{4})$/;
const MISSING = /^- tracker: Missing from the tracker since (\d{2}-\d{2}-\d{4})$/m;

class InputProblem extends Error {}

function args(argv) {
  const out = { archiveAfter: 14 };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i], v = argv[i + 1];
    if (a === "--tracker") { out.tracker = v; i++; }
    else if (a === "--workspace") { out.workspace = v; i++; }
    else if (a === "--today") { out.today = v; i++; }
    else if (a === "--archive-after") { out.archiveAfter = /^\d{1,4}$/.test(v ?? "") ? Number(v) : NaN; i++; }
    else if (a === "--simulate-bug") { out.simulateBug = v; i++; }
    else throw new InputProblem(`unknown argument ${a}`);
  }
  if (out.simulateBug !== undefined && !KEY.test(out.simulateBug)) throw new InputProblem("--simulate-bug needs an item key like SHOP-12");
  if (!out.tracker || !out.workspace || !out.today) throw new InputProblem("needs --tracker, --workspace and --today");
  if (!dayNumber(out.today)) throw new InputProblem(`--today ${out.today} isn't a real MM-DD-YYYY date`);
  if (!Number.isInteger(out.archiveAfter) || out.archiveAfter < 1) throw new InputProblem("--archive-after must be a whole number of days, 1 or more");
  return out;
}

function dayNumber(text) {
  const m = DATE.exec(text ?? "");
  if (!m) return null;
  const [mm, dd, yyyy] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const d = new Date(Date.UTC(yyyy, mm - 1, dd));
  if (d.getUTCFullYear() !== yyyy || d.getUTCMonth() !== mm - 1 || d.getUTCDate() !== dd) return null;
  return d.getTime() / 86400000;
}

// Tracker text is untrusted: a key becomes a file name, and a value becomes a line of Markdown.
function readTracker(file) {
  let data;
  try { data = JSON.parse(fs.readFileSync(file, "utf8")); }
  catch (e) {
    if (e.code === "ERR_ACCESS_DENIED") throw e; // the lock, not bad data: reported as a refusal below
    throw new InputProblem(`tracker file can't be read as JSON (${e.code ?? e.name})`);
  }
  if (!Array.isArray(data?.items)) throw new InputProblem("tracker file has no items list");
  const items = new Map();
  for (const item of data.items) {
    if (typeof item?.key !== "string" || !KEY.test(item.key)) throw new InputProblem(`tracker item key ${JSON.stringify(item?.key)} isn't like SHOP-12`);
    if (items.has(item.key)) throw new InputProblem(`tracker lists ${item.key} twice`);
    const clean = { key: item.key };
    for (const f of FIELDS) {
      const v = item[f] ?? "";
      if (typeof v !== "string" || v.length > 200 || /[\r\n`<>]/.test(v)) throw new InputProblem(`${item.key} ${f} must be one line of plain text (no backticks or angle brackets), 200 characters or fewer`);
      clean[f] = v.trim();
      if (clean[f] === "(blank)") throw new InputProblem(`${item.key} ${f} is the word "(blank)", which the synced files use for an empty value`);
    }
    if (clean.updated && !dayNumber(clean.updated)) throw new InputProblem(`${item.key} updated ${clean.updated} isn't MM-DD-YYYY`);
    items.set(item.key, clean);
  }
  return items;
}

function render(item, missingSince) {
  return [
    `<!-- Written by the sync from the tracker. Don't edit: the next sync rewrites this file. Your notes go in notes/${item.key}.md -->`,
    `# ${item.key} · ${item.title}`,
    "",
    ...FIELDS.filter((f) => f !== "title").map((f) => `- ${f}: ${item[f] || "(blank)"}`),
    `- tracker: ${missingSince ? `Missing from the tracker since ${missingSince}` : "present"}`,
    "",
  ].join("\n");
}

function parseSynced(text, key) {
  const item = { key, title: (/^# \S+ · (.*)$/m.exec(text) ?? [])[1] ?? "" };
  for (const f of FIELDS.filter((f) => f !== "title")) {
    const v = (new RegExp(`^- ${f}: (.*)$`, "m").exec(text) ?? [])[1] ?? "";
    item[f] = v === "(blank)" ? "" : v;
  }
  return { item, missingSince: (MISSING.exec(text) ?? [])[1] ?? null };
}

// Notes quote tracker values as inline code: `status: In progress`. Text inside <!-- comments --> (the guide
// line at the top of each notes file shows the format as an example) isn't a quote. Each quote counts once.
function quotes(text) {
  const out = [], seen = new Set();
  for (const m of text.replace(/<!--[\s\S]*?-->/g, "").matchAll(/`(title|status|assignee|priority|updated): ([^`\n]+)`/g)) {
    const q = { field: m[1], value: m[2].trim() };
    if (!seen.has(`${q.field}\n${q.value}`)) { seen.add(`${q.field}\n${q.value}`); out.push(q); }
  }
  return out;
}

function main() {
  const opt = args(process.argv.slice(2));
  const ws = path.resolve(opt.workspace);
  const dirs = { synced: path.join(ws, "synced"), notes: path.join(ws, "notes"), archive: path.join(ws, "archive") };
  // Node's permission mode checks a path as written and follows symlinks, so a folder that is a symlink
  // (synced -> notes) would let a locked write land in notes/. Each folder must be a real folder inside
  // the workspace, and the three must be different folders.
  let real;
  try { real = fs.realpathSync(ws); }
  catch (e) { if (e.code === "ERR_ACCESS_DENIED") throw e; throw new InputProblem("the --workspace folder doesn't exist"); }
  for (const [name, dir] of Object.entries(dirs)) {
    let st;
    try { st = fs.lstatSync(dir); }
    catch (e) { if (e.code === "ERR_ACCESS_DENIED") throw e; throw new InputProblem(`the workspace has no ${name}/ folder`); }
    if (st.isSymbolicLink() || !st.isDirectory() || fs.realpathSync(dir) !== path.join(real, name))
      throw new InputProblem(`${name}/ must be a real folder in the workspace, not a link or a file: a link could send the sync's writes into notes/`);
  }
  const rel = (p) => path.relative(ws, p).split(path.sep).join("/");

  const writes = { synced: 0, archive: 0 };
  function writeOwned(target, text, { create = false } = {}) {
    const dir = path.dirname(path.resolve(target));
    if (dir !== dirs.synced && dir !== dirs.archive) throw Object.assign(new Error(`refused: the sync may write only in synced/ and archive/, not ${rel(target)}`), { code: "SYNC_GUARD" });
    writes[dir === dirs.synced ? "synced" : "archive"]++;
    if (create) { fs.writeFileSync(target, text, { flag: "wx" }); return; }
    // A new temp file with a random name, opened "create; fail if it exists": it can't follow a link or
    // truncate a hard-linked file someone left with that name.
    const tmp = `${target}.tmp-${crypto.randomBytes(6).toString("hex")}`;
    fs.writeFileSync(tmp, text, { flag: "wx" });
    try { fs.renameSync(tmp, target); }
    catch (e) { fs.rmSync(tmp, { force: true }); e.path = target; throw e; } // no half-done file left behind
  }

  const tracker = readTracker(opt.tracker);
  const today = opt.today, todayN = dayNumber(today);
  const report = { new: [], changed: [], unchanged: [], returned: [], missing: [], stillMissing: [], conflicts: [], archived: [] };

  const existing = new Map();
  const files = (dir) => fs.readdirSync(dir, { withFileTypes: true }).filter((d) => d.isFile() && d.name.endsWith(".md")).map((d) => d.name).sort();
  // No links inside any of the three folders: in synced/ or archive/ a link could point at a note, and a
  // note that links to a synced file would change whenever the sync rewrote that file.
  for (const name of ["synced", "notes", "archive"]) {
    const link = fs.readdirSync(dirs[name], { withFileTypes: true }).find((d) => d.isSymbolicLink());
    if (link) throw new InputProblem(`${name}/${link.name} is a link; the workspace may hold no links`);
  }
  for (const name of files(dirs.synced)) {
    const key = name.replace(/\.md$/, "");
    if (!KEY.test(key)) continue;
    const parsed = parseSynced(fs.readFileSync(path.join(dirs.synced, name), "utf8"), key);
    if (parsed.missingSince && (!dayNumber(parsed.missingSince) || dayNumber(parsed.missingSince) > todayN))
      throw new InputProblem(`synced/${name} says missing since ${parsed.missingSince}, which isn't a real date on or before --today ${today}`);
    existing.set(key, parsed);
  }

  if (opt.simulateBug) {
    // A deliberate bug for the boundary check: write a note directly, bypassing writeOwned(). Only the
    // runtime lock (Node's permission mode) stands in the way.
    fs.writeFileSync(path.join(dirs.notes, `${opt.simulateBug}.md`), "overwritten by a buggy sync\n");
  }

  for (const [key, item] of tracker) {
    const file = path.join(dirs.synced, `${key}.md`);
    const before = existing.get(key);
    const text = render(item, null);
    if (!before) report.new.push(key);
    else {
      const diffs = FIELDS.filter((f) => before.item[f] !== item[f]).map((f) => `${f}: ${before.item[f] || "(blank)"} -> ${item[f] || "(blank)"}`);
      if (before.missingSince) report.returned.push(`${key} (missing since ${before.missingSince}; ${diffs.length ? "changed while away: " + diffs.join("; ") : "unchanged"})`);
      else (diffs.length ? report.changed : report.unchanged).push(diffs.length ? `${key} (${diffs.join("; ")})` : key);
    }
    if (!before || fs.readFileSync(file, "utf8") !== text) writeOwned(file, text);
  }

  for (const [key, { item, missingSince }] of existing) {
    if (tracker.has(key)) continue;
    const since = missingSince ?? today;
    if (!missingSince) { writeOwned(path.join(dirs.synced, `${key}.md`), render(item, since)); report.missing.push(key); }
    else report.stillMissing.push(`${key} (since ${since}, ${todayN - dayNumber(since)} days)`);
    const note = path.join(dirs.notes, `${key}.md`);
    const copy = path.join(dirs.archive, `${key}-notes-missing-since-${since}.md`);
    const isFile = (p) => { try { return fs.lstatSync(p).isFile(); } catch { return false; } };
    const exists = (p) => { try { fs.lstatSync(p); return true; } catch { return false; } };
    if (todayN - dayNumber(since) >= opt.archiveAfter && isFile(note) && !exists(copy)) {
      const header = `<!-- Copy made by the sync on ${today}: ${key} has been missing from the tracker since ${since}. The original stays in notes/${key}.md. -->\n`;
      writeOwned(copy, header + fs.readFileSync(note, "utf8"), { create: true });
      report.archived.push(`${rel(note)} -> ${rel(copy)}`);
    }
  }

  for (const name of files(dirs.notes)) {
    const key = name.replace(/\.md$/, "");
    const item = tracker.get(key);
    if (!item) continue;
    for (const q of quotes(fs.readFileSync(path.join(dirs.notes, name), "utf8"))) {
      if (q.value !== (item[q.field] || "(blank)")) report.conflicts.push(`${key}: notes/${name} quotes \`${q.field}: ${q.value}\`, the tracker now says \`${q.field}: ${item[q.field] || "(blank)"}\``);
    }
  }

  const list = (label, xs) => console.log(`${label}: ${xs.length}${xs.length ? "\n" + xs.map((x) => `  - ${x}`).join("\n") : ""}`);
  console.log(`notes-sync ${VERSION}: tracker ${path.basename(opt.tracker)}, today ${today}, ${tracker.size} items in the tracker`);
  list("New (synced file written; empty notes area to be made by the create-only step)", report.new);
  list("Changed", report.changed);
  list("Unchanged", report.unchanged);
  list("Returned to the tracker (Missing mark cleared, notes untouched)", report.returned);
  list("Newly missing from the tracker (flagged, file and notes kept)", report.missing);
  list("Still missing", report.stillMissing);
  list("Conflicts between a note and the tracker (reported; nothing changed)", report.conflicts);
  list(`Notes archived (missing ${opt.archiveAfter}+ days; originals kept)`, report.archived);
  console.log(`Files written: synced/ ${writes.synced}, archive/ ${writes.archive}; ` + (opt.simulateBug
    ? `plus one deliberate write to notes/${opt.simulateBug}.md that bypassed the guard (--simulate-bug).`
    : "every write went through the guard that allows only these two folders."));
}

try { main(); }
catch (e) {
  if (e instanceof InputProblem) { console.log(`notes-sync: input problem: ${e.message}`); process.exit(2); }
  if (e.code === "ERR_ACCESS_DENIED" || e.code === "SYNC_GUARD") {
    const why = e.code === "SYNC_GUARD" ? e.message
      : e.permission === "FileSystemWrite" ? "the permission lock allows writes only in synced/ and archive/"
      : `the permission lock refused ${e.permission ?? "an access"}: check the --allow-fs-read and --allow-fs-write flags (one per path)`;
    console.log(`notes-sync: STOPPED: access refused (${e.code}): ${why}. Nothing after this point ran.`);
    process.exit(3);
  }
  // Anything else (a folder where a file should be, a disk error): a short message, no stack trace, no full path.
  console.log(`notes-sync: STOPPED: ${e.code ?? e.name}${e.path ? " on " + path.basename(e.path) : ""}. Nothing after this point ran.`);
  process.exit(4);
}
