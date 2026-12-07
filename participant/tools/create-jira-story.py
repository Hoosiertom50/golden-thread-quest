#!/usr/bin/env python3
"""Create one previewed, person-approved story in a Jira sandbox and record its key locally.

Part of the jira-create-story quest. Run from the repository root, in a terminal where GTQ_JIRA_SITE,
GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN (read-only) are loaded, and, for create only, GTQ_JIRA_WRITE_TOKEN
(read -rs NAME && export NAME):

  .venv/bin/python participant/tools/create-jira-story.py site-fingerprint
  .venv/bin/python participant/tools/create-jira-story.py preview <draft.md>
  .venv/bin/python participant/tools/create-jira-story.py create <draft.md>

Decided by Tom Carter; built with Claude (Claude Code), 12-07-2026.

site-fingerprint: prints the first 12 hex characters of the SHA-256 of GTQ_JIRA_SITE, for the sandbox
  allowlist (participant/context/jira/sandbox-allowlist.md). No request is made.

preview: (1) the allowlist: the site's fingerprint and the draft's project must be one row of it, checked
  before any request to Jira; (2) quest 36's preview, unchanged (participant/tools/preview-jira-story.py):
  citations, Jira's required fields and our team rules, the permission check, the duplicate search, the
  exact payload, a before-and-after snapshot and GET requests only; (3) one label added by this tool, the
  marker gtq-<8 hex> (from the SHA-256 of quest 36's payload), so the story can be found in Jira again if
  its key is never recorded; (4) the final payload, its SHA-256, and the preview's fingerprint: the
  SHA-256 of the site fingerprint, the project, the payload's SHA-256 and the preview's time. Its first 8
  characters are the confirmation code. The preview record is saved locally
  (participant/context/jira/new-story/create-preview.json). Nothing is sent.

create: refuses, with nothing sent, when the project or site is not on the allowlist, the preview is
  older than 15 minutes (or from the future), the payload rebuilt now differs from the one previewed, the
  preview record was edited, or the person doesn't type the code (or isn't at a terminal, or is an agent).
  Before asking, it checks for an earlier result: the local result record (participant/context/jira/
  results/create-story.md) for this payload, then a read-only Jira search for the marker. If the story
  already exists, it is matched by its identifier, read back and compared, and nothing is sent. Otherwise,
  after the code, it makes one POST /rest/api/3/issue with the write token, writes the key and identifier
  to the result record at once, reads the story back by its identifier and compares it with the preview
  field for field (participant/context/jira/new-story/linked.md). A create with no answer (a timeout) or
  a server error (5xx) is never retried: its outcome is unknown. A local note (new-story/create-pending.json),
  written just before the POST, keeps a second create from being sent until the next create finds the story
  by its marker (Jira's search can lag behind a create) or a person checks Jira and removes the note. The
  note names its site fingerprint and project; a note for another site or project refuses the create.
  The description is compared as a whole document (formatting and links too), not only its words.

Exit codes: 0 done (previewed, created, or already created and matched); 1 refused, nothing sent;
2 couldn't run or couldn't finish (the output says what was and wasn't done).
"""
import base64
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

VERSION = "1.4.0"
HERE = Path(__file__).resolve().parent


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


q36 = _load("preview_jira_story", "preview-jira-story.py")   # quest 36's preview, used unchanged
q32, q35, cat, obj = q36.q32, q36.q35, q36.cat, q36.obj
say, shown = q36.say, q36.shown

ROOT = cat.ROOT
NEW_STORY = ("participant", "context", "jira", "new-story")
ALLOWLIST = ("participant", "context", "jira", "sandbox-allowlist.md")
PREVIEW_PAYLOAD = NEW_STORY + ("payload-create.md",)       # quest 36's payload file for this quest (not its own)
PREVIEW_RECORD = NEW_STORY + ("create-preview.json",)
PENDING = NEW_STORY + ("create-pending.json",)              # a create sent whose outcome isn't known yet
LINKED = NEW_STORY + ("linked.md",)
RESULT = ("participant", "context", "jira", "results", "create-story.md")
EXPIRES_MINUTES = 15
ALLOW_ROW = re.compile(r"\|\s*([0-9a-f]{12})\s*\|\s*([A-Z][A-Z0-9_]{1,9})\s*\|\s*")
MARKER = re.compile(r"gtq-[0-9a-f]{8}")
CODE = re.compile(r"[0-9a-f]{8}")
READ_FIELDS = "project,issuetype,summary,description,labels,parent,reporter,created"


class Refused(Exception):
    pass


class CannotRun(Exception):
    pass


ERRORS = (CannotRun, q36.CannotRun, cat.CannotRun, q32.CannotRun, q35.CannotRun)


