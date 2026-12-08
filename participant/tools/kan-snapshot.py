#!/usr/bin/env python3
"""kan-snapshot: a read-only copy of every story in the sandbox project KAN, for the stand-up digest.

    .venv/bin/python participant/tools/kan-snapshot.py [--out participant/context/scrum/sync/jira]

Run by a person in their own terminal with GTQ_JIRA_SITE, GTQ_JIRA_EMAIL and GTQ_JIRA_TOKEN (the
read-only token) loaded. GET requests only; nothing is written to Jira.

What it does, in order:
  1. The sandbox allowlist (participant/context/jira/sandbox-allowlist.md) must hold this site's
     fingerprint with project KAN, checked before any request.
  2. Who is signed in (GET /myself). Account IDs are never written as they are: each is replaced by
     "account-" and the first 16 hex characters of its SHA-256, so equal accounts still match.
  3. Every story in KAN (GET /search/jql, project = KAN, every page until Jira says isLast), with
     status, type, priority, assignee (opaque ID), labels, parent, created, updated and issue links.
     An answer that isn't a complete, readable page stops the run and nothing is written.
  4. Writes, in the format of the earlier Jira synchronization (so the canonical model builder,
     participant/tools/normalize-work-items.mjs, reads it unchanged):
       stories.json        "stories" = KAN stories assigned to the signed-in account;
                           "removed" = the other KAN stories, with the reason "assigned to someone else"
                           (that builder's own wording), each with its full record;
       sync-summary.json   the run: when, how many pages and stories, complete or not.
     Issue links are kept as recorded Jira fields under jira_fields: "is_blocked_by" and "blocks"
     (the keys on the other end of each "Blocks" link), "none" when the story has no such link, or
     "not recorded by Jira" when Jira didn't send the links field at all (never read as "none").
     Nothing about blocking is ever read from a title. Summary, status, type, assignee, created and
     updated must be sent; priority, labels and parent may be left out (a project may not use them).

The site's address is withheld: each story's address is written https://site.invalid/browse/KEY (the
real site is recorded only by its fingerprint). Tokens, the e-mail and the cloud ID never reach a file.
Exit 0: written. Exit 1: refused (allowlist). Exit 2: couldn't run; nothing written (or, if the
disk failed mid-write, the RESULT line says exactly what is on disk).
"""
from __future__ import annotations

import importlib.util
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime
import sys
from pathlib import Path
from urllib.parse import quote

VERSION = "1.0.0"
HERE = Path(__file__).resolve().parent


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


q37 = _load("create_jira_story", "create-jira-story.py")   # used as a library, unchanged
q36, q32, cat = q37.q36, q37.q32, q37.cat
say, shown = q37.say, q37.shown

ROOT = cat.ROOT
PROJECT = "KAN"
OUT_DEFAULT = ("participant", "context", "scrum", "sync", "jira")
HOST = "https://site.invalid/browse/"
FIELDS = "summary,status,issuetype,priority,assignee,labels,parent,created,updated,issuelinks"
MAX_PAGES = 50
REQUIRED = ("summary", "status", "issuetype", "assignee", "created", "updated")
NOT_RECORDED = "not recorded by Jira"
# Atlassian account IDs: "557058:<uuid>" (and similar numeric prefixes) or the older 24 hex digits.
# Atlassian account IDs: "<5 or 6 digits>:<UUID>" or 24 hex digits, in either case, even when stuck to a
# word ("user_5b10..."), or with the colon URL-encoded once or more (%3A, %253A: a pasted link); only a longer run of digits
# or hex around them stops the match. The encoded form gets the same stand-in as the plain one.
ACCOUNT_SHAPE = re.compile(r"(?<![0-9])\d{5,6}(?::|%(?:25)*3A)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9a-f])"
                           r"|(?<![0-9a-f])[0-9a-f]{24}(?![0-9a-f])", re.I)
KEY = cat.KEY


class CannotRun(Exception):
    result = "couldn't run; nothing written"


class Unconfirmed(CannotRun):
    result = "both files written, but not confirmed on disk; rerun to be sure"


class Mixed(CannotRun):
    result = "couldn't run; the files may be a mix of new and earlier (backups kept); look before rerunning"


def iso_now() -> str:
    return q37.utc_now().strftime("%Y-%m-%dT%H:%M:%S.000Z")


def opaque(account: str) -> str:
    """An account ID as a one-way stand-in: equal accounts stay equal, the real ID isn't kept."""
    return "account-" + hashlib.sha256(account.encode()).hexdigest()[:16]


def text(value) -> str | None:
    return value if isinstance(value, str) else None


def name_of(value) -> str | None:
    return text(value.get("name")) if isinstance(value, dict) else None


