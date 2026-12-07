# Sandbox allowlist

The only Jira places `participant/tools/create-jira-story.py` may write to. A row is a site and a project
together: both must match, so a project with the same key on another site is refused. Anything not
listed is refused before any request to Jira. Only Tom Carter edits this file; the tool only reads it.

The site is written as its fingerprint (the first 12 hex characters of the SHA-256 of the site name),
so the name never appears in this repository. To get it, with GTQ_JIRA_SITE loaded:
`.venv/bin/python participant/tools/create-jira-story.py site-fingerprint`

| Site fingerprint | Project |
| --- | --- |
| <paste the site fingerprint here> | KAN |