def rel(parts: tuple[str, ...]) -> str:
    return "/".join(parts)


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def local(t: dt.datetime) -> str:
    t = t.astimezone()
    off = t.strftime("%z")
    return f"{t.strftime('%m-%d-%Y')} {t.strftime('%I:%M:%S %p').lstrip('0')} (UTC{off[:3]}:{off[3:]})"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- files

def read_file(parts: tuple[str, ...]) -> bytes | None:
    """An ordinary file with one name, or None if absent; anything else (a link, a folder) can't be used."""
    path = ROOT.joinpath(*parts)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise CannotRun(f"{rel(parts)} isn't an ordinary file with one name")
    return path.read_bytes()


def write_file(parts: tuple[str, ...], text: str) -> None:
    """Writes the whole file through a temporary file in the same folder, then renames it into place."""
    folder = ROOT.joinpath(*parts[:-1])
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink() or ROOT.joinpath(*parts).is_symlink():
        raise OSError("a link where a folder or file should be")
    tmp = folder / f".{parts[-1]}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, ROOT.joinpath(*parts))


def write_checked(parts: tuple[str, ...], text: str) -> None:
    """A file holding values read back from Jira: every private value (site, e-mail, tokens, cloud ID) is
    replaced by its placeholder first; a file that would still hold one in another form isn't written."""
    text = q32.hide(text)
    if q32.leftovers(text):
        raise CannotRun(f"{rel(parts)} would hold a private value in another form, so it wasn't written")
    write_file(parts, text)


# ---------------------------------------------------------------- the allowlist

def site_fingerprint() -> str:
    site = os.environ.get("GTQ_JIRA_SITE", "").strip().lower()
    if not q32.SITE.fullmatch(site):
        raise CannotRun("load GTQ_JIRA_SITE (only the part before .atlassian.net) first")
    return sha(site.encode())[:12]


def draft_project(draft: str) -> str:
    """The draft's 'project:' line, read locally (before any request)."""
    parts = q35.place(draft, NEW_STORY, "the draft")
    data = q35.read_file(parts)
    if data is None:
        raise CannotRun(f"{draft} doesn't exist")
    for line in data.decode("utf-8", "replace").split("\n"):
        m = re.fullmatch(r"project: ?(.*)", line.rstrip("\r"))
        if m:
            return m.group(1).strip()
    return ""


def check_allowlist(site_fp: str, project: str) -> None:
    data = read_file(ALLOWLIST)
    if data is None:
        raise Refused(f"there is no sandbox allowlist ({rel(ALLOWLIST)}): nothing may be written anywhere")
    rows = {(m.group(1), m.group(2)) for line in data.decode("utf-8", "replace").split("\n")
            if (m := ALLOW_ROW.match(line.strip()))}
    if (site_fp, project) not in rows:
        sites = sorted({s for s, _ in rows})
        why = ("this site isn't on it" if site_fp not in sites else
               f"project {shown(project) or '(none)'} isn't on it for this site")
        raise Refused(f"the sandbox allowlist ({rel(ALLOWLIST)}) has no row for site {site_fp} and project "
                      f"{shown(project) or '(none)'}: {why}. Checked before any request to Jira")
    say(f"Sandbox allowlist: site {site_fp} with project {project} is on {rel(ALLOWLIST)} "
        f"({len(rows)} row(s)); checked before any request to Jira.")


def show_site_on_screen() -> None:
    """The real site name, for the person at the terminal only: written to the terminal itself, never to
    the output a log keeps."""
    try:
        with open("/dev/tty", "w") as tty:
            tty.write(f"(on this screen only, never saved) Jira site: "
                      f"{os.environ.get('GTQ_JIRA_SITE', '').strip().lower()}.atlassian.net\n")
    except OSError:
        pass


# ---------------------------------------------------------------- the preview

def quest36_preview(draft: str, base: str) -> dict:
    """Quest 36's preview, unchanged, writing its payload to payload-create.md. Returns quest 36's exact
    payload as JSON, read back from that file (whose SHA-256 must be the one the file states)."""
    code = q36.preview(draft, PREVIEW_PAYLOAD, base)
    if code == 1:
        raise Refused("quest 36's preview refused the draft (the reason is above)")
    if code != 0:
        raise CannotRun("quest 36's preview didn't complete (above)")
    text = (read_file(PREVIEW_PAYLOAD) or b"").decode("utf-8")
    stated = re.search(r"^## The exact payload \(SHA-256 `([0-9a-f]{64})`\)$", text, re.M)
    body = re.search(r"```json\n(.*?)\n```", text, re.S)
    if not stated or not body or sha((body.group(1) + "\n").encode()) != stated.group(1):
        raise CannotRun(f"{rel(PREVIEW_PAYLOAD)} doesn't hold the payload quest 36's preview just wrote")
    return json.loads(body.group(1))


