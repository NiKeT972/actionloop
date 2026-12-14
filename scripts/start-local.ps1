# Start ActionLoop natively on Windows (no Docker).
#   media-prep  -> http://localhost:8000  (uvicorn, own window)
#   n8n         -> http://localhost:5678  (own window)
#   tunnel      -> optional: .\scripts\start-local.ps1 -Tunnel
#                  (needed for Telegram; also writes the new tunnel URL to WEBHOOK_URL in .env)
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

# --- optional Cloudflare quick tunnel (started first, so n8n gets its URL) ---
# The quick-tunnel URL changes on every start: read it from the log, write it to
# WEBHOOK_URL in .env, and use it for this n8n start.
if ($Tunnel -and -not $NoN8n) {
    $logDir = Join-Path $Root '.local'
    New-Item -ItemType Directory -Force $logDir | Out-Null
    $tunnelLog = Join-Path $logDir 'tunnel.log'
    Remove-Item $tunnelLog -ErrorAction SilentlyContinue
    Start-Process powershell -ArgumentList '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle='cloudflared tunnel'; cloudflared tunnel --no-autoupdate --url http://localhost:5678 --logfile `"$tunnelLog`""
    Write-Host "tunnel starting      -> waiting for its public URL..."
    $url = $null
    for ($i = 0; $i -lt 30 -and -not $url; $i++) {
        Start-Sleep -Seconds 2
        if (Test-Path $tunnelLog) {
            $m = Select-String -Path $tunnelLog -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
            if ($m) { $url = $m.Matches[0].Value + '/' }
        }
    }
    if (-not $url) { throw "Tunnel did not report a URL within 60 s. Check the 'cloudflared tunnel' window." }
    # Wait until the new hostname resolves publicly. If n8n starts earlier, Telegram may fail to
    # reach the webhook it registers, and voice notes never arrive until 01 Intake is re-activated.
    $tunnelHost = ([Uri]$url).Host
    for ($i = 0; $i -lt 30; $i++) {
        try { Resolve-DnsName $tunnelHost -Server 1.1.1.1 -Type A -ErrorAction Stop | Out-Null; break } catch { Start-Sleep -Seconds 2 }
    }
    Start-Sleep -Seconds 5
    $env:WEBHOOK_URL = $url
    $lines = Get-Content $envFile
    if ($lines -match '^WEBHOOK_URL=') { $lines = $lines -replace '^WEBHOOK_URL=.*', "WEBHOOK_URL=$url" }
    else { $lines += "WEBHOOK_URL=$url" }
    [IO.File]::WriteAllLines($envFile, [string[]]$lines)   # UTF-8 without BOM
    Write-Host "tunnel ready         -> $url (saved to .env as WEBHOOK_URL)"
}

# --- Settings shared with docker-compose.yml --------------------------------
$env:GENERIC_TIMEZONE = 'Asia/Kolkata'
$env:TZ = 'Asia/Kolkata'
$env:N8N_DEFAULT_BINARY_DATA_MODE = 'filesystem'
$env:N8N_BLOCK_ENV_ACCESS_IN_NODE = 'false'
$env:N8N_RUNNERS_ENABLED = 'true'
$env:MEDIA_PREP_URL = 'http://127.0.0.1:8000'   # not localhost: Node resolves it to ::1 and uvicorn listens on IPv4
if (-not $env:WEBHOOK_URL) { $env:WEBHOOK_URL = 'http://localhost:5678/' }
# Keep the editor (and the Google OAuth redirect URL) on localhost: the quick-tunnel
# URL changes on every restart, which would break the redirect registered in Google Cloud.
if (-not $env:N8N_EDITOR_BASE_URL) { $env:N8N_EDITOR_BASE_URL = 'http://localhost:5678' }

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

