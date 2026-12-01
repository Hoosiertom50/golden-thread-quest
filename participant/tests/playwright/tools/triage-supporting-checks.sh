#!/bin/bash
# The failure-triage quest: the supporting checks PROOF.md cites, in one log. Run it from
# participant/tests/playwright:
#   bash tools/triage-supporting-checks.sh > ../../evidence/playwright-failure-triage/playwright-attempt-014/logs/supporting-checks.txt
# It only reads. It prints:
#   1. the privacy scan of each of the six bundles (tools/failure-evidence-check.ts, from the
#      failure-evidence quest, which looks for keys, tokens, credentials and the home folder; no API key was
#      used, so a stand-in value is given for the key it looks for), then a search of every text file, and
#      every text file inside a zip (told by content, not name), for e-mail addresses and phone numbers (Playwright's screencast frame
#      names, page@<hash>-<time>.jpeg, look like addresses and are skipped);
#   2. when each failure was recorded (the start and end of every zip in each bundle; the end is worked out
#      from the start's clock time plus the last event's counter time), failing if any trace ends at or
#      after Tom's first triage answer (TRIAGE_FIRST below);
#   3. that the real demo app's saved orders (demo-app/data/orders.json) are byte-identical to the
#      version in Git, and that nothing under demo-app/ is changed;
#   4. that each failure's section of the saved ground truth is exactly what the failure maker's answer key
#      (its FAILURES list) writes. Only the header above the sections can differ: the maker's header wording
#      was changed after this ground truth was written;
#   5. the SHA-256 of every file in the six bundles, so a file changed or added later can be spotted.
# Ends with "RESULT: PASSED" and exit 0 only when every check passed; otherwise "RESULT: FAILED" and exit 1;
# exit 2 when run from the wrong folder.
F=../../evidence/playwright-failure-triage/playwright-attempt-014/failures
GT=../../context/playwright/ground-truth.md
# When Tom gave his last triage answer: the time stamp of his message in the Claude Code session (that log
# isn't in this repository; triage-report.md gives the same time).
TRIAGE_DONE="12-01-2026 12:49:22 PM"
# When Tom gave his FIRST triage answer (failure-A), from the same session log. Every trace must end before it.
TRIAGE_FIRST="12-01-2026 12:47:32 PM"
problems=0
bad() { echo "   $1"; problems=$((problems + 1)); }
hide() { sed -e "s#${TMPDIR:-/nonexistent/}#<temp>/#g" -e "s#$HOME#~#g"; }

if [ ! -d "$F" ] || [ ! -f tools/make-triage-failures.ts ] || [ ! -f tools/failure-evidence-check.ts ]; then
  echo "Run this from participant/tests/playwright." >&2
  exit 2
fi
echo "Supporting checks for playwright-failure-triage, run $(date '+%m-%d-%Y %-I:%M %p')"
echo
echo "1. Privacy scan of each bundle (tools/failure-evidence-check.ts)"
for d in "$F"/failure-*; do
  # Only the scan's last line is kept, with the home and temporary folders hidden, so an error can't put a
  # full path into the log.
  result=$(TIXLY_API_KEY=no-key-used-in-triage node tools/failure-evidence-check.ts "$d" 2>&1 | tail -1 | hide)
  if [ "$result" = "PASS" ]; then echo "   $(basename "$d"): PASS"; else bad "$(basename "$d"): $result"; fi
