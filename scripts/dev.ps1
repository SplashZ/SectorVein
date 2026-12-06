<#
.SYNOPSIS
    Windows one-click launcher for SectorVein (FastAPI + Vite).

.DESCRIPTION
    Starts the local FastAPI backend and Vite frontend with pre-flight port-conflict detection,
    automatic free-port fallback (or strict abort via -StrictPort), dynamic proxy wiring,
    fail-fast health checks, optional clean-DB cold start (-ResetDb), and full process-tree cleanup.

.PARAMETER BackendPort
    Preferred port for FastAPI backend (default: 8000).

.PARAMETER FrontendPort
    Preferred port for Vite frontend (default: 5173).

.PARAMETER StrictPort
    Fail immediately if preferred ports are already occupied instead of auto-selecting free ports.

.PARAMETER ResetDb
    Deletes backend\data\investment.db (and WAL/SHM files) before starting so the app performs a clean cold start.

.PARAMETER SkipBrowser
    Do not automatically open the SectorVein URL in the default browser after startup.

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
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$VenvUvicorn = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$DbPath = Join-Path $BackendDir "data\investment.db"

function Test-PortBindable {
    param([int]$Port)
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($listener) {
            try { $listener.Stop() } catch {}
        }
    }
}

function Get-PortOccupier {
    param([int]$Port)
    try {
        $conn = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($conn) {
            $ownerPid = [int]$conn.OwningProcess
            $procName = "unknown"
            try {
                $procObj = Get-Process -Id $ownerPid -ErrorAction SilentlyContinue
                if ($procObj) { $procName = $procObj.ProcessName }
            } catch {}
            return [pscustomobject]@{
                Pid = $ownerPid
                ProcessName = $procName
                LocalAddress = $conn.LocalAddress
            }
        }
    } catch {
        # Fallback below if Get-NetTCPConnection is restricted
    }
    if (-not (Test-PortBindable -Port $Port)) {
        return [pscustomobject]@{
            Pid = 0
            ProcessName = "unknown"
            LocalAddress = "127.0.0.1"
        }
    }
    return $null
}

function Resolve-AvailablePort {
    param(
        [int]$PreferredPort,
        [string]$ServiceName,
        [int[]]$ExcludePorts = @(),
        [switch]$Strict
    )
    $firstOccupier = $null
    for ($offset = 0; $offset -le 50; $offset++) {
        $candidate = $PreferredPort + $offset
        if ($ExcludePorts -contains $candidate) { continue }
        $occupier = Get-PortOccupier -Port $candidate
        if (-not $occupier -and (Test-PortBindable -Port $candidate)) {
            if ($offset -gt 0 -and $firstOccupier) {
                Write-Host "  [Port] $ServiceName preferred port $PreferredPort is occupied by $($firstOccupier.ProcessName) (PID $($firstOccupier.Pid)); auto-selected free port $candidate." -ForegroundColor Yellow
            }
            return $candidate
        }
        if ($offset -eq 0) {
            $firstOccupier = $occupier
            if ($Strict) {
                $who = if ($occupier -and $occupier.Pid -gt 0) { "$($occupier.ProcessName) (PID $($occupier.Pid))" } else { "another process" }
                throw "$ServiceName port $PreferredPort is already in use by $who. Free the port, pass -${ServiceName}Port <port>, or omit -StrictPort for automatic port fallback."
            }
        }
    }
    throw "Could not find a free port for $ServiceName near $PreferredPort (checked $PreferredPort..$($PreferredPort + 50))."
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) { return }
    try {
        & taskkill /PID $ProcessId /T /F 2>$null | Out-Null
    } catch {}
    try {
        Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
    } catch {}
}

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  SectorVein · 产业链投研图谱工作台 (Windows Dev)" -ForegroundColor Cyan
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
            try {
                Remove-Item -Force $file
                Write-Host "  Removed: $file" -ForegroundColor DarkGray
            } catch {
                throw "Failed to remove $file because another process (e.g. a running SectorVein backend) is holding it open. Stop existing backend processes before using -ResetDb."
            }
        }
    }
}

