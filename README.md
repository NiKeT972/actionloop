# ActionLoop

**Meeting recording in → approved tasks, follow-up email and calendar invites out.**

ActionLoop is an n8n automation that transcribes a meeting, pulls out the summary, decisions and action items with an LLM, asks you to approve them on Telegram, and then creates Notion tasks, a Gmail follow-up draft and Calendar events. A daily digest reminds you about anything due.

> Status: Phases 0–5 done (infrastructure, media-prep service, intake from form / Telegram / Google Drive, transcription and extraction, Telegram approval with Notion / Gmail draft / Calendar actions and a run log, daily digest and error alerts). Phase 6 (samples and evaluation) next.

## Architecture

```mermaid
flowchart LR
  A[Drive folder / Telegram / Web form] --> B[n8n: Intake]
  B --> C[media-prep: ffmpeg chunking]
  C --> D[Groq Whisper: transcript]
  D --> E[LLM: extract JSON + validate + verify quotes]
  E --> F{Telegram: Approve / Edit / Reject}
  F -- Edit --> G[LLM: apply edits] --> F
  F -- Approve --> H[Notion tasks + meeting page]
  F -- Approve --> I[Gmail draft]
  F -- Approve --> J[Google Calendar]
  H --> K[Daily 9 AM digest on Telegram]
```

## Setup (about 30 minutes)

