#!/bin/bash
# Records the evidence for the scrum-standup-digest quest, in Tom's terminal, from the real KAN sandbox and
# the two real GitHub practice repositories. Every read is a GET; nothing is written to Jira or GitHub.
# Run from the repository root with GTQ_JIRA_SITE, GTQ_JIRA_EMAIL, GTQ_JIRA_TOKEN (the read-only token) and
# GTQ_GITHUB_TOKEN (read-only) loaded:
#
#   bash participant/tools/standup-record.sh scrum-attempt-NNN first
#       sync 1 (KAN snapshot, GitHub sync, canonical model) and digest 1           -> logs/sync-1.txt, digest-1.*
#   ... then, by hand in GitHub: open one issue assigned to yourself, close one ...
#   bash participant/tools/standup-record.sh scrum-attempt-NNN second
#       sync 2 and digest 2 (the committed digest, with the changes), then the digest generated twice
#       more, each into an empty folder, with networking and other programs switched off inside Python,
#       and all three compared byte for byte (regeneration.txt), then the same model judged as if it were
#       the next day (next-day/, every item stale)
#
# Decided by Tom Carter; built with Claude (Claude Code), 12-08-2026.
set -u
ATTEMPT="${1:-}"; PART="${2:-}"
[[ "$ATTEMPT" =~ ^scrum-attempt-[0-9]{3}$ ]] && [[ "$PART" =~ ^(first|second)$ ]] \
  || { echo "usage: bash participant/tools/standup-record.sh scrum-attempt-NNN first|second"; exit 2; }
[ -n "${CLAUDECODE:-}" ] && { echo "Refused: run this in your own terminal, not from an agent."; exit 2; }
cd "$(dirname "$0")/../.." || exit 2
PY=.venv/bin/python
EV="participant/evidence/scrum-standup-digest/$ATTEMPT"; LOGS="$EV/logs"
SC=participant/context/scrum
for v in GTQ_JIRA_SITE GTQ_JIRA_EMAIL GTQ_JIRA_TOKEN GTQ_GITHUB_TOKEN; do
  [ -n "${!v:-}" ] || { echo "Refused: $v isn't loaded in this terminal."; exit 2; }
done
[ -d "$EV" ] || { echo "Refused: $EV doesn't exist; start the attempt in the quest app first."; exit 2; }
if [ "$PART" = first ]; then
  for f in "$LOGS/sync-1.txt" "$LOGS/digest-1.txt" "$LOGS/digest-1.md" "$LOGS/digest-1.html" "$LOGS/gaps-1.md" "$SC/sync" "$SC/model" "$SC/history"; do
    [ -e "$f" ] && { echo "Refused: $f already exists. The first part records a fresh start only; look at it first."; exit 2; }
  done
  N=1
else
  [ -f "$LOGS/digest-1.txt" ] || { echo "Refused: run the first part before the second."; exit 2; }
  for f in "$LOGS/sync-2.txt" "$LOGS/digest-2.txt" "$LOGS/regeneration.txt" "$LOGS/next-day" "$LOGS/run-1" "$LOGS/run-2"; do
    [ -e "$f" ] && { echo "Refused: $f already exists; look at it first."; exit 2; }
  done
  N=2
