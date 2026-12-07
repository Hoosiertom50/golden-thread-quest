#!/usr/bin/env python3
"""Turn a list of stories into one Markdown page per story, so that a run stopped at any point can be
resumed without a half-written page and without redoing finished work.

Part of the base-camp-interruption-recovery quest (notes: participant/context/recovery-notes.md).
Run from the repository root:

    .venv/bin/python participant/tools/story-pages.py run participant/context/rerun/stories.yaml
    .venv/bin/python participant/tools/story-pages.py status
    .venv/bin/python participant/tools/story-pages.py checksum
    .venv/bin/python participant/tools/story-pages.py reset

Everything is written under local-data/story-pages/<name>/ (name "main" unless --out says otherwise),
a folder Git ignores. Nothing outside it is touched: every folder on the way (local-data,
story-pages, <name>, pages) must be a real folder, not a link, or the tool stops before doing anything.

  pages/ST-004.md     one page per story, named by the story's key (its id in the input)
  progress.json       the progress record: which pages are done, with each page's SHA-256, and
                      whether the last run finished
  .lock               held while a run is going, so two runs can't overlap (the hold ends when the
                      process ends, even if it is killed; the empty file stays)

How a page is written: to a temporary file in the same folder (pages/.ST-004.md.tmp), flushed to
disk, then renamed to its final name, and the folder itself is flushed. The rename is the moment the
page becomes real: an interruption leaves either the old complete page or the new complete page
under the final name, never a mixture. The progress record is written the same way, after each page.

For each story, in the input's order:
  - progress says done, and the page on disk matches  -> SKIPPED (done in an earlier run)
  - not recorded with this content, but the page on disk matches
    what it would write now (the run stopped after the
    rename, before the progress record caught up)     -> RECORDED (page already whole and matching)
  - anything else                                     -> WROTE (temporary file, then renamed), with why

A run that starts while progress.json says the last run didn't finish says so first (INTERRUPTED),
says whether the input changed since, and removes any leftover temporary file, which was never under
a final name. The progress record is never deleted to recover; only `reset` empties an output folder,
used by hand (the recording script never resets: it records only into new folders).

--pause-at POINT:N stops the run at an exact point at story N and waits, so a person or the
recording script can kill the process there (kill -9: no clean-up runs). POINT is one of:
  before-write   nothing of story N written yet
  before-rename  story N's temporary file is complete, not yet renamed
  before-record  story N's page is renamed into place, the progress record not yet updated
If story N never reaches that point (for example it is skipped), the run doesn't pause and says so.

Output names stories by key only; it never prints a title, a description, or any text read from the
input or the progress record.
Exit codes: 0 done; 1 refused, no page written; 2 couldn't run; 130 stopped with Ctrl-C.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import time
import unicodedata
from pathlib import Path

import yaml

VERSION = "1.1.0"
ROOT = Path("local-data")
BASE = ROOT / "story-pages"
KEY = re.compile(r"^ST-[0-9]{3}$")
PAGE_NAME = re.compile(r"^(ST-[0-9]{3})\.md$")
TMP_NAME = re.compile(r"^\.(ST-[0-9]{3}\.md|progress\.json)\.tmp$")
SHA_HEX = re.compile(r"^[0-9a-f]{64}$")
TIME_TEXT = re.compile(r"^[0-9]{2}-[0-9]{2}-[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2} [AP]M \(UTC[+-][0-9]{2}:[0-9]{2}\)$")
LABEL = re.compile(r"^[a-z][a-z0-9-]{0,29}$")
OUT_NAME = re.compile(r"^[a-z]{1,20}$")
POINTS = ("before-write", "before-rename", "before-record")
MAX_STORIES = 50
MAX_TITLE = 120
MAX_DESCRIPTION = 1000
MAX_FILE_BYTES = 1_000_000
HIDDEN = ("Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn")


class Refused(Exception):
    """The input or the output folder isn't safe to work with: nothing is written."""


class CannotRun(Exception):
    """Something outside the input stopped the run."""