done
echo "   Personal data: e-mail addresses (also written with %40 for @), and phone numbers written with"
echo "   separators, US style (555-123-4567, (555)123-4567) or starting with + and a country code; in every"
echo "   text file and every text file inside a zip, read as UTF-8 and, where it looks like UTF-16, as UTF-16 (files are told apart by content, not name). Not searched: images, and digits run together"
echo "   (traces are full of 10-digit time stamps)."
for d in "$F"/failure-*; do
  # A crash's details (which name files on this computer) go to the screen, not the log.
  hits=$(python3 - "$d" 2>/dev/null <<'PY2'
import os, re, sys, zipfile
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
FRAME = re.compile(rb"page@[0-9a-f]{32}-\d{13}\.jpeg")
INTL = re.compile(rb"(?<![\w+])\+\d{1,3}[ .-]?\(?\d{1,4}\)?(?:[ .-]?\d{2,4}){2,4}\b")
PHONE = re.compile(rb"(?<![\d.$])(?:\(\d{3}\) ?|\b\d{3}[-. ])\d{3}[-. ]\d{4}\b")
IMAGE = (b"\x89PNG", b"\xff\xd8\xff", b"RIFF", b"GIF8")  # PNG, JPEG, WebP, GIF: told by content, not name
def texts(root):
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            with open(p, "rb") as fh:
                data = fh.read()
            if data[:4] == b"PK\x03\x04":  # a zip, whatever its name
                with zipfile.ZipFile(p) as z:
                    for n in z.namelist():
                        member = z.read(n)
                        if member[:4] == b"PK\x03\x04":
                            raise SystemExit(f"a zip inside a zip: {n}")
                        if not member.startswith(IMAGE):
                            yield f"{os.path.relpath(p, root)} > {n}", member
            elif not data.startswith(IMAGE):
                yield os.path.relpath(p, root), data
def readings(data):
    # The bytes as they are, and, for text that looks like UTF-16 (a byte-order mark, or many zero bytes),
    # the same text decoded both ways, so an address written in UTF-16 is found too.
    yield data
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data.count(b"\x00") > len(data) // 4:
        for enc in ("utf-16-le", "utf-16-be"):
            yield data.decode(enc, "replace").encode("utf-8", "replace")
n = 0
for name, raw in texts(sys.argv[1]):
  for data in readings(raw):
    data = data.replace(b"%40", b"@").replace(b"%2540", b"@")
    for rx, kind in ((EMAIL, "an e-mail address"), (PHONE, "a phone number"), (INTL, "a phone number")):
        for m in rx.finditer(data):
            if FRAME.fullmatch(m.group()):
                continue  # Playwright's own name for a screencast frame (page@<hash>-<time>.jpeg), not an address
            n += 1
            print(f"{kind} in {name}")
print(n)
PY2
)
  count=$(printf '%s\n' "$hits" | tail -1)
  if ! printf '%s' "$count" | grep -qx '[0-9][0-9]*'; then bad "$(basename "$d"): couldn't search (the search stopped with an error)"
  elif [ "$count" = "0" ]; then echo "   $(basename "$d"): none"; else bad "$(basename "$d"): $(printf '%s\n' "$hits" | sed '$d' | sort | uniq -c | tr -s ' ' | paste -sd ';' -)"; fi
done
echo
echo "2. When each failure was recorded: the start and end of every zip in its bundle (at any depth, whatever its name). A trace gives the clock time only"
echo "   at its start (wallTime) and times every later event from a counter (monotonicTime), so each trace"
echo "   file's end is its start plus its last event's counter time. Every trace file must end before Tom's"
echo "   first triage answer, $TRIAGE_FIRST (his last came at $TRIAGE_DONE; both times are the time stamps"
echo "   of his messages in the Claude Code session)."
for d in "$F"/failure-*; do
  # Every zip in the bundle, at any depth, told by its first bytes (PK), whatever its name.
  zips=$(cd "$F" && find "$(basename "$d")" -type f | sort | while IFS= read -r f; do [ "$(head -c 2 "$f")" = "PK" ] && echo "$f"; done)
  if [ -z "$zips" ]; then bad "$(basename "$d"): no trace zip"; continue; fi
  while IFS= read -r z; do
  t=$(python3 - "$F/$z" "$TRIAGE_FIRST" 2>/dev/null <<'PY'
import datetime, json, sys, zipfile
starts, ends, unanchored = [], [], 0
with zipfile.ZipFile(sys.argv[1]) as z:
    for n in z.namelist():
        if not n.endswith(".trace"):
            continue
        anchor, last = None, 0.0
        for line in z.read(n).decode("utf-8", "replace").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            if "wallTime" in e and "monotonicTime" in e and anchor is None:
                anchor = (float(e["wallTime"]), float(e["monotonicTime"]))
            for k in ("time", "startTime", "endTime", "monotonicTime"):
                v = e.get(k)
                if isinstance(v, (int, float)):
                    last = max(last, float(v))
        if anchor is None:
            if last:
                unanchored += 1
            continue
        starts.append(anchor[0])
        ends.append(anchor[0] + max(0.0, last - anchor[1]))
def show(ms):
    t = datetime.datetime.fromtimestamp(ms / 1000)
    return f"{t.strftime('%m-%d-%Y')} {t.strftime('%I:%M:%S %p').lstrip('0')}"
if starts and not unanchored:
    first = datetime.datetime.strptime(sys.argv[2], "%m-%d-%Y %I:%M:%S %p").timestamp() * 1000
    late = "late" if max(ends) >= first else "before"
    print(f"{late} {show(min(starts))} to {show(max(ends))}")
PY
)
  # The bundles hold Playwright's trace.zip and nothing else zipped; the privacy scan above opens only files
  # named .zip, so a zip under any other name could hide a secret from it.
  [ "$(basename "$z")" = "trace.zip" ] || bad "$z: a zip not named trace.zip"
  case "$t" in
    before\ *) echo "   $z: ${t#before }" ;;
    late\ *) bad "$z: ${t#late } - its trace runs to or past Tom's first triage answer" ;;
    *) bad "$z: no time stamp, or a trace file without a start time" ;;
  esac
  done <<EOF
