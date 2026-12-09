#!/bin/bash
# Record the scrum-scope-change run: generate the report twice from the same snapshots and compare,
# show the noise and the reworded descriptions left out of the count, run on identical snapshots
# (no change), check the real report, then prove the check catches planted faults (each on a throwaway
# copy; the real folder is never changed by them).
# Usage: participant/tools/scope-run.sh <attempt-id>
set -u
cd "$(dirname "$0")/../.." || exit 2
ATTEMPT="${1:?usage: scope-run.sh <attempt-id>}"
case "$ATTEMPT" in *[!A-Za-z0-9-]*|"") echo "bad attempt id"; exit 2;; esac
SCOPE=participant/context/scrum/scope
FILES="snapshots.md scope-change.md scope-change.html"
LOGDIR="participant/evidence/scrum-scope-change/$ATTEMPT/logs"
[ -d "participant/evidence/scrum-scope-change/$ATTEMPT" ] || { echo "no such attempt folder"; exit 2; }
mkdir -p "$LOGDIR"
LOG="$LOGDIR/scope-run.txt"
WORK=$(mktemp -d) || exit 2
trap 'rm -rf "$WORK"' EXIT
PY=${PYTHON:-python3}
OUT="$WORK/log.txt"

say() { printf '%s\n' "$*" >> "$OUT"; }
hashes() { for f in $FILES; do printf '%s %s\n' "$f" "$(shasum -a 256 "$SCOPE/$f" | cut -c1-64)"; done; }
copy() { rm -rf "$WORK/copy"; mkdir "$WORK/copy"; for f in $FILES; do cp "$SCOPE/$f" "$WORK/copy/$f"; done; }
unplanted() { say "PROBLEM: the planted fault could not be made (its target text is missing)"; BAD=1; }
edit() { "$PY" - "$WORK/copy/scope-change.md" "$@" || unplanted; }
section() { awk -v n="$1" 'index($0, "## " n ". ")==1{on=1; print; next} on && /^## /{on=0} on' "$2"; }
expect_fail() {  # $1 = label, $2 = the check that must fail, $3 = extra flag; the check must exit 1 on the copy
  FAULTS=$((FAULTS + 1))
  say ""
  say "--- planted fault: $1 (the check must FAIL, at: $2)"
  say "\$ ${PY##*/} participant/tools/scope-check.py --dir <copy>${3:+ $3}"
  "$PY" participant/tools/scope-check.py --dir "$WORK/copy" ${3:-} > "$WORK/run.txt" 2>&1
  rc=$?
  cat "$WORK/run.txt" >> "$OUT"
  if [ $rc -eq 1 ] && grep -q "^FAIL $2" "$WORK/run.txt"; then say "OK: the check failed as it should (exit 1, FAIL $2)"; CAUGHT=$((CAUGHT + 1))
  else say "PROBLEM: the check exited $rc or did not fail at $2"; BAD=1; fi
}
BAD=0; FAULTS=0; CAUGHT=0; REFUSED=0
: > "$OUT"
say "scrum-scope-change run record"
say "recorded: $(date '+%m-%d-%Y %I:%M:%S %p %Z')"
HEAD_ID=$(git rev-parse --short HEAD 2>/dev/null)
if [ -z "$HEAD_ID" ]; then
  say "commit: none (not a git checkout), so these hashes (first 16 hex of sha256) identify the quest files:"
elif [ -n "$(git status --porcelain -- participant/context/scrum/scope participant/tools participant/skills/scrum-scope-change 2>/dev/null)" ]; then
  say "commit: $HEAD_ID. Some quest files differ from that commit (not committed yet), so these hashes (first 16 hex of sha256) identify them:"
else
  say "commit: $HEAD_ID. The quest files match that commit; their hashes (first 16 hex of sha256):"
fi
for f in participant/tools/scope-change.py participant/tools/scope-check.py participant/tools/scope-run.sh $SCOPE/snapshots.md; do
  say "  $f $(shasum -a 256 "$f" | cut -c1-16)"
