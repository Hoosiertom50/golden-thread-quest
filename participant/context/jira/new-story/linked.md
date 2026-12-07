# The new story, linked to Jira

The local draft `participant/context/jira/new-story/draft.md` was created in Jira as **KAN-15** (identifier **10056**), on <site> (site fingerprint 5b11b92558a8), project KAN. Written by `participant/tools/create-jira-story.py` 1.4.0.

- **Matched by identifier:** GET /rest/api/3/issue/10056 returned key KAN-15 and identifier 10056 (the identifier Jira returned to the create)
- **Preview fingerprint:** `342aa7212c16e1734c49a8efb2d66104a030a6f230aeed7278c0d28cb0df2a7b` (code 342aa721), previewed at 2026-12-07T15:30:37Z
- **Payload SHA-256:** `7cc1e347633fa7983c075a397cb65a8eef095a54945fa642900ad799448f4001`; marker label gtq-81fa121f

## Read back and compared with the preview, field for field

| Field | Previewed (sent) | Read back from Jira | Same |
| --- | --- | --- | --- |
| project | KAN | KAN | yes |
| issue type | ID 10009 | ID 10009 | yes |
| summary | Allergen labels on the menu | Allergen labels on the menu | yes |
| description | Show allergen information next to each dish on the menu. | Show allergen information next to each dish on the menu. | yes |
| labels | gtq-81fa121f, menu | gtq-81fa121f, menu | yes |
| reporter | 712020:4bcf8541-fc41-414f-8af4-bed0352cd06e | 712020:4bcf8541-fc41-414f-8af4-bed0352cd06e | yes |

Labels are compared as a set (Jira may list them in another order). The description is compared as a whole document (formatting and links too), leaving out only the node IDs Jira may add. Fields the payload doesn't send (key, status, created time) are filled in by Jira and aren't part of the comparison.