$zips
EOF
done
echo
echo "3. The real demo app's saved orders"
ORDERS=participant/tests/playwright/demo-app/data/orders.json
if git cat-file -e "HEAD:$ORDERS" 2>/dev/null && changed=$(git status --porcelain -- demo-app 2>/dev/null) && [ -f demo-app/data/orders.json ]; then
  committed=$(git show "HEAD:$ORDERS" | shasum -a 256 | cut -c1-64)
  now=$(shasum -a 256 demo-app/data/orders.json | cut -c1-64)
  echo "   in Git:  $committed"
  echo "   on disk: $now"
  if [ "$committed" = "$now" ]; then echo "   byte-identical: yes"; else bad "byte-identical: NO"; fi
  n=$(printf '%s' "$changed" | grep -c .)
  if [ "$n" = "0" ]; then echo "   files changed under demo-app/: 0"; else bad "files changed under demo-app/: $n"; fi
else
  bad "couldn't check (Git or the file isn't available)"
fi
echo
echo "4. The saved ground truth against the answer key in tools/make-triage-failures.ts (its FAILURES list)"
key=$(mktemp)
if [ -f "$GT" ] && node tools/make-triage-failures.ts --print-truth > "$key" 2>/dev/null && [ -s "$key" ]; then
  for l in A B C D E F; do
    saved=$(awk -v h="## failure-$l" '$0==h{on=1} on&&/^## failure-/&&$0!=h{on=0} on' "$GT")
    fromkey=$(awk -v h="## failure-$l" '$0==h{on=1} on&&/^## failure-/&&$0!=h{on=0} on' "$key")
    if [ -n "$saved" ] && [ "$saved" = "$fromkey" ]; then echo "   failure-$l: the same"; else bad "failure-$l: DIFFERENT"; fi
  done
  if sed -n '/^## failure-A/,$p' "$GT" | cmp -s - "$key"; then echo "   all six sections, byte for byte: the same"; else bad "all six sections, byte for byte: DIFFERENT"; fi
else
  bad "couldn't compare (no ground truth, or the maker couldn't print its answer key)"
fi
rm -f "$key"
echo
echo "5. SHA-256 of every file in the six bundles (a link or anything else that isn't an ordinary file fails)"
links=$(cd "$F" && find . ! -type d ! -type f | sed 's#^\./##')
if [ -n "$links" ]; then
  while IFS= read -r l; do bad "not an ordinary file (a link?): $l"; done <<EOF
$links
EOF
fi
( cd "$F" && find . -type f | sort | sed 's#^\./##' | while IFS= read -r f; do
    echo "   $(shasum -a 256 "$f" | cut -c1-64)  $f"
  done )
echo
if [ "$problems" = "0" ]; then echo "RESULT: PASSED"; exit 0; else echo "RESULT: FAILED ($problems problem(s))"; exit 1; fi
