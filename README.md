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
cloudflared tunnel --url http://localhost:5678
```
Copy the `https://....trycloudflare.com` URL into `.env` as `WEBHOOK_URL=https://....trycloudflare.com/`, then close the n8n window and run the start script with `-NoMediaPrep` to restart n8n. The URL changes every time the tunnel restarts.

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
- Whisper doesn't label speakers, so owners are inferred from names said in the meeting.
- Groq's free tier has rate limits; long meetings are chunked to stay within them.
- Runs locally; the Telegram webhook needs the tunnel.
