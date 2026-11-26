# One-time setup for Windows (PowerShell). Installs Pillow into .venv\ from the
# wheels in vendor\ with NO internet access (pip --no-index). Nothing is
# downloaded; nothing is uploaded.
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Find-Python {
    foreach ($c in 'py -3', 'python', 'python3') {
        $exe, $pre = $c.Split(' ', 2)
        if (Get-Command $exe -ErrorAction SilentlyContinue) {
            try { & $exe $pre --version *> $null; if ($LASTEXITCODE -eq 0) { return @($exe, $pre) } } catch {}
        }
    }
    return $null
}

$py = Find-Python
if (-not $py) {
    Write-Host "Python 3 is missing. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH')." -ForegroundColor Red
    exit 1
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "Note: ffmpeg is not installed, so videos get grey previews."
    Write-Host "      Install it from https://www.gyan.dev/ffmpeg/builds/ or 'winget install Gyan.FFmpeg'."
}

# Create the virtual environment.
& $py[0] $py[1] -m venv .venv
if ($LASTEXITCODE) { exit 1 }
$pip = Join-Path $PSScriptRoot '.venv\Scripts\pip.exe'

# --no-index: install ONLY from the local vendor\ folder, never from the internet.
& $pip install -q --no-index --find-links vendor -r requirements.txt
if ($LASTEXITCODE -eq 0) {
    Write-Host "Setup done (offline, from vendor\). Next: .\start.ps1   (or .\start.ps1 -Demo to see the demo)" -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "Could not install the vendored Pillow for this computer." -ForegroundColor Red
    Write-Host "vendor\ ships wheels for Windows x64 on Python 3.11, 3.12 and 3.13. Run 'python --version'."
    Write-Host "A different Python version is the only case that needs the internet: .venv\Scripts\pip install -r requirements.txt"
    exit 1
}
