<#
.SYNOPSIS
    Windows one-click launcher for Supply Chain Investment Research Workbench (FastAPI + Vite).

.DESCRIPTION
    Starts the local FastAPI backend (http://127.0.0.1:8000) and Vite frontend (http://127.0.0.1:5173)
    with clean health checks, optional clean-DB cold start (-ResetDb), and graceful Ctrl+C teardown.

.PARAMETER ResetDb
    Deletes backend\data\investment.db (and WAL/SHM files) before starting so the app performs a clean cold start from seed_ascend.json.

.PARAMETER SkipBrowser
    Do not automatically open http://127.0.0.1:5173/ in the default browser after startup.

.EXAMPLE
    .\scripts\dev.ps1
    .\scripts\dev.ps1 -ResetDb -SkipBrowser
#>
[CmdletBinding()]
param(
    [switch]$ResetDb,
    [switch]$SkipBrowser
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$VenvUvicorn = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$DbPath = Join-Path $BackendDir "data\investment.db"

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Supply Chain Investment Research Workbench (Windows Dev)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

if (-not (Test-Path $VenvPython) -or -not (Test-Path $VenvUvicorn)) {
    throw "Backend virtualenv not found at $BackendDir\.venv. Please create it and run: pip install -r backend\requirements.txt"
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "npm not found in PATH. Please install Node.js 18+."
}

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "[Setup] Installing frontend npm dependencies..." -ForegroundColor Yellow
    & npm install --prefix $FrontendDir
    if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
}

if ($ResetDb) {
    Write-Host "[ColdStart] Removing existing SQLite database for clean cold start..." -ForegroundColor Yellow
    foreach ($file in @($DbPath, "$DbPath-wal", "$DbPath-shm")) {
        if (Test-Path $file) {
            Remove-Item -Force $file
            Write-Host "  Removed: $file" -ForegroundColor DarkGray
        }
    }
}

# Validate seed before startup
Write-Host "[Gate] Validating seed_ascend.json..." -ForegroundColor Cyan
& $VenvPython (Join-Path $RepoRoot "scripts\validate_seed.py") (Join-Path $BackendDir "data\seed_ascend.json")
if ($LASTEXITCODE -ne 0) {
    throw "seed_ascend.json failed validation. Aborting startup."
}

$backendProc = $null
$frontendProc = $null

try {
    Write-Host "[1/2] Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
    $backendProc = Start-Process `
        -FilePath $VenvUvicorn `
        -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--app-dir", $BackendDir `
        -WorkingDirectory $RepoRoot `
        -NoNewWindow `
        -PassThru

    # Wait for /api/health
    $healthReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2
            if ($resp.status -eq "ok") {
                Write-Host "  Backend healthy: version=$($resp.version), themes=$($resp.themes_count), entities=$($resp.entities_count)" -ForegroundColor Green
                $healthReady = $true
                break
            }
        } catch {
            # retry
        }
    }
    if (-not $healthReady) {
        throw "Backend failed to become healthy within 15 seconds."
    }

    Write-Host "[2/2] Starting Vite frontend on http://127.0.0.1:5173 ..." -ForegroundColor Green
    $frontendProc = Start-Process `
        -FilePath "cmd.exe" `
        -ArgumentList "/c", "npm run dev --prefix `"$FrontendDir`"" `
        -WorkingDirectory $RepoRoot `
        -NoNewWindow `
        -PassThru

    $uiReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $uiResp = Invoke-WebRequest -Uri "http://127.0.0.1:5173/" -UseBasicParsing -TimeoutSec 2
            if ($uiResp.StatusCode -eq 200) {
                $uiReady = $true
                break
            }
        } catch {
            # retry
        }
    }
    if (-not $uiReady) {
        throw "Frontend Vite server failed to respond within 15 seconds."
    }

    Write-Host ""
    Write-Host "  Workbench ready: http://127.0.0.1:5173/" -ForegroundColor Cyan
    Write-Host "  API Docs:        http://127.0.0.1:8000/docs" -ForegroundColor DarkCyan
    Write-Host "  Press Ctrl+C to stop both services cleanly." -ForegroundColor DarkGray
    Write-Host ""

    if (-not $SkipBrowser) {
        Start-Process "http://127.0.0.1:5173/"
    }

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Seconds 1
    }
} finally {
    Write-Host ""
    Write-Host "[Shutdown] Stopping workbench services..." -ForegroundColor Yellow
    if ($frontendProc -and -not $frontendProc.HasExited) {
        Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($backendProc -and -not $backendProc.HasExited) {
        Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
    }
}
