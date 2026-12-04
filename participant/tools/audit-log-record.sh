#!/bin/bash
# The base-camp-audit-log quest: records the sample log and the append-only check, into
#   participant/context/audit-log-all-events.md (+ .latest.json)   the log the workflow writes
#   participant/evidence/base-camp-audit-log/base-attempt-005/logs/workflow-run.txt
#   participant/evidence/base-camp-audit-log/base-attempt-005/logs/append-only.txt
#   participant/evidence/base-camp-audit-log/base-attempt-005/logs/declined-run.md (+ .latest.json)
# Run from the repository root, at a terminal: the workflow shows two confirmation codes and a person
# types each one. Then a short practice run shows one more code, and the person presses Enter to
# decline it, so the evidence holds a declined send too. Nothing real is touched: the Jira is a fake started inside the run on 127.0.0.1 with
# made-up data, and no credential is used.
#
# The log is append-only, so this script never replaces it: if it already exists the script stops.
# Each step stops the run unless it prints the expected whole line, so a saved log can't claim a
# result the run didn't show.
set -u
DIR=participant/evidence/base-camp-audit-log/base-attempt-005/logs
LOG=participant/context/audit-log-all-events.md
LATEST=participant/context/audit-log-all-events.latest.json
RUN=$DIR/workflow-run.txt
PRACTICE=$DIR/declined-run.md
PRACTICE_LATEST=$DIR/declined-run.latest.json
PROOF=$DIR/append-only.txt
PY=.venv/bin/python
A=participant/tools/audit-log.py
D=participant/tools/audit-log-demo.py
[ -f "$A" ] && [ -f "$D" ] && [ -d "$DIR" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
here=$(pwd -P)
for d in "$DIR" participant/context; do
  [ "$(cd "$d" 2>/dev/null && pwd -P)" = "$here/$d" ] || { echo "$d is missing or reached through a link; refusing."; exit 2; }
done
for f in "$LOG" "$LATEST" "$PRACTICE" "$PRACTICE_LATEST"; do
  if [ -e "$f" ] || [ -L "$f" ]; then
    echo "$f already exists. The logs are append-only, so this script will not replace them. To record"
    echo "again before hand-in, delete $LOG, $LATEST, $PRACTICE and $PRACTICE_LATEST yourself, then run again."
    exit 2
  fi
done
for f in "$RUN" "$PROOF"; do   # replaced only if it is a log this script wrote (never other evidence)
  if [ -e "$f" ] || [ -L "$f" ]; then
    "$PY" -c 'import os, stat, sys
i = os.lstat(sys.argv[1]); sys.exit(0 if stat.S_ISREG(i.st_mode) and i.st_nlink == 1 else 1)' "$f" \
      || { echo "$f isn't an ordinary file with one name; refusing."; exit 2; }
    case "$(head -c 21 "$f")" in
      "base-camp-audit-log: ") ;;
      *) [ -s "$f" ] && { echo "$f already exists and isn't a log this script wrote; refusing."; exit 2; } ;;
    esac
  fi
done
[ -t 0 ] || { echo "Run this at a terminal: the confirmation codes must be typed by a person."; exit 2; }
[ -z "${CLAUDECODE:-}" ] || { echo "An agent is running this. Only a person may record it: run it in your own terminal."; exit 2; }

nowrite() {   # an evidence file that can't be written must never end in "Done. Saved"
  echo "STOPPED: $1 could not be written (check the disk and its permissions). The evidence is not complete."
  exit 1
}
stop() {
  echo "STOPPED: $2"
  if echo "STOPPED: $2" >> "$1"; then
    echo "The evidence logs now hold this stopped run, not a finished one."
  else
    echo "$1 could not be written either, so it does not show this stop."
  fi
  if [ -e "$LOG" ] || [ -e "$PRACTICE" ]; then
    echo "To try again, delete $LOG, $LATEST, $PRACTICE and $PRACTICE_LATEST yourself (before hand-in only), then run this again."
  fi
  exit 1
}
INTERRUPTED=
trap 'INTERRUPTED=1' INT   # Ctrl-C stops the workflow (which logs it); this script then stops at the next step
halt() { [ -z "$INTERRUPTED" ] || stop "$1" "stopped with Ctrl-C"; }
head_lines() {
  echo "base-camp-audit-log: $1, recorded by participant/tools/audit-log-record.sh"
  echo "Tools (SHA-256, first 12): audit-log.py $(shasum -a 256 "$A" | cut -c1-12), audit-log-demo.py $(shasum -a 256 "$D" | cut -c1-12)"
  echo
}

