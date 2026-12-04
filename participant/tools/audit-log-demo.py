#!/usr/bin/env python3
"""Runs a simulated Jira workflow that produces all five audit-log event kinds.

Part of the base-camp-audit-log quest. Standard library only. Run from the repository root, at a
terminal (the confirmation codes must be typed by a person):

    .venv/bin/python participant/tools/audit-log-demo.py

Nothing real is touched. The "Jira" is a small fake started inside this run on 127.0.0.1 with a
port the system picks; it holds one made-up story (KAN-7) and forgets everything when the run
ends. No credential is used or needed. The demo writes a new log; it will not add to an existing one.
The run (an agent may run it, but only a person may confirm a send):

  1. read      reads story KAN-7 (its text is shown on screen, never put in the audit log)
  2. preview   shows the payload for a new story and an 8-character code; sends nothing
  3. write     after the person types that code, creates the story (the fake answers KAN-8)
  4. preview   shows a second new story and its code
  5. failure   after the person types that code, sends it; the fake creates the story but does not
               answer within 2 seconds, so the outcome is unknown
  6. recovery  searches for the story's marker label instead of sending it again, finds KAN-9,
               reads it back, checks it matches the preview, and records the key

Each step adds one entry to participant/context/audit-log-all-events.md through audit-log.py.
The log gets targets by key, fingerprints and reasons, never a story's text or a credential.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import importlib.util
import json
import os
import contextlib
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "1.3.0"
LOG = Path("participant/context/audit-log-all-events.md")
PROJECT = "KAN"
CLIENT_TIMEOUT = 2.0   # seconds the tool waits for Jira's answer
SLOW_ANSWER = 3.5      # seconds the fake waits, after creating, before answering the slow create

spec = importlib.util.spec_from_file_location("audit_log", Path(__file__).with_name("audit-log.py"))
audit_log = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_log)

# Made-up stories for the fake. Their text is "private record content": shown on screen, never logged.
EXISTING = {
    "KAN-7": {"summary": "Guests can change their meal choice until the RSVP deadline",
              "description": "Made-up story for the audit-log demo. Pretend this text is private.",
              "status": "To Do", "issuetype": "Story", "labels": []},
}
NEW_STORIES = [
    {"summary": "Show the RSVP deadline on the guest's reply page",
     "description": "Made-up story for the audit-log demo: the deadline appears above the reply buttons."},
    {"summary": "Email the couple when a guest changes their meal choice",
     "description": "Made-up story for the audit-log demo: one email per change, no more than one an hour."},
]


class FakeJira(http.server.ThreadingHTTPServer):
    """Enough of Jira's REST API for this run: read an issue, create one, search by label."""
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.issues = {key: dict(value) for key, value in EXISTING.items()}
        self.next_number = 8
        self.slow_creates = 0          # how many of the next creates answer too late
        self.requests: list[str] = []  # method and path of every request, for the summary
        self.lock = threading.Lock()


