#!/usr/bin/env python3
"""Checks the Jira sandbox connection using read operations only.

Part of the jira-verify-connection quest. It signs in with an API token (recorded in
expected-access.yaml as scoped to reading only; Atlassian doesn't report a token's scopes) and
reports who the connection acts as, the projects it can see (by key and ID), one safe read and the
permissions Jira reports, then compares all of that with participant/context/jira/expected-access.yaml,
so a lost project is reported as a FAIL rather than looking like an empty answer.

    (load GTQ_JIRA_SITE, GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN with read -rs NAME && export NAME)
    .venv/bin/python participant/tools/verify-jira-connection.py [--save FILE]
    .venv/bin/python participant/tools/verify-jira-connection.py --denied [--save FILE]

The second form tries to read the project in should_not_see and reports it as inaccessible, next to
a search that is readable but empty, so the two can't be confused.

Safety:
- Every request goes through one function that only sends GET and never follows a redirect (so the
  sign-in can't be carried to another address); the output ends with every request it made. One
  unsigned GET to the site finds its cloud ID; every other request is signed in, to Atlassian's API
  host.
- The site name, the cloud ID, the sign-in email and the token are read from the environment and
  never printed: each (and its other written forms) is replaced by a placeholder before anything is
  shown, the account ID is shortened, and the whole output is then scanned with the quest app's own
  credential patterns, for each of those values and for any 16-character piece of the token. If
  anything is found, nothing is printed or saved.
- No issue text is printed (it is third-party input): only keys, IDs, types, statuses and lengths.
  Every value from Jira is printed only if it has the expected shape (a key, an ID, a short name);
  anything else is printed as <unexpected value>, so a value can't forge a line of the result.

Exit codes: 0 every check passed, 1 a check failed, 2 the check couldn't run.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "1.5.0"
ROOT = Path(__file__).resolve().parents[2]
EXPECTED = ROOT / "participant/context/jira/expected-access.yaml"
EVIDENCE = ROOT / "participant/evidence/jira-verify-connection"

PROJECT_KEY = re.compile(r"[A-Z][A-Z0-9_]{1,9}")
ISSUE_KEY = re.compile(r"[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,8}")
NUMBER_ID = re.compile(r"[1-9][0-9]{0,11}")
PERMISSION = re.compile(r"[A-Z][A-Z_]{2,49}")
SITE = re.compile(r"(?=[a-z0-9-]*[a-z])[a-z0-9][a-z0-9-]{3,62}")
CLOUD_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NAME = re.compile(r"[^\W_][\w .-]{0,39}")  # a status or issue type name, in any language
FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")  # a field name in Jira's answer
CONTROL = re.compile(r"[\x00-\x1f\x7f-\xa0\xad\u061c\u1680\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff]+")
ACCOUNT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:-]{9,127}")

REQUESTS: list[str] = []  # every request made, in order (with placeholders, never real values)
OUTPUT: list[str] = []  # every line, held until the credential scan at the end
SECRETS: dict[str, str] = {}  # value -> placeholder; replaced in every line, then scanned for
TOKEN_PIECES: list[str] = []  # 16-character pieces of the token, scanned for at the end
UNHIDDEN: list[str] = []  # personal values that couldn't be registered for hiding (too short, or a word this check prints)


class CannotRun(Exception):
    """The check couldn't run, so nothing was checked (exit 2)."""


def d(value: object) -> dict:
    """value if it is a mapping, otherwise an empty one: an odd answer can't crash the run."""
    return value if isinstance(value, dict) else {}


def shaped(value: object, pattern: re.Pattern) -> str:
    """A value from Jira as it may be printed: only if it has the expected shape and contains no
    private value (a project key or status that contains the site name would otherwise be printed
    with the name replaced, which gives the name away)."""
    if not (isinstance(value, str) and pattern.fullmatch(value)):
        return "<unexpected value>"
    return "<unexpected value>" if leftovers(value) else value


def hide(text: str) -> str:
    """Replaces every private value (longest first) with its placeholder, ignoring case."""
    for value in sorted(SECRETS, key=len, reverse=True):
        text = re.sub(re.escape(value), lambda _m, v=value: SECRETS[v], text, flags=re.IGNORECASE)
    return text


def say(text: str = "") -> None:
    OUTPUT.extend(hide(text).split("\n"))


