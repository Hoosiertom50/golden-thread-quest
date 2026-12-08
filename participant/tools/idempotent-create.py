#!/usr/bin/env python3
"""Create a Jira story at most once, even when the create is interrupted after Jira accepted it.

Part of the jira-idempotent-create quest. Run from the repository root, in a terminal where GTQ_JIRA_SITE,
GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN (read-only) are loaded, and, for a create that sends, GTQ_JIRA_WRITE_TOKEN
(read -rs NAME && export NAME):

  .venv/bin/python participant/tools/idempotent-create.py preview <draft.md>
  .venv/bin/python participant/tools/idempotent-create.py create <draft.md> [--pause-at after-create]

Decided by Tom Carter; built with Claude (Claude Code), 12-08-2026.

The stable key. Every draft has its own id (draft id: DR-001), given once and never reused. The key is the
label gtq-key-<draft id>, sent with the story and stored on it in Jira, and the draft id in the local result
record (participant/context/jira/results/idempotent-create.md). The key never comes from the title or the
content, so fixing a typo in a draft doesn't make a new key.

preview: the sandbox allowlist (site fingerprint and project, checked before any request); then GET requests
  only: Jira's required fields for a Story, the 'Create issues' permission, the duplicate check (the local
  result record, a search for the key label, and a same-title check over the project), the exact payload and
  its SHA-256, and a before-and-after snapshot of the project. The preview's fingerprint covers the site
  fingerprint, project, draft id, payload SHA-256 and time; its first 8 characters are the confirmation code,
  good for 5 minutes. The preview record is saved locally (participant/context/jira/idempotent/state/).

create, in this order (the first that applies decides; only the last can send anything):
  1. The draft id is in the result record: read the story back by its identifier, check the key label is
     still on it, compare it with the draft, report any difference for a person, and send nothing.
  2. A pending note for this draft id exists (written just before a POST; once the result is recorded it
     is kept for good as the sent note), or a sent note exists with no row in the result record (the
     record was lost or changed): a create was sent and its result isn't recorded. A sent note names the
     story by its key and identifier, so it is read back by that identifier, with no search. A pending note
     doesn't, so the key label is searched for; Jira's search can lag behind a create, so a search that
     finds nothing is repeated (4 searches over about 30 seconds). Found once: read it back, record it,
     keep the note as the sent note, send nothing. A search that fails, or still finds nothing, stops the
     run with nothing sent: a person checks Jira by hand.
  3. Otherwise: the preview record (not changed, same site, not expired), the payload rebuilt from the draft
     now (must be byte-for-byte the previewed one), a fresh key search (found: record it, send nothing), the
     code typed by a person, then the pending note (the preview is used up: its code works once) and one
     POST /rest/api/3/issue with the write token. The key and identifier are written to the result record
     at once, the note becomes the sent note and the story is read
     back by identifier and compared field for field. Only a clear rejection (400, 401,
     403, 404, 413 or 429) means nothing was created and removes the note. Any other answer that isn't 201
     (no answer, a timeout such as 408, a 3xx or a 5xx) is never retried: its outcome is unknown, and the
     note keeps a second create from being sent.

--pause-at after-create (for recording the interruption): after Jira answers 201 and before anything is
  recorded, print "PAUSED after-create (pid N)" and wait up to 5 minutes, so the recording can kill -9 the run
  at exactly that point.

Exit codes: 0 done (previewed, created, or found and recorded); 1 refused, nothing sent; 2 couldn't run or
couldn't finish (the output says what was and wasn't done, including whether anything was sent).
"""
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

VERSION = "1.0.0"
HERE = Path(__file__).resolve().parent


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


q37 = _load("create_jira_story", "create-jira-story.py")   # quest 37's create tool, used as a library, unchanged
q36, q32, cat = q37.q36, q37.q32, q37.cat
say, shown, utc_now, local, sha = q37.say, q37.shown, q37.utc_now, q37.local, q37.sha

ROOT = cat.ROOT
IDEM = ("participant", "context", "jira", "idempotent")
DRAFTS = IDEM + ("drafts",)
STATE = IDEM + ("state",)
RESULT = ("participant", "context", "jira", "results", "idempotent-create.md")
EXPIRES_MINUTES = 5
SEARCH_TRIES = 4            # searches for the key when an earlier create's outcome is unknown
SEARCH_WAIT = 10            # seconds between them (about 30 seconds in all)
PAUSE_SECONDS = 300
REJECTED = {400, 401, 403, 404, 413, 429}   # answers that mean Jira didn't create it; any other non-201 is unknown
DRAFT_ID = re.compile(r"DR-[0-9]{3}")
LABEL = re.compile(r"[^\s]{1,255}")
FIELDS = ("draft id", "project", "summary", "description", "labels")
DRAFT_LINE = re.compile(r"(draft id|project|summary|description|labels):(?: (.*))?")
MAX_DRAFT = 16384
READ_FIELDS = "project,issuetype,summary,description,labels,created"
RESULT_HEAD = ("| Draft id | Key label | Key | Identifier | Project | Site | Created (Jira) | Recorded | "
               "Confirmed by | Payload SHA-256 | How |")


class Refused(Exception):
    pass


class CannotRun(Exception):
    pass


class NeedsPerson(Exception):
    """Something in Jira isn't as this tool left it (a key label removed or on two items): stop, a person looks."""


class Unknown(Exception):
    """The outcome of an earlier create can't be told: stop, send nothing, a person looks."""


ERRORS = (CannotRun, q37.CannotRun) + q37.ERRORS
REFUSALS = (Refused, q37.Refused, q36.Refused)


