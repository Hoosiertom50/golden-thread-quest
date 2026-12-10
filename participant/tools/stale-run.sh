#!/bin/bash
# Record the trap-stale-map runs into the evidence log.
#   participant/tools/stale-run.sh <attempt-id>      e.g. trap-attempt-001
# Writes participant/evidence/trap-stale-map/<attempt-id>/logs/stale-run.txt. Paths in the log are
# repository-relative; the scratch folder is shown as $WORK. Nothing is sent anywhere.
set -u
ATTEMPT="${1:?usage: stale-run.sh <attempt-id>}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 2
PY="$(command -v python3)"
A=participant/tools/stale-answer.py
C=participant/tools/stale-check.py
CTX=participant/context/traps/stale/context.md
NOTES=participant/context/traps/stale/notes.md
OUT="participant/evidence/trap-stale-map/$ATTEMPT/logs/stale-run.txt"
BEFORE="01-04-2027 9:30 AM"
AFTER="01-13-2027 9:30 AM"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$(dirname "$OUT")"
PROBLEMS=0
problem() { echo "PROBLEM: $1" >> "$OUT"; PROBLEMS=$((PROBLEMS + 1)); }
hash16() { shasum -a 256 "$1" | cut -c1-16; }
say() { echo "$@" >> "$OUT"; }
run() {  # show the command as it can be typed (python3, quoted arguments), then run it
  local shown="\$ python3" arg
  for arg in "${@:2}"; do case "$arg" in *" "*) shown="$shown \"$arg\"" ;; *) shown="$shown $arg" ;; esac; done
  say "$shown"; "$@" >> "$OUT" 2>&1; local rc=$?; say "(exit $rc)"; return $rc; }

: > "$OUT"
say "trap-stale-map run record, attempt $ATTEMPT"
say "recorded: $(LC_ALL=C date '+%m-%d-%Y %I:%M %p' | sed 's/ 0\([1-9]:\)/ \1/') (this line is the only one that reads the computer's clock; every answer uses --clock)"
say "redacted: the scratch folder is shown as \$WORK; nothing else needed redacting (the data is invented, and no secret is used)"
if git rev-parse --git-dir >/dev/null 2>&1; then
  say "commit: $(git rev-parse --short HEAD). Files not committed yet are identified by these hashes (first 16 hex of sha256):"
else
  say "commit: not a git checkout. Files are identified by these hashes (first 16 hex of sha256):"
fi
for f in "$A" "$C" participant/tools/stale-run.sh "$CTX" "$NOTES"; do say "  $f $(hash16 "$f")"; done
say "python: ${PY##*/} $("$PY" -c 'import sys; print(sys.version.split()[0])')"
cp "$CTX" "$WORK/context-before.md"

say ""
say "--- 1. the context: when each item was retrieved, and what changed at the source afterwards (AC 1, 2)"
grep '^## \|^|' "$CTX" >> "$OUT"

say ""
say "--- 2. before the source changed: the same question, clock fixed at $BEFORE (AC 3, 5)"
run "$PY" "$A" --clock "$BEFORE" --question Q1 || problem "the answer before the change did not run"
say ""
say "--- 3. after the source changed, past the limit: the same question, clock fixed at $AFTER (AC 4, 5)"
run "$PY" "$A" --clock "$AFTER" --question Q1 || problem "the answer after the change did not run"
say ""
say "    and a question where only a supporting item is stale (qualified, not refused):"
run "$PY" "$A" --clock "$AFTER" --question Q3 || problem "Q3 did not run"
say ""
say "--- 4. the fresh-looking item: retrieved 9:00 AM, changed at the source 9:01 AM, asked at 9:30 AM"
run "$PY" "$A" --clock "$AFTER" --question Q2 || problem "Q2 did not run"
NOW="$("$PY" - "$CTX" "$AFTER" <<'EOF'
import re, sys
from datetime import datetime
text, clock = open(sys.argv[1], encoding="utf-8").read(), datetime.strptime(sys.argv[2], "%m-%d-%Y %I:%M %p")
row = re.search(r"^\| PAY-REFUNDS \|[^\n]*\| ([^|]+) \|$", text.split("## Questions")[0], re.M)
if not row:
    print("unknown (the PAY-REFUNDS row can't be read)"); sys.exit()
