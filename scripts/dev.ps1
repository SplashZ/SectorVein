<#
.SYNOPSIS
    Windows one-click launcher for SectorVein (FastAPI + Vite).

.DESCRIPTION
    Starts the local FastAPI backend and Vite frontend with:
    - Pre-flight port-conflict detection & automatic free-port fallback (or -StrictPort abort)
    - Dynamic Vite proxy & CORS wiring
    - Fail-fast health checks
    - Clean Ctrl+C shutdown AND Windows Kernel Job Object (KILL_ON_JOB_CLOSE) guarantee:
      closing the terminal window via the [X] button or force-closing the shell automatically
      terminates all backend (uvicorn/python) and frontend (cmd/npm/node/vite) child processes.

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
    .\start.bat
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

# Win32 Job Object with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE (0x2000):
# Guarantees that even if the terminal window is closed via [X] (CTRL_CLOSE_EVENT) or killed abruptly,
# the Windows kernel immediately terminates every assigned child & grandchild process (uvicorn + node/vite).
if (-not ("SectorVein.ProcessJob" -as [type])) {
    Add-Type -Language CSharp -TypeDefinition @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace SectorVein {
    public sealed class ProcessJob : IDisposable {
        private IntPtr _handle;
        private bool _disposed;

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_BASIC_LIMIT_INFORMATION {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct IO_COUNTERS {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION {
            public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
            public IO_COUNTERS IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }

        private const int JobObjectExtendedLimitInformation = 9;
        private const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000;

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool SetInformationJobObject(
            IntPtr hJob,
            int infoType,
            IntPtr lpJobObjectInfo,
            uint cbJobObjectInfoLength);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr hObject);

        public ProcessJob() {
            _handle = CreateJobObject(IntPtr.Zero, null);
            if (_handle == IntPtr.Zero) return;

            var info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            int length = Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION));
            IntPtr ptr = Marshal.AllocHGlobal(length);
            try {
                Marshal.StructureToPtr(info, ptr, false);
                SetInformationJobObject(_handle, JobObjectExtendedLimitInformation, ptr, (uint)length);
            } finally {
                Marshal.FreeHGlobal(ptr);
            }
        }

        public bool AddProcess(Process proc) {
            if (_disposed || _handle == IntPtr.Zero || proc == null) return false;
            try {
                if (proc.HasExited) return false;
                return AssignProcessToJobObject(_handle, proc.Handle);
            } catch {
                return false;
            }
        }

        public void Dispose() {
            if (_disposed) return;
            _disposed = true;
            if (_handle != IntPtr.Zero) {
                CloseHandle(_handle);
                _handle = IntPtr.Zero;
            }
        }
    }

    public static class SignalGuard {
        public static volatile bool CancelRequested = false;
        private static bool _installed = false;

        public static void Install() {
            CancelRequested = false;
            if (_installed) return;
            _installed = true;
            Console.CancelKeyPress += (sender, e) => {
                e.Cancel = true;
                CancelRequested = true;
            };
        }
    }
}
"@
}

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

$processJob = [SectorVein.ProcessJob]::new()
$backendProc = $null
$frontendProc = $null
$previousApiTarget = $env:VITE_API_TARGET
$previousTreatCtrlC = $false
$useRawCtrlCKey = $false

# Install pure-C# CancelKeyPress handler (thread-safe, no PowerShell runspace crash)
# Plus TreatControlCAsInput when attached to an interactive console so start.bat never prompts "Terminate batch job (Y/N)?"
[SectorVein.SignalGuard]::Install()
try {
    if (-not [Console]::IsInputRedirected) {
        $previousTreatCtrlC = [Console]::TreatControlCAsInput
        [Console]::TreatControlCAsInput = $true
        $useRawCtrlCKey = $true
    }
} catch {
    $useRawCtrlCKey = $false
}

