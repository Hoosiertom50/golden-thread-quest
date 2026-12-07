#!/bin/bash
# Records the evidence for base-camp-interruption-recovery. Run from the repository root:
#   bash participant/tools/pages-record.sh
# Writes, under participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs/:
#   interrupted.txt   a run killed (kill -9) after story 5's temporary file was written, before its rename,
#                     then a listing: no temporary or partial file under a final name
#   resumed.txt       the resumed run (which stories it skipped, which it completed), then an uninterrupted
#                     run into a separate folder, and the two result checksums compared
#   three-points.txt  stretch: killed before a write, before a rename and before a progress record; each resumes
#   replaced.txt      an existing complete page being replaced (its story changed) is killed before the rename:
#                     the old complete page stays under the final name; the resume writes the new one
#   lock.txt          stretch: a second run while one is going is refused
# Every kill is of this script's own story-pages run (its own process id, $!), never anything else. The
# stories are the synthetic ones from the safe-rerun quest, and the tool prints keys only.
set -u
DIR=participant/evidence/base-camp-interruption-recovery/base-attempt-007/logs
IN=participant/context/rerun/stories.yaml
PY=.venv/bin/python
T=participant/tools/story-pages.py
CHG=participant/context/rerun/stories-changed.yaml
INT="$DIR/interrupted.txt"; RES="$DIR/resumed.txt"; PTS="$DIR/three-points.txt"; LCK="$DIR/lock.txt"; REP="$DIR/replaced.txt"
[ -f "$T" ] && [ -f "$IN" ] && [ -f "$CHG" ] && [ -d "$DIR" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
SCRATCH=$(mktemp "${TMPDIR:-/tmp}/pages-record.XXXXXX") || exit 2
# If this script stops for any reason while a paused run is waiting, kill that run (only ever our own $pid).
pid=""
# ours: $pid is still running and is this script's story-pages run (a finished process's number may be reused).
ours() { [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -q 'story-pages\.py'; }
trap 'ours && kill -9 "$pid" 2>/dev/null; rm -f "$SCRATCH" "$SCRATCH.first"' EXIT
trap 'echo "Stopped by a signal."; exit 130' INT TERM
for f in "$INT" "$RES" "$PTS" "$LCK" "$REP"; do
  [ ! -e "$f" ] || head -1 "$f" | grep -q '^base-camp-interruption-recovery: ' || { echo "$f exists and isn't a log this script wrote; refusing."; exit 2; }
done
# Record only into fresh folders, so no log ever shows a reset removing an earlier progress record.
[ ! -L local-data ] && [ ! -L local-data/story-pages ] || { echo "local-data or local-data/story-pages is a link; refusing."; exit 2; }
for o in main clean write rename record changed changedclean locked; do
  [ ! -e "local-data/story-pages/$o" ] || { echo "local-data/story-pages/$o already has output from an earlier recording."; echo "Move local-data/story-pages aside first (rename it; it is Git-ignored), then run this again."; exit 2; }
done
mkdir -p local-data/story-pages
# Mark every log as unfinished first, so a recording that stops partway never leaves an older complete log.
for f in "$INT" "$RES" "$PTS" "$LCK" "$REP"; do
  { echo "base-camp-interruption-recovery: NOT COMPLETE: a recording started and didn't reach this log"; } > "$f"
done

stop() { echo "STOPPED: $2"; echo "STOPPED: $2" >> "$1"; exit 1; }
start_log() { { echo "base-camp-interruption-recovery: $2, recorded by participant/tools/pages-record.sh"
  echo "Every output folder in these logs is new (the script checks before it starts): nothing is reset and no progress"
  echo "record is deleted. The only files removed are leftover temporary files, each named in the run's output."; echo; } > "$1"; }
run() { log=$1; shift; { echo "\$ $PY $T $*"; } | tee -a "$log"; "$PY" "$T" "$@" > "$SCRATCH" 2>&1; code=$?; tee -a "$log" < "$SCRATCH"; echo | tee -a "$log"; }
last() { grep '^RESULT' "$1" | tail -1; }
sum_of() { grep -o 'Result checksum[^:]*: [0-9a-f]\{64\}' "$1" | tail -1 | grep -o '[0-9a-f]\{64\}$'; }

# Start a run that pauses at POINT:N, wait for its PAUSED line, then kill -9 that process (no clean-up runs).
kill_at() {
  log=$1; out=$2; point=$3; input=${4:-$IN}
  echo "\$ $PY $T run $input --out $out --pause-at $point" | tee -a "$log"
  "$PY" "$T" run "$input" --out "$out" --pause-at "$point" > "$SCRATCH" 2>&1 &
  pid=$!
  i=0; until grep -q '^PAUSED' "$SCRATCH" 2>/dev/null; do
    ours || { pid=""; tee -a "$log" < "$SCRATCH"; stop "$log" "the run ended without pausing at $point"; }
    i=$((i+1)); [ $i -gt 100 ] && stop "$log" "the run never reached $point"; sleep 0.2
  done
  grep -q "^PAUSED .*; process $pid is waiting" "$SCRATCH" || stop "$log" "the paused process isn't this script's run"
  kill -9 $pid; wait $pid 2>/dev/null; code=$?; killed=$pid; pid=""
  tee -a "$log" < "$SCRATCH"
  [ "$code" = 137 ] || stop "$log" "the run wasn't killed (exit status $code)"
  echo "[killed: kill -9 $killed, this run's own process, at $point; exit status $code, so no clean-up ran]" | tee -a "$log"
  echo | tee -a "$log"
}

listing() {
  log=$1; out=$2
  echo "\$ ls -la local-data/story-pages/$out/pages   (shown: permissions, size in bytes, name; . and .. left out)" | tee -a "$log"
  ls -la "local-data/story-pages/$out/pages" | grep -v '^total' | awk '$NF != "." && $NF != ".." {sub(/@$/, "", $1); print "  " $1, $5, $NF}' | tee -a "$log"
  echo | tee -a "$log"
  run "$log" status --out "$out"
}

# ---- interrupted.txt
start_log "$INT" "a run stopped partway (killed after story 5's temporary file was written, before its rename)"
kill_at "$INT" main before-rename:5
echo "What the killed run left behind:" | tee -a "$INT"
listing "$INT" main
grep -q '^  \.ST-005\.md\.tmp .*TEMPORARY' "$INT" || stop "$INT" "the temporary file wasn't listed as temporary"
grep -q '^  ST-005\.md ' "$INT" && stop "$INT" "ST-005.md exists under its final name"
grep -q 'state running, 4 page(s) recorded done' "$INT" || stop "$INT" "the progress record didn't show 4 done and unfinished"
[ "$(grep -cE '^  ST-00[1-4]\.md .*recorded done, matches$' "$INT")" = 4 ] || stop "$INT" "ST-001 to ST-004 weren't all whole and recorded"
echo "\$ cat local-data/story-pages/main/progress.json   (keys, SHA-256s and times only)" | tee -a "$INT"
tee -a "$INT" < local-data/story-pages/main/progress.json
echo | tee -a "$INT"
echo "Under final names: ST-001.md to ST-004.md, each whole and recorded. ST-005 exists only as its temporary file," | tee -a "$INT"
echo "which is never under a final name. The progress record still says the run is going (it never finished)." | tee -a "$INT"
echo "RUN COMPLETE" >> "$INT"

# ---- resumed.txt
sleep 2
start_log "$RES" "the resumed run (the output as the killed run left it), then an uninterrupted run to compare"
run "$RES" run "$IN"
[ "$code" = 0 ] && last "$RES" | grep -qE '^RESULT: wrote 6, recorded 0, skipped 4, of 10 stories; run finished' || stop "$RES" "the resume didn't skip 4 and write 6"
grep -q '^INTERRUPTED: ' "$RES" || stop "$RES" "the resume didn't say the last run was interrupted"
RESUMED=$(sum_of "$RES")
run "$RES" status
sleep 2
echo "An uninterrupted run, into its own folder 'clean' (a separate folder; main is not touched), to compare with:" | tee -a "$RES"
run "$RES" run "$IN" --out clean
last "$RES" | grep -qE '^RESULT: wrote 10, recorded 0, skipped 0' || stop "$RES" "the clean run didn't write 10"
CLEAN=$(sum_of "$RES")
echo "Checksum comparison:" | tee -a "$RES"
echo "  resumed run (main):        $RESUMED" | tee -a "$RES"
echo "  uninterrupted run (clean): $CLEAN" | tee -a "$RES"
[ -n "$CLEAN" ] && [ "$RESUMED" = "$CLEAN" ] || stop "$RES" "the checksums differ"
echo "  The same: the resumed result equals the uninterrupted one." | tee -a "$RES"
echo "$ diff -r local-data/story-pages/main/pages local-data/story-pages/clean/pages" | tee -a "$RES"
diff -r local-data/story-pages/main/pages local-data/story-pages/clean/pages > "$SCRATCH" 2>&1 && echo "  (no differences)" | tee -a "$RES" || { tee -a "$RES" < "$SCRATCH"; stop "$RES" "the folders differ"; }
echo "RUN COMPLETE" >> "$RES"

# ---- three-points.txt
sleep 2
start_log "$PTS" "stretch goal: killed at three different points, each resumed and compared with the uninterrupted run ($CLEAN)"
for spec in "write before-write:3 wrote 8, recorded 0, skipped 2" "rename before-rename:6 wrote 5, recorded 0, skipped 5" \
            "record before-record:8 wrote 2, recorded 1, skipped 7"; do
  out=${spec%% *}; rest=${spec#* }; point=${rest%% *}; want=${rest#* }
  echo "==== Stop point $point (output folder '$out')" | tee -a "$PTS"
  kill_at "$PTS" "$out" "$point"
  listing "$PTS" "$out"
  sleep 2
  run "$PTS" run "$IN" --out "$out"
  [ "$code" = 0 ] && grep -q '^INTERRUPTED: ' "$SCRATCH" && last "$SCRATCH" | grep -q "^RESULT: $want, of 10 stories" \
    || stop "$PTS" "the resume after $point didn't say INTERRUPTED and $want"
  got=$(sum_of "$PTS")
  [ "$got" = "$CLEAN" ] || stop "$PTS" "the resume after $point doesn't match the uninterrupted run"
  echo "Resumed after $point: result $got, the same as the uninterrupted run." | tee -a "$PTS"
  echo | tee -a "$PTS"
done
grep -qE '^ 8\. RECORDED ST-008: the page was already whole and matching' "$PTS" || stop "$PTS" "ST-008 wasn't recorded without being written again"
echo "RUN COMPLETE" >> "$PTS"

# ---- replaced.txt
sleep 2
start_log "$REP" "acceptance criterion 1: a page being replaced, killed before the rename, keeps the previous complete page"
echo "First, a complete run of the original stories into folder 'changed':" | tee -a "$REP"
run "$REP" run "$IN" --out changed
last "$REP" | grep -qE '^RESULT: wrote 10, recorded 0, skipped 0' || stop "$REP" "the first run didn't write 10"
OLD4=$(shasum -a 256 local-data/story-pages/changed/pages/ST-004.md | cut -d' ' -f1)
echo "\$ shasum -a 256 local-data/story-pages/changed/pages/ST-004.md" | tee -a "$REP"
echo "  $OLD4  (the previous complete page)" | tee -a "$REP"
echo | tee -a "$REP"
echo "Now the changed stories (only ST-004 differs), killed after ST-004's new temporary file is complete, before its rename:" | tee -a "$REP"
kill_at "$REP" changed before-rename:4 "$CHG"
grep -q '^INPUT CHANGED' "$SCRATCH" || stop "$REP" "the changed run didn't say the input changed"
listing "$REP" changed
NOW4=$(shasum -a 256 local-data/story-pages/changed/pages/ST-004.md | cut -d' ' -f1)
echo "\$ shasum -a 256 local-data/story-pages/changed/pages/ST-004.md" | tee -a "$REP"
echo "  $NOW4" | tee -a "$REP"
[ "$NOW4" = "$OLD4" ] || stop "$REP" "ST-004.md changed although the run was killed before the rename"
grep -q '^  \.ST-004\.md\.tmp .*TEMPORARY' "$REP" || stop "$REP" "the new temporary file wasn't listed"
echo "  Unchanged: the previous complete page is still under the final name; the new one exists only as its temporary file." | tee -a "$REP"
echo "  (status above compares each page with the progress record, not with an input, so the old ST-004 shows as recorded.)" | tee -a "$REP"
echo | tee -a "$REP"
sleep 2
echo "The resume, with the changed stories:" | tee -a "$REP"
run "$REP" run "$CHG" --out changed
[ "$code" = 0 ] && last "$REP" | grep -qE '^RESULT: wrote 1, recorded 0, skipped 9, of 10 stories; run finished' || stop "$REP" "the resume didn't write ST-004 and skip 9"
grep -q '^INTERRUPTED: ' "$SCRATCH" || stop "$REP" "the resume didn't say the last run was interrupted"
GOT=$(sum_of "$REP")
echo "An uninterrupted run of the changed stories, into its own folder 'changedclean', to compare with:" | tee -a "$REP"
run "$REP" run "$CHG" --out changedclean
[ "$code" = 0 ] && last "$REP" | grep -qE '^RESULT: wrote 10, recorded 0, skipped 0' || stop "$REP" "the uninterrupted run didn't write 10"
WANT=$(sum_of "$SCRATCH")
echo "Checksum comparison:" | tee -a "$REP"
echo "  resumed (changed):            $GOT" | tee -a "$REP"
echo "  uninterrupted (changedclean): $WANT" | tee -a "$REP"
[ -n "$WANT" ] && [ "$GOT" = "$WANT" ] || stop "$REP" "the checksums differ"
echo "  The same: the resumed result equals an uninterrupted run of the changed stories." | tee -a "$REP"
echo "$ diff -r local-data/story-pages/changed/pages local-data/story-pages/changedclean/pages" | tee -a "$REP"
diff -r local-data/story-pages/changed/pages local-data/story-pages/changedclean/pages > "$SCRATCH" 2>&1 && echo "  (no differences)" | tee -a "$REP" || { tee -a "$REP" < "$SCRATCH"; stop "$REP" "the folders differ"; }
echo "RUN COMPLETE" >> "$REP"

# ---- lock.txt
sleep 2
start_log "$LCK" "stretch goal: a second run while one is going is refused"
echo "\$ $PY $T run $IN --out locked --pause-at before-write:2   (left running)" | tee -a "$LCK"
"$PY" "$T" run "$IN" --out locked --pause-at before-write:2 > "$SCRATCH.first" 2>&1 &
pid=$!
i=0; until grep -q '^PAUSED' "$SCRATCH.first" 2>/dev/null; do
  ours || { pid=""; stop "$LCK" "the first run ended without pausing"; }
  i=$((i+1)); [ $i -gt 100 ] && stop "$LCK" "the first run never paused"; sleep 0.2
done
grep -q "^PAUSED .*; process $pid is waiting" "$SCRATCH.first" || stop "$LCK" "the paused process isn't this script's run"
tee -a "$LCK" < "$SCRATCH.first"
echo | tee -a "$LCK"
echo "While that run is going, a second run on the same output:" | tee -a "$LCK"
run "$LCK" run "$IN" --out locked
[ "$code" = 1 ] && grep -q 'another run is writing to this output' "$LCK" || stop "$LCK" "the second run wasn't refused"
kill -9 $pid; wait $pid 2>/dev/null; code=$?; killed=$pid; pid=""
echo "[the first run stopped: kill -9 $killed, its own process; exit status $code]" | tee -a "$LCK"
[ "$code" = 137 ] || stop "$LCK" "the first run wasn't killed (exit status $code)"
echo | tee -a "$LCK"
run "$LCK" run "$IN" --out locked
last "$LCK" | grep -q '^RESULT: wrote 9, recorded 0, skipped 1' || stop "$LCK" "the run after the lock didn't finish"
echo "RUN COMPLETE" >> "$LCK"

echo
echo "Done. Saved: $INT, $RES, $REP, $PTS and $LCK"