def scanner():
    sys.path.insert(0, str(ROOT))
    try:
        from quest_app.secret_patterns import scan_text
    except Exception:
        return None
    return scan_text


def leftovers(text: str) -> list[str]:
    """The placeholders of any private value still present in text (any written form, or a
    16-character piece of the token), case ignored. Empty when the text is clean."""
    low = text.lower()
    found = {SECRETS[v] for v in SECRETS if v.lower() in low}
    if any(piece.lower() in low for piece in TOKEN_PIECES):
        found.add("<token>")
    return sorted(found)


def jira_messages(answer: object, *, show: bool = False) -> str:
    """Jira's own error messages, shortened, on one line, with private values hidden. Only shown
    where they can only be about a project key (show=True, the denied run); elsewhere they could
    repeat third-party text, so they are left out."""
    if not show or UNHIDDEN:
        return "Jira's message not printed"
    answer = d(answer)
    parts = [m for m in answer.get("errorMessages") or [] if isinstance(m, str)] if isinstance(answer.get("errorMessages"), list) else []
    parts += [m for m in d(answer.get("errors")).values() if isinstance(m, str)]
    return "; ".join(hide(CONTROL.sub(" ", p))[:200] for p in parts) or "no message"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow: the sign-in must not go elsewhere
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def get(url: str, shown: str, *, auth: bool = True) -> tuple[int, object]:
    """Reads one address with GET and returns (HTTP status, JSON answer or None). The only way this
    script talks to Atlassian; it never sends any other method."""
    REQUESTS.append(f"GET {shown}" + ("" if auth else " (not signed in)"))
    request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    if auth:
        pair = f"{os.environ['GTQ_JIRA_EMAIL']}:{os.environ['GTQ_JIRA_TOKEN']}".encode()
        request.add_header("Authorization", "Basic " + base64.b64encode(pair).decode())
    try:
        with OPENER.open(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise CannotRun(f"couldn't reach Atlassian for {shown} ({type(error).__name__})") from None
    if status == 429:
        raise CannotRun("Atlassian is limiting how fast this connection may ask; try again later")
    if status == 401:
        raise CannotRun("Jira didn't accept the sign-in (token expired or revoked, wrong email, a new token not "
                        "active yet, or the token lacks a scope this call needs)")
    if 300 <= status < 400:
        raise CannotRun(f"Atlassian answered {status} (a redirect) for {shown}; redirects aren't followed")
    if status >= 500:
        raise CannotRun(f"Atlassian answered {status} (a server error) for {shown}; nothing could be checked there")
    try:
        answer = json.loads(raw) if raw.strip() else None
    except ValueError:
        answer = None
    return status, answer


def load_expected(path: Path) -> dict:
    try:
        import yaml
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except ImportError:
        raise CannotRun("PyYAML isn't installed; run this with the repository's .venv/bin/python") from None
    except Exception:
        raise CannotRun(f"couldn't read {path.name} as YAML") from None
    if not isinstance(data, dict):
        raise CannotRun(f"{path.name} isn't a YAML mapping")
    def listed(name, pattern):
        value = data.get(name)
        if not isinstance(value, list) or not value or not all(isinstance(v, str) and pattern.fullmatch(v) for v in value):
            raise CannotRun(f"{name} in {path.name} must be a list of {'Jira keys' if pattern is PROJECT_KEY else 'permission names'}")
    listed("visible_projects", PROJECT_KEY)
    listed("should_have", PERMISSION)
    listed("should_not_have", PERMISSION)
    if not (isinstance(data.get("should_not_see"), str) and PROJECT_KEY.fullmatch(data["should_not_see"])):
        raise CannotRun(f"should_not_see in {path.name} must be one project key")
    if not (isinstance(data.get("sample_issue"), str) and ISSUE_KEY.fullmatch(data["sample_issue"])):
        raise CannotRun(f"sample_issue in {path.name} must be an issue key like KAN-4")
    if data["should_not_see"] in data["visible_projects"]:
        raise CannotRun(f"{path.name} lists {data['should_not_see']} as both visible and not to be seen")
    if data["sample_issue"].split("-")[0] not in data["visible_projects"]:
        raise CannotRun(f"sample_issue in {path.name} must be in one of the visible projects")
    both = sorted(set(data["should_have"]) & set(data["should_not_have"]))
    if both:
        raise CannotRun(f"{path.name} lists {', '.join(both)} under both should_have and should_not_have")
    scopes = data.get("token_scopes", [])
    if not isinstance(scopes, list) or not all(isinstance(x, str) and re.fullmatch(r"[a-z][a-z:.-]{2,59}", x) for x in scopes):
        raise CannotRun(f"token_scopes in {path.name} must be a list of scope names like read:jira-work")
    return data


def connect() -> str:
    """Reads the three values from the environment, registers every written form of them for
    hiding, and finds the site's cloud ID. Returns the API base address."""
    site = os.environ.get("GTQ_JIRA_SITE", "").strip().lower()
    email = os.environ.get("GTQ_JIRA_EMAIL", "").strip()
    token = os.environ.get("GTQ_JIRA_TOKEN", "").strip()
    if not (site and email and token):
        raise CannotRun("load GTQ_JIRA_SITE, GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN first (read -rs NAME && export NAME)")
    if not SITE.fullmatch(site):
        raise CannotRun("GTQ_JIRA_SITE must be only the site name (the part before .atlassian.net), at least 4 characters")
    # A site name that is also a word in this check's own wording would be hidden inside that wording,
    # which garbles the output and gives the name away; such a name is refused instead.
    if site in Path(__file__).read_text(encoding="utf-8").lower() or site in EXPECTED.read_text(encoding="utf-8").lower():
        raise CannotRun("the site name is also a word this check prints (or is in the expected-access file), so it couldn't be hidden reliably")
    if len(token) < 32:
        raise CannotRun("GTQ_JIRA_TOKEN is too short to be an Atlassian API token")
    os.environ["GTQ_JIRA_EMAIL"], os.environ["GTQ_JIRA_TOKEN"] = email, token
    SECRETS[token] = "<token>"
    TOKEN_PIECES.extend(token[i:i + 16] for i in range(0, len(token) - 15))
    SECRETS[base64.b64encode(f"{email}:{token}".encode()).decode()] = "<encoded sign-in>"
    for form in {email, urllib.parse.quote(email, safe=""), urllib.parse.quote_plus(email)}:
        SECRETS[form] = "<sign-in email>"
    local = email.split("@")[0]
    if (len(local) >= 4 and local.lower() not in Path(__file__).read_text(encoding="utf-8").lower()
            and local.lower() not in EXPECTED.read_text(encoding="utf-8").lower()):
        for form in {local, urllib.parse.quote(local, safe=""), urllib.parse.quote_plus(local)}:
            SECRETS[form] = "<sign-in email>"  # (a local part that is a word this check prints is left to the scan)
    SECRETS[f"{site}.atlassian.net"] = "<site>.atlassian.net"
    SECRETS[site] = "<site>"
    status, answer = get(f"https://{site}.atlassian.net/_edge/tenant_info", "https://<site>.atlassian.net/_edge/tenant_info", auth=False)
    cloud = d(answer).get("cloudId")
    if status != 200 or not isinstance(cloud, str) or not CLOUD_ID.fullmatch(cloud):
        raise CannotRun(f"couldn't find the site's cloud ID (answer {status}); is GTQ_JIRA_SITE right?")
    SECRETS[cloud] = "<cloud id>"
    SECRETS[cloud.replace("-", "")] = "<cloud id>"
    return f"https://api.atlassian.com/ex/jira/{cloud}"


def api(base: str, path: str, query: dict | None = None) -> tuple[int, object]:
    qs = f"?{urllib.parse.urlencode(query)}" if query else ""
    return get(f"{base}{path}{qs}", f"api.atlassian.com/ex/jira/<cloud id>{path}{qs}")


def finish(results: list[tuple[str, str]], save: Path | None) -> int:
    say()
    say(f"Requests made ({len(REQUESTS)}):")
    for request in REQUESTS:
        say(f"  {request}")
    writes = [r for r in REQUESTS if not r.startswith("GET ")]
    say("Only read operations were issued: yes; no write was attempted." if not writes
        else f"Only read operations were issued: NO ({len(writes)} other request(s)).")
    say("(This list is the check's own record: every request goes through its one GET-only function.)")
    results.append(("PASS" if not writes else "FAIL", "only read operations were issued"))
    say()
    for mark, text in results:
        say(f"{mark}  {text}")
    text = "\n".join(OUTPUT)
    scan_text = scanner()
    if scan_text is None:
        OUTPUT.clear()
        raise CannotRun("the quest app's credential patterns aren't available; run this with .venv/bin/python")
    findings, left = scan_text(text), leftovers(text)
    scanned = len(OUTPUT)
    OUTPUT.clear()
    if findings or left:
        print(f"[output withheld: {scanned} lines, because the scan found something that looks like a credential"
              f" or a private value{': ' + ', '.join(left) if left else ''}]")
        for finding in findings:
            print(f"      line {finding.line}: [{finding.pattern_id}] {finding.description}")
        print("RESULT: COULDN'T RUN (nothing saved)")
        return 2
    passed = all(mark != "FAIL" for mark, _ in results)  # FLAG and WARN are reported, not failures
    noted = [f"{sum(1 for m, _ in results if m == mark)} {mark}" for mark in ("FLAG", "WARN") if any(m == mark for m, _ in results)]
    text += (f"\nPASS  no credential or private value in this output (scanned {scanned} lines with the quest app's"
             f" patterns, and for the token and any 16-character piece of it, the encoded sign-in, the email,"
             f" the site and the cloud ID: 0 found)"
             f"\nRESULT: {'PASSED' if passed else 'FAILED'}"
             + (f" (with {' and '.join(noted)}: read the line{'s' if sum(int(n.split()[0]) for n in noted) > 1 else ''} marked so above)" if noted else "")
             + "\n")
    print(text, end="")
    if save is not None:
        if leftovers(str(save.relative_to(EVIDENCE.resolve()))):
            print("Not saved: the file name contains a private value; choose another name.")
            return 2
        try:
            save.parent.mkdir(parents=True, exist_ok=True)
            save.write_text(text, encoding="utf-8")
        except OSError as error:
            print(f"Not saved: the file couldn't be written ({type(error).__name__}); the result above is not saved as evidence.")
            return 2
        print(f"Saved: {save.relative_to(ROOT.resolve()) if ROOT.resolve() in save.parents else save.name}")
    return 0 if passed else 1


def identity(base: str) -> tuple[dict, str]:
    """Reads who the connection acts as and registers the account's private values for hiding.
    Returns (the answer, the account ID)."""
    status, me = api(base, "/rest/api/3/myself")
    account = d(me).get("accountId")
    if status != 200 or not isinstance(account, str) or not ACCOUNT_ID.fullmatch(account):
        raise CannotRun(f"Jira answered {status} when asked who this connection is ({jira_messages(me)})")
    shown = account.split(":")[0] + ":…" if ":" in account else account[:4] + "…"
    for part in {account, *account.split(":")}:
        if len(part) >= 8:
            SECRETS[part] = f"{shown} ({len(account)} characters)"
    words = Path(__file__).read_text(encoding="utf-8").lower() + EXPECTED.read_text(encoding="utf-8").lower()
    for private in (d(me).get("displayName"), d(me).get("emailAddress")):
        # A value that is also a word this check prints (or in the expected file) isn't hidden as
        # text, which would garble that wording; it is never printed itself, and Jira's own
        # messages are only printed in the denied run, where they are about a project key.
        if isinstance(private, str) and len(private.strip()) >= 4 and private.strip().lower() not in words:
            SECRETS[private.strip()] = "<personal value>"
        elif isinstance(private, str) and private.strip():
            UNHIDDEN.append("personal value")
    return me, account


def verify(base: str, expected: dict, save: Path | None) -> int:
    results: list[tuple[str, str]] = []

    # 1. Identity, read from the connection.
    me, account = identity(base)
    active = d(me).get("active")
    say("1. Identity, read from the connection (GET /myself), not typed in:")
    say(f"   account ID {account}; account type {shaped(d(me).get('accountType'), FIELD)}; "
        f"active {'yes' if active is True else 'no' if active is False else '<unexpected value>'}")
    say("   display name: " + ("present, not shown (a personal name)" if isinstance(d(me).get("displayName"), str)
                                else "not in Jira's answer"))
    email_seen = isinstance(d(me).get("emailAddress"), str)
    same = email_seen and me["emailAddress"].strip().lower() == os.environ["GTQ_JIRA_EMAIL"].lower()
    say(f"   the account's email {'matches' if same else 'does NOT match' if email_seen else 'is hidden by its profile settings, so it is not compared with'} the email used to sign in")
    results.append(("PASS" if active is True and (same or not email_seen) else "FAIL",
                    "the connection acts as one active account, read from the connection"))

    # 2. Every visible project, by stable key (and its ID, which stays the same when a key is renamed).
    projects, start, pages, total, paging_ok, paging_note = [], 0, 0, None, True, ""
    while True:
        status, page = api(base, "/rest/api/3/project/search", {"startAt": start, "maxResults": 50})
        values = d(page).get("values")
        if status != 200 or not isinstance(values, list):
            raise CannotRun(f"Jira answered {status} when asked for the visible projects ({jira_messages(page)})")
        pages += 1
        total = d(page).get("total")
        if d(page).get("startAt") != start:
            paging_ok, paging_note = False, "; a page came back for the wrong place"  # not the page asked for
        projects += [(shaped(d(p).get("key"), PROJECT_KEY), shaped(str(d(p).get("id")), NUMBER_ID)) for p in values]
        if d(page).get("isLast") is not False:
            break
        if pages >= 20:
            paging_note = "; stopped after 20 pages"
            break
        if not values:
            paging_ok, paging_note = False, "; Jira said more pages followed, then sent an empty one"
            break
        start += len(values)
    keys = [k for k, _ in projects]
    unique = sorted(set(keys))
    complete = (type(total) is int and total == len(keys) and len(unique) == len(keys)
                and "<unexpected value>" not in keys and "<unexpected value>" not in [i for _, i in projects] and paging_ok)
    say()
    say(f"2. Projects this connection can see ({len(keys)}; Jira's total {total if type(total) is int else '<unexpected value>'}; "
        f"{pages} page(s)), by key, with the project ID that stays the same if a key is renamed:")
    say("   " + (", ".join(f"{k} (ID {i})" for k, i in sorted(projects)) or "none"))
    want = expected["visible_projects"]
    missing = sorted(set(want) - set(keys))
    extra = sorted(set(keys) - set(want))
    results.append(("PASS" if complete else "FAIL",
                    f"the project list is complete (received {len(keys)}, {len(unique)} different, of Jira's total "
                    f"{total if type(total) is int else '<unexpected value>'}{paging_note})"))
    results.append(("PASS" if not missing else "FAIL", "every expected project is visible" + (f" (LOST ACCESS: {', '.join(missing)})" if missing else "")))
    results.append(("PASS" if not extra else "FAIL", "no project beyond the expected ones is visible" + (f" (ALSO SEES: {', '.join(extra)})" if extra else "")))
    results.append(("PASS" if expected["should_not_see"] not in keys else "FAIL", f"{expected['should_not_see']} is not among the visible projects"))

    # 3. One safe read: it must answer for the issue asked about, in its project.
    key = expected["sample_issue"]
    status, issue = api(base, f"/rest/api/3/issue/{key}", {"fields": "summary,status,issuetype,project"})
    fields = d(d(issue).get("fields"))
    got_key, got_project = d(issue).get("key"), d(fields.get("project")).get("key")
    summary = fields.get("summary") if isinstance(fields.get("summary"), str) else None
    read_ok = status == 200 and got_key == key and got_project == key.split("-")[0] and summary is not None
    say()
    say(f"3. Safe read: issue {key} answered {status}" + ("" if status == 200 else f" ({jira_messages(issue)})"))
    if status == 200:
        say(f"   key {shaped(got_key, ISSUE_KEY)}; project {shaped(got_project, PROJECT_KEY)}; "
            f"type {shaped(d(fields.get('issuetype')).get('name'), NAME)}; status {shaped(d(fields.get('status')).get('name'), NAME)}")
        say(f"   summary: {len(summary) if summary is not None else 'missing,'} characters (third-party text, not printed)")
    results.append(("PASS" if read_ok else "FAIL", f"the safe read of {key} succeeded and answered for {key}"))

    # 4. Permissions Jira reports for this account, in every expected project.
    asked = expected["should_have"] + expected["should_not_have"]
    word = lambda v: "yes" if v is True else "no" if v is False else "?"
    flagged, unreported, missing_needed = set(), [], []
    for number, project in enumerate(want, start=1):
        status, perms = api(base, "/rest/api/3/mypermissions", {"projectKey": project, "permissions": ",".join(asked)})
        table = d(d(perms).get("permissions"))
        label = f"4{'.' + str(number) if len(want) > 1 else ''}."
        say()
        if status != 200 or not table:
            say(f"{label} Permissions in {project}: Jira answered {status} ({jira_messages(perms)})")
            unreported += [f"{project}: all" ]
            continue
        have = {name: d(table.get(name)).get("havePermission") for name in asked}
        say(f"{label} Permissions Jira reports for this ACCOUNT in {project} (GET /mypermissions):")
        for name in expected["should_have"]:
            say(f"   {name:<20} {word(have[name]):<4}  (needed)")
        for name in expected["should_not_have"]:
            say(f"   {name:<20} {word(have[name]):<4}  (should not have){'   FLAG' if have[name] is True else ''}")
        flagged |= {n for n in expected["should_not_have"] if have[n] is True}
        unreported += [f"{project}: {n}" for n in asked if have[n] not in (True, False)]
        missing_needed += [f"{project}: {n}" for n in expected["should_have"] if have[n] is not True]
    scopes = ", ".join(s for s in expected.get("token_scopes") or [] if isinstance(s, str)) or "not recorded"
    say("   Jira reports what the ACCOUNT may do, not what this token may do. expected-access.yaml")
    say(f"   records the token as created with only {scopes}; Atlassian doesn't report a token's scopes")
    say("   back, and no write is tried, so the token's refusal of a write is not shown here.")
    results.append(("PASS" if not unreported else "FAIL",
                    "Jira reported every permission asked about" + (f" (NOT REPORTED: {', '.join(unreported)})" if unreported else "")))
    results.append(("PASS" if not missing_needed and not unreported else "FAIL",
                    f"the account has the needed permissions in every expected project ({', '.join(want)})"
                    + (f" (MISSING: {', '.join(missing_needed)})" if missing_needed else "")))
    order = [n for n in expected["should_not_have"] if n in flagged]
    results.append(("FLAG" if order else "PASS",
                    f"permissions the connection should not have: {len(order)} of {len(expected['should_not_have'])} held by the account"
                    + (f" ({', '.join(order)}; the read-only token scope is expected to keep them unused, not shown by this run)" if order else "")))
    return finish(results, save)


def denied(base: str, expected: dict, save: Path | None) -> int:
    results: list[tuple[str, str]] = []
    me, account = identity(base)
    say(f"Signed in as account {account} (read from the connection, GET /myself); active "
        f"{'yes' if d(me).get('active') is True else 'NO'}.")
    results.append(("PASS" if d(me).get("active") is True else "FAIL", "the connection acts as one active account, read from the connection"))
    say()
    target = expected["should_not_see"]
    status, answer = api(base, f"/rest/api/3/project/{target}")
    if status not in (200, 403, 404):
        raise CannotRun(f"Jira answered {status} for project {target}, which says nothing about whether it can be read")
    lookup_refused, lookup_status = status in (403, 404), status
    say(f"1. Read of a project key outside the expected set: project {target}")
    if lookup_refused:
        say(f"   INACCESSIBLE: Jira answered {status}: {jira_messages(answer, show=True)}")
        if status == 404:
            say("   Atlassian documents that this call answers 404 both when a project doesn't exist and when")
            say("   the account may not see it, so the answer can't tell which.")
        say("   Either way nothing can be read from it, and it is reported as inaccessible, not as empty.")
    else:
        say(f"   Jira answered {status}: the project is readable, so it is NOT outside this connection's reach.")

    status, answer = api(base, "/rest/api/3/search/jql", {"jql": f"project = {target}", "maxResults": 1, "fields": "key"})
    issues = d(answer).get("issues")
    say()
    say(f"2. A search inside project {target}: Jira answered {status}" + (f": {jira_messages(answer, show=True)}" if status != 200 else ""))
    if isinstance(answer, dict):
        say(f"   fields in Jira's answer (names only): {', '.join(sorted(shaped(f, FIELD) for f in answer)) or 'none'}")
    search_readable = False
    if status == 200 and isinstance(issues, list) and not issues:
        say("   WARNING: it returned 0 issues, exactly as an empty project would. A search alone couldn't")
        say(f"   tell this {'unfound' if lookup_status == 404 else 'refused'} project from an empty one (a project the account can't see likely looks")
        say("   the same; not shown here), so this check never trusts an empty search unless the project")
        say("   itself is visible; " + ("here the project lookup (1.) says it isn't." if lookup_refused
                                        else "here the project lookup (1.) says it IS readable, so this run fails."))
        results.append(("WARN", f"Jira's search answered a project key it {'could not find' if lookup_status == 404 else 'refused'} as empty (200, 0 issues); an empty search is not trusted"))
    elif status == 200:
        search_readable = True
        count = len(issues) if isinstance(issues, list) else "<unexpected value>"
        say(f"   It returned {count} issue(s) (or an answer of unexpected shape): {target}'s issues may be readable.")
    elif status in (400, 403, 404):
        say("   Refused, not an empty result.")
    else:
        raise CannotRun(f"Jira answered {status} to the search in {target}, neither a refusal nor a result, so whether its issues are readable couldn't be checked")
    results.append(("PASS" if lookup_refused and not search_readable else "FAIL",
                    f"{target} is reported as inaccessible from the project lookup, and no issue of it was readable"))

    project = expected["visible_projects"][0]
    status, answer = api(base, f"/rest/api/3/project/{project}")
    visible = status == 200 and d(answer).get("key") == project
    jql = f'project = {project} AND created < "2000-01-01"'
    status, answer = api(base, "/rest/api/3/search/jql", {"jql": jql, "maxResults": 1, "fields": "key"})
    issues = d(answer).get("issues")
    empty = status == 200 and isinstance(issues, list) and not issues
    say()
    say(f"3. For comparison: project {project} is {'visible (its project lookup answered 200)' if visible else 'NOT visible to this run'},")
    say(f"   and a search in it that has no results: {jql}")
    if empty and visible:
        say("   REACHABLE, EMPTY: Jira answered 200 with 0 issues. This is what empty looks like, and it is")
        say(f"   believed only because the lookup just above shows {project} is visible.")
    elif empty:
        say("   Jira answered 200 with 0 issues, but the project wasn't visible, so this isn't believed either.")
    else:
        say(f"   Jira answered {status}" + (f" with {len(issues)} issue(s)" if isinstance(issues, list) else f" ({jira_messages(answer)})"))
    results.append(("PASS" if visible and empty else "FAIL",
                    f"an empty search in visible project {project} is reported as reachable and empty, unlike the inaccessible project"))
    return finish(results, save)


class Parser(argparse.ArgumentParser):
    def error(self, message: str):  # type: ignore[override]
        raise CannotRun("the command line wasn't understood; run with --help to see the options")


def save_path(value: str | None) -> Path | None:
    if value is None:
        return None
    given = Path.cwd() / value
    path = given.resolve()
    if (EVIDENCE.resolve() not in path.parents or path.suffix != ".txt" or given.is_symlink()
            or (path.exists() and not path.is_file())):
        raise CannotRun("--save must name a .txt file (not a link) inside participant/evidence/jira-verify-connection/")
    return path


def main() -> int:
    parser = Parser(description=__doc__.splitlines()[0])
    parser.add_argument("--denied", action="store_true", help="try to read the project in should_not_see")
    parser.add_argument("--save", metavar="FILE", help="also save the checked output to this .txt file in the evidence folder")
    try:
        try:
            args = parser.parse_args()
        except SystemExit:  # --help: printed, nothing checked
            return 2
        save = save_path(args.save)
        expected = load_expected(EXPECTED)
        base = connect()  # every private value is registered for hiding before anything is held
        now = dt.datetime.now().astimezone()
        say(f"verify-jira-connection {VERSION}, run {now:%m-%d-%Y %-I:%M %p %Z}")
        say("Connection: Jira Cloud REST API v3. One unsigned request to the site finds its cloud ID; every")
        say("other request goes to api.atlassian.com, signed in with the API token from the environment")
        say("(expected to be loaded with read -rs; recorded in expected-access.yaml as scoped to reading only).")
        say()
        return denied(base, expected, save) if args.denied else verify(base, expected, save)
    except CannotRun as error:
        OUTPUT.clear()
        message = CONTROL.sub(" ", hide(str(error)))
        print(f"verify-jira-connection {VERSION}: couldn't run: "
              f"{message if not leftovers(message) else 'details withheld, because they may contain a private value'}",
              file=sys.stderr)
        return 2
    except Exception as error:
        OUTPUT.clear()
        print(f"verify-jira-connection {VERSION}: couldn't run: an unexpected {type(error).__name__}; details withheld",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
