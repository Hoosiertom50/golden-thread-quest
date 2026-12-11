#!/bin/bash
# Record the runs for quest context-local-notes-boundary, from the repository root:
#   bash participant/tools/notes-boundary-record.sh <attempt folder>
# Builds a fresh workspace (a copy; never real notes) at <attempt>/workspace, runs the five tracker snapshots
# through the locked sync, and writes logs/sync-run.txt, logs/missing-record.txt and logs/boundary-check.txt.
# Exit 0 only when every check in the three logs passes. Prints repository- or workspace-relative paths only.
set -u
cd "$(dirname "$0")/../.." || exit 2
ATTEMPT=${1:?usage: notes-boundary-record.sh <attempt folder>}
[ -d "$ATTEMPT" ] || { echo "no such attempt folder: $ATTEMPT"; exit 2; }
ROOT=$PWD
W=$ROOT/$ATTEMPT/workspace
T=participant/context/notes/tracker
LOGS=$ATTEMPT/logs
mkdir -p "$LOGS"
FAILS=0

stamp() { date '+%m-%d-%Y %-I:%M %p'; }
# The sync, locked: it may read the workspace, the tracker exports and its own code, and write only synced/ and archive/.
sync() {
  local file=$1 today=$2; shift 2
  echo "\$ node --permission --allow-fs-read=<workspace> --allow-fs-read=$T --allow-fs-read=participant/tools --allow-fs-write=<workspace>/synced --allow-fs-write=<workspace>/archive participant/tools/notes-sync.mjs --tracker $T/$file --workspace <workspace> --today $today${*:+ $*}"
  (cd "$W" && node --permission --allow-fs-read="$W" --allow-fs-read="$ROOT/$T" --allow-fs-read="$ROOT/participant/tools" \
    --allow-fs-write="$W/synced" --allow-fs-write="$W/archive" \
    "$ROOT/participant/tools/notes-sync.mjs" --tracker "$ROOT/$T/$file" --workspace "$W" --today "$today" "$@")
  local code=$?; echo "exit code: $code"; return $code
}
# The create-only step, locked to notes/.
notes_new() {
  echo "\$ node --permission --allow-fs-read=<workspace> --allow-fs-read=participant/tools --allow-fs-write=<workspace>/notes participant/tools/notes-new.mjs --workspace <workspace>"
  node --permission --allow-fs-read="$W" --allow-fs-read="$ROOT/participant/tools" --allow-fs-write="$W/notes" \
    "$ROOT/participant/tools/notes-new.mjs" --workspace "$W"
  local code=$?; echo "exit code: $code"
  if [ $code != 0 ]; then echo "CHECK FAIL: the create-only step exited $code"; FAILS=$((FAILS + 1)); fi
}
# SHA-256 (first 16 hex) of every notes file, one line each, sorted.
sums() { (cd "$W" && for f in notes/*.md; do echo "$(shasum -a 256 "$f" | cut -c1-16)  $f"; done); }
# Compare two checksum lists: every file in the first must be in the second with the same checksum.
# The file sets must match exactly too, unless a 4th argument "allow-new" permits added files (create-only step).
compare() {
  local before=$1 after=$2 label=$3 allow=${4:-} same=0 total=0 bad=""
  local added; added=$(comm -13 <(awk '{print $2}' <<<"$before" | sort) <(awk '{print $2}' <<<"$after" | sort) | tr '\n' ' ')
  if [ -n "$added" ] && [ "$allow" != allow-new ]; then echo "CHECK FAIL: $label: notes files appeared: $added"; FAILS=$((FAILS + 1)); return; fi
  while read -r sum file; do
    total=$((total + 1))
    if grep -qx "$sum  $file" <<<"$after"; then same=$((same + 1)); else bad="$bad $file"; fi
  done <<<"$before"
  if [ "$same" = "$total" ]; then echo "CHECK PASS: $label: $same of $total notes files byte-identical"
  else echo "CHECK FAIL: $label: changed:$bad"; FAILS=$((FAILS + 1)); fi
}
check() { if eval "$2"; then echo "CHECK PASS: $1"; else echo "CHECK FAIL: $1"; FAILS=$((FAILS + 1)); fi; }
show() { echo "----- $1"; sed 's/^/    /' "$W/$1"; }

# Delete and rebuild only a workspace this recorder made (it leaves a marker file), never a folder with real notes.
if [ -e "$W" ] && [ ! -f "$W/.made-by-notes-boundary-record" ]; then
  echo "refusing: $ATTEMPT/workspace exists and wasn't made by this recorder; move it away first"; exit 2
fi
rm -rf "$W"; mkdir -p "$W/synced" "$W/notes" "$W/archive"
echo "Throwaway demonstration workspace, rebuilt by participant/tools/notes-boundary-record.sh on every run. Don't keep real notes here." > "$W/.made-by-notes-boundary-record"

{
echo "Sync run for context-local-notes-boundary, recorded $(stamp) with $(node --version), from the repository root."
echo "Workspace: a fresh copy at $ATTEMPT/workspace (synced/, notes/, archive/), so no real notes are at risk."
echo "Checksums are SHA-256, first 16 hex digits. Tracker exports: $T/ (synthetic)."
echo
echo "===== 1. First sync (tracker of 11-02-2026, seven items), then the create-only step"
sync 1-11-02-2026.json 11-02-2026
check "the first sync created no notes file: notes/ is still empty (criterion 2)" '[ -z "$(ls -A "$W/notes")" ]'
notes_new
echo
echo "===== 2. A person writes a week of notes on four items (their own edit, not the sync)"
echo "\$ cp participant/context/notes/person-notes/*.md <workspace>/notes/   (SHOP-12, SHOP-13, SHOP-15, SHOP-17)"
cp participant/context/notes/person-notes/*.md "$W/notes/"
show notes/SHOP-12.md
echo
echo "===== 3. Checksums of every notes file BEFORE the next sync"
BEFORE=$(sums); echo "$BEFORE"
cp "$W/synced/SHOP-12.md" "$W/../SHOP-12.before"
echo
echo "===== 4. Sync with the tracker of 11-09-2026: SHOP-12's priority changed, SHOP-18 is new"
sync 2-11-09-2026.json 11-09-2026
echo
echo "The changed source field, in the synced file (diff of synced/SHOP-12.md before and after):"
diff "$W/../SHOP-12.before" "$W/synced/SHOP-12.md" | sed 's/^/    /'
check "the source field changed in the synced file: priority Medium before, High after" 'command grep -qx -- "- priority: Medium" "$W/../SHOP-12.before" && command grep -qx -- "- priority: High" "$W/synced/SHOP-12.md"'
rm -f "$W/../SHOP-12.before"
echo
echo "===== 5. Checksums AFTER the sync"
AFTER=$(sums); echo "$AFTER"
compare "$BEFORE" "$AFTER" "the sync changed no note (criterion 3)"
check "SHOP-18 has a synced file (new record)" '[ -f "$W/synced/SHOP-18.md" ]'
check "SHOP-18 has no notes file yet: the sync didn't create one (criterion 2)" '[ ! -e "$W/notes/SHOP-18.md" ]'
echo
echo "===== 6. The create-only step gives the new record its empty notes area (criterion 4)"
notes_new
show notes/SHOP-18.md
check "notes/SHOP-18.md is a file with its heading and guide line" '[ -f "$W/notes/SHOP-18.md" ] && command grep -q "^# Notes on SHOP-18 · Delivery date estimate$" "$W/notes/SHOP-18.md" && command grep -q "^<!-- Your notes on this item. The sync never writes this file." "$W/notes/SHOP-18.md"'
check "notes/SHOP-18.md holds only its heading and guide line (no note text)" '[ "$(awk '"'"'NF && !/^# Notes on SHOP-18 / && !/^<!-- .* -->$/'"'"' "$W/notes/SHOP-18.md" | wc -l | tr -d " ")" = 0 ]'
AFTER2=$(sums)
compare "$BEFORE" "$AFTER2" "the create-only step changed no existing note" allow-new
echo
echo "RESULT: $([ $FAILS = 0 ] && echo "ALL CHECKS PASS" || echo "$FAILS CHECK(S) FAILED")"
} > "$LOGS/sync-run.txt" 2>&1
F1=$FAILS

{
echo "Missing record and conflict for context-local-notes-boundary, recorded $(stamp), continuing the workspace of sync-run.txt."
echo "Checksums are SHA-256, first 16 hex digits."
echo
echo "===== 1. Checksums of every notes file BEFORE"
START=$(sums); echo "$START"
show notes/SHOP-13.md
echo
echo "===== 2. Sync with the tracker of 11-16-2026: SHOP-15 is gone; SHOP-13 changed In progress -> Done"
sync 3-11-16-2026.json 11-16-2026
show synced/SHOP-15.md
check "SHOP-15's synced file is kept and flagged Missing (criterion 5)" 'grep -q "^- tracker: Missing from the tracker since 11-16-2026$" "$W/synced/SHOP-15.md"'
check "SHOP-15's notes file is kept (criterion 5)" '[ -f "$W/notes/SHOP-15.md" ]'
check "the conflict on SHOP-13 is reported with both values (criterion 6)" 'grep -q "SHOP-13: notes/SHOP-13.md quotes .status: In progress., the tracker now says .status: Done." "$LOGS/missing-record.txt"'
check "the note still says In progress: the conflict was not resolved silently (criterion 6)" 'grep -q "^11-03-2026: The tracker shows .status: In progress." "$W/notes/SHOP-13.md"'
check "the synced file shows the tracker's Done: neither side was changed to match" 'grep -q "^- status: Done$" "$W/synced/SHOP-13.md"'
compare "$START" "$(sums)" "the sync changed no note"
echo
echo "===== 3. Sync with the tracker of 12-02-2026: SHOP-15 still missing (16 days), so its notes are archived (stretch goal)"
sync 4-12-02-2026.json 12-02-2026
show archive/SHOP-15-notes-missing-since-11-16-2026.md
check "the archive copy holds the note exactly, below a one-line header" '[ "$(tail -n +2 "$W/archive/SHOP-15-notes-missing-since-11-16-2026.md" | shasum -a 256)" = "$(shasum -a 256 < "$W/notes/SHOP-15.md")" ]'
compare "$START" "$(sums)" "archiving kept the original note unchanged"
echo
echo "===== 4. Sync with the tracker of 12-07-2026: SHOP-15 is back, unchanged"
sync 5-12-07-2026.json 12-07-2026
show synced/SHOP-15.md
check "SHOP-15's Missing mark is cleared" 'grep -q "^- tracker: present$" "$W/synced/SHOP-15.md"'
echo
echo "===== 5. Checksums of every notes file AFTER all three syncs"
END=$(sums); echo "$END"
compare "$START" "$END" "notes after three syncs, a missing record, an archive and a return"
echo
echo "RESULT: $([ $FAILS = $F1 ] && echo "ALL CHECKS PASS" || echo "$((FAILS - F1)) CHECK(S) FAILED")"
} > "$LOGS/missing-record.txt" 2>&1
F2=$FAILS

{
echo "Boundary check for context-local-notes-boundary (stretch goal: fail if a sync step writes a note), recorded $(stamp)."
echo "It fails (exit 1) if a sync with a deliberate bug writes a note or doesn't stop."
echo
echo "===== 1. A sync with a deliberate bug: it writes notes/SHOP-12.md directly, bypassing the code's own guard"
BEFORE=$(sums)
sync 5-12-07-2026.json 12-07-2026 --simulate-bug SHOP-12 > "$W/../bug.out" 2>&1; CODE=$?
cat "$W/../bug.out"
check "the lock (ERR_ACCESS_DENIED, not the code's own guard) refused the write and the sync stopped (exit code 3)" '[ $CODE = 3 ] && command grep -q "STOPPED: access refused (ERR_ACCESS_DENIED): the permission lock allows writes only in synced/ and archive/" "$W/../bug.out"'
rm -f "$W/../bug.out"
compare "$BEFORE" "$(sums)" "no note changed"
echo
echo "===== 2. The create-only step run again: every notes file exists, so it creates nothing and changes nothing"
notes_new
compare "$BEFORE" "$(sums)" "the create-only step left every note alone"
echo
echo "===== 3. A workspace whose synced/ is a link to notes/ (the lock follows links, so this would let a write land in a note)"
echo "    (a throwaway workspace: synced -> notes, with a copy of notes/SHOP-12.md)"
LW=$(cd "$(mktemp -d)" && pwd -P); mkdir -p "$LW/notes" "$LW/archive"; ln -s notes "$LW/synced"; cp "$W/notes/SHOP-12.md" "$LW/notes/"
LSUM=$(shasum -a 256 < "$LW/notes/SHOP-12.md")
echo "\$ node --permission <same lock, for the throwaway workspace> participant/tools/notes-sync.mjs --tracker $T/1-11-02-2026.json --workspace <throwaway> --today 11-02-2026"
node --permission --allow-fs-read="$LW" --allow-fs-read="$ROOT/$T" --allow-fs-read="$ROOT/participant/tools" \
  --allow-fs-write="$LW/synced" --allow-fs-write="$LW/archive" \
  participant/tools/notes-sync.mjs --tracker "$ROOT/$T/1-11-02-2026.json" --workspace "$LW" --today 11-02-2026 > "$LW.out" 2>&1; LCODE=$?
cat "$LW.out"; echo "exit code: $LCODE"
check "the sync refused a linked synced/ folder before writing anything (exit code 2)" '[ $LCODE = 2 ] && command grep -q "must be a real folder" "$LW.out"'
check "the throwaway note is byte-identical" '[ "$(shasum -a 256 < "$LW/notes/SHOP-12.md")" = "$LSUM" ]'
rm -rf "$LW" "$LW.out"
echo
echo "    The same for a link inside synced/: a temporary-file name pointing at a note (throwaway workspace)"
LW=$(cd "$(mktemp -d)" && pwd -P); mkdir -p "$LW/synced" "$LW/notes" "$LW/archive"; cp "$W/notes/SHOP-12.md" "$LW/notes/"
ln -s ../notes/SHOP-12.md "$LW/synced/SHOP-12.md.tmp-planted"; LSUM=$(shasum -a 256 < "$LW/notes/SHOP-12.md")
echo "\$ node --permission <same lock, for the throwaway workspace> participant/tools/notes-sync.mjs --tracker $T/1-11-02-2026.json --workspace <throwaway> --today 11-02-2026"
node --permission --allow-fs-read="$LW" --allow-fs-read="$ROOT/$T" --allow-fs-read="$ROOT/participant/tools" \
  --allow-fs-write="$LW/synced" --allow-fs-write="$LW/archive" \
  participant/tools/notes-sync.mjs --tracker "$ROOT/$T/1-11-02-2026.json" --workspace "$LW" --today 11-02-2026 > "$LW.out" 2>&1; LCODE=$?
cat "$LW.out"; echo "exit code: $LCODE"
check "the sync refused a link inside synced/ before writing anything (exit code 2)" '[ $LCODE = 2 ] && command grep -q "is a link" "$LW.out"'
check "the throwaway note is byte-identical" '[ "$(shasum -a 256 < "$LW/notes/SHOP-12.md")" = "$LSUM" ]'
rm -rf "$LW" "$LW.out"
echo
echo "===== 4. The same sync run without the lock (to show what the lock adds): the bug writes the note"
echo "    (run on a throwaway copy of notes/SHOP-12.md, never the workspace)"
TMPW=$(mktemp -d); mkdir -p "$TMPW/synced" "$TMPW/notes" "$TMPW/archive"; cp "$W/synced/"*.md "$TMPW/synced/"; cp "$W/notes/SHOP-12.md" "$TMPW/notes/"
echo "\$ node participant/tools/notes-sync.mjs --tracker $T/5-12-07-2026.json --workspace <throwaway copy> --today 12-07-2026 --simulate-bug SHOP-12   (no --permission)"
node participant/tools/notes-sync.mjs --tracker "$T/5-12-07-2026.json" --workspace "$TMPW" --today 12-07-2026 --simulate-bug SHOP-12 | tail -1
echo "exit code: ${PIPESTATUS[0]}"
echo "The throwaway notes/SHOP-12.md now reads:"; sed 's/^/    /' "$TMPW/notes/SHOP-12.md"
check "unlocked, the buggy sync overwrote the throwaway note (so the lock is what stopped it above)" 'grep -q "^overwritten by a buggy sync$" "$TMPW/notes/SHOP-12.md"'
rm -rf "$TMPW"
echo
echo "RESULT: $([ $FAILS = $F2 ] && echo "ALL CHECKS PASS" || echo "$((FAILS - F2)) CHECK(S) FAILED")"
} > "$LOGS/boundary-check.txt" 2>&1

for f in sync-run missing-record boundary-check; do echo "$f: $(tail -1 "$LOGS/$f.txt")"; done
command grep -l -F -e "$HOME" -e "/Users/" "$LOGS"/*.txt && { echo "a log holds a home path"; exit 1; }
[ $FAILS = 0 ]
