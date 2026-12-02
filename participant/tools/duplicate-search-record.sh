#!/bin/bash
# The jira-duplicate-search quest: records the run the quest asks for into
#   participant/evidence/jira-duplicate-search/jira-attempt-006/logs/duplicate-run.txt
# Run from the repository root. Needs no token: it reads only local files.
#
#   1. builds the catalog the search reads (participant/context/jira/duplicates/fixture.md) from the records;
#   2. searches for a proposed duplicate (duplicates/proposals/quick-reorder.md), writing the report
#      duplicates/report.md: the true duplicate (KAN-12, a different title) and the near duplicate (KAN-13);
#   3. searches for a proposal that shares its title with an unrelated story (favourites-list.md, KAN-14):
#      not reported as a duplicate;
#   4. searches for a new item with no match (allergen-labels.md): reports none;
#   5. shows the catalog unchanged: its SHA-256 before the searches and after, and check that it still
#      matches the records.
# Every step stops the run unless it gives the expected result, so the log can't claim one it didn't show.
set -u
LOG=participant/evidence/jira-duplicate-search/jira-attempt-006/logs/duplicate-run.txt
T=participant/tools/find-jira-duplicates.py
PY=.venv/bin/python
D=participant/context/jira/duplicates
[ -f "$T" ] && [ -d "$(dirname "$LOG")" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
here=$(pwd -P)
for d in "$(dirname "$LOG")" "$D" "$D/proposals" participant/context/jira/stories; do
  [ "$(cd "$d" 2>/dev/null && pwd -P)" = "$here/$d" ] || { echo "$d is missing or reached through a link; refusing."; exit 2; }
done
for f in "$LOG" "$D/fixture.md" "$D/report.md"; do
  if [ -e "$f" ] || [ -L "$f" ]; then
    "$PY" -c 'import os, stat, sys
i = os.lstat(sys.argv[1]); sys.exit(0 if stat.S_ISREG(i.st_mode) and i.st_nlink == 1 else 1)' "$f" \
      || { echo "$f isn't an ordinary file with one name; refusing."; exit 2; }
  fi
done
stop() { echo "STOPPED: $1"; echo "STOPPED: $1" >> "$LOG"; exit 1; }
note() { printf '\n==== %s\n' "$1" >> "$LOG"; printf '\n==== %s\n' "$1"; }
sha() { shasum -a 256 "$D/fixture.md" | cut -c1-64; }
# run ARGS...: run the search tool with the log, keep its output for the checks below
run() { out=$("$PY" "$T" "$@" --log "$LOG" --append); code=$?; echo "$out"; }
# has LINE: the output holds exactly this whole line (a story title can't fake a whole line: titles are
# only ever shown inside quotes, after the key, on a line that starts differently)
has() { printf '%s\n' "$out" | grep -qxF -- "$1"; }

: > "$LOG"
{
  echo "jira-duplicate-search: the run the quest asks for, recorded by participant/tools/duplicate-search-record.sh"
  echo "Redaction: the records (saved by quest 32's tool) withhold people's names, e-mail addresses, avatars and"
  echo "time zones, and show the Jira site only as <site>; this search reads only local files (the catalog,"
  echo "and the records to check the catalog still matches them), so this log holds story keys, titles, labels"
  echo "and description key words, and no names or credentials."
} >> "$LOG"

note "1. Build the catalog the search reads, from the records"
run catalog; [ "$code" = 0 ] || stop "the catalog build failed"
before=$(sha); [ ${#before} -eq 64 ] || stop "no catalog"
echo "Catalog SHA-256 before the searches: $before" | tee -a "$LOG"

note "2. A proposed duplicate (its title differs from the story it duplicates); the report is written to duplicates/report.md"
run search "$D/proposals/quick-reorder.md" --report "$D/report.md"
[ "$code" = 0 ] || stop "the search failed or the catalog is out of date"
has "RESULT: 2 likely duplicate(s) KAN-12=High KAN-13=Medium" && has "Likely duplicates: 2." \
  || stop "the true and near duplicates weren't reported as expected"

note "3. A proposal sharing its title with an unrelated story (KAN-14, \"Favourites list\")"
run search "$D/proposals/favourites-list.md"
[ "$code" = 0 ] || stop "the search failed"
has "RESULT: 0 likely duplicate(s)" && has '  KAN-14 "Favourites list": 2 signal(s): description, open; title: same title' \
  || stop "the same-title story wasn't handled as expected"

note "4. A new item with no match"
run search "$D/proposals/allergen-labels.md"
[ "$code" = 0 ] || stop "the search failed"
has "RESULT: 0 likely duplicate(s)" && has "Likely duplicates: none. Recommendation: proceed (create the new item; a person decides)." \
  || stop "the search didn't report none"

note "5. The catalog is unchanged by the searches"
after=$(sha)
{ echo "Catalog SHA-256 before the searches: $before"; echo "Catalog SHA-256 after the searches:  $after"
  [ "$before" = "$after" ] && echo "unchanged: yes" || echo "unchanged: NO"; } | tee -a "$LOG"
[ "$before" = "$after" ] || stop "the catalog changed"
run catalog; [ "$code" = 0 ] || stop "the check build failed"
printf '%s\n' "$out" | grep -qx 'participant/context/jira/duplicates/fixture.md: UNCHANGED (SHA-256 [0-9a-f]\{64\}).' \
  || stop "the catalog no longer matches what the records give"
echo "RUN COMPLETE" >> "$LOG"
echo; echo "Recorded in $LOG"
