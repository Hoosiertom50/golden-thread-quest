#!/bin/bash
# Record the scrum-sprint-health run: generate the report twice from the same snapshot and
# compare, show the gaps it reported, check it, then prove the check catches planted faults
# (each on a throwaway copy; the real folder is never changed by them).
# Usage: participant/tools/health-run.sh <attempt-id>
set -u
cd "$(dirname "$0")/../.." || exit 2
ATTEMPT="${1:?usage: health-run.sh <attempt-id>}"
case "$ATTEMPT" in *[!A-Za-z0-9-]*|"") echo "bad attempt id"; exit 2;; esac
SCRUM=participant/context/scrum
FILES="sprint-snapshot.md sprint-snapshot-day-6.md sprint-health.md sprint-health.html"
LOGDIR="participant/evidence/scrum-sprint-health/$ATTEMPT/logs"
[ -d "participant/evidence/scrum-sprint-health/$ATTEMPT" ] || { echo "no such attempt folder"; exit 2; }
mkdir -p "$LOGDIR"
LOG="$LOGDIR/health-run.txt"
WORK=$(mktemp -d) || exit 2
trap 'rm -rf "$WORK"' EXIT
PY=${PYTHON:-python3}
OUT="$WORK/log.txt"

say() { printf '%s\n' "$*" >> "$OUT"; }
hashes() { for f in $FILES; do printf '%s %s\n' "$f" "$(shasum -a 256 "$SCRUM/$f" | cut -c1-64)"; done; }
copy() { rm -rf "$WORK/copy"; mkdir "$WORK/copy"; for f in $FILES; do cp "$SCRUM/$f" "$WORK/copy/$f"; done; }
edit() { "$PY" - "$WORK/copy/sprint-health.md" "$@"; }
expect_fail() {  # $1 = label, $2 = the check that must fail, $3 = extra flag; the check must exit 1 on the copy
  say ""
  say "--- planted fault: $1 (the check must FAIL, at: $2)"
  say "\$ python3 participant/tools/health-check.py --dir <copy> ${3:-}"
  "$PY" participant/tools/health-check.py --dir "$WORK/copy" ${3:-} > "$WORK/run.txt" 2>&1
  rc=$?
  cat "$WORK/run.txt" >> "$OUT"
  if [ $rc -eq 1 ] && grep -q "^FAIL $2" "$WORK/run.txt"; then say "OK: the check failed as it should (exit 1, FAIL $2)"
  else say "PROBLEM: the check exited $rc or did not fail at $2"; BAD=1; fi
}
BAD=0
: > "$OUT"
say "scrum-sprint-health run record"
say "recorded: $(date '+%m-%d-%Y %I:%M:%S %p %Z')"
if [ -n "$(git status --porcelain -- participant/context/scrum participant/tools participant/skills/scrum-sprint-health 2>/dev/null)" ]; then
  say "commit: $(git rev-parse --short HEAD 2>/dev/null). Some quest files differ from that commit (not committed yet), so these hashes (first 16 hex of sha256) identify them:"
else
  say "commit: $(git rev-parse --short HEAD 2>/dev/null). The quest files match that commit; their hashes (first 16 hex of sha256):"
fi
for f in participant/tools/sprint-health.py participant/tools/health-check.py participant/tools/health-run.sh \
         $SCRUM/sprint-snapshot.md $SCRUM/sprint-snapshot-day-6.md; do
  say "  $f $(shasum -a 256 "$f" | cut -c1-16)"
done
say ""
say "--- 1. generate the report: run 1"
say "\$ python3 participant/tools/sprint-health.py"
"$PY" participant/tools/sprint-health.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
R1_MD=$(shasum -a 256 "$SCRUM/sprint-health.md" | cut -c1-64); R1_HTML=$(shasum -a 256 "$SCRUM/sprint-health.html" | cut -c1-64)
cp "$SCRUM/sprint-health.md" "$WORK/run1.md"
say "run 1: sprint-health.md sha256 $R1_MD"
say "run 1: sprint-health.html sha256 $R1_HTML"
say ""
say "--- 2. generate the report again from the same snapshot: run 2"
say "\$ python3 participant/tools/sprint-health.py"
"$PY" participant/tools/sprint-health.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
R2_MD=$(shasum -a 256 "$SCRUM/sprint-health.md" | cut -c1-64); R2_HTML=$(shasum -a 256 "$SCRUM/sprint-health.html" | cut -c1-64)
say "run 2: sprint-health.md sha256 $R2_MD"
say "run 2: sprint-health.html sha256 $R2_HTML"
if [ "$R1_MD" = "$R2_MD" ] && [ "$R1_HTML" = "$R2_HTML" ] && cmp -s "$WORK/run1.md" "$SCRUM/sprint-health.md"; then
  say "OK: run 1 and run 2 are byte-identical (cmp finds no difference)"; else say "PROBLEM: the two runs differ"; BAD=1; fi
