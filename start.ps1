# Opens the photo sorter at http://127.0.0.1:8765 (Windows, PowerShell).
#   .\start.ps1          your photos
#   .\start.ps1 -Demo    a fake camera roll, to see what it looks like
param([switch]$Demo)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$port = if ($env:PORT) { $env:PORT } else { '8765' }
$url = "http://127.0.0.1:$port/"
if ($Demo) { $url += '?demo' }

# Already running? Just open the page.
try {
    Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$port/api/state" -TimeoutSec 2 | Out-Null
    Write-Host "Photo sorter is already running."
    Start-Process $url
    exit 0
} catch {}

# Set up if needed.
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    & (Join-Path $PSScriptRoot 'setup.ps1')
    if ($LASTEXITCODE) { exit 1 }
}

# Build the demo roll the first time it is asked for.
if ($Demo -and -not (Test-Path (Join-Path $PSScriptRoot 'dashboard\demo\mini\0.jpg'))) {
    & $python scripts\demo.py
}

# Open the browser a moment after the server starts.
Start-Job { Start-Sleep 1; Start-Process $using:url } | Out-Null

$env:PORT = $port
& $python scripts\server.py