def say(text: str = "") -> None:
    print(text, flush=True)


def local_time() -> str:
    t = dt.datetime.now().astimezone()
    off = t.strftime("%z")
    return t.strftime("%m-%d-%Y %I:%M:%S %p") + f" (UTC{off[:3]}:{off[3:]})"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plain_line(value, limit: int) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > limit or value != value.strip():
        return False
    return not any(unicodedata.category(ch) in HIDDEN for ch in value)


# ---------------------------------------------------------------- the input

def read_input(path: str) -> tuple[list[dict], str]:
    """The stories, checked as a whole before anything is written. Problems are named by position and
    key, never by echoing the input's text."""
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
        data = yaml.safe_load(raw.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError, ValueError, RecursionError, AttributeError, TypeError):
        raise Refused(f"{path} isn't readable YAML (UTF-8)") from None
    if not isinstance(data, dict) or set(data) != {"stories"} or not isinstance(data["stories"], list):
        raise Refused(f"{path} must hold exactly one key, 'stories', with a list of stories")
    stories = data["stories"]
    if not 1 <= len(stories) <= MAX_STORIES:
        raise Refused(f"{path} must hold 1 to {MAX_STORIES} stories")
    problems, seen = [], {}
    for n, story in enumerate(stories, 1):
        if not isinstance(story, dict) or set(story) != {"id", "title", "description", "labels"}:
            problems.append(f"story {n} must have exactly: id, title, description, labels")
            continue
        key = story["id"]
        if not isinstance(key, str) or not KEY.fullmatch(key):
            problems.append(f"story {n}'s id isn't of the form ST-001 (not shown)")
            continue
        seen.setdefault(key, []).append(n)
        for field in ("title", "description"):
            if isinstance(story[field], str):
                story[field] = unicodedata.normalize("NFC", story[field])
        if not plain_line(story["title"], MAX_TITLE):
            problems.append(f"story {n} ({key}): the title must be one line of 1 to {MAX_TITLE} visible characters")
        if not plain_line(story["description"], MAX_DESCRIPTION):
            problems.append(f"story {n} ({key}): the description must be one line of 1 to {MAX_DESCRIPTION} "
                            "visible characters")
        labels = story["labels"]
        if (not isinstance(labels, list) or not all(isinstance(l, str) and LABEL.fullmatch(l) for l in labels)
                or len(set(labels)) != len(labels)):
            problems.append(f"story {n} ({key}): labels must be a list of different lowercase words")
    for key, places in seen.items():
        if len(places) > 1:
            problems.append(f"the id {key} is used by stories {', '.join(map(str, places))}: each page is named by "
                            "its id, so the later one would overwrite the earlier one")
    if problems:
        raise Refused(f"{path} can't be used, so nothing was written:\n  - " + "\n  - ".join(problems))
    return stories, sha(raw)


def page_text(story: dict) -> bytes:
    """The page for one story. The same story always gives the same bytes (no dates, labels sorted)."""
    labels = ", ".join(sorted(story["labels"])) or "(none)"
    return (f"# {story['id']}: {story['title']}\n\nLabels: {labels}\n\n{story['description']}\n").encode("utf-8")


# ---------------------------------------------------------------- the output folder