done
say ""
say "--- 0. check the report as found, before regenerating it (a stale or hand-edited report must not be hidden)"
say "\$ ${PY##*/} participant/tools/scope-check.py"
if "$PY" participant/tools/scope-check.py > "$WORK/found.txt" 2>&1; then say "OK: the report on disk already matches the snapshots ($(tail -1 "$WORK/found.txt"))"
else cat "$WORK/found.txt" >> "$OUT"; say "PROBLEM: the report on disk did not match its snapshots before this run"; BAD=1; fi
say ""
say "--- 1. compare the snapshots: run 1"
say "\$ ${PY##*/} participant/tools/scope-change.py"
"$PY" participant/tools/scope-change.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
R1_MD=$(shasum -a 256 "$SCOPE/scope-change.md" | cut -c1-64); R1_HTML=$(shasum -a 256 "$SCOPE/scope-change.html" | cut -c1-64)
cp "$SCOPE/scope-change.md" "$WORK/run1.md"
say "run 1: scope-change.md sha256 $R1_MD"
say "run 1: scope-change.html sha256 $R1_HTML"
say "run 1 summary: $(grep '^\*\*Summary:\*\*' "$SCOPE/scope-change.md")"
say ""
say "--- 2. compare the same snapshots again: run 2"
say "\$ ${PY##*/} participant/tools/scope-change.py"
"$PY" participant/tools/scope-change.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
R2_MD=$(shasum -a 256 "$SCOPE/scope-change.md" | cut -c1-64); R2_HTML=$(shasum -a 256 "$SCOPE/scope-change.html" | cut -c1-64)
say "run 2: scope-change.md sha256 $R2_MD"
say "run 2: scope-change.html sha256 $R2_HTML"
if [ "$R1_MD" = "$R2_MD" ] && [ "$R1_HTML" = "$R2_HTML" ] && cmp -s "$WORK/run1.md" "$SCOPE/scope-change.md"; then
  say "OK: run 1 and run 2 are byte-identical (cmp finds no difference)"; else say "PROBLEM: the two runs differ"; BAD=1; fi
say ""
say "--- 3. items that differed only in noise and were left out of the count, and descriptions left for a decision (copied from scope-change.md)"
section 6 "$SCOPE/scope-change.md" >> "$OUT"
section 5 "$SCOPE/scope-change.md" >> "$OUT"
section 7 "$SCOPE/scope-change.md" >> "$OUT"
say ""
say "--- 4. identical snapshots report no change (a copy whose later snapshot is the start table, nothing removed)"
copy
"$PY" - "$WORK/copy/snapshots.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
s=next(k for k,l in enumerate(L) if l.startswith("## Start snapshot (")); l=next(k for k,x in enumerate(L) if x.startswith("## Later snapshot ("))
r=next(k for k,x in enumerate(L) if x=="## Removed since the start")
rows=[x for x in L[s+1:l] if x.startswith("| KB-")]; assert rows
later=["| ID | Title | Points | Criteria | Description | Assignee | Status | Changed by | Changed on |","|---|---|---|---|---|---|---|---|---|"]+[x+" none | none |" for x in rows]
keep=[x for x in L[l+1:] if x.startswith(("- Sprint","- Product owner:","- Team capacity:","- Data note:"))]
open(p,"w",encoding="utf-8").write("\n".join(L[:l+1]+[""]+later+["",L[r],"","| ID | Removed by | Removed on |","|---|---|---|","","## Description decisions","","| ID | Decision | Decided by | Decided on |","|---|---|---|---|",""]+keep))
EOF
say "\$ ${PY##*/} participant/tools/scope-change.py --dir <copy>"
"$PY" participant/tools/scope-change.py --dir "$WORK/copy" >> "$OUT" 2>&1 || { say "PROBLEM: generator failed on identical snapshots"; BAD=1; }
grep '^\*\*Summary:\*\*' "$WORK/copy/scope-change.md" >> "$OUT"
for n in 1 2 3 4 5 6 7 8 9 10 11; do section $n "$WORK/copy/scope-change.md" | grep -v '^$' >> "$OUT"; done
say "\$ ${PY##*/} participant/tools/scope-check.py --dir <copy>"
if "$PY" participant/tools/scope-check.py --dir "$WORK/copy" > "$WORK/run.txt" 2>&1 && grep -q '^\*\*Summary:\*\* No change:' "$WORK/copy/scope-change.md" \
   && [ "$(grep -c '^- None\.$' "$WORK/copy/scope-change.md")" -ge 6 ]; then
  say "checker on the copy: $(tail -1 "$WORK/run.txt")"
  say "OK: identical snapshots report no change: nothing added, removed, materially changed, reworded, noise or progress; net 0"
