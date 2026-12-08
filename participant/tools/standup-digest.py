#!/usr/bin/env python3
"""standup-digest: a stand-up digest built only from the local canonical work-item model.

    .venv/bin/python participant/tools/standup-digest.py --as-of 2026-12-08T09:00:00-05:00
        [--model participant/context/scrum/model] [--out participant/context/scrum] [--sync <out>/sync]

Reads only local files: <model>/identity.json, <model>/items/index.md and the item files it lists
(written by participant/tools/normalize-work-items.mjs), the synchronization records in --sync
(github/sync-state.json and jira/sync-summary.json: only what each run says it missed), and the
earlier digests' item lists in <out>/history/. It makes no network request of any kind.

--as-of is the digest time. It is an input, never the clock, so the same model and the same --as-of
always give byte-identical files. Writes (each file whole):
  <out>/standup-gaps.md         what the digest refused to assert, and why   (written first)
  <out>/standup-digest.md       the digest
  <out>/standup-digest.html     the same digest as a page
  <out>/history/digest-<time>.json   this digest's items (id, status, cleaned title, not-refreshed
                                     flag), for the next digest's changes; the previous digest is the
                                     latest one before --as-of

Rules (also in participant/skills/scrum-standup-digest/SKILL.md):
  Current      only items whose record is from the runs the model was last built from, retrieved no
               more than 24 hours before the digest time (and not after it), are asserted; every
               other item goes to the gap report with the reason.
  Aging        an open item whose own last update is 3 or more calendar days (America/New_York)
               before the digest date, with the day count shown.
  Blocked      only from a recorded field: the Jira "Blocks" link (jira_fields.is_blocked_by /
               blocks). Never from a title. A source that doesn't record blocking is a gap.
  Changes      matched by canonical id (and its recorded aliases), never by title.
  People       no assignee, name or e-mail is shown, and nothing is said about anyone's effort,
               availability or performance.
Exit 0: written. Exit 1: stopped: bad input (nothing written) or a write error (the message says which
files were written; each written file is whole).
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import unicodedata
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[2]
ZONE = ZoneInfo("America/New_York")
STALE_HOURS = 24
AGING_DAYS = 3
ID_RE = re.compile(r"^(jira|github):[A-Za-z0-9_=-]{1,100}$")
ISO_IN = re.compile(r"\((\d{4}-\d{2}-\d{2}T[0-9:.]+(?:Z|[+-]\d{2}:?\d{2}))\)\s*$")
# An e-mail address, generously: any run of characters that can't end an address on the left (letters in
# any script, with combining marks, apostrophes, plus signs), then @, then a dotted domain in any script
# (combining vowel signs included) whose last part has no digit.
_NOT_IN_ADDRESS = r"\s@<>()\[\]{},;:\"'`|\\/!?"
EMAIL = re.compile(rf"[^{_NOT_IN_ADDRESS}]+(?:'[^{_NOT_IN_ADDRESS}]+)*@(?:[^{_NOT_IN_ADDRESS}.]+\.)+[^{_NOT_IN_ADDRESS}.\d]{{2,}}")
# Words in a title that sound like a state. They are never used to assert anything; an item whose
# title uses one without a matching recorded field is listed in the gap report as unsupported.
STATE_WORDS = re.compile(r"\b(block(ed|er|ing)?|urgent|stuck|waiting|on hold|done|finished|complete[d]?)\b", re.I)
STATES = [("in_progress", "In progress"), ("todo", "To do"), ("done", "Done"), ("cancelled", "Cancelled")]
OPEN_STATES = {"in_progress", "todo"}
REVERSE = {"is_blocked_by": "blocks", "blocks": "is_blocked_by"}


class Stop(Exception):
    pass


# ---- reading the model ------------------------------------------------------------------------

def unescape(cell: str) -> str:
    """The normalizer escapes Markdown characters with a backslash; undo that to get the text back."""
    return re.sub(r"\\(.)", r"\1", cell.strip())


def split_row(line: str) -> list[str]:
    cells, cur, i = [], "", 1
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur += line[i:i + 2]; i += 2; continue
        if c == "|":
            cells.append(cur.strip()); cur = ""
        else:
            cur += c
        i += 1
    return cells


def tables(lines: list[str]) -> dict[str, dict[str, str]]:
    """Each '## Heading' section's two-column table, as {field: raw cell}."""
    out, section = {}, None
    for line in lines:
        if line.startswith("## "):
            section = line[3:].strip()
            if section == "My analysis":
                break
            out.setdefault(section, {})
        elif section and line.startswith("| ") and not line.startswith("|---"):
            cells = split_row(line)
            if len(cells) >= 2 and cells[0] not in ("Field",):
                out[section][unescape(cells[0])] = cells[1]
    return out


def head_lines(lines: list[str]) -> list[str]:
    """The lines before the first "## " heading."""
    out = []
    for line in lines:
        if line.startswith("## "):
            break
        out.append(line)
    return out


