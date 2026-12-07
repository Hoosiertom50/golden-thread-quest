#!/bin/bash
# The jira-create-story quest: records the runs the quest asks for, into
#   participant/evidence/jira-create-story/jira-attempt-008/logs/preview.txt       the preview, nothing sent
#   participant/evidence/jira-create-story/jira-attempt-008/logs/confirmation.txt  four refusals, then the approved create
#   participant/evidence/jira-create-story/jira-attempt-008/logs/rerun.txt         the approved workflow again: no duplicate
# Run it yourself, from the repository root, at a terminal where GTQ_JIRA_SITE, GTQ_JIRA_EMAIL,
# GTQ_JIRA_TOKEN (read-only) and GTQ_JIRA_WRITE_TOKEN are loaded (read -rs NAME && export NAME), after
# adding your site's fingerprint to participant/context/jira/sandbox-allowlist.md.
#
# Order, decided so the "expired" refusal is real (no clock is faked):
#   1. preview of new-story/draft.md                                  -> preview.txt
#   2. create, press Enter instead of the code: refused (no confirmation)
#   3. create from draft-changed.md: refused (the payload differs from the preview)
#   4. create from draft-demo.md (project DEMO): refused (not on the allowlist), before any request
#   5. wait until the preview is more than 15 minutes old; create: refused (expired)
#   6. a new preview, then create: you type the code; one POST; key recorded; read back and compared
#   7. preview and create again: no duplicate, nothing sent                -> rerun.txt
# Steps 2-6 go to confirmation.txt. Each step stops the run unless the tool prints the expected result
# line, so a log can't claim a result the run didn't show. The site name is shown on your screen only.
set -u
DIR=participant/evidence/jira-create-story/jira-attempt-008/logs
PRE=$DIR/preview.txt
CON=$DIR/confirmation.txt
RER=$DIR/rerun.txt
T=participant/tools/create-jira-story.py
PY=.venv/bin/python
N=participant/context/jira/new-story
RESULT=participant/context/jira/results/create-story.md
[ -f "$T" ] && [ -d "$DIR" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
[ -z "${CLAUDECODE:-}" ] || { echo "An agent is running this. Only a person may: run it in your own terminal."; exit 2; }
[ -t 0 ] || { echo "Run this at a terminal: the code must be typed by a person."; exit 2; }
for v in GTQ_JIRA_SITE GTQ_JIRA_EMAIL GTQ_JIRA_TOKEN GTQ_JIRA_WRITE_TOKEN; do
  [ -n "${!v:-}" ] || { echo "Load $v first (read -rs $v && export $v)."; exit 2; }
done
[ ! -e "$RESULT" ] || { echo "$RESULT already exists: a story was already created. Look at it; this script records a first create."; exit 2; }
[ ! -e "$N/create-pending.json" ] || { echo "$N/create-pending.json exists: an earlier create's outcome is unknown. Run the tool's create to resolve it first."; exit 2; }
for f in "$PRE" "$CON" "$RER"; do
  if [ -s "$f" ]; then
    case "$(head -c 19 "$f")" in
      "jira-create-story: ") ;;
      *) echo "$f already exists and isn't a log this script wrote; refusing."; exit 2 ;;
    esac
  fi
done

stop() { echo "STOPPED: $2"; echo "STOPPED: $2" >> "$1"; exit 1; }
# run LOG ARGS...: the tool, its output shown and appended to LOG (the prompt and the code you type stay on the terminal, out of the log)
run() { local log=$1; shift; "$PY" "$T" "$@" 2>&1 | tee -a "$log"; code=${PIPESTATUS[0]}; }
last() { grep -E '^RESULT: ' "$1" | tail -1; }
head_lines() {
  echo "jira-create-story: $1, recorded by participant/tools/create-story-record.sh"
  echo "Redaction: the site name, cloud ID, sign-in e-mail and tokens appear only as placeholders (<site>,"
  echo "<cloud id>); the site is identified by its fingerprint; people appear by their opaque account ID, except"
  echo "the confirmer, who is named (Git's user.name), as the quest's result record requires."
  echo
}
step() { echo; echo "== $2" | tee -a "$1"; }

