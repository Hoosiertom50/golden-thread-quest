#!/bin/bash
# Records the evidence for the jira-idempotent-create quest, in Tom's terminal, against the real Jira sandbox.
# Run from the repository root with GTQ_JIRA_SITE, GTQ_JIRA_EMAIL, GTQ_JIRA_TOKEN and GTQ_JIRA_WRITE_TOKEN loaded:
#
#   bash participant/tools/idempotent-record.sh jira-attempt-009
#
# Decided by Tom Carter; built with Claude (Claude Code), 12-08-2026. It creates two stories in KAN:
#   DR-001: created with a pause right after Jira answers "created"; this script kill -9s it there, before
#           anything is recorded; the reruns find it by its key label (interrupted-run.txt).
#   DR-002: four refusals with nothing sent, then the approved create (confirmation.txt); a second run that
#           sends nothing (rerun.txt); then you change its title in Jira by hand and a third run still
#           finds it by its key and reports the difference (rerun.txt, stretch goal).
# The script types nothing for you: you type each code yourself. It never deletes a pending note or result.
set -u
ATTEMPT="${1:-}"
[[ "$ATTEMPT" =~ ^jira-attempt-[0-9]{3}$ ]] || { echo "usage: bash participant/tools/idempotent-record.sh jira-attempt-NNN"; exit 2; }
[ -n "${CLAUDECODE:-}" ] && { echo "Refused: run this in your own terminal, not from an agent."; exit 2; }
[ -t 0 ] || { echo "Refused: run this at a terminal (you type the codes)."; exit 2; }
cd "$(dirname "$0")/../.." || exit 2
PY=.venv/bin/python; TOOL=participant/tools/idempotent-create.py
D=participant/context/jira/idempotent/drafts
LOGS="participant/evidence/jira-idempotent-create/$ATTEMPT/logs"
RESULT=participant/context/jira/results/idempotent-create.md
STATE=participant/context/jira/idempotent/state
for f in "$LOGS/preview.txt" "$LOGS/confirmation.txt" "$LOGS/interrupted-run.txt" "$LOGS/rerun.txt" "$RESULT"; do
  [ -e "$f" ] && { echo "Refused: $f already exists. This script records a fresh run only; look at it first."; exit 2; }