fi
mkdir -p "$LOGS"
# Logs of an earlier stopped run are moved out of the evidence (to local-data/, which Git ignores), so
# the evidence folder only ever holds the logs of the run that finished.
if ls "$LOGS"/*.incomplete >/dev/null 2>&1; then
  KEEP="local-data/standup-review/stopped-runs/$(date +%Y%m%d-%H%M%S)-$$"
  mkdir -p "$KEEP" && mv "$LOGS"/*.incomplete "$KEEP"/ || exit 2
  echo "Logs of an earlier stopped run were moved to $KEEP."
fi
DONE=""; HIST=""
# If a part stops, everything it made is moved to local-data/ (Git ignores it), so the evidence keeps only
# finished runs and the same part can simply be run again: its logs (finished and unfinished); for the
# first part also the synchronized copies, the model and the digest; for the second, its digest's history file.
cleanup() {
  [ -n "$DONE" ] && return
  local keep="local-data/standup-review/stopped-runs/$(date +%Y%m%d-%H%M%S)-$$-$PART" f
  mkdir -p "$keep/logs" "$keep/context"
  for f in run-1 run-2 run-1.out run-2.out; do [ -e "$LOGS/$f" ] && mv "$LOGS/$f" "$keep/logs/"; done
  for f in "$LOGS"/*.part; do [ -e "$f" ] && mv "$f" "$keep/logs/$(basename "${f%.part}").incomplete"; done
  if [ "$PART" = first ]; then
    for f in sync-1.txt digest-1.txt digest-1.md digest-1.html gaps-1.md; do [ -e "$LOGS/$f" ] && mv "$LOGS/$f" "$keep/logs/"; done
    for f in sync model history standup-digest.md standup-digest.html standup-gaps.md; do [ -e "$SC/$f" ] && mv "$SC/$f" "$keep/context/"; done
  else
    for f in sync-2.txt digest-2.txt regeneration.txt next-day.txt next-day; do [ -e "$LOGS/$f" ] && mv "$LOGS/$f" "$keep/logs/"; done
    [ -n "$HIST" ] && [ -e "$HIST" ] && mv "$HIST" "$keep/context/"
    if [ -n "$SAVED" ]; then   # the local copies go back to how they were before this part
      for f in $LOCAL; do
        [ -e "$SC/$f" ] && mv "$SC/$f" "$keep/context/"
        [ -e "$SAVE/$f" ] && mv "$SAVE/$f" "$SC/"
      done
      rmdir "$SAVE" && echo "The synchronized copies, the model and digest 1's files were put back as they were before this part."
    fi
  fi
  echo "The recording stopped before the end. Everything this run made was moved to $keep;"
  echo "nothing was deleted. You can run the same part again (ask Claude first if you're not sure why it stopped)."
}
# The second part's sync changes the local copies (the GitHub sync compares with its own last record). So
# they are saved first and, if the part stops, put back: a rerun then sees the GitHub changes again.
SAVE=local-data/standup-review/before-second; SAVED=""
LOCAL="sync model standup-digest.md standup-digest.html standup-gaps.md"
if [ "$PART" = second ]; then
  [ -e "$SAVE" ] && { echo "Refused: $SAVE is left from a stopped run whose local copies couldn't be put back; ask Claude."; exit 2; }
  mkdir -p "$SAVE" || exit 2
  for f in $LOCAL; do
    [ -e "$SC/$f" ] && { cp -Rp "$SC/$f" "$SAVE/$f" || { rm -rf "$SAVE"; echo "Couldn't save $SC/$f first; nothing changed; stopping."; exit 2; }; }
  done
  SAVED=1
fi
trap cleanup EXIT
trap 'exit 130' INT TERM

now() { date '+%m-%d-%Y %I:%M:%S %p (UTC%z)' | sed 's/ 0\([0-9]:\)/ \1/; s/\(UTC[-+][0-9][0-9]\)\([0-9][0-9]\)/\1:\2/'; }
iso_now() { date '+%Y-%m-%dT%H:%M:%S%z' | sed 's/\([-+][0-9][0-9]\)\([0-9][0-9]\)$/\1:\2/'; }
line() { printf '%s\n' "$*" >> "$LOGS/$LOG.part"; }
run() {   # one command, shown and logged with its exit status; stops the recording if it fails
  line ""; line "\$ $*"
  "$@" 2>&1 | tee -a "$LOGS/$LOG.part"
  local rc=${PIPESTATUS[0]}; line "(exit status $rc)"
  [ "$rc" = 0 ] || { echo "That step didn't finish cleanly (exit status $rc); stopping."; exit 2; }
}
finish() { mv "$LOGS/$LOG.part" "$LOGS/$LOG"; }

# ---------------------------------------------------------------- sync N
sleep 1     # records are timed to the second: read them in a later second than the previous digest
LOG="sync-$N.txt"; : > "$LOGS/$LOG.part"
line "Recorded by participant/tools/standup-record.sh ($PART part) in Tom Carter's terminal, $(now)."
line "Synchronization $N: the KAN snapshot and the GitHub sync read their sources (GET only); the canonical"
line "model is then built from the local copies alone."
run "$PY" participant/tools/kan-snapshot.py
run node participant/tools/github-sync.mjs --scope "$SC/github-scope.json" --out "$SC/sync/github"
"$PY" - "$SC/sync/github/sync-state.json" <<'EOF' 2>&1 | tee -a "$LOGS/$LOG.part"
import json, sys
repos = json.load(open(sys.argv[1], encoding="utf-8"))["repositories"]
bad = [n for n, r in repos.items() if r.get("readable") is not True]
print(f"\nChecked: {len(repos) - len(bad)} of {len(repos)} repositories in scope were readable.")
sys.exit(1 if bad or not repos else 0)
EOF
[ "${PIPESTATUS[0]}" = 0 ] || { echo "A repository in scope couldn't be read; stopping (see above)."; exit 2; }
run node participant/tools/normalize-work-items.mjs --jira "$SC/sync/jira/stories.json" \
    --github "$SC/sync/github/sync-state.json" --model "$SC/model"
finish

# ---------------------------------------------------------------- digest N
sleep 1     # the digest time is read to the second: wait, so it is later than every retrieval just made
AS_OF=$(iso_now)
LOG="digest-$N.txt"; : > "$LOGS/$LOG.part"
line "Recorded by participant/tools/standup-record.sh in Tom Carter's terminal, $(now)."
line "Digest $N from the local model only. The digest time is an input: $AS_OF (this terminal's clock, read once)."
HIST="$SC/history/digest-$("$PY" -c 'import sys; from datetime import datetime, timezone; print(datetime.fromisoformat(sys.argv[1]).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))' "$AS_OF").json"
run "$PY" participant/tools/standup-digest.py --as-of "$AS_OF"
if [ "$N" = 1 ]; then
  for f in digest:md digest:html gaps:md; do
    src="$SC/standup-${f%%:*}.${f##*:}"; dst="$LOGS/${f%%:*}-1.${f##*:}"
    cp "$src" "$dst" && cmp -s "$src" "$dst" || { echo "Couldn't keep a copy of $src; stopping."; exit 2; }
  done
  line ""; line "Kept as $LOGS/digest-1.md, digest-1.html and gaps-1.md (the second part overwrites the files in $SC)."
fi
finish
if [ "$N" = 1 ]; then
  DONE=1
  printf '\n>>> First part recorded. Now, in GitHub, open one new issue assigned to yourself in one of the\n'
  printf '>>> practice repositories, and close one open issue assigned to you. Then run:\n'
  printf '>>>   bash participant/tools/standup-record.sh %s second\n' "$ATTEMPT"
  exit 0
fi

# ---------------------------------------------------------------- regeneration.txt
# Python with an audit hook: any socket use, starting another program, or loading native code (ctypes) is
# stopped and fails the run (exit 3), even if the code under test catches the error; so is importing the
# low-level modules behind them (_socket, _posixsubprocess, _ctypes), which closes the paths that raise no
# event of their own. The wrapper's last line carries a random value made for that run alone and taken out of
# the environment before the generator starts, so a run that ends any other way (os._exit, a crash, or code
# printing a look-alike line) fails the recording. This guards against the generator using the network or
# another program by accident; it is a check inside Python, not a wall against code written to get round it.
OFFLINE='import os, runpy, sys
token = os.environ.pop("STANDUP_RUN_TOKEN", "")
LOW = ("_socket", "_posixsubprocess", "_ctypes")
blocked = [m for m in LOW if m in sys.modules]
def guard(event, args):
    if event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "ctypes.")) \
            or (event == "import" and args and args[0] in LOW):
        blocked.append(event if event != "import" else "import " + args[0])
        raise RuntimeError("switched off for this run: " + blocked[-1])
sys.addaudithook(guard)
sys.argv = ["participant/tools/standup-digest.py"] + sys.argv[1:]
code = 0
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
except Exception:
    import traceback; traceback.print_exc(); code = 1
sys.stdout.flush(); sys.stderr.flush()
if blocked:
    print("BLOCKED: the run tried " + ", ".join(sorted(set(blocked))), flush=True)
    os._exit(3)
print("offline check passed: no network, no other program, no native code (run " + token + ")", flush=True)
os._exit(code)'
NAMES="standup-digest.md standup-digest.html standup-gaps.md"
LOG=regeneration.txt; : > "$LOGS/$LOG.part"
line "Recorded by participant/tools/standup-record.sh in Tom Carter's terminal, $(now)."
line "The digest of $AS_OF (digest 2, above) generated twice more from the same, unchanged local context,"
line "each run into its own empty folder (with the same earlier digests to compare with), with networking"
line "and other programs switched off inside Python. The three runs' files are then compared byte for byte."
line "The offline runs use this Python wrapper (shown once; each run below is logged as \"python (offline)\"):"
printf '%s\n' "$OFFLINE" | sed 's/^/    /' >> "$LOGS/$LOG.part"
context_hash() { find "$SC/model" "$SC/sync" -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256 | cut -c1-64; }
BEFORE=$(context_hash)
for i in 1 2; do
  R="$LOGS/run-$i"
  mkdir "$R" && cp -R "$SC/history" "$R/history" || { echo "Couldn't prepare run $i; stopping."; exit 2; }
  line ""; line "== Run $i (into an empty folder, kept only until the comparison)"
  line ""; line "\$ python (offline) participant/tools/standup-digest.py --as-of $AS_OF --out <run $i folder> --sync $SC/sync"
  TOKEN=$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n')
  STANDUP_RUN_TOKEN="$TOKEN" "$PY" -c "$OFFLINE" --as-of "$AS_OF" --out "$R" --sync "$SC/sync" > "$R.out" 2>&1; rc=$?
  sed "s#$R#<run $i folder>#g" "$R.out" | tee -a "$LOGS/$LOG.part"; line "(exit status $rc; this run's value: $TOKEN)"
  [ "${#TOKEN}" = 16 ] && [ "$rc" = 0 ] && [ "$(tail -n 1 "$R.out")" = "offline check passed: no network, no other program, no native code (run $TOKEN)" ] \
    || { echo "The offline run didn't finish cleanly (exit status $rc); stopping."; exit 2; }
  rm -f "$R.out"
  for f in $NAMES; do
    [ -s "$R/$f" ] || { echo "Run $i didn't write $f; stopping."; exit 2; }
  done
done
AFTER=$(context_hash)
line ""; line "Local context (every file of the model and the synchronization records), combined sha256:"
line "  before the runs $BEFORE"
line "  after the runs  $AFTER"
line ""; line "\$ shasum -a 256: digest 2, run 1, run 2"
SAME=yes
for f in $NAMES; do
  D2=$(shasum -a 256 < "$SC/$f" | cut -c1-64); H1=$(shasum -a 256 < "$LOGS/run-1/$f" | cut -c1-64); H2=$(shasum -a 256 < "$LOGS/run-2/$f" | cut -c1-64)
  line "$f"; line "  digest 2 $D2"; line "  run 1    $H1"; line "  run 2    $H2"
  if [ -n "$D2" ] && [ "$D2" = "$H1" ] && [ "$H1" = "$H2" ] && cmp -s "$SC/$f" "$LOGS/run-1/$f" && cmp -s "$LOGS/run-1/$f" "$LOGS/run-2/$f"; then
    line "  byte-identical (cmp)"
  else
    line "  DIFFERENT"; SAME=no
  fi
done
rm -rf "$LOGS/run-1" "$LOGS/run-2"
[ "$BEFORE" = "$AFTER" ] || { line "The local context changed during the runs."; SAME=no; }
line ""; line "RESULT: $([ $SAME = yes ] && echo "generated three times from unchanged context: byte-identical, no network used" || echo "NOT identical")"
finish
[ $SAME = yes ] || { echo "The regeneration wasn't identical; stopping."; exit 2; }

# ---------------------------------------------------------------- next-day/ (staleness)
NEXT=$("$PY" -c "import sys; from datetime import datetime, timedelta; print((datetime.fromisoformat(sys.argv[1]) + timedelta(hours=25)).isoformat())" "$AS_OF")
LOG=next-day.txt; : > "$LOGS/$LOG.part"
line "Recorded by participant/tools/standup-record.sh in Tom Carter's terminal, $(now)."
line "The same local model, with no new synchronization, judged as if the digest were 25 hours later ($NEXT)."
line "Written to $LOGS/next-day/ so the committed digest is untouched. Every item should be stale and none asserted."
run "$PY" participant/tools/standup-digest.py --as-of "$NEXT" --out "$LOGS/next-day" --sync "$SC/sync"
[ -s "$LOGS/next-day/standup-digest.md" ] || { echo "The next-day digest wasn't written; stopping."; exit 2; }
ROWS=$(grep -oE '`(jira|github):[^`]*`' "$LOGS/next-day/standup-digest.md" | wc -l | tr -d ' ')
line ""; line "Checked: item IDs anywhere in the next-day digest: $ROWS (expected 0: every item stale, so none is named"
line "in any section; the stale items are listed in the next-day standup-gaps.md)."
[ "$ROWS" = 0 ] || { echo "The next-day digest still named items; stopping."; exit 2; }
finish
rm -rf "$SAVE"; DONE=1
echo; echo ">>> Second part recorded: $LOGS (sync-2, digest-2, regeneration, next-day). Tell Claude it's done."
