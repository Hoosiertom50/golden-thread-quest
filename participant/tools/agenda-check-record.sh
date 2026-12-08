#!/bin/bash
# Record the scrum-review-agenda check: build the agenda, check it, then prove the check
# catches planted faults (each on a throwaway copy; the real folder is never changed).
# Usage: participant/tools/agenda-check-record.sh <attempt-id>
set -u
cd "$(dirname "$0")/../.." || exit 2
ATTEMPT="${1:?usage: agenda-check-record.sh <attempt-id>}"
case "$ATTEMPT" in *[!A-Za-z0-9-]*|"") echo "bad attempt id"; exit 2;; esac
REVIEW=participant/context/scrum/review
LOGDIR="participant/evidence/scrum-review-agenda/$ATTEMPT/logs"
[ -d "participant/evidence/scrum-review-agenda/$ATTEMPT" ] || { echo "no such attempt folder"; exit 2; }
mkdir -p "$LOGDIR"
LOG="$LOGDIR/agenda-check.txt"
WORK=$(mktemp -d) || exit 2
trap 'rm -rf "$WORK"' EXIT
PY=${PYTHON:-python3}
OUT="$WORK/log.txt"

say() { printf '%s\n' "$*" >> "$OUT"; }
snap() { (cd "$REVIEW" && find . -type f | LC_ALL=C sort | while read -r f; do shasum -a 256 "$f"; done) | shasum -a 256; }
copy() { rm -rf "$WORK/copy"; cp -R "$REVIEW" "$WORK/copy"; }
expect_fail() {  # $1 = label; check must exit 1 on the copy
  say ""
  say "--- planted fault: $1 (the check must FAIL)"
  "$PY" participant/tools/agenda-check.py --review-dir "$WORK/copy" --label "copy with planted fault" ${2:-} >> "$OUT" 2>&1
  rc=$?
  if [ $rc -eq 1 ]; then say "OK: the check failed as it should (exit 1)"; else say "PROBLEM: the check exited $rc, expected 1"; BAD=1; fi
}
BAD=0
: > "$OUT"
say "scrum-review-agenda check record"
say "recorded: $(date '+%m-%d-%Y %I:%M:%S %p %Z')"
say "commit: $(git rev-parse --short HEAD 2>/dev/null). The quest files are not committed yet, so these hashes (first 16 hex of sha256) identify them:"
for f in participant/tools/review-agenda.py participant/tools/agenda-check.py participant/tools/agenda-check-record.sh; do
  say "  $f $(shasum -a 256 "$f" | cut -c1-16)"
done
say "  evidence folder listing $(ls "$REVIEW/evidence" | shasum -a 256 | cut -c1-16)"
say "inputs: $REVIEW/completed.md sha256 $(shasum -a 256 "$REVIEW/completed.md" | cut -c1-16); evidence files: $(ls "$REVIEW/evidence" | wc -l | tr -d ' ')"
say ""
say "--- 1. build the agenda"
"$PY" participant/tools/review-agenda.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
say ""
say "--- 2. check the real agenda (must PASS)"
"$PY" participant/tools/agenda-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real agenda failed its check"; BAD=1; }

