<#
.SYNOPSIS
    Windows PowerShell entrypoint for SectorVein dev launcher (delegates to scripts/dev.py).

.DESCRIPTION
    Starts FastAPI backend + Vite frontend via scripts/dev.py using standard signal listeners
    (SIGINT/SIGTERM/SIGHUP/SIGBREAK) and a PPID Watchdog.
    Closing the browser never stops services; pressing Ctrl+C or closing the terminal automatically
    stops both backend and frontend cleanly.

.EXAMPLE
    .\scripts\dev.ps1
    .\scripts\dev.ps1 -BackendPort 8010 -FrontendPort 5180 -StrictPort
    .\scripts\dev.ps1 -ResetDb -SkipBrowser
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [switch]$StrictPort,
    [switch]$ResetDb,
    [switch]$SkipBrowser
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$DevPy = Join-Path $RepoRoot "scripts\dev.py"

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtualenv not found at $VenvPython. Please create it and run: pip install -r backend\requirements.txt"
}

$pyArgs = @(
    $DevPy,
    "--backend-port", "$BackendPort",
    "--frontend-port", "$FrontendPort",
    "--watch-ppid", "$PID"
)
if ($StrictPort) { $pyArgs += "--strict-port" }
if ($ResetDb) { $pyArgs += "--reset-db" }
if ($SkipBrowser) { $pyArgs += "--skip-browser" }

& $VenvPython @pyArgs
exit $LASTEXITCODE