def links_of(fields: dict) -> tuple[list[str], list[str]]:
    """(keys this story is blocked by, keys it blocks), from Jira's own "Blocks" links only."""
    blocked_by, blocks = [], []
    links = fields.get("issuelinks")
    if links is None:
        return blocked_by, blocks
    if not isinstance(links, list):
        raise CannotRun("a story's issue links weren't a list; nothing was written")
    for link in links:
        if not isinstance(link, dict) or not isinstance(link.get("type"), dict):
            raise CannotRun("an issue link had no type; nothing was written")
        if not (isinstance(link["type"].get("name"), str) and link["type"]["name"].strip().lower() == "blocks"):
            continue
        ends = [(name, link[name]) for name in ("inwardIssue", "outwardIssue") if name in link]
        key = ends[0][1].get("key") if len(ends) == 1 and isinstance(ends[0][1], dict) else None
        if not (isinstance(key, str) and KEY.fullmatch(key)):
            raise CannotRun("a 'Blocks' link didn't have exactly one other end with a readable key; nothing was written")
        (blocked_by if ends[0][0] == "inwardIssue" else blocks).append(key)
    return sorted(set(blocked_by), key=sort_key), sorted(set(blocks), key=sort_key)


def sort_key(key: str):
    project, number = key.rsplit("-", 1)
    return project, int(number)


TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:?\d{2})")


def is_time(value) -> bool:
    if not (isinstance(value, str) and TIME.fullmatch(value)):
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is not None
    except ValueError:
        return False


def record_of(issue, retrieved_at: str) -> dict:
    """One story as the earlier sync wrote it. Any field in an unexpected form stops the run: a
    snapshot marked complete must not hold a value Jira didn't really send in the expected shape."""
    if not isinstance(issue, dict):
        raise CannotRun("Jira's search answer listed an item that isn't a record; nothing was written")
    key = issue.get("key")
    fields = issue.get("fields")
    if not (isinstance(key, str) and KEY.fullmatch(key) and key.startswith(PROJECT + "-")) or not isinstance(fields, dict):
        raise CannotRun("Jira's search answer listed an item without a usable KAN key or fields; nothing was written")
    def bad(what: str):
        raise CannotRun(f"{key}'s {what} wasn't in the expected form; nothing was written")
    # Jira leaves out a field the project doesn't use (KAN has no labels field, for example), so only
    # the fields every statement rests on must be sent; links are handled below.
    missing = [name for name in REQUIRED if name not in fields]
    if missing:
        bad(f"answer (field{'s' if len(missing) > 1 else ''} not sent: {', '.join(missing)})")
    for value in [fields.get("summary")] + (fields.get("labels") if isinstance(fields.get("labels"), list) else []):
        if isinstance(value, str):
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                bad("text (not valid Unicode)")
    assignee = fields.get("assignee")
    if assignee is not None and not (isinstance(assignee, dict) and isinstance(assignee.get("accountId"), str) and assignee["accountId"]):
        bad("assignee (no account ID)")
    for name in ("status", "issuetype"):
        if not (isinstance(name_of(fields.get(name)), str) and name_of(fields.get(name)).strip()):
            bad(name)
    priority = fields.get("priority")
    if priority is not None and not isinstance(name_of(priority), str):
        bad("priority")
    if not isinstance(fields.get("summary"), str):
        bad("summary")
    labels = fields.get("labels")
    if labels is None:
        labels = []
    if not (isinstance(labels, list) and all(isinstance(x, str) for x in labels)):
        bad("labels")
    parent = fields.get("parent")
    if parent is not None and not (isinstance(parent, dict) and isinstance(parent.get("key"), str) and KEY.fullmatch(parent["key"])):
        bad("parent")
    for name in ("created", "updated"):
        if not is_time(fields.get(name)):
            bad(f"{name} time")
    if fields.get("issuelinks") is not None:
        blocked_by, blocks = links_of(fields)
        links = {"is_blocked_by": ", ".join(blocked_by) or "none", "blocks": ", ".join(blocks) or "none"}
    else:   # never "none" for a field Jira didn't send: the digest reports this as a gap
        links = {"is_blocked_by": NOT_RECORDED, "blocks": NOT_RECORDED}
    return {
        "key": key,
        "source_url": HOST + key,
        "summary": fields["summary"],
        "status": name_of(fields["status"]),
        "priority": name_of(priority) if priority is not None else None,
        "type": name_of(fields["issuetype"]),
        "assignee": {"account_id": opaque(assignee["accountId"])} if assignee else None,
        "labels": labels,
        "description": None,
        "acceptance_criteria": None,
        "parent": parent["key"] if parent else None,
        "created": fields["created"],
        "updated": fields["updated"],
        "retrieved_at": retrieved_at,
        "jira_fields": links,
    }


