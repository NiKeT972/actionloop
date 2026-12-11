# Notion setup

Create two databases in one Notion page called **ActionLoop**, then give your Notion connection access to that page (Developer connections → your connection → Content access → add the page).

## 1. Meetings

| Property | Type | Notes |
|---|---|---|
| Title | Title | Meeting title |
| Date | Date | Meeting date |
| Summary | Text | 5–8 sentence summary |
| Decisions | Text | One decision per line |
| Open Questions | Text | One per line |
| Attendees | Text | Comma-separated names |
| Recording | URL | Drive link to the recording |
| Transcript | URL | Drive link to the transcript .txt |
| Source | Select | drive, telegram, form, test |
| Run ID | Text | n8n execution id, for tracing |

## 2. Action Items

| Property | Type | Notes |
|---|---|---|
| Task | Title | Starts with a verb |
| Owner | Text | Name as said in the meeting |
| Due | Date | Resolved to a real date, IST |
| Priority | Select | high, medium, low |
| Status | Status | To do, Doing, Done |
| Meeting | Relation → Meetings | |
| Source Quote | Text | Exact words from the transcript |
| Verified | Checkbox | Quote found in the transcript |
| Run ID | Text | Run that created it |

After creating them, copy each database ID from its URL (the 32-character part before `?v=`) into `.env` as `NOTION_MEETINGS_DB_ID` and `NOTION_ACTIONS_DB_ID`, then restart n8n. Make the Meeting relation two-way (it adds an `Action Items` column to Meetings).