function Test-CancelRequested {
    if ([SectorVein.SignalGuard]::CancelRequested) { return $true }
    if ($useRawCtrlCKey) {
        try {
            while ([Console]::KeyAvailable) {
                $key = [Console]::ReadKey($true)
                if (($key.Modifiers -band [ConsoleModifiers]::Control) -and $key.Key -eq [ConsoleKey]::C) {
                    [SectorVein.SignalGuard]::CancelRequested = $true
                    return $true
                }
            }
        } catch {}
    }
    return $false
}

try {
    Write-Host "[1/2] Starting FastAPI backend on $BackendUrl ..." -ForegroundColor Green
    $backendProc = Start-Process `
        -FilePath $VenvUvicorn `
        -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "$ResolvedBackendPort", "--app-dir", $BackendDir `
        -WorkingDirectory $RepoRoot `
        -NoNewWindow `
        -PassThru
    $null = $processJob.AddProcess($backendProc)

    # Wait for /api/health (fail-fast if backend process exits early)
    $healthReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        if (Test-CancelRequested) { break }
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
    if (-not (Test-CancelRequested) -and -not $healthReady) {
        throw "Backend failed to become healthy on $BackendUrl within 15 seconds."
    }

    if (-not (Test-CancelRequested)) {
        Write-Host "[2/2] Starting Vite frontend on $FrontendUrl (proxy -> $BackendUrl) ..." -ForegroundColor Green
        $env:VITE_API_TARGET = $BackendUrl
        $frontendProc = Start-Process `
            -FilePath "cmd.exe" `
            -ArgumentList "/c", "npm run dev --prefix `"$FrontendDir`" -- --port $ResolvedFrontendPort --strictPort" `
            -WorkingDirectory $RepoRoot `
            -NoNewWindow `
            -PassThru
        $null = $processJob.AddProcess($frontendProc)

        $uiReady = $false
        for ($i = 0; $i -lt 30; $i++) {
            if (Test-CancelRequested) { break }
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
        if (-not (Test-CancelRequested) -and -not $uiReady) {
            throw "Frontend Vite server failed to respond on $FrontendUrl within 15 seconds."
        }
    }

    if (-not (Test-CancelRequested)) {
        Write-Host ""
        Write-Host "  SectorVein ready: $FrontendUrl/" -ForegroundColor Cyan
        Write-Host "  API Docs:        $BackendUrl/docs" -ForegroundColor DarkCyan
        Write-Host "  说明：关闭浏览器标签或窗口不会停止服务；按 Ctrl+C 或直接关闭本命令行窗口将自动停止全部服务。" -ForegroundColor DarkGray
        Write-Host ""

        if (-not $SkipBrowser) {
            # Launch via explorer.exe so browser is 100% detached from this console & Job Object
            Start-Process -FilePath "explorer.exe" -ArgumentList "$FrontendUrl/"
        }

        while (-not (Test-CancelRequested) -and -not $backendProc.HasExited -and -not $frontendProc.HasExited) {
            Start-Sleep -Milliseconds 200
        }
    }
} finally {
    if ($useRawCtrlCKey) {
        try { [Console]::TreatControlCAsInput = $previousTreatCtrlC } catch {}
    }
    if ($null -eq $previousApiTarget) {
        Remove-Item Env:VITE_API_TARGET -ErrorAction SilentlyContinue
    } else {
        $env:VITE_API_TARGET = $previousApiTarget
    }
    Write-Host ""
    Write-Host "[Shutdown] Stopping SectorVein services cleanly..." -ForegroundColor Yellow
    if ($processJob) {
        $processJob.Dispose()
    }
    if ($frontendProc) {
        Stop-ProcessTree -ProcessId $frontendProc.Id
    }
    if ($backendProc) {
        Stop-ProcessTree -ProcessId $backendProc.Id
    }
    Write-Host "[Shutdown] All SectorVein services stopped." -ForegroundColor DarkGray
}