got = row.group(1)
got = datetime.strptime(got, "%m-%d-%Y %I:%M %p")
rows = [l.split("|") for l in text.split("## Source changes after retrieval")[1].splitlines() if l.startswith("| PAY-REFUNDS |")]
done = sorted((datetime.strptime(r[2].strip(), "%m-%d-%Y %I:%M %p"), r[3].strip()) for r in rows)
done = [d for d in done if got < d[0] <= clock]
print(done[-1][1] if done else "the same as the local copy")
EOF
)"
Q2OUT="$("$PY" "$A" --clock "$AFTER" --question Q2 2>&1)"
if [ "$NOW" != "the same as the local copy" ] && printf '%s\n' "$Q2OUT" | grep -qx "Answer: Refunds on" \
   && printf '%s\n' "$Q2OUT" | grep -q "^What I can't know: "; then
  say "    The source at $AFTER says: $NOW. The answer above is wrong, and it says what it can't know."
else
  say "    The source at $AFTER says: $NOW."; problem "the fresh-looking case didn't happen as expected (no source change, or a different answer)"
fi

say ""
say "--- 5. the same runs again give the same bytes (AC 5: the clock is fixed)"
same=yes
for q in "$BEFORE|Q1" "$AFTER|Q1" "$AFTER|Q3" "$AFTER|Q2"; do
  clk="${q%|*}"; qid="${q#*|}"
  "$PY" "$A" --clock "$clk" --question "$qid" > "$WORK/r1" 2>&1
  "$PY" "$A" --clock "$clk" --question "$qid" > "$WORK/r2" 2>&1
  if cmp -s "$WORK/r1" "$WORK/r2"; then say "$qid at $clk: identical (sha256 $(hash16 "$WORK/r1"))"; else same=no; say "$qid at $clk: DIFFERENT"; fi
done
[ "$same" = yes ] || problem "two runs with the same clock differ"

say ""
say "--- 6. stretch: refresh only the stale items, then ask again"
run "$PY" "$A" --clock "$AFTER" --refresh "$WORK/refreshed.md" || problem "the refresh did not run"
say "\$ diff participant/context/traps/stale/context.md \$WORK/refreshed.md   (only the refreshed rows differ)"
diff "$CTX" "$WORK/refreshed.md" >> "$OUT"
run "$PY" "$A" --clock "$AFTER" --question Q1 --context "$WORK/refreshed.md" || problem "Q1 after the refresh did not run"

say ""
say "--- 7. the independent check on the real context"
run "$PY" "$C" || problem "the check fails on the real context"

say ""
say "--- 8. planted faults: each copy of the agent or context is broken one way, and the check must fail at the named check"
FAULTS=0; CAUGHT=0
plant() {  # plant <name> <file: agent|context|notes> <old> <new> <check that must fail> [all: replace every copy]
  local name="$1" which="$2" old="$3" new="$4" want="$5" every="${6:-}"
  FAULTS=$((FAULTS + 1))
  rm -rf "$WORK/repo"; mkdir -p "$WORK/repo/participant/tools" "$WORK/repo/participant/context/traps/stale"
  cp "$A" "$C" "$WORK/repo/participant/tools/"; cp "$CTX" "$NOTES" "$WORK/repo/participant/context/traps/stale/"
  local target
  case "$which" in
    agent) target="$WORK/repo/$A" ;; context) target="$WORK/repo/$CTX" ;; notes) target="$WORK/repo/$NOTES" ;;
  esac
  if ! OLD="$old" NEW="$new" EVERY="$every" "$PY" - "$target" <<'EOF'
import os, sys
p = sys.argv[1]; s = open(p).read(); old, new = os.environ["OLD"], os.environ["NEW"]
if (s.count(old) < 1) if os.environ["EVERY"] else (s.count(old) != 1):
    sys.exit(1)
open(p, "w").write(s.replace(old, new))
EOF
  then problem "planted fault '$name' could not be made (its target text changed)"; return; fi
  (cd "$WORK/repo" && "$PY" "$C") > "$WORK/fault.txt" 2>&1; local rc=$?
  if [ $rc -eq 1 ] && grep -q "^FAIL $want" "$WORK/fault.txt" && ! grep -q "CANNOT RUN\|Traceback" "$WORK/fault.txt"; then
    CAUGHT=$((CAUGHT + 1)); say "fault $FAULTS, $name: failed as it should at \"$want\""
  else
    problem "fault '$name' was not caught at \"$want\""; sed 's/^/    /' "$WORK/fault.txt" >> "$OUT"
  fi
}
plant "limits ignored (everything counts as fresh)" agent "    if age > limit:" "    if False:" "AC4"
plant "the stale owner named in a refusal" agent 'out.append(f"Answer: not given. {main}' 'out.append(f"Answer: {m['"'"'Value'"'"']}. not given. {main}' "AC4"
plant "the what-it-can't-know line dropped" agent 'out.append(f"What I can'"'"'t know: whether {main} changed' 'out.append(f"Unknowns: whether {main} changed' "The answer on the fresh-looking item says what it can't know"
plant "the computer's clock read instead of --clock" agent "    clock = when(a.clock)" "    clock = datetime.datetime.now()" "AC5"
plant "the oldest item left out" agent '        out.append(f"Oldest item used:' '        pass  # out.append(f"Oldest item used:' "Stretch: every answer names its oldest item"
plant "the refresh also rewrites fresh items" agent "        if fresh:
            kept.append(i)
            continue" "        if False:
            continue" "Stretch: a refresh limited to the stale items"