def rel(parts: tuple[str, ...]) -> str:
    return "/".join(parts)


def stamp(t: dt.datetime | None = None) -> str:
    return (t or utc_now()).isoformat().replace("+00:00", "Z")


def when_utc(value: str) -> str:
    """A UTC time this tool wrote ("2026-12-08T13:45:05Z") as MM-DD-YYYY with a 12-hour local time."""
    try:
        return local(dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")))
    except ValueError:
        return shown(value)


def recorded_now() -> str:
    return local(utc_now())


def jira_time(issue: dict) -> str:
    """Jira's created time for the record, as MM-DD-YYYY with a 12-hour time."""
    value = q36.obj(issue.get("fields")).get("created")
    try:
        return local(dt.datetime.strptime(str(value), "%Y-%m-%dT%H:%M:%S.%f%z"))
    except ValueError:
        return shown(value) if value else "not given"


def key_label(draft_id: str) -> str:
    return f"gtq-key-{draft_id}"


# ---------------------------------------------------------------- the draft

def draft_parts(path: str) -> tuple[str, ...]:
    norm = os.path.normpath(path)
    parts = tuple(Path(norm).parts)
    if (os.path.isabs(norm) or norm.startswith("..") or parts[:len(DRAFTS)] != DRAFTS or len(parts) != len(DRAFTS) + 1
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.md", parts[-1])):
        raise CannotRun(f"the draft must be a .md file directly in {rel(DRAFTS)}/ with a plain name")
    return parts


def read_draft(path: str) -> dict:
    """The draft's five fields, read locally (before any request). Hidden characters, a field given twice,
    a missing field or a reserved label refuse it; the refusal names the line, never echoes its text."""
    parts = draft_parts(path)
    data = q37.read_file(parts)
    if data is None:
        raise CannotRun(f"{rel(parts)} doesn't exist")
    if len(data) > MAX_DRAFT:
        raise Refused(f"{rel(parts)} is larger than {MAX_DRAFT} bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(f"{rel(parts)} isn't UTF-8 text") from None
    fields: dict[str, str] = {}
    for n, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if any(unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Zl", "Zp") for c in line if c != "\t"):
            raise Refused(f"{rel(parts)} line {n} holds a hidden or control character")
        m = DRAFT_LINE.fullmatch(line)
        if not m:
            continue
        name, value = m.group(1), unicodedata.normalize("NFC", (m.group(2) or "").strip())
        if name in fields:
            raise Refused(f"{rel(parts)} gives '{name}' twice (line {n})")
        fields[name] = value
    missing = [f for f in FIELDS if not fields.get(f)]
    if missing:
        raise Refused(f"{rel(parts)} has no {', no '.join(missing)}")
    if not DRAFT_ID.fullmatch(fields["draft id"]):
        raise Refused(f"{rel(parts)}: a draft id is DR- and three digits")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,9}", fields["project"]):
        raise Refused(f"{rel(parts)}: the project isn't a Jira project key")
    if len(fields["summary"]) > 255:
        raise Refused(f"{rel(parts)}: the summary is longer than Jira's 255 characters")
    if len(fields["description"]) > 32767:
        raise Refused(f"{rel(parts)}: the description is longer than Jira's 32767 characters")
    labels = q36.q35.proposal_labels(fields["labels"])
    if any(not LABEL.fullmatch(l) for l in labels) or len(set(labels)) != len(labels):
        raise Refused(f"{rel(parts)}: a label is too long or given twice")
    if any(l.lower().startswith("gtq-") for l in labels):
        raise Refused(f"{rel(parts)}: labels starting gtq- are kept for this tool's key")
    fields["label list"] = labels
    fields["path"] = rel(parts)
    return fields


def payload_of(draft: dict, type_id: str) -> tuple[dict, bytes]:
    payload = {"fields": {"project": {"key": draft["project"]}, "issuetype": {"id": type_id},
                          "summary": draft["summary"], "description": q36.adf(draft["description"]),
                          "labels": draft["label list"] + [key_label(draft["draft id"])]}}
    return payload, q36.payload_bytes(payload)


# ---------------------------------------------------------------- local state

def state_file(draft_id: str, kind: str) -> tuple[str, ...]:
    return STATE + (f"{draft_id}.{kind}.json",)


def read_json(parts: tuple[str, ...]) -> dict | None:
    raw = q37.read_file(parts)
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        value = None
    if not isinstance(value, dict):
        raise CannotRun(f"{rel(parts)} isn't a record this tool wrote; look at it before doing anything else")
    return value


def write_json(parts: tuple[str, ...], value: dict) -> None:
    text = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if q32.leftovers(text) or q32.hide(text) != text:
        raise CannotRun(f"{rel(parts)} would hold a private value, so it wasn't written")
    q37.write_file(parts, text)
    sync_folders(parts)


def sync_folders(parts: tuple[str, ...]) -> None:
    """Flushes the file's folder and the folder above it to disk, so a rename into place (and a newly made
    state folder) survives a power cut, not only a killed process. Done before the create is sent."""
    for folder in (ROOT.joinpath(*parts[:-1]), ROOT.joinpath(*parts[:-2])):
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def settle(did: str, key: str, issue_id: str) -> None:
    """The outcome is known and recorded: the pending note becomes the sent note, kept for good, with the story's
    key and identifier added. If the result record is ever lost, the sent note still says which story was made."""
    note = read_json(state_file(did, "pending")) or read_json(state_file(did, "sent"))
    if note is None:
        return
    note.update({"key": key, "id": issue_id})
    write_json(state_file(did, "sent"), note)
    remove(state_file(did, "pending"))


def remove(parts: tuple[str, ...]) -> None:
    try:
        ROOT.joinpath(*parts).unlink()
    except FileNotFoundError:
        pass


def result_rows() -> list[dict]:
    data = q37.read_file(RESULT)
    if data is None:
        return []
    rows = []
    for line in data.decode("utf-8", "replace").split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 11 and DRAFT_ID.fullmatch(cells[0]):
            site = re.fullmatch(r"<site> \(([0-9a-f]{12})\)", cells[5])
            if not (cat.KEY.fullmatch(cells[2]) and re.fullmatch(r"[1-9][0-9]{0,17}", cells[3]) and site):
                raise CannotRun(f"{rel(RESULT)} has a row for {cells[0]} that can't be read; look at it first")
            rows.append({"draft": cells[0], "label": cells[1], "key": cells[2], "id": cells[3], "project": cells[4],
                         "site": site.group(1), "created": cells[6], "recorded": cells[7], "confirmed": cells[8],
                         "payload_sha256": cells[9].strip("`"), "how": cells[10]})
    if len({r["draft"] for r in rows}) != len(rows):
        raise CannotRun(f"{rel(RESULT)} records one draft id twice; look at it before doing anything else")
    return rows


def record_result(row: dict) -> None:
    """Writes the result record with this draft's row added (or its own row replaced), all rows kept."""
    rows = [r for r in result_rows() if r["draft"] != row["draft"]] + [row]
    rows.sort(key=lambda r: r["draft"])
    lines = ["# Result: stories created by the jira-idempotent-create quest", "",
             f"Written by `participant/tools/idempotent-create.py` {VERSION}. One row per draft id: the stable key. "
             "Every later create of that draft id reads this record first and sends nothing.", "",
             RESULT_HEAD, "| " + " | ".join(["---"] * 11) + " |"]
    for r in rows:
        lines.append(f"| {r['draft']} | {r['label']} | {r['key']} | {r['id']} | {r['project']} | <site> ({r['site']}) | "
                     f"{cat.cell(r['created'])} | {r['recorded']} | {cat.cell(r['confirmed'])} | `{r['payload_sha256']}` | "
                     f"{cat.cell(r['how'])} |")
    q37.write_checked(RESULT, "\n".join(lines) + "\n")


LOCK: list[int] = []


def one_run_at_a_time() -> None:
    folder = ROOT.joinpath(*STATE)
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink():
        raise CannotRun(f"{rel(STATE)} is a link, not a folder")
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise Refused("another preview or create is running in this repository (one at a time)") from None
    LOCK.append(fd)


# ---------------------------------------------------------------- Jira (GET)

def key_search(base: str, project: str, label: str) -> list[tuple[str, str]]:
    """Every item in the project carrying the key label. A failed search raises (never 'none found')."""
    jql = quote(f'project = {project} AND labels = "{label}"')
    page = q36.jira(base, f"/rest/api/3/search/jql?jql={jql}&fields=summary&maxResults=10")
    issues = page.get("issues")
    if not isinstance(issues, list):
        raise CannotRun("Jira's search answer had no list of issues")
    if page.get("isLast") is False or page.get("nextPageToken"):
        raise CannotRun("Jira's search answer wasn't complete (it has more pages), so it can't show the key is unused")
    found = []
    for issue in issues:
        key, iid = q36.obj(issue).get("key"), str(q36.obj(issue).get("id"))
        if not (isinstance(key, str) and cat.KEY.fullmatch(key) and re.fullmatch(r"[1-9][0-9]{0,17}", iid)):
            raise CannotRun("Jira's search answer listed an item with no usable key or identifier")
        found.append((key, iid))
    return found


def same_title(base: str, project: str, summary: str) -> list[str]:
    """Keys of items in the project whose title is the draft's, ignoring case and spacing (pages of 100)."""
    want = " ".join(summary.casefold().split())
    keys, token = [], None
    for _ in range(100):
        path = f"/rest/api/3/search/jql?jql={quote(f'project = {project} ORDER BY key ASC')}&fields=summary&maxResults=100"
        if token:
            path += f"&nextPageToken={quote(token)}"
        page = q36.jira(base, path)
        if not isinstance(page.get("issues"), list):
            raise CannotRun("Jira's search answer had no list of issues")
        for issue in page["issues"]:
            title = q36.obj(q36.obj(issue).get("fields")).get("summary")
            if not isinstance(title, str):
                raise CannotRun("Jira's search answer listed an item with no title")
            if " ".join(title.casefold().split()) == want:
                keys.append(str(q36.obj(issue).get("key")))
        token = page.get("nextPageToken")
        if page.get("isLast", True) is True or not isinstance(token, str) or not token:
            return keys
    raise CannotRun("the project has more items than this tool reads (100 pages)")


def compare(payload: dict, issue: dict) -> list[tuple[str, str, str, bool]]:
    rows = q37.compare(payload, issue, False)
    return rows


def show_compare(rows, mine: str = "sent") -> None:
    for name, want, got, same in rows:
        say(f"  {name}: {'same' if same else 'DIFFERENT'} ({mine} {shown(want)!r}; in Jira now {shown(got)!r})")


def read_back(base: str, key: str, issue_id: str, label: str) -> dict:
    issue = q36.jira(base, f"/rest/api/3/issue/{quote(issue_id)}?fields={READ_FIELDS}")
    if str(issue.get("id")) != issue_id:
        raise CannotRun(f"reading identifier {issue_id} back gave identifier {shown(issue.get('id'))}")
    now_key = issue.get("key")
    labels = q36.obj(issue.get("fields")).get("labels") or []
    say(f"Read back by identifier: GET /rest/api/3/issue/{issue_id} returned {shown(now_key)} (id {issue_id}); "
        f"key label {label} {'still on it' if label in labels else 'NOT on it any more'}.")
    if now_key != key:
        say(f"Its key is now {shown(now_key)}, not {key} (the item was moved); the identifier is what matched it.")
    if label not in labels:
        raise NeedsPerson(f"{key} no longer carries its key label {label}: someone removed it in Jira. A person "
                      "should put the label back (or decide what this item is) before anything else")
    return issue


def connect_and_show(site_fp: str, project: str) -> str:
    base = q32.connect()
    q37.show_site_on_screen()
    say(f"Jira site: <site>.atlassian.net (site fingerprint {site_fp}: the first 12 hex characters of the SHA-256 of "
        f"the site name; the name itself is shown on the person's screen only); project {project}")
    return base


def gets_only() -> list[str]:
    return [r for r in q32.REQUESTS if not r.startswith("GET ")]


def requests_summary() -> None:
    say(f"Requests made ({len(q32.REQUESTS)}): " + "; ".join(q32.REQUESTS))
    posts = gets_only()
    say("Every request was a GET: nothing was written to Jira." if not posts else
        f"Writes made: {len(posts)} ({'; '.join(posts)}); every other request was a GET.")


# ---------------------------------------------------------------- preview

def fingerprint_of(site_fp: str, project: str, draft_id: str, payload_sha: str, previewed_at: str) -> str:
    joined = json.dumps({"site": site_fp, "project": project, "draft": draft_id, "payload_sha256": payload_sha,
                         "previewed_at": previewed_at}, sort_keys=True, separators=(",", ":"))
    return sha(joined.encode())


def rules_for_story(base: str, project: str) -> dict:
    q36.PROJECT = project
    rules = q36.create_rules(base, "Story")
    sent = {"project", "issuetype", "summary", "description", "labels"}
    for fid in rules["required"]:
        if fid in sent:
            continue
        field = q36.obj(rules["fields"].get(fid))
        if field.get("hasDefaultValue") is not True:
            raise Refused(f"Jira requires the field {shown(field.get('name') or fid)} for a Story in {project}, and this "
                          "tool doesn't send it")
    for fid in ("summary", "description", "labels"):
        if fid not in rules["fields"]:
            raise Refused(f"Jira's create screen for a Story in {project} has no {fid} field"
                          + (": the key label couldn't be stored on the story" if fid == "labels" else ""))
    return rules


def cmd_preview(path: str) -> int:
    one_run_at_a_time()
    draft = read_draft(path)
    did, project, label = draft["draft id"], draft["project"], key_label(draft["draft id"])
    site_fp = q37.site_fingerprint()
    q37.check_allowlist(site_fp, project)    # before connecting: a refused project costs no request
    say(f"Draft: {draft['path']}, draft id {did}; stable key = label {label} (on the story) + draft id {did} (in "
        f"{rel(RESULT)}). The key comes from the draft id, never the title or content.")
    base = connect_and_show(site_fp, project)
    q36.PROJECT = project
    before = q36.snapshot(base)
    q36.show_snapshot(before, "before")
    rules = rules_for_story(base, project)
    say(f"Jira's required fields for a Story in {project}: {', '.join(rules['required']) or 'none'}; "
        "every one is sent or has a default Jira fills in.")
    perms = q36.obj(q36.jira(base, f"/rest/api/3/mypermissions?projectKey={project}&permissions=CREATE_ISSUES").get("permissions"))
    have = q36.obj(perms.get("CREATE_ISSUES")).get("havePermission")
    say(f"Permission check (may this account create here?): 'Create issues' in {project}: "
        f"{'yes' if have is True else 'no' if have is False else 'unknown'} (Jira's answer for the signed-in account).")
    if have is not True:
        raise Refused(f"the account can't create issues in {project} (Jira says {shown(have)})")
    say("Duplicate check:")
    row = next((r for r in result_rows() if r["draft"] == did), None)
    say(f"  local result record ({rel(RESULT)}): " + (f"{did} already recorded as {row['key']}" if row else f"no row for {did}"))
    if not row and q37.read_file(state_file(did, "sent")) is not None:
        say(f"  sent note {rel(state_file(did, 'sent'))}: a create was sent before but isn't in the result record; create "
            "will read back the story it names and send nothing")
    if q37.read_file(state_file(did, "pending")) is not None:
        say(f"  pending note {rel(state_file(did, 'pending'))}: an earlier create's outcome is unknown; create will search "
            "for the key and send nothing")
    found = key_search(base, project, label)
    say(f"  search for the key label {label} in {project}: " + (", ".join(k for k, _ in found) if found else "none"))
    titles = same_title(base, project, draft["summary"])
    say(f"  same title (case and spacing ignored) in {project}: " + (", ".join(titles) if titles else "none")
        + (" (a person decides whether that is the same work; the key decides only what this tool created)" if titles else ""))
    payload, body = payload_of(draft, rules["type_id"])
    payload_sha = sha(body)
    if row or found:
        say(f"Already created ({(row or {}).get('key') or found[0][0]}): create would find it and send nothing.")
    previewed_at = stamp()
    fp = fingerprint_of(site_fp, project, did, payload_sha, previewed_at)
    say("")
    say(f"Target: <site>.atlassian.net (site fingerprint {site_fp}), project {project}, POST {q36.API}/rest/api/3/issue")
    say("The exact payload a confirmed create sends, byte for byte (the draft's fields plus the key label):")
    for line in body.decode("utf-8").rstrip("\n").split("\n"):
        say("  " + line)
    say(f"SHA-256 of the exact payload: {payload_sha}")
    say(f"Previewed at {when_utc(previewed_at)}; "
        f"expires {EXPIRES_MINUTES} minutes later.")
    say(f"Preview fingerprint (SHA-256 of site fingerprint, project, draft id, payload SHA-256, time): {fp}")
    say(f"CONFIRMATION CODE: {fp[:8]} (type it at the create step, in this terminal, within {EXPIRES_MINUTES} minutes)")
    write_json(state_file(did, "preview"), {"tool": f"idempotent-create.py {VERSION}", "draft": draft["path"],
                                            "draft_id": did, "site_fingerprint": site_fp, "project": project,
                                            "key_label": label, "payload_sha256": payload_sha,
                                            "previewed_at": previewed_at, "fingerprint": fp, "payload": payload})
    say(f"Preview record: {rel(state_file(did, 'preview'))} written (local only).")
    after = q36.snapshot(base)
    q36.show_snapshot(after, "after")
    say("Jira unchanged: the snapshot after is the same as before." if after["sha"] == before["sha"] else
        "JIRA CHANGED during the preview (someone else edited the project); this preview wrote nothing.")
    requests_summary()
    say(f"RESULT: previewed {did}; code {fp[:8]}; nothing written to Jira")
    return 0


# ---------------------------------------------------------------- create

def load_preview(did: str, site_fp: str) -> dict:
    record = read_json(state_file(did, "preview"))
    if record is None:
        raise Refused(f"there is no preview for {did}: run preview first")
    try:
        body = q36.payload_bytes(record["payload"])
        fp = fingerprint_of(record["site_fingerprint"], record["project"], record["draft_id"], record["payload_sha256"],
                            record["previewed_at"])
        when = dt.datetime.fromisoformat(record["previewed_at"].replace("Z", "+00:00"))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refused(f"the preview record for {did} can't be read: run preview again") from None
    if sha(body) != record["payload_sha256"] or fp != record.get("fingerprint") or record["draft_id"] != did:
        raise Refused(f"the preview record for {did} was changed after the preview: run preview again")
    if record["site_fingerprint"] != site_fp:
        raise Refused("the preview was made for another Jira site")
    age = (utc_now() - when).total_seconds()
    if age < -60:
        raise Refused("the preview's time is in the future (the clock or the record is wrong): run preview again")
    if age > EXPIRES_MINUTES * 60:
        raise Refused(f"the preview expired: it was made at {when_utc(record['previewed_at'])}, {int(age // 60)} min "
                      f"{int(age % 60)} s ago, and a preview is good for {EXPIRES_MINUTES} minutes. Run preview again")
    record["age"] = int(age)
    return record


def already_recorded(base: str, row: dict, draft: dict) -> int:
    """Rule 1: the draft id is recorded. Read it back, report any difference, send nothing."""
    say(f"Already created: {rel(RESULT)} records {row['draft']} as {row['key']} (identifier {row['id']}). "
        "Nothing will be sent; checking it in Jira instead.")
    issue = read_back(base, row["key"], row["id"], row["label"])
    try:
        carrying = key_search(base, row["project"], row["label"])
    except ERRORS as error:
        raise Unknown(f"the search for {row['label']} failed ({shown(error)}), so this run can't show there is only one. "
                      "Nothing was sent") from None
    say(f"Items carrying the key label {row['label']} in {row['project']}: "
        + (", ".join(k for k, _ in carrying) or "none (Jira's search may still lag)")
        + (" (exactly one: no duplicate)" if [i for _, i in carrying] == [row["id"]] else ""))
    if len(carrying) > 1 or (carrying and carrying[0][1] != row["id"]):
        raise NeedsPerson(f"{row['label']} is on {', '.join(k for k, _ in carrying)}, not only {row['key']}: a duplicate or a "
                      "copied label. Nothing was sent; a person must look")
    payload, _ = payload_of(draft, rules_for_story(base, row["project"])["type_id"])   # Story's id, from Jira's rules
    rows = compare(payload, issue)
    say("Compared with the draft as it is now, field for field:")
    show_compare(rows, "draft")
    differs = [n for n, *_, same in rows if not same]
    if row["created"] == "not read back yet":   # an earlier run stopped before its read-back: fill it in now
        row = dict(row, created=jira_time(issue))
        record_result(row)
        say(f"Result record: Jira's created time for {row['draft']} filled in (the earlier run stopped before reading it back).")
    now_key = issue.get("key")
    if isinstance(now_key, str) and cat.KEY.fullmatch(now_key) and now_key != row["key"]:
        record_result(dict(row, key=now_key))
        say(f"Result record: {row['draft']}'s key updated from {row['key']} to {now_key} (same identifier {row['id']}).")
    requests_summary()
    if gets_only():
        return 2
    if differs:
        say(f"Found by its key, but these fields differ between Jira and the draft: {', '.join(differs)} (changed in Jira "
            "or in the draft since it was created). Nothing is sent or changed: a person decides which is right.")
    say(f"RESULT: no duplicate; {row['draft']} is {shown(issue.get('key'))}"
        + (f"; differs: {', '.join(differs)}" if differs else "; matches the draft") + "; nothing sent")
    return 0


def recover(base: str, note: dict, did: str, site_fp: str, kind: str) -> int:
    """Rule 2: an earlier create of this draft id was sent and its result isn't in the result record."""
    label = key_label(did)
    known = bool(kind == "sent" and isinstance(note.get("key"), str) and cat.KEY.fullmatch(note["key"])
                 and isinstance(note.get("id"), str) and re.fullmatch(r"[1-9][0-9]{0,17}", note["id"]))
    say(f"An earlier create of {did} was sent at {when_utc(note.get('sent_at', 'an unknown time'))} ({rel(state_file(did, kind))}) "
        + ("and its result was never recorded." if kind == "pending" else
           f"and recorded, but {rel(RESULT)} has no row for it now (the record was lost or changed).")
        + (f" The sent note names the story it made, {note['key']} (identifier {note['id']}): reading it back by that "
           "identifier, no search needed." if known else
           f" Searching for the key label {label} before anything else (repeated up to {SEARCH_TRIES} times, because "
           "Jira's search can lag behind a create).")
        + " Nothing will be sent in this run.")
    found: list = []
    if known:
        found = [(note["key"], note["id"])]
    for attempt in range(1, SEARCH_TRIES + 1):
        if known:
            break
        try:
            found = key_search(base, note["project"], label)
        except ERRORS as error:
            raise Unknown(f"the search for {label} failed ({shown(error)}), so whether {did} was created can't be told. "
                          "Nothing was sent. Run create again later, or look for that label in Jira by hand") from None
        say(f"  search {attempt} of {SEARCH_TRIES} for {label}: " + (", ".join(k for k, _ in found) if found else "none"))
        if found or attempt == SEARCH_TRIES:
            break
        say(f"  (Jira's search can lag behind a create; waiting {SEARCH_WAIT} s)")
        time.sleep(SEARCH_WAIT)
    if len(found) > 1:
        raise NeedsPerson(f"more than one item carries {label} ({', '.join(k for k, _ in found)}); nothing was sent, and a "
                      "person must look before anything else is done")
    if not found and kind == "sent":
        raise NeedsPerson(f"{label} wasn't found, but {rel(state_file(did, 'sent'))} shows a create of {did} WAS sent and "
                          "recorded earlier, so the story was made and has since lost its label or been deleted. Don't delete the sent note: find the "
                          f"story in Jira (by its title): put the label {label} back and run create again, or, if it was deleted, a person decides")
    if not found:
        raise Unknown(f"{label} wasn't found after {SEARCH_TRIES} searches over about {round(SEARCH_WAIT * (SEARCH_TRIES - 1))} s. "
                      f"The earlier create may still have landed. Nothing was sent. Look for the label {label} in Jira by "
                      f"hand; only if it truly isn't there, delete {rel(state_file(did, kind))}, then preview and create again")
    key, issue_id = found[0]
    try:
        issue = read_back(base, key, issue_id, label)
    except ERRORS as error:
        if not known:
            raise
        raise NeedsPerson(f"the story the sent note names, {key} (identifier {issue_id}), can't be read back ({shown(error)}): "
                          "it may have been deleted or moved out of reach. Don't delete the sent note; a person decides") from None
    if isinstance(issue.get("key"), str) and cat.KEY.fullmatch(issue["key"]):
        key = issue["key"]   # its key now (a moved story gets a new key; the identifier stays)
    say(f"Found: the earlier create DID land, as {key}. Recording it, not creating it again.")
    unchecked = False
    if known:
        try:
            carrying = key_search(base, note["project"], label)
            say(f"Items carrying the key label {label}: " + (", ".join(k for k, _ in carrying) or "none (Jira's search may lag)"))
            if len(carrying) > 1 or (carrying and carrying[0][1] != issue_id):
                raise NeedsPerson(f"{label} is on {', '.join(k for k, _ in carrying)}, not only {key}: a person must look")
        except ERRORS:
            unchecked = True
            say(f"The search for {label} failed; the next run checks again that only {key} carries it.")
    rows = compare(note["payload"], issue)
    say("Compared with the payload that was sent, field for field:")
    show_compare(rows)
    record_result({"draft": did, "label": label, "key": key, "id": issue_id, "project": note["project"], "site": site_fp,
                   "created": jira_time(issue), "recorded": recorded_now(),
                   "confirmed": note.get("confirmed") if isinstance(note.get("confirmed"), str) else "not recorded",
                   "payload_sha256": note["payload_sha256"],
                   "how": ("read back by the identifier in the sent note after the record was lost" if known else
                           "found by its key after an interrupted create" if kind == "pending" else
                           "found by its key after the record was lost")})
    say(f"Result record: {rel(RESULT)} written ({did} = {key}, identifier {issue_id}).")
    settle(did, key, issue_id)
    say(f"Sent note {rel(state_file(did, 'sent'))} kept: the outcome is known and recorded now.")
    requests_summary()
    if gets_only():
        return 2
    differs = [n for n, *_, same in rows if not same]
    if differs:
        say(f"Found by its key, but these fields differ between Jira and what was sent: {', '.join(differs)}. Nothing is "
            "sent or changed: a person decides which is right.")
    say(f"RESULT: {'duplicate check not done (the search failed)' if unchecked else 'no duplicate'}; {did} found {'by the identifier in its sent note' if known else 'by its key'} as {key} and recorded"
        + (f"; differs: {', '.join(differs)}" if differs else "") + "; nothing sent")
    return 0


def pause(point: str, wanted: str | None) -> None:
    if wanted != point:
        return
    say(f"PAUSED {point} (pid {os.getpid()}): Jira answered 201 (created); nothing is recorded yet. Waiting up to "
        f"{PAUSE_SECONDS} s.")
    sys.stdout.flush()
    time.sleep(PAUSE_SECONDS)
    say(f"Pause over, not killed: carrying on.")


def cmd_create(path: str, pause_at: str | None) -> int:
    one_run_at_a_time()
    draft = read_draft(path)
    did, project, label = draft["draft id"], draft["project"], key_label(draft["draft id"])
    site_fp = q37.site_fingerprint()
    q37.check_allowlist(site_fp, project)
    say(f"Draft: {draft['path']}, draft id {did}; key label {label}.")
    row = next((r for r in result_rows() if r["draft"] == did), None)
    if row and (row["site"] != site_fp or row["project"] != project):
        raise Refused(f"{rel(RESULT)} records {did} on site {row['site']}, project {row['project']}, not this site and "
                      "project: look at it before creating anything")
    kind = "pending"
    note = read_json(state_file(did, "pending"))
    if note is None and not row:
        note = read_json(state_file(did, "sent"))
        kind = "sent"
    if note is not None:
        try:
            ok = note["site"] == site_fp and note["project"] == project and note["draft_id"] == did
            note_sha = sha(q36.payload_bytes(note["payload"])) == note["payload_sha256"]
        except (KeyError, TypeError):
            ok = note_sha = False
        if not (ok and note_sha):
            raise Refused(f"{rel(state_file(did, kind))} is for another site, project or draft, or was changed; "
                          "look at it before doing anything else. Nothing was sent")
    base = connect_and_show(site_fp, project)
    if row:
        if note is not None:
            settle(did, row["key"], row["id"])   # recorded already: the note is left from a run stopped right after recording
            say(f"Left-over pending note kept as the sent note: {did} is already recorded.")
        return already_recorded(base, row, draft)
    if note is not None:
        return recover(base, note, did, site_fp, kind)

    record = load_preview(did, site_fp)
    say(f"Preview record: fingerprint {record['fingerprint']}, previewed at {when_utc(record['previewed_at'])}, "
        f"{record['age'] // 60} min {record['age'] % 60} s ago (good for {EXPIRES_MINUTES} minutes).")
    rules = rules_for_story(base, project)
    payload, body = payload_of(draft, rules["type_id"])
    if sha(body) != record["payload_sha256"]:
        raise Refused(f"the payload built from the draft now (SHA-256 {sha(body)}) differs from the one previewed "
                      f"({record['payload_sha256']}): nothing will be sent. Run preview again and check the change")
    say(f"Payload built from the draft now: SHA-256 {sha(body)}, the same as previewed.")
    found = key_search(base, project, label)
    say(f"Search for the key label {label} before creating: " + (", ".join(k for k, _ in found) if found else "none"))
    if len(found) > 1:
        raise NeedsPerson(f"more than one item already carries {label}; nothing was sent, a person must look")
    if found:
        key, issue_id = found[0]
        say(f"Already in Jira as {key}, but not in {rel(RESULT)}. Recording it, not creating it again.")
        issue = read_back(base, key, issue_id, label)
        record_result({"draft": did, "label": label, "key": key, "id": issue_id, "project": project, "site": site_fp,
                       "created": jira_time(issue), "recorded": recorded_now(),
                       "confirmed": "not recorded: found by its key before a create", "payload_sha256": sha(body),
                       "how": "found by its key before creating"})
        requests_summary()
        say(f"RESULT: no duplicate; {did} found by its key as {key} and recorded; nothing sent")
        return 0 if not gets_only() else 2
    say("")
    say(f"Ready to create {did} on <site>.atlassian.net (site fingerprint {site_fp}), project {project}: the payload "
        f"previewed {record['age'] // 60} min {record['age'] % 60} s ago (SHA-256 {record['payload_sha256']}).")
    name = q37.confirmer_name()
    typed = q37.ask_code()
    if not typed:
        why = "nothing was typed" if typed == "" else "no person at a terminal could confirm (agent or piped input)"
        raise Refused(f"no confirmation ({why}): nothing was sent")
    if not q37.CODE.fullmatch(typed) or typed != record["fingerprint"][:8]:
        raise Refused("the code typed isn't this preview's code: nothing was sent")
    confirmed_at = utc_now()
    waited = int((confirmed_at - dt.datetime.fromisoformat(record["previewed_at"].replace("Z", "+00:00"))).total_seconds())
    if waited > EXPIRES_MINUTES * 60:
        raise Refused("the preview expired while waiting for the code: nothing was sent. Run preview again")
    confirmed = f"{name} typed code {typed} {waited} s after the preview"
    say(f"Confirmed: {confirmed} (in this terminal, in the same run as the write).")
    token = q37.write_token()
    write_json(state_file(did, "pending"), {"site": site_fp, "project": project, "draft_id": did, "key_label": label,
                                            "payload_sha256": record["payload_sha256"], "payload": payload,
                                            "confirmed": confirmed, "sent_at": stamp()})
    os.replace(ROOT.joinpath(*state_file(did, "preview")), ROOT.joinpath(*state_file(did, "preview-used")))
    sync_folders(state_file(did, "preview-used"))
    say(f"Pending note {rel(state_file(did, 'pending'))} written: from here until the result is recorded, the outcome "
        f"counts as unknown. The preview is used up ({rel(state_file(did, 'preview-used'))}): its code can't be used again.")
    status, raw = q37.post(base, "/rest/api/3/issue", body, token)
    if status != 201 and status not in REJECTED:
        what = ("NO ANSWER from Jira (timeout or connection lost)" if status is None else
                f"Jira answered {status}, which doesn't say for certain whether the story was created")
        say(f"{what}: the story may or may not have been created. Nothing is retried. Run create again: it searches for "
            f"the key label {label} first and records the story if it landed.")
        say("RESULT: outcome unknown; not retried")
        return 2
    if status != 201:   # one of REJECTED: Jira turned the request down, so nothing was created
        remove(state_file(did, "pending"))
        say(f"Jira rejected the create with {status} (its answer isn't kept: it can echo what was sent). A rejection means "
            "nothing was created, so the pending note was removed.")
        say(f"RESULT: rejected by Jira ({status}); nothing created")
        return 2
    pause("after-create", pause_at)
    try:
        answer = json.loads(raw)
        key, issue_id = answer["key"], str(answer["id"])
        if not cat.KEY.fullmatch(key) or not re.fullmatch(r"[1-9][0-9]{0,17}", issue_id):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        say(f"Jira answered 201 but its answer couldn't be used. Run create again: it finds the story by {label}.")
        requests_summary()
        say(f"RESULT: created but not recorded; run create again (it finds it by {label})")
        return 2
    say(f"CREATED: {key} (identifier {issue_id}).")
    try:
        record_result({"draft": did, "label": label, "key": key, "id": issue_id, "project": project, "site": site_fp,
                       "created": "not read back yet", "recorded": recorded_now(), "confirmed": confirmed,
                       "payload_sha256": record["payload_sha256"], "how": "created"})
    except (OSError, CannotRun, q37.CannotRun):
        say(f"COULDN'T WRITE {rel(RESULT)}: the story WAS created as {key} (identifier {issue_id}). Running create again "
            f"finds it by {label} and records it; it never creates a second one.")
        requests_summary()
        say(f"RESULT: created as {key} but not recorded; run create again (it finds it by {label})")
        return 2
    say(f"Result record: {rel(RESULT)} written ({did} = {key}, identifier {issue_id}, confirmer).")
    settle(did, key, issue_id)
    issue = read_back(base, key, issue_id, label)
    rows = compare(payload, issue)
    say("Read back and compared with the preview, field for field:")
    show_compare(rows)
    record_result({"draft": did, "label": label, "key": key, "id": issue_id, "project": project, "site": site_fp,
                   "created": jira_time(issue), "recorded": recorded_now(), "confirmed": confirmed,
                   "payload_sha256": record["payload_sha256"], "how": "created"})
    say(f"Result record: {rel(RESULT)} updated with Jira's created time.")
    requests_summary()
    same = all(s for *_, s in rows)
    say(f"RESULT: created {key} for {did}; read back {'matches' if same else 'DOES NOT match'} the preview")
    return 0 if same and len(gets_only()) == 1 else 2


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    pause_at = None
    if len(args) == 4 and args[0] == "create" and args[2] == "--pause-at" and args[3] == "after-create":
        pause_at, args = "after-create", args[:2]
    if len(args) != 2 or args[0] not in ("preview", "create"):
        print("usage: idempotent-create.py preview <draft.md> | create <draft.md> [--pause-at after-create]")
        return 2
    cat.EVIDENCE_PARTS = ("participant", "evidence", "jira-idempotent-create")
    q37.register_write_token()
    try:
        say(f"idempotent-create {VERSION} {args[0]}, run {local(dt.datetime.now().astimezone())}")
        return cmd_preview(args[1]) if args[0] == "preview" else cmd_create(args[1], pause_at)
    except REFUSALS as error:
        say(f"REFUSED: {shown(error)}.")
        posts = gets_only()
        say("RESULT: refused; nothing sent" + (f" ({len(q32.REQUESTS)} request(s), all GET)" if q32.REQUESTS and not posts
            else " (no request made)" if not q32.REQUESTS else f"; BUT A WRITE WAS MADE: {posts}"))
        return 1
    except NeedsPerson as error:
        say(f"STOPPED, A PERSON MUST LOOK: {shown(error)}.")
        say("RESULT: stopped; nothing sent" if not gets_only() else f"RESULT: stopped AFTER A WRITE: {gets_only()}")
        return 2
    except Unknown as error:
        say(f"STOPPED, OUTCOME UNKNOWN: {shown(error)}.")
        say("RESULT: stopped; nothing sent" if not gets_only() else f"RESULT: stopped AFTER A WRITE: {gets_only()}")
        return 2
    except ERRORS as error:
        say(f"COULDN'T RUN: {shown(error)}")
        say("RESULT: couldn't run; nothing sent" if not gets_only() else f"RESULT: couldn't finish AFTER A WRITE: {gets_only()}")
        return 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written")
        say("RESULT: couldn't run; nothing sent" if not gets_only() else
            "RESULT: couldn't finish AFTER A WRITE: run create again, it searches for the key first")
        return 2
    except KeyboardInterrupt:
        say("STOPPED from the keyboard." + (" A create may have been sent: run create again to find it." if gets_only() else
                                             " Nothing was sent."))
        return 130
    except Exception as error:   # e.g. a broken answer from the network: never a traceback (it shows file paths)
        say(f"COULDN'T RUN: an unexpected {type(error).__name__}.")
        say("RESULT: stopped; a create WAS sent and its outcome is unknown: run create again, it searches for the key first"
            if gets_only() else "RESULT: stopped; nothing sent")
        return 2


if __name__ == "__main__":
    sys.exit(main())
