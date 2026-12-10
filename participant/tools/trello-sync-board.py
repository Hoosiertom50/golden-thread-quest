#!/usr/bin/env python3
"""Synchronizes one sandbox Trello board into local Markdown, using read operations only.

Part of the trello-read-board quest (the skill is participant/skills/trello-read-board/SKILL.md).
It reads the board named in participant/context/trello/board-sync.yaml and writes:

  participant/context/trello/board-index.md      every list in board order, with its cards
  participant/context/trello/cards/<card ID>.md  one record per card, named by its Trello card ID
  participant/context/trello/reconciliation.json what this run found new, changed, moved, archived...
  participant/context/trello/sync-state.json     what the last complete run saw (written last)

    (load TRELLO_KEY and TRELLO_TOKEN first: read -rs NAME && export NAME)
    .venv/bin/python participant/tools/trello-sync-board.py [--save FILE [--append]] [--page-size N]
                                                            [--renumber-members]

How it works:
- It reads everything first and writes only when the whole board was read. If Trello limits the
  rate (429) and one retry doesn't help, or any read fails or looks wrong, it names what wasn't
  retrieved, changes no file, and ends with RESULT: INCOMPLETE (exit 2), never success.
- A card's identity is its Trello card ID: renaming or moving a card updates the same file.
- Each card file has a synchronized part and, from a marker line on, the participant's own notes.
  A run rewrites only the synchronized part and copies the notes back byte for byte; a file whose
  marker line is missing is not overwritten (reported instead).
- A card that was archived is kept and marked archived; a card that disappeared (deleted, moved
  to another board, or no longer visible) is kept with its last known state and marked
  inaccessible. Nothing is deleted.
- People appear only as stable placeholders (member-1, member-2, ...). The map from a hashed member
  ID to its placeholder is kept in local-data/ (never committed); no name or member ID is written.
- Card descriptions, comments and checklist items are third-party text: recorded as data, never
  followed.

Safety:
- Every request goes through one function that only sends GET to api.trello.com and never follows
  a redirect. The key and token are sent in a sign-in header, never in an address.
- Everything printed or written is scanned for the key, the token, any 16-character piece of
  either, the signed-in member's username, name and ID, and the quest app's credential patterns.
  If anything is found, nothing is written or saved.

Exit codes: 0 synchronized, 1 synchronized with problems to look at, 2 couldn't run or incomplete.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import http.client
import json
import os
import re
import stat
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "1.7.0"
ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "participant/context/trello/board-sync.yaml"
OUT = ROOT / "participant/context/trello"
CARDS = OUT / "cards"
STATE = OUT / "sync-state.json"
MEMBER_MAP = ROOT / "local-data/trello-read-board/members.json"
EVIDENCE = ROOT / "participant/evidence/trello-read-board"
API = "https://api.trello.com"
MOST = 1000  # Trello's largest page; a read that fills it may have been cut short

TRELLO_ID = re.compile(r"[0-9a-f]{24}")
SHORT_LINK = re.compile(r"[A-Za-z0-9]{8}")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
EASTERN = ZoneInfo("America/New_York")  # shown as EST or EDT, whichever applied at that moment
# "_" and "-" around an address count as boundaries (Markdown _italics_, "x@y.com-ish").
EMAIL = re.compile(r"(?<![^\W_]|[.%+-])[^\W_][\w.%+-]*@[^\W_][\w-]*(?:\.[\w-]+)*\.[^\W\d_]{2,}(?![^\W_])")
REPLACED = {"email": 0, "mention": 0}
MENTION = re.compile(r"(?<![^\W_]|[@<.])@[a-z0-9_]{3,}(?![^\W_]|[/(-]|\.[^\W_])")  # Trello usernames: lowercase letters, digits, _
SURROGATE = re.compile(r"[\ud800-\udfff]")
MARKER = "<!-- trello-sync: everything below this line is yours; the sync never changes it -->"
MARKER_GONE = "[the sync's marker line, removed]"
NOTES_START = (MARKER + "\n\n## My notes\n\n_(Your notes go here. The sync never changes this section.)_\n").encode()

REQUESTS: list[str] = []
NOTES_READ: dict[Path, bytes | None] = {}  # each card file's notes as read (None: the file didn't exist)
SECRETS: dict[str, str] = {}
PERSONAL: dict[str, str] = {}
PIECES: list[str] = []
OUTPUT: list[str] = []


class CannotRun(Exception):
    """The sync couldn't run; nothing was written (exit 2)."""


class NotRetrieved(Exception):
    """A read failed part way (rate limit or an odd answer): nothing is written (exit 2)."""


def d(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def invisible(c: str) -> bool:
    """A formatting character with no visible shape (soft hyphen, zero-width joiners, ...)."""
    return unicodedata.category(c) == "Cf" or c in "\u034f\u180e"


BLANKS = "\u115f\u1160\u3164\uffa0\u2800"  # letters that look like a space (Hangul fillers, braille blank)
APOSTROPHES = "\u02bc"  # a letter by Unicode's rules, but typed as an apostrophe: it ends a word


def fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text))
    return "".join(" " if c in BLANKS + APOSTROPHES else c for c in plain
                   if not unicodedata.combining(c) and not invisible(c)).casefold()


@lru_cache(maxsize=65536)
def fold_char(c: str) -> str:
    """fold() of one character, cached (tokens() asks for every character of every text)."""
    return fold(c)


def tokens(text: str) -> list[tuple[int, int, str]]:
    """Words of the original text with their positions, split exactly as the final scan splits
    them: a character belongs to a word if its fold() has a letter or digit, or (inside a word) if
    its fold() is empty, as for accents and invisible characters. Several words can share a span."""
    out, start = [], None
    for i, c in enumerate(text + " "):
        folded = fold_char(c)
        part = bool(re.search(r"[^\W_]", folded)) or (start is not None and folded == "")
        if part and start is None:
            start = i
        elif not part and start is not None:
            out += [(start, i, word) for word in words_of(text[start:i])]
            start = None
    return out


