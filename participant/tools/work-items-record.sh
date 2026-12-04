#!/bin/bash
# The ba-extract-work-items quest: records the extraction check and its proof into
#   participant/evidence/ba-extract-work-items/ba-attempt-006/logs/extraction-run.txt
# Run from the repository root. Read-only: it reads the items file and the transcript, writes only
# the log above, and touches no tracker or network. Paths are shown relative to the repository, so
# the log holds no home folder.
set -u
LOG=participant/evidence/ba-extract-work-items/ba-attempt-006/logs/extraction-run.txt
PY=.venv/bin/python
C=participant/tools/check-work-items.py
[ -f "$C" ] && [ -d "$(dirname "$LOG")" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
if [ -e "$LOG" ] && [ "$(head -c 22 "$LOG")" != "ba-extract-work-items:" ]; then
  echo "$LOG already exists and isn't a log this script wrote; refusing."; exit 2
fi
{
  echo "ba-extract-work-items: the extraction check and its proof, recorded by participant/tools/work-items-record.sh"
  echo "Recorded $(date '+%m-%d-%Y %I:%M:%S %p') local"
  echo "Files (SHA-256, first 12): check-work-items.py $(shasum -a 256 "$C" | cut -c1-12)," \
       "extraction-rules.md $(shasum -a 256 participant/context/extraction-rules.md | cut -c1-12)," \
       "sample-meeting.work-items.md $(shasum -a 256 participant/context/transcripts/sample-meeting.work-items.md | cut -c1-12)"
  echo
  echo "== 1. \$ $PY $C check"
} > "$LOG" || { echo "STOPPED: $LOG could not be written."; exit 1; }
"$PY" "$C" check >> "$LOG" 2>&1; check=$?
{ echo "(exit $check)"; echo; echo "== 2. \$ $PY $C prove"; } >> "$LOG"
"$PY" "$C" prove >> "$LOG" 2>&1; prove=$?
echo "(exit $prove)" >> "$LOG"
if grep -qF "$HOME" "$LOG"; then rm -f "$LOG"; echo "STOPPED: the output held the home folder path, so the log was deleted."; exit 1; fi
cat "$LOG"
[ "$check" = 0 ] && [ "$prove" = 0 ] || { echo "STOPPED: check exit $check, prove exit $prove"; exit 1; }
echo
echo "Done. Saved: $LOG"
