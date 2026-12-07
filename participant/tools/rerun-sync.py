#!/usr/bin/env python3
"""Write a list of stories into a fake tracker so that running it again is always safe.

Part of the base-camp-safe-rerun quest (key rules: participant/context/rerun-key-rules.md).
Run from the repository root:

    .venv/bin/python participant/tools/rerun-sync.py run participant/context/rerun/stories.yaml
    .venv/bin/python participant/tools/rerun-sync.py run participant/context/rerun/stories.yaml --stop-after 7
    .venv/bin/python participant/tools/rerun-sync.py show
    .venv/bin/python participant/tools/rerun-sync.py reset

The "tracker" is a simulated system: one JSON file in a folder Git ignores,
local-data/fake-rerun-tracker/<name>.json (name "main" unless --tracker says otherwise). Nothing
real is touched.

Each story's KEY is its id in the stories file (ST-001...), given once and never reused. It doesn't
depend on the title, the description, the labels, the story's position, the file's name or the time
of the run. For every story, in the file's order:

  - no item in the tracker has its key        -> CREATED (the tracker gives it a new FT-n number)
  - an item has its key and the same content  -> SKIPPED (already done; nothing written)
  - an item has its key and different content -> UPDATED in place (same FT-n, version + 1)

Content is compared by a SHA-256 of the title, description and labels (labels as a set; text in one
Unicode form, NFC). The whole input is checked before anything is written: a story without an id, a
malformed one, a field written twice, or two stories with the same id refuse the run, and nothing is
written. The tracker is checked too: an item that isn't in the form this tool writes, or whose
content no longer matches its fingerprint (edited by hand), stops the run. The tracker file is saved
after each story it writes (written to a temporary file, then renamed into place), so a run stopped
at any point leaves every story it finished saved, and a rerun picks up from there. --stop-after N simulates
such a stop (a timeout) after the Nth story.

The output names stories by key and tracker number and lists which fields changed. It never prints a
story's description; it prints titles only when it refuses an input, to name the stories at fault.

Exit codes: 0 done; 1 refused, nothing written; 2 couldn't run (or a save failed part-way: what was saved
is reported); 3 stopped on purpose (--stop-after).
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import yaml

VERSION = "1.2.9"
DATA_DIR = Path("local-data/fake-rerun-tracker")
KEY = re.compile(r"^ST-[0-9]{3}$")
LABEL = re.compile(r"^[a-z][a-z0-9-]{0,29}$")
TRACKER_NAME = re.compile(r"^[a-z]{1,20}$")
TRACKER_ID = re.compile(r"^FT-[1-9][0-9]{0,5}$")
LAST_NUMBER = 999_999   # FT-999999 is the highest number TRACKER_ID allows
STORY_FIELDS = ("id", "title", "description", "labels")
CONTENT_FIELDS = ("title", "description", "labels")
ITEM_FIELDS = {"tracker_id", "source_key", "title", "description", "labels", "content_sha256", "version",
               "created_at", "updated_at"}
MAX_STORIES = 50
MAX_TITLE = 120
MAX_DESCRIPTION = 1000
MAX_LABELS = 10
MAX_FILE_BYTES = 1_000_000
# control, format, separator, surrogate, private-use and unassigned characters: not plain visible text
HIDDEN = ("Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn")


class Refused(Exception):
    """The input or the tracker isn't safe to work with: nothing is written."""


class CannotRun(Exception):
    """Something outside the input stopped the run."""


class SaveFailed(Exception):
    """A save failed part-way through a run; what was saved has already been reported."""


def say(text: str = "") -> None:
    print(text, flush=True)


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def local_time() -> str:
    t = dt.datetime.now().astimezone()
    off = t.strftime("%z")
    return t.strftime("%m-%d-%Y %I:%M:%S %p") + f" (UTC{off[:3]}:{off[3:]})"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def plain_line(value, limit: int) -> bool:
    """One line of visible text: no control or invisible characters, within the length limit."""
    if not isinstance(value, str) or not value.strip() or len(value) > limit or value != value.strip():
        return False
    return not any(unicodedata.category(ch) in HIDDEN for ch in value)