def iso_of(cell: str | None) -> datetime | None:
    m = ISO_IN.search(cell or "")
    if not m:
        return None
    try:
        t = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def load_model(model: Path) -> tuple[list[dict], list[dict], list[str]]:
    """(items, refused, runs): every item file the identity file lists, the index's 'Not represented'
    rows, and the synchronization runs the model was last built from (the index's 'Sources:')."""
    try:
        identity = json.loads((model / "identity.json").read_text(encoding="utf-8"))
        index = (model / "items" / "index.md").read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError) as e:
        raise Stop(f"the model at {rel(model)} can't be read ({type(e).__name__})")
    if identity.get("model_version") != 1 or not isinstance(identity.get("items"), dict):
        raise Stop("the model's identity.json isn't model version 1")
    items = []
    for cid, entry in identity["items"].items():
        if not ID_RE.match(cid) or not isinstance(entry, dict) or entry.get("file") != f"items/{cid.replace(':', '__')}.md":
            raise Stop(f"identity.json lists an item it shouldn't ({cid[:40]!r})")
        aliases = entry.get("aliases") or []
        if not all(isinstance(a, str) and ID_RE.match(a) for a in aliases):
            raise Stop(f"{cid} has an alias that isn't an id")
        try:
            lines = (model / entry["file"]).read_text(encoding="utf-8").split("\n")
        except OSError:
            raise Stop(f"{cid}'s file is listed but can't be read")
        t = tables(lines)
        canon, prov = t.get("Canonical", {}), t.get("Provenance", {})
        source = next((v for k, v in t.items() if k.startswith("Source: ")), {})
        if unescape(canon.get("id", "")).strip("`") != cid:
            raise Stop(f"{cid}'s file doesn't describe {cid}")
        items.append({
            "id": cid, "aliases": aliases, "system": cid.split(":")[0],
            "title": unescape(canon.get("title", "")),
            "status": unescape(canon.get("status", "")),
            "open": unescape(canon.get("open", "")),
            "updated": iso_of(canon.get("updated")),
            # When the synchronization last read this item's status (the model's status_as_of). For a
            # GitHub issue that left the assigned list, that is when its closed state was read, which can
            # be later than the record's own retrieved_at.
            "retrieved": iso_of(canon.get("status_as_of")) or iso_of(prov.get("retrieved_at")),
            "sync_run": unescape(prov.get("sync_run", "")),
            "source_id": unescape(prov.get("source_id", "")),
            "source_status": unescape(source.get("status") or source.get("state") or ""),
            "repository": unescape(source.get("repository", "")),
            "number": unescape(source.get("number", "")),
            "is_blocked_by": ids_in(unescape(source.get("jira_fields.is_blocked_by", "")), cid) if "jira_fields.is_blocked_by" in source else None,
            "blocks": ids_in(unescape(source.get("jira_fields.blocks", "")), cid) if "jira_fields.blocks" in source else None,
            # The normalizer's banner sits between the title and the first "## " heading; a person's own
            # notes (under "## My analysis") are never read.
            "not_refreshed": next((unescape(l[len("> **Not refreshed:**"):]).split(". This record is from an earlier run")[0]
                                   for l in head_lines(lines) if l.startswith("> **Not refreshed:**")), None),
        })
    runs = []
    for line in index:
        m = re.search(r"Sources: (.*)\.$", line)
        if m:
            runs = [unescape(x) for x in m.group(1).split("; ")]
            break
    if not runs:
        raise Stop("the model's index doesn't say which synchronization runs it was built from")
    refused, in_section = [], False
    for line in index:
        if line.startswith("## "):
            in_section = line.strip() == "## Not represented"
        elif in_section and line.startswith("| ") and not line.startswith("| Item |"):
            cells = split_row(line)
            if len(cells) >= 2:
                refused.append({"label": unescape(cells[0]), "reason": unescape(cells[1])})
    return sorted(items, key=lambda r: sort_key(r["id"])), refused, runs


def ids_in(value: str, cid: str) -> list[str] | str:
    """Jira keys in a recorded link field, as canonical ids; 'unreadable' if the field isn't keys."""
    if value in ("none", ""):
        return []
    keys = [k.strip() for k in value.split(",")]
    if not all(re.fullmatch(r"[A-Z][A-Z0-9_]*-[1-9]\d*", k) for k in keys):
        return "unreadable"
    return [f"jira:{k}" for k in keys]


def sort_key(cid: str):
    system, rest = cid.split(":", 1)
    m = re.fullmatch(r"([A-Z][A-Z0-9_]*)-(\d+)", rest)
    return (system, m.group(1), int(m.group(2)), "") if m else (system, "", 0, rest)


# ---- formatting -------------------------------------------------------------------------------

def rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return p.name


def when(t: datetime | None, seconds: bool = False) -> str:
    if t is None:
        return "not recorded"
    t = t.astimezone(ZONE)
    return f"{t:%m-%d-%Y} {t.hour % 12 or 12}:{t:%M}{t.strftime(':%S') if seconds else ''} {'AM' if t.hour < 12 else 'PM'} {t.tzname()}"


