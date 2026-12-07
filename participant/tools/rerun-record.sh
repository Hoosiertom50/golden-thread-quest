#!/bin/bash
# The base-camp-safe-rerun quest: records the runs the quest asks for, into
#   participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/first-run.txt       empty tracker, then 10 created
#   participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/second-run.txt      the same input: 10 skipped, nothing written
#   participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/changed-input.txt   ST-004's title and description changed: 1 updated in place, 9 skipped
#   participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/interrupted-run.txt stretch: stopped after 7, rerun finishes 8-10
#   participant/evidence/base-camp-safe-rerun/base-attempt-006/logs/collision.txt       stretch: two stories share an id: refused
# Run it from the repository root. The fake tracker (local-data/fake-rerun-tracker/) is emptied once,
# at the start of the first run, and never between runs: the second run sees what the first one left.
# The interrupted run uses a second fake tracker ("cut"), emptied at the start of its own log, so the
# main one is never touched by it. The stories are synthetic (a sample café app), so showing the one
# changed story's lines is safe. Two-second pauses before each run after the first make each run's time visibly different.
set -u
DIR=participant/evidence/base-camp-safe-rerun/base-attempt-006/logs
T=participant/tools/rerun-sync.py
IN=participant/context/rerun
PY=.venv/bin/python
FIRST=$DIR/first-run.txt; SECOND=$DIR/second-run.txt; CHANGED=$DIR/changed-input.txt
CUT=$DIR/interrupted-run.txt; COLL=$DIR/collision.txt

[ -f "$T" ] && [ -d "$DIR" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
for f in "$FIRST" "$SECOND" "$CHANGED" "$CUT" "$COLL"; do
  [ ! -e "$f" ] || head -1 "$f" | grep -q '^base-camp-safe-rerun: ' || { echo "$f exists and isn't a log this script wrote; refusing."; exit 2; }
done

stop() { echo "STOPPED: $2"; echo "STOPPED: $2" >> "$1"; exit 1; }
start_log() { { echo "base-camp-safe-rerun: $2, recorded by participant/tools/rerun-record.sh"; echo; } > "$1"; }
run() { local log=$1; shift; echo "\$ $PY $T $*" | tee -a "$log"; "$PY" "$T" "$@" 2>&1 | tee -a "$log"; code=${PIPESTATUS[0]}; echo | tee -a "$log"; }
last() { grep '^RESULT: ' "$1" | tail -1; }

start_log "$FIRST" "the first run, starting from an empty fake tracker"
run "$FIRST" reset
echo "The fake tracker is emptied here, once, before the first run only. second-run.txt and changed-input.txt" | tee -a "$FIRST"
echo "have no reset: each starts from the tracker file the run before it left (compare the file SHA-256 lines)." | tee -a "$FIRST"
echo | tee -a "$FIRST"
run "$FIRST" run "$IN/stories.yaml"
[ "$code" = 0 ] && last "$FIRST" | grep -qE '^RESULT: created 10, updated 0, skipped 0, of 10 stories; ' || stop "$FIRST" "the first run didn't create all 10"
RESULT1=$(last "$FIRST" | sed -E 's/.*tracker result ([0-9a-f]{12})$/\1/')
run "$FIRST" show
echo "RUN COMPLETE" >> "$FIRST"

sleep 2
start_log "$SECOND" "the second run on the same input (the tracker as the first run left it)"
run "$SECOND" run "$IN/stories.yaml"
[ "$code" = 0 ] && last "$SECOND" | grep -qxE "RESULT: created 0, updated 0, skipped 10, of 10 stories; tracker result $RESULT1" \
  || stop "$SECOND" "the second run didn't skip all 10 with the same result"
grep -q "(the same as before: the file wasn't touched)" "$SECOND" || stop "$SECOND" "the tracker file changed"
echo "Same result as the first run: tracker result $RESULT1 both times." | tee -a "$SECOND"
echo "RUN COMPLETE" >> "$SECOND"

sleep 2
start_log "$CHANGED" "one story changed (ST-004's title and description), in a file with another name"
echo "The title and description lines that differ from stories.yaml (< before, > now); only ST-004's changed:" | tee -a "$CHANGED"
diff "$IN/stories.yaml" "$IN/stories-changed.yaml" | grep -E '^[<>] +(title|description):' | tee -a "$CHANGED"
echo | tee -a "$CHANGED"
run "$CHANGED" run "$IN/stories-changed.yaml"
[ "$code" = 0 ] && last "$CHANGED" | grep -qE '^RESULT: created 0, updated 1, skipped 9, of 10 stories; ' || stop "$CHANGED" "not exactly one update"
grep -qE '^ 4\. UPDATED ST-004 \(FT-4\) in place: title, description changed; version 1 -> 2$' "$CHANGED" || stop "$CHANGED" "ST-004 wasn't updated in place"
run "$CHANGED" show
echo "RUN COMPLETE" >> "$CHANGED"

sleep 2
start_log "$CUT" "stretch goal: a run stopped after story 7 of 10, then run again (second fake tracker, 'cut')"
run "$CUT" reset --tracker cut
run "$CUT" run "$IN/stories.yaml" --tracker cut --stop-after 7
[ "$code" = 3 ] && last "$CUT" | grep -qxF "RESULT: stopped after 7 of 10; created 7, updated 0, skipped 0" || stop "$CUT" "the run didn't stop after 7"
sleep 2
run "$CUT" run "$IN/stories.yaml" --tracker cut
[ "$code" = 0 ] && last "$CUT" | grep -qxE "RESULT: created 3, updated 0, skipped 7, of 10 stories; tracker result $RESULT1" \
  || stop "$CUT" "the rerun didn't finish 8-10 with the first run's result"
echo "Same result as the uninterrupted first run: tracker result $RESULT1 (first-run.txt)." | tee -a "$CUT"
echo "RUN COMPLETE" >> "$CUT"

sleep 2
start_log "$COLL" "stretch goal: two stories share an id (story 9 was given ST-003)"
run "$COLL" run "$IN/stories-collision.yaml"
[ "$code" = 1 ] && last "$COLL" | grep -qxF "RESULT: refused; nothing written (created 0, updated 0, skipped 0)" || stop "$COLL" "the collision wasn't refused"
grep -q "(unchanged: nothing was written)" "$COLL" || stop "$COLL" "the tracker changed"
echo "RUN COMPLETE" >> "$COLL"

echo; echo "Done. Saved: $FIRST, $SECOND, $CHANGED, $CUT and $COLL"