class Handler(http.server.BaseHTTPRequestHandler):
    server: FakeJira

    def log_message(self, *args) -> None:  # keep the terminal clean
        pass

    def reply(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the tool stopped waiting; the work was done anyway

    def do_GET(self) -> None:
        url = urllib.parse.urlsplit(self.path)
        self.server.requests.append(f"GET {url.path}")
        if url.path.startswith("/rest/api/3/issue/"):
            key = url.path.rsplit("/", 1)[1]
            with self.server.lock:
                issue = self.server.issues.get(key)
            if issue is None:
                return self.reply(404, {"errorMessages": ["Issue does not exist or you do not have permission to see it."]})
            return self.reply(200, {"key": key, "id": str(10000 + int(key.split("-")[1])), "fields": {
                "summary": issue["summary"], "description": issue["description"], "labels": issue["labels"],
                "status": {"name": issue["status"]}, "issuetype": {"name": issue["issuetype"]},
                "project": {"key": key.split("-")[0]}}})
        if url.path == "/rest/api/3/search/jql":
            jql = urllib.parse.parse_qs(url.query).get("jql", [""])[0]
            label = jql.removeprefix('labels = "').removesuffix('"')
            with self.server.lock:
                found = [{"key": k, "id": str(10000 + int(k.split("-")[1]))}
                         for k, v in self.server.issues.items() if label in v["labels"]]
            return self.reply(200, {"issues": found, "isLast": True})
        self.reply(404, {"errorMessages": ["Not found"]})

    def do_POST(self) -> None:
        self.server.requests.append(f"POST {self.path}")
        if self.path != "/rest/api/3/issue":
            return self.reply(404, {"errorMessages": ["Not found"]})
        length = int(self.headers.get("Content-Length", "0"))
        fields = json.loads(self.rfile.read(length))["fields"]
        with self.server.lock:
            key = f"{fields['project']['key']}-{self.server.next_number}"
            self.server.next_number += 1
            self.server.issues[key] = {"summary": fields["summary"], "description": fields["description"],
                                       "labels": list(fields["labels"]), "status": "To Do",
                                       "issuetype": fields["issuetype"]["name"]}
            slow = self.server.slow_creates > 0
            if slow:
                self.server.slow_creates -= 1
        if slow:
            time.sleep(SLOW_ANSWER)  # the story exists now; the answer just arrives too late
        self.reply(201, {"key": key, "id": str(10000 + int(key.split("-")[1]))})


class Jira:
    """The tool's side: plain HTTP calls to the fake, as they would go to a real Jira."""

    def __init__(self, base: str) -> None:
        self.base = base
        # No proxy, whatever the environment says: the fake Jira is on this machine, and nothing
        # the demo sends should leave it.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers={"Content-Type": "application/json", "Accept": "application/json"})
        with self.opener.open(request, timeout=CLIENT_TIMEOUT) as answer:
            return json.loads(answer.read())


def payload_for(story: dict) -> tuple[dict, str]:
    """The create payload and its fingerprint. The marker label comes from the fingerprint of
    everything else, so a later run can find this exact story without creating it twice."""
    fields = {"project": {"key": PROJECT}, "issuetype": {"name": "Story"},
              "summary": story["summary"], "description": story["description"]}
    marker = "gtq-" + hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()[:8]
    fields["labels"] = [marker]
    payload = {"fields": fields}
    return payload, hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def reason(error: BaseException) -> str:
    """Why a call failed, from its kind and status only: never Jira's answer body, which can
    repeat what was sent."""
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code} from Jira"
    if isinstance(error, (TimeoutError, socket.timeout)) or "timed out" in str(error):
        return f"no answer within {CLIENT_TIMEOUT:g} s (timeout)"
    if isinstance(error, urllib.error.URLError):
        return f"could not reach Jira ({type(error.reason).__name__})"
    return f"unexpected {type(error).__name__}"


class Stopped(Exception):
    """The terminal was closed (SIGHUP) or the run was told to stop (SIGTERM)."""


STOP_SIGNALS = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)


@contextlib.contextmanager
def ctrl_c_waits():
    """Ctrl-C, closing the terminal or a stop signal inside this block takes effect only when it
    ends: a send and its log entry happen together or not at all. (The send itself gives up after
    CLIENT_TIMEOUT seconds.) Only a forced kill (kill -9) or a power cut can come between them."""
    pressed: list[int] = []
    previous = {sig: signal.signal(sig, lambda number, _: pressed.append(number)) for sig in STOP_SIGNALS}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    if signal.SIGINT in pressed:
        raise KeyboardInterrupt
    if pressed:
        raise Stopped(signal.Signals(pressed[0]).name)


