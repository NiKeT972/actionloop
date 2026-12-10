# ActionLoop

**Meeting recording in → approved tasks, follow-up email and calendar invites out.**

ActionLoop is an n8n automation that transcribes a meeting, pulls out the summary, decisions and action items with an LLM, asks you to approve them on Telegram, and then creates Notion tasks, a Gmail follow-up draft and Calendar events. A daily digest reminds you about anything due.

> Status: Phases 0–1 done (infrastructure + media-prep service). Workflows in progress.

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
- Docker Desktop (Windows: enable the WSL 2 backend)
- A Groq account (free): https://console.groq.com → API Keys
- A Telegram account
- A Google account and a Notion workspace

### 2. Start the stack
```bash
cp .env.example .env          # then set N8N_ENCRYPTION_KEY
docker compose up -d --build
```
- n8n: http://localhost:5678 (create your owner account)
- media-prep health check: http://localhost:8000/health

### 3. Public URL for Telegram
Telegram has to reach n8n over HTTPS, so start the free Cloudflare tunnel:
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
| Google (Drive, Gmail, Calendar) | n8n's Google OAuth2 credentials (follow n8n's guide to create an OAuth client in Google Cloud Console; add yourself as a test user) | `ActionLoop Google` |
| Notion | notion.so/my-integrations → New integration → copy the secret | `ActionLoop Notion` |

Also: message @userinfobot on Telegram to get your chat id and put it in `.env` as `TELEGRAM_CHAT_ID`.

### 5. Notion and Drive
- Create the two Notion databases in [`notion/schema.md`](notion/schema.md).
- Create a Google Drive folder called `ActionLoop Inbox`.

### 6. Import the workflows
n8n → Workflows → Import from file → each file in `workflows/`, then set `99_error_handler` as the error workflow in each workflow's settings.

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
docker-compose.yml   n8n + media-prep + optional tunnel
services/media-prep  FastAPI + ffmpeg chunking service
workflows/           exported n8n workflows
prompts/             LLM prompts (extraction, edits, follow-up email)
notion/              Notion database schema
samples/             synthetic demo meetings
eval/                extraction accuracy evaluation
docs/                diagrams, screenshots, demo
```

## Known limitations
- Whisper doesn't label speakers, so owners are inferred from names said in the meeting.
- Groq's free tier has rate limits; long meetings are chunked to stay within them.
- Runs locally; the Telegram webhook needs the tunnel.
