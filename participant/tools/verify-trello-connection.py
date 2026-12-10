#!/usr/bin/env python3
"""Checks the Trello sandbox connection using read operations only.

Part of the trello-verify-connection quest. It reports who the connection acts as, the token's
scope (read or write) and expiry as Trello records them, the boards the member belongs to (by ID),
one safe read and what the token should not be able to do, then compares all of that with
participant/context/trello/expected-access.yaml, so a lost board is reported as a FAIL rather than
looking like an empty answer.

    (load TRELLO_KEY and TRELLO_TOKEN first: read -rs NAME && export NAME)
    .venv/bin/python participant/tools/verify-trello-connection.py [--save FILE]
    .venv/bin/python participant/tools/verify-trello-connection.py --denied [--save FILE]

The second form tries to read the board in should_not_see and reports it as inaccessible (missing,
or no permission), never as an empty board.

--as-of MM-DD-YYYY pretends today is another date (9:00 AM Eastern), for the expiry warning only, to
show what the check says about a token that expires next week. The output says so on its first line
and again on the line above the expiry; it can be saved, but not with --denied.

Safety:
- Every request goes through one function that only sends GET to api.trello.com and never follows
  a redirect. The key and token are sent in a sign-in header. The token is in one address only: the
  request that asks Trello about the token itself (its address must name it), sent over HTTPS and
  shown as <token>. Every address shown has the token replaced by <token>. The output ends with
  every request it made.
- The key, the token, the member's username, full name and ID are read from the connection or the
  environment and never printed (the member ID is shortened). The whole output is scanned with the
  quest app's own credential patterns, for each of those values and for any 16-character piece of
  the key or token; if anything is found, nothing is printed or saved. (A username or name that is
  very short, such as "Tom", or one of the check's own words is looked for only in Trello's text.)
- No card text is printed (it is third-party input): only IDs, counts and lengths. Board names are
  printed only if they look like a plain short name; anything else is printed as <unexpected value>.

Exit codes: 0 every check passed, 1 a check failed, 2 the check couldn't run.
"""

from __future__ import annotations

import argparse
import http.client
import datetime as dt
import json
import os
import re
import stat
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "1.2.0"
ROOT = Path(__file__).resolve().parents[2]
EXPECTED = ROOT / "participant/context/trello/expected-access.yaml"
EVIDENCE = ROOT / "participant/evidence/trello-verify-connection"
API = "https://api.trello.com"

TRELLO_ID = re.compile(r"[0-9a-f]{24}")
NAME = re.compile(r"[^\W_](?:[\w.'&-]| (?! )){0,59}")  # a board name, in any language
MODEL = re.compile(r"Board|Organization|Member|Enterprise")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\xa0\xad؜ ᠎ -‏ -  -⁯　﻿]+")
EASTERN = dt.timezone(dt.timedelta(hours=-5), "EST")  # the quest's times are Eastern

REQUESTS: list[str] = []  # every request made, in order (with placeholders, never real values)
OUTPUT: list[str] = []  # every line, held until the credential scan at the end
SECRETS: dict[str, str] = {}  # key, token, member ID -> placeholder; replaced anywhere, then scanned for
PERSONAL: dict[str, str] = {}  # username, full name -> placeholder; replaced as whole words, then scanned for
SHORT: list[str] = []  # a username or name too short or too common to hide everywhere: looked for in Trello text only
NEAR: list[str] = []  # parts of the username and name (4+ letters, accents taken off): Trello text holding one is hidden
PIECES: list[str] = []  # 16-character pieces of the key and token, scanned for at the end


class CannotRun(Exception):
    """The check couldn't run, so nothing was checked (exit 2)."""


def d(value: object) -> dict:
    """value if it is a mapping, otherwise an empty one: an odd answer can't crash the run."""
    return value if isinstance(value, dict) else {}


def fold(text: str) -> str:
    """Lower case, look-alike forms (such as full-width letters) made plain, accents taken off."""
    plain = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text))
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold()


