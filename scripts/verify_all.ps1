<#
.SYNOPSIS
    One-command automated verification harness for SectorVein (seed, static AST, doctor, pytest, vitest, tsc & vite build).
#>
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$BackendPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $BackendPy)) {
    $BackendPy = "python"
}

function Run-Step {
    param(
        [string]$Label,
        [scriptblock]$Action
    )
    Write-Host "`n==> $Label" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $Label (exit=$LASTEXITCODE)" -ForegroundColor Red
        exit $LASTEXITCODE
    }
    Write-Host "PASS: $Label" -ForegroundColor Green
}

Run-Step "1/7 Seed validator unit tests" {
    & $BackendPy (Join-Path $Root "scripts\test_validate_seed.py")
}

Run-Step "2/7 Seed data integrity gate (seed_ascend.json)" {
    & $BackendPy (Join-Path $Root "scripts\validate_seed.py") (Join-Path $Root "backend\data\seed_ascend.json")
}

Run-Step "3/7 Static AST quality & safety gates" {
    & $BackendPy (Join-Path $Root "scripts\check_static_gates.py")
}

Run-Step "4/7 Offline environment doctor" {
    & $BackendPy (Join-Path $Root "scripts\doctor.py") --offline
}

Run-Step "5/7 Backend pytest suite" {
    Push-Location (Join-Path $Root "backend")
    try {
        & $BackendPy -m pytest tests/ -v
    } finally {
        Pop-Location
    }
}

Run-Step "6/7 Frontend Vitest suite" {
    npm run test --prefix (Join-Path $Root "frontend")
}

Run-Step "7/7 Frontend TypeScript check & Vite production build" {
    npm run build --prefix (Join-Path $Root "frontend")
}

Write-Host "`nALL AUTOMATED GATES PASSED!" -ForegroundColor Green
exit 0