def real_dir(path: Path, create: bool) -> bool:
    """True if `path` is a real folder (not a link). Creates it (and flushes its parent) if asked and
    missing. Anything else at that name stops the tool before it does anything."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        if not create:
            return False
        os.mkdir(path)
        flush(path.parent, folder=True)
        st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise CannotRun(f"{path} isn't a real folder (a link or a file is there); look at it by hand")
    return True


def folders(name: str, create: bool) -> tuple[Path, Path, bool, bool]:
    """The output folder and its pages folder, each checked to be a real folder all the way down; and
    whether each exists."""
    if not OUT_NAME.fullmatch(name):
        raise CannotRun("an output name is 1 to 20 lowercase letters")
    out = BASE / name
    found = []
    for p in (ROOT, BASE, out, out / "pages"):
        found.append(real_dir(p, create))
        if not found[-1]:
            break
    found += [False] * (4 - len(found))
    return out, out / "pages", found[2], found[3]


def flush(path: Path, folder: bool = False, fd: int | None = None) -> None:
    """Flush a file or a folder to the disk itself (F_FULLFSYNC on macOS, where plain fsync can stop at
    the drive's cache)."""
    own = fd is None
    if own:
        fd = os.open(path, os.O_RDONLY | (getattr(os, "O_DIRECTORY", 0) if folder else 0))
    try:
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        except (AttributeError, OSError):
            os.fsync(fd)
    finally:
        if own:
            os.close(fd)


def write_whole(path: Path, data: bytes, pause=None) -> None:
    """Write to a temporary file in the same folder, flush it, rename it into place, flush the folder.
    `pause` is called between the flush and the rename (the before-rename point)."""
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with open(fd, "wb") as fh:
        fh.write(data)
        fh.flush()
        flush(tmp, fd=fh.fileno())
    if pause:
        pause()
    os.replace(tmp, path)
    flush(path.parent, folder=True)


def load_progress(out: Path) -> dict:
    p = out / "progress.json"
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return {"state": "none", "done": {}}
    if not stat.S_ISREG(st.st_mode):
        raise CannotRun(f"{p} isn't a plain file (a link or a special file); look at it by hand")
    try:
        data = json.loads(p.read_bytes())
    except (OSError, ValueError, RecursionError):
        raise CannotRun(f"{p} couldn't be read; look at it before running again (it is never deleted to "
                        "recover)") from None
    ok = (isinstance(data, dict)
          and set(data) <= {"state", "done", "started", "finished", "input_sha256"}
          and data.get("state") in ("running", "finished")
          and isinstance(data.get("done"), dict)
          and all(isinstance(k, str) and KEY.fullmatch(k) and isinstance(v, str) and SHA_HEX.fullmatch(v)
                  for k, v in data["done"].items())
          and all(isinstance(data.get(k, ""), str) and (k not in data or TIME_TEXT.fullmatch(data[k]))
                  for k in ("started", "finished"))
          and ("input_sha256" not in data
               or (isinstance(data["input_sha256"], str) and SHA_HEX.fullmatch(data["input_sha256"]))))
    if not ok:
        raise CannotRun(f"{p} isn't in the progress record's format; look at it before running again")
    return data


def save_progress(out: Path, progress: dict) -> None:
    write_whole(out / "progress.json", (json.dumps(progress, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def entries(pages: Path) -> dict[str, os.stat_result]:
    """Everything in the pages folder, by its exact name, without following links."""
    if not pages.is_dir():
        return {}
    return {n: os.lstat(pages / n) for n in os.listdir(pages)}


def page_sha(pages: Path, listed: dict, key: str) -> str | None:
    """The SHA-256 of the page for `key` under its exact final name, if that is a regular file; else None.
    (The exact name is required: on a disk that ignores case, st-001.md is not ST-001.md.)"""
    st = listed.get(f"{key}.md")
    if st is None or not stat.S_ISREG(st.st_mode):
        return None
    return sha((pages / f"{key}.md").read_bytes())


def result_checksum(pages: Path) -> tuple[str, int]:
    """One SHA-256 over every page under a final name (a regular file named ST-nnn.md): its file name and
    its content's SHA-256, sorted. Temporary files, links, progress.json and the lock are left out, so it
    compares only the result."""
    listed = entries(pages)
    names = sorted(n for n, st in listed.items() if PAGE_NAME.fullmatch(n) and stat.S_ISREG(st.st_mode))
    lines = "".join(f"{n} {sha((pages / n).read_bytes())}\n" for n in names)
    return sha(lines.encode("utf-8")), len(names)


def plain_or_missing(p: Path) -> bool:
    """True if `p` is a regular file; False if missing. Anything else (a link, a folder, a pipe) stops the tool,
    so it is never opened."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(st.st_mode):
        raise CannotRun(f"{p} isn't a plain file (a link or a special file); look at it by hand")
    return True


def lock(out: Path):
    plain_or_missing(out / ".lock")
    fd = os.open(out / ".lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o644)
    fh = os.fdopen(fd, "r+")
    for attempt in range(5):         # a moment's grace: `status` takes the lock briefly to test it
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except BlockingIOError:
            time.sleep(0.1)
    fh.close()
    raise Refused("another run is writing to this output; wait for it to finish (one run at a time)")


def run_going(out: Path) -> bool:
    """True if a run holds the lock right now (checked without waiting, and released at once)."""
    p = out / ".lock"
    if not plain_or_missing(p):
        return False
    fh = open(p, "r")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fh, fcntl.LOCK_UN)
        return False
    except BlockingIOError:
        return True
    finally:
        fh.close()


# ---------------------------------------------------------------- commands

def cmd_run(input_path: str, name: str, pause_at: tuple[str, int] | None) -> int:
    stories, input_sha = read_input(input_path)          # before anything is created or locked
    if pause_at and pause_at[1] > len(stories):
        raise CannotRun(f"--pause-at {pause_at[0]}:{pause_at[1]}: the input has only {len(stories)} stories")
    out, pages, _, _ = folders(name, create=True)
    held = lock(out)
    progress = load_progress(out)
    # On a disk that ignores case (the macOS default), renaming onto ST-001.md while st-001.md exists keeps
    # the old spelling, so the page would never be under its exact final name. Stop before writing anything.
    wanted = {f"{s['id']}.md".casefold(): f"{s['id']}.md" for s in stories}
    if any(n.casefold() in wanted and n != wanted[n.casefold()] for n in os.listdir(pages)):
        raise CannotRun(f"{pages} holds a file whose name differs from a page's name only in letter case; "
                        "no page was written. Look at it by hand")
    say(f"Input: {input_path} (SHA-256 {input_sha}), {len(stories)} stories, keys {stories[0]['id']} to "
        f"{stories[-1]['id']}")
    say(f"Output: {pages}/ (one page per story); progress record: {out}/progress.json")

    # How did the last run end? "Done" is counted against this input: a page recorded for an older
    # version of its story isn't done for this one.
    wants = {s["id"]: sha(page_text(s)) for s in stories}
    done_now = sum(1 for k, v in progress["done"].items() if wants.get(k) == v)
    count = (f"{done_now} page(s) done for this input" if done_now == len(progress["done"]) else
             f"{len(progress['done'])} page(s) recorded, {done_now} of them done for this input")
    cut_save = (out / ".progress.json.tmp").exists() or (out / ".progress.json.tmp").is_symlink()
    if progress["state"] == "finished" and cut_save:
        say(f"INTERRUPTED: a run was stopped while saving its progress record (its temporary file is left); the "
            f"saved record says {count}. Resuming from that record.")
    elif progress["state"] == "running":
        say(f"INTERRUPTED: the last run didn't finish: its progress record says {count} and was never marked "
            "finished. Resuming from that record.")
    elif progress["state"] == "finished":
        say(f"The last run finished; its progress record says {count}.")
    else:
        here = sum(1 for n in os.listdir(pages) if PAGE_NAME.fullmatch(n))
        say("No progress record yet: this is the first run in this folder." if not here else
            f"No progress record, but {here} page(s) are already here: each is checked against this input "
            "before it is used.")
    if progress.get("input_sha256") and progress["input_sha256"] != input_sha:
        say("INPUT CHANGED since the last run (its SHA-256 differs): each page is checked against this input, "
            "so changed stories are written again.")
    for folder_path in (out, pages):
        for n in sorted(os.listdir(folder_path)):
            if TMP_NAME.fullmatch(n) and not stat.S_ISDIR(os.lstat(folder_path / n).st_mode):
                say(f"Leftover temporary file {folder_path / n}: never under a final name, so it was never part of "
                    "the result; removed.")
                (folder_path / n).unlink()
    say("")

    progress = {"state": "running", "started": local_time(), "input_sha256": input_sha, "done": progress["done"]}
    save_progress(out, progress)

    def pause(point: str, n: int) -> None:
        if pause_at == (point, n):
            say(f"PAUSED at {point}, story {n} ({stories[n - 1]['id']}); process {os.getpid()} is waiting to be "
                "stopped.")
            while True:
                time.sleep(1)

    wrote = recorded = skipped = 0
    for n, story in enumerate(stories, 1):
        key = story["id"]
        path = pages / f"{key}.md"
        want = page_text(story)
        want_sha = sha(want)
        listed = entries(pages)
        on_disk = page_sha(pages, listed, key)
        was = progress["done"].get(key)
        if was == want_sha and on_disk == want_sha:
            skipped += 1
            say(f"{n:>2}. SKIPPED {key}: done in an earlier run (recorded, and the page on disk matches)")
            continue
        if on_disk == want_sha:
            pause("before-record", n)
            progress["done"][key] = want_sha
            save_progress(out, progress)
            recorded += 1
            say(f"{n:>2}. RECORDED {key}: the page was already whole and matching (most likely an earlier run "
                "stopped after renaming it, before recording it); recorded as done, not written again")
            continue
        pause("before-write", n)
        if on_disk is None:
            why = "recorded, but missing on disk" if was else "no page under its final name yet"
        elif was and was != want_sha:
            why = "this input changed the story"
        else:
            why = "the page on disk doesn't match what this input gives"
        write_whole(path, want, pause=lambda: pause("before-rename", n))
        pause("before-record", n)
        progress["done"][key] = want_sha
        save_progress(out, progress)
        wrote += 1
        say(f"{n:>2}. WROTE {key} ({why}): temporary file, then renamed into place; progress recorded")

    progress.update(state="finished", finished=local_time())
    save_progress(out, progress)
    in_input = {s["id"] for s in stories}
    extra = sorted(m.group(1) for n, st in entries(pages).items()
                   if (m := PAGE_NAME.fullmatch(n)) and m.group(1) not in in_input)
    other = sorted(n for n in entries(pages) if not PAGE_NAME.fullmatch(n))
    checksum, count = result_checksum(pages)
    say("")
    if extra:
        say(f"Pages not in this input, left as they were (so this result includes them): {', '.join(extra)}")
    if other:
        say(f"{len(other)} other item(s) in the pages folder, not pages and not in the result (not shown)")
    if pause_at:        # a pause never returns, so getting here means it never happened
        say(f"Note: --pause-at {pause_at[0]}:{pause_at[1]} never paused: story {pause_at[1]} never reached that point.")
    say(f"Result checksum (SHA-256 of every page's name and content): {checksum} ({count} page(s))")
    say(f"RESULT: wrote {wrote}, recorded {recorded}, skipped {skipped}, of {len(stories)} stories; "
        f"run finished; result {checksum[:12]}")
    held.close()
    return 0


def cmd_status(name: str) -> int:
    """What is on disk now, checked against the progress record. Reads only."""
    out, pages, out_exists, _ = folders(name, create=False)
    if not out_exists:
        say(f"Output: {out}/ doesn't exist yet: nothing has run in this folder.")
        return 0
    progress = load_progress(out)
    say(f"Output: {pages}/")
    listed = entries(pages)
    if not listed:
        say("  (no files)")
    for n in sorted(listed):
        st = listed[n]
        m = PAGE_NAME.fullmatch(n)
        if TMP_NAME.fullmatch(n):
            say(f"  {n:<16} {st.st_size:>4} bytes  TEMPORARY: not under a final name, not part of the result")
        elif not m or not stat.S_ISREG(st.st_mode):
            say("  (not shown)        NOT A PAGE (a link, a folder or another name): not part of the result")
        else:
            got = sha((pages / n).read_bytes())
            rec = progress["done"].get(m.group(1))
            state = ("recorded done, matches" if rec == got else
                     "doesn't match the progress record (the record may be behind, or the page was changed)" if rec
                     else "whole page, not recorded yet")
            say(f"  {n:<16} {st.st_size:>4} bytes  SHA-256 {got[:12]}  {state}")
    for n in sorted(os.listdir(out)):
        if TMP_NAME.fullmatch(n):
            say(f"  {out / n}: TEMPORARY file, never under a final name")
    going = run_going(out)
    note = (" (a run is going now)" if going else
            " (the last run didn't finish)" if progress["state"] == "running" else "")
    say(f"Progress record: {out}/progress.json: state {progress['state']}, {len(progress['done'])} page(s) "
        f"recorded done{note}")
    checksum, count = result_checksum(pages)
    say(f"Result checksum now: {checksum} ({count} page(s))")
    return 0


def cmd_checksum(name: str) -> int:
    _, pages, _, _ = folders(name, create=False)
    checksum, count = result_checksum(pages)
    say(f"Result checksum of {pages}: {checksum} ({count} page(s))")
    return 0


def cmd_reset(name: str) -> int:
    out, pages, out_exists, pages_exist = folders(name, create=False)
    if not out_exists:
        say(f"Reset: {out}/ doesn't exist; nothing to remove.")
        return 0
    held = lock(out)
    # Check everything first, then remove: either all of it goes, or nothing does.
    listed = entries(pages)
    for n, st in listed.items():
        if stat.S_ISDIR(st.st_mode) or not (PAGE_NAME.fullmatch(n) or TMP_NAME.fullmatch(n)):
            raise CannotRun(f"{pages} holds something that isn't a page or a temporary page (not shown); "
                            "nothing was removed. Look at it by hand")
    own = [n for n in os.listdir(out) if n == "progress.json" or TMP_NAME.fullmatch(n)]
    for n in own:
        if stat.S_ISDIR(os.lstat(out / n).st_mode):
            raise CannotRun(f"{out} holds a folder named like its own files; nothing was removed")
    removed = 0
    for n in sorted(own, key=lambda n: n != "progress.json"):    # the progress record first
        (out / n).unlink()
        removed += 1
    for n in sorted(listed):
        (pages / n).unlink()
        removed += 1
    if pages_exist:
        pages.rmdir()
    flush(out, folder=True)
    say(f"Reset: {out}/: progress record and pages removed ({removed} file(s)); the next run starts from nothing.")
    held.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One Markdown page per story; safe to stop and resume.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("input")
    run.add_argument("--out", default="main")
    run.add_argument("--pause-at", metavar="POINT:N", help=f"wait at POINT ({', '.join(POINTS)}) of story N")
    for name in ("status", "checksum", "reset"):
        s = sub.add_parser(name)
        s.add_argument("--out", default="main")
    args = parser.parse_args(argv)
    try:
        say(f"story-pages {VERSION} {args.command}, {local_time()}")
        if not Path(".git").exists() or not Path("participant").is_dir():
            raise CannotRun("run this from the repository root")
        if args.command == "run":
            pause_at = None
            if args.pause_at:
                point, _, n = args.pause_at.partition(":")
                if point not in POINTS or not (n.isascii() and n.isdigit()) or int(n) < 1:
                    raise CannotRun(f"--pause-at takes POINT:N, POINT one of {', '.join(POINTS)}")
                pause_at = (point, int(n))
            return cmd_run(args.input, args.out, pause_at)
        return {"status": cmd_status, "checksum": cmd_checksum, "reset": cmd_reset}[args.command](args.out)
    except BrokenPipeError:      # the output was closed early (for example piped into head): stop quietly
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 2
    except Refused as error:
        say(f"REFUSED: {error}")
        say("RESULT: refused; nothing written (wrote 0, recorded 0, skipped 0)")
        return 1
    except CannotRun as error:
        say(f"COULDN'T RUN: {error}")
        return 2
    except OSError:
        say("COULDN'T RUN: a file or folder couldn't be read or written")
        return 2
    except KeyboardInterrupt:
        say("STOPPED: interrupted from the keyboard; the next run resumes from the progress record")
        return 130
    except Exception as error:   # anything unforeseen: a plain line, not a traceback that could show content
        say(f"COULDN'T RUN: an unexpected {type(error).__name__}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