def words_of(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", fold(text))  # letters and digits in any alphabet


def long_enough(word: str) -> bool:
    """4 or more characters, or 2 or more in an alphabet with longer letters (such as Chinese)."""
    return len(word) >= (4 if word.isascii() else 2)


def squeeze(text: str) -> str:
    return "".join(words_of(text))


def phrase_in(value: str, text: str) -> bool:
    """value appears in text as whole words (case, accents, spacing and marks ignored)."""
    phrase = " ".join(words_of(value))
    return bool(phrase) and f" {phrase} " in f" {' '.join(words_of(text))} "


def leftovers(text: str) -> list[str]:
    """The placeholders of any private value still present in text: the key, the token and the
    member ID anywhere (case ignored), the username and full name as whole words."""
    low = fold(text)
    found = {SECRETS[v] for v in SECRETS if fold(v) in low}
    found |= {PERSONAL[v] for v in PERSONAL if phrase_in(v, text)}
    if any(piece.lower() in low for piece in PIECES):
        found.add("<key or token>")
    return sorted(found)


def personal_text(text: str) -> bool:
    """Text from Trello (a board or app name, a message) that holds anything of the member's: a
    private value, a part of the username or name as a whole word, or the whole name run together."""
    words = set(words_of(text))
    return bool(leftovers(text)) or any(phrase_in(v, text) for v in SHORT) or any(part in words for part in NEAR) or any(
        long_enough(squeeze(v)) and squeeze(v) in squeeze(text) for v in PERSONAL)


def shaped(value: object, pattern: re.Pattern) -> str:
    """A value from Trello as it may be printed: only if it has the expected shape and holds nothing
    of the member's."""
    if not (isinstance(value, str) and pattern.fullmatch(value)):
        return "<unexpected value>"
    # An ID is letters a-f and digits: it can't name anyone, so only the private values are looked for.
    if leftovers(value) if pattern is TRELLO_ID else personal_text(value):
        return "<unexpected value>"
    return value


def hide(text: str) -> str:
    for value in sorted(SECRETS, key=len, reverse=True):
        text = re.sub(re.escape(value), lambda _m, v=value: SECRETS[v], text, flags=re.IGNORECASE)
    for value in sorted(PERSONAL, key=len, reverse=True):
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(value)}(?![A-Za-z0-9])", PERSONAL[value], text, flags=re.IGNORECASE)
    return text


def say(text: str = "") -> None:
    OUTPUT.extend(hide(text).split("\n"))


def when(value: dt.datetime) -> str:
    t = value.astimezone(EASTERN)
    return f"{t.month:02d}-{t.day:02d}-{t.year} {t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'} EST"