def final_payload(payload36: dict) -> tuple[dict, bytes, str]:
    """Quest 36's payload plus the marker label; the exact bytes create sends."""
    marker = "gtq-" + sha(q36.payload_bytes(payload36))[:8]
    payload = json.loads(json.dumps(payload36))
    fields = payload["fields"]
    fields["labels"] = [l for l in fields.get("labels", []) if not MARKER.fullmatch(l)] + [marker]
    return payload, q36.payload_bytes(payload), marker


def fingerprint_of(site_fp: str, project: str, payload_sha: str, previewed_at: str) -> str:
    joined = json.dumps({"site": site_fp, "project": project, "payload_sha256": payload_sha,
                         "previewed_at": previewed_at}, sort_keys=True, separators=(",", ":"))
    return sha(joined.encode())


def cmd_preview(draft: str) -> int:
    site_fp = site_fingerprint()
    check_allowlist(site_fp, draft_project(draft))   # before connecting: a refused project costs no request
    base = q32.connect()
    show_site_on_screen()
    say(f"Jira site: <site>.atlassian.net (site fingerprint {site_fp}: the first 12 hex characters of the SHA-256 "
        "of the site name; the name itself is shown on the person's screen only)")
    say("")
    say("== Quest 36's preview (participant/tools/preview-jira-story.py, unchanged)")
    payload36 = quest36_preview(draft, base)
    payload, body, marker = final_payload(payload36)
    payload_sha = sha(body)
    previewed_at = utc_now().isoformat().replace("+00:00", "Z")
    fp = fingerprint_of(site_fp, payload["fields"]["project"]["key"], payload_sha, previewed_at)
    say("")
    say("== Added by create-jira-story.py")
    say(f"Marker label added so the story can be found again if its key is never recorded: {marker} "
        "(gtq- and the first 8 hex characters of the SHA-256 of quest 36's payload above)")
    say(f"Target: <site>.atlassian.net (site fingerprint {site_fp}), project {payload['fields']['project']['key']}, "
        f"POST {q36.API}/rest/api/3/issue")
    say("The exact payload a confirmed create sends, byte for byte (quest 36's plus the marker label):")
    for line in body.decode("utf-8").rstrip("\n").split("\n"):
        say("  " + line)
    say(f"SHA-256 of the exact payload: {payload_sha}")
    say(f"Previewed at {previewed_at} (UTC) = {local(dt.datetime.fromisoformat(previewed_at.replace('Z', '+00:00')))}; "
        f"expires {EXPIRES_MINUTES} minutes later.")
    say(f"Preview fingerprint (SHA-256 of the site fingerprint, project, payload SHA-256 and preview time): {fp}")
    say(f"CONFIRMATION CODE: {fp[:8]} (type it at the create step, in this terminal, within {EXPIRES_MINUTES} minutes)")
    record = {"tool": f"create-jira-story.py {VERSION}", "draft": rel(q35.place(draft, NEW_STORY, "the draft")),
              "site_fingerprint": site_fp, "project": payload["fields"]["project"]["key"], "marker": marker,
              "payload_sha256": payload_sha, "previewed_at": previewed_at, "fingerprint": fp,
              "payload": payload}
    text = json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if q32.leftovers(text) or q32.hide(text) != text:
        raise Refused("the preview record would hold a private value (the site name, the sign-in e-mail or a token)")
    write_file(PREVIEW_RECORD, text)
    say(f"Preview record: {rel(PREVIEW_RECORD)} written (local only).")
    say("Nothing was sent: every request in this run was a GET (listed above by quest 36's preview).")
    say(f"RESULT: previewed; code {fp[:8]}; nothing written to Jira")
    return 0


# ---------------------------------------------------------------- create

def register_write_token() -> None:
    """Registers the write token (if loaded) for hiding, before anything is printed or written, on every
    command: a value Jira or a file echoes back is then hidden on read-only paths too."""
    token = os.environ.get("GTQ_JIRA_WRITE_TOKEN", "").strip()
    if not token:
        return
    q32.SECRETS[token] = "<write token>"
    q32.TOKEN_PIECES.extend(token[i:i + 16] for i in range(0, len(token) - 15))
    email = os.environ.get("GTQ_JIRA_EMAIL", "").strip()
    if email:
        q32.SECRETS[base64.b64encode(f"{email}:{token}".encode()).decode()] = "<encoded sign-in>"


