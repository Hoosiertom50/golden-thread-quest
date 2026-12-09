#!/bin/bash
# Record the scrum-refinement-agenda run: generate the agenda twice from the same backlog and
# compare, show the items it excluded as ready, check it, then prove the check catches planted faults
# (each on a throwaway copy; the real folder is never changed by them).
# Usage: participant/tools/agenda-run.sh <attempt-id>
set -u
cd "$(dirname "$0")/../.." || exit 2
ATTEMPT="${1:?usage: agenda-run.sh <attempt-id>}"
case "$ATTEMPT" in *[!A-Za-z0-9-]*|"") echo "bad attempt id"; exit 2;; esac
SCRUM=participant/context/scrum/refinement
FILES="backlog.md agenda.md agenda.html"
LOGDIR="participant/evidence/scrum-refinement-agenda/$ATTEMPT/logs"
[ -d "participant/evidence/scrum-refinement-agenda/$ATTEMPT" ] || { echo "no such attempt folder"; exit 2; }
mkdir -p "$LOGDIR"
LOG="$LOGDIR/agenda-run.txt"
WORK=$(mktemp -d) || exit 2
trap 'rm -rf "$WORK"' EXIT
PY=${PYTHON:-python3}
OUT="$WORK/log.txt"

say() { printf '%s\n' "$*" >> "$OUT"; }
hashes() { for f in $FILES; do printf '%s %s\n' "$f" "$(shasum -a 256 "$SCRUM/$f" | cut -c1-64)"; done; }
copy() { rm -rf "$WORK/copy"; mkdir "$WORK/copy"; for f in $FILES; do cp "$SCRUM/$f" "$WORK/copy/$f"; done; }
unplanted() { say "PROBLEM: the planted fault could not be made (its target text is missing)"; BAD=1; }
edit() { "$PY" - "$WORK/copy/agenda.md" "$@" || unplanted; }
expect_fail() {  # $1 = label, $2 = the check that must fail, $3 = extra flag; the check must exit 1 on the copy
  say ""
  say "--- planted fault: $1 (the check must FAIL, at: $2)"
  say "\$ python3 participant/tools/refinement-check.py --dir <copy>${3:+ $3}"
  "$PY" participant/tools/refinement-check.py --dir "$WORK/copy" ${3:-} > "$WORK/run.txt" 2>&1
  rc=$?
  cat "$WORK/run.txt" >> "$OUT"
  if [ $rc -eq 1 ] && grep -q "^FAIL $2" "$WORK/run.txt"; then say "OK: the check failed as it should (exit 1, FAIL $2)"
  else say "PROBLEM: the check exited $rc or did not fail at $2"; BAD=1; fi
}
BAD=0
: > "$OUT"
say "scrum-refinement-agenda run record"
say "recorded: $(date '+%m-%d-%Y %I:%M:%S %p %Z')"
if [ -n "$(git status --porcelain -- participant/context/scrum participant/tools participant/skills/scrum-refinement-agenda 2>/dev/null)" ]; then
  say "commit: $(git rev-parse --short HEAD 2>/dev/null). Some quest files differ from that commit (not committed yet), so these hashes (first 16 hex of sha256) identify them:"
else
  say "commit: $(git rev-parse --short HEAD 2>/dev/null). The quest files match that commit; their hashes (first 16 hex of sha256):"
fi
for f in participant/tools/refinement-agenda.py participant/tools/refinement-check.py participant/tools/agenda-run.sh \
         $SCRUM/backlog.md; do
  say "  $f $(shasum -a 256 "$f" | cut -c1-16)"
done
say ""
say "--- 0. check the agenda as found, before regenerating it (a stale or hand-edited agenda must not be hidden)"
say "\$ python3 participant/tools/refinement-check.py"
if "$PY" participant/tools/refinement-check.py > "$WORK/found.txt" 2>&1; then say "OK: the agenda on disk already matches the backlog ($(tail -1 "$WORK/found.txt"))"
else cat "$WORK/found.txt" >> "$OUT"; say "PROBLEM: the agenda on disk did not match its backlog before this run"; BAD=1; fi
say ""
say "--- 1. generate the agenda: run 1"
say "\$ python3 participant/tools/refinement-agenda.py"
"$PY" participant/tools/refinement-agenda.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
R1_MD=$(shasum -a 256 "$SCRUM/agenda.md" | cut -c1-64); R1_HTML=$(shasum -a 256 "$SCRUM/agenda.html" | cut -c1-64)
cp "$SCRUM/agenda.md" "$WORK/run1.md"
say "run 1: agenda.md sha256 $R1_MD"
say "run 1: agenda.html sha256 $R1_HTML"
say "run 1 order (agenda, then left out for time): $(awk -F' \\| ' '/^\| [0-9]+ \| KB-/{split($2,a," "); printf "%s%s", (n++ ? " " : ""), a[1]}' "$SCRUM/agenda.md")"
say ""
say "--- 2. generate the agenda again from the same backlog: run 2"
say "\$ python3 participant/tools/refinement-agenda.py"
"$PY" participant/tools/refinement-agenda.py >> "$OUT" 2>&1 || { say "PROBLEM: generator failed"; BAD=1; }
R2_MD=$(shasum -a 256 "$SCRUM/agenda.md" | cut -c1-64); R2_HTML=$(shasum -a 256 "$SCRUM/agenda.html" | cut -c1-64)
say "run 2: agenda.md sha256 $R2_MD"
say "run 2: agenda.html sha256 $R2_HTML"
say "run 2 order (agenda, then left out for time): $(awk -F' \\| ' '/^\| [0-9]+ \| KB-/{split($2,a," "); printf "%s%s", (n++ ? " " : ""), a[1]}' "$SCRUM/agenda.md")"
if [ "$R1_MD" = "$R2_MD" ] && [ "$R1_HTML" = "$R2_HTML" ] && cmp -s "$WORK/run1.md" "$SCRUM/agenda.md"; then
  say "OK: run 1 and run 2 are byte-identical (cmp finds no difference), so the order is the same"; else say "PROBLEM: the two runs differ"; BAD=1; fi