: > "$PROOF" || nowrite "$PROOF"   # an earlier run's proof is about an earlier log; clear it before anything else
: > "$RUN" || nowrite "$RUN"
head_lines "the simulated Jira workflow that writes the sample log" >> "$RUN" || nowrite "$RUN"
{ echo "(The codes the person typed are not echoed in this file; each confirmed entry in the log records the code.)"
  echo; } >> "$RUN" || nowrite "$RUN"
# tee ignores Ctrl-C, so the saved output keeps every line the workflow printed while it stops.
PYTHONUNBUFFERED=1 "$PY" "$D" 2>&1 | (trap '' INT; exec tee -a "$RUN")
codes=("${PIPESTATUS[@]}"); code=${codes[0]}
[ "${codes[1]}" = 0 ] || nowrite "$RUN"
halt "$RUN"
[ "$code" = 0 ] || stop "$RUN" "the workflow didn't complete (exit $code)"
grep -qx "RUN COMPLETE. Check the log with: .venv/bin/python participant/tools/audit-log.py check $LOG" "$RUN" \
  || stop "$RUN" "the workflow didn't report RUN COMPLETE"
for kind in read preview write failure recovery; do
  grep -q "^   \[log entry [0-9]*: $kind\] " "$RUN" || stop "$RUN" "no $kind entry was written"
done

echo
echo "Now a short practice run that declines a send: when it asks for the code, just press Enter."
{ echo; echo "== Practice run: the person declines the send (log: $PRACTICE)"; } >> "$RUN" || nowrite "$RUN"
PYTHONUNBUFFERED=1 "$PY" "$D" --log "$PRACTICE" 2>&1 | (trap '' INT; exec tee -a "$RUN")
codes=("${PIPESTATUS[@]}"); code=${codes[0]}
[ "${codes[1]}" = 0 ] || nowrite "$RUN"
halt "$RUN"
[ "$code" = 1 ] || stop "$RUN" "the practice run should stop at the declined send (exit $code)"
grep -q '"action":"failure".*"confirmed":"no, ' "$PRACTICE" || stop "$RUN" "the practice run didn't log a declined send"
! grep -q '"action":"write"' "$PRACTICE" || stop "$RUN" "the practice run created a story (a code was typed); it must be declined (press Enter)"
grep -q '^    {"n":3,[^}]*"action":"failure".*"confirmed":"no, ' "$PRACTICE" \
  || stop "$RUN" "the practice run's third entry must be the declined send"
out=$("$PY" "$A" check "$PRACTICE" 2>&1); code=$?
halt "$RUN"
printf '%s\n' "$out" | tee -a "$RUN"
[ "${PIPESTATUS[1]}" = 0 ] || nowrite "$RUN"
[ "$code" = 0 ] || stop "$RUN" "the practice log doesn't check clean"

echo
: > "$PROOF" || nowrite "$PROOF"
head_lines "the append-only check on $LOG" >> "$PROOF" || nowrite "$PROOF"
out=$("$PY" "$A" prove-append-only "$LOG" 2>&1); code=$?
halt "$PROOF"
printf '%s\n' "$out" | tee -a "$PROOF"
[ "${PIPESTATUS[1]}" = 0 ] || nowrite "$PROOF"
[ "$code" = 0 ] || stop "$PROOF" "the append-only check failed (exit $code)"
printf '%s\n' "$out" | grep -qx "RESULT: every one of these tamperings was caught or refused except the stated limit (step 6, caught in step 7), and the log is unchanged" \
  || stop "$PROOF" "the append-only check didn't report its result"
# Read the saved files back: "Done" means the files on disk hold the result, not just the screen.
grep -qx "RUN COMPLETE. Check the log with: .venv/bin/python participant/tools/audit-log.py check $LOG" "$RUN" \
  && grep -qx "RESULT: every one of these tamperings was caught or refused except the stated limit (step 6, caught in step 7), and the log is unchanged" "$PROOF" \
  || { echo "STOPPED: the saved evidence files don't hold the results shown above. The evidence is not complete."; exit 1; }
echo
echo "Done. Saved: $LOG, $RUN, $PRACTICE and $PROOF"