else cat "$WORK/run.txt" >> "$OUT"; say "PROBLEM: identical snapshots did not report no change"; BAD=1; fi
say ""
say "--- 5. check the real report (must PASS)"
say "\$ ${PY##*/} participant/tools/scope-check.py"
"$PY" participant/tools/scope-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real report failed its check"; BAD=1; }

BEFORE=$(hashes)
say ""
say "--- 6. planted faults, each on a throwaway copy of the report"
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-405 Nutrition labels from the supplier feed |"; assert s.count(a)==1
s=s.replace(a,"| KB-402 Share a plan by invite link | 3 | In Progress | Ana R. | 01-19-2027 | not in the later snapshot: commitment dropped |\n"+a,1)
a="| KB-419 "; assert s.count(a)==1
s=s.replace(a,"| KB-402 Invite household members by link | 3 | Ana R. | 01-19-2027 | not in the start snapshot: new commitment |\n"+a,1)
L=s.split("\n"); k="| KB-402 Invite household members by link | Title:"; assert sum(x.startswith(k) for x in L)==1
open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith(k)))
EOF
expect_fail "KB-402's rename reported as one removal and one addition, as matching by title would (its rename row dropped from noise)" "AC3 removed" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
assert sum(x.startswith("| KB-420 Share a recipe") for x in L)==1; open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith("| KB-420 Share a recipe")))
EOF
expect_fail "added item KB-420 dropped from Added" "AC2 added" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-413 Print shopping list | 3 |"; assert s.count(a)==1; s=s.replace(a,"| KB-413 Print shopping list | 2 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "removed item KB-413 shown with 2 points instead of 3" "AC3 removed" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
assert sum(x.startswith("| KB-415 Household roles") for x in L)==1; open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith("| KB-415 Household roles")))
EOF
expect_fail "KB-415's added criterion dropped from Materially changed" "AC4 material" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-411 Shared shopping list sync | Points: 2 → 5 |"; assert s.count(a)==1; s=s.replace(a,"| KB-411 Shared shopping list sync | Points changed |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-411's differing field shown without its values" "AC4 material" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
k="| KB-401 Household members list | List the people"; assert sum(x.startswith(k) for x in L)==1; open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith(k)))
EOF
expect_fail "KB-401's rewording (no decision recorded) dropped from Needs a decision" "AC4, AC5 reworded" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
k="| KB-409 Recipe tags | Description reworded, a scope change"; assert sum(x.startswith(k) for x in L)==1; open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith(k)))
EOF
expect_fail "KB-409's scope change (the product owner's decision) dropped from Materially changed" "AC4 material" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
k="| KB-404 Dark mode | Description reworded, a clarification"; assert sum(x.startswith(k) for x in L)==1; open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith(k)))
EOF
expect_fail "KB-404's clarification (wording only) dropped from the noise list" "AC5 noise" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
assert sum(x.startswith("| KB-403 Recipe photo upload | Assignee") for x in L)==1; open(p,"w",encoding="utf-8").write("\n".join(x for x in L if not x.startswith("| KB-403 Recipe photo upload | Assignee")))
EOF
expect_fail "KB-403's reassignment dropped from the noise list" "AC5 noise" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| Committed later (01-22-2027) | 13 | 30 |"; assert s.count(a)==1; s=s.replace(a,"| Committed later (01-22-2027) | 13 | 33 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "net table says 33 points later instead of 30" "AC7 net" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="(net 0), but the gross change was 30 points"; assert s.count(a)==1; s=s.replace(a,"(net 0), but the gross change was 0 points",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "summary hides the swap (gross change 0 points)" "Header" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
assert L.count("- KB-412 Unit conversion")==1; L.remove("- KB-412 Unit conversion"); open(p,"w",encoding="utf-8").write("\n".join(L))
EOF
expect_fail "unchanged item KB-412 missing from Unchanged" "AC1 unchanged" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="Highest end-of-day total, counting the start: 36 points, 4 points over capacity."; assert s.count(a)==1; s=s.replace(a,"Highest end-of-day total, counting the start: 37 points, 5 points over capacity.",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "peak taken from a guessed order within a day (37 points instead of the end-of-day 36)" "Stretch: effect" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
assert L.count("| KB-420 | added | Dev P. |")==1; L.remove("| KB-420 | added | Dev P. |"); open(p,"w",encoding="utf-8").write("\n".join(L))
EOF
expect_fail "KB-420 (added by Dev P.) dropped from changes not made by the product owner" "Stretch: changes" --no-regen
copy; "$PY" - "$WORK/copy/snapshots.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-412 | Unit conversion | 1 | Cook can switch between metric and US units | Convert recipe amounts between units. | Ana R. | To Do | none | none |"; assert s.count(a)==1
s=s.replace(a,a.replace("| 1 |","| 2 |",1).replace("| none | none |","| Priya N. | 01-21-2027 |"),1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "snapshots changed (KB-412 re-estimated 1 → 2) but the report was not regenerated" "Header" --no-regen
copy; "$PY" - "$WORK/copy/scope-change.html" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="<td>KB-420 Share a recipe to social media</td>"; assert s.count(a)==1
s=s.replace(a,"<td><s>KB-420 Share a recipe to social media</s></td>",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-420 struck through in scope-change.html only (independent HTML reading)" "scope-change.html" --no-regen
copy; printf '\n<p>Hand-edited</p>\n' >> "$WORK/copy/scope-change.html"
expect_fail "scope-change.html hand-edited after generation (full check, with regeneration)" "scope-change.html" ""

say ""
say "--- 7. a missing record is listed for fixing, never guessed (on a copy: KB-420's Changed by and Changed on set to none)"
copy
"$PY" - "$WORK/copy/snapshots.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| Dev P. | To Do | Dev P. | 01-19-2027 |"; assert s.count(a)==1; s=s.replace(a,"| Dev P. | To Do | none | none |",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/scope-change.py --dir "$WORK/copy" > /dev/null 2>&1
grep '^| KB-420 ' "$WORK/copy/scope-change.md" >> "$OUT"
grep '^Not judged' "$WORK/copy/scope-change.md" >> "$OUT"
section 11 "$WORK/copy/scope-change.md" | grep -v '^$' >> "$OUT"
if grep -q '^| KB-420 Share a recipe to social media | 5 | not recorded | not recorded |' "$WORK/copy/scope-change.md" \
   && grep -q '^- KB-420: it changed, but Changed by and Changed on are none' "$WORK/copy/scope-change.md" \
   && grep -q '^Not judged, because who made the change is not recorded (see section 11): KB-420\.$' "$WORK/copy/scope-change.md" \
   && ! grep -q '^| KB-420 | added |' "$WORK/copy/scope-change.md" \
   && "$PY" participant/tools/scope-check.py --dir "$WORK/copy" --no-regen > "$WORK/run.txt" 2>&1; then
  say "checker on the copy: $(tail -1 "$WORK/run.txt")"
  say "OK: KB-420 is still counted as added, shown as 'not recorded' (not guessed), listed for fixing, and the checker agrees"
else cat "$WORK/run.txt" >> "$OUT"; say "PROBLEM: the missing record was guessed or not listed"; BAD=1; fi

say ""
say "--- 8. the generator refuses unusable snapshots (nothing written)"
refuse() {  # $1 = label; stdin = the python edit to the snapshots copy
  copy; rm "$WORK/copy/scope-change.md" "$WORK/copy/scope-change.html"
  "$PY" - "$WORK/copy/snapshots.md" || unplanted
  "$PY" participant/tools/scope-change.py --dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
  if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/scope-change.md" ] && [ ! -e "$WORK/copy/scope-change.html" ]; then
    cp "$SCOPE/scope-change.md" "$SCOPE/scope-change.html" "$WORK/copy/"
    "$PY" participant/tools/scope-check.py --dir "$WORK/copy" --no-regen > "$WORK/run.txt" 2>&1; crc=$?
    if [ $crc -eq 1 ] && grep -q "^FAIL Snapshots are usable input" "$WORK/run.txt"; then
      grep "^FAIL Snapshots are usable input" "$WORK/run.txt" | cut -c1-240 >> "$OUT"
      say "OK: $1 refused (exit 2), no report written; the checker also rejects it (FAIL Snapshots are usable input)"; REFUSED=$((REFUSED + 1))
    else cat "$WORK/run.txt" >> "$OUT"; say "PROBLEM: $1: the generator refused it but the checker did not reject it (exit $crc)"; BAD=1; fi
  else say "PROBLEM: $1: exit $rc or a file was written"; BAD=1; fi
}
refuse "an HTML character code in a criterion (&amp; instead of &; its ; would split the criterion)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="Owner sees every member; Owner can remove a member | List the people in a household. |"; assert s.count(a)==1
s=s.replace(a,"Owner sees every member &amp; their role; Owner can remove a member | List the people in a household. |",1); open(p,"w",encoding="utf-8").write(s)
EOF
refuse "a table header row without its outer | (a Markdown preview would not show a table)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| ID | Title | Points | Criteria | Description | Assignee | Status |\n"; assert s.count(a)==1
s=s.replace(a,"ID | Title | Points | Criteria | Description | Assignee | Status\n",1); open(p,"w",encoding="utf-8").write(s)
EOF
refuse "a duplicate ID in the later snapshot (KB-421 written as KB-419)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-421 | Invite email"; assert s.count(a)==1; s=s.replace(a,"| KB-419 | Invite email",1); open(p,"w",encoding="utf-8").write(s)
EOF
refuse "an item with no estimate (KB-406's Points left empty at the start)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-406 | Weekly plan PDF export | 1 |"; assert s.count(a)==2; s=s.replace(a,"| KB-406 | Weekly plan PDF export |  |",1); open(p,"w",encoding="utf-8").write(s)
EOF
refuse "a removal record for an item that is still in the later snapshot (KB-412)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-417 | Priya N. | 01-21-2027 |"; assert s.count(a)==1; s=s.replace(a,a+"\n| KB-412 | Priya N. | 01-21-2027 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
refuse "a description decision for an item whose description wasn't reworded (KB-412)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-414 | scope | Priya N. | 01-21-2027 |"; assert s.count(a)==1; s=s.replace(a,a+"\n| KB-412 | clarification | Priya N. | 01-21-2027 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
refuse "a row after a blank line inside the later snapshot table (it would be silently lost)" <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="\n| KB-403 | Recipe photo upload | 2 | Cook can attach one photo to a recipe; Photos over 5 MB are refused | Add a photo to a recipe. | Chen L."; assert s.count(a)==1
s=s.replace(a,"\n"+a,1); open(p,"w",encoding="utf-8").write(s)
EOF

say ""
say "--- 9. the real files are unchanged by the planted-fault runs (sha256 before and after) and still pass"
if [ "$(hashes)" = "$BEFORE" ]; then say "OK: the snapshots and the report have the same hashes as before the planted-fault runs"; else say "PROBLEM: a real file changed"; BAD=1; fi
"$PY" participant/tools/scope-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real report no longer passes"; BAD=1; }

# Redaction: nothing in the log may show the home folder, the temp folder or a user name.
sed -e "s#/private$WORK#<temp>#g" -e "s#$WORK#<temp>#g" -e "s#$HOME#~#g" -e "s#$(id -un)#<user>#g" "$OUT" > "$OUT.red"
say_red() { printf '%s\n' "$*" >> "$OUT.red"; }
say_red ""
if grep -qE '/Users/|/home/|/private/|/var/folders' "$OUT.red"; then say_red "redaction: PROBLEM, a local path is still present"; BAD=1
else say_red "redaction: no home, temp or user path in this log"; fi
[ $CAUGHT -ne $FAULTS ] && BAD=1
[ $BAD -eq 0 ] && say_red "OVERALL: PASS (two runs identical; noise, undecided rewordings and status moves listed, not counted; identical snapshots report no change; real report passes all checks; all $FAULTS planted faults caught at their intended checks; a missing record listed, not guessed; $REFUSED unusable inputs refused)" \
               || say_red "OVERALL: FAIL (see PROBLEM lines)"
if ! cp "$OUT.red" "$LOG"; then echo "PROBLEM: could not save $LOG"; exit 1; fi
tail -1 "$LOG"
exit $BAD