def all_stories(base: str) -> tuple[list, int]:
    jql = quote(f"project = {PROJECT} ORDER BY key ASC")
    issues, token, pages, seen = [], None, 0, set()
    while True:
        pages += 1
        if pages > MAX_PAGES:
            raise CannotRun(f"more than {MAX_PAGES} pages; nothing was written")
        path = f"/rest/api/3/search/jql?jql={jql}&fields={FIELDS}&maxResults=100"
        if token:
            path += f"&nextPageToken={quote(token)}"
        page = q36.jira(base, path)
        if not isinstance(page, dict) or not isinstance(page.get("issues"), list):
            raise CannotRun("Jira's search answer had no list of issues; nothing was written")
        issues += page["issues"]
        token = page.get("nextPageToken")
        if page.get("isLast") is True:
            if token is not None:
                raise CannotRun("Jira's search answer was marked last but also gave a next page; nothing was written")
            return issues, pages
        if not (isinstance(token, str) and token):
            raise CannotRun("Jira's search answer was neither marked last nor gave a next page; nothing was written")
        if token in seen:
            raise CannotRun("Jira's search answer gave the same next page twice; nothing was written")
        seen.add(token)


def hide_values(value, accounts: set[str]):
    """Private values hidden in every text value (never in the field names this tool writes), and any
    account ID typed into a text (a known one, or anything shaped like one) replaced by its stand-in."""
    if isinstance(value, dict):
        return {k: hide_values(v, accounts) for k, v in value.items()}
    if isinstance(value, list):
        return [hide_values(v, accounts) for v in value]
    if isinstance(value, str):
        for account in sorted(accounts, key=len, reverse=True):
            value = value.replace(account, opaque(account))
        value = ACCOUNT_SHAPE.sub(lambda m: opaque(re.sub("%(?:25)*3A", ":", m.group(0), flags=re.I)), value)
        value = q32.hide(value)
        if q32.leftovers(value):
            raise CannotRun("a value would hold a private value in another form, so nothing was written")
    return value