say ""
say "--- 3. the items excluded as ready (copied from agenda.md)"
awk '/^## 4\. /{on=1} on && /^## / && !/^## 4\./{on=0} on' "$SCRUM/agenda.md" >> "$OUT"
say ""
say "--- 4. check the real agenda (must PASS)"
say "\$ python3 participant/tools/refinement-check.py"
"$PY" participant/tools/refinement-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real agenda failed its check"; BAD=1; }

BEFORE=$(hashes)
say ""
say "--- 5. planted faults, each on a throwaway copy of the agenda"
copy; edit <<'EOF'
import sys,re; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
s=re.sub(r"(\| 2 \| KB-411 [^|]*\| High \| 11 \| )[^|]*(\|)", r"\1 \2", s, count=1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-411's reasons removed from its agenda row" "AC1, AC2, AC5, AC7" --no-regen
copy; edit <<'EOF'
import sys,re; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="open questions: Open questions = 2 (+4); high risk"; assert s.count(a)==1; s=s.replace(a,"open questions: Open questions = 1 (+4); high risk",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-414's signal value changed from 2 open questions to 1" "AC1, AC2, AC5, AC7" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; L=open(p,encoding="utf-8").read().split("\n")
a=next(k for k,l in enumerate(L) if l.startswith("| 3 | KB-415 ")); b=next(k for k,l in enumerate(L) if l.startswith("| 4 | KB-402 "))
L[a],L[b]=L[b].replace("| 4 |","| 3 |",1),L[a].replace("| 3 |","| 4 |",1); open(p,"w",encoding="utf-8").write("\n".join(L))
EOF
expect_fail "KB-415 and KB-402 swapped on the agenda" "AC1, AC2, AC5, AC7" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| unresolved dependency | Depends on ends in (unresolved) | 4 | 3 |"; assert a in s; s=s.replace(a,"| unresolved dependency | Depends on ends in (unresolved) | 3 | 3 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "stated weight for an unresolved dependency changed from 4 to 3" "AC3 the weighting" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-401 Household members list | 3 | 5 | 0 | none | Low |\n"; assert a in s; s=s.replace(a,"",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "ready item KB-401 dropped from Excluded as ready" "AC4" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
L=s.split("\n"); assert sum(l.startswith("| 7 | KB-408 ") for l in L)==1; s="\n".join(l for l in L if not l.startswith("| 7 | KB-408 ")); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-408 dropped from Left out for time" "AC5 what was left out" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="(59 of 60 minutes)"; assert a in s; s=s.replace(a,"(57 of 60 minutes)",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "summary says 57 of 60 minutes instead of 59" "Header" --no-regen
copy; edit <<'EOF'
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="Time box: nothing drops out; KB-405 now fits."; assert a in s; s=s.replace(a,"Time box: KB-403 no longer fits; KB-405 now fits.",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "pin effect wrongly says KB-403 no longer fits" "Stretch" --no-regen
copy; "$PY" - "$WORK/copy/backlog.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-404 | Dark mode | Low | no | 3 | 2 | 0 | none | Low |"; assert a in s
s=s.replace(a,"| KB-404 | Dark mode | Low | no | 3 | 0 | 0 | none | Low |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "backlog changed (KB-404 loses its criteria) but the agenda was not regenerated" "Header" --no-regen
copy; "$PY" - "$WORK/copy/agenda.html" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="<td>KB-411 Shared shopping list sync</td>"; assert a in s
s=s.replace(a,"<td><s>KB-411 Shared shopping list sync</s></td>",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "KB-411 struck through in agenda.html only (independent HTML reading, no regeneration)" "AC6 agenda.html" --no-regen
copy; "$PY" - "$WORK/copy/backlog.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
assert "| KB-418 |" in s; s=s.replace("| KB-418 |","| KB-401 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
expect_fail "backlog with a duplicate ID (the generator refuses it) next to a ready-made agenda" "Backlog is usable" --no-regen
copy; printf '\n<p>Hand-edited</p>\n' >> "$WORK/copy/agenda.html"
expect_fail "agenda.html hand-edited after generation" AC6 ""

say ""
say "--- 6. a value that can't be read is listed for fixing, never guessed (on a copy)"
copy
"$PY" - "$WORK/copy/backlog.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="| KB-417 | Notification preferences | Medium | no | 3 | 2 | 0 | none | Low |"; assert a in s
s=s.replace(a,"| KB-417 | Notification preferences | Urgent | no | 3 | a few | 0 | none | Low |",1); open(p,"w",encoding="utf-8").write(s)
EOF
say "copy: KB-417 Priority set to 'Urgent' and Criteria to 'a few'"
"$PY" participant/tools/refinement-agenda.py --dir "$WORK/copy" > /dev/null 2>&1
awk '/^## 5\. /{on=1} on && /^## / && !/^## 5\./{on=0} on' "$WORK/copy/agenda.md" >> "$OUT"
if grep -q "^| KB-417 Notification preferences | Priority | 'Urgent' |" "$WORK/copy/agenda.md" && ! grep -q "^| [0-9]* | KB-417 " "$WORK/copy/agenda.md" \
   && ! grep -q "^| KB-417 Notification preferences | [0-9]" "$WORK/copy/agenda.md" \
   && "$PY" participant/tools/refinement-check.py --dir "$WORK/copy" --no-regen > "$WORK/run.txt" 2>&1; then
  say "checker on the copy: $(tail -1 "$WORK/run.txt")"
  say "OK: KB-417 is listed under Records that need fixing, is neither ranked nor called ready, and the checker agrees"
else say "PROBLEM: KB-417 was guessed, or the checker disagrees"; cat "$WORK/run.txt" >> "$OUT"; BAD=1; fi

say ""
say "--- 7. the generator refuses a duplicate ID, a pinned item that isn't in the backlog, or a pin on a ready item (nothing written)"
copy; rm "$WORK/copy/agenda.md" "$WORK/copy/agenda.html"
"$PY" - "$WORK/copy/backlog.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
assert "| KB-418 |" in s; s=s.replace("| KB-418 |","| KB-401 |",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/refinement-agenda.py --dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/agenda.md" ] && [ ! -e "$WORK/copy/agenda.html" ]; then
  say "OK: duplicate ID KB-401 refused (exit 2), no agenda written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi
copy; rm "$WORK/copy/agenda.md" "$WORK/copy/agenda.html"
"$PY" - "$WORK/copy/backlog.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
assert "- Pinned: KB-405 " in s; s=s.replace("- Pinned: KB-405 ","- Pinned: KB-499 ",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/refinement-agenda.py --dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/agenda.md" ]; then
  say "OK: pinned item KB-499 (not in the backlog) refused (exit 2), no agenda written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi
copy; rm "$WORK/copy/agenda.md" "$WORK/copy/agenda.html"
"$PY" - "$WORK/copy/backlog.md" <<'EOF' || unplanted
import sys; p=sys.argv[1]; s=open(p,encoding="utf-8").read()
a="- Pinned: KB-405 "; assert a in s; s=s.replace(a,"- Pinned: KB-401 ",1); open(p,"w",encoding="utf-8").write(s)
EOF
"$PY" participant/tools/refinement-agenda.py --dir "$WORK/copy" >> "$OUT" 2>&1; rc=$?
if [ $rc -eq 2 ] && [ ! -e "$WORK/copy/agenda.md" ]; then
  say "OK: a pin on ready item KB-401 refused (exit 2), no agenda written"; else say "PROBLEM: exit $rc or a file was written"; BAD=1; fi

say ""
say "--- 8. the real files are unchanged by the planted-fault runs (sha256 before and after) and still pass"
if [ "$(hashes)" = "$BEFORE" ]; then say "OK: the backlog and the agenda have the same hashes as before the planted-fault runs"; else say "PROBLEM: a real file changed"; BAD=1; fi
"$PY" participant/tools/refinement-check.py >> "$OUT" 2>&1 || { say "PROBLEM: the real agenda no longer passes"; BAD=1; }

# Redaction: nothing in the log may show the home folder, the temp folder or a user name.
sed -e "s#/private$WORK#<temp>#g" -e "s#$WORK#<temp>#g" -e "s#$HOME#~#g" -e "s#$(id -un)#<user>#g" "$OUT" > "$OUT.red"
say_red() { printf '%s\n' "$*" >> "$OUT.red"; }
say_red ""
if grep -qE '/Users/|/home/|/private/|/var/folders' "$OUT.red"; then say_red "redaction: PROBLEM, a local path is still present"; BAD=1
else say_red "redaction: no home, temp or user path in this log"; fi
[ $BAD -eq 0 ] && say_red "OVERALL: PASS (two runs identical; ready items listed; real agenda passes all checks; all 12 planted faults caught at their intended checks; unreadable values listed, not guessed; duplicate ID, unknown pinned item and pin on a ready item refused)" \
               || say_red "OVERALL: FAIL (see PROBLEM lines)"
if ! cp "$OUT.red" "$LOG"; then echo "PROBLEM: could not save $LOG"; exit 1; fi
tail -1 "$LOG"
exit $BAD