BEFORE=$(snap)
say ""
say "--- 3. planted faults, each on a throwaway copy"
copy; rm "$WORK/copy/evidence/kb-201-save-recipe.md"
expect_fail "evidence file for agenda item KB-201 deleted" --no-regen
copy; "$PY" - "$WORK/copy/agenda.md" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
row="| 5 | 3 | KB-205 |"; i=s.index(row)
s=s[:i]+"| 5 | 6 | KB-208 | Weekly meal plan calendar | yes | [KB-208 draft](evidence/kb-208-meal-plan-draft.md) | Drag a recipe onto Tuesday. |\n"+s[i:]
open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "unfinished item KB-208 added to the agenda table" --no-regen
copy; "$PY" - "$WORK/copy/agenda.md" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s="\n".join(l for l in s.split("\n") if not l.startswith("- KB-203 ")); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "done-without-evidence item KB-203 removed from the gap section" --no-regen
copy; "$PY" - "$WORK/copy/agenda.md" <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
a=[i for i,l in enumerate(L) if l.startswith("| 1 |")][0]; b=[i for i,l in enumerate(L) if l.startswith("| 4 |")][0]
L[a],L[b]=L[b],L[a]; open(p,"w",encoding="utf-8").write("\n".join(L))
EOF
expect_fail "agenda rows 1 and 4 swapped (breaks the ordering rule)" --no-regen
copy; "$PY" - "$WORK/copy/agenda.md" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("- Time box: 30 minutes.","- Time box: 20 minutes.",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "time box changed to 20 minutes (29 planned no longer fits)" --no-regen
copy; printf '\n<p>Hand-edited</p>\n' >> "$WORK/copy/agenda.html"
expect_fail "agenda.html hand-edited after generation" ""

say ""
say "--- 4. the generator refuses a duplicate ID or a split table (nothing written) and does not treat an unknown status as finished"
copy; rm "$WORK/copy/agenda.md" "$WORK/copy/agenda.html"
"$PY" - "$WORK/copy/completed.md" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("| KB-212 |","| KB-201 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/review-agenda.py --review-dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/agenda.md" ] && [ ! -e "$WORK/copy/agenda.html" ]; then
  say "OK: duplicate ID KB-201 refused (exit 2), no agenda written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi
copy; rm "$WORK/copy/agenda.md" "$WORK/copy/agenda.html"
printf '\n| KB-213 | Delete a saved recipe | Done | yes | 1 | 2/2 | none | none | 3 | Delete it. |\n' >> "$WORK/copy/completed.md"
"$PY" participant/tools/review-agenda.py --review-dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/agenda.md" ]; then
  say "OK: a row after a blank line (KB-213) refused (exit 2), no agenda written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi
copy; rm "$WORK/copy/agenda.md" "$WORK/copy/agenda.html"
"$PY" - "$WORK/copy/completed.md" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("| KB-201 | Save a recipe to My Recipes | Done |","| KB-201 | Save a recipe to My Recipes | Shipped |",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/review-agenda.py --review-dir "$WORK/copy" --stdout > "$WORK/unknown.md" 2>> "$OUT"
if sed -n '/^### Record needs fixing/,$p' "$WORK/unknown.md" | grep -q '^- KB-201 .*status Shipped is not one this tool knows' && ! grep -q '| KB-201 |' "$WORK/unknown.md"; then
  say "OK: unknown status 'Shipped' is not assumed finished; KB-201 is listed under Left out, Record needs fixing, not on the agenda"; else say "PROBLEM: unknown status handled wrongly"; BAD=1; fi

say ""
say "--- 5. the real folder is unchanged by the planted-fault runs (file hashes before and after) and still passes"
if [ "$(snap)" = "$BEFORE" ]; then say "OK: every file in $REVIEW has the same hash as before the planted-fault runs"; else say "PROBLEM: the real folder changed"; BAD=1; fi
"$PY" participant/tools/agenda-check.py >> "$OUT" 2>&1 || { say "PROBLEM: real agenda no longer passes"; BAD=1; }

# Redaction: nothing in the log may show the home folder, the temp folder or a user name.
sed -e "s#$WORK#<temp>#g" -e "s#$HOME#~#g" -e "s#$(id -un)#<user>#g" "$OUT" > "$OUT.red"
say_red() { printf '%s\n' "$*" >> "$OUT.red"; }
say_red ""
if grep -qE '/Users/|/home/|/private/|/var/folders' "$OUT.red"; then say_red "redaction: PROBLEM, a local path is still present"; BAD=1
else say_red "redaction: no home, temp or user path in this log"; fi
[ $BAD -eq 0 ] && say_red "OVERALL: PASS (real agenda passes all checks; every planted fault was caught; duplicate ID and split table refused; unknown status not treated as finished)" \
               || say_red "OVERALL: FAIL (see PROBLEM lines)"
cp "$OUT.red" "$LOG"
tail -1 "$LOG"
exit $BAD
