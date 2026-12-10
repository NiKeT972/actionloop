# Start ActionLoop natively on Windows (no Docker).
#   media-prep  -> http://localhost:8000  (uvicorn, own window)
#   n8n         -> http://localhost:5678  (own window)
#   tunnel      -> optional: .\scripts\start-local.ps1 -Tunnel
#
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File .\scripts\start-local.ps1
param(
    [switch]$Tunnel,
    [switch]$NoN8n,
    [switch]$NoMediaPrep
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# --- Load .env into this process (children inherit it) ---------------------
$envFile = Join-Path $Root '.env'
if (-not (Test-Path $envFile)) { throw ".env not found. Copy .env.example to .env and set N8N_ENCRYPTION_KEY." }
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*#' -or $line -notmatch '=') { continue }
    $name, $value = $line -split '=', 2
    $name = $name.Trim()
    if ($name) { [Environment]::SetEnvironmentVariable($name, $value.Trim(), 'Process') }
}
if (-not $env:N8N_ENCRYPTION_KEY -or $env:N8N_ENCRYPTION_KEY -eq 'change-me') {
    throw "Set N8N_ENCRYPTION_KEY in .env first."
}

# --- Settings shared with docker-compose.yml --------------------------------
$env:GENERIC_TIMEZONE = 'Asia/Kolkata'
$env:TZ = 'Asia/Kolkata'
$env:N8N_DEFAULT_BINARY_DATA_MODE = 'filesystem'
$env:N8N_BLOCK_ENV_ACCESS_IN_NODE = 'false'
$env:N8N_RUNNERS_ENABLED = 'true'
$env:MEDIA_PREP_URL = 'http://localhost:8000'
if (-not $env:WEBHOOK_URL) { $env:WEBHOOK_URL = 'http://localhost:5678/' }

# media-prep working files live in a gitignored folder inside the repo
$env:MEDIA_DATA_DIR = Join-Path $Root '.local\media-data'
New-Item -ItemType Directory -Force $env:MEDIA_DATA_DIR | Out-Null

# --- media-prep ---------------------------------------------------------------
if (-not $NoMediaPrep) {
    $mp = Join-Path $Root 'services\media-prep'
    Start-Process powershell -WorkingDirectory $mp -ArgumentList '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle='media-prep :8000'; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
    Write-Host "media-prep starting  -> http://localhost:8000/health"
}

# --- n8n ------------------------------------------------------------------------
if (-not $NoN8n) {
    # n8n needs Node 24 LTS (Node 26 has no prebuilt binaries for some of its native
    # modules). A portable Node 24 in $N8N_NODE_DIR is put first on PATH if present.
    $nodeDir = if ($env:N8N_NODE_DIR) { $env:N8N_NODE_DIR } else { Join-Path $env:USERPROFILE 'tools\node24' }
    if (Test-Path (Join-Path $nodeDir 'node.exe')) { $env:Path = "$nodeDir;$env:Path" }
    if (-not (Get-Command n8n -ErrorAction SilentlyContinue)) {
        throw "n8n not found. Install it with Node 24: npm install -g n8n  (see README: Run without Docker)"
    }
    $nodeMajor = [int]((node -v).TrimStart('v').Split('.')[0])
    if ($nodeMajor -ne 24) { Write-Warning "n8n is running on Node $(node -v); Node 24 LTS is the tested version." }
    Start-Process powershell -WorkingDirectory $Root -ArgumentList '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle='n8n :5678'; n8n start"
    Write-Host "n8n starting         -> http://localhost:5678  (WEBHOOK_URL=$env:WEBHOOK_URL)"
}

# --- optional Cloudflare quick tunnel ----------------------------------------
if ($Tunnel) {
    Start-Process powershell -ArgumentList '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle='cloudflared tunnel'; cloudflared tunnel --no-autoupdate --url http://localhost:5678"
    Write-Host "tunnel starting      -> copy the https://*.trycloudflare.com URL from its window into WEBHOOK_URL in .env, then restart n8n"
}