done
ls "$STATE"/*.pending.json >/dev/null 2>&1 && { echo "Refused: a pending note is in $STATE; look at it first."; exit 2; }
for d in DR-001 DR-002; do
  ls "$STATE/$d".* >/dev/null 2>&1 && { echo "Refused: $STATE already holds $d files from an earlier run; look at them first."; exit 2; }
done
mkdir -p "$LOGS"
for f in preview confirmation interrupted-run rerun; do
  printf 'NOT COMPLETE: idempotent-record.sh stopped before finishing this log.\n' > "$LOGS/$f.txt"
done
for f in preview confirmation interrupted-run rerun; do : > "$LOGS/$f.txt.part"; done
WATCH=""; DONE=""
cleanup() {
  [ -n "$WATCH" ] && kill "$WATCH" 2>/dev/null
  [ -n "$DONE" ] && return
  for f in "$LOGS"/*.part; do [ -s "$f" ] && mv "$f" "${f%.part}.incomplete" || rm -f "$f"; done
  echo "The recording stopped before the end. What it had written is kept in $LOGS/*.incomplete."
  echo "Stories already created stay in Jira; the result record and any pending note stay as they are."
  echo "Don't rerun this script on the same attempt: ask Claude what to do next."
}
trap cleanup EXIT
trap 'exit 130' INT TERM

tell() { printf '\n>>> %s\n' "$*" > /dev/tty; }                     # instructions: on screen only
head_() { printf '%s\n' "$*" >> "$LOGS/$LOG.txt.part"; }            # a line in the log
failed() { echo "$1 didn't finish cleanly (see the exit status above); stopping. The log is kept as incomplete."; exit 2; }
run() {                                                              # one run of the tool, shown and logged
  head_ ""; head_ "\$ .venv/bin/python $TOOL $*"
  "$PY" "$TOOL" "$@" 2>&1 | tee -a "$LOGS/$LOG.txt.part"
  local rc=${PIPESTATUS[0]}; head_ "(exit status $rc)"; return $rc
}
code_of() { grep -o 'CONFIRMATION CODE: [0-9a-f]\{8\}' "$LOGS/$LOG.txt.part" | tail -1 | cut -c20-; }
finish() { mv "$LOGS/$1.txt.part" "$LOGS/$1.txt"; }
refused() {   # the run just logged must be a refusal (exit 1), for the expected reason, with nothing sent
  local rc=$1 why=$2 tail_
  tail_=$(tail -n 4 "$LOGS/$LOG.txt.part")
  if [ "$rc" != 1 ] || ! printf '%s' "$tail_" | grep -q "$why" || ! printf '%s' "$tail_" | grep -q 'RESULT: refused; nothing sent'; then
    echo "That wasn't the expected refusal ($why); stopping so the evidence isn't spoiled."; exit 2
  fi
}
started() { head_ "Recorded by participant/tools/idempotent-record.sh in Tom Carter's terminal, $(date '+%m-%d-%Y %I:%M:%S %p (UTC%z)' | sed 's/ 0\([0-9]:\)/ \1/; s/\(UTC[-+][0-9][0-9]\)\([0-9][0-9]\)/\1:\2/')."; }

# ---------------------------------------------------------------- preview.txt
LOG=preview; started
head_ "The preview of DR-002: stops at the preview, GET requests only, Jira unchanged."
run preview "$D/DR-002.md" || { echo "preview failed; stopping"; exit 2; }
finish preview

# ---------------------------------------------------------------- confirmation.txt, part 1
LOG=confirmation; started
head_ "Four refusals with nothing sent, then the approved create. Every create runs in this terminal,"
head_ "where the person types the code; the prompt and what is typed go to the screen, not this log."
run preview "$D/DR-002.md" >/dev/null || exit 2
T0=$(date +%s)   # just after the preview's own time, so waiting 310 s from here is always past the 5 minutes
head_ ""; head_ "== Refusal 1 of 4: no confirmation (Enter pressed, nothing typed)"
tell "Refusal 1: at the next prompt, press Enter ONLY. Do NOT type the code here (that would create DR-002 now)."
run create "$D/DR-002.md"; refused $? "no confirmation"
head_ ""; head_ "== Refusal 2 of 4: a change that differs from the preview (DR-002-changed.md: same draft id, new description)"
run create "$D/DR-002-changed.md"; refused $? "differs from the one previewed"
head_ ""; head_ "== Refusal 3 of 4: a project not on the sandbox allowlist (DR-090-demo.md: project DEMO)"
run create "$D/DR-090-demo.md"; refused $? "isn't on it"

# ---------------------------------------------------------------- interrupted-run.txt (during the 5-minute wait)
LOG=interrupted-run; started
head_ "DR-001: created, then killed with kill -9 right after Jira answered 'created' and before anything was"
head_ "recorded (the tool's --pause-at after-create). Then the reruns: they search for the key label first."
run preview "$D/DR-001.md" || exit 2
C=$(code_of)
tell "Interrupted create: type the code $C at the prompt. The run will pause after Jira creates the story and be killed."
WATCHED="$LOGS/$LOG.txt.part"
( while :; do   # until the paused create is found; stopped as soon as the create run returns
    pid=$(grep -o 'PAUSED after-create (pid [0-9]*)' "$WATCHED" | grep -o '[0-9]*' | tail -1)
    if [ -n "$pid" ] && ps -p "$pid" -o command= | grep -q 'idempotent-create.py create'; then
      printf 'kill -9 %s (the paused create, checked with ps to be idempotent-create.py) at %s\n' "$pid" "$(date '+%I:%M:%S %p' | sed 's/^0//')" >> "$WATCHED"
      kill -9 "$pid"; exit 0
    fi
    sleep 0.2
  done ) &
WATCH=$!
run create "$D/DR-001.md" --pause-at after-create; RC=$?
kill "$WATCH" 2>/dev/null; wait "$WATCH" 2>/dev/null; WATCH=""
[ "$RC" = 137 ] || { echo "The create wasn't killed at the pause (exit $RC); stopping. Look before rerunning."; exit 2; }
head_ ""; head_ "Left behind by the kill (DR-001's local files):"
ls -1 "$STATE" | grep '^DR-001\.' | sed 's/^/  /' >> "$LOGS/$LOG.txt.part"
[ -e "$RESULT" ] && head_ "  $RESULT exists" || head_ "  $RESULT does not exist: the key was never recorded"
for n in 1 2 3; do
  head_ ""; head_ "== Rerun $n after the interruption"
  run create "$D/DR-001.md"; rc=$?
  [ $rc = 0 ] && break
  [ $n = 3 ] && { echo "Still not found after 3 reruns; look for the label gtq-key-DR-001 in Jira by hand."; exit 2; }
  tell "Not found yet (Jira's search can lag); waiting 60 s before rerun $((n + 1))."; sleep 60
done
head_ ""; head_ "== One more run: DR-001 is recorded now, so it is read back and its key checked; nothing is sent"
run create "$D/DR-001.md" || failed "that run"
finish interrupted-run

# ---------------------------------------------------------------- confirmation.txt, part 2
LOG=confirmation
LEFT=$(( T0 + 310 - $(date +%s) ))
if [ "$LEFT" -gt 0 ]; then tell "Waiting $LEFT s so the DR-002 preview is more than 5 minutes old."; sleep "$LEFT"; fi
head_ ""; head_ "(While this log waited out the 5 minutes, interrupted-run.txt created DR-001 as the next KAN story, so the"
head_ " snapshots below count one more item. The search for gtq-key-DR-002 still finds none.)"
head_ ""; head_ "== Refusal 4 of 4: a preview older than the stated limit (5 minutes)"
tell "Refusal 4: the preview has expired. If a prompt appears, press Enter."
run create "$D/DR-002.md"; refused $? "the preview expired"
head_ ""; head_ "== The approved run: a new preview, then the create with its code typed in this terminal"
run preview "$D/DR-002.md" || exit 2
C=$(code_of)
tell "Approved create: type the code $C at the prompt."
run create "$D/DR-002.md" || { echo "The approved create didn't finish; look at the output."; exit 2; }
finish confirmation

# ---------------------------------------------------------------- rerun.txt
LOG=rerun; started
head_ "The approved workflow run again for DR-002 (and DR-001): no duplicate, nothing sent."
run create "$D/DR-002.md" || failed "that run"
run create "$D/DR-001.md" || failed "that run"
KEY=$(grep -o '| DR-002 | gtq-key-DR-002 | [A-Z0-9_]*-[0-9]* ' "$RESULT" | awk '{print $6}')
head_ ""; head_ "== Stretch: the title of $KEY changed by hand in Jira, then the workflow run again"
tell "In your browser, open $KEY in Jira and change its title (add ' (edited)' to the end). Leave the labels alone. Press Enter here when saved."
read -r _ < /dev/tty
head_ "(Tom pressed Enter after changing $KEY's title in the Jira browser, at $(date '+%I:%M:%S %p' | sed 's/^0//').)"
run create "$D/DR-002.md" || failed "that run"
if ! tail -n 4 "$LOGS/$LOG.txt.part" | grep -q 'differs: summary'; then
  tell "That run still shows the old title (the edit wasn't saved yet?). Check $KEY in Jira, then press Enter to run once more."
  read -r _ < /dev/tty
  head_ ""; head_ "(The run above still saw the old title; run once more after Tom checked the edit was saved.)"
  run create "$D/DR-002.md" || failed "that run"
  tail -n 4 "$LOGS/$LOG.txt.part" | grep -q 'differs: summary' || head_ "(The title change still isn't seen: the stretch goal is not shown by this log.)"
fi
finish rerun; DONE=1
tell "Done: logs are in $LOGS. Compare the KAN board: exactly two new stories ($KEY and DR-001's)."
