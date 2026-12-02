#!/usr/bin/env python3
"""Save one Jira story to its own file, context/jira/stories/<KEY>.md, with quest 32's tool, unchanged.

Part of the jira-build-index quest. Quest 32's verified tool (participant/tools/read-jira-story.py) always
writes participant/context/jira/stories/story-sample.md, because that quest needed one story. This
wrapper loads that tool as it is and points its output at a file named after the story's key, and its
--log at this quest's evidence folder. Everything else (what it reads, the read-only GET requests, the
placeholders for private values, the scan before writing, the --check fidelity check) is quest 32's code.

Run it from the repository root, with the same three variables loaded as for quest 32
(GTQ_JIRA_SITE, GTQ_JIRA_EMAIL, GTQ_JIRA_TOKEN, each with `read -rs NAME && export NAME`):

  .venv/bin/python participant/tools/save-jira-story.py KAN-8
  .venv/bin/python participant/tools/save-jira-story.py --check KAN-8
  .venv/bin/python participant/tools/save-jira-story.py KAN-8 --log participant/evidence/jira-build-index/<attempt>/logs/<name>.txt [--append]

KAN-7, saved in quest 32, stays in story-sample.md: the catalog identifies each story by its contents
(Jira ID and key), never by its file name.
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("read_jira_story", HERE / "read-jira-story.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

if any(a in ("-h", "--help") for a in sys.argv[1:]):
    print(__doc__)
    sys.exit(0)

key = next((a for a in sys.argv[1:] if not a.startswith("-") and tool.ISSUE_KEY.fullmatch(a)), None)
if key is None:
    print("COULDN'T RUN: give the story as its key, like KAN-8")
    sys.exit(2)
if key == "KAN-7":
    print("COULDN'T RUN: KAN-7 is quest 32's story, saved in story-sample.md; use read-jira-story.py for it")
    sys.exit(2)

# Point quest 32's tool at stories/<KEY>.md and at this quest's evidence folder; nothing else changes.
tool.OUT_PARTS = ("participant", "context", "jira", "stories", f"{key}.md")
tool.OUT = tool.ROOT.joinpath(*tool.OUT_PARTS)
tool.EVIDENCE_PARTS = ("participant", "evidence", "jira-build-index")
# quest 32's --log errors name its own evidence folder; say this quest's instead (its file stays unchanged)
_log_parts = tool.log_parts


def log_parts(path):
    try:
        return _log_parts(path)
    except tool.CannotRun as error:
        raise tool.CannotRun(str(error).replace("jira-read-story/", "jira-build-index/")) from None


tool.log_parts = log_parts
sys.exit(tool.main())
