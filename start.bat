@echo off
setlocal
chcp 65001 >nul
title SectorVein Dev Launcher

powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\dev.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [SectorVein] Startup failed or exited abnormally ^(code %EXIT_CODE%^).
    pause
)
exit /b %EXIT_CODE%