: > "$PRE"; head_lines "the preview of new-story/draft.md (stops at the preview; nothing is sent)" >> "$PRE"
run "$PRE" preview "$N/draft.md"
[ "$code" = 0 ] || stop "$PRE" "the preview didn't complete (exit $code)"
last "$PRE" | grep -qE '^RESULT: previewed; code [0-9a-f]{8}; nothing written to Jira$' || stop "$PRE" "the preview's result wasn't as expected"
grep -qxF "Only GET requests were made; this run created or changed nothing in Jira." "$PRE" || stop "$PRE" "not only GET requests"
echo "RUN COMPLETE" >> "$PRE"
T0=$(date +%s)

: > "$CON"; head_lines "four refusals (nothing sent), then the approved create" >> "$CON"
step "$CON" "Refusal 1: no confirmation. When asked for the code, just press Enter."
run "$CON" create "$N/draft.md"
[ "$code" = 1 ] && last "$CON" | grep -qE '^RESULT: refused; nothing sent' && grep -q '^REFUSED: no confirmation (nothing was typed): nothing was sent\.$' "$CON" \
  || stop "$CON" "refusal 1 wasn't a refused 'no confirmation' (did you type a code?)"
step "$CON" "Refusal 2: a change that differs from the preview (new-story/draft-changed.md: no label)"
run "$CON" create "$N/draft-changed.md"
[ "$code" = 1 ] && grep -qE '^REFUSED: the payload rebuilt now \(SHA-256 [0-9a-f]{64}\) differs from the one previewed' "$CON" \
  || stop "$CON" "refusal 2 wasn't a refused changed payload"
step "$CON" "Refusal 3: a project not on the sandbox allowlist (new-story/draft-demo.md: project DEMO)"
run "$CON" create "$N/draft-demo.md"
[ "$code" = 1 ] && last "$CON" | grep -qxF "RESULT: refused; nothing sent (no request made)" \
  || stop "$CON" "refusal 3 wasn't refused before any request"
wait_for=$(( T0 + 15 * 60 + 30 - $(date +%s) ))
if [ "$wait_for" -gt 0 ]; then
  echo; echo "Waiting $(( wait_for / 60 )) min $(( wait_for % 60 )) s so the preview is more than 15 minutes old (refusal 4 is real, no clock is faked)..."
  sleep "$wait_for"
fi
step "$CON" "Refusal 4: the preview is more than 15 minutes old"
run "$CON" create "$N/draft.md"
[ "$code" = 1 ] && grep -qE '^REFUSED: the preview expired: ' "$CON" || stop "$CON" "refusal 4 wasn't a refused expired preview"
step "$CON" "Approved run: a new preview, then create. Type the CONFIRMATION CODE the preview shows."
run "$CON" preview "$N/draft.md"
[ "$code" = 0 ] || stop "$CON" "the new preview didn't complete (exit $code)"
run "$CON" create "$N/draft.md"
[ "$code" = 0 ] && last "$CON" | grep -qE '^RESULT: created [A-Z][A-Z0-9_]+-[0-9]+ \(identifier [0-9]+\); read back matches the preview$' \
  || stop "$CON" "the approved create didn't complete and match (exit $code; see above)"
grep -qE '^Writes made: 1 \(POST ' "$CON" || stop "$CON" "not exactly one write"
echo "RUN COMPLETE" >> "$CON"

: > "$RER"; head_lines "the approved workflow run a second time (no duplicate)" >> "$RER"
step "$RER" "Preview again, then create again (no code is asked: the result record is read first)"
run "$RER" preview "$N/draft.md"
[ "$code" = 0 ] || stop "$RER" "the preview didn't complete (exit $code)"
run "$RER" create "$N/draft.md"
[ "$code" = 0 ] && last "$RER" | grep -qE '^RESULT: no duplicate; [A-Z][A-Z0-9_]+-[0-9]+ already created and matches the preview; nothing sent$' \
  || stop "$RER" "the rerun didn't report no duplicate"
grep -qxF "Only GET requests were made; nothing was created or changed." "$RER" || stop "$RER" "the rerun made a write"
echo "RUN COMPLETE" >> "$RER"
echo; echo "Done. Saved: $PRE, $CON and $RER"