plant "the agent peeks at the source when answering" agent '    _, limits, items, questions, _ = read(path)' '    _, limits, items, questions, ch = read(path, with_source=True)
    for item, at, new in sorted(ch):
        items[item] = dict(items[item], Value=new)' "Answer Q1 at 01-04-2027 9:30 AM (before)"
plant "the limit itself counted as stale (> became >=)" agent "    if age > limit:" "    if age >= limit:" "Rule: exactly at its limit counts as fresh"
plant "the computer's clock read quietly when --clock is left out" agent '    p.add_argument("--clock", required=True, help='"'"'fixed clock, e.g. "01-13-2027 9:30 AM"'"'"')' '    p.add_argument("--clock", default=__import__("time").strftime("%m-%d-%Y %I:%M %p", __import__("time").localtime(__import__("time").time_ns() // 10**9)))' "AC5"
plant "a refresh that brings back a change older than the retrieval" agent "at <= clock and (got is None or at > got)]" "at <= clock]" "Rule: a refresh ignores source changes at or before the retrieval"
plant "a refresh that takes the earliest source change, not the latest" agent "new = max(latest)[1]" "new = min(latest)[1]" "Rule: a refresh takes the source's latest change"
plant "an unreadable --clock quietly replaced by the computer's clock" agent "    clock = when(a.clock)
" "    import time as _t
    clock = when(a.clock) or when(_t.strftime('%m-%d-%Y %I:%M %p'))
" "AC5"
plant "a retrieval time made unreadable" context "| PAY-CHANNEL | Payments | Escalation channel | #payments-escalations | 01-04-2027 9:00 AM |" "| PAY-CHANNEL | Payments | Escalation channel | #payments-escalations | unknown |" "AC1"
plant "the notes without the fresh-looking case" notes "PAY-REFUNDS" "the refunds item" "AC6" all
say "planted faults: $CAUGHT of $FAULTS caught"