def write_token() -> str:
    token = os.environ.get("GTQ_JIRA_WRITE_TOKEN", "").strip()
    if len(token) < 32 or any(c.isspace() for c in token):
        raise CannotRun("load GTQ_JIRA_WRITE_TOKEN (read -rs GTQ_JIRA_WRITE_TOKEN && export GTQ_JIRA_WRITE_TOKEN)")
    return token


def post(base: str, path: str, body: bytes, token: str) -> tuple[int | None, bytes]:
    """The one write. Returns (status, answer), or (None, b'') when no answer came (the outcome is unknown)."""
    q32.REQUESTS.append(f"POST {q36.API}{path}")
    pair = f"{os.environ['GTQ_JIRA_EMAIL']}:{token}".encode()
    request = urllib.request.Request(base + path, data=body, method="POST", headers={
        "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "gtq-create-jira-story",
        "Authorization": "Basic " + base64.b64encode(pair).decode()})
    try:
        with q32.OPENER.open(request, timeout=30) as response:
            return response.status, response.read(1_000_001)
    except urllib.error.HTTPError as error:
        return error.code, b""   # the answer's body is not kept: it can echo what was sent
    except (urllib.error.URLError, TimeoutError, OSError):
        return None, b""


def ask_code() -> str | None:
    """The code, typed by a person at this terminal; None when no person can answer here."""
    if os.environ.get("CLAUDECODE") or not sys.stdin.isatty():
        return None
    try:
        sys.stdout.flush()
        with open("/dev/tty", "w") as screen, open("/dev/tty") as keys:   # prompt and code stay out of the log
            screen.write("Type the confirmation code to create the story, or press Enter to stop: ")
            screen.flush()
            return keys.readline().strip()
    except OSError:
        return None


