#!/bin/bash
# The jira-create-story-preview quest: records the two runs the quest asks for, into
#   participant/evidence/jira-create-story-preview/jira-attempt-007/logs/preview-run.txt
#   participant/evidence/jira-create-story-preview/jira-attempt-007/logs/missing-field-run.txt
# Run from the repository root, in a terminal where GTQ_JIRA_SITE, GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN are
# loaded (read -rs NAME && export NAME). Every request is a GET; nothing in Jira is created or changed.
#
#   1. the preview of new-story/draft.md: citations, Jira's required fields and our team rules, the
#      duplicate search over every local record, the permission check, the exact payload written to
#      new-story/payload.md, and no change in Jira's search;
#   2. the preview of new-story/draft-no-summary.md (the same draft without its summary, which Jira
#      requires): refused with the reason, no payload written (payload.md is byte-identical before and
#      after), and no change in Jira's search.
# Every step stops the run unless it prints exactly the expected whole line, so a log can't claim a
# result the run didn't show.
set -u
DIR=participant/evidence/jira-create-story-preview/jira-attempt-007/logs
RUN=$DIR/preview-run.txt
MISS=$DIR/missing-field-run.txt
T=participant/tools/preview-jira-story.py
PY=.venv/bin/python
N=participant/context/jira/new-story
[ -f "$T" ] && [ -d "$DIR" ] || { echo "Run this from the repository root (and start the quest first)."; exit 2; }
here=$(pwd -P)
for d in "$DIR" "$N" participant/context/jira/stories; do
  [ "$(cd "$d" 2>/dev/null && pwd -P)" = "$here/$d" ] || { echo "$d is missing or reached through a link; refusing."; exit 2; }
done
for f in "$RUN" "$MISS" "$N/payload.md" "$N/catalog-searched.md"; do
  if [ -e "$f" ] || [ -L "$f" ]; then
    "$PY" -c 'import os, stat, sys
i = os.lstat(sys.argv[1]); sys.exit(0 if stat.S_ISREG(i.st_mode) and i.st_nlink == 1 else 1)' "$f" \
      || { echo "$f isn't an ordinary file with one name; refusing."; exit 2; }
  fi
done
for f in "$RUN" "$MISS"; do   # replaced only if it is a log of this script or the tool (never other evidence)
  if [ -s "$f" ]; then
    first=$(head -c 40 "$f")
    case "$first" in
      "jira-create-story-preview: "*|"preview-jira-story "*) ;;
      *) echo "$f already exists and isn't a log this script wrote; refusing (move it, then run again)."; exit 2 ;;
    esac
  fi
done
[ -n "${GTQ_JIRA_TOKEN:-}" ] && [ -n "${GTQ_JIRA_SITE:-}" ] && [ -n "${GTQ_JIRA_EMAIL:-}" ] \
  || { echo "Load GTQ_JIRA_SITE, GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN first (read -rs NAME && export NAME)."; exit 2; }

stop() { echo "STOPPED: $2"; echo "STOPPED: $2" >> "$1"; exit 1; }
# run LOG ARGS...: the preview with its output saved to LOG; keeps the output for the checks below
run() { local log=$1; shift; out=$("$PY" "$T" "$@" --log "$log" --append); code=$?; echo "$out"; }
has() { printf '%s\n' "$out" | grep -qxF -- "$1"; }
hasre() { printf '%s\n' "$out" | grep -qxE -- "$1"; }
sha() {   # the file's SHA-256, or nothing and a failure (never an empty hash that would compare equal)
  local h
  h=$(shasum -a 256 "$1" 2>/dev/null) || return 1
  h=${h%% *}
  [[ "$h" =~ ^[0-9a-f]{64}$ ]] || return 1
  echo "$h"
}
head_lines() {
  echo "jira-create-story-preview: $1, recorded by participant/tools/preview-record.sh"
  echo "Redaction: the site name, cloud ID, sign-in e-mail and token appear only as placeholders (<site>,"
  echo "<cloud id>); people appear only by their opaque account ID; every request made is listed, and all are GET."
  echo
}

: > "$RUN"; head_lines "the preview of new-story/draft.md" >> "$RUN"
run "$RUN" "$N/draft.md"
[ "$code" = 0 ] || stop "$RUN" "the preview didn't complete (exit $code)"
hasre 'RESULT: previewed; duplicates none; create permission yes; reporter (sent|not sent \(Jira default\)); Jira unchanged in its search: yes' \
  || stop "$RUN" "the preview's result wasn't as expected"
hasre "Jira unchanged in its search: yes \(item count, newest key and every last update compared; .*\)\." || stop "$RUN" "Jira wasn't shown unchanged"
has "Only GET requests were made; this run created or changed nothing in Jira." || stop "$RUN" "not only GET requests"
logged=$(printf '%s\n' "$out" | sed -n 's/^Payload: .* written; SHA-256 of the exact JSON body: \([0-9a-f]\{64\}\)$/\1/p')
infile=$(sed -n 's/^## The exact payload (SHA-256 `\([0-9a-f]\{64\}\)`)$/\1/p' "$N/payload.md")
[ -n "$logged" ] && [ "$logged" = "$infile" ] || stop "$RUN" "payload.md doesn't hold the payload this run logged"
body=$("$PY" -c 'import sys, re, hashlib
t = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"```json\n(.*?)\n```", t, re.S)
print(hashlib.sha256((m.group(1) + "\n").encode("utf-8")).hexdigest() if m else "")' "$N/payload.md")
[ "$body" = "$infile" ] || stop "$RUN" "the JSON in payload.md doesn't hash to the SHA-256 it states"
echo "Checked after the run: payload.md states SHA-256 $infile, the JSON in it hashes to the same, and it is the payload this run logged." >> "$RUN"
echo "RUN COMPLETE" >> "$RUN"

: > "$MISS"; head_lines "a preview refused because a required field (the summary) is missing" >> "$MISS"
before=$(sha "$N/payload.md") || stop "$MISS" "payload.md couldn't be hashed (SHA-256) before the run"
echo "payload.md before this run: SHA-256 $before" >> "$MISS"
run "$MISS" "$N/draft-no-summary.md"
[ "$code" = 1 ] || stop "$MISS" "the preview wasn't refused (exit $code)"
has "REFUSED: summary is required (Jira's create metadata for a Story in KAN marks it required), and the draft has no summary. Nothing was built; no payload was written." \
  || stop "$MISS" "the refusal and its reason weren't as expected"
hasre 'RESULT: refused \(.*\); Jira unchanged in its search: yes' || stop "$MISS" "Jira wasn't shown unchanged"
after=$(sha "$N/payload.md") || stop "$MISS" "payload.md couldn't be hashed (SHA-256) after the run"
{ echo "payload.md after this run:  SHA-256 $after"; [ "$before" = "$after" ] && echo "payload.md unchanged by the refused preview: yes" || echo "payload.md unchanged: NO"; } >> "$MISS"
[ "$before" = "$after" ] || stop "$MISS" "the refused preview changed payload.md"
echo "RUN COMPLETE" >> "$MISS"
echo; echo "Recorded in $RUN and $MISS"