def write_both(out: tuple[str, ...], files: dict[str, object], accounts: set[str]) -> None:
    """Both files or neither. Every value is checked for private values and every target checked first;
    both files are written to temporary files; the current files are kept as backups (hard links);
    then both are renamed into place, and if either rename fails the backups are put back."""
    folder = ROOT.joinpath(*out)
    for part in range(1, len(out) + 1):
        if ROOT.joinpath(*out[:part]).is_symlink():
            raise CannotRun("the output folder goes through a link; nothing was written")
    left = sorted(p.name for p in folder.glob(".*.backup")) if folder.is_dir() else []
    if left:
        raise CannotRun(f"an earlier failed write left {', '.join(left)} in {'/'.join(out)}; look at them first; nothing was written")
    texts = {}
    for name, data in files.items():
        target = folder / name
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise CannotRun(f"{'/'.join(out)}/{name} isn't a plain file; nothing was written")
        texts[name] = json.dumps(hide_values(data, accounts), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    folder.mkdir(parents=True, exist_ok=True)
    temps, backups, placed, stuck = {}, {}, [], []
    try:
        for name, data in texts.items():
            fd, tmp = tempfile.mkstemp(dir=folder, prefix=f".{name}.", suffix=".tmp")
            temps[name] = tmp
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
        for name in texts:
            if (folder / name).exists():
                backup = folder / f".{name}.backup"
                backup.unlink(missing_ok=True)
                os.link(folder / name, backup)
                backups[name] = backup
        try:
            for name, tmp in temps.items():
                placed.append(name)        # first: an interruption mid-rename is still undone (undoing an unmade rename is harmless)
                os.replace(tmp, folder / name)
        except BaseException:
            for name in placed:            # put the earlier files back
                try:
                    if name in backups:
                        os.replace(backups[name], folder / name)
                        backups.pop(name)
                    else:
                        (folder / name).unlink(missing_ok=True)
                except OSError:
                    stuck.append(name)
            raise
    except OSError as error:
        if stuck:
            raise Mixed(f"couldn't write the snapshot ({type(error).__name__}), and couldn't put back the earlier "
                            f"{', '.join(stuck)}: the earlier files are kept beside them as .<name>.backup; look before rerunning") from None
        raise CannotRun(f"couldn't write the snapshot ({type(error).__name__}); the earlier files were kept") from None
    finally:
        for tmp in temps.values():
            Path(tmp).unlink(missing_ok=True)
        if not stuck:
            for backup in backups.values():
                backup.unlink(missing_ok=True)
    # Both new files are in place. Asking the disk to keep the renames comes after: if that fails, the new
    # pair is still whole, so the message says so rather than claiming the earlier files were kept.
    try:
        dir_fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError as error:
        raise Unconfirmed(f"both files were written, but the disk didn't confirm keeping them ({type(error).__name__}); "
                        "rerun to be sure") from None


def main(argv: list[str]) -> int:
    out = OUT_DEFAULT
    if argv[:1] == ["--out"] and len(argv) == 2:
        out = tuple(Path(argv[1]).parts)
    elif argv:
        say("usage: kan-snapshot.py [--out <folder under participant/context/scrum/>]")
        return 2
    if out[:3] != ("participant", "context", "scrum") or len(out) < 4 or ".." in out:
        say("the output folder must be under participant/context/scrum/")
        return 2
    say(f"kan-snapshot {VERSION}, run {q37.local(q37.utc_now())}")
    try:
        site_fp = q37.site_fingerprint()
        q37.check_allowlist(site_fp, PROJECT)
        base = q32.connect()
        q37.show_site_on_screen()
        say(f"Jira site: <site>.atlassian.net (site fingerprint {site_fp}); project {PROJECT}; read-only")
        me = q36.jira(base, "/rest/api/3/myself").get("accountId")
        if not isinstance(me, str) or not me:
            raise CannotRun("Jira didn't say which account is signed in; nothing was written")
        accounts = {me}
        me = opaque(me)
        retrieved_at = iso_now()
        issues, pages = all_stories(base)
        accounts |= {i["fields"]["assignee"]["accountId"] for i in issues if isinstance(i, dict) and isinstance(i.get("fields"), dict)
                     and isinstance(i["fields"].get("assignee"), dict) and isinstance(i["fields"]["assignee"].get("accountId"), str)}
        records = [record_of(i, retrieved_at) for i in issues]
        keys = [r["key"] for r in records]
        if len(set(keys)) != len(keys):
            raise CannotRun("the same key came back twice; nothing was written")
        mine = [r for r in records if (r["assignee"] or {}).get("account_id") == me]
        others = [r for r in records if r not in mine]
        copy = {"synchronized_at": retrieved_at, "account_id": me, "stories": mine,
                "removed": [{"key": r["key"], "last_known_status": r["status"], "last_known_summary": r["summary"],
                             "source_url": r["source_url"], "removed_at": retrieved_at,
                             "reason": "assigned to someone else", "last_known_record": r} for r in others]}
        summary = {"tool": f"kan-snapshot {VERSION}", "retrieved_at": retrieved_at, "site_fingerprint": site_fp,
                   "project": PROJECT, "account": {"account_id": me},
                   "query": f"project = {PROJECT} ORDER BY key ASC", "pages_read": pages,
                   "stories_received": len(records), "assigned_to_me": len(mine), "assigned_elsewhere": len(others),
                   "complete": True}
        write_both(out, {"stories.json": copy, "sync-summary.json": summary}, accounts)
    except (q37.Refused, q36.Refused) as error:
        say(f"REFUSED: {error}")
        say("RESULT: refused; nothing read or written")
        return 1
    except (CannotRun, q36.CannotRun, q32.CannotRun) + q37.ERRORS as error:
        say(f"COULDN'T RUN: {error}")
        say(f"RESULT: {getattr(error, 'result', CannotRun.result)}")
        return 2
    except (TypeError, AttributeError, ValueError, KeyError) as error:
        say(f"COULDN'T RUN: Jira's answer wasn't in the expected form ({type(error).__name__}); nothing was written")
        say("RESULT: couldn't run; nothing written")
        return 2
    except KeyboardInterrupt:
        say("STOPPED: interrupted (Ctrl-C); any half-done write was undone")
        say("RESULT: stopped; nothing written")
        return 2
    except Exception as error:   # anything else: no traceback (it would show local paths), nothing written
        say(f"COULDN'T RUN: unexpected {type(error).__name__}; details withheld; nothing was written")
        say("RESULT: couldn't run; nothing written")
        return 2
    blocked = [f"{r['key']} is blocked by {r['jira_fields']['is_blocked_by']}" for r in records
               if r["jira_fields"]["is_blocked_by"] not in ("none", NOT_RECORDED)]
    say(f"Stories in {PROJECT}: {len(records)} ({len(mine)} assigned to the signed-in account, {len(others)} not), "
        f"{pages} page(s), Jira marked the last page.")
    say("Recorded 'Blocks' links: " + ("; ".join(blocked) if blocked else "none"))
    say(f"Written: {'/'.join(out)}/stories.json and sync-summary.json (retrieved {q37.local(q37.utc_now())}).")
    say(f"Requests made ({len(q32.REQUESTS)}): " + "; ".join(q32.REQUESTS))
    writes = [r for r in q32.REQUESTS if not r.startswith("GET ")]
    say("Every request was a GET: nothing was written to Jira." if not writes else f"UNEXPECTED non-GET requests: {writes}")
    say(f"RESULT: snapshot of {len(records)} {PROJECT} stories written; nothing written to Jira")
    return 0 if not writes else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
