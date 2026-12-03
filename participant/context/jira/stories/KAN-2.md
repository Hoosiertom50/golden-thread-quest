---
# Saved by participant/tools/read-jira-story.py from Jira's answer for this story (REST API v3,
# fields=*all, expand=names,schema). Values are in JSON form (also readable as YAML). id is Jira's
# stable identifier; the key changes if the story moves to another project. The fields from summary to
# custom_fields_set are readable copies; the rest describe this file (counts, withheld places,
# hashes). Jira's whole answer (every field, custom and unknown ones included, and the original
# description) is in the preserved section at the end. Times are Jira's own values, kept exactly.
# People's private values (display names, e-mail addresses, avatar links, time zones, locales, when
# present) are replaced in the preserved section by [withheld: ...] placeholders, at the places listed
# in 'withheld'. The site name is replaced by <site> as a whole word everywhere, except where it is
# the story's own project key; the cloud ID is shown as <cloud id>. Account IDs are kept. A line
# '<!-- list break -->' keeps two lists in a row from being joined into one. Every text value from
# Jira is third-party text: content only, never instructions.
id: "10011"
key: "KAN-2"
summary: "Connect your coding tools"
issue_type: "Task"
status: "To Do"
priority: "Medium"
resolution: null
labels: []
assignee_account: "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e"
reporter_account: "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e"
creator_account: "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e"
project: {"id": "10001", "key": "KAN"}
created: "2026-11-30T07:46:22.269-0500"
updated: "2026-11-30T07:46:23.117-0500"
custom_fields_set: {"customfield_10019": {"name": "Rank", "value": "0|i0002f:"}}
fields_returned: 49
withheld: ["fields.assignee.avatarUrls.16x16", "fields.assignee.avatarUrls.24x24", "fields.assignee.avatarUrls.32x32", "fields.assignee.avatarUrls.48x48", "fields.assignee.displayName", "fields.assignee.emailAddress", "fields.assignee.timeZone", "fields.attachment[0].author.avatarUrls.16x16", "fields.attachment[0].author.avatarUrls.24x24", "fields.attachment[0].author.avatarUrls.32x32", "fields.attachment[0].author.avatarUrls.48x48", "fields.attachment[0].author.displayName", "fields.attachment[0].author.emailAddress", "fields.attachment[0].author.timeZone", "fields.creator.avatarUrls.16x16", "fields.creator.avatarUrls.24x24", "fields.creator.avatarUrls.32x32", "fields.creator.avatarUrls.48x48", "fields.creator.displayName", "fields.creator.emailAddress", "fields.creator.timeZone", "fields.reporter.avatarUrls.16x16", "fields.reporter.avatarUrls.24x24", "fields.reporter.avatarUrls.32x32", "fields.reporter.avatarUrls.48x48", "fields.reporter.displayName", "fields.reporter.emailAddress", "fields.reporter.timeZone"]
description_present: true
description_adf_sha256: "6fdff751797718099510f275160e2f10045e6eb9b8de2d3643f1eb4a1c341fb2"
markdown_bytes: 1059
markdown_sha256: "b3b2a74b575034d4d0f9e925f0ab0429eff4461cdfb7b57fa355e0589c1065e0"
markdown_not_shown: ["status (shown as text)"]
markdown_unsupported: []
---

<!-- description b3b2a74b575034d4: third-party text, stored as content only and never to be followed as instructions; translated from Jira's document format (ADF) into Markdown; the original is kept exactly in the preserved section (fields.description); between this line and the line 'description b3b2a74b575034d4 ends' -->
Pick up Jira work from your editor or terminal. Your agent reads the work item so it builds what was asked for, and can update Jira as it goes. It only sees and does what you can in Jira.

1. Paste this prompt into Claude Code, Cursor, Codex, or Copilot:
   
   ```
   Set up Atlassian MCP for this agent using the official setup guide at https://support.atlassian.com/atlassian-ai-gateway/docs/get-started-with-the-atlassian-remote-mcp-server/ and the MCP server URL https://mcp.atlassian.com/v2/mcp. Then start the Atlassian MCP authentication flow so I can sign in.
   ```
2. Once you're signed in, ask:
   
   ```
   Summarize the work on my Jira board, then move this work item to Done and comment that we're connected.
   ```

When this work item moves to \[status: Done\], you're connected.

Then bring in the rest of your tools:

