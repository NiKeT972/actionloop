# ActionLoop — Meeting-to-Action Pipeline (n8n)

## What this project is
ActionLoop turns a meeting recording into finished follow-up work:
recording → transcript → summary, decisions and action items → human approval on Telegram → Notion tasks, Gmail follow-up drafts and Calendar events → daily reminder digest.

It is a portfolio project for Niket Korgaonkar (GitHub: NiKeT972, repo: `actionloop`).
It should show: n8n workflow design, LLM structured extraction, human-in-the-loop approval, error handling, and an evaluation of extraction quality.

## Stack
- **n8n**, self-hosted and run **natively on Windows without Docker** (Windows 11 laptop, 16 GB RAM, no GPU, little free disk). Needs **Node 24 LTS** (Node 26 fails: no prebuilt Windows binaries for some native modules); a portable Node 24 in `%USERPROFILE%\tools\node24` holds n8n, system Node is untouched. Data lives in `%USERPROFILE%\.n8n`.
- **media-prep**: a small Python FastAPI service (ffmpeg: convert video to audio, compress, split into chunks), run natively with uvicorn on port 8000. Its working files go in `.local/media-data` (gitignored, set via `MEDIA_DATA_DIR`).
- `scripts/start-local.ps1` loads `.env` and starts both (plus an optional cloudflared tunnel with `-Tunnel`). n8n reaches media-prep at `http://localhost:8000` (`MEDIA_PREP_URL`).
- `docker-compose.yml` is kept as an **optional alternative** (there `MEDIA_PREP_URL=http://media-prep:8000`). Workflows must read `$env.MEDIA_PREP_URL`, never hard-code the host.
- **Transcription:** Groq Whisper API (`whisper-large-v3-turbo` or the current equivalent; check Groq's model list)
- **LLM:** Groq (a current Llama 70B-class model; check the model list) with JSON output. Keep the model name in one env var so it can be swapped for Gemini.
- **Outputs:** Notion (two databases), Gmail (drafts only), Google Calendar, Telegram bot
- **Run log:** Google Sheet `ActionLoop – Run Log`

## Hard rules
1. **Never put secrets in code or workflow JSON.** Niket creates every credential himself in the n8n UI (Groq, Telegram, Google OAuth, Notion). Workflows refer to credentials by name only. Keep `.env` in `.gitignore` and commit an `.env.example`.
2. **Gmail creates drafts only. Never send email.**
3. Nothing is written to Notion, Gmail or Calendar until the Telegram approval comes back as **Approve**.
4. Use the n8n-mcp server, or the n8n docs, to confirm node names and parameters before writing workflow JSON. Don't guess node schemas.
5. After each phase: export the workflows to `workflows/`, update the README, and make one commit with a clear message.
6. All times are in IST (Asia/Kolkata). Resolve relative deadlines ("by Friday", "next week") against the meeting date.

## Repo layout
```
actionloop/
  CLAUDE.md
  README.md
  scripts/start-local.ps1   # native Windows start (n8n + media-prep + optional tunnel)
  docker-compose.yml        # optional Docker alternative
  .env.example
  services/media-prep/      # FastAPI + ffmpeg, Dockerfile, tests
  workflows/
    01_intake.json
    02_transcribe_extract.json
    03_approval_actions.json
    04_daily_digest.json
    99_error_handler.json
  prompts/
    extract_actions.md
    followup_email.md
    apply_edits.md
  notion/schema.md          # database properties to create manually
  samples/                  # synthetic demo meetings (audio + script)
  eval/                     # test transcripts, expected outputs, scoring script, results
  docs/                     # architecture diagram, screenshots, demo GIF
```

## Data contract (LLM extraction output)
The extraction step must return JSON that passes this check (validate it in a Code node):
```json
{
  "meeting_title": "string",
  "meeting_date": "YYYY-MM-DD",
  "attendees": [{"name": "string", "email": "string|null"}],
  "summary": "5–8 sentence summary",
  "decisions": [{"decision": "string", "source_quote": "string"}],
  "action_items": [{
    "task": "string, starts with a verb",
    "owner": "string|null",
    "due_date": "YYYY-MM-DD|null",
    "priority": "high|medium|low",
    "source_quote": "exact words from the transcript"
  }],
  "open_questions": ["string"],
  "follow_up_meeting": {"needed": true, "proposed_datetime": "ISO 8601|null", "agenda": "string|null"}
}
```
- If the output is invalid, retry once with the validation error added to the prompt. If it fails again, send it to the error handler.
- `source_quote` must actually appear in the transcript (fuzzy match ≥ 0.85). Mark items that fail this check as `unverified` in the Telegram message.
- For a long transcript (more than about 12k tokens), extract from each chunk and then merge, removing duplicate action items.

## Progress
- [x] Phase 0: Setup (native Windows run via scripts/start-local.ps1; docker-compose kept as an optional alternative; .env.example; notion/schema.md; README setup steps)
- [x] Phase 1: media-prep service (6 pytest tests passing)
- [x] Prompts written: prompts/extract_actions.md, apply_edits.md, followup_email.md
- [x] Phase 2: 01_intake (form with n8n login, Telegram voice/audio/video, Google Drive `ActionLoop Inbox`) + stub 02; all three entry points tested end to end and acknowledged on Telegram
- [x] Phase 3: 02_transcribe_extract (media-prep chunks → Groq Whisper → timestamped transcript saved to Drive → gpt-oss-120b strict-JSON extraction → validate + one retry → fuzzy quote check → Telegram preview); sample 01_sprint_sync passes. LLM is `openai/gpt-oss-120b` (Llama 3.3 70B retired on Groq). Recordings/transcripts from Telegram and form go to Drive folder `ActionLoop Archive` (`DRIVE_ARCHIVE_FOLDER_ID`). n8n must reach media-prep at 127.0.0.1, not localhost (Node resolves localhost to ::1).
- [x] Phase 4: 03_approval_actions (Telegram send-and-wait custom form Approve/Edit/Reject; Edit applies changes with apply_edits.md and starts a new 03 round; Approve → Notion meeting + action items via HTTP (notionApi), Gmail draft, Calendar event on primary with no guests, Telegram links; Run Log sheet row for every outcome). Tested end to end with one edit round. Config in .env: NOTION_MEETINGS_DB_ID, NOTION_ACTIONS_DB_ID, RUN_LOG_SHEET_ID, SENDER_NAME. The approval form uses link buttons, not callback buttons, because 01's Telegram Trigger owns the bot webhook.
- [x] Phase 5: 04_daily_digest (9:00 IST schedule + Execute Workflow trigger for on-demand runs; Notion query not Done and due ≤ today; grouped by overdue/today and owner) and 99_error_handler (Error Trigger → Telegram alert with workflow, node, error, execution id and link), set as errorWorkflow on 01–04. Digest run on demand and a forced error (text file as audio) both delivered on Telegram. CLI on-demand run needs N8N_RUNNERS_BROKER_PORT=5690 while n8n is running.
- [x] Phase 6: 5 scripted meetings (5–10 min, edge-tts), answer keys in eval/expected, eval/score.py runs all samples via the 98 Eval Runner webhook (EVAL_TOKEN) with 02 in eval mode (no Drive, no approval). Deadline phrases are resolved by code (due_phrase/when_phrase). Results: precision 83%, recall 94%, due dates 97%, owners 37% overall / 73% where the name is said nearby (no diarisation).
- [ ] Phase 7: portfolio polish

Note: Telegram triggers and the approval buttons need n8n reachable over public HTTPS. `start-local.ps1 -Tunnel` starts cloudflared, writes its new URL to WEBHOOK_URL in .env and starts n8n with it. N8N_EDITOR_BASE_URL stays http://localhost:5678 so the Google OAuth redirect (`http://localhost:5678/rest/oauth2-credential/callback`) never changes. n8n reaches media-prep at http://localhost:8000 when run natively (env MEDIA_PREP_URL; http://media-prep:8000 under Docker).

## Phases (build in order; finish each phase's "done when" before moving on)

### Phase 0: Setup
- n8n (Node 24 LTS, timezone Asia/Kolkata, `N8N_ENCRYPTION_KEY` from `.env`, data in `%USERPROFILE%\.n8n`) and media-prep (uvicorn on port 8000, `MEDIA_DATA_DIR=.local/media-data`) run natively on Windows without Docker. Both start with `scripts/start-local.ps1`.
- `docker-compose.yml` stays as an optional alternative for machines with Docker (`docker compose up`).
- `notion/schema.md`: a **Meetings** database (Title, Date, Summary, Decisions, Recording link, Status) and an **Action Items** database (Task, Owner, Due, Priority, Status = To do/Doing/Done, Meeting as a relation, Source quote).
- A README section listing the step-by-step credential setup Niket does himself.
- **Done when:** n8n opens at localhost:5678, media-prep `/health` responds, and the README setup steps are written.

### Phase 1: media-prep service
- `POST /prepare`: accepts an audio or video file (or a URL to one) and returns a list of mono 16 kHz MP3 chunks, each under 20 MB and about 10 minutes long, with start offsets.
- Include pytest tests covering short audio, long audio and video input.
- **Done when:** the tests pass and a 45-minute file comes back as correctly offset chunks.

### Phase 2: Intake (`01_intake`)
Three entry points that all lead to the same processing workflow:
1. A new file in the Google Drive folder `ActionLoop Inbox`
2. A Telegram voice note or audio file sent to the bot
3. An n8n Form Trigger: upload a file, plus optional meeting title, date and attendee emails
- **Done when:** each entry point starts `02` with a normalised payload (file, title, date, attendees, source).

### Phase 3: Transcribe and extract (`02_transcribe_extract`)
- media-prep → Groq Whisper per chunk → merge the chunks with timestamp offsets → extraction prompt (`prompts/extract_actions.md`) → validate → check quotes.
- Save the full transcript as a `.txt` file in Drive next to the recording.
- **Done when:** the sample meetings produce valid JSON and the transcript file is saved.

### Phase 4: Approval and actions (`03_approval_actions`)
- Telegram sends: the summary, a numbered list of action items (owner, due date, priority, any unverified flag) and the decisions, with buttons **Approve / Edit / Reject** (use the send-and-wait approval feature).
- **Edit:** Niket replies in plain language ("make #2 owner Rahul, due Monday, drop #4"). An LLM applies the changes using `prompts/apply_edits.md`, and the updated list goes back for approval again.
- **Approve:** create the Notion Meeting page and Action Item pages; create a Gmail draft follow-up to the attendees (`prompts/followup_email.md`); create a Calendar event for the follow-up meeting if one is needed; reply on Telegram with links to everything.
- **Reject:** log it and stop.
- Append a row to the run log: run ID, source, audio minutes, item counts, approval result, total time, status.
- **Done when:** one sample meeting goes all the way through to Notion, a Gmail draft and a Calendar event.

### Phase 5: Daily digest and error handling
- `04_daily_digest`: every day at 9:00 IST, query Notion for action items that are overdue or due today and not done, then send a grouped Telegram message.
- `99_error_handler`: set it as the error workflow for all the others. It sends a Telegram alert with the workflow name, the failing node, the error and the run ID.
- **Done when:** the digest runs on demand and a forced error triggers an alert.

### Phase 6: Samples and evaluation
- `samples/`: write 5 realistic scripted meetings (Indian startup context, 5–20 minutes, 3–5 speakers, some deadlines in Hinglish phrasing) and generate the audio with a free TTS such as edge-tts, using a different voice for each speaker.
- `eval/`: an expected-output JSON for each script and `score.py`, which measures action-item precision and recall (fuzzy task matching), owner accuracy and due-date accuracy. Record the results in `eval/results.md`.
- **Done when:** the eval runs with one command and the results table is in the README.

### Phase 7: Portfolio polish
- README: the problem, an architecture diagram (Mermaid), screenshots of each workflow, the Telegram approval and the Notion board, the eval results, the setup steps, known limitations (no speaker diarisation, Groq free-tier limits) and next steps.
- A 60–90 second demo GIF or video in `docs/`.
- **Done when:** someone could clone the repo and run it from the README alone.

## Known limitations to state honestly
- Whisper does not separate speakers, so owners are inferred from names mentioned in the conversation.
- Groq's free tier has rate and file-size limits, which is why media-prep chunks the audio.
- Runs locally; it is not hosted.