def confirmer_name() -> str:
    try:
        name = subprocess.run(["git", "config", "user.name"], cwd=ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    if not re.fullmatch(r"[^\W\d_](?:[^\W\d_]|[ .'-]){0,79}", name):
        raise CannotRun("set your name in Git first (git config user.name \"Your Name\"): it is recorded as the confirmer")
    return name


def adf_text(value) -> str | None:
    """The text of a description in the one-paragraph form the payload sends; None for any other shape."""
    doc = obj(value)
    content = doc.get("content")
    if doc.get("type") != "doc" or not isinstance(content, list) or len(content) != 1:
        return None
    para = obj(content[0])
    parts = para.get("content")
    if para.get("type") != "paragraph" or not isinstance(parts, list) or len(parts) != 1:
        return None
    text = obj(parts[0])
    return text.get("text") if text.get("type") == "text" and isinstance(text.get("text"), str) else None


def adf_canon(value):
    """A description document as compared: the whole document (text, formatting, links, structure), with only the
    node IDs Jira may add on its own (attrs.localId) left out. JSON key order doesn't matter (sort_keys)."""
    def strip(v):
        if isinstance(v, list):
            return [strip(x) for x in v]
        if not isinstance(v, dict):
            return v
        out = {}
        for k, x in v.items():
            if k == "attrs" and isinstance(x, dict):
                x = {a: y for a, y in x.items() if a != "localId"}
                if not x:
                    continue
            out[k] = strip(x)
        return out
    return json.dumps(strip(value), sort_keys=True, ensure_ascii=False)


def compare(payload: dict, issue: dict, reporter_sent: bool) -> list[tuple[str, str, str, bool]]:
    """(field, previewed, read back, same) for every field the payload sends. The description is the same only
    if its whole document is (formatting and links included), not just its words."""
    want, got = payload["fields"], obj(issue.get("fields"))
    want_text = adf_text(want["description"]) or ""
    got_text = adf_text(got.get("description"))
    same_doc = adf_canon(want["description"]) == adf_canon(got.get("description"))
    if got_text is None:
        got_text = "(not one plain paragraph)"
    elif not same_doc and got_text == want_text:
        got_text += " (same words, different formatting or structure)"
    rows = [("project", want["project"]["key"], str(obj(got.get("project")).get("key"))),
            ("issue type", f"ID {want['issuetype']['id']}", f"ID {obj(got.get('issuetype')).get('id')}"),
            ("summary", want["summary"], str(got.get("summary"))),
            ("description", want_text, got_text),
            ("labels", ", ".join(sorted(want.get("labels", []))),
             ", ".join(sorted(l for l in got.get("labels") or [] if isinstance(l, str))))]
    if "parent" in want:
        rows.append(("parent", want["parent"]["key"], str(obj(got.get("parent")).get("key"))))
    if reporter_sent:
        rows.append(("reporter", want["reporter"]["id"], str(obj(got.get("reporter")).get("accountId"))))
    return [(n, w, g, same_doc if n == "description" else w == g) for n, w, g in rows]


def read_back(base: str, issue_id: str) -> dict:
    return q36.jira(base, f"/rest/api/3/issue/{quote(issue_id)}?fields={READ_FIELDS}")


def result_text(key: str, issue_id: str, record: dict, created: str, confirmed: str, how: str) -> str:
    return "\n".join([
        "# Result: the story created by the jira-create-story quest", "",
        f"Written by `participant/tools/create-jira-story.py` {VERSION}. One row per created story; a later create "
        "of the same payload reads this record first and sends nothing.", "",
        "| Key | Identifier | Project | Site | Created (Jira) | Recorded | Confirmed by | Payload SHA-256 | Marker | How |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        f"| {key} | {issue_id} | {record['project']} | <site> ({record['site_fingerprint']}) | {created} | "
        f"{utc_now().isoformat().replace('+00:00', 'Z')} | {confirmed} | `{record['payload_sha256']}` | "
        f"{record['marker']} | {how} |", ""])


def recorded_result() -> dict | None:
    data = read_file(RESULT)
    if data is None:
        return None
    for line in data.decode("utf-8", "replace").split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 10 and q36.cat.KEY.fullmatch(cells[0]) and re.fullmatch(r"[1-9][0-9]{0,17}", cells[1]):
            site = re.fullmatch(r"<site> \(([0-9a-f]{12})\)", cells[3])
            return {"key": cells[0], "id": cells[1], "project": cells[2], "site": site.group(1) if site else "",
                    "payload_sha256": cells[7].strip("`"), "marker": cells[8]}
    raise CannotRun(f"{rel(RESULT)} exists but holds no result row; look at it before creating anything")


def linked_text(record: dict, key: str, issue_id: str, rows, matched_by: str) -> str:
    L = ["# The new story, linked to Jira", "",
         f"The local draft `{record['draft']}` was created in Jira as **{key}** (identifier **{issue_id}**), on "
         f"<site> (site fingerprint {record['site_fingerprint']}), project {record['project']}. Written by "
         f"`participant/tools/create-jira-story.py` {VERSION}.", "",
         f"- **Matched by identifier:** {matched_by}",
         f"- **Preview fingerprint:** `{record['fingerprint']}` (code {record['fingerprint'][:8]}), previewed at "
         f"{record['previewed_at']}",
         f"- **Payload SHA-256:** `{record['payload_sha256']}`; marker label {record['marker']}", "",
         "## Read back and compared with the preview, field for field", "",
         "| Field | Previewed (sent) | Read back from Jira | Same |", "| --- | --- | --- | --- |"]
    for name, want, got, same in rows:
        L.append(f"| {name} | {cat.cell(want)} | {cat.cell(got)} | {'yes' if same else 'NO'} |")
    L += ["", "Labels are compared as a set (Jira may list them in another order). The description is compared as a "
          "whole document (formatting and links too), leaving out only the node IDs Jira may add. Fields the payload doesn't "
          "send (key, status, created time) are filled in by Jira and aren't part of the comparison.", ""]
    return "\n".join(L)


def link_and_compare(base: str, record: dict, key: str, issue_id: str, how: str, write: bool = True) -> tuple[bool, str]:
    issue = read_back(base, issue_id)
    if str(issue.get("id")) != issue_id or issue.get("key") != key:
        raise CannotRun(f"reading identifier {issue_id} back gave {shown(issue.get('key'))} (id {shown(issue.get('id'))}), "
                        f"not {key}")
    rows = compare(record["payload"], issue, "reporter" in record["payload"]["fields"])
    say(f"Read back by identifier: GET /rest/api/3/issue/{issue_id} returned {key} (id {issue_id}).")
    say("Field-for-field comparison with the preview:")
    for name, want, got, same in rows:
        say(f"  {name}: {'same' if same else 'DIFFERENT'} (previewed {shown(want)!r}; read back {shown(got)!r})")
    created = str(obj(issue.get("fields")).get("created") or "not given")
    if write:
        text = linked_text(record, key, issue_id, rows,
                           f"GET /rest/api/3/issue/{issue_id} returned key {key} and identifier {issue_id} ({how})")
        write_checked(LINKED, text)
        say(f"Local story file: {rel(LINKED)} written (key {key}, identifier {issue_id}, comparison).")
    return all(same for *_, same in rows), shown(created)


def load_preview_record(draft: str, site_fp: str) -> dict:
    data = read_file(PREVIEW_RECORD)
    if data is None:
        raise Refused("there is no preview record: run preview first")
    try:
        record = json.loads(data)
        payload_sha = sha(q36.payload_bytes(record["payload"]))
        fp = fingerprint_of(record["site_fingerprint"], record["project"], record["payload_sha256"], record["previewed_at"])
        when = dt.datetime.fromisoformat(record["previewed_at"].replace("Z", "+00:00"))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refused("the preview record can't be read: run preview again") from None
    if payload_sha != record["payload_sha256"] or fp != record.get("fingerprint"):
        raise Refused("the preview record was changed after the preview (its fingerprint no longer matches): run preview again")
    if record["site_fingerprint"] != site_fp:
        raise Refused("the preview was made for another Jira site")
    age = (utc_now() - when).total_seconds()
    if age < -60:
        raise Refused("the preview's time is in the future (the clock or the record is wrong): run preview again")
    if age > EXPIRES_MINUTES * 60:
        raise Refused(f"the preview expired: it was made at {record['previewed_at']} (UTC), {int(age // 60)} minutes ago, "
                      f"and a preview is good for {EXPIRES_MINUTES} minutes. Run preview again")
    record["age"] = int(age)
    return record


def marker_search(base: str, marker: str) -> list[tuple[str, str]]:
    jql = quote(f'project = {q36.PROJECT} AND labels = "{marker}"')
    page = q36.jira(base, f"/rest/api/3/search/jql?jql={jql}&fields=summary&maxResults=10")
    found = []
    for issue in page.get("issues") if isinstance(page.get("issues"), list) else []:
        key, iid = obj(issue).get("key"), str(obj(issue).get("id"))
        if isinstance(key, str) and cat.KEY.fullmatch(key) and re.fullmatch(r"[1-9][0-9]{0,17}", iid):
            found.append((key, iid))
    return found


def pending_note() -> dict | None:
    """The note of a create whose outcome is unknown: None if there is none, {} if it can't be read as one."""
    raw = read_file(PENDING)
    if raw is None:
        return None
    try:
        note = json.loads(raw)
    except ValueError:
        return {}
    return note if isinstance(note, dict) else {}


def clear_pending() -> None:
    try:
        ROOT.joinpath(*PENDING).unlink()
    except FileNotFoundError:
        pass


LOCK: list[int] = []   # held for the whole create run


def one_create_at_a_time() -> None:
    """Two creates at once could both pass the checks and both send; the second one is refused instead."""
    fd = os.open(ROOT.joinpath(*NEW_STORY), os.O_RDONLY | os.O_DIRECTORY)   # the folder itself: no lock file left behind
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise Refused("another create is running in this repository; wait for it to finish (one create at a time)") from None
    LOCK.append(fd)


def cmd_create(draft: str) -> int:
    one_create_at_a_time()
    site_fp = site_fingerprint()
    check_allowlist(site_fp, draft_project(draft))   # before connecting: a refused project costs no request
    record = load_preview_record(draft, site_fp)
    say(f"Preview record: fingerprint {record['fingerprint']}, previewed at {record['previewed_at']} (UTC), "
        f"{record['age'] // 60} min {record['age'] % 60} s ago (good for {EXPIRES_MINUTES} minutes).")
    earlier = recorded_result()
    if earlier and (earlier["site"] != site_fp or earlier["project"] != record["project"]):
        raise Refused(f"{rel(RESULT)} records {earlier['key']} on site {earlier['site'] or '(unreadable)'}, project "
                      f"{shown(earlier['project'])}, not this site ({site_fp}) and project ({record['project']}): look at it "
                      "before creating anything")
    note = pending_note()
    if note is not None and (note.get("site") != site_fp or note.get("project") != record["project"]):
        raise Refused(f"{rel(PENDING)} is an earlier create whose outcome is unknown, sent to site "
                      f"{shown(note.get('site') or '(not recorded)')}, project {shown(note.get('project') or '(not recorded)')}, "
                      f"not this site ({site_fp}) and project ({record['project']}). Resolve it there first (run create "
                      "on that site, or look for its marker label in Jira by hand); nothing was sent")
    base = q32.connect()
    show_site_on_screen()
    say(f"Jira site: <site>.atlassian.net (site fingerprint {site_fp}); project {record['project']}")
    if earlier and earlier["payload_sha256"] == record["payload_sha256"]:
        say(f"Already created: {rel(RESULT)} records {earlier['key']} (identifier {earlier['id']}) for this exact "
            "payload. Nothing will be sent; matching it to Jira by identifier instead.")
        missing = read_file(LINKED) is None   # e.g. the read-back after the create failed: write it now
        same, _ = link_and_compare(base, record, earlier["key"], earlier["id"],
                                   "read back on a later run: the read-back after the create didn't finish", write=missing)
        say(f"Local files left as they were ({rel(RESULT)}{'' if missing else ', ' + rel(LINKED)}): a rerun changes "
            "nothing" + (f", except writing {rel(LINKED)}, which was missing." if missing else "."))
        say("Requests made: " + "; ".join(q32.REQUESTS))
        posts = [r for r in q32.REQUESTS if not r.startswith("GET ")]
        say("Only GET requests were made; nothing was created or changed." if not posts else f"NOT ONLY GET: {posts}")
        say(f"RESULT: no duplicate; {earlier['key']} already created and {'matches' if same else 'DOES NOT match'} the "
            "preview; nothing sent")
        return 0 if same and not posts else 2
    if earlier:
        raise Refused(f"{rel(RESULT)} already records {earlier['key']} for a different payload; this quest creates one "
                      "story (look at it before creating another)")
    say("")
    say("== Rebuilding the payload now, with quest 36's preview (unchanged), to compare it with the one previewed")
    payload, body, marker = final_payload(quest36_preview(draft, base))
    if sha(body) != record["payload_sha256"]:
        raise Refused(f"the payload rebuilt now (SHA-256 {sha(body)}) differs from the one previewed "
                      f"({record['payload_sha256']}): nothing will be sent. Run preview again and check the change")
    say(f"Payload rebuilt now: SHA-256 {sha(body)}, the same as previewed.")
    found = marker_search(base, marker)
    say(f"Read-only search for the marker label {marker} in {record['project']}: "
        + (", ".join(k for k, _ in found) if found else "none (not created before)"))
    if len(found) > 1:
        raise CannotRun(f"more than one item carries the marker {marker} ({', '.join(k for k, _ in found)}); a person must "
                        "look before anything else is done")
    if found:
        key, issue_id = found[0]
        say(f"Already in Jira as {key}: an earlier create landed but its key wasn't recorded. Reconciling, not creating.")
        same, created = link_and_compare(base, record, key, issue_id, f"found by its marker label {marker}")
        sent = note or {}   # checked above: the note, if any, is for this site and project
        confirmed = (sent.get("confirmed") if sent.get("marker") == marker
                     and isinstance(sent.get("confirmed"), str) else None)
        write_checked(RESULT, result_text(key, issue_id, record, created, cat.cell(confirmed) if confirmed else
                                       "not recorded: the earlier run's confirmation wasn't saved; recovered from Jira by marker",
                                       "reconciled"))
        say(f"Result record: {rel(RESULT)} written ({key}, identifier {issue_id}).")
        clear_pending()
        say(f"RESULT: no duplicate; {key} reconciled by marker; nothing sent")
        return 0 if same else 2

    if note is not None:
        sent = note
        old = sent.get("marker") if isinstance(sent.get("marker"), str) else ""
        if old != marker:   # the earlier create was of another payload: look for that one, by its own marker
            there = marker_search(base, old) if MARKER.fullmatch(old) else []
            raise Refused(f"an earlier create of a different payload (marker {shown(old) or 'unknown'}) was sent at "
                          f"{shown(sent.get('sent_at', 'an unknown time'))} and its outcome is unknown ({rel(PENDING)}); "
                          + (f"it IS in Jira as {there[0][0]}. Look at it before creating anything else"
                             if there else f"Jira's search doesn't show the marker {shown(old)} yet. Look for that label in "
                             f"Jira by hand; only if it truly isn't there, delete {rel(PENDING)}")
                          + ". Nothing was sent")
        raise Refused(f"an earlier create was sent at {shown(sent.get('sent_at', 'an unknown time'))} and its outcome is "
                      f"unknown ({rel(PENDING)}), and Jira's search doesn't show the marker {marker} yet (its search can "
                      "lag behind a create). Wait a minute and run create again. If the story still isn't found, look "
                      f"for the label {marker} in Jira by hand; only if it truly isn't there, delete {rel(PENDING)} and "
                      "create again. Nothing was sent")
    say("")
    say(f"Ready to create, on <site>.atlassian.net (site fingerprint {site_fp}), project {record['project']}, the "
        f"payload previewed {record['age'] // 60} min {record['age'] % 60} s ago (SHA-256 {record['payload_sha256']}).")
    name = confirmer_name()
    typed = ask_code()
    if not typed:
        why = "nothing was typed" if typed == "" else "no person at a terminal could confirm (agent or piped input)"
        raise Refused(f"no confirmation ({why}): nothing was sent")
    if not CODE.fullmatch(typed) or typed != record["fingerprint"][:8]:
        raise Refused("the code typed isn't this preview's code: nothing was sent")
    confirmed_at = utc_now()
    waited = int((confirmed_at - dt.datetime.fromisoformat(record["previewed_at"].replace("Z", "+00:00"))).total_seconds())
    if waited > EXPIRES_MINUTES * 60:
        raise Refused("the preview expired while waiting for the code: nothing was sent. Run preview again")
    confirmed = f"{name} typed code {typed} {waited} s after the preview"
    say(f"Confirmed: {confirmed} (in this terminal, in the same run as the write).")
    token = write_token()
    write_checked(PENDING, json.dumps({"site": site_fp, "project": record["project"], "marker": marker,
                                       "payload_sha256": record["payload_sha256"], "confirmed": confirmed,
                                       "sent_at": utc_now().isoformat().replace("+00:00", "Z")}) + "\n")
    status, raw = post(base, "/rest/api/3/issue", body, token)
    if status is None or status >= 500:
        what = "NO ANSWER from Jira (timeout or connection lost)" if status is None else f"Jira answered {status} (a server error)"
        say(f"{what}: the story may or may not have been created. Nothing is retried. Run create again: it searches for "
            f"the marker {marker} first, and records the story if it landed ({rel(PENDING)} keeps a second create from "
            "being sent until then).")
        say("RESULT: outcome unknown; not retried")
        return 2
    if status != 201:
        clear_pending()   # Jira refused the request: nothing was created
        raise CannotRun(f"Jira refused the create with {status} (its answer isn't kept: it can echo what was sent); "
                        "nothing was created")
    try:
        answer = json.loads(raw)
        key, issue_id = answer["key"], str(answer["id"])
    except (ValueError, KeyError, TypeError):
        say(f"Jira answered 201 but its answer couldn't be read. Run create again: it finds the story by its marker {marker}.")
        return 2
    if not cat.KEY.fullmatch(key) or not re.fullmatch(r"[1-9][0-9]{0,17}", issue_id):
        say(f"Jira answered 201 with an unusable key or identifier. Run create again: it finds the story by its marker {marker}.")
        return 2
    say(f"CREATED: {key} (identifier {issue_id}).")
    try:
        write_checked(RESULT, result_text(key, issue_id, record, "not read back yet", confirmed, "created"))
    except (OSError, CannotRun):
        say(f"COULDN'T WRITE {rel(RESULT)}: the story WAS created as {key} (identifier {issue_id}). Write it down. "
            f"Running create again finds it by its marker {marker} and records it; it never creates a second one.")
        return 2
    say(f"Result record: {rel(RESULT)} written ({key}, identifier {issue_id}, project {record['project']}, confirmer).")
    clear_pending()
    same, created = link_and_compare(base, record, key, issue_id, "the identifier Jira returned to the create")
    write_checked(RESULT, result_text(key, issue_id, record, created, confirmed, "created"))
    say(f"Result record: {rel(RESULT)} updated with Jira's created time ({created}).")
    say("Requests made: " + "; ".join(q32.REQUESTS))
    posts = [r for r in q32.REQUESTS if not r.startswith("GET ")]
    say(f"Writes made: {len(posts)} ({'; '.join(posts)}); every other request was a GET.")
    say(f"RESULT: created {key} (identifier {issue_id}); read back {'matches' if same else 'DOES NOT match'} the preview")
    return 0 if same and len(posts) == 1 else 2


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("site-fingerprint", "preview", "create") or len(args) != (1 if args[0] == "site-fingerprint" else 2):
        print("usage: create-jira-story.py site-fingerprint | preview <draft.md> | create <draft.md>")
        return 2
    cat.EVIDENCE_PARTS = ("participant", "evidence", "jira-create-story")
    register_write_token()
    now = dt.datetime.now().astimezone()
    try:
        if args[0] == "site-fingerprint":
            print(f"Site fingerprint for the sandbox allowlist: {site_fingerprint()}")
            return 0
        say(f"create-jira-story {VERSION} {args[0]}, run {local(now)}")
        return cmd_preview(args[1]) if args[0] == "preview" else cmd_create(args[1])
    except (Refused, q36.Refused) as error:
        say(f"REFUSED: {shown(error)}.")
        posts = [r for r in q32.REQUESTS if not r.startswith("GET ")]
        say(f"RESULT: refused; nothing sent ({len(q32.REQUESTS)} request(s), all GET)" if q32.REQUESTS and not posts else
            "RESULT: refused; nothing sent (no request made)" if not q32.REQUESTS else f"RESULT: refused AFTER A WRITE: {posts}")
        return 1
    except ERRORS as error:
        say(f"COULDN'T RUN: {shown(error)}")
        return 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written")
        return 2


if __name__ == "__main__":
    sys.exit(main())
