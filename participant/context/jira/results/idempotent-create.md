# Result: stories created by the jira-idempotent-create quest

Written by `participant/tools/idempotent-create.py` 1.0.0. One row per draft id: the stable key. Every later create of that draft id reads this record first and sends nothing.

| Draft id | Key label | Key | Identifier | Project | Site | Created (Jira) | Recorded | Confirmed by | Payload SHA-256 | How |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DR-001 | gtq-key-DR-001 | KAN-16 | 10057 | KAN | <site> (5b11b92558a8) | 12-08-2026 10:55:34 AM (UTC-05:00) | 12-08-2026 10:55:46 AM (UTC-05:00) | Tom Carter typed code e4f155cb 26 s after the preview | `a751637d3abf595eac45f6d01b0395eaf3e14ad41430538b06367232e7a507f6` | found by its key after an interrupted create |
| DR-002 | gtq-key-DR-002 | KAN-17 | 10058 | KAN | <site> (5b11b92558a8) | 12-08-2026 10:59:55 AM (UTC-05:00) | 12-08-2026 10:59:56 AM (UTC-05:00) | Tom Carter typed code 3e6248f4 28 s after the preview | `349ad9db2c8f250c666af9c0f547f4ffd51beab1fc825e7416561e2bb76e7408` | created |