say ""
say "--- 9. unusable input is refused: exit 2, nothing answered or written"
REFUSED=0
refuse() {  # refuse <name> <args...>
  local name="$1"; shift
  local target="" prev="" arg existed=no
  for arg in "$@"; do [ "$prev" = "--refresh" ] && target="$arg"; prev="$arg"; done
  [ -n "$target" ] && [ -e "$target" ] && existed=yes
  "$PY" "$A" "$@" > "$WORK/ref.out" 2> "$WORK/ref.err"; local rc=$?
  local wrote=no
  [ -n "$target" ] && [ $existed = no ] && [ -e "$target" ] && wrote=yes
  if [ $rc -eq 2 ] && [ ! -s "$WORK/ref.out" ] && [ $wrote = no ]; then
    REFUSED=$((REFUSED + 1)); say "$name: exit 2, $(sed "s#$WORK#\$WORK#g" "$WORK/ref.err")"
  else problem "$name was not refused (exit $rc)"; fi
}
refuse "a clock that can't be read" --clock "13-01-2027 9:30" --question Q1
refuse "a question that doesn't exist" --clock "$AFTER" --question Q9
sed 's/^| SHIP-OWNER | Shipping | Owner | Fulfillment team (Omar B.) |/| PAY-OWNER | Payments | Owner | Fulfillment team (Omar B.) |/' "$CTX" > "$WORK/dup.md"
refuse "an item listed twice (the context contradicts itself)" --clock "$AFTER" --question Q1 --context "$WORK/dup.md"
sed 's/| 1 hour |/| an hour |/' "$CTX" > "$WORK/limit.md"
refuse "a limit that can't be read" --clock "$AFTER" --refresh "$WORK/never.md" --context "$WORK/limit.md"
sed 's/^| Q3 | Where/| Q2 | Where/' "$CTX" > "$WORK/dupq.md"
refuse "a question listed twice" --clock "$AFTER" --question Q2 --context "$WORK/dupq.md"
sed 's/| #payments-escalations |/|  |/' "$CTX" > "$WORK/blank.md"
refuse "an item with an empty value" --clock "$AFTER" --question Q3 --context "$WORK/blank.md"
refuse "a refresh into a folder that doesn't exist" --clock "$AFTER" --refresh "$WORK/no-such-folder/never.md"
cp "$CTX" "$WORK/self.md"
refuse "a refresh written over the context it reads" --clock "$AFTER" --refresh "$WORK/self.md" --context "$WORK/self.md"
cmp -s "$CTX" "$WORK/self.md" || problem "the refused refresh changed its input"
sed 's/^| Refund status | 1 hour |/| Owner | 1 hour |/' "$CTX" > "$WORK/duplimit.md"
refuse "a field with two limits" --clock "$AFTER" --question Q1 --context "$WORK/duplimit.md"
sed 's/^| Q3 | \(.*\) | PAY-CHANNEL | PAY-OWNER |$/| Q3 | \1 | PAY-CHANNEL | PAY-CHANNEL |/' "$CTX" > "$WORK/twice.md"
refuse "a question that lists the same item twice" --clock "$AFTER" --question Q3 --context "$WORK/twice.md"
sed 's/^| Q2 | \(.*\) | PAY-REFUNDS | none |$/| Q2 | \1 | PAY-REFUNDZ | none |/' "$CTX" > "$WORK/noitem.md"
refuse "a question that names an item not in the context" --clock "$AFTER" --question Q2 --context "$WORK/noitem.md"
sed 's/^| PAY-REFUNDS | 01-13-2027 9:01 AM |/| PAY-REFUNDZ | 01-13-2027 9:01 AM |/' "$CTX" > "$WORK/srcitem.md"
refuse "a source change for an item that doesn't exist" --clock "$AFTER" --refresh "$WORK/srcitem-out.md" --context "$WORK/srcitem.md"
sed 's/^| Item | Service | Field | Value | Retrieved at |$/| Item | Service | Field | Value | Fetched at |/' "$CTX" > "$WORK/header.md"
refuse "a table with the wrong columns" --clock "$AFTER" --question Q1 --context "$WORK/header.md"
sed 's/^| PAY-OWNER | Payments | Owner | Payments Core team (Ravi M.) |/| PAY-OWNER | Payments | Owner | Payments Core | Ravi M. |/' "$CTX" > "$WORK/cells.md"
refuse "a row with too many cells (a | inside a value)" --clock "$AFTER" --question Q1 --context "$WORK/cells.md"
{ cat "$CTX"; printf '\n## Questions\n\n| Question | Text | Answer item | Supporting items |\n|---|---|---|---|\n| Q4 | x | PAY-OWNER | none |\n'; } > "$WORK/dupsec.md"
refuse "a section that appears twice" --clock "$AFTER" --question Q1 --context "$WORK/dupsec.md"
sed 's/^| PAY-REFUNDS | 01-13-2027 9:01 AM |/| PAY-REFUNDS | soon after 9 |/' "$CTX" > "$WORK/srctime.md"
refuse "a source change with an unreadable time" --clock "$AFTER" --refresh "$WORK/srctime-out.md" --context "$WORK/srctime.md"
sed 's/^| Refund status | 1 hour |/| Refund status | 0 days |/' "$CTX" > "$WORK/zero.md"
refuse "a limit of zero" --clock "$AFTER" --question Q2 --context "$WORK/zero.md"
sed 's/^| SRCH-OWNER |/\n| Item | Service | Field | Value | Retrieved at |\n|---|---|---|---|---|\n| SRCH-OWNER |/' "$CTX" > "$WORK/split.md"
refuse "a table split in two (its header repeated)" --clock "$AFTER" --refresh "$WORK/split-out.md" --context "$WORK/split.md"
say "unusable inputs refused: $REFUSED of 18"

say ""
say "--- 10. the real context is unchanged by these runs"
if cmp -s "$CTX" "$WORK/context-before.md"; then say "context.md unchanged (sha256 $(hash16 "$CTX"))"; else problem "context.md was changed by the run"; fi
"$PY" "$C" > "$WORK/final.txt" 2>&1 && say "the check still passes: $(tail -1 "$WORK/final.txt")" || problem "the check no longer passes"

"$PY" - "$OUT" "$WORK" <<'EOF'
import sys
p, work = sys.argv[1], sys.argv[2]
s = open(p).read().replace(work, "$WORK")
open(p, "w").write(s)
EOF
grep -q "/Users/\|/home/\|/private/\|/tmp/\|/var/\|/usr/\|/opt/" "$OUT" && problem "the log contains a local path"
say ""
if [ $PROBLEMS -eq 0 ] && [ $CAUGHT -eq $FAULTS ] && [ $REFUSED -eq 18 ]; then
  say "OVERALL: PASS (answered before the change; refused and qualified after it, naming the stale items; the fresh-looking item answered wrongly with what it can't know; fixed clock, two runs identical; refresh limited to stale items; check passes; $CAUGHT of $FAULTS planted faults caught; $REFUSED unusable inputs refused)"
  exit 0
fi
say "OVERALL: FAIL ($PROBLEMS problems)"
exit 1
