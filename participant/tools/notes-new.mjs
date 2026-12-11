#!/usr/bin/env node
// Give every synced item an empty notes file, creating only (quest context-local-notes-boundary).
//
//   node --permission --allow-fs-read=<workspace> --allow-fs-read=<this tools folder> --allow-fs-write=<workspace>/notes \
//        participant/tools/notes-new.mjs --workspace <dir>
//
// For each synced/<KEY>.md with no notes/<KEY>.md, it creates notes/<KEY>.md holding only a heading and a
// one-line guide. It opens each file with the "wx" flag (create; fail if the file exists), so it can never
// change, empty or overwrite a note, even one written a moment after it looked. It never reads a note's
// contents. Prints only workspace-relative paths. Exit 0 when done, 2 for bad input (including a missing or
// symlinked synced/ or notes/ folder), 4 for anything else (for example no permission). Node 22, no packages.
import fs from "node:fs";
import path from "node:path";

const VERSION = "1.4.0";
const KEY = /^[A-Z][A-Z0-9]{1,9}-\d{1,6}$/;

const i = process.argv.indexOf("--workspace");
if (i < 0 || !process.argv[i + 1] || process.argv.length !== 4) {
  console.log("notes-new: input problem: usage: notes-new.mjs --workspace <dir>");
  process.exit(2);
}
const ws = path.resolve(process.argv[i + 1]);
const synced = path.join(ws, "synced"), notes = path.join(ws, "notes");
// Both folders must be real folders in the workspace (a symlinked notes/ would put new files elsewhere).
for (const [name, dir] of [["synced", synced], ["notes", notes]]) {
  let st;
  try { st = fs.lstatSync(dir); }
  catch (e) {
    console.log(e.code === "ERR_ACCESS_DENIED" ? `notes-new: STOPPED: the permission lock refused reading ${name}/: check the --allow-fs-read flag` : `notes-new: input problem: the workspace has no ${name}/ folder`);
    process.exit(e.code === "ERR_ACCESS_DENIED" ? 4 : 2);
  }
  if (st.isSymbolicLink() || !st.isDirectory() || fs.realpathSync(dir) !== path.join(fs.realpathSync(ws), name)) {
    console.log(`notes-new: input problem: ${name}/ must be a real folder in the workspace, not a link or a file`);
    process.exit(2);
  }
}

process.on("uncaughtException", (e) => {
  // Anything unexpected (no permission, a disk error): a short message, no stack trace, no full path.
  console.log(`notes-new: STOPPED: ${e.code ?? e.name}${e.path ? " on " + path.basename(e.path) : ""}. Files created before this point stay; nothing was changed.`);
  process.exit(4);
});
const created = [], kept = [], blocked = [];
const names = fs.readdirSync(synced, { withFileTypes: true }).filter((d) => d.isFile() && d.name.endsWith(".md")).map((d) => d.name).sort();
for (const name of names) {
  const key = name.replace(/\.md$/, "");
  if (!KEY.test(key)) continue;
  const title = (/^# \S+ · (.*)$/m.exec(fs.readFileSync(path.join(synced, name), "utf8")) ?? [])[1] ?? "";
  const text = `# Notes on ${key} · ${title}\n\n` +
    "<!-- Your notes on this item. The sync never writes this file. To quote a tracker value so the sync warns you when it changes, write it as `status: In progress`. -->\n";
  try {
    fs.writeFileSync(path.join(notes, `${key}.md`), text, { flag: "wx" });
    created.push(`notes/${key}.md`);
  } catch (e) {
    if (e.code !== "EEXIST") throw e;
    // Something is already there. Leave it untouched either way; only a regular file is a usable notes area.
    if (fs.lstatSync(path.join(notes, `${key}.md`)).isFile()) kept.push(`notes/${key}.md`);
    else blocked.push(`notes/${key}.md`);
  }
}
console.log(`notes-new ${VERSION}: created ${created.length} empty notes file(s), left ${kept.length} existing file(s) alone`);
for (const c of created) console.log(`  created: ${c}`);
if (blocked.length) {
  console.log(`notes-new: input problem: not a regular file, so no usable notes area (left untouched): ${blocked.join(", ")}`);
  process.exit(2);
}