class Run:
    def __init__(self, log: Path, jira: Jira, server: FakeJira) -> None:
        self.log, self.jira, self.server = log, jira, server
        self.who = audit_log.actor("audit-log-demo.py")
        self.unlogged = False  # set when a send happened but its entry could not be written
        self.step = None  # the step under way (read, preview, recovery) until its entry is written

    def entries(self) -> object:
        latest = audit_log.read_latest(self.log)
        return latest.get("entries") if isinstance(latest, dict) else None

    def note(self, action: str, target: str, outcome: str, confirmed: str, refs: dict | None = None) -> int:
        before = self.entries()
        try:
            number = audit_log.append(self.log, action, target, self.who, outcome, confirmed, refs)
        except BaseException:
            # append keeps an entry whose record was written (a Ctrl-C right after it still stops the
            # run); only an entry the record does not show is missing from the log.
            if self.entries() != before:
                self.step = None
            raise
        self.step = None
        try:
            print(f"   [log entry {number}: {action}] {audit_log.printable(outcome)}")
        except OSError:
            pass  # the terminal went away (closed window): the entry is written, which is what counts
        return number

    def read(self, key: str) -> None:
        self.step = "read"
        print(f"\n== Read {key}")
        try:
            issue = self.jira.call("GET", f"/rest/api/3/issue/{key}")
        except (urllib.error.URLError, OSError) as e:
            self.note("failure", key, f"read failed: {reason(e)}", "not needed (read)")
            raise SystemExit(1)
        fields = issue["fields"]
        print(f"   {key} [{audit_log.printable(fields['status']['name'], 40)}]: {audit_log.printable(fields['summary'])}")
        self.note("read", key, f"read {key} (status {fields['status']['name']}); its text was shown on screen, "
                  f"not put in this log", "not needed (read)")

    def preview(self, story: dict) -> tuple[dict, str, int, float]:
        self.step = "preview"
        payload, fingerprint = payload_for(story)
        print("\n== Preview: this is exactly what would be sent (nothing is sent yet)")
        print(f"   POST /rest/api/3/issue to project {PROJECT}")
        for line in json.dumps(payload, indent=2).splitlines():
            print("   " + line)
        print(f"   confirmation code: {fingerprint[:8]}")
        number = self.note("preview", f"{PROJECT} (new story)",
                           f"showed the payload for a new {PROJECT} story with marker label "
                           f"{payload['fields']['labels'][0]}; code {fingerprint[:8]}; nothing sent",
                           "waiting for a person", {"payload": fingerprint[:12]})
        return payload, fingerprint, number, time.monotonic()

    def confirm(self, fingerprint: str) -> str | None:
        """None if the person typed the code shown; otherwise why not (for the log)."""
        if os.environ.get("CLAUDECODE"):
            print("   STOPPED: an agent is running this, and only a person may confirm a send")
            return "no, an agent was running this; only a person may confirm"
        if not sys.stdin.isatty():
            print("   STOPPED: the code must be typed by a person at a terminal, not piped in")
            return "no, the answer was piped in, not typed"
        try:
            typed = input("   Type the code to send it, or press Enter to stop: ").strip()
        except EOFError:
            print()
            return "no, input ended before a code was typed"
        except KeyboardInterrupt:
            print()
            return "no, stopped (Ctrl-C) before a code was typed"
        except Stopped as e:
            try:
                print()
            except OSError:
                pass  # the terminal is gone (SIGHUP)
            return f"no, stopped ({e}) before a code was typed"
        if not sys.stdout.isatty():
            print()  # output saved to a file doesn't get the typed line's line break; end the line here
        if typed == fingerprint[:8]:
            return None
        return "no, nothing was typed" if not typed else "no, the code typed was not the one shown"

    def write(self, payload: dict, fingerprint: str, preview: int, shown_at: float,
              slow: bool) -> tuple[str | None, int]:
        """Sends the previewed story once the person types its code. Returns the new key (None if
        the outcome is unknown) and the number of the log entry that records what happened."""
        refs = {"preview": preview, "payload": fingerprint[:12]}
        target = f"{PROJECT} (new story from entry {preview})"
        refusal = self.confirm(fingerprint)
        if refusal:
            self.note("failure", target, "not sent: " + refusal.removeprefix("no, "), refusal, refs)
            raise SystemExit(1)
        waited = round(time.monotonic() - shown_at)
        confirmed = f"yes, {audit_log.person()} typed code {fingerprint[:8]} {waited} s after the preview"
        # Before anything is sent, make sure the log will take whichever entry the send ends in:
        # a story must never be created without its entry.
        audit_log.append(self.log, "write", f"{PROJECT}-9999999", self.who, "created (check only)", confirmed, refs,
                         dry_run=True)
        audit_log.append(self.log, "failure", target, self.who, "create outcome unknown (check only)", confirmed,
                         refs, dry_run=True)
        self.server.slow_creates = 1 if slow else 0
        marker = payload["fields"]["labels"][0]
        with ctrl_c_waits():
            try:
                created = self.jira.call("POST", "/rest/api/3/issue", payload)
                key, issue_id = str(created["key"]), str(created["id"])
            except Exception as e:  # any failure after sending leaves the outcome unknown
                try:
                    return None, self.note("failure", target, f"create outcome unknown: {reason(e)}; nothing retried",
                                           confirmed, refs)
                except BaseException:
                    self.unlogged = True
                    print(f"   WARNING: a send's outcome is unknown and its log entry could not be written. "
                          f"Search Jira for marker label {marker} and record what you find by hand "
                          f"before doing anything else.")
                    raise
            try:
                number = self.note("write", key, f"created {key} (id {issue_id}) from the payload previewed in "
                                   f"entry {preview}", confirmed, refs)
            except BaseException:
                self.unlogged = True
                print(f"   WARNING: Jira created {audit_log.printable(key, 20)}, but its log entry could not be "
                      f"written. Record it by hand before doing anything else.")
                raise
        return key, number

    def recover(self, payload: dict, fingerprint: str, preview: int, failure: int) -> bool:
        """Finds out whether the send recorded in entry `failure` created the story, without sending
        it again. True only if exactly one story carries its marker and it reads back as sent."""
        self.step = "recovery"
        marker = payload["fields"]["labels"][0]
        refs = {"failure": failure, "preview": preview, "payload": fingerprint[:12]}
        print(f"\n== Recovery: did the story get created? Searching for its marker label {marker}")
        query = urllib.parse.urlencode({"jql": f'labels = "{marker}"', "fields": "summary"})
        try:
            found = self.jira.call("GET", f"/rest/api/3/search/jql?{query}")["issues"]
            if len(found) != 1:
                self.note("recovery", f"{PROJECT} (new story from entry {preview})",
                          f"searched for marker label {marker}: {len(found)} found; not created again, "
                          f"a person decides what next", "not needed (no new write)", refs)
                return False
            key = found[0]["key"]
            fields = self.jira.call("GET", f"/rest/api/3/issue/{key}")["fields"]
        except (urllib.error.URLError, OSError) as e:
            self.note("failure", f"{PROJECT} (marker label {marker})",
                      f"recovery check for entry {failure} failed: {reason(e)}; nothing sent again; "
                      f"a person decides what next", "not needed (read)", {"failure": failure})
            return False
        sent = payload["fields"]
        same = (fields["summary"] == sent["summary"] and fields["description"] == sent["description"]
                and fields["labels"] == sent["labels"] and fields["issuetype"]["name"] == sent["issuetype"]["name"]
                and fields["project"]["key"] == sent["project"]["key"])
        print(f"   found {audit_log.printable(key, 20)}; read back {'matches' if same else 'DOES NOT match'} the preview")
        self.note("recovery", key,
                  f"found {key} by marker label {marker}; read back {'matches' if same else 'does NOT match'} "
                  f"the payload previewed in entry {preview}; key recorded; not created again",
                  "not needed (no new write)", refs)
        return same


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run a simulated Jira workflow that writes all five audit-log event kinds.")
    ap.add_argument("--log", type=Path, default=LOG, help=f"the new audit log to write (default {LOG})")
    ap.add_argument("--version", action="version", version=f"audit-log-demo.py {VERSION}")
    args = ap.parse_args(argv)
    if args.log == LOG and not LOG.parent.is_dir():
        print("STOPPED: run this from the repository root (participant/context was not found here).")
        return 2
    if args.log.exists() or audit_log.latest_path(args.log).exists():
        # The fake Jira starts empty each run, so a second run would hand out the same keys again.
        print(f"STOPPED: {audit_log.shown(args.log)} already exists. This demo writes a new sample log; "
              f"it does not add a second run to one.")
        return 2
    if not args.log.parent.is_dir():
        print(f"STOPPED: the folder for {args.log.name} does not exist (this demo does not create folders).")
        return 2
    server = FakeJira()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    # The server's threads start with Ctrl-C and stop signals blocked, so only the main thread
    # receives them and the log tool's "signals wait" window holds.
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, set(STOP_SIGNALS))
    try:
        thread.start()
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    run = None

    def stop_signal(number: int, _frame: object) -> None:
        raise Stopped(signal.Signals(number).name)

    # Closing the terminal or a stop signal anywhere in the run ends it with a STOPPED message, as
    # Ctrl-C does (during a send, ctrl_c_waits holds them until the send's entry is written).
    stop_handlers = {sig: signal.signal(sig, stop_signal) for sig in (signal.SIGHUP, signal.SIGTERM)}

    def so_far() -> str:
        if run is not None and run.unlogged:
            return "A send is NOT in the log: see the WARNING above."
        if run is not None and run.step is not None:
            return (f"The {run.step} step that was under way is NOT in the log (its entry was not written); "
                    f"the log holds the steps before it.")
        return "The log holds everything done so far."

    try:
        run = Run(args.log, Jira(f"http://127.0.0.1:{server.server_address[1]}"), server)
        print(f"audit-log-demo.py {VERSION}: fake Jira on 127.0.0.1 (made-up data, no credential); "
              f"log: {audit_log.shown(args.log)}")
        run.read("KAN-7")
        settled = True
        for number, story in enumerate(NEW_STORIES):
            payload, fingerprint, preview, shown_at = run.preview(story)
            key, entry = run.write(payload, fingerprint, preview, shown_at, slow=number == 1)
            if key is None:
                settled = run.recover(payload, fingerprint, preview, entry) and settled
        print("\nRequests the fake Jira received, in order:")
        for request in server.requests:
            print(f"   {request.split('?')[0]}")
        if not settled:
            print("\nRUN NOT SETTLED: a send's outcome is still unknown or did not match; see the log.")
            return 1
        print(f"\nRUN COMPLETE. Check the log with: .venv/bin/python participant/tools/audit-log.py check "
              f"{audit_log.shown(args.log)}")
        return 0
    except audit_log.Refused as e:
        print(f"\nSTOPPED: the log refused an entry, so nothing more was sent: {audit_log.printable(e)}")
        if run is not None and (run.unlogged or run.step is not None):
            print(so_far())
        return 1
    except KeyboardInterrupt:
        print(f"\nSTOPPED (Ctrl-C). {so_far()}")
        return 130
    except Stopped as e:
        print(f"\nSTOPPED ({e}). {so_far()}")
        return 1
    except Exception as e:  # never a traceback: it would print file paths
        print(f"\nSTOPPED: unexpected {type(e).__name__}. {so_far()}")
        return 1
    finally:
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl-C can't interrupt the shutdown
        for sig, handler in stop_handlers.items():
            signal.signal(sig, signal.SIG_IGN)
        server.shutdown()
        server.server_close()
        signal.signal(signal.SIGINT, previous)
        for sig, handler in stop_handlers.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    sys.exit(main())