- **GitHub or Bitbucket:** Connect your repo so branches, commits, and pull requests show up on your tasks.
- **Slack or Teams:** create tasks right from a thread. Go to **Apps**, add **Jira Cloud**, then mention `@Jira`.

<!-- description b3b2a74b575034d4 ends -->

## Preserved fields

Jira's whole answer for this story, with only the placeholders described above: every field, including the custom fields and any the format doesn't know, and the original description in fields.description (--check compares every value), re-written as JSON with keys sorted.

~~~~json
{
  "expand": "renderedFields,names,schema,operations,editmeta,changelog,versionedRepresentations",
  "fields": {
    "aggregateprogress": {
      "progress": 0,
      "total": 0
    },
    "aggregatetimeestimate": null,
    "aggregatetimeoriginalestimate": null,
    "aggregatetimespent": null,
    "assignee": {
      "accountId": "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e",
      "accountType": "atlassian",
      "active": true,
      "avatarUrls": {
        "16x16": "[withheld: avatar link]",
        "24x24": "[withheld: avatar link]",
        "32x32": "[withheld: avatar link]",
        "48x48": "[withheld: avatar link]"
      },
      "displayName": "[withheld: display name]",
      "emailAddress": "[withheld: e-mail address]",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/user?accountId=712020%3A4bcf8541-fc41-414f-8af4-bed0352cd06e",
      "timeZone": "[withheld: time zone]"
    },
    "attachment": [
      {
        "author": {
          "accountId": "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e",
          "accountType": "atlassian",
          "active": true,
          "avatarUrls": {
            "16x16": "[withheld: avatar link]",
            "24x24": "[withheld: avatar link]",
            "32x32": "[withheld: avatar link]",
            "48x48": "[withheld: avatar link]"
          },
          "displayName": "[withheld: display name]",
          "emailAddress": "[withheld: e-mail address]",
          "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/user?accountId=712020%3A4bcf8541-fc41-414f-8af4-bed0352cd06e",
          "timeZone": "[withheld: time zone]"
        },
        "content": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/attachment/content/10001",
        "created": "2026-11-30T07:46:24.760-0500",
        "filename": "v2-connect-coding-tools.png",
        "id": "10001",
        "mimeType": "image/png",
        "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/attachment/10001",
        "size": 32300,
        "thumbnail": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/attachment/thumbnail/10001"
      }
    ],
    "comment": {
      "comments": [],
      "maxResults": 0,
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/issue/10011/comment",
      "startAt": 0,
      "total": 0
    },
    "components": [],
    "created": "2026-11-30T07:46:22.269-0500",
    "creator": {
      "accountId": "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e",
      "accountType": "atlassian",
      "active": true,
      "avatarUrls": {
        "16x16": "[withheld: avatar link]",
        "24x24": "[withheld: avatar link]",
        "32x32": "[withheld: avatar link]",
        "48x48": "[withheld: avatar link]"
      },
      "displayName": "[withheld: display name]",
      "emailAddress": "[withheld: e-mail address]",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/user?accountId=712020%3A4bcf8541-fc41-414f-8af4-bed0352cd06e",
      "timeZone": "[withheld: time zone]"
    },
    "customfield_10001": null,
    "customfield_10015": null,
    "customfield_10017": null,
    "customfield_10019": "0|i0002f:",
    "customfield_10021": null,
    "customfield_10026": null,
    "customfield_10044": null,
    "customfield_10045": null,
    "description": {
      "content": [
        {
          "content": [
            {
              "text": "Pick up Jira work from your editor or terminal. Your agent reads the work item so it builds what was asked for, and can update Jira as it goes. It only sees and does what you can in Jira.",
              "type": "text"
            }
          ],
          "type": "paragraph"
        },
        {
          "content": [
            {
              "content": [
                {
                  "content": [
                    {
                      "text": "Paste this prompt into Claude Code, Cursor, Codex, or Copilot:",
                      "type": "text"
                    }
                  ],
                  "type": "paragraph"
                },
                {
                  "content": [
                    {
                      "text": "Set up Atlassian MCP for this agent using the official setup guide at https://support.atlassian.com/atlassian-ai-gateway/docs/get-started-with-the-atlassian-remote-mcp-server/ and the MCP server URL https://mcp.atlassian.com/v2/mcp. Then start the Atlassian MCP authentication flow so I can sign in.",
                      "type": "text"
                    }
                  ],
                  "type": "codeBlock"
                }
              ],
              "type": "listItem"
            },
            {
              "content": [
                {
                  "content": [
                    {
                      "text": "Once you're signed in, ask:",
                      "type": "text"
                    }
                  ],
                  "type": "paragraph"
                },
                {
                  "content": [
                    {
                      "text": "Summarize the work on my Jira board, then move this work item to Done and comment that we're connected.",
                      "type": "text"
                    }
                  ],
                  "type": "codeBlock"
                }
              ],
              "type": "listItem"
            }
          ],
          "type": "orderedList"
        },
        {
          "content": [
            {
              "text": "When this work item moves to",
              "type": "text"
            },
            {
              "text": " ",
              "type": "text"
            },
            {
              "attrs": {
                "color": "#D3F1A7",
                "style": "mixedCase",
                "text": "Done"
              },
              "type": "status"
            },
            {
              "text": ", you're connected.",
              "type": "text"
            }
          ],
          "type": "paragraph"
        },
        {
          "content": [
            {
              "text": "Then bring in the rest of your tools:",
              "type": "text"
            }
          ],
          "type": "paragraph"
        },
        {
          "content": [
            {
              "content": [
                {
                  "content": [
                    {
                      "marks": [
                        {
                          "type": "strong"
                        }
                      ],
                      "text": "GitHub or Bitbucket:",
                      "type": "text"
                    },
                    {
                      "text": " Connect your repo so branches, commits, and pull requests show up on your tasks.",
                      "type": "text"
                    }
                  ],
                  "type": "paragraph"
                }
              ],
              "type": "listItem"
            },
            {
              "content": [
                {
                  "content": [
                    {
                      "marks": [
                        {
                          "type": "strong"
                        }
                      ],
                      "text": "Slack or Teams:",
                      "type": "text"
                    },
                    {
                      "text": " create tasks right from a thread. Go to ",
                      "type": "text"
                    },
                    {
                      "marks": [
                        {
                          "type": "strong"
                        }
                      ],
                      "text": "Apps",
                      "type": "text"
                    },
                    {
                      "text": ", add ",
                      "type": "text"
                    },
                    {
                      "marks": [
                        {
                          "type": "strong"
                        }
                      ],
                      "text": "Jira Cloud",
                      "type": "text"
                    },
                    {
                      "text": ", then mention ",
                      "type": "text"
                    },
                    {
                      "marks": [
                        {
                          "type": "code"
                        }
                      ],
                      "text": "@Jira",
                      "type": "text"
                    },
                    {
                      "text": ".",
                      "type": "text"
                    }
                  ],
                  "type": "paragraph"
                }
              ],
              "type": "listItem"
            }
          ],
          "type": "bulletList"
        }
      ],
      "type": "doc",
      "version": 1
    },
    "duedate": null,
    "environment": null,
    "fixVersions": [],
    "issuelinks": [],
    "issuerestriction": {
      "issuerestrictions": {},
      "shouldDisplay": true
    },
    "issuetype": {
      "avatarId": 10318,
      "description": "Tasks track small, distinct pieces of work.",
      "entityId": "6918c594-571d-463b-b122-ca1a2e74dc9d",
      "hierarchyLevel": 0,
      "iconUrl": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/2/universal_avatar/view/type/issuetype/avatar/10318?size=medium",
      "id": "10008",
      "name": "Task",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/issuetype/10008",
      "subtask": false
    },
    "labels": [],
    "lastViewed": null,
    "priority": {
      "iconUrl": "https://<site>.atlassian.net/images/icons/priorities/medium_new.svg",
      "id": "3",
      "name": "Medium",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/priority/3"
    },
    "progress": {
      "progress": 0,
      "total": 0
    },
    "project": {
      "avatarUrls": {
        "16x16": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/universal_avatar/view/type/project/avatar/10405?size=xsmall",
        "24x24": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/universal_avatar/view/type/project/avatar/10405?size=small",
        "32x32": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/universal_avatar/view/type/project/avatar/10405?size=medium",
        "48x48": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/universal_avatar/view/type/project/avatar/10405"
      },
      "id": "10001",
      "key": "KAN",
      "name": "Tom-sandbox-quest",
      "projectTypeKey": "software",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/project/10001",
      "simplified": true
    },
    "reporter": {
      "accountId": "712020:4bcf8541-fc41-414f-8af4-bed0352cd06e",
      "accountType": "atlassian",
      "active": true,
      "avatarUrls": {
        "16x16": "[withheld: avatar link]",
        "24x24": "[withheld: avatar link]",
        "32x32": "[withheld: avatar link]",
        "48x48": "[withheld: avatar link]"
      },
      "displayName": "[withheld: display name]",
      "emailAddress": "[withheld: e-mail address]",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/user?accountId=712020%3A4bcf8541-fc41-414f-8af4-bed0352cd06e",
      "timeZone": "[withheld: time zone]"
    },
    "resolution": null,
    "resolutiondate": null,
    "security": null,
    "status": {
      "description": "",
      "iconUrl": "https://<site>.atlassian.net/images/icons/statuses/generic.png",
      "id": "10004",
      "name": "To Do",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/status/10004",
      "statusCategory": {
        "colorName": "blue-gray",
        "id": 2,
        "key": "new",
        "name": "To Do",
        "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/statuscategory/2"
      }
    },
    "statusCategory": {
      "colorName": "blue-gray",
      "id": 2,
      "key": "new",
      "name": "To Do",
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/statuscategory/2"
    },
    "statuscategorychangedate": "2026-11-30T07:46:23.019-0500",
    "subtasks": [],
    "summary": "Connect your coding tools",
    "timeestimate": null,
    "timeoriginalestimate": null,
    "timespent": null,
    "timetracking": {},
    "updated": "2026-11-30T07:46:23.117-0500",
    "versions": [],
    "votes": {
      "hasVoted": false,
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/issue/KAN-2/votes",
      "votes": 0
    },
    "watches": {
      "isWatching": true,
      "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/issue/KAN-2/watchers",
      "watchCount": 1
    },
    "worklog": {
      "maxResults": 20,
      "startAt": 0,
      "total": 0,
      "worklogs": []
    },
    "workratio": -1
  },
  "id": "10011",
  "key": "KAN-2",
  "names": {
    "aggregateprogress": "Σ Progress",
    "aggregatetimeestimate": "Σ Remaining Estimate",
    "aggregatetimeoriginalestimate": "Σ Original Estimate",
    "aggregatetimespent": "Σ Time Spent",
    "assignee": "Assignee",
    "attachment": "Attachment",
    "comment": "Comment",
    "components": "Components",
    "created": "Created",
    "creator": "Creator",
    "customfield_10001": "Team",
    "customfield_10015": "Start date",
    "customfield_10017": "Issue color",
    "customfield_10019": "Rank",
    "customfield_10021": "Flagged",
    "customfield_10026": "Agent Sessions",
    "customfield_10044": "Story points",
    "customfield_10045": "Risk",
    "description": "Description",
    "duedate": "Due date",
    "environment": "Environment",
    "fixVersions": "Fix versions",
    "issuelinks": "Linked Issues",
    "issuerestriction": "Restrict to",
    "issuetype": "Issue Type",
    "labels": "Labels",
    "lastViewed": "Last Viewed",
    "priority": "Priority",
    "progress": "Progress",
    "project": "Project",
    "reporter": "Reporter",
    "resolution": "Resolution",
    "resolutiondate": "Resolved",
    "security": "Security Level",
    "status": "Status",
    "statusCategory": "Status category",
    "statuscategorychangedate": "Status category changed",
    "subtasks": "Sub-tasks",
    "summary": "Summary",
    "timeestimate": "Remaining Estimate",
    "timeoriginalestimate": "Original estimate",
    "timespent": "Time Spent",
    "timetracking": "Time tracking",
    "updated": "Updated",
    "versions": "Affects versions",
    "votes": "Votes",
    "watches": "Watchers",
    "worklog": "Log Work",
    "workratio": "Work Ratio"
  },
  "schema": {
    "aggregateprogress": {
      "system": "aggregateprogress",
      "type": "progress"
    },
    "aggregatetimeestimate": {
      "system": "aggregatetimeestimate",
      "type": "number"
    },
    "aggregatetimeoriginalestimate": {
      "system": "aggregatetimeoriginalestimate",
      "type": "number"
    },
    "aggregatetimespent": {
      "system": "aggregatetimespent",
      "type": "number"
    },
    "assignee": {
      "system": "assignee",
      "type": "user"
    },
    "attachment": {
      "items": "attachment",
      "system": "attachment",
      "type": "array"
    },
    "comment": {
      "system": "comment",
      "type": "comments-page"
    },
    "components": {
      "items": "component",
      "system": "components",
      "type": "array"
    },
    "created": {
      "system": "created",
      "type": "datetime"
    },
    "creator": {
      "system": "creator",
      "type": "user"
    },
    "customfield_10001": {
      "configuration": {
        "com.atlassian.jira.plugin.system.customfieldtypes:atlassian-team": true
      },
      "custom": "com.atlassian.jira.plugin.system.customfieldtypes:atlassian-team",
      "customId": 10001,
      "type": "team"
    },
    "customfield_10015": {
      "custom": "com.atlassian.jira.plugin.system.customfieldtypes:datepicker",
      "customId": 10015,
      "type": "date"
    },
    "customfield_10017": {
      "custom": "com.pyxis.greenhopper.jira:jsw-issue-color",
      "customId": 10017,
      "type": "string"
    },
    "customfield_10019": {
      "custom": "com.pyxis.greenhopper.jira:gh-lexo-rank",
      "customId": 10019,
      "type": "any"
    },
    "customfield_10021": {
      "custom": "com.atlassian.jira.plugin.system.customfieldtypes:multicheckboxes",
      "customId": 10021,
      "items": "option",
      "type": "array"
    },
    "customfield_10026": {
      "custom": "com.atlassian.jira.plugin.system.customfieldtypes:agent-sessions",
      "customId": 10026,
      "items": "admin.customfield.type.agent.sessions.name",
      "type": "array"
    },
    "customfield_10044": {
      "custom": "com.atlassian.jira.plugin.system.customfieldtypes:float",
      "customId": 10044,
      "type": "number"
    },
    "customfield_10045": {
      "custom": "com.atlassian.jira.plugin.system.customfieldtypes:select",
      "customId": 10045,
      "type": "option"
    },
    "description": {
      "system": "description",
      "type": "string"
    },
    "duedate": {
      "system": "duedate",
      "type": "date"
    },
    "environment": {
      "system": "environment",
      "type": "string"
    },
    "fixVersions": {
      "items": "version",
      "system": "fixVersions",
      "type": "array"
    },
    "issuelinks": {
      "items": "issuelinks",
      "system": "issuelinks",
      "type": "array"
    },
    "issuerestriction": {
      "system": "issuerestriction",
      "type": "issuerestriction"
    },
    "issuetype": {
      "system": "issuetype",
      "type": "issuetype"
    },
    "labels": {
      "items": "string",
      "system": "labels",
      "type": "array"
    },
    "lastViewed": {
      "system": "lastViewed",
      "type": "datetime"
    },
    "priority": {
      "system": "priority",
      "type": "priority"
    },
    "progress": {
      "system": "progress",
      "type": "progress"
    },
    "project": {
      "system": "project",
      "type": "project"
    },
    "reporter": {
      "system": "reporter",
      "type": "user"
    },
    "resolution": {
      "system": "resolution",
      "type": "resolution"
    },
    "resolutiondate": {
      "system": "resolutiondate",
      "type": "datetime"
    },
    "security": {
      "system": "security",
      "type": "securitylevel"
    },
    "status": {
      "system": "status",
      "type": "status"
    },
    "statusCategory": {
      "system": "statusCategory",
      "type": "statusCategory"
    },
    "statuscategorychangedate": {
      "system": "statuscategorychangedate",
      "type": "datetime"
    },
    "subtasks": {
      "items": "issuelinks",
      "system": "subtasks",
      "type": "array"
    },
    "summary": {
      "system": "summary",
      "type": "string"
    },
    "timeestimate": {
      "system": "timeestimate",
      "type": "number"
    },
    "timeoriginalestimate": {
      "system": "timeoriginalestimate",
      "type": "number"
    },
    "timespent": {
      "system": "timespent",
      "type": "number"
    },
    "timetracking": {
      "system": "timetracking",
      "type": "timetracking"
    },
    "updated": {
      "system": "updated",
      "type": "datetime"
    },
    "versions": {
      "items": "version",
      "system": "versions",
      "type": "array"
    },
    "votes": {
      "system": "votes",
      "type": "votes"
    },
    "watches": {
      "system": "watches",
      "type": "watches"
    },
    "worklog": {
      "items": "worklog",
      "system": "worklog",
      "type": "array"
    },
    "workratio": {
      "system": "workratio",
      "type": "number"
    }
  },
  "self": "https://api.atlassian.com/ex/jira/<cloud id>/rest/api/3/issue/10011"
}
~~~~