def shown(value, limit: int = 60) -> str:
    """A value from the input, safe to print on one line (it is only printed when the input is refused).
    Only plain text and numbers are shown; anything else (a nested list or mapping) is named by its kind,
    never printed, so content can't leak through a malformed field."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return f"<a {type(value).__name__}>"
    text = str(value)
    text = "".join(ch if unicodedata.category(ch) not in HIDDEN else "?" for ch in text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


# ---------------------------------------------------------------- the input

class StrictLoader(yaml.SafeLoader):
    """YAML's safe loader, but a field written twice in one mapping is an error (plain YAML keeps the
    last value silently, so a story with two ids would quietly get the second one)."""


def _no_repeats(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        try:
            repeated = key in seen
            seen.add(key)
        except TypeError:
            raise yaml.constructor.ConstructorError(None, None, "a field name isn't plain text", key_node.start_mark)
        if repeated:   # named only when it is one of this tool's own field names: other text could be content
            named = f"the field {key!r}" if key in STORY_FIELDS or key == "stories" else "a field"
            raise yaml.constructor.ConstructorError(None, None, f"{named} is written twice", key_node.start_mark)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_repeats)


def read_input(path: str) -> tuple[list[dict], str]:
    """The stories, checked as a whole. Every problem is listed; any problem refuses the run."""
    p = Path(path)
    try:
        if not p.is_file() or p.is_symlink():
            raise CannotRun(f"{path} isn't a plain file")
        raw = p.read_bytes()
    except OSError:
        raise CannotRun(f"{path} couldn't be read") from None
    if len(raw) > MAX_FILE_BYTES:
        raise Refused(f"{path} is larger than {MAX_FILE_BYTES:,} bytes")
    try:
        data = yaml.load(raw.decode("utf-8"), Loader=StrictLoader)
    except yaml.constructor.ConstructorError as error:
        line = f" (line {error.problem_mark.line + 1})" if error.problem_mark else ""
        problem = (error.problem if str(error.problem).startswith(("the field ", "a field "))
                   else "YAML merge keys (<<) aren't allowed: write each story's fields out in full"
                   if "tag:yaml.org,2002:merge" in str(error.problem)
                   else "a YAML tag (!...) isn't allowed: write plain values"
                   if "constructor for the tag" in str(error.problem)
                   else "a value isn't in a form this tool accepts")   # YAML's own text could quote the input
        raise Refused(f"{path} can't be used, so nothing was written: {problem}{line}") from None
    except (UnicodeDecodeError, yaml.YAMLError, ValueError, RecursionError, AttributeError, TypeError):
        raise Refused(f"{path} isn't readable YAML (UTF-8)") from None
    if not isinstance(data, dict) or set(data) != {"stories"} or not isinstance(data["stories"], list):
        raise Refused(f"{path} must hold exactly one key, 'stories', with a list of stories")
    stories = data["stories"]
    if not 1 <= len(stories) <= MAX_STORIES:
        raise Refused(f"{path} must hold 1 to {MAX_STORIES} stories (it holds {len(stories)})")
    problems, seen = [], {}
    for n, story in enumerate(stories, 1):
        where = f"story {n}"
        if not isinstance(story, dict):
            problems.append(f"{where} isn't a set of fields")
            continue
        if "id" not in story:
            problems.append(f"{where} has no id: every story needs its own id, given once and never reused")
        extra = sorted((k for k in story if k not in STORY_FIELDS), key=str)
        missing = [k for k in STORY_FIELDS if k != "id" and k not in story]
        if extra:
            problems.append(f"{where} has {len(extra)} unknown field(s); only {', '.join(STORY_FIELDS)} are allowed")
        if missing:
            problems.append(f"{where} is missing: {', '.join(missing)}")
        key = story.get("id")
        if "id" in story:
            if not isinstance(key, str) or not KEY.fullmatch(key):
                problems.append(f"{where}'s id isn't of the form ST-001 (not shown: it could be pasted content)")
            else:
                seen.setdefault(key, []).append(n)
                where = f"story {n} ({key})"
        for field in ("title", "description"):   # one Unicode form first, so the limits apply to what's stored
            if isinstance(story.get(field), str):
                story[field] = unicodedata.normalize("NFC", story[field])
        if "title" in story and not plain_line(story["title"], MAX_TITLE):
            problems.append(f"{where}: the title must be one line of 1 to {MAX_TITLE} visible characters")
        if "description" in story and not plain_line(story["description"], MAX_DESCRIPTION):
            problems.append(f"{where}: the description must be one line of 1 to {MAX_DESCRIPTION} visible characters")
        if "labels" in story:
            labels = story["labels"]
            if (not isinstance(labels, list) or len(labels) > MAX_LABELS
                    or not all(isinstance(l, str) and LABEL.fullmatch(l) for l in labels)):
                problems.append(f"{where}: labels must be a list of up to {MAX_LABELS} lowercase words (a-z, 0-9, -)")
            elif len(set(labels)) != len(labels):
                problems.append(f"{where}: a label is listed twice")
    for key, places in seen.items():
        if len(places) > 1:
            titles = "; ".join(f"story {n}: {shown(stories[n - 1].get('title', ''))!r}" for n in places)
            problems.append(f"the id {key} is used by {len(places)} stories ({titles}). Two stories can't share "
                            "a key: the later one would overwrite the earlier one in the tracker. Give one of them "
                            "a new, unused id")
    if problems:
        raise Refused(f"{path} can't be used, so nothing was written:\n  - " + "\n  - ".join(problems))
    return stories, sha(raw)


def content_sha(story: dict) -> str:
    return sha(canonical({"title": story["title"], "description": story["description"],
                          "labels": sorted(story["labels"])}))


# ---------------------------------------------------------------- the fake tracker

def tracker_path(name: str) -> Path:
    if not TRACKER_NAME.fullmatch(name):
        raise CannotRun("a tracker name is 1 to 20 lowercase letters")
    return DATA_DIR / f"{name}.json"


def load_tracker(path: Path) -> tuple[dict, str]:
    """The tracker's contents and the SHA-256 of its file ('none' when it doesn't exist yet)."""
    if path.is_symlink():
        raise CannotRun(f"{path} is a link; the fake tracker must be a plain file")
    if not path.exists():
        return {"next": 1, "items": []}, "none (empty tracker)"
    try:
        raw = path.read_bytes()
        data = json.loads(raw)
    except (OSError, ValueError):
        raise CannotRun(f"{path} couldn't be read as the fake tracker; look at it (or reset it) first") from None
    ok = (isinstance(data, dict) and set(data) == {"next", "items"} and isinstance(data["next"], int)
          and not isinstance(data["next"], bool) and isinstance(data["items"], list)
          and all(isinstance(i, dict) and set(i) == ITEM_FIELDS and stored_item_ok(i) for i in data["items"]))
    if ok:
        numbers = [int(i["tracker_id"].split("-")[1]) for i in data["items"]]
        ok = len(set(numbers)) == len(numbers) and max(numbers, default=0) < data["next"] <= LAST_NUMBER + 1
    if not ok:
        raise CannotRun(f"{path} isn't in the fake tracker's format (a field has the wrong form, two items share a "
                        "number, or an item was edited by hand so its content no longer matches its fingerprint); "
                        "look at it (or reset it) first")
    keys = [i["source_key"] for i in data["items"]]
    doubled = sorted({k for k in keys if keys.count(k) > 1})
    if doubled:
        raise Refused(f"the tracker already holds more than one item for {', '.join(map(str, doubled))}; a person must "
                      "look before anything else is written")
    return data, sha(raw)


def stored_item_ok(item: dict) -> bool:
    """Every stored field has the form this tool writes, and the stored fingerprint matches the stored
    content (so an item edited by hand is caught, not trusted as unchanged)."""
    return (isinstance(item["source_key"], str) and bool(KEY.fullmatch(item["source_key"]))
            and isinstance(item["tracker_id"], str) and bool(TRACKER_ID.fullmatch(item["tracker_id"]))
            and isinstance(item["version"], int) and not isinstance(item["version"], bool) and item["version"] >= 1
            and plain_line(item["title"], MAX_TITLE) and plain_line(item["description"], MAX_DESCRIPTION)
            and isinstance(item["labels"], list) and item["labels"] == sorted(set(item["labels"]))
            and all(isinstance(l, str) and LABEL.fullmatch(l) for l in item["labels"])
            and all(isinstance(item[k], str) for k in ("created_at", "updated_at"))
            and item["content_sha256"] == content_sha(item))


def save_tracker(path: Path, data: dict) -> None:
    """Written whole to a temporary file in the same folder, then renamed into place: never half-written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.unlink(missing_ok=True)   # a leftover from a killed run, or a planted link: never written through
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with open(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def result_sha(data: dict) -> str:
    """The tracker's result: every item's number, key, content and version, without the times of the
    writes. Two runs that leave the same stories in the same state give the same result."""
    items = sorted(({k: i[k] for k in ("tracker_id", "source_key", "title", "description", "labels",
                                         "content_sha256", "version")} for i in data["items"]),
                   key=lambda i: i["source_key"])
    return sha(canonical({"next": data["next"], "items": items}))


def lock(name: str):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fh = os.fdopen(os.open(DATA_DIR / f".{name}.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o644),
                   "r+")   # not through a link, and never emptied
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        raise Refused("another run is writing to this tracker; wait for it to finish (one run at a time)") from None
    return fh


# ---------------------------------------------------------------- commands

def cmd_run(input_path: str, name: str, stop_after: int | None) -> int:
    path = tracker_path(name)
    held = lock(name)
    data, before_file = load_tracker(path)
    try:
        stories, input_sha = read_input(input_path)
    except Refused as error:
        after_file = load_tracker(path)[1]
        raise Refused(f"{error}\nTracker: {path}, file SHA-256 before {before_file}, after {after_file}"
                      + (" (unchanged: nothing was written)" if after_file == before_file else " (CHANGED)")) from None
    before_result = result_sha(data)
    if stop_after is not None and stop_after >= len(stories):
        raise CannotRun(f"--stop-after {stop_after} wouldn't stop anything: the input has {len(stories)} {'story' if len(stories) == 1 else 'stories'}")
    say(f"Input: {input_path} (SHA-256 {input_sha}), {len(stories)} stories, keys "
        f"{stories[0]['id']} to {stories[-1]['id']}" if len(stories) > 1 else
        f"Input: {input_path} (SHA-256 {input_sha}), 1 story")
    say(f"Tracker: {path} ({len(data['items'])} item(s) before this run)")
    say(f"Tracker file SHA-256 before: {before_file}")
    say(f"Tracker result SHA-256 before: {before_result}")
    say("")
    by_key = {i["source_key"]: i for i in data["items"]}
    new = sum(1 for story in stories if story["id"] not in by_key)
    if data["next"] + new - 1 > LAST_NUMBER:
        after_cap = load_tracker(path)[1]
        raise Refused(f"the fake tracker has {LAST_NUMBER + 1 - data['next']} number(s) left (FT-{LAST_NUMBER} is the "
                      f"last) and this input needs {new}\nTracker: {path}, file SHA-256 before {before_file}, after "
                      f"{after_cap}" + (" (unchanged: nothing was written)" if after_cap == before_file else " (CHANGED)"))
    created = updated = skipped = 0

    def save_or_report(n: int, key: str) -> None:
        """Save; if the save fails, report what earlier saves left in the tracker, then stop (exit 2)."""
        try:
            save_tracker(path, data)
        except OSError:
            saved = load_tracker(path)[0]
            say("")
            say(f"COULDN'T SAVE story {n} of {len(stories)} ({key}): a file or folder couldn't be written. Every "
                "story before it is saved; run again with the same input to finish.")
            say(f"Tracker result SHA-256 now (as saved): {result_sha(saved)}")
            say(f"RESULT: save failed at {n} of {len(stories)}; saved before it: created {created}, "
                f"updated {updated}, skipped {skipped}")
            raise SaveFailed() from None

    for n, story in enumerate(stories, 1):
        key, new_sha = story["id"], content_sha(story)
        item = by_key.get(key)
        if item is None:
            tid = f"FT-{data['next']}"
            stamp = now_utc()
            item = {"tracker_id": tid, "source_key": key, "title": story["title"], "description": story["description"],
                    "labels": sorted(story["labels"]), "content_sha256": new_sha, "version": 1,
                    "created_at": stamp, "updated_at": stamp}
            data["items"].append(item)
            data["next"] += 1
            by_key[key] = item
            save_or_report(n, key)
            created += 1
            say(f"{n:>2}. CREATED {key} as {tid} (not in the tracker before)")
        elif item["content_sha256"] == new_sha:
            skipped += 1
            say(f"{n:>2}. SKIPPED {key} ({item['tracker_id']}): already done, content unchanged; nothing written")
        else:
            changed = [f for f in CONTENT_FIELDS
                       if (sorted(story[f]) if f == "labels" else story[f]) != item[f]]
            for f in CONTENT_FIELDS:
                item[f] = sorted(story[f]) if f == "labels" else story[f]
            item["content_sha256"] = new_sha
            item["version"] += 1
            item["updated_at"] = now_utc()
            save_or_report(n, key)
            updated += 1
            say(f"{n:>2}. UPDATED {key} ({item['tracker_id']}) in place: {', '.join(changed) or 'content'} changed; "
                f"version {item['version'] - 1} -> {item['version']}")
        if stop_after is not None and n == stop_after and n < len(stories):
            say("")
            say(f"STOPPED: a simulated timeout after story {n} of {len(stories)} ({key}). Every story up to here is "
                "saved in the tracker; nothing after it was looked at. Run again with the same input to finish.")
            say(f"Tracker result SHA-256 now: {result_sha(data)}")
            say(f"RESULT: stopped after {n} of {len(stories)}; created {created}, updated {updated}, skipped {skipped}")
            held.close()
            return 3
    in_input = {s["id"] for s in stories}
    others = [i for i in data["items"] if i["source_key"] not in in_input]
    say("")
    if others:
        say("In the tracker but not in this input, left as they were: "
            + ", ".join(f"{i['tracker_id']} ({i['source_key']})" for i in others))
    after_file = load_tracker(path)[1]
    after_result = result_sha(data)
    say(f"Tracker file SHA-256 after: {after_file}"
        + (" (the same as before: the file wasn't touched)" if after_file == before_file else ""))
    say(f"Tracker result SHA-256 after: {after_result}"
        + (" (the same as before)" if after_result == before_result else " (changed by this run)"))
    say(f"RESULT: created {created}, updated {updated}, skipped {skipped}, of {len(stories)} {'story' if len(stories) == 1 else 'stories'}; "
        f"tracker result {after_result[:12]}")
    held.close()
    return 0


def cmd_show(name: str) -> int:
    path = tracker_path(name)
    data, file_sha = load_tracker(path)
    say(f"Tracker: {path}, {len(data['items'])} item(s); file SHA-256 {file_sha}; result SHA-256 {result_sha(data)}")
    for i in sorted(data["items"], key=lambda i: int(i["tracker_id"].split("-")[1])
                    if TRACKER_ID.fullmatch(str(i["tracker_id"])) else 0):
        say(f"  {i['tracker_id']}  {i['source_key']}  version {i['version']}  content {str(i['content_sha256'])[:12]}  "
            f"created {i['created_at']}  updated {i['updated_at']}")
    return 0


def cmd_reset(name: str) -> int:
    path = tracker_path(name)
    held = lock(name)
    if path.is_symlink():
        raise CannotRun(f"{path} is a link; remove it by hand")
    if not path.exists():
        say(f"Reset: {path} doesn't exist, nothing to remove; the fake tracker '{name}' is empty.")
        held.close()
        return 0
    try:
        count = f"{len(load_tracker(path)[0]['items'])} item(s)"
    except (CannotRun, Refused):
        count = "it couldn't be read as a tracker"
    path.unlink()
    say(f"Reset: {path} removed ({count}); the fake tracker '{name}' is empty.")
    held.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write stories into a fake tracker, safe to run again.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="create, update or skip each story by its key")
    run.add_argument("input")
    run.add_argument("--stop-after", type=int, metavar="N", help="stop after the Nth story (a simulated timeout)")
    run.add_argument("--tracker", default="main", help="the fake tracker's name (default: main)")
    for name in ("show", "reset"):
        s = sub.add_parser(name)
        s.add_argument("--tracker", default="main")
    args = parser.parse_args(argv)
    say(f"rerun-sync {VERSION} {args.command}, {local_time()}")
    try:
        if not Path(".git").exists() or not Path("participant").is_dir():
            raise CannotRun("run this from the repository root")
        if args.command == "run":
            if args.stop_after is not None and args.stop_after < 1:
                raise CannotRun("--stop-after needs a number of 1 or more")
            return cmd_run(args.input, args.tracker, args.stop_after)
        if args.command == "show":
            return cmd_show(args.tracker)
        return cmd_reset(args.tracker)
    except Refused as error:
        say(f"REFUSED: {error}")
        say("RESULT: refused; nothing written (created 0, updated 0, skipped 0)")
        return 1
    except CannotRun as error:
        say(f"COULDN'T RUN: {error}")
        return 2
    except SaveFailed:
        return 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written")
        return 2
    except Exception as error:   # anything unforeseen: a plain line, not a traceback that could show content
        say(f"COULDN'T RUN: an unexpected {type(error).__name__}; look at the tracker (show) before running again")
        return 2


if __name__ == "__main__":
    sys.exit(main())