def scanner():
    sys.path.insert(0, str(ROOT))
    try:
        from quest_app.secret_patterns import scan_text
    except Exception:
        return None
    return scan_text


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow: the sign-in must not go elsewhere
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def get(path: str, query: dict | None = None) -> tuple[int, object]:
    """Reads one Trello address with GET and returns (HTTP status, answer). The answer is the JSON
    Trello sent, or its plain-text message as a string. The only way this script talks to Trello;
    it never sends any other method."""
    qs = f"?{urllib.parse.urlencode(query)}" if query else ""
    request = urllib.request.Request(f"{API}{path}{qs}", method="GET", headers={
        "Accept": "application/json",
        "Authorization": f'OAuth oauth_consumer_key="{os.environ["TRELLO_KEY"]}", oauth_token="{os.environ["TRELLO_TOKEN"]}"',
    })
    REQUESTS.append(f"{request.get_method()} api.trello.com{hide(path + qs)}")  # the method actually sent
    if request.get_method() != "GET":
        raise CannotRun("a request other than GET was about to be sent; stopped")
    try:
        with OPENER.open(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status = error.code
        try:
            raw = error.read()
        except (http.client.HTTPException, OSError) as inner:
            raise CannotRun(f"couldn't read Trello's answer ({type(inner).__name__})") from None
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
        raise CannotRun(f"couldn't reach Trello ({type(error).__name__})") from None
    if status == 429:
        raise CannotRun("Trello is limiting how fast this connection may ask; try again later")
    if 300 <= status < 400:
        raise CannotRun(f"Trello answered {status} (a redirect); redirects aren't followed")
    if status >= 500:
        raise CannotRun(f"Trello answered {status} (a server error); nothing could be checked")
    text = raw.decode("utf-8", "replace").strip()
    try:
        return status, json.loads(text) if text else None
    except (ValueError, RecursionError):
        return status, text


def message(answer: object) -> str:
    """Trello's own short error message, on one line, private values hidden; only plain short
    messages are printed."""
    if isinstance(answer, dict):
        answer = answer.get("message") or answer.get("error")
    if not isinstance(answer, str) or not answer.strip():
        return "no message"
    one = CONTROL.sub(" ", answer).strip()
    scan_text = scanner()
    if (len(one) > 120 or personal_text(one) or not re.fullmatch(r"[\w .,:;'()/-]+", one)
            or scan_text is None or scan_text(one)):
        return "Trello's message not printed"
    return one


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
    boards = data.get("visible_boards")
    if not isinstance(boards, list) or not all(isinstance(b, str) and TRELLO_ID.fullmatch(b) for b in boards):
        raise CannotRun(f"visible_boards in {path.name} must be a list of 24-character Trello board IDs")
    if len(set(boards)) != len(boards):
        raise CannotRun(f"visible_boards in {path.name} lists a board twice")
    for name in ("should_not_see", "sample_board"):
        if not (isinstance(data.get(name), str) and TRELLO_ID.fullmatch(data[name])):
            raise CannotRun(f"{name} in {path.name} must be one 24-character Trello board ID")
    if data["should_not_see"] in boards:
        raise CannotRun(f"{path.name} lists should_not_see as a visible board too")
    if boards and data["sample_board"] not in boards:
        raise CannotRun(f"sample_board in {path.name} must be one of visible_boards")
    models = data.get("no_write_to")
    if not isinstance(models, list) or not models or not all(isinstance(m, str) and MODEL.fullmatch(m) for m in models):
        raise CannotRun(f"no_write_to in {path.name} must list Board, Organization, Member or Enterprise")
    warn = data.get("warn_days_before_expiry")
    if type(warn) is not int or not 1 <= warn <= 60:
        raise CannotRun(f"warn_days_before_expiry in {path.name} must be a whole number of days from 1 to 60")
    return data


def connect() -> None:
    key = os.environ.get("TRELLO_KEY", "").strip()
    token = os.environ.get("TRELLO_TOKEN", "").strip()
    if not (key and token):
        raise CannotRun("load TRELLO_KEY and TRELLO_TOKEN first (read -rs NAME && export NAME)")
    if not re.fullmatch(r"[0-9a-f]{32}", key):
        raise CannotRun("TRELLO_KEY must be the 32-character API key from the Power-Up's Trello Auth page")
    if len(token) < 32 or not re.fullmatch(r"[A-Za-z0-9]+", token):
        raise CannotRun("TRELLO_TOKEN doesn't look like a Trello token (letters and digits, at least 32)")
    os.environ["TRELLO_KEY"], os.environ["TRELLO_TOKEN"] = key, token
    SECRETS[token] = "<token>"
    SECRETS[key] = "<key>"
    for value in (key, token):
        PIECES.extend(value[i:i + 16] for i in range(0, len(value) - 15))


def identity() -> tuple[dict, str]:
    """Who the connection acts as; registers the member's private values for hiding."""
    status, me = get("/1/members/me", {"fields": "id,username,fullName"})
    member = d(me).get("id")
    if status == 401:
        raise CannotRun("Trello didn't accept the key and token (401): the token may be expired or "
                        "revoked, or the key and token don't belong together")
    if status != 200 or not isinstance(member, str) or not TRELLO_ID.fullmatch(member):
        raise CannotRun(f"Trello answered {status} when asked who this connection is (its message isn't shown:"
                        " it could hold the member's name)")
    SECRETS[member] = f"{member[:4]}… (24 characters)"
    own = Path(__file__).read_text(encoding="utf-8") + EXPECTED.read_text(encoding="utf-8")
    for private in (d(me).get("username"), d(me).get("fullName")):
        if isinstance(private, str) and private.strip():
            # A short value (such as "Tom") or one of this check's own words (such as "Mark") can't be
            # hidden everywhere without hiding the check's own text; it never appears in the check's
            # text as the member's, so it is looked for only in what Trello sends (board names etc.).
            if not long_enough(squeeze(private)) or phrase_in(private, own):
                SHORT.append(private.strip())
            else:
                PERSONAL[private.strip()] = "<personal value>"
            NEAR.extend(part for part in words_of(private) if long_enough(part) and not part.isdigit())
    return me, member


def token_record() -> dict:
    """What Trello records about the token itself: its member, app name, expiry and permissions."""
    status, info = get(f"/1/tokens/{os.environ['TRELLO_TOKEN']}",
                       {"fields": "identifier,idMember,dateCreated,dateExpires,permissions"})
    if status != 200 or not isinstance(info, dict):
        raise CannotRun(f"Trello answered {status} when asked about the token ({message(info)})")
    return info


def remaining(left: dt.timedelta) -> str:
    """Time left in days and hours (or minutes), rounded down, so it never says more than there is."""
    days, hours, minutes = left.days, left.seconds // 3600, left.seconds % 3600 // 60
    parts = [f"{days} day{'s' if days != 1 else ''}"] if days else []
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    elif minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    elif days and left.seconds:
        parts.append("and under a minute")
    return " ".join(parts) or "less than a minute"


def parse_time(value: object) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if not t.tzinfo:
        return None
    try:
        (t - dt.timedelta(days=400)).astimezone(EASTERN), (t + dt.timedelta(days=400)).astimezone(EASTERN)
    except OverflowError:
        return None
    return t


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
        raise CannotRun("the quest app's credential patterns aren't available; run this with .venv/bin/python")
    findings, left = scan_text(text), leftovers(text)
    scanned = len(OUTPUT)
    short_note = "; a short or common username or name only in Trello's text" if SHORT else ""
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
    text += (f"\nPASS  no key, token or private value in this output or in any address shown (scanned {scanned} lines"
             f" with the quest app's patterns, and for the key, the token, any 16-character piece of either, the"
             f" member's username, name and ID{short_note}: 0 found)"
             f"\nRESULT: {'PASSED' if passed else 'FAILED'}"
             + (f" (with {' and '.join(noted)}: read the lines marked so above)" if noted else "")
             + "\n")
    if save is not None and (personal_text(str(save.relative_to(ROOT))) or scan_text(str(save))):
        print("[output withheld: the --save file name holds something that looks like a credential or a private"
              " value]\nRESULT: COULDN'T RUN (nothing saved)")
        return 2
    print(text, end="")
    if save is not None:
        try:
            fd = open_in_evidence(save)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    print("Not saved: that name isn't an ordinary file.")
                    return 2
                if os.fstat(fd).st_nlink > 1:
                    print("Not saved: that file has another name (a hard link), so it could be outside the evidence folder.")
                    return 2
                os.ftruncate(fd, 0)
                os.write(fd, text.encode("utf-8"))
            finally:
                os.close(fd)
        except OSError as error:
            print(f"Not saved: the file couldn't be written ({type(error).__name__}).")
            return 2
        print(f"Saved: {save.relative_to(ROOT)}")
    return 0 if passed else 1


def verify(expected: dict, save: Path | None, today: dt.datetime, pretend: bool) -> int:
    results: list[tuple[str, str]] = []

    # 1. Identity, read from the connection.
    me, member = identity()
    say("1. Identity, read from the connection (GET /1/members/me), not typed in:")
    say(f"   member ID {SECRETS[member]}")
    for field, label in (("username", "username"), ("fullName", "full name")):
        say(f"   {label}: " + ("present, not shown (personal)" if isinstance(d(me).get(field), str) and d(me)[field].strip()
                               else "not in Trello's answer"))
    results.append(("PASS", "the connection acts as one Trello member, read from the connection"))

    # 2. The token's own record: member, scope, expiry.
    info = token_record()
    owner = d(info).get("idMember")
    perms = [p for p in info.get("permissions") or [] if isinstance(p, dict)] if isinstance(info.get("permissions"), list) else []
    created, expires = parse_time(info.get("dateCreated")), info.get("dateExpires")
    say()
    say("2. The token, as Trello records it (GET /1/tokens/<token>):")
    say(f"   belongs to {'this member' if owner == member else 'ANOTHER member' if isinstance(owner, str) else '<unexpected value>'}; "
        f"app {shaped(info.get('identifier'), NAME)}; created {when(created) if created else '<unexpected value>'}")
    say("   permissions (what this token may do, whatever the member could do):")
    for p in perms:
        model = shaped(p.get("modelType"), MODEL)
        target = "every one (*)" if p.get("idModel") == "*" else "one, by ID" if isinstance(p.get("idModel"), str) else "<unexpected value>"
        say(f"     {model:<13} {target:<14} read {'yes' if p.get('read') is True else 'no'}, write {'YES' if p.get('write') is True else 'no'}")
    writable = sorted({shaped(p.get("modelType"), MODEL) for p in perms if p.get("write") is not False})
    scope = "read" if perms and not writable else "write" if perms else "<not reported>"
    say(f"   scope: {scope}")
    results.append(("PASS" if owner == member else "FAIL", "the token belongs to the member the connection acts as"))
    results.append(("PASS" if scope == "read" else "FAIL", "the token's scope is read only (no permission allows writing)"))

    # Expiry, and the warning a week before it.
    warn_days = expected["warn_days_before_expiry"]
    if pretend:
        say(f"   AS-OF DATE SET: this run pretends today is {when(today)} (expiry warning only)")
    if expires is None and "dateExpires" in info:
        say("   expires: never")
        results.append(("FAIL", "the token has an expiry date (this one never expires)"))
    else:
        end = parse_time(expires)
        if end is None:
            say("   expires: <unexpected value>")
            results.append(("FAIL", "Trello reported the token's expiry date"))
        else:
            left = end - today
            span = remaining(left)
            warn_from = end - dt.timedelta(days=warn_days)
            say(f"   expires: {when(end)}; " + (f"{span} left" if left.total_seconds() > 0 else "EXPIRED"))
            say(f"   warns {warn_days} days or fewer before expiry: from {when(warn_from)}")
            if left.total_seconds() <= 0:
                results.append(("FAIL", f"the token has not expired (it expired {when(end)})"))
            elif left <= dt.timedelta(days=warn_days):
                results.append(("WARN", f"the token expires in {span} ({when(end)}): make a new one before then"))
            else:
                results.append(("PASS", f"the token is more than {warn_days} days from expiry ({span} left)"))

    # 3. Every reachable board, by stable ID.
    status, boards = get("/1/members/me/boards", {"filter": "all", "fields": "id,name,closed"})
    if status != 200 or not isinstance(boards, list):
        raise CannotRun(f"Trello answered {status} when asked for the reachable boards ({message(boards)})")
    seen = [(shaped(d(b).get("id"), TRELLO_ID), shaped(d(b).get("name"), NAME), d(b).get("closed") is True) for b in boards]
    ids = [i for i, _, _ in seen]
    say()
    say(f"3. Boards the member belongs to ({len(seen)}; GET /1/members/me/boards), by ID, with the name (which can change).")
    say("   (Public boards and boards visible through a Workspace aren't in this list; see the notes.)")
    for i, name, closed in sorted(seen):
        tag = "expected" if i in expected["visible_boards"] else "NOT EXPECTED"
        say(f"   {i}  {name}{'  (closed)' if closed else ''}  [{tag}]")
    if not seen:
        say("   none")
    missing = [b for b in expected["visible_boards"] if b not in ids]
    archived = [i for i, _, closed in seen if closed and i in expected["visible_boards"]]
    extra = [i for i in ids if i not in expected["visible_boards"]]
    results.append(("PASS" if seen and "<unexpected value>" not in ids and len(set(ids)) == len(ids) else "FAIL",
                    f"Trello listed the boards the member belongs to ({len(ids)}, each with a readable ID)"))
    results.append(("PASS" if not missing and expected["visible_boards"] else "FAIL",
                    "every expected board is reachable" + (f" (LOST ACCESS: {', '.join(missing)})" if missing else "")
                    + ("" if expected["visible_boards"] else " (NONE EXPECTED YET: add the IDs above to expected-access.yaml)")))
    results.append(("PASS" if not archived else "FAIL",
                    "no expected board is closed (archived)" + (f" (CLOSED: {', '.join(archived)})" if archived else "")))
    results.append(("PASS" if not extra else "FAIL", "no board beyond the expected ones among the boards the member belongs to" + (f" (ALSO REACHES: {', '.join(extra)})" if extra else "")))
    results.append(("PASS" if expected["should_not_see"] not in ids else "FAIL", f"{expected['should_not_see']} is not among the boards the member belongs to"))

    # 4. One safe read: the sample board's lists and cards (counts only).
    board = expected["sample_board"]
    s1, b = get(f"/1/boards/{board}", {"fields": "id,name"})
    s2, cards = get(f"/1/boards/{board}/cards", {"fields": "id,name,idList"})
    read_ok = s1 == 200 and d(b).get("id") == board and s2 == 200 and isinstance(cards, list)
    if read_ok:
        records = [c for c in cards if isinstance(c, dict) and isinstance(c.get("id"), str) and TRELLO_ID.fullmatch(c["id"])]
        if len(records) != len(cards):
            say(f"   {len(cards) - len(records)} card(s) in Trello's answer aren't card records (no 24-character ID)")
            read_ok = False
        cards = records
    say()
    say(f"4. Safe read: board {board} answered {s1}, its cards answered {s2}")
    if read_ok:
        lengths = [len(c["name"]) for c in cards if isinstance(d(c).get("name"), str)]
        say(f"   board {shaped(d(b).get('id'), TRELLO_ID)} ({shaped(d(b).get('name'), NAME)}): {len(cards)} card(s) in "
            f"{len({c.get('idList') for c in cards if isinstance(c.get('idList'), str)})} list(s); card titles {', '.join(map(str, lengths)) or 'none'} characters "
            "(third-party text, not printed)")
    results.append(("PASS" if read_ok and cards else "FAIL",
                    f"the safe read of board {board} succeeded and returned its cards" + ("" if not read_ok or cards else " (NO CARDS: an empty answer isn't proof of a read)")))

    # 5. What the token should not be able to do.
    say()
    say("5. Permissions this token should not have (from its own record in section 2):")
    held = []
    for model in expected["no_write_to"]:
        rows = [p for p in perms if p.get("modelType") == model]
        can = any(p.get("write") is not False for p in rows)
        held += [model] if can else []
        say(f"   write to {model:<13} {'HELD' if can else 'not held'}{'' if rows else ' (inferred: no permission is listed for it at all)'}")
    every = sorted({shaped(p.get("modelType"), MODEL) for p in perms if p.get("idModel") == "*" and p.get("read") is True})
    say("   reads every " + (", every ".join(every) if every else "<none>") + " this member can see (Trello can't limit a token to one board)")
    results.append(("PASS" if not held else "FAIL", f"the token holds none of the {len(expected['no_write_to'])} write permissions it should not have"
                    + (f" (HELD: {', '.join(held)})" if held else "")))
    results.append(("FLAG" if every else "PASS", "the token's reach is limited to what it needs" + (
        f" (it reads every {', every '.join(every)} the member can see, including boards added later; broader than one board)" if every else "")))
    return finish(results, save)


def denied(expected: dict, save: Path | None) -> int:
    results: list[tuple[str, str]] = []
    identity()
    board, sample = expected["should_not_see"], expected["sample_board"]
    say("The token still works (so a refusal below isn't just a dead token):")
    s0, ok = get(f"/1/boards/{sample}", {"fields": "id"})
    alive = s0 == 200 and d(ok).get("id") == sample
    say(f"   board {sample} answered {s0}")
    results.append(("PASS" if alive else "FAIL", f"the token can still read the expected board {sample}"))
    say()
    say(f"Trying to read board {board}, which this connection must not reach:")
    s1, b = get(f"/1/boards/{board}", {"fields": "id,name"})
    s2, cards = get(f"/1/boards/{board}/cards", {"fields": "id"})
    for label, status, answer in (("the board", s1, b), ("its cards", s2, cards)):
        kind = ("inaccessible: not found (missing, or no permission)" if status == 404 else
                "inaccessible: refused (no permission)" if status in (401, 403) else
                "READABLE" if status == 200 else
                f"unexpected answer {status} (not a not-found or refusal, so it shows nothing about access)")
        extra = ""
        if status == 200 and isinstance(answer, list):
            extra = f", {len(answer)} card(s){' (it would look EMPTY)' if not answer else ''}"
        say(f"   {label}: {status} {kind}{extra}; Trello said: {message(answer) if status != 200 else '(an answer, not shown)'}")
    refused = s1 in (401, 403, 404) and s2 in (401, 403, 404)
    results.append(("PASS" if refused else "FAIL",
                    f"board {board} is reported as inaccessible (missing, or no permission), not as an empty board"))
    say("   (A made-up ID answers 404, not found. A real board this member may not see is expected to answer")
    say("   401 or 403; the check reports any of them as inaccessible, and never as an empty board.)")
    return finish(results, save)


def open_in_evidence(save: Path) -> int:
    """Opens the --save file for writing without following any link, at the moment of writing: each
    folder from the repository root down is opened by itself with O_NOFOLLOW (made if missing), and
    the file is opened inside the last one. So a folder swapped for a link during the run is refused
    (ELOOP or ENOTDIR), not followed. The caller also refuses anything but an ordinary file with one
    name (a hard link could lead elsewhere)."""
    folder = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in save.parent.relative_to(ROOT).parts:
            try:
                os.mkdir(part, 0o755, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(part, folder, dir_fd=fd)
            os.close(fd)
            fd = child
        return os.open(save.name, os.O_WRONLY | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW, 0o644, dir_fd=fd)
    finally:
        os.close(fd)


def save_path(value: str | None) -> Path | None:
    """The --save file, only if it is a plainly named .txt file inside the evidence folder, reached
    without any link on the way (a linked folder could lead outside the repository)."""
    if value is None:
        return None
    refuse = "--save must name a plain .txt file (letters, digits, . _ -) inside participant/evidence/trello-verify-connection/, with no link on the way"
    path = Path(os.path.normpath(Path.cwd() / value))
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}\.txt", path.name) or EVIDENCE not in path.parents:
        raise CannotRun(refuse)
    step = ROOT
    for part in path.relative_to(ROOT).parts:
        step = step / part
        if step.is_symlink():
            raise CannotRun(refuse)
    return path


class Parser(argparse.ArgumentParser):
    def error(self, message):  # bad arguments are "couldn't run" (exit 2), like every other refusal
        # argparse's own message repeats the rejected text, which could be a pasted secret: not shown.
        raise CannotRun("the options weren't understood (what was typed isn't repeated, in case it held a"
                        " secret); use --denied, --save FILE or --as-of MM-DD-YYYY")


def main() -> int:
    parser = Parser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--denied", action="store_true", help="try to read the board in should_not_see")
    parser.add_argument("--save", metavar="FILE", help="also save the checked output to this .txt file in the evidence folder")
    parser.add_argument("--as-of", metavar="MM-DD-YYYY", help="pretend today is this date, for the expiry warning only (not with --denied)")
    try:
        args = parser.parse_args()
        save = save_path(args.save)
        today, pretend = dt.datetime.now(dt.timezone.utc), False
        if args.as_of is not None:
            if args.denied:
                raise CannotRun("--as-of is only for the expiry warning; it can't be used with --denied")
            try:
                today = dt.datetime.strptime(args.as_of, "%m-%d-%Y").replace(hour=9, tzinfo=EASTERN)
            except ValueError:
                raise CannotRun("--as-of must be a date like 01-04-2027") from None
            if abs(today - dt.datetime.now(dt.timezone.utc)) > dt.timedelta(days=400):
                raise CannotRun("--as-of must be within 400 days of today")
            pretend = True
        expected = load_expected(EXPECTED)
        connect()
        stamp = when(dt.datetime.now(dt.timezone.utc))
        say(f"verify-trello-connection {VERSION}, {'denied run' if args.denied else 'run'} {stamp}"
            + (f"; AS-OF: pretends today is {when(today)}, for the expiry warning only" if pretend else ""))
        say("Connection: Trello REST API (api.trello.com), signed in with the API key and token from the")
        if args.denied:
            say("environment (expected to be loaded with read -rs), sent in a header; this run puts the token in")
            say("no address.")
        else:
            say("environment (expected to be loaded with read -rs), sent in a header. The token is in one address")
            say("only, the request about the token itself, sent over HTTPS and shown below as <token>.")
        say()
        return denied(expected, save) if args.denied else verify(expected, save, today, pretend)
    except CannotRun as reason:
        OUTPUT.clear()
        line = f"COULDN'T RUN: {hide(str(reason))}. Nothing was checked or saved."
        scan_text = scanner()
        if scan_text is None or scan_text(line) or leftovers(line):
            line = "COULDN'T RUN: (the reason isn't shown: it held something that looks like a credential or a private value). Nothing was checked or saved."
        print(line)
        return 2


if __name__ == "__main__":
    sys.exit(main())
