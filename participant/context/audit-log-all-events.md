# Audit log

Written only by `participant/tools/audit-log.py`; never edited by hand. One entry per line, oldest
first. Each entry's `prev` is the SHA-256 fingerprint of the line before it, so an edited, removed
or reordered entry breaks the chain at that point; the `.latest.json` record beside this file
catches a removed last entry. The format is explained in
`participant/context/audit-log-format.md`. Check this file with:

    .venv/bin/python participant/tools/audit-log.py check <this file>

Entries:

    {"n":1,"time":"2026-12-04T17:27:46Z","action":"read","target":"KAN-7","actor":"Tom Carter via audit-log-demo.py","outcome":"read KAN-7 (status To Do); its text was shown on screen, not put in this log","confirmed":"not needed (read)","refs":{},"prev":"d041aff62605b8093b1c4128dfa1d76b5025c3b456b091827674ac12f2fd63f1"}
    {"n":2,"time":"2026-12-04T17:27:46Z","action":"preview","target":"KAN (new story)","actor":"Tom Carter via audit-log-demo.py","outcome":"showed the payload for a new KAN story with marker label gtq-94a82063; code ed0e772f; nothing sent","confirmed":"waiting for a person","refs":{"payload":"ed0e772f82d3"},"prev":"7bbb678fc6d9477681fb5b725457702a459bb2910ed3f60c3f6c8af089ba093c"}
    {"n":3,"time":"2026-12-04T17:28:13Z","action":"write","target":"KAN-8","actor":"Tom Carter via audit-log-demo.py","outcome":"created KAN-8 (id 10008) from the payload previewed in entry 2","confirmed":"yes, Tom Carter typed code ed0e772f 27 s after the preview","refs":{"preview":2,"payload":"ed0e772f82d3"},"prev":"457ba2f02dd603639b0a45f22b9eb7bdab2afcd78010df2c7c111626766dd32d"}
    {"n":4,"time":"2026-12-04T17:28:13Z","action":"preview","target":"KAN (new story)","actor":"Tom Carter via audit-log-demo.py","outcome":"showed the payload for a new KAN story with marker label gtq-326b7692; code df42bded; nothing sent","confirmed":"waiting for a person","refs":{"payload":"df42bded4472"},"prev":"0f729002d417ed7654cdd1bf5fe647b9adb2a2634b035fe0eee3ec70cc592e2c"}
    {"n":5,"time":"2026-12-04T17:29:31Z","action":"failure","target":"KAN (new story from entry 4)","actor":"Tom Carter via audit-log-demo.py","outcome":"create outcome unknown: no answer within 2 s (timeout); nothing retried","confirmed":"yes, Tom Carter typed code df42bded 76 s after the preview","refs":{"preview":4,"payload":"df42bded4472"},"prev":"f80879af9a12b521b074c96f1c46fe0b3f71f80d605e4fc365ee9256e3bf57fd"}
    {"n":6,"time":"2026-12-04T17:29:31Z","action":"recovery","target":"KAN-9","actor":"Tom Carter via audit-log-demo.py","outcome":"found KAN-9 by marker label gtq-326b7692; read back matches the payload previewed in entry 4; key recorded; not created again","confirmed":"not needed (no new write)","refs":{"failure":5,"preview":4,"payload":"df42bded4472"},"prev":"073f5bdcbd37ebba6ff5b35ace67e43b56fda8ff17d4c1ff71cbfa2539365daa"}
