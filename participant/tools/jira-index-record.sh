#!/bin/bash
# The jira-build-index quest: records the run the quest asks for into
#   participant/evidence/jira-build-index/jira-attempt-005/logs/index-run.txt
# in two parts, with one step by hand in between. Run from the repository root.
#
#   bash participant/tools/jira-index-record.sh part1
#       0. (only if the three Jira variables are loaded) KAN-8 and KAN-9 saved again from Jira with
#          save-jira-story.py, so the log shows where those records came from;
#       1. the catalog built from nothing, then built again: the same bytes (UNCHANGED, same SHA-256);
#       2. check: the catalog matches the records, and every file in the records folder is counted;
#       3. the catalog's header (generated; the records, not the catalog, are the source of truth);
#       4. gaps: KAN-7's empty assignee; then a temporary test copy of KAN-9 with its "updated" line
#          removed (a field genuinely missing) and a file that isn't a record, both listed by the
#          catalog; then both removed and the catalog rebuilt;
#       5. lookups by key, by status and by assignee (and "no assignee");
#       6. a hand edit to the catalog is caught by check, and the next build restores it.
#   (by hand) create KAN-10 in Jira, then save it with
#       .venv/bin/python participant/tools/save-jira-story.py KAN-10 --log <the same log> --append
#   bash participant/tools/jira-index-record.sh part2
#       7. before rebuilding: check says DOES NOT MATCH, and a lookup for KAN-10 warns and finds nothing;
#       8. build: KAN-10's row appears with no hand edit; check matches again; the lookup finds it.
#
# Files this script changes itself: catalog.md (removed in step 1, a line appended in step 6, rebuilt
# each time), and the two temporary files of step 4 in the records folder (removed in the same step).
set -u
LOG=participant/evidence/jira-build-index/jira-attempt-005/logs/index-run.txt
T=participant/tools/build-jira-catalog.py
SAVE=participant/tools/save-jira-story.py
PY=.venv/bin/python
CAT=participant/context/jira/catalog.md
STORIES=participant/context/jira/stories
[ -f "$T" ] && [ -d "$(dirname "$LOG")" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
# This script writes the log, removes and edits catalog.md and adds two test files to the records folder,
# so first: none of those folders may be reached through a link (anywhere on the way from the repository),
# and the log must be an ordinary file with one name (or not exist yet).
here=$(pwd -P)
for d in "$(dirname "$LOG")" participant/context/jira "$STORIES"; do
  [ "$(cd "$d" 2>/dev/null && pwd -P)" = "$here/$d" ] || { echo "$d is missing or reached through a link; refusing to write there."; exit 2; }
done
if [ -e "$LOG" ] || [ -L "$LOG" ]; then
  "$PY" -c 'import os, stat, sys
i = os.lstat(sys.argv[1]); sys.exit(0 if stat.S_ISREG(i.st_mode) and i.st_nlink == 1 else 1)' "$LOG" \
    || { echo "The log isn't an ordinary file with one name; refusing to write through it."; exit 2; }
fi
if [ -e "$CAT" ] || [ -L "$CAT" ]; then
  "$PY" -c 'import os, stat, sys
i = os.lstat(sys.argv[1]); sys.exit(0 if stat.S_ISREG(i.st_mode) and i.st_nlink == 1 else 1)' "$CAT" \
    || { echo "catalog.md isn't an ordinary file with one name; refusing to touch it."; exit 2; }
fi
note() { printf '\n==== %s\n' "$1" >> "$LOG"; printf '\n==== %s\n' "$1"; }
run() { "$PY" "$T" "$@" --log "$LOG" --append; }
sha() { [ -f "$CAT" ] && shasum -a 256 "$CAT" | cut -c1-64; }
stop() { echo "STOPPED: $1" | tee -a "$LOG"; exit 1; }
# expect CODE ARGS...: run the generator, and stop unless it exits with CODE (so the log never claims a
# result the run didn't show).
expect() { want=$1; shift; run "$@"; got=$?; [ "$got" = "$want" ] || stop "'$*' exited $got, expected $want"; }
TEST1="$STORIES/test-missing-field.md"; TEST2="$STORIES/test-not-a-record.txt"
cleanup() { rm -f "$TEST1" "$TEST2"; }

case "${1:-}" in
part1)
  [ -e "$STORIES/KAN-10.md" ] && { echo "stories/KAN-10.md already exists: part1 must run before KAN-10 is saved (move it aside first)."; exit 2; }
  { [ -e "$TEST1" ] || [ -L "$TEST1" ] || [ -e "$TEST2" ] || [ -L "$TEST2" ]; } && { echo "A test file from step 4b is already in the records folder; remove it first."; exit 2; }
  : > "$LOG"
  {
    echo "jira-build-index: the run the quest asks for, recorded by participant/tools/jira-index-record.sh"
    echo "Redaction: the records (saved by quest 32's tool) withhold people's display names, e-mail addresses,"
    echo "avatar links and time zones, and show the Jira site and cloud ID only as <site> and <cloud id>; the"
    echo "catalog and this log therefore show assignees as Jira account IDs (opaque identifiers, kept on purpose)"
    echo "and no names. No token or password appears here: the build, check and lookups read only local files."
  } >> "$LOG"
  if [ -n "${GTQ_JIRA_TOKEN:-}" ] && [ -n "${GTQ_JIRA_SITE:-}" ] && [ -n "${GTQ_JIRA_EMAIL:-}" ]; then
    note "0. Where KAN-8's and KAN-9's records come from: saved again from Jira, read-only"
    for k in KAN-8 KAN-9; do "$PY" "$SAVE" "$k" --log "$LOG" --append || stop "saving $k failed"; done
  else
    note "0. (The Jira variables aren't loaded, so KAN-8 and KAN-9 weren't saved again in this run)"
  fi
  note "1. Build from nothing, then build again with nothing changed"
  rm -f "$CAT"
  echo "(catalog.md removed, so this build starts from nothing)" >> "$LOG"
  expect 0 build; first=$(sha)
  expect 0 build; second=$(sha)
  [ ${#first} -eq 64 ] && [ ${#second} -eq 64 ] || stop "a build left no catalog.md behind"
  { echo "SHA-256 after the first build:  $first"; echo "SHA-256 after the second build: $second"
    [ "$first" = "$second" ] && echo "identical: yes" || echo "identical: NO"; } | tee -a "$LOG"
  [ "$first" = "$second" ] || stop "the two builds differ"
  note "2. Check: is catalog.md exactly what the records give, with every file counted?"
  expect 0 check
  note "3. The catalog's header (generated; the records are the source of truth), as saved in catalog.md"
  sed -n '1,/^## All stories/p' "$CAT" | sed '$d' | tee -a "$LOG"
  note "4a. A record with an empty field: KAN-7 has no assignee (Jira sends the field, empty); from catalog.md"
  grep -n 'gap' "$CAT" | tee -a "$LOG"
  note "4b. A record with a field genuinely missing, and a file that isn't a record (temporary test files)"
  trap cleanup EXIT INT TERM
  ( set -o noclobber; grep -v '^updated: ' "$STORIES/KAN-9.md" > "$TEST1" ) || stop "couldn't make the test copy"
  ( set -o noclobber; echo "a note that isn't a Jira record" > "$TEST2" ) || stop "couldn't make the test file"
  {
    echo "Added for this step only: stories/test-missing-field.md (a copy of KAN-9.md with its 'updated' line"
    echo "removed, so the field is missing, not empty) and stories/test-not-a-record.txt. The copy keeps KAN-9's"
    echo "key and Jira ID, so for this one build KAN-9 appears twice, and the catalog says so under 'The same"
    echo "story in more than one file'; both files are removed right after."
  } | tee -a "$LOG"
  expect 0 build
  { echo "From catalog.md:"; grep -n 'test-\|Files in the records folder\|Jira ID 10018 in' "$CAT"; } | tee -a "$LOG"
  cleanup; trap - EXIT INT TERM
  echo "(both test files removed; the catalog is rebuilt from the real records)" | tee -a "$LOG"
  expect 0 build
  note "5. Lookups from the catalog"
  expect 0 lookup --key KAN-8
  expect 0 lookup --status "In Progress"
  who=$(sed -n '/^## By assignee$/,/^## /p' "$CAT" | sed -n 's/^- \*\*\([0-9A-Za-z][0-9A-Za-z:-]*\)\*\* ([0-9]*):.*/\1/p' | sed -n '/^.\{10,\}$/{p;q;}')
  [ -n "$who" ] || stop "no assignee account ID found in the catalog's By assignee section"
  expect 0 lookup --assignee "$who"
  expect 0 lookup --assignee none
  note "6. A hand edit to the catalog is caught, and the next build restores it"
  echo "| KAN-99 | added by hand | Done | | | | |" >> "$CAT"
  echo "(one line appended to catalog.md by hand: '| KAN-99 | added by hand | Done | | | | |')" | tee -a "$LOG"
  expect 1 check
  expect 0 build
  expect 0 check
  echo "PART 1 COMPLETE" >> "$LOG"
  echo; echo "Part 1 recorded. Now create KAN-10 in Jira and save it with:"
  echo "  .venv/bin/python participant/tools/save-jira-story.py KAN-10 --log $LOG --append"
  echo "then run: bash participant/tools/jira-index-record.sh part2"
  ;;
part2)
  grep -q "^PART 1 COMPLETE$" "$LOG" 2>/dev/null || { echo "Run part1 first (it must finish)."; exit 2; }
  grep -q "^==== 7\." "$LOG" && { echo "Part 2 is already in the log: run part1 again (with KAN-10.md moved aside) to record afresh."; exit 2; }
  [ -f "$STORIES/KAN-10.md" ] && grep -q "stories/KAN-10.md: WRITTEN" "$LOG" \
    || { echo "KAN-10 hasn't been saved into the log yet: save it with save-jira-story.py --log ... --append first."; exit 2; }
  note "7. KAN-10 was saved as a record (above); the catalog hasn't been rebuilt yet"
  expect 1 check
  out=$(run lookup --key KAN-10); echo "$out"
  case "$out" in *"WARNING: catalog.md no longer matches"*"0 found"*) ;; *) stop "the lookup before the build didn't warn and find nothing";; esac
  note "8. Build: KAN-10 appears with no hand edit"
  out=$(run build); echo "$out"; case "$out" in *REWRITTEN*) ;; *) stop "the build didn't rewrite the catalog";; esac
  expect 0 check
  expect 0 lookup --key KAN-10
  { echo "KAN-10's row in catalog.md:"; grep -n '^| KAN-10 ' "$CAT"; } | tee -a "$LOG"
  echo; echo "Part 2 recorded in $LOG"
  ;;
*) echo "usage: bash participant/tools/jira-index-record.sh part1 | part2"; exit 2 ;;
esac
