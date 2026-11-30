# Jira connection check: what it shows, what it doesn't, and how a change is noticed

Decisions by Tom Carter; drafted with Claude (Claude Code), 11-30-2026. The check is
`participant/tools/verify-jira-connection.py`; what it compares against is
`participant/context/jira/expected-access.yaml`.

## The connection

- **Jira:** a free Jira Cloud site Tom created as a sandbox, holding one project, `KAN`, with
  made-up stories. No work or client data. The site's address isn't written anywhere in this
  repository: it is loaded into the terminal for each run and shown as `<site>` in every output.
- **Sign-in:** Tom's own Atlassian account, with a **scoped API token** Tom created with only two
  read scopes, `read:jira-work` and `read:jira-user`, expiring 12-30-2026. The token, the sign-in
  email and the site name are loaded with `read -rs` into Tom's terminal; Claude never sees them,
  and they are never written to a file, a command line, a log or a screenshot.
- **Calls:** only `GET`, through one function that never follows a redirect: one request, not
  signed in, to the site's `_edge/tenant_info` to find its cloud ID, and every other request signed
  in, to Atlassian's API host (`api.atlassian.com/ex/jira/<cloud id>`), which is where scoped tokens
  are accepted. The run's list of requests is the check's own record (every request goes through
  that one function), not an outside observation.

## What the check does not prove

1. **That the token can't write.** No write is attempted (the quest forbids it), and Atlassian
   doesn't report a token's scopes back through the API. That the token holds only two read
   scopes is recorded from when Tom created it, not checked by the run.
2. **What the token may do, from the permissions.** Jira's "my permissions" call answers for the
   **account**, not the token. Tom is the site's admin, so Jira reports all 9 of the permissions
   the connection should not have (create, edit, delete, transition, assign, comment, attach,
   link, administer) as held. The run flags them; the read-only token scope is expected to keep
   them unused, and that is item 1, not shown.
3. **That a hidden project is refused because of a permission.** The out-of-scope project is
   `GTQX`, a key outside the expected set. Jira's free plan doesn't let an admin hide a project
   from an account (Atlassian: project permissions aren't configurable on Free plans,
   https://confluence.atlassian.com/servicedeskcloud/project-permissions-roles-and-issue-level-security-in-free-plans-1097175961.html),
   and this account is the site's admin, so it can see every project there is:
   `GTQX` most likely doesn't exist. Jira answered 404 ("No project could be found with key
   'GTQX'."); Atlassian documents that this call answers 404 both for a project that doesn't exist
   and for one the account may not see (today's run can't show the second case). The run reports
   it as **inaccessible**, never as empty, but it can't show an access removed by an admin.
4. **That a search is trustworthy on its own.** It isn't, and the run shows why: Jira's search for
   `project = GTQX` (a key it couldn't find) answered **200 with 0 issues**, with no warning,
   exactly as an empty project would. A project the account can't see most likely looks the same,
   though this run couldn't show that case. So the check only trusts an empty search for a project
   it has first confirmed is visible. (The comparison in the `--denied` run is an empty *search*
   inside `KAN`, `created < "2000-01-01"`, not an empty project.)
5. **That everything is readable.** It reads one issue (`KAN-4`: key, type, status, and the
   length of its summary). Comments, history, attachments or other projects' issues may need
   other scopes or permissions; later quests check what they read.
6. **That it stays true.** It is a check at one moment. Access can change the next minute; the
   token expires on 12-30-2026, after which a run should stop with "Jira didn't accept the sign-in"
   (if Atlassian answers an expired token with 401; any other refusal also stops it, with Jira's
   status).
7. **Who the person is, or that the token is limited.** The identity is the account ID Jira
   returns (shown shortened), its type, whether it is active, and, when the profile shows it, that
   its email matches the one used to sign in; the display name is present but not printed, since
   it is a personal name. It shows whose token this is, not what the token may do.
8. **That a project key never changes.** An admin can rename a project's key; Jira's project ID
   stays the same. The run prints each visible project's ID next to its key, so a renamed key
   (reported as `KAN` lost and a new key also seen) can be recognised as the same project.

## How a changed permission would be noticed (Tom's answer to the reflection)

Tom: *"Run the verify check every morning and compare the project list."* The morning run is
manual (the stretch goal of running it on a schedule wasn't attempted: a scheduled job would need
the token stored somewhere, which this quest avoids). Each run compares what it finds with
`expected-access.yaml`, not with the previous run:

| Change | What the morning run shows |
|---|---|
| Access to `KAN` lost (project removed, account taken off, permission changed) | `FAIL  every expected project is visible (LOST ACCESS: KAN)`, and the safe read fails |
| A project appears that nobody asked for | `FAIL  no project beyond the expected ones is visible (ALSO SEES: …)`; this happened on the first run, with Jira's sample project `SAM1`, which Tom then deleted |
| The project list comes back short, repeated, or with a page answered for the wrong place | `FAIL  the project list is complete (received N, U different, of Jira's total M)` |
| The token expires or is revoked, or the email is wrong | the run stops (exit 2), for a 401 with "Jira didn't accept the sign-in" |
| A permission is added or taken away | losing the needed permission (`BROWSE_PROJECTS`) in any expected project, or Jira not reporting one, fails the run; any other change shows in the permissions table and in the result section's "N of 9 held by the account" count (and today all 9 "should not have" permissions are already flagged, because the account is the admin) |
| A lost project that a sync only searches | nothing, from the search alone (the `--denied` run shows Jira answering an unfound project's search as empty); which is why the morning run checks the project list first |

The rule for anything built on this connection: **an empty answer is only believed for a project
the same run has just confirmed is visible.**

## Permissions the connection should not have (stretch goal)

Listed in `expected-access.yaml` under `should_not_have`: `CREATE_ISSUES`, `EDIT_ISSUES`,
`DELETE_ISSUES`, `TRANSITION_ISSUES`, `ASSIGN_ISSUES`, `ADD_COMMENTS`, `CREATE_ATTACHMENTS`,
`LINK_ISSUES`, `ADMINISTER_PROJECTS`. Each run asks Jira about each one and flags any the account
holds. On this site the account holds all 9 (it is the admin); with a client, the same list would
be checked for a service account that should have none of them, where a `yes` would be a real
problem to raise.