### 1. Prerequisites
- Either **Node.js 24 LTS, Python 3.11+, ffmpeg and cloudflared** (see [Run without Docker](#run-without-docker-windows), the default), or Docker Desktop with the WSL 2 backend
- A Groq account (free): https://console.groq.com → API Keys
- A Telegram account
- A Google account and a Notion workspace

### 2. Start the stack
Without Docker (Windows): follow [Run without Docker](#run-without-docker-windows) below, then continue with step 4.

With Docker:
```bash
cp .env.example .env          # then set N8N_ENCRYPTION_KEY
docker compose up -d --build
```
- n8n: http://localhost:5678 (create your owner account)
- media-prep health check: http://localhost:8000/health

### 3. Public URL for Telegram
Telegram has to reach n8n over HTTPS, so n8n needs the free Cloudflare quick tunnel. Natively, `start-local.ps1 -Tunnel` does all of this for you (see [Run without Docker](#run-without-docker-windows)). With Docker:
```bash
docker compose --profile tunnel up -d tunnel
docker compose logs tunnel     # copy the https://....trycloudflare.com URL
```
Put that URL in `.env` as `WEBHOOK_URL=https://....trycloudflare.com/` and run `docker compose up -d n8n`. The quick-tunnel URL changes every time it restarts, so repeat this step after a restart.

### 4. Credentials (add each one in n8n → Credentials)
| Credential | Where to get it | n8n credential name |
|---|---|---|
| Telegram bot | Message @BotFather → `/newbot` → copy the token | `ActionLoop Telegram` |
| Groq | console.groq.com → API Keys. In n8n use "Header Auth": name `Authorization`, value `Bearer <key>` | `Groq API` |
| Google (Drive, Gmail, Calendar, Sheets) | Google Cloud Console → new project → enable the Drive, Gmail, Calendar and Sheets APIs → OAuth consent screen (External, add yourself as a test user) → Clients → Web application with redirect URI `http://localhost:5678/rest/oauth2-credential/callback`. In n8n create one credential per service with that client ID/secret (Google Drive OAuth2 API, Gmail OAuth2 API, Google Calendar OAuth2 API, Google Sheets OAuth2 API) and click **Sign in with Google** | `ActionLoop Google Drive`, `ActionLoop Gmail`, `ActionLoop Google Calendar`, `ActionLoop Google Sheets` |
| Notion | notion.so/profile/integrations (now "Developer connections") → New connection, type Internal → copy the API token. Then **Content access** → add the `ActionLoop` page | `ActionLoop Notion` |

Also: message @userinfobot on Telegram to get your chat id and put it in `.env` as `TELEGRAM_CHAT_ID`.

### 5. Notion and Drive
- Create the two Notion databases in [`notion/schema.md`](notion/schema.md) and put their IDs in `.env` as `NOTION_MEETINGS_DB_ID` and `NOTION_ACTIONS_DB_ID`.
- Create a Google Sheet `ActionLoop – Run Log` with a tab named `Runs` and put its ID in `.env` as `RUN_LOG_SHEET_ID`. Set `SENDER_NAME` (used to sign follow-up drafts).
- Create a Google Drive folder called `ActionLoop Inbox`.
- Create a second folder called `ActionLoop Archive` (not inside the Inbox) and put its ID (the end of its URL) in `.env` as `DRIVE_ARCHIVE_FOLDER_ID`. Recordings from Telegram and the form, and their transcripts, are saved there.

### 6. Import the workflows
n8n → Workflows → Import from file → each file in `workflows/`. The exported workflows already name `99 Error Handler` as their error workflow. Or from the command line (with n8n's Node on `PATH`; import them in the order below, because each workflow calls the next):
```powershell
n8n import:workflow --input=workflows\99_error_handler.json
n8n import:workflow --input=workflows\04_daily_digest.json
n8n import:workflow --input=workflows\03_approval_actions.json
n8n import:workflow --input=workflows\02_transcribe_extract.json
n8n import:workflow --input=workflows\01_intake.json
```
After editing a workflow in the UI, run `python scripts/export_workflows.py` to save it back to `workflows/`. It strips owner details and timestamps, and refuses to write if it spots anything that looks like a secret.

## Intake (`01_intake`)
Three entry points produce the same payload and start `02_transcribe_extract` (without waiting for it), then send a "📥 Got it" message on Telegram.

| Entry point | How to use it | Needs |
|---|---|---|
| **Form** | Open `http://localhost:5678/form/actionloop` (login required), upload the recording, optionally add title, date and attendee emails | nothing extra |
| **Telegram** | Send the bot a voice note, audio or video file (max 20 MB, a Telegram bot limit). A caption becomes the meeting title. Messages from any chat other than `TELEGRAM_CHAT_ID` are ignored. | the tunnel (`WEBHOOK_URL`) |
| **Google Drive** | Drop an audio/video file into the `ActionLoop Inbox` folder (checked every minute) | `ActionLoop Google Drive` credential; the folder ID is set in the trigger |

After importing, open the Drive trigger and pick your own `ActionLoop Inbox` folder (the exported folder ID belongs to the author's Drive). The Telegram trigger only activates while the tunnel is running and `WEBHOOK_URL` points at it.

Payload passed to `02` (binary recording under `file`):
```json
{
  "run_id": "20261210-form-1",
  "source": "form | telegram | drive",
  "title": "Weekly product sync",
  "date": "2026-12-10",
  "attendees": [{"name": null, "email": "rahul@example.com"}],
  "file_name": "sync.m4a",
  "mime_type": "audio/mp4",
  "file_size_bytes": 1200000,
  "source_ref": {"chat_id": "...", "message_id": 5},
  "received_at": "2026-12-10T21:26:25.438Z"
}
```
Defaults: title from the caption or file name, otherwise `Meeting <date>`; date is the message, upload or form date in IST.

## Transcribe and extract (`02_transcribe_extract`)
```
intake payload → media-prep /prepare (mono 16 kHz MP3 chunks, ~10 min each)
  → Groq Whisper per chunk (verbose_json, rate-limited, retried) → merge with timestamp offsets
  → save "<recording> - transcript.txt" to Drive (next to a Drive recording, else ActionLoop Archive + the recording)
  → delete the media-prep job
  → Groq chat completion with prompts/extract_actions.md and a strict JSON schema
  → validate against the data contract → invalid? retry once with the errors → still invalid? Stop and Error
  → merge parts, de-duplicate, fuzzy-check every source_quote (≥ 0.85) → start 03_approval_actions
```
- **Models:** `GROQ_WHISPER_MODEL=whisper-large-v3-turbo`, `GROQ_LLM_MODEL=openai/gpt-oss-120b` (Llama 3.3 70B was retired by Groq in August 2026). Both are env vars, so swapping models is a `.env` change.
- **Dates:** the prompt gets the meeting date plus a 15-day calendar with weekdays, so "by Friday", "kal", "next Wednesday" resolve to real dates in IST instead of the model doing weekday arithmetic.
- **Long meetings:** transcripts over ~12k tokens are split, extracted per part and merged (action items de-duplicated by owner + task similarity).
- **Quote check:** each action item and decision gets `quote_score` and `verified`; anything under 0.85 is shown as ⚠️ unverified.
- The output (`extraction`, `checks`, `links` to transcript and recording, `meta` with audio minutes, timings and token usage) is what Phase 4 sends for approval.

Sample run (`samples/scripts/01_sprint_sync.txt`, 3 min, 3 speakers, Hinglish deadline): 6 action items and 2 decisions, all quotes verified, "kal tak" → next day, "next Wednesday at eleven" → `2026-12-16T11:00:00+05:30`, about 18 seconds end to end.

### Sample meetings
`samples/scripts/*.txt` are scripted meetings (one `Name: line` per turn, voices in the header). Generate the audio (gitignored) with:
```powershell
pip install edge-tts truststore
python samples/generate_audio.py --all
```

## Approval and actions (`03_approval_actions`)
```
extraction → Telegram message (summary, numbered action items with owner / due / priority / ⚠️ unverified, decisions,
             open questions, follow-up) + 📝 Review button (n8n send-and-wait, custom form, waits up to 48 h)
  ├─ Approve → Notion Meetings page → one Action Items page per item (related to the meeting)
  │            → follow-up email written by the LLM (prompts/followup_email.md) → Gmail DRAFT (never sent)
  │            → Calendar event for the follow-up meeting, if one was proposed (no guests, so no invites go out)
  │            → Telegram reply with links to everything
  ├─ Edit    → your plain-language changes ("make #3 owner Priya, drop #6") applied by the LLM (prompts/apply_edits.md),
  │            validated against the same contract, quotes re-checked → a fresh approval round (03 calls itself)
  └─ Reject / no answer in 48 h → Telegram note, nothing saved
every final outcome → one row in the "ActionLoop – Run Log" sheet
```
- The Review button opens a small form (Approve / Edit / Reject + a Changes box) on the public tunnel URL, so it works from a phone. Telegram allows only one webhook per bot and `01_intake` already uses it, so the approval uses link buttons instead of callback buttons.
- Nothing reaches Notion, Gmail or Calendar before **Approve**. Gmail only ever gets a draft.
- Edits that the model can't apply (invalid JSON, unclear wording) leave the list unchanged and say why; items you add are marked ➕ added.
- Run log columns: run ID, start time (IST), source, title, meeting date, audio minutes, action items, decisions, unverified, edit rounds, approval result, Notion link, Gmail draft, Calendar link, total seconds (including the wait for approval), status.

Tested with the sample meeting: one Edit round (owner change and a dropped item), then Approve → 1 Notion meeting + 5 action items, a Gmail draft "Recap and next steps: FreshMart app sprint sync (10 Dec)", a Calendar event on Wed 16 Dec 11:00 IST and a run-log row.

## Daily digest and error alerts (`04_daily_digest`, `99_error_handler`)
- **Digest:** every day at 9:00 IST, `04` queries the Notion Action Items database for items that are not Done and are due today or earlier, and sends one Telegram message: counts, then ⏰ Overdue (with days late) and 📌 Due today, grouped by owner, with priority dots and a Notion link per item. With nothing due it says so.
- Run it on demand: open the workflow in n8n and click **Execute workflow**, or from the command line (while n8n is running, so the task runner needs another port):
  ```powershell
  $env:N8N_RUNNERS_BROKER_PORT = '5690'; n8n execute --id=ActionLoop04Dgst
  ```
- **Error alerts:** `99` is the error workflow of `01`–`04`. Any failed run (including the extraction's Stop and Error after two invalid outputs) sends a Telegram alert with the workflow name, the failing node, the error message and details, the execution ID and a link to that execution in the editor.

Tested: the digest listed the two sample items due today, and a fake "recording" (a text file) made `02` fail at media-prep, which produced the alert "02 Transcribe & Extract / media-prep: chunk audio / ffmpeg failed … Invalid data found when processing input".

## Evaluation (`eval/`)
Five scripted meetings in `samples/scripts/` (Indian startup settings, 3–5 speakers, deadlines like "kal tak", "parso tak", "agle hafte", "mahine ke end tak", "next Wednesday") are turned into audio with a different TTS voice per speaker. Each has a hand-written answer key in `eval/expected/`, where conditional or borderline tasks are marked optional, so including or skipping them is neither rewarded nor penalised.

```powershell
python samples/generate_audio.py --all   # once
python eval/score.py                     # runs every sample through 02 (eval mode) and scores it
python eval/score.py --no-run            # re-score the saved outputs
```
The `98 Eval Runner` webhook (token in `EVAL_TOKEN`) runs `02` in eval mode: no Drive uploads and no approval message. Task matching is fuzzy (word overlap + sequence similarity ≥ 0.5); owner and due-date accuracy are measured on matched items. Every miss, extra item and wrong owner or date is listed in [`eval/results.md`](eval/results.md).

<!-- EVAL:START -->
Models: `whisper-large-v3-turbo` + `openai/gpt-oss-120b`. Scored 2026-12-11 20:14 IST. Action-item F1: **0.88**.

| Meeting | Audio | Time | Items (pred / expected) | Precision | Recall | Owner acc. (all) | Owner acc. (name said nearby) | Due-date acc. | Decisions | Follow-up | Quotes verified |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 01_sprint_sync | 6.06 min | 40 s | 11 / 5 | 83% | 100% | 60% | 50% | 100% | 2/3 | ✅ | 100% |
| 02_series_a_prep | 6.54 min | 10 s | 9 / 6 | 62% | 83% | 40% | 67% | 100% | 3/3 | ✅ | 100% |
| 03_outage_escalation | 5.56 min | 11 s | 6 / 5 | 100% | 100% | 40% | 100% | 100% | 2/2 | ✅ | 100% |
| 04_campaign_planning | 5.13 min | 9 s | 5 / 6 | 100% | 83% | 40% | 100% | 100% | 2/2 | ✅ | 100% |
| 05_q1_roadmap | 10.26 min | 20 s | 16 / 10 | 83% | 100% | 20% | 50% | 90% | 3/3 | ✅ | 100% |
| **All (5)** | 33.5 min | | 47 / 32 | **83%** | **94%** | **37%** | **73%** | **97%** | 12/13 | 5/5 | 100% |
<!-- EVAL:END -->

## Run without Docker (Windows)
n8n and media-prep run directly on Windows; `docker-compose.yml` is only needed if you prefer Docker.

**One-time install**

n8n 2.x needs **Node 24 LTS**. Node 26 does not work yet: some of n8n's native modules (e.g. the Kafka client) have no prebuilt Windows binaries for it and would need Visual Studio build tools. If your system Node is not 24, use a portable copy just for n8n (your system Node is left alone):
```powershell
# download node-v24.x-win-x64.zip from https://nodejs.org/dist/latest-v24.x/ and unzip it to %USERPROFILE%\tools\node24
$env:Path = "$env:USERPROFILE\tools\node24;$env:Path"
npm install -g --prefix "$env:USERPROFILE\tools\node24" n8n
```
The start script puts `%USERPROFILE%\tools\node24` first on `PATH` automatically (override with `N8N_NODE_DIR`).
```powershell
pip install -r services/media-prep/requirements.txt # FastAPI + uvicorn
copy .env.example .env                              # then set N8N_ENCRYPTION_KEY
```
ffmpeg and cloudflared must be on `PATH` (`ffmpeg -version`, `cloudflared --version`).

**Start everything**
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-local.ps1
```
The script reads `.env`, sets `GENERIC_TIMEZONE`/`TZ` to `Asia/Kolkata` and `MEDIA_PREP_URL=http://localhost:8000`, then opens two windows:
- **media-prep** — `uvicorn app.main:app --port 8000`, working files in `.local/media-data` (gitignored). Check http://localhost:8000/health.
- **n8n** — `n8n start` at http://localhost:5678, data in `%USERPROFILE%\.n8n`.

Options: `-Tunnel` also starts a Cloudflare quick tunnel; `-NoN8n` / `-NoMediaPrep` start only one service. Stop a service by closing its window (or Ctrl+C in it).

**Public URL for Telegram (native)**
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-local.ps1 -Tunnel
```
`-Tunnel` starts `cloudflared` first, reads the new `https://....trycloudflare.com` URL from its log (`.local/tunnel.log`), saves it to `.env` as `WEBHOOK_URL`, then starts n8n with it, so the Telegram webhook is registered on the right address. The quick-tunnel URL changes on every start, which is why the script does this each time. The n8n editor and the Google OAuth redirect stay on `http://localhost:5678` (`N8N_EDITOR_BASE_URL`), so Google login keeps working when the tunnel URL changes.

> Keep `N8N_ENCRYPTION_KEY` unchanged once n8n has started: it encrypts the credentials stored in `%USERPROFILE%\.n8n`.

## media-prep service
A small FastAPI + ffmpeg service. It turns any audio or video into mono 16 kHz MP3 chunks of 10 minutes (about 2.4 MB each), safely under the Whisper upload limit, and returns each chunk's start offset so the transcript timestamps line up.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Health check |
| `POST /prepare` | Multipart `file` or form field `url` → job id + chunk list |
| `GET /jobs/{id}/chunks/{file}` | Download a chunk |
| `DELETE /jobs/{id}` | Clean up after transcription |

Tests (short audio, 45-minute audio, video, no-audio, bad input):
```bash
cd services/media-prep
pip install -r requirements-dev.txt
python -m pytest -q
```

## Repo layout
```
scripts/             start-local.ps1: native Windows start (no Docker)
scripts/export_workflows.py  clean export of n8n workflows into workflows/
docker-compose.yml   optional Docker alternative: n8n + media-prep + tunnel
services/media-prep  FastAPI + ffmpeg chunking service
workflows/           exported n8n workflows
prompts/             LLM prompts (extraction, edits, follow-up email)
notion/              Notion database schema
samples/             synthetic demo meetings
eval/                extraction accuracy evaluation
docs/                diagrams, screenshots, demo
```

## Known limitations
- Whisper doesn't label speakers, so owners are inferred from names said in the meeting. Mis-heard words at the start of a line can look like names (in the TTS sample Whisper hears "Meree"); owners can be corrected in the Telegram Edit step.
- Groq's free tier has rate limits; long meetings are chunked to stay within them.
- Runs locally; the Telegram webhook and the approval form need the tunnel, and the 9:00 digest only runs if n8n is running at that time.