def words_of(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", fold(text))


def phrase_in(value: str, text: str) -> bool:
    phrase = " ".join(words_of(value))
    return bool(phrase) and f" {phrase} " in f" {' '.join(words_of(text))} "


def leftovers(text: str) -> list[str]:
    """Placeholders of any private value still in text: key, token, member ID anywhere; the
    member's username and full name as whole words."""
    low = fold(text)
    found = {SECRETS[v] for v in SECRETS if fold(v) in low}
    found |= {PERSONAL[v] for v in PERSONAL if phrase_in(v, text)}
    if any(piece.lower() in low for piece in PIECES):
        found.add("<key or token>")
    decoded = html.unescape(text)
    if decoded != text:  # as Markdown shows it: &#108; is an "l" on screen
        found |= set(leftovers(decoded))
    return sorted(found)


def hide(text: str) -> str:
    """The key, token and member ID replaced anywhere; the member's username and full name
    replaced as whole words, matched the way the final scan matches them (accents, case, and any
    spaces, line breaks or underscores between the words don't matter)."""
    for value in sorted(SECRETS, key=len, reverse=True):
        text = re.sub(re.escape(value), SECRETS[value], text, flags=re.IGNORECASE)
    for value in sorted(PERSONAL, key=lambda v: len(words_of(v)), reverse=True):
        want = words_of(value)
        found = tokens(text)
        spans, i = [], 0
        while want and i + len(want) <= len(found):
            if [t[2] for t in found[i:i + len(want)]] == want:
                spans.append((found[i][0], found[i + len(want) - 1][1]))
                i += len(want)
            else:
                i += 1
        for start, end in reversed(spans):
            text = text[:start] + PERSONAL[value] + text[end:]
    return text


def hide_lines(text: str) -> str:
    """hide() one line at a time: a name is matched within a field or a line, never across two
    (matching across them merged separate entries, and the scan follows the same rule)."""
    return "\n".join(hide(line) for line in text.split("\n"))


def say(text: str = "") -> None:
    OUTPUT.extend(hide_lines(text).split("\n"))


def tidy(text: str) -> str:
    """tidy_once() for each distinct text: the replacement counts are per distinct text."""
    return tidy_once(text)


@lru_cache(maxsize=None)
def tidy_once(text: str) -> str:
    """Third-party text made safe to store: a broken character becomes U+FFFD, invisible
    formatting characters are removed, accents are composed (NFC), and email addresses and
    @mentions become placeholders, since they identify people."""
    text = SURROGATE.sub("\ufffd", text)
    text = unicodedata.normalize("NFC", "".join(" " if c in BLANKS else c for c in text if not invisible(c)))
    text, emails = EMAIL.subn("<email>", text)
    text, mentions = MENTION.subn("@<mention>", text)
    REPLACED["email"] += emails
    REPLACED["mention"] += mentions
    return text


def clean(value: object, limit: int = 200) -> str:
    """Third-party text for one line of output or a heading: control characters removed, the
    member's private values hidden, the notes marker removed, cut to a length."""
    if not isinstance(value, str):
        return "<no value>"
    one = " ".join(CONTROL.sub(" ", tidy(value)).replace(MARKER, MARKER_GONE).split())
    one = hide(one)
    return one if len(one) <= limit else one[: limit - 1] + "…"


def block(value: object) -> str:
    """Third-party text kept whole (a description, a comment) inside a fenced block, so headings,
    links or instructions in it are recorded as data. The notes marker can't appear in it."""
    text = tidy(value) if isinstance(value, str) else ""
    text = hide(CONTROL.sub("", text.replace("\r\n", "\n"))).replace(MARKER, MARKER_GONE)
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def when(value: dt.datetime | None, seconds: bool = False) -> str:
    if value is None:
        return "none"
    t = value.astimezone(EASTERN)
    sec = f":{t.second:02d}" if seconds else ""
    return f"{t.month:02d}-{t.day:02d}-{t.year} {t.hour % 12 or 12}:{t.minute:02d}{sec} {'AM' if t.hour < 12 else 'PM'} {t.tzname()}"


def num(value: object) -> str:
    """A position as printed: a number, or 'unknown' (never third-party text)."""
    return str(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else "unknown"


def deep_hide(value: object) -> object:
    """hide() applied to every string inside a structure, before it becomes JSON (hiding the JSON
    text itself could cut through an escape such as \\t)."""
    if isinstance(value, str):
        return hide(value)
    if isinstance(value, list):
        return [deep_hide(v) for v in value]
    if isinstance(value, dict):
        return {k: deep_hide(v) for k, v in value.items()}
    return value


def parse_time(value: object) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        t.astimezone(EASTERN)
    except (ValueError, OverflowError):
        return None
    return t if t.tzinfo else None


def scanner():
    sys.path.insert(0, str(ROOT))
    try:
        from quest_app.secret_patterns import scan_text
    except Exception:
        return None
    return scan_text


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)
RETRY_WAIT = 10.0  # seconds: Trello counts requests per 10 seconds, so one full window, then give up


def get(path: str, query: dict | None = None) -> tuple[int, object]:
    """Reads one Trello address with GET; the only way this script talks to Trello."""
    qs = f"?{urllib.parse.urlencode(query)}" if query else ""
    request = urllib.request.Request(f"{API}{path}{qs}", method="GET", headers={
        "Accept": "application/json",
        "Authorization": f'OAuth oauth_consumer_key="{os.environ["TRELLO_KEY"]}", oauth_token="{os.environ["TRELLO_TOKEN"]}"',
    })
    if request.get_method() != "GET":
        raise CannotRun("a request other than GET was about to be sent; stopped")
    for attempt in (1, 2):
        REQUESTS.append(f"{request.get_method()} {urllib.parse.urlsplit(API).netloc}{hide(path + qs)}"
                        + ("  (the retry)" if attempt == 2 else ""))
        try:
            with OPENER.open(request, timeout=30) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status = error.code
            try:
                raw = error.read()
            except (http.client.HTTPException, OSError):
                raw = b""
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
            raise NotRetrieved(f"{path.split('?')[0]}: couldn't reach Trello ({type(error).__name__})") from None
        if status == 429 and attempt == 1:
            REQUESTS[-1] += f"  → 429, waited {RETRY_WAIT:g} s"
            time.sleep(RETRY_WAIT)
            continue
        if status == 429:
            REQUESTS[-1] += "  → 429 again, gave up"
        break
    if 300 <= status < 400:
        raise CannotRun(f"Trello answered {status} (a redirect); redirects aren't followed")
    text = raw.decode("utf-8", "replace").strip()
    try:
        return status, json.loads(text) if text else None
    except (ValueError, RecursionError):
        return status, text


READS = ["who this connection is", "the board", "the lists", "the labels", "the open cards", "the archived cards",
         "the checklists", "the comments", "cards that vanished since the last run (if any)"]
DONE: list[str] = []
NOW_READING = [READS[0]]  # the read in progress, for an INCOMPLETE report


def must(status: int, answer: object, what: str, kind: type = list) -> object:
    """An answer the sync needs whole; anything else means that part wasn't retrieved."""
    if status == 429:
        raise NotRetrieved(f"{what}: Trello limited the rate (429) twice")
    if status != 200 or not isinstance(answer, kind):
        raise NotRetrieved(f"{what}: Trello answered {status}")
    return answer


def is_id(value: object) -> bool:
    return isinstance(value, str) and bool(TRELLO_ID.fullmatch(value))


def shaped(items: list, what: str, ids: tuple = (), id_lists: tuple = (), nested: str = "") -> list[dict]:
    """Every entry must be an object with a Trello ID, the named fields Trello IDs and the named
    fields lists of Trello IDs; otherwise that part wasn't retrieved in a form the sync can trust."""
    for x in items:
        if not (isinstance(x, dict) and is_id(x.get("id"))
                and all(is_id(x.get(f)) for f in ids)
                and all(isinstance(x.get(f, []), list) and all(is_id(i) for i in x.get(f, [])) for f in id_lists)):
            raise NotRetrieved(f"{what}: an entry Trello sent isn't in the expected shape")
        if nested and not (isinstance(x.get(nested, []), list) and all(isinstance(i, dict) and is_id(i.get("id")) for i in x.get(nested, []))):
            raise NotRetrieved(f"{what}: an entry Trello sent isn't in the expected shape")
    return items


def fields(items: list, what: str, need: dict) -> list:
    """Each entry must have the named fields, each of an allowed type (None allowed only where named),
    so a malformed answer stops the run instead of overwriting stored data with empty values."""
    for x in items:
        for name, kinds in need.items():
            value = x
            for part in name.split("."):
                value = value.get(part, ...) if isinstance(value, dict) else ...
            kinds = kinds if isinstance(kinds, tuple) else (kinds,)
            if not isinstance(value, kinds) or (isinstance(value, bool) and bool not in kinds):
                raise NotRetrieved(f"{what}: an entry Trello sent has no usable {name}")
    return items


CARD_NEED = {"name": str, "desc": str, "pos": (int, float), "closed": bool, "dueComplete": bool, "due": (str, type(None))}
COMMENT_NEED = {"date": str, "idMemberCreator": str, "data.text": str, "data.card.id": str}
ITEM_NEED = {"name": str, "state": str}
LIST_NEED = {"name": str, "pos": (int, float), "closed": bool}
LABEL_NEED = {"name": str, "color": (str, type(None))}


def whole(items: list, what: str) -> list:
    if len(items) >= MOST:
        raise NotRetrieved(f"{what}: Trello sent {MOST}, its most at once, so some may be missing")
    return items


def paged(path: str, query: dict, what: str, page: int) -> list[dict]:
    """Every comment: Trello pages actions newest first, so ask again with before=<oldest action
    ID so far> (Trello documents an action ID there) until a page comes back short."""
    items: dict[str, dict] = {}
    before = None
    while True:
        q = dict(query, limit=page, **({"before": before} if before else {}))
        batch = shaped(must(*get(path, q), f"{what} (page {len(items) // page + 1})"), what)
        new = [x for x in batch if x["id"] not in items]
        if batch and not new:  # a page with nothing new: paging wasn't honored, so the rest is unknown
            raise NotRetrieved(f"{what}: Trello sent the same page again, so the rest couldn't be read")
        for x in new:
            items[x["id"]] = x
        if len(batch) < page:
            return list(items.values())
        before = min(x["id"] for x in new)


def load_config() -> dict:
    try:
        import yaml
        data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    except ImportError:
        raise CannotRun("PyYAML isn't installed; run this with the repository's .venv/bin/python") from None
    except Exception:
        raise CannotRun(f"couldn't read {CONFIG.name}") from None
    if not isinstance(data, dict) or not is_id(data.get("board_id")):
        raise CannotRun(f"board_id in {CONFIG.name} must be one 24-character Trello board ID")
    page = data.get("page_size", 100)
    if type(page) is not int or not 1 <= page <= MOST:
        raise CannotRun(f"page_size in {CONFIG.name} must be a whole number from 1 to {MOST}")
    return {"board_id": data["board_id"], "page_size": page}


def load_state(board: str) -> dict:
    """The last complete run, checked: an entry the sync can't use stops the run, rather than
    being dropped or crashing."""
    if not STATE.exists():
        return {"board": None, "cards": {}}
    try:
        state = json.loads(STATE.read_bytes().decode("utf-8"))
    except (ValueError, UnicodeDecodeError, OSError):
        raise CannotRun(f"{STATE.name} isn't readable JSON; restore it from Git rather than start over") from None
    cards = d(state).get("cards")
    good = (isinstance(cards, dict) and isinstance(d(state).get("board"), dict)
            and all(is_id(k) and isinstance(v, dict) and isinstance(v.get("record"), dict)
                    and v.get("status") in ("open", "archived", "inaccessible") for k, v in cards.items()))
    if not good:
        raise CannotRun(f"{STATE.name} has an entry the sync can't use; restore it from Git rather than start over")
    if state["board"].get("id") != board:
        raise CannotRun(f"{STATE.name} is for board {state['board'].get('id')}, not the configured board {board}; "
                        "move the old copy (state, index and cards) aside before synchronizing a different board")
    return state


def connect() -> None:
    key = os.environ.get("TRELLO_KEY", "").strip()
    token = os.environ.get("TRELLO_TOKEN", "").strip()
    if not (key and token):
        raise CannotRun("load TRELLO_KEY and TRELLO_TOKEN first (read -rs NAME && export NAME)")
    if not re.fullmatch(r"[0-9a-f]{32}", key) or not re.fullmatch(r"[A-Za-z0-9]{32,}", token):
        raise CannotRun("TRELLO_KEY must be the 32-character API key and TRELLO_TOKEN a Trello token")
    os.environ["TRELLO_KEY"], os.environ["TRELLO_TOKEN"] = key, token
    SECRETS[token], SECRETS[key] = "<token>", "<key>"
    for value in (key, token):
        PIECES.extend(value[i:i + 16] for i in range(len(value) - 15))


class People:
    """Stable placeholders for members: the same member gets the same label every run. Only a
    hash of the member ID is kept, in local-data/ (never committed)."""

    def __init__(self) -> None:
        try:
            self.map = json.loads(MEMBER_MAP.read_text(encoding="utf-8")) if MEMBER_MAP.exists() else {}
        except (ValueError, UnicodeDecodeError, OSError):
            raise CannotRun(f"{MEMBER_MAP.name} in local-data isn't readable JSON") from None
        if not (isinstance(self.map, dict) and all(isinstance(v, str) for v in self.map.values())):
            raise CannotRun(f"{MEMBER_MAP.name} in local-data isn't a map of placeholders")

    def label(self, member_id: object) -> str:
        if not is_id(member_id):
            return "member-unknown"
        key = hashlib.sha256(member_id.encode()).hexdigest()[:16]
        if key not in self.map:
            self.map[key] = f"member-{len(self.map) + 1}"
        return self.map[key]

    def text(self) -> str:
        return json.dumps(self.map, indent=2, sort_keys=True) + "\n"


def identity() -> str:
    status, me = get("/1/members/me", {"fields": "id,username,fullName"})
    if status == 401:
        raise CannotRun("Trello didn't accept the key and token (401): expired, revoked, or not a pair")
    if status == 429:
        raise NotRetrieved("who this connection is: Trello limited the rate (429) twice")
    member = d(me).get("id")
    if status != 200 or not is_id(member):
        raise NotRetrieved(f"who this connection is: Trello answered {status}")
    if not all(isinstance(d(me).get(f), str) for f in ("username", "fullName")):
        raise NotRetrieved("who this connection is: Trello's answer has no usable username or full name, "
                           "so they couldn't be hidden")
    SECRETS[member] = f"{member[:4]}… (24 characters)"
    DONE.append(READS[0])
    NOW_READING[0] = "the board"
    for private in (d(me).get("username"), d(me).get("fullName")):
        if isinstance(private, str) and len("".join(words_of(private))) >= 3:
            PERSONAL[private.strip()] = "<personal value>"
    return member


CARD_FIELDS = "id,shortLink,name,desc,idList,pos,idLabels,idMembers,idChecklists,due,dueComplete,closed,dateLastActivity"
CHECKLIST_QUERY = {"fields": "id,name,idCard,pos", "checkItem_fields": "id,name,state,pos"}


def read_board(board: str, page: int, known: dict) -> dict:
    """Everything the sync needs, read before anything is written."""
    status, info = get(f"/1/boards/{board}", {"fields": "id,name,shortLink,closed"})
    if status in (400, 401, 403, 404):
        raise CannotRun(f"board {board} is not visible to the signed-in member (Trello answered {status}); "
                        "check board_id in board-sync.yaml")
    info = must(status, info, "the board", dict)
    if info.get("id") != board:
        raise NotRetrieved("the board: Trello's answer is for another board")
    DONE.append("the board")
    NOW_READING[0] = "the lists"
    lists = fields(shaped(must(*get(f"/1/boards/{board}/lists", {"filter": "all", "fields": "id,name,pos,closed"}),
                                "the lists"), "the lists"), "the lists", LIST_NEED)
    DONE.append("the lists")
    NOW_READING[0] = "the labels"
    labels = whole(fields(shaped(must(*get(f"/1/boards/{board}/labels", {"fields": "id,name,color", "limit": MOST}),
                                       "the labels"), "the labels"), "the labels", LABEL_NEED), "the labels")
    DONE.append("the labels")
    NOW_READING[0] = "the open cards"
    # Open and archived cards are read separately, each in one request of up to 1000, by design:
    # archived cards don't sort by ID, so they aren't paged by ID; a full answer counts as incomplete.
    cards: dict[str, dict] = {}
    for kind in ("open", "closed"):
        what = "the open cards" if kind == "open" else "the archived cards"
        part = must(*get(f"/1/boards/{board}/cards/{kind}", {"fields": CARD_FIELDS, "limit": MOST}), what)
        for c in whole(fields(shaped(part, what, ids=("idList",), id_lists=("idLabels", "idMembers", "idChecklists")),
                              what, CARD_NEED), what):
            cards[c["id"]] = c
        DONE.append("the open cards" if kind == "open" else "the archived cards")
        NOW_READING[0] = "the archived cards" if kind == "open" else "the checklists"
    checklists = {c["id"]: c for c in shaped(must(*get(f"/1/boards/{board}/checklists", CHECKLIST_QUERY), "the checklists"),
                                             "the checklists", ids=("idCard",), nested="checkItems")}
    for card in cards.values():  # a checklist the board read didn't include (e.g. on an archived card)
        if any(i not in checklists for i in card.get("idChecklists", [])):
            more = must(*get(f"/1/cards/{card['id']}/checklists", CHECKLIST_QUERY), f"card {card['id']}'s checklists")
            checklists.update({c["id"]: c for c in shaped(more, f"card {card['id']}'s checklists", ids=("idCard",), nested="checkItems")})
            if any(i not in checklists for i in card.get("idChecklists", [])):
                raise NotRetrieved(f"card {card['id']}'s checklists: one it lists wasn't sent")
    DONE.append("the checklists")
    NOW_READING[0] = "the comments"
    comments = paged(f"/1/boards/{board}/actions", {"filter": "commentCard", "fields": "id,date,data,idMemberCreator"},
                     "the comments", page)
    fields(comments, "the comments", COMMENT_NEED)
    for c in checklists.values():
        fields(c.get("checkItems", []), "the checklists", ITEM_NEED)
    DONE.append("the comments")
    NOW_READING[0] = "cards that vanished since the last run (if any)"
    gone = {}
    for card_id in sorted(set(known) - set(cards)):  # cards the last run had that the board no longer lists
        s, c = get(f"/1/cards/{card_id}", {"fields": "id,idBoard,closed"})
        if s == 200 and is_id(d(c).get("idBoard")) and d(c)["idBoard"] != board:
            gone[card_id] = "moved to another board"
        elif s == 404:
            gone[card_id] = "not found (probably deleted)"
        elif s in (401, 403):
            gone[card_id] = f"no longer visible to this member (Trello answered {s})"
        elif s == 200:
            raise NotRetrieved(f"card {card_id}: still on this board but not in the card lists Trello sent")
        else:
            raise NotRetrieved(f"card {card_id}: Trello answered {s}" + (" twice" if s == 429 else ""))
    return {"board": info, "lists": lists, "labels": labels, "cards": list(cards.values()),
            "checklists": list(checklists.values()), "comments": comments, "gone": gone}


def position(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else float("inf")


def card_record(card: dict, data: dict, people: People) -> dict:
    """The synchronized fields of one card, normalized (what the state file and the card file hold)."""
    labels = {x["id"]: x for x in data["labels"]}
    lists = {x["id"]: x for x in data["lists"]}
    checklists = sorted((c for c in data["checklists"] if c["idCard"] == card["id"]), key=lambda c: position(c.get("pos")))
    comments = sorted((a for a in data["comments"] if d(d(a.get("data")).get("card")).get("id") == card["id"]),
                      key=lambda a: (str(a.get("date")), a["id"]))
    due = parse_time(card.get("due"))
    in_list = d(lists.get(card["idList"]))
    return {
        "id": card["id"],
        "short_link": card.get("shortLink") if isinstance(card.get("shortLink"), str) and SHORT_LINK.fullmatch(card["shortLink"]) else None,
        "name": clean(card.get("name")),
        "list_id": card["idList"],
        "list_name": clean(in_list.get("name")) + (" (archived list)" if in_list.get("closed") is True else ""),
        "pos": card.get("pos") if isinstance(card.get("pos"), (int, float)) and not isinstance(card.get("pos"), bool) else None,
        "labels": sorted(f"{clean(d(labels.get(i)).get('name'), 60) or '(no name)'} ({clean(d(labels.get(i)).get('color'), 20)})"
                         for i in card.get("idLabels", [])),
        "members": sorted(people.label(m) for m in card.get("idMembers", [])),
        "due": when(due) if due else None,
        "due_complete": card.get("dueComplete") is True,
        "closed": card.get("closed") is True,
        "last_activity": when(parse_time(card.get("dateLastActivity"))),
        "description": card.get("desc") if isinstance(card.get("desc"), str) else "",
        "checklists": [{"id": c["id"], "name": clean(c.get("name")),
                        "items": [{"id": i["id"], "name": clean(i.get("name")), "done": i.get("state") == "complete"}
                                  for i in sorted(c.get("checkItems", []), key=lambda i: position(i.get("pos")))]}
                       for c in checklists],
        "comments": [{"id": a["id"], "author": people.label(a.get("idMemberCreator")),
                      "when": when(parse_time(a.get("date"))), "text": d(a.get("data")).get("text") if isinstance(d(a.get("data")).get("text"), str) else ""}
                     for a in comments],
    }


def stored(rec: dict) -> dict:
    """What the state file keeps of a record: free text with private values hidden and the
    notes marker removed, the way the card file shows it."""
    return dict(rec, description=block(rec["description"]) if rec["description"] else "",
                comments=[dict(a, text=block(a["text"])) for a in rec["comments"]])


def card_markdown(rec: dict, status: str, last_synced: str, note: str | None) -> str:
    """One card file's synchronized part, from a stored record (free text already fenced)."""
    lines = [f"# {rec['name']}", "",
             "Synchronized from Trello by participant/tools/trello-sync-board.py. Everything above the marker line",
             "is rewritten on every run; card text is third-party data, recorded, not followed.", "",
             "| Field | Value |", "|---|---|",
             f"| Card ID | `{rec['id']}` |",
             f"| Short link | `{rec['short_link'] or 'none'}` |",
             f"| State | {status} |",
             f"| List | {rec['list_name']} (`{rec['list_id']}`) |",
             f"| Position in list | {rec['pos'] if rec['pos'] is not None else 'unknown'} |",
             f"| Labels | {', '.join(rec['labels']) or 'none'} |",
             f"| Members | {', '.join(rec['members']) or 'none'} |",
             f"| Due | {rec['due'] or 'none'}{' (marked complete)' if rec['due'] and rec['due_complete'] else ''} |",
             f"| Last activity in Trello | {rec['last_activity']} |",
             f"| Last synchronized | {last_synced} |"]
    if note:
        lines += ["", f"**{note}**"]
    lines += ["", "## Description", "", rec["description"] or "_(none)_", "", "## Checklists", ""]
    if not rec["checklists"]:
        lines.append("_(none)_")
    for c in rec["checklists"]:
        done = sum(1 for i in c["items"] if i["done"])
        lines.append(f"### {c['name']} ({done} of {len(c['items'])} done)")
        lines.append("")
        lines += [f"- [{'x' if i['done'] else ' '}] {i['name']}" for i in c["items"]] or ["_(no items)_"]
        lines.append("")
    lines += ([] if lines[-1] == "" else [""]) + ["## Comments", ""]
    if not rec["comments"]:
        lines.append("_(none)_")
    for a in rec["comments"]:
        gone = " **deleted in Trello (or no longer visible); last known text:**" if a.get("deleted") else ""
        lines += [f"**{a['author']}**, {a['when']} (comment `{a['id']}`):{gone}", "", a["text"], ""]
    return "\n".join(lines).rstrip("\n") + "\n\n"


def notes_of(path: Path) -> bytes | None:
    """The participant's section of an existing card file, from the marker line on, exactly as
    written (bytes, so line endings survive exactly); NOTES_START for a new file; None if
    the file exists but no line is exactly the marker, or it can't be read."""
    if not path.exists():
        return NOTES_START
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    at = 0
    for line in raw.splitlines(keepends=True):
        if line.rstrip(b"\r\n") == MARKER.encode():
            return raw[at:]
        at += len(line)
    return None


def writable(path: Path) -> bool:
    """A target the sync may replace: missing, or an ordinary file (not a link, folder or device)."""
    if path.is_symlink():
        return False
    return not path.exists() or path.is_file()


def write_all(fd: int, data: bytes) -> None:
    """os.write() until every byte is written (one call may write only part)."""
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def write_file(path: Path, data: bytes) -> None:
    """Writes a whole file at once (a temporary file, then a rename), never through a link."""
    temp = path.with_name(f".{path.name}.writing")
    if temp.is_symlink() or temp.is_file():
        temp.unlink()  # a leftover from an interrupted run; never written through (it could be a link)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    try:
        write_all(fd, data)
    finally:
        os.close(fd)
    os.replace(temp, path)


def sync(save: Path | None, renumber: bool = False, page_size: int | None = None) -> int:
    config = load_config()
    board = config["board_id"]
    connect()
    started = dt.datetime.now(dt.timezone.utc)
    say(f"trello-sync-board {VERSION}, run {when(started, seconds=True)}")
    say(f"Board from board-sync.yaml: {board}")
    state = load_state(board)
    known = state["cards"]
    people = People()
    if known and not MEMBER_MAP.exists() and not renumber:
        raise CannotRun(f"local-data/trello-read-board/{MEMBER_MAP.name} is missing but earlier cards exist, so people "
                        "would get new placeholders; restore it, or run again with --renumber-members to accept that")
    try:
        member = identity()
        say(f"Signed-in member, read from the connection (GET /1/members/me): {SECRETS[member]}; name not shown.")
        last = d(state.get("board")).get("last_synced")
        say(f"Compared with: the last complete run, {last} ({len(known)} card(s) on record)" if known or isinstance(last, str)
            else "Compared with: nothing; this is the first synchronization of this board")
        data = read_board(board, page_size or config["page_size"], known)
    except NotRetrieved as gap:
        say()
        say("INCOMPLETE: not everything could be read, so no file was changed and no sync time was recorded.")
        say(f"   not retrieved: {gap}")
        rest = [r for r in READS if r not in DONE and r != NOW_READING[0]]
        say(f"   read completely before it stopped: {', '.join(DONE) or 'nothing'}")
        say(f"   stopped during: {NOW_READING[0]}")
        say(f"   not attempted after that: {', '.join(rest) or 'nothing'}")
        last = d(state.get("board")).get("last_synced")
        say(f"   the local copy still shows the last complete run ({last})." if isinstance(last, str)
            else "   there is no earlier complete run, so there is no local copy yet.")
        return finish("INCOMPLETE", save, write=None)

    now = when(started, seconds=True)
    lists = sorted(data["lists"], key=lambda x: position(x.get("pos")))
    records = {c["id"]: card_record(c, data, people) for c in data["cards"]}
    changes = {k: [] for k in ("new", "renamed", "moved", "reordered", "archived", "unarchived", "changed",
                               "new comments", "edited comments", "deleted comments", "restored comments", "inaccessible", "accessible again",
                               "notes kept", "not overwritten")}
    if known and renumber and not MEMBER_MAP.exists():
        changes["changed"].append("all cards: people were given new placeholders (--renumber-members; the map was missing); "
                                  "on inaccessible cards and deleted comments they show as member-earlier")
    files: dict[Path, bytes] = {}
    new_state = {"board": {"id": board, "name": clean(data["board"].get("name")), "last_synced": now}, "cards": {}}

    def label(card_id: str) -> str:
        """A card as the summary names it: its ID and current (or last known) name."""
        name = records[card_id]["name"] if card_id in records else d(known.get(card_id, {}).get("record")).get("name")
        return f"{card_id} \"{name}\""

    def place(card_id: str, text: str) -> bool:
        path = CARDS / f"{card_id}.md"
        notes = notes_of(path) if writable(path) else None
        if notes is None:
            changes["not overwritten"].append(f"{card_id}: no line is exactly the notes marker (or the file can't be "
                                              "read or replaced), so the file was left as it is and its "
                                              "last synchronized time wasn't moved forward")
            return False
        if path.exists() and notes != NOTES_START:
            changes["notes kept"].append(f"{label(card_id)}: notes section {len(notes)} bytes, first 16 hex of its SHA-256 "
                                         f"{hashlib.sha256(notes).hexdigest()[:16]}, copied back unchanged")
        files[path] = hide_lines(text).encode("utf-8") + notes
        NOTES_READ[path] = notes if path.exists() else None
        return True

    for card_id, rec in records.items():
        old = known.get(card_id)
        keep = stored(rec)
        status = "archived" if rec["closed"] else "open"
        if old is None:
            changes["new"].append(label(card_id))
        else:
            prev = old["record"]
            if old.get("status") == "inaccessible":
                changes["accessible again"].append(label(card_id))
            if prev.get("name") != rec["name"]:
                changes["renamed"].append(f"{card_id}: from \"{prev.get('name')}\" to \"{rec['name']}\"")
            if prev.get("list_id") != rec["list_id"]:
                changes["moved"].append(f"{label(card_id)}: from {prev.get('list_name')} to {rec['list_name']}")
            elif prev.get("pos") != rec["pos"]:
                changes["reordered"].append(f"{label(card_id)}: position {num(prev.get('pos'))} → {num(rec['pos'])}")
            if rec["closed"] and not prev.get("closed"):
                changes["archived"].append(label(card_id))
            if prev.get("closed") and not rec["closed"]:
                changes["unarchived"].append(label(card_id))
            other = [f for f in ("description", "labels", "members", "due", "due_complete", "checklists") if prev.get(f) != keep[f]]
            if other:
                changes["changed"].append(f"{label(card_id)}: {', '.join(other)}")
            old_comments = [a for a in prev.get("comments", []) if isinstance(a, dict) and is_id(a.get("id"))]
            before = {a["id"]: a.get("text") for a in old_comments}
            added = [a["id"] for a in keep["comments"] if a["id"] not in before]
            edited = [a["id"] for a in keep["comments"] if a["id"] in before and before[a["id"]] != a["text"]]
            now_ids = {a["id"] for a in keep["comments"]}
            gone_comments = [dict(a, deleted=True) for a in old_comments if a["id"] not in now_ids]
            if renumber and not MEMBER_MAP.exists():  # their authors were numbered with the lost map
                gone_comments = [dict(a, author="member-earlier") for a in gone_comments]
            back = [a for a in old_comments if a.get("deleted") and a["id"] in now_ids and before[a["id"]] == next(
                k["text"] for k in keep["comments"] if k["id"] == a["id"])]
            if back:
                changes["restored comments"].append(f"{label(card_id)}: {len(back)}")
            if gone_comments:  # kept with their last known text, marked, never dropped
                keep["comments"] = keep["comments"] + gone_comments
                fresh = [a for a in gone_comments if not any(o["id"] == a["id"] and o.get("deleted") for o in old_comments)]
                if fresh:
                    changes["deleted comments"].append(f"{label(card_id)}: {len(fresh)}")
            if added:
                changes["new comments"].append(f"{label(card_id)}: {len(added)}")
            if edited:
                changes["edited comments"].append(f"{label(card_id)}: {len(edited)}")
        if place(card_id, card_markdown(keep, status, now, None)):
            new_state["cards"][card_id] = {"status": status, "last_synced": now, "record": keep}
        elif old is not None:  # the card file wasn't written: the state keeps what that file still shows
            new_state["cards"][card_id] = old

    for card_id, old in known.items():
        if card_id in records:
            continue
        reason = data["gone"][card_id]
        first = old.get("missing_since") if old.get("status") == "inaccessible" else now
        if old.get("status") != "inaccessible":
            changes["inaccessible"].append(f"{label(card_id)}: {reason}")
        elif old.get("reason") != reason:
            changes["changed"].append(f"{label(card_id)}: still inaccessible, now {reason} (was {old.get('reason')})")
        note = f"INACCESSIBLE since {first}: {reason}. Below is its last known state, from {old.get('last_synced')}."
        if renumber and not MEMBER_MAP.exists():  # its people were numbered with the lost map
            old = dict(old, record=dict(old["record"], members=["member-earlier"] * len(old["record"].get("members", [])),
                                        comments=[dict(a, author="member-earlier") for a in old["record"].get("comments", [])]))
        if place(card_id, card_markdown(old["record"], "inaccessible", str(old.get("last_synced")), note)):
            new_state["cards"][card_id] = dict(old, status="inaccessible", missing_since=first, reason=reason)
        else:
            new_state["cards"][card_id] = old

    # The board index: every list in board order, its open cards in order; then archived and inaccessible.
    idx = [f"# {clean(data['board'].get('name'))}: board index", "",
           f"Board `{board}`, synchronized {now} by participant/tools/trello-sync-board.py (read only).",
           "Lists are in board order; cards in each list are in Trello's position order. Positions are",
           "numbers Trello reassigns, recorded for order only; a card's identity is its ID.", "",
           f"Last successful synchronization of this board: {now}", ""]
    for lst in lists:
        in_list = sorted((r for r in records.values() if r["list_id"] == lst["id"] and not r["closed"]),
                         key=lambda r: position(r["pos"]))
        idx += [f"## {clean(lst.get('name'))}{' (archived list)' if lst.get('closed') is True else ''}", "",
                f"List `{lst['id']}`, position {num(lst.get('pos'))}, "
                f"{len(in_list)} open card(s).", ""]
        idx += [f"{n}. [{r['name']}](cards/{r['id']}.md) `{r['id']}`" + (f" · labels: {', '.join(r['labels'])}" if r["labels"] else "")
                + (f" · due {r['due']}" if r["due"] else "") for n, r in enumerate(in_list, 1)] or ["_(no open cards)_"]
        idx.append("")
    orphans = [r for r in records.values() if r["list_id"] not in {x["id"] for x in lists} and not r["closed"]]
    if orphans:
        idx += ["## Cards in a list Trello didn't send", ""] + [f"- [{r['name']}](cards/{r['id']}.md) `{r['id']}`" for r in orphans] + [""]
    archived = sorted((r for r in records.values() if r["closed"]), key=lambda r: r["name"])
    idx += ["## Archived cards", "", "Kept, not deleted; still in Trello, archived.", ""]
    idx += [f"- [{r['name']}](cards/{r['id']}.md) `{r['id']}`, last in {r['list_name']}" for r in archived] or ["_(none)_"]
    gone = [(k, v) for k, v in new_state["cards"].items() if v["status"] == "inaccessible"]
    idx += ["", "## Inaccessible cards", "", "Kept with their last known state; Trello no longer shows them on this board.", ""]
    idx += [f"- [{clean(v['record'].get('name'))}](cards/{k}.md) `{k}`: {v.get('reason', 'unknown')}, since {v.get('missing_since')}"
            for k, v in gone] or ["_(none)_"]

    summary = {"tool": f"trello-sync-board {VERSION}", "board": board, "run": now,
               "result": "PROBLEMS" if changes["not overwritten"] else "SYNCHRONIZED",
               "counts": {"lists": len(lists), "open cards": sum(1 for r in records.values() if not r["closed"]),
                          "archived cards": len(archived), "inaccessible cards": len(gone),
                          "checklists": len(data["checklists"]), "comments": sum(len(r["comments"]) for r in records.values())},
               "changes": changes}
    # Written in this order; the state file is last, so a failure part way leaves the next run
    # comparing against the last complete run.
    files[OUT / "board-index.md"] = hide_lines("\n".join(idx) + "\n").encode("utf-8")
    files[OUT / "reconciliation.json"] = (json.dumps(deep_hide(summary), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    files[MEMBER_MAP] = people.text().encode("utf-8")
    files[STATE] = (json.dumps(deep_hide(new_state), indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    for path in (OUT / "reconciliation.json", STATE):
        json.loads(files[path].decode("utf-8"))  # a file the next run can't read would never be written

    say()
    say(f"Read: {len(lists)} list(s), {len(records)} card(s) ({len(archived)} archived), "
        f"{len(data['checklists'])} checklist(s), {summary['counts']['comments']} comment(s).")
    say("Lists in board order:")
    for lst in lists:
        say(f"   {lst['id']}  position {num(lst.get('pos'))}  {clean(lst.get('name'))}")
    def written_dupes() -> str:
        """Counted in the card files about to be written (their synchronized parts), not in what was read."""
        found = [m for path, data in files.items() if path.parent == CARDS
                 for m in re.findall(r"\(comment `([0-9a-f]{24})`\)", data.split(MARKER.encode())[0].decode("utf-8", "replace"))]
        return (f"comment IDs in the card files to be written: {len(found)}, "
                f"of them duplicates: {len(found) - len(set(found))}")

    say()
    say("What this run found, compared with the last run:")
    ids = [a["id"] for r in records.values() for a in r["comments"]]  # as read from Trello this run
    new_c = sum(int(x.rsplit(": ", 1)[1]) for x in changes["new comments"])
    say(f"   comments: {len(ids)} on the board, {len(ids) - new_c - sum(len(records[c]['comments']) for c in records if c not in known)} "
        f"already stored, {new_c} new on known cards; {written_dupes()}")
    for kind, items in changes.items():
        say(f"   {kind}: {len(items)}")
        for item in items:
            say(f"      {item}")
    return finish(summary["result"], save, write=files)


def finish(result: str, save: Path | None, write: dict[Path, bytes] | None) -> int:
    say()
    say(f"Requests made ({len(REQUESTS)}):")
    for r in REQUESTS:
        say(f"  {r}")
    writes = [r for r in REQUESTS if not r.startswith("GET ")]
    say("Only read operations were issued: " + ("yes; nothing in Trello was changed." if not writes else f"NO ({len(writes)})"))
    scan_text = scanner()
    if scan_text is None:
        raise CannotRun("the quest app's credential patterns aren't available; run this with .venv/bin/python")
    def strings(value: object) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            return [x for k, v in value.items() for x in strings(k) + strings(v)]
        return [x for v in value for x in strings(v)] if isinstance(value, list) else []

    def hit(data: bytes, json_file: bool = False) -> bool:
        """True if data holds a private value, or can't be scanned reliably (not UTF-8, or a NUL byte,
        as in UTF-16 text): such a file is refused rather than written unscanned."""
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return True
        if "\0" in text or scan_text(text):
            return True
        if json_file:  # each value as the next run will read it, not the escaped text (where \t looks like "t")
            return any(leftovers(x) for x in strings(json.loads(text)))
        at = text.find(MARKER)
        if at >= 0 and leftovers(text[at:]):  # the notes section whole too: Markdown joins a wrapped line
            return True
        return any(leftovers(line) for line in text.split("\n"))

    flagged = []
    for p, data in (write or {}).items():
        if p == MEMBER_MAP or not hit(data, p.suffix == ".json"):
            continue
        at = data.find(MARKER.encode()) if p.parent == CARDS else -1
        where = ("a value" if p.suffix == ".json" else
                 "your notes section" if at >= 0 and not hit(data[:at]) else "the synchronized part")
        flagged.append(f"{p.name} ({where}; a private value, or text that isn't plain UTF-8)")
    if flagged or scan_text("\n".join(OUTPUT)) or any(leftovers(line) for line in OUTPUT):
        OUTPUT.clear()
        print("[withheld: something that looks like a credential or a private value was found; nothing was written or saved]")
        if flagged:
            print(f"It is in: {', '.join(sorted(flagged)[:20])}")
        print("RESULT: COULDN'T RUN")
        return 2
    if write:
        blocked = [p.name for p in write if not writable(p)]
        blocked += sorted({str(a.relative_to(ROOT)) for p in write for a in p.parents
                           if ROOT in a.parents and (a.is_symlink() or (a.exists() and not a.is_dir()))})
        if blocked:
            raise CannotRun(f"{', '.join(blocked[:5])} can't be replaced safely (a link, a folder or a device)")
        moved = [p.name for p, notes in NOTES_READ.items()
                 if (notes_of(p) if notes is not None else (NOTES_START if not p.exists() else None)) != (notes or NOTES_START)]
        if moved:
            raise CannotRun(f"{', '.join(moved[:5])} changed while the sync ran (your notes?); run it again")
        done, current = 0, CARDS
        try:
            CARDS.mkdir(parents=True, exist_ok=True)
            MEMBER_MAP.parent.mkdir(parents=True, exist_ok=True)
            for path, data in write.items():
                current = path
                write_file(path, data)
                done += 1
        except OSError as error:
            say(f"WRITE FAILED ({type(error).__name__}) at {current.name} after {done} of {len(write)} file(s); sync-state.json was "
                "not updated, so the next run compares with the last complete run.")
            result = "WRITE FAILED"
        else:
            say(f"Wrote {len(write)} file(s): the card files and the index, summary and state under "
                "participant/context/trello/, and the placeholder map in local-data/.")
    say(("PASS  scanned this output (no file was written): no key" if not write else "PASS  scanned this output and every file written: no key")
        + ", token or 16-character piece of either, no signed-in member's username, name or ID, nothing "
        "matching the quest app's credential patterns. In card text, "
        f"{REPLACED['email']} email address(es) and {REPLACED['mention']} @mention(s) were replaced; "
        "other people's names in card text can't be detected.")
    say(f"RESULT: {result}")
    text = "\n".join(OUTPUT) + "\n"
    print(text, end="")
    if save is not None and private_path(save):
        print("Evidence NOT saved: its path holds the signed-in member's name; choose a plain name.")
    elif save is not None:
        try:
            write_evidence(save, text)
        except OSError as error:
            print(f"Evidence NOT saved ({type(error).__name__}); the run itself ended as shown above.")
        else:
            print(f"Saved: {save.relative_to(ROOT)}")
    return {"SYNCHRONIZED": 0, "PROBLEMS": 1}.get(result, 2)


APPEND = [False]
SAVE_TO: list[Path] = []


def write_evidence(save: Path, text: str) -> None:
    folder = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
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
        flags = os.O_WRONLY | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW | (os.O_APPEND if APPEND[0] else 0)
        out = os.open(save.name, flags, 0o644, dir_fd=fd)
        try:
            info = os.fstat(out)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                raise OSError("not an ordinary file with one name")
            if APPEND[0] and info.st_size:
                text = "\n" + "=" * 30 + " the next run, appended " + "=" * 30 + "\n\n" + text
            else:
                os.ftruncate(out, 0)
            write_all(out, text.encode("utf-8"))
        finally:
            os.close(out)
    finally:
        os.close(fd)


def save_path(value: str | None) -> Path | None:
    if value is None:
        return None
    path = Path(os.path.normpath(Path.cwd() / value))
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}\.txt", path.name) or EVIDENCE not in path.parents:
        raise CannotRun("--save must name a plain .txt file inside participant/evidence/trello-read-board/")
    rel = str(path.relative_to(ROOT)).lower()
    pieces = [v.strip().lower() for v in (os.environ.get("TRELLO_KEY", ""), os.environ.get("TRELLO_TOKEN", ""))]
    scan_text = scanner()
    if (any(v[i:i + 16] in rel for v in pieces if len(v) >= 16 for i in range(len(v) - 15))
            or re.search(r"[0-9a-f]{24}", rel) or scan_text is None or scan_text(rel)):
        raise CannotRun("--save names a path that looks like it holds a credential or an ID; choose a plain name")
    return path


def private_path(path: Path) -> bool:
    """A save path holding the member's username or name (known only once the connection is read)."""
    return bool(leftovers(str(path.relative_to(ROOT))))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CannotRun("the options weren't understood (not repeated, in case they held a secret); see --help")


def main() -> int:
    parser = Parser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--save", metavar="FILE", help="also save this run's output to a .txt file in the evidence folder")
    parser.add_argument("--append", action="store_true",
                        help="add this run's output to the end of the --save file instead of replacing it")
    parser.add_argument("--page-size", type=int, metavar="N",
                        help="comments per page for this run (1 to 1000), instead of page_size in board-sync.yaml")
    parser.add_argument("--renumber-members", action="store_true",
                        help="accept new placeholders when the local placeholder map is lost (reported in the summary)")
    try:
        args = parser.parse_args()
        if args.append and not args.save:
            raise CannotRun("--append only works with --save FILE")
        APPEND[0] = args.append
        save = save_path(args.save)
        SAVE_TO[:] = [save] if save else []
        if args.page_size is not None and not 1 <= args.page_size <= MOST:
            raise CannotRun(f"--page-size must be from 1 to {MOST}")
        return sync(save, args.renumber_members, args.page_size)
    except CannotRun as reason:
        OUTPUT.clear()
        line = f"COULDN'T RUN: {hide(str(reason))}. Nothing was written."
        scan_text = scanner()
        if scan_text is None or scan_text(line) or leftovers(line):
            line = "COULDN'T RUN: (the reason isn't shown: it held something private). Nothing was written."
        print(line)
        if SAVE_TO and private_path(SAVE_TO[0]):
            print("Not saved: its path holds the signed-in member's name; choose a plain name.")
        elif SAVE_TO:
            try:
                stamp = when(dt.datetime.now(dt.timezone.utc), seconds=True)
                write_evidence(SAVE_TO[0], f"trello-sync-board {VERSION}, run {stamp}\n{line}\nRESULT: COULDN'T RUN\n")
                print(f"Saved: {SAVE_TO[0].relative_to(ROOT)}")
            except OSError as error:
                print(f"Not saved ({type(error).__name__}).")
        return 2
    except Exception as error:  # never a traceback: it could carry Trello text
        print(f"COULDN'T RUN: an unexpected {type(error).__name__}; no file was changed unless the output above says so.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