say ""
say "--- 3. the gaps the report lists for items with missing or unusable fields (copied from sprint-health.md)"
awk '/^## 6\. Gaps/{on=1} on && /^## / && !/^## 6\./{on=0} on' "$SCRUM/sprint-health.md" >> "$OUT"
say ""
say "--- 4. check the real report (must PASS)"
say "\$ python3 participant/tools/health-check.py"
"$PY" participant/tools/health-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real report failed its check"; BAD=1; }

BEFORE=$(hashes)
say ""
say "--- 5. planted faults, each on a throwaway copy of the report"
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s="\n".join(l for l in s.split("\n") if not l.startswith("- KB-304 ")); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "aging item KB-304 removed from the aging list" AC2 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="- KB-312 Ingredient unit conversions (In Progress): Blocked by"
s=s.replace(a,"- KB-310 Blocked-ingredient warning on a plan (In Progress): Blocked by records its title.\n"+a,1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-310 counted as blocked because its title says 'Blocked'" AC3 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s="\n".join(l for l in s.split("\n") if not l.startswith("| KB-318 "))
s=s.replace("\nNot judged, because Updated is missing or unusable (see Gaps): KB-318.\n",
            "- KB-318 Undo the last change in the planner (In Progress, Ema S.): last updated 01-07-2027, 3 working days before 01-12-2027.\n",1)
open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-318's missing Updated date guessed (dropped from Gaps, listed as aging)" AC6 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("| Dev P. | 3 | KB-305, KB-311, KB-313 | yes |","| Dev P. | 2 | KB-305, KB-311 | no |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "Dev P.'s work in progress shown as 2 and not over the limit" AC4 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s="\n".join(l for l in s.split("\n") if not l.startswith("- KB-305 depends on KB-309")); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "dependency risk KB-305 depends on KB-309 removed" AC5 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("threshold 3 working days)","threshold 5 working days)",1).replace("more than 3 working days before","more than 5 working days before",1)
open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "stated aging threshold changed to 5 working days" AC2 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("; 4 items aging;","; 1 item aging;",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "summary line says 1 item aging instead of 4" "Header" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("| Done | 3 | 10 | KB-301, KB-302, KB-316 |","| Done | 4 | 13 | KB-301, KB-302, KB-303, KB-316 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "In Review item KB-303 counted as Done in the progress table" AC1 --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a=s.index("## 7."); s=s[:a]+"\n".join(l for l in s[a:].split("\n") if not l.startswith("- KB-321 ")); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "added item KB-321 dropped from What changed (section 7 only)" "Stretch" --no-regen
copy; printf '\n<p>Hand-edited</p>\n' >> "$WORK/copy/sprint-health.html"
expect_fail "sprint-health.html hand-edited after generation" AC7 ""

say ""
say "--- 6. the generator refuses a duplicate ID or a split table (nothing written)"
copy; rm "$WORK/copy/sprint-health.md" "$WORK/copy/sprint-health.html"
"$PY" - "$WORK/copy/sprint-snapshot.md" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=s.replace("| KB-323 |","| KB-301 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/sprint-health.py --dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/sprint-health.md" ] && [ ! -e "$WORK/copy/sprint-health.html" ]; then
  say "OK: duplicate ID KB-301 refused (exit 2), no report written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi
copy; rm "$WORK/copy/sprint-health.md" "$WORK/copy/sprint-health.html"
printf '\n| KB-324 | Rate a recipe | To Do | Ana R. | 1 | 01-12-2027 | 01-12-2027 | none | none |\n' >> "$WORK/copy/sprint-snapshot.md"
"$PY" participant/tools/sprint-health.py --dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/sprint-health.md" ]; then
  say "OK: a row after a blank line (KB-324) refused (exit 2), no report written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi

say ""
say "--- 7. the real files are unchanged by the planted-fault runs (sha256 before and after) and still pass"
if [ "$(hashes)" = "$BEFORE" ]; then say "OK: the snapshots and the report have the same hashes as before the planted-fault runs"; else say "PROBLEM: a real file changed"; BAD=1; fi
"$PY" participant/tools/health-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real report no longer passes"; BAD=1; }

# Redaction: nothing in the log may show the home folder, the temp folder or a user name.
sed -e "s#$WORK#<temp>#g" -e "s#$HOME#~#g" -e "s#$(id -un)#<user>#g" "$OUT" > "$OUT.red"
say_red() { printf '%s\n' "$*" >> "$OUT.red"; }
say_red ""
if grep -qE '/Users/|/home/|/private/|/var/folders' "$OUT.red"; then say_red "redaction: PROBLEM, a local path is still present"; BAD=1
else say_red "redaction: no home, temp or user path in this log"; fi
[ $BAD -eq 0 ] && say_red "OVERALL: PASS (two runs identical; gaps listed; real report passes all checks; all 10 planted faults caught at their intended checks; duplicate ID and split table refused)" \
               || say_red "OVERALL: FAIL (see PROBLEM lines)"
cp "$OUT.red" "$LOG"
tail -1 "$LOG"
exit $BAD