# Validate seed before startup
Write-Host "[Gate] Validating seed_ascend.json..." -ForegroundColor Cyan
& $VenvPython (Join-Path $RepoRoot "scripts\validate_seed.py") (Join-Path $BackendDir "data\seed_ascend.json")
if ($LASTEXITCODE -ne 0) {
    throw "seed_ascend.json failed validation. Aborting startup."
}

# Resolve conflict-free ports BEFORE launching either service
$ResolvedBackendPort = Resolve-AvailablePort -PreferredPort $BackendPort -ServiceName "Backend" -Strict:$StrictPort
$ResolvedFrontendPort = Resolve-AvailablePort -PreferredPort $FrontendPort -ServiceName "Frontend" -ExcludePorts @($ResolvedBackendPort) -Strict:$StrictPort

$BackendUrl = "http://127.0.0.1:$ResolvedBackendPort"
$FrontendUrl = "http://127.0.0.1:$ResolvedFrontendPort"

$backendProc = $null
$frontendProc = $null
$previousApiTarget = $env:VITE_API_TARGET

try {
    Write-Host "[1/2] Starting FastAPI backend on $BackendUrl ..." -ForegroundColor Green
    $backendProc = Start-Process `
        -FilePath $VenvUvicorn `
        -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "$ResolvedBackendPort", "--app-dir", $BackendDir `
        -WorkingDirectory $RepoRoot `
        -NoNewWindow `
        -PassThru

    # Wait for /api/health (fail-fast if backend process exits early)
    $healthReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($backendProc.HasExited) {
            throw "Backend process exited unexpectedly with code $($backendProc.ExitCode) while binding $BackendUrl."
        }
        Start-Sleep -Milliseconds 500
        try {
            $resp = Invoke-RestMethod -Uri "$BackendUrl/api/health" -TimeoutSec 2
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
        throw "Backend failed to become healthy on $BackendUrl within 15 seconds."
    }

    Write-Host "[2/2] Starting Vite frontend on $FrontendUrl (proxy -> $BackendUrl) ..." -ForegroundColor Green
    $env:VITE_API_TARGET = $BackendUrl
    $frontendProc = Start-Process `
        -FilePath "cmd.exe" `
        -ArgumentList "/c", "npm run dev --prefix `"$FrontendDir`" -- --port $ResolvedFrontendPort --strictPort" `
        -WorkingDirectory $RepoRoot `
        -NoNewWindow `
        -PassThru

    $uiReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($frontendProc.HasExited) {
            throw "Frontend Vite process exited unexpectedly with code $($frontendProc.ExitCode) while binding $FrontendUrl."
        }
        Start-Sleep -Milliseconds 500
        try {
            $uiResp = Invoke-WebRequest -Uri "$FrontendUrl/" -UseBasicParsing -TimeoutSec 2
            if ($uiResp.StatusCode -eq 200) {
                $uiReady = $true
                break
            }
        } catch {
            # retry
        }
    }
    if (-not $uiReady) {
        throw "Frontend Vite server failed to respond on $FrontendUrl within 15 seconds."
    }

    Write-Host ""
    Write-Host "  SectorVein ready: $FrontendUrl/" -ForegroundColor Cyan
    Write-Host "  API Docs:        $BackendUrl/docs" -ForegroundColor DarkCyan
    Write-Host "  Press Ctrl+C to stop both services cleanly." -ForegroundColor DarkGray
    Write-Host ""

    if (-not $SkipBrowser) {
        Start-Process "$FrontendUrl/"
    }

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Seconds 1
    }
} finally {
    if ($null -eq $previousApiTarget) {
        Remove-Item Env:VITE_API_TARGET -ErrorAction SilentlyContinue
    } else {
        $env:VITE_API_TARGET = $previousApiTarget
    }
    Write-Host ""
    Write-Host "[Shutdown] Stopping SectorVein process trees..." -ForegroundColor Yellow
    if ($frontendProc) {
        Stop-ProcessTree -ProcessId $frontendProc.Id
    }
    if ($backendProc) {
        Stop-ProcessTree -ProcessId $backendProc.Id
    }
}
