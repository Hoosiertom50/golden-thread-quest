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
#   2. when each failure was recorded (the start and end of every zip in each bundle, shown in US Eastern
#      time with its UTC offset; the end is worked out
#      from the start's clock time plus the last event's counter time), failing if any trace ends at or
#      after Tom's first triage answer (TRIAGE_FIRST below);
#   3. that the real demo app's saved orders (demo-app/data/orders.json) are byte-identical to the
#      version in the last commit before this quest's work (BASE below), and that nothing under demo-app/
#      has changed since then, committed or not;
#   4. that each failure's section of the saved ground truth is exactly what the failure maker's answer key
#      (its FAILURES list) writes. Only the header above the sections can differ: the maker's header wording
#      was changed after this ground truth was written;
#   5. the SHA-256 of every file in the six bundles, so a file changed or added later can be spotted.
# Ends with "RESULT: PASSED" and exit 0 only when every check passed; otherwise "RESULT: FAILED" and exit 1;
# exit 2 when run from the wrong folder.
F=../../evidence/playwright-failure-triage/playwright-attempt-014/failures
GT=../../context/playwright/ground-truth.md
# The last commit before this quest's work began (the review of the previous quest, 12-01-2026).
BASE=6bb5b6d
# When Tom gave his last triage answer: the time stamp of his message in the Claude Code session (that log
# isn't in this repository; triage-report.md gives the same time).
# Both are written with their UTC offset (US Eastern time, UTC-5 on that date), so the comparison means the
# same moment on any computer, whatever its own time zone; trace times are shown in that zone too.
TRIAGE_DONE="12-01-2026 12:49:22 PM -0500"
# When Tom gave his FIRST triage answer (failure-A), from the same session log. Every trace must end before it.
TRIAGE_FIRST="12-01-2026 12:47:32 PM -0500"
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
echo "   text file and every text file inside a zip, read as UTF-8 and, where it looks like UTF-16, as UTF-16, and with JSON escapes undone (files are told apart by content, not name). Not searched: images, and digits run together"
echo "   (traces are full of 10-digit time stamps)."
for d in "$F"/failure-*; do
  # A crash's details (which name files on this computer) go to the screen, not the log.
  hits=$(python3 - "$d" 2>/dev/null <<'PY2'
import io, os, re, struct, sys, zipfile
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
FRAME = re.compile(rb"page@[0-9a-f]{32}-\d{13}\.jpeg")
INTL = re.compile(rb"(?<![\w+])\+\d{1,3}[ .-]?\(?\d{1,4}\)?(?:[ .-]?\d{2,4}){2,4}\b")
PHONE = re.compile(rb"(?<![\d.$])(?:\(\d{3}\) ?|\b\d{3}[-. ])\d{3}[-. ]\d{4}\b")
IMAGE = (b"\x89PNG", b"\xff\xd8\xff", b"RIFF", b"GIF8")  # PNG, JPEG, WebP, GIF: told by content, not name
COMPRESSED = (b"\x1f\x8b", b"BZh", b"7z\xbc\xaf", b"\xfd7zXZ")  # gzip, bzip2, 7-Zip, xz: never readable here
def unlisted(path):
    # Bytes in a zip that none of its listed entries covers: an entry left out of the zip's index is read by no
    # scan that goes by the index (this one and the credential scan alike), so the listed entries must fill the
    # file from its first byte to the index, with no gap.
    data = open(path, "rb").read()
    with zipfile.ZipFile(path) as z:
        infos = sorted(z.infolist(), key=lambda i: i.header_offset)
        start_dir = z.start_dir
    pos = 0
    for i in infos:
        h = i.header_offset
        if h != pos or data[h:h + 4] != b"PK\x03\x04":
            return True
        name_len, extra_len = struct.unpack("<HH", data[h + 26:h + 30])
        pos = h + 30 + name_len + extra_len + i.compress_size
        if i.flag_bits & 0x08:  # a data descriptor: Playwright's traces have none, and no scan reads its bytes
            return True
    return pos != start_dir
def texts(root):
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            # the file's own path too, in case a name carries personal data
            yield os.path.relpath(p, root) + " (its path)", os.path.relpath(p, root).encode("utf-8", "replace")
            with open(p, "rb") as fh:
                data = fh.read()
            if data.startswith(COMPRESSED):
                raise SystemExit(f"a compressed file that isn't a zip: {os.path.relpath(p, root)}")
            if zipfile.is_zipfile(p):  # a zip, whatever its name and wherever it starts in the file
                if unlisted(p):
                    raise SystemExit(f"a zip with bytes no listed entry covers: {os.path.relpath(p, root)}")
                # Each entry's name, extra fields and comment too (from the index and from its local header):
                # they're stored as plain text outside any member's contents. Each is searched on its own, so
                # neighbouring bytes can't run into a match.
                with zipfile.ZipFile(p) as z:
                    where = os.path.relpath(p, root) + " (an entry's name, fields or comment)"
                    for i in z.infolist():
                        h = i.header_offset
                        name_len, extra_len = struct.unpack("<HH", data[h + 26:h + 30])
                        for part in (i.filename.encode("utf-8", "replace"), i.extra, i.comment,
                                     data[h + 30:h + 30 + name_len], data[h + 30 + name_len:h + 30 + name_len + extra_len]):
                            if part:
                                yield where, part
                    if z.comment:
                        yield os.path.relpath(p, root) + " (the zip's comment)", z.comment
                with zipfile.ZipFile(p) as z:
                    # Two entries with the same name: reading by name gives only the last, so refuse them, and
                    # read every entry itself rather than by name.
                    if len(set(z.namelist())) != len(z.namelist()):
                        raise SystemExit(f"a zip with two entries of the same name: {os.path.relpath(p, root)}")
                    for info in z.infolist():
                        n = info.filename
                        member = z.read(info)
                        # Each member gets the same tests as a file: no zip (wherever it starts) and no
                        # other compressed data inside a zip, since neither scan would read it.
                        if zipfile.is_zipfile(io.BytesIO(member)):
                            raise SystemExit(f"a zip inside a zip: {n}")
                        if member.startswith(COMPRESSED):
                            raise SystemExit(f"compressed data inside a zip: {n}")
                        if b"PK\x03\x04" in member and not member.startswith(IMAGE):
                            raise SystemExit(f"a damaged zip inside a zip: {n}")
                        if not member.startswith(IMAGE):
                            yield f"{os.path.relpath(p, root)} > {n}", member
            elif not data.startswith(IMAGE):
                # A zip's start marker in a file that isn't a readable zip: a damaged or cut-off zip, whose
                # compressed contents neither scan could read.
                if b"PK\x03\x04" in data:
                    raise SystemExit(f"a damaged zip: {os.path.relpath(p, root)}")
                yield os.path.relpath(p, root), data
def readings(data):
    # The bytes as they are, and, for text that looks like UTF-16 (a byte-order mark, or many zero bytes),
    # the same text decoded both ways, so an address written in UTF-16 is found too.
    yield data
    variants = [data]
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data.count(b"\x00") > len(data) // 4:
        for enc in ("utf-16-le", "utf-16-be"):
            v = data.decode(enc, "replace").encode("utf-8", "replace")
            variants.append(v)
            yield v
    # JSON escapes ("\u0040" for @, "\/" for /), also escaped again inside a serialized body (as in a trace's
    # network records): undone up to three times, so an escaped address is found too.
    for v in variants:
        for _ in range(3):
            if b"\\u" not in v and b"\\/" not in v:
                break
            v = re.sub(rb"\\+u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)).encode("utf-8", "replace"), v)
            v = re.sub(rb"\\+/", b"/", v)
            yield v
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
  # Every zip in the bundle, at any depth, whatever its name: whatever Python's zip reader accepts (so a zip
  # with bytes in front of it counts), plus any other file holding a zip's start marker (a damaged zip).
  zips=$(cd "$F" && python3 -c 'import os, sys, zipfile
for dp, _, fs in os.walk(sys.argv[1]):
    for f in fs:
        p = os.path.join(dp, f)
        if zipfile.is_zipfile(p) or (b"PK\x03\x04" in open(p, "rb").read() and not open(p, "rb").read(4).startswith((b"\x89PNG", b"\xff\xd8\xff", b"RIFF", b"GIF8"))):
            print(p)' "$(basename "$d")" | sort)
  if [ -z "$zips" ]; then bad "$(basename "$d"): no trace zip"; continue; fi
  while IFS= read -r z; do
  t=$(python3 - "$F/$z" "$TRIAGE_FIRST" 2>/dev/null <<'PY'
import datetime, json, sys, zipfile
starts, ends, unanchored = [], [], 0
with zipfile.ZipFile(sys.argv[1]) as z:
    if len(set(z.namelist())) != len(z.namelist()):
        sys.exit(0)  # two entries of the same name: no time printed, so the check fails below
    for info in z.infolist():
        n = info.filename
        if not n.endswith(".trace"):
            continue
        anchor, last = None, 0.0
        for line in z.read(info).decode("utf-8", "replace").splitlines():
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
first_at = datetime.datetime.strptime(sys.argv[2], "%m-%d-%Y %I:%M:%S %p %z")  # an exact moment, with its offset
def show(ms):
    t = datetime.datetime.fromtimestamp(ms / 1000, first_at.tzinfo)  # in the same zone as the answer times
    return f"{t.strftime('%m-%d-%Y')} {t.strftime('%I:%M:%S %p').lstrip('0')} {t.strftime('%z')}"
if starts and not unanchored:
    first = first_at.timestamp() * 1000
    late = "late" if max(ends) >= first else "before"
    print(f"{late} {show(min(starts))} to {show(max(ends))}")
PY
)
  # The bundles hold Playwright's trace.zip and nothing else zipped; the credential scan in section 1
  # (failure-evidence-check.ts) opens only files named .zip, so a zip under any other name could hide a
  # secret from it.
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
echo "3. The real demo app's saved orders, against the last commit before this quest's work ($BASE)"
# Compared with that fixed commit, not with HEAD: after the hand-in commit, HEAD would hold whatever is on
# disk, so a changed file would look unchanged.
ORDERS=participant/tests/playwright/demo-app/data/orders.json
if [ -f demo-app/data/orders.json ] && git cat-file -e "$BASE:$ORDERS" 2>/dev/null \
   && since=$(git diff --name-only "$BASE" -- demo-app 2>/dev/null) \
   && status=$(git status --porcelain --untracked-files=all -- demo-app 2>/dev/null); then
  untracked=$(printf '%s\n' "$status" | grep '^??')
  committed=$(git show "$BASE:$ORDERS" | shasum -a 256 | cut -c1-64)
  now=$(shasum -a 256 demo-app/data/orders.json | cut -c1-64)
  echo "   at $BASE: $committed"
  echo "   on disk:       $now"
  if [ "$committed" = "$now" ]; then echo "   byte-identical: yes"; else bad "byte-identical: NO"; fi
  n=$(printf '%s\n%s' "$since" "$untracked" | grep -c .)
  if [ "$n" = "0" ]; then echo "   files changed or added under demo-app/ since then (committed or not): 0"; else bad "files changed or added under demo-app/ since then: $n"; fi
else
  bad "couldn't check (Git, the commit $BASE or the file isn't available)"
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
