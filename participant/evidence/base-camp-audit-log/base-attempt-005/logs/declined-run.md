# Audit log

Written only by `participant/tools/audit-log.py`; never edited by hand. One entry per line, oldest
first. Each entry's `prev` is the SHA-256 fingerprint of the line before it, so an edited, removed
or reordered entry breaks the chain at that point; the `.latest.json` record beside this file
catches a removed last entry. The format is explained in
`participant/context/audit-log-format.md`. Check this file with:

    .venv/bin/python participant/tools/audit-log.py check <this file>

Entries:

    {"n":1,"time":"2026-12-04T17:29:32Z","action":"read","target":"KAN-7","actor":"Tom Carter via audit-log-demo.py","outcome":"read KAN-7 (status To Do); its text was shown on screen, not put in this log","confirmed":"not needed (read)","refs":{},"prev":"d041aff62605b8093b1c4128dfa1d76b5025c3b456b091827674ac12f2fd63f1"}
    {"n":2,"time":"2026-12-04T17:29:32Z","action":"preview","target":"KAN (new story)","actor":"Tom Carter via audit-log-demo.py","outcome":"showed the payload for a new KAN story with marker label gtq-94a82063; code ed0e772f; nothing sent","confirmed":"waiting for a person","refs":{"payload":"ed0e772f82d3"},"prev":"813a51252f6cbccbf9df801042ed176d5ae1cdf55b1cf417c7f8f01b3d1cf270"}
    {"n":3,"time":"2026-12-04T17:29:58Z","action":"failure","target":"KAN (new story from entry 2)","actor":"Tom Carter via audit-log-demo.py","outcome":"not sent: nothing was typed","confirmed":"no, nothing was typed","refs":{"preview":2,"payload":"ed0e772f82d3"},"prev":"90c85df706ef65ae8adb83ab5328e3e2207faf08c2a6ddfc754ddbd064575ca2"}