def day(t: datetime) -> str:
    return f"{t.astimezone(ZONE):%m-%d-%Y}"


def safe(s: str) -> str:
    """Text for a file: one line, invisible characters removed, e-mail addresses removed. Titles are
    also capped (see show_title()). Invisible characters go first, so they can't split an address."""
    s = re.sub("[\u00ad\u034f\u061c\u115f\u1160\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff]+", "", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Cf")   # every other invisible format character
    s = re.sub("[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", s)
    return EMAIL.sub("[e-mail removed]", s)


def show_title(s: str) -> str:
    """An item title: untrusted source text, shown as text and capped at 120 characters."""
    s = safe(s)
    return md(s if len(s) <= 120 else s[:119] + "…")


def md(s: str) -> str:
    s = re.sub(r"([\\`*_\[\]#|<>~&()!=@$])", r"\\\1", safe(s))
    return re.sub(r"(www)\.", r"\1\\.", s.replace("://", ":\\/\\/"), flags=re.I)


def source_of(r: dict) -> str:
    """Where the item lives, without a person's name: a GitHub repository is shown without its owner."""
    if r["system"] == "github" and r["repository"] and r["number"]:
        return f"{r['repository'].split('/')[-1]}#{r['number']}"
    return r["source_id"] or r["id"]


# ---- the rules --------------------------------------------------------------------------------

def assess(items: list[dict], refused: list[dict], runs: list[str], as_of: datetime) -> tuple[list[dict], list[dict]]:
    """(usable items, gaps). An item is usable only if its record comes from the run the model was last
    built from, is fresh, and has the fields a row needs. Every other item is in the gap report."""
    usable, gaps = [], []
    by_id = {r["id"]: r for r in items}
    # A refused item's earlier file can still be on disk, looking current. The normalizer names refused
    # items "Jira <KEY>", "GitHub <owner/repo>#<number>", "GitHub <node ID>" (a record that couldn't be read) or
    # the bare canonical id (an earlier record it couldn't mark);
    # any item a refusal names, by any of these, is not asserted.
    named = set()
    for x in refused:
        gaps.append({"kind": "missing", "id": None, "what": x["label"], "reason": f"not represented in the model: {x['reason']}"})
        if ID_RE.match(x["label"]):   # an earlier record the builder couldn't mark is named by its bare id
            named.update(r["id"] for r in items if x["label"] in [r["id"], *r["aliases"]])
        m = re.fullmatch(r"(Jira|GitHub) (\S+)", x["label"])
        if m:
            for r in items:
                if (m.group(1) == "Jira" and r["id"] == f"jira:{m.group(2)}") or \
                   (m.group(1) == "GitHub" and r["system"] == "github" and (f"{r['repository']}#{r['number']}" == m.group(2)
                                                                            or f"github:{m.group(2)}" in [r["id"], *r["aliases"]])):
                    named.add(r["id"])
    for r in items:
        if r["id"] in named:
            gaps.append({"kind": "stale", "id": r["id"], "reason": "the model couldn't represent it this run (see Missing); the file on disk is an earlier record and isn't asserted"})
            continue
        if r["not_refreshed"]:
            gaps.append({"kind": "stale", "id": r["id"], "reason": f"the model kept an earlier record (not refreshed: {r['not_refreshed']})"})
            continue
        if r["sync_run"] not in runs:
            gaps.append({"kind": "stale", "id": r["id"], "reason": "its record isn't from the synchronization runs the model was last built from (an earlier file, kept); not asserted"})
            continue
        if r["retrieved"] is None:
            gaps.append({"kind": "missing", "id": r["id"], "reason": "no retrieval time recorded, so how current it is can't be said"})
            continue
        age = as_of - r["retrieved"]
        if age < timedelta(0):
            gaps.append({"kind": "unsupported", "id": r["id"], "reason": f"retrieved {when(r['retrieved'])}, after the digest time; not used for a digest of an earlier time"})
            continue
        if age > timedelta(hours=STALE_HOURS):
            hours = int(age.total_seconds() // 3600)
            gaps.append({"kind": "stale", "id": r["id"], "reason": f"retrieved {when(r['retrieved'])}, {hours} hours before the digest time (threshold {STALE_HOURS} hours); its status, blocking and aging are not asserted"})
            continue
        if r["status"] not in dict(STATES):
            gaps.append({"kind": "missing", "id": r["id"], "reason": "no recognized status recorded"})
            continue
        if not r["title"]:
            gaps.append({"kind": "missing", "id": r["id"], "reason": "no title recorded (the item is still listed by its id)"})
        usable.append(r)
    fresh = {r["id"] for r in usable}
    disputed = set()
    for r in usable:
        if r["is_blocked_by"] is None and r["blocks"] is None:
            gaps.append({"kind": "unsupported", "id": r["id"], "reason": "the source doesn't record blocking for this item, so whether it is blocked can't be said"})
            r["links"] = None
            continue
        if not (isinstance(r["is_blocked_by"], list) and isinstance(r["blocks"], list)):
            gaps.append({"kind": "missing", "id": r["id"], "reason": "a recorded link field is missing or couldn't be read as item keys; none of its blocking is asserted"})
            r["links"] = None
            continue
        # The links the digest may state: both ends current, both records agree, not the item itself.
        r["links"] = {"is_blocked_by": [], "blocks": []}
        for field in ("is_blocked_by", "blocks"):
            for other in r[field]:
                if other == r["id"]:
                    gaps.append({"kind": "unsupported", "id": r["id"], "reason": "a recorded Blocks link names the item itself; that link isn't asserted"})
                elif other not in by_id:
                    gaps.append({"kind": "missing", "id": r["id"], "reason": f"its recorded link names {other}, which isn't in the local model; that link isn't asserted"})
                elif other not in fresh:
                    gaps.append({"kind": "stale", "id": r["id"], "reason": f"its recorded link names {other}, which is stale or unusable (above); that link isn't asserted"})
                elif not isinstance(by_id[other][REVERSE[field]], list):
                    gaps.append({"kind": "missing", "id": r["id"], "reason": f"its recorded link names {other}, whose own link fields can't be read; that link isn't asserted"})
                elif r["id"] not in by_id[other][REVERSE[field]]:
                    gaps.append({"kind": "unsupported", "id": r["id"], "reason": f"its recorded link names {other}, but {other}'s record doesn't show the same link; the records disagree, so it isn't asserted"})
                    gaps.append({"kind": "unsupported", "id": other, "reason": f"{r['id']}'s record shows a Blocks link with it that its own record doesn't; the records disagree, so neither side is asserted"})
                    disputed.add(other)
                else:
                    r["links"][field].append(other)
        # Any recorded link not stated: the item's blocking can't be fully asserted (counted in sprint health).
        r["dropped_links"] = sum(map(len, r["links"].values())) < len(r["is_blocked_by"]) + len(r["blocks"])
    for r in usable:
        if r["id"] in disputed and r["links"] is not None:
            r["dropped_links"] = True
    for r in usable:
        if r["status"] in OPEN_STATES and r["updated"] is None:
            gaps.append({"kind": "missing", "id": r["id"], "reason": "no last-update time recorded, so whether it is aging can't be said"})
        word = STATE_WORDS.search(r["title"])
        if word:
            links = r["links"]
            recorded = ("none recorded" if r["is_blocked_by"] is None and r["blocks"] is None else
                        "not readable" if not (isinstance(r["is_blocked_by"], list) and isinstance(r["blocks"], list)) else
                        f"recorded: blocked by {', '.join(r['is_blocked_by']) or 'nothing'}, blocks {', '.join(r['blocks']) or 'nothing'}")
            asserted = ("none asserted" if links is None else
                        f"asserted: blocked by {', '.join(links['is_blocked_by']) or 'nothing'}, blocks {', '.join(links['blocks']) or 'nothing'}")
            gaps.append({"kind": "unsupported", "id": r["id"], "reason": f"its title uses state language (\"{word.group(0)}\"); titles are not evidence, so only the recorded status ({r['status']}) and Blocks links ({recorded}; {asserted}) are used"})
    order = {"stale": 0, "missing": 1, "unsupported": 2}
    gaps.sort(key=lambda g: (order[g["kind"]], sort_key(g["id"]) if g["id"] else ("~",), g["reason"]))
    return usable, gaps


def aging(r: dict, as_of: datetime) -> int | None:
    if r["status"] not in OPEN_STATES or r["updated"] is None:
        return None
    days = (as_of.astimezone(ZONE).date() - r["updated"].astimezone(ZONE).date()).days
    return days if days >= AGING_DAYS else None


def well_formed(entry) -> bool:
    """One item of an earlier digest, as this tool writes it: anything else stops the run."""
    return (isinstance(entry, dict) and isinstance(entry.get("status"), str)
            and isinstance(entry.get("asserted", True), bool) and isinstance(entry.get("not_refreshed", False), bool)
            and isinstance(entry.get("title", ""), str) and isinstance(entry.get("title_sha256", ""), str))


def previous_digest(history: Path, as_of: datetime) -> dict | None:
    best = None
    if not history.is_dir():
        return None
    for f in sorted(history.glob("digest-*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            t = datetime.fromisoformat(d["as_of"])
            ok = isinstance(d["items"], dict) and all(ID_RE.match(k) and well_formed(v) for k, v in d["items"].items())
        except (OSError, ValueError, KeyError, TypeError):
            raise Stop(f"an earlier digest's item list ({f.name}) can't be read")
        if not ok or t.tzinfo is None:
            raise Stop(f"an earlier digest's item list ({f.name}) isn't in the expected form")
        if t < as_of and (best is None or t > best[0]):
            best = (t, d)
    return best[1] if best else None


def title_hash(value) -> str:
    """The cleaned title's SHA-256, so a change anywhere in a long title is noticed."""
    return hashlib.sha256(safe(value).encode() if isinstance(value, str) else b"").hexdigest()


def plain_title(value) -> str:
    """A title for a history file or a change line: untrusted, one line, e-mail removed, capped."""
    t = safe(value) if isinstance(value, str) else "(no title recorded)"
    return t if len(t) <= 120 else t[:119] + "…"


def changes(prev: dict | None, items: list[dict], usable: list[dict]) -> list[tuple[str, str]]:
    """(id, statement): matched by canonical id or a recorded alias, never by title."""
    if prev is None:
        return []
    now = {r["id"]: r for r in items}
    alias_to = {a: r["id"] for r in items for a in r["aliases"]}
    fresh = {r["id"] for r in usable}
    since = when(datetime.fromisoformat(prev["as_of"]))
    status_of = lambda v: v if v in dict(STATES) else "an unrecognized status"
    out, seen = [], set()
    for pid, old in sorted(prev["items"].items(), key=lambda kv: sort_key(kv[0])):
        cid = pid if pid in now else alias_to.get(pid)
        if cid is None and old.get("asserted") is False:
            out.append((pid, f"no longer in the local model (the previous digest didn't assert it, so no earlier state is claimed; "
                             f"it was titled \"{plain_title(old.get('title'))}\")"))
            continue
        if cid is None:
            out.append((pid, f"no longer in the local model (in the digest of {since} it was {status_of(old.get('status'))}, titled \"{plain_title(old.get('title'))}\")"))
            continue
        seen.add(cid)
        r = now[cid]
        if r["not_refreshed"] and not old.get("not_refreshed"):
            out.append((cid, f"no longer refreshed by the synchronization since the previous digest (the model kept its earlier record: "
                             f"{r['not_refreshed']}); its current state isn't asserted"))
            continue
        if cid not in fresh:
            if old.get("asserted") is not False:
                out.append((cid, "asserted in the previous digest, but not now (see the gap report for why)"))
            continue
        if r["retrieved"] is not None and r["retrieved"] <= datetime.fromisoformat(prev["as_of"]):
            # current, but its record was read before the previous digest: nothing read in this window
            out.append((cid, "not read again since the previous digest, so no change (or lack of change) is claimed"))
            continue
        if cid != pid:
            out.append((cid, f"the same item as {pid} in the previous digest (matched by a recorded alias)"))
        if old.get("asserted") is False:
            out.append((cid, f"now current, status {r['status']} (the previous digest didn't assert it, so no change is claimed)"))
            continue
        if old.get("status") != r["status"]:
            out.append((cid, f"status changed from {status_of(old.get('status'))} to {r['status']}"))
        old_hash = old.get("title_sha256") if isinstance(old.get("title_sha256"), str) else title_hash(old.get("title"))
        if old_hash != title_hash(r["title"]):
            out.append((cid, f"retitled from \"{plain_title(old.get('title'))}\" (matched by id, not title)"))
    for r in items:
        if r["id"] not in seen and r["id"] not in prev["items"]:
            out.append((r["id"], "added to the local model since the previous digest" + ("" if r["id"] in fresh else " (nothing more is asserted: see the gap report)")))
    return sorted(out, key=lambda x: sort_key(x[0]))


# ---- building the outputs ---------------------------------------------------------------------

def run_time(runs: list[str], name: str) -> datetime | None:
    """The time of the named run ("jira-sync" or "github-sync") in the model index's Sources line."""
    for run in runs:
        if run.startswith(name + ","):
            return iso_of(run)
    return None


def same_time(a, b: datetime | None) -> bool:
    try:
        return b is not None and isinstance(a, str) and datetime.fromisoformat(a.replace("Z", "+00:00")) == b
    except ValueError:
        return False


def source_gaps(sync: Path, runs: list[str]) -> list[dict]:
    """What the synchronization runs themselves say they missed: an unreadable GitHub repository or
    an incomplete Jira run leaves items out of the model, and that absence must show as a gap. The
    records must be from the same runs the model was built from, or they say nothing about it.
    The GitHub synchronization reads only issues assigned to the signed-in account: also a gap."""
    gaps = [{"kind": "missing", "id": None, "what": "GitHub issues not assigned to the signed-in account",
             "reason": "the GitHub synchronization reads only open issues assigned to the signed-in account (and follows "
                       "the ones that leave that list); other people's GitHub issues aren't in the local context, so "
                       "nothing is said about them"}]
    gh, jira = sync / "github" / "sync-state.json", sync / "jira" / "sync-summary.json"
    for path, label in ((gh, "GitHub"), (jira, "Jira")):
        if not path.exists():
            gaps.append({"kind": "missing", "id": None, "what": f"the {label} synchronization record",
                         "reason": f"no {rel(path)}, so whether that run read everything can't be said"})
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Stop(f"{rel(path)} can't be read")
        when_run = data.get("synchronized_at") if label == "GitHub" else data.get("retrieved_at")
        if not same_time(when_run, run_time(runs, "github-sync" if label == "GitHub" else "jira-sync")):
            raise Stop(f"{rel(path)} isn't from the run the model was last built from; rebuild the model from it first")
        if label == "GitHub":
            repos = data.get("repositories")
            if not isinstance(repos, dict) or not repos:
                raise Stop(f"{rel(path)} lists no repositories")
            for name, info in sorted(repos.items()):
                if not (isinstance(info, dict) and info.get("readable") is True):
                    why = info.get("reason") if isinstance(info, dict) and isinstance(info.get("reason"), str) else "no reason recorded"
                    gaps.append({"kind": "missing", "id": None, "what": f"GitHub repository {str(name).split('/')[-1]}",
                                 "reason": f"the GitHub synchronization couldn't read it ({why}); its issues are absent from the model, and that absence says nothing about the work"})
        elif data.get("complete") is not True:
            gaps.append({"kind": "missing", "id": None, "what": "the Jira snapshot",
                         "reason": "the snapshot isn't marked complete, so stories may be missing from the model"})
    return gaps


def build(model: Path, out: Path, sync: Path, as_of: datetime) -> dict[str, str]:
    items, refused, runs = load_model(model)
    usable, gaps = assess(items, refused, runs, as_of)
    gaps = source_gaps(sync, runs) + gaps
    prev = previous_digest(out / "history", as_of)
    by_id = {r["id"]: r for r in items}
    fresh = {r["id"]: r for r in usable}
    window_start = datetime.fromisoformat(prev["as_of"]) if prev else as_of - timedelta(hours=24)
    cite = lambda cid: f"`{cid}` ({md(source_of(by_id[cid]))}, retrieved {when(by_id[cid]['retrieved'])})"
    stamp = as_of.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    head = [
        f"- **Digest time:** {when(as_of, True)} (`{as_of.isoformat()}`), given as an input",
        f"- **Window covered:** {when(window_start, True)} to {when(as_of, True)} "
        + ("(since the previous digest)" if prev else "(the 24 hours before the digest time; there is no earlier digest)"),
        f"- **Built from:** the local canonical model `{rel(model)}` ({len(items)} items), last built from these synchronization runs: "
        + "; ".join(md(x) for x in runs),
        f"- **Rules:** stale after {STALE_HOURS} hours since retrieval; aging at {AGING_DAYS} or more calendar days since the item's own last update; "
        "blocked only from a recorded link; no statement about any person",
        "- **Scope:** Jira: every story in the KAN project, whoever it is assigned to; GitHub: only open issues assigned "
        "to the signed-in account in the synchronized repositories (others' GitHub issues are not in this digest; see the gap report)",
        f"- **Generator:** `participant/tools/standup-digest.py` {VERSION}; no live call to any source system",
    ]

    # gap report
    G = ["# Stand-up gap report", "", "What the digest refused to assert, and why. Nothing here appears in the digest as a statement.", ""]
    G += head + [""]
    for kind, title, note in [
        ("stale", "Stale", f"Retrieved more than {STALE_HOURS} hours before the digest time, or kept from an earlier run."),
        ("missing", "Missing", "The local context lacks something a statement would need."),
        ("unsupported", "Unsupported", "Something suggests a state, or a reader might expect one, but no recorded field supports it."),
    ]:
        rows = [g for g in gaps if g["kind"] == kind]
        G += [f"## {title} ({len(rows)})", "", note, ""]
        if rows:
            G += ["| Item | Reason |", "|---|---|"]
            for g in rows:
                label = f"`{g['id']}` ({md(source_of(by_id[g['id']]))})" if g["id"] else md(re.sub(r"^GitHub [^/\s]+/", "GitHub ", g["what"]))
                G.append(f"| {label} | {md(g['reason'])} |")
        else:
            G.append("None.")
        G.append("")
    later = [r["id"] for r in items if r["retrieved"] is not None and r["retrieved"] > as_of]
    # Nothing read since the previous digest: "no change" would be a claim with no read behind it.
    unread = prev is not None and not later and not any(
        r["retrieved"] is not None and r["retrieved"] > datetime.fromisoformat(prev["as_of"]) for r in items)
    if later:
        G += ["## Not kept for the next digest", "", "This digest's item list isn't saved to history/, because the model holds records "
              "retrieved after the digest time; the next digest compares with the latest digest that was saved.", ""]
    if prev is None:
        G += ["## Changes not reported", "", "There is no earlier digest before this digest time, so nothing could be compared.", ""]
    elif later:
        G += ["## Changes not reported", "", f"{len(later)} record(s) in the model were retrieved after the digest time, so the model "
              "doesn't show the context as it was then; comparing it with the previous digest could report changes that hadn't happened yet.", ""]
    elif unread:
        G += ["## Changes not reported", "", "No record in the model was retrieved after the previous digest, so nothing was read in "
              "this window and no change (or lack of change) can be claimed. Synchronize first.", ""]

    # digest
    D = ["# Stand-up digest", ""] + head + [
        f"- **Not asserted:** {sum(1 for g in gaps if g['id'])} gap(s) across {len({g['id'] for g in gaps if g['id']})} work item(s), "
        f"plus {sum(1 for g in gaps if not g['id'])} about the sources; see `standup-gaps.md`",
        "", "Every row and line below cites the canonical work item by id, with the time it was retrieved. "
        "Item titles are copied from the source as text and are not evidence.", "",
        "## Observed (from recorded fields)", ""]
    for status, label in STATES:
        rows = [r for r in usable if r["status"] == status]
        D += [f"### {label} ({len(rows)})", ""]
        if rows:
            D += ["| Item | Source | Title | Source status | Last updated | Retrieved |", "|---|---|---|---|---|---|"]
            for r in rows:
                D.append(f"| `{r['id']}` | {md(source_of(r))} | {show_title(r['title'])} | {md(r['source_status'])} | {when(r['updated'])} | {when(r['retrieved'])} |")
        else:
            D.append("None.")
        D.append("")
    blocked = [r for r in usable if r["links"] and r["links"]["is_blocked_by"]]
    blocking = [r for r in usable if r["links"] and r["links"]["blocks"]]
    D += ["### Blocked and blocking (recorded Jira \"Blocks\" links only)", ""]
    if blocked or blocking:
        for r in blocked:
            D.append(f"- {cite(r['id'])} is blocked by " + ", ".join(cite(o) for o in r["links"]["is_blocked_by"]))
        for r in blocking:
            D.append(f"- {cite(r['id'])} blocks " + ", ".join(cite(o) for o in r["links"]["blocks"]))
    else:
        D.append("No Blocks link that can be asserted between current items (any recorded link that can't be is in the gap report).")
    D += ["", f"### Aging (open, last updated {AGING_DAYS} or more calendar days before {day(as_of)})", ""]
    aged = [(r, aging(r, as_of)) for r in usable if aging(r, as_of) is not None]
    D += [f"- {cite(r['id'])}: {n} days since its last update ({when(r['updated'])}), status {r['status']}" for r, n in aged] or ["None."]
    D += ["", "### Changes since the previous digest (matched by id)", ""]
    if prev is None:
        D.append("No earlier digest to compare with; see the gap report.")
    elif later:
        D.append("Not reported: the model holds records retrieved after the digest time; see the gap report.")
    elif unread:
        D.append("Not reported: nothing was synchronized since the previous digest; see the gap report.")
    else:
        ch = changes(prev, items, usable)
        D.append(f"Compared with the digest of {when(datetime.fromisoformat(prev['as_of']))}.")
        D.append("")
        D += [f"- {cite(cid) if cid in by_id else f'`{cid}`'}: {md(text)}" for cid, text in ch] or ["No item added, removed, retitled or changed status."]
    wip = [r for r in usable if r["status"] == "in_progress"]
    ids = lambda rs: f"{len(rs)} item(s)" + (": " + ", ".join(f"`{r['id']}`" for r in rs) if rs else "")
    held = [r for r in blocked if r["status"] in OPEN_STATES and any(fresh[o]["status"] in OPEN_STATES for o in r["links"]["is_blocked_by"])]
    unknown = [r for r in usable if r["status"] in OPEN_STATES and (r["links"] is None or r.get("dropped_links"))]
    D += ["", "## Sprint health", "", "Observed:", "",
          f"- Work in progress: {ids(wip)}",
          f"- Open and blocked by an open item (recorded links): {ids(held)}",
          f"- Open, with blocking information that can't be fully asserted (each in the gap report): {ids(unknown)}",
          ""]
    D += ["## Inference (the generator's reading; not recorded facts)", "",
          "> Each line below is labeled **Inference**. It follows from the observed rows it cites, but nothing in the source records it.", ""]
    inf = []
    for r in blocked:
        for o in r["links"]["is_blocked_by"]:
            if r["status"] in OPEN_STATES and fresh[o]["status"] in OPEN_STATES:
                inf.append(f"- **Inference:** {cite(r['id'])} may not be able to finish until {cite(o)} closes (dependency risk: the blocker is still {fresh[o]['status']}).")
    for r, n in aged:
        if r["status"] == "in_progress":
            inf.append(f"- **Inference:** {cite(r['id'])} is in progress but hasn't changed in {n} days; worth asking at stand-up whether the item is still moving.")
    D += inf or ["- **Inference:** none drawn from today's observed rows."]
    D += ["", "## What this digest does not say", "",
          "- Who is working on what, or anyone's effort, availability or performance: assignees are not shown, and an item with no recent record says nothing about a person.",
          "- Anything about the items in the gap report.", ""]

    digest_md = "\n".join(D) + "\n"
    files = {
        "standup-gaps.md": "\n".join(G) + "\n",
        "standup-digest.md": digest_md,
        "standup-digest.html": to_html(digest_md),
    }
    # The item list the next digest compares with. Not written when the model holds records retrieved
    # after the digest time: it wouldn't be the context as it was at that time.
    if not later:
        snapshot = {"as_of": as_of.isoformat(), "items": {r["id"]: {
            "status": r["status"], "title": plain_title(r["title"]), "title_sha256": title_hash(r["title"]),
            "not_refreshed": bool(r["not_refreshed"]), "asserted": r["id"] in fresh} for r in items}}
        files[f"history/digest-{stamp}.json"] = json.dumps(snapshot, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return files


def to_html(text: str) -> str:
    """The Markdown digest as a page: the same lines, so the two can't say different things."""
    out, in_table, in_list = [], False, False
    def inline(s: str) -> str:
        """Only the generator's own, unescaped ** and ` become bold and code; an escaped character
        (all text from a source is escaped) is always shown as itself."""
        out, i, bold, code = [], 0, False, False
        while i < len(s):
            if s[i] == "\\" and i + 1 < len(s) and not code:
                out.append(html.escape(s[i + 1])); i += 2
            elif s.startswith("**", i) and not code:
                out.append("</strong>" if bold else "<strong>"); bold = not bold; i += 2
            elif s[i] == "`":
                out.append("</code>" if code else "<code>"); code = not code; i += 1
            else:
                out.append(html.escape(s[i])); i += 1
        return "".join(out) + ("</code>" if code else "") + ("</strong>" if bold else "")
    for line in text.splitlines():
        if in_list and not line.startswith("- "):
            out.append("</ul>"); in_list = False
        if in_table and not line.startswith("|"):
            out.append("</table>"); in_table = False
        if line.startswith("# "):
            out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("### "):
            out.append(f"<h3>{inline(line[4:])}</h3>")
        elif line.startswith("> "):
            out.append(f"<p class=\"note\">{inline(line[2:])}</p>")
        elif line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
        elif line.startswith("|---"):
            continue
        elif line.startswith("|"):
            cells = split_row(line)
            tag = "th" if not in_table else "td"
            if not in_table:
                out.append("<table>"); in_table = True
            out.append("<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in cells) + "</tr>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    if in_table:
        out.append("</table>")
    style = ("body{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1d2433}"
             "h1{border-bottom:3px solid #c8a24a}h2{margin-top:2rem;color:#2b3a55}table{border-collapse:collapse;width:100%;font-size:.9rem}"
             "th,td{border:1px solid #d5d9e0;padding:.35rem .5rem;text-align:left;vertical-align:top}th{background:#f2f4f7}"
             "code{background:#f2f4f7;padding:0 .2rem;border-radius:3px}.note{border-left:4px solid #c8a24a;padding-left:.75rem;color:#55606f}")
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n<title>Stand-up digest</title>\n"
            f"<style>{style}</style>\n</head>\n<body>\n" + "\n".join(out) + "\n</body>\n</html>\n")


def write_whole(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def main(argv: list[str]) -> int:
    opts = {"--model": "participant/context/scrum/model", "--out": "participant/context/scrum", "--sync": None, "--as-of": None}
    it = iter(argv)
    for a in it:
        value = next(it, None)
        if a not in opts or not value:
            print("usage: standup-digest.py --as-of <ISO time with offset> [--model DIR] [--out DIR] [--sync DIR]"); return 1
        opts[a] = value
    try:
        if not opts["--as-of"]:
            raise Stop("--as-of (the digest time) is required; it is never taken from the clock")
        try:
            as_of = datetime.fromisoformat(opts["--as-of"].replace("Z", "+00:00"))
        except ValueError:
            raise Stop("--as-of isn't an ISO time")
        if as_of.tzinfo is None:
            raise Stop("--as-of needs a UTC offset (for example -05:00)")
        if as_of.microsecond:
            raise Stop("--as-of must be a whole second (the history file is named to the second)")
        as_of = as_of.astimezone(timezone.utc)   # the same moment always gives the same bytes, whatever offset was typed
        model, out = (ROOT / opts["--model"]).resolve(), (ROOT / opts["--out"]).resolve()
        sync = (ROOT / opts["--sync"]).resolve() if opts["--sync"] else out / "sync"
        for p in (model, out, sync):
            if not str(p).startswith(str(ROOT / "participant") + os.sep):
                raise Stop("--model, --out and --sync must be folders under participant/")
        files = build(model, out, sync, as_of)
    except Stop as e:
        print(f"Stopped: {e}; nothing was written.")
        return 1
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError) as e:   # no traceback: it would show local paths
        print(f"Stopped: a local file or --as-of isn't in the expected form ({type(e).__name__}); nothing was written.")
        return 1
    for name, text in files.items():   # every file must be writable as UTF-8 before any is written
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            print(f"Stopped: a local file holds text that can't be written as UTF-8 (it would go into {name}); nothing was written.")
            return 1
    for name in ["standup-gaps.md", "standup-digest.md", "standup-digest.html"] + [n for n in files if n.startswith("history/")]:
        try:
            write_whole(out / name, files[name])
        except OSError as e:
            print(f"Stopped: couldn't write {rel(out / name)} ({type(e).__name__}); the files listed above were written whole, "
                  "this one and those after it were not. Run it again.")
            return 1
        print(f"wrote {rel(out / name)}  sha256 {hashlib.sha256(files[name].encode()).hexdigest()}")
    print(f"RESULT: digest for {when(as_of)} written from the local model only")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
