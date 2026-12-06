@echo off
setlocal
chcp 65001 >nul
title SectorVein Dev Launcher

set "VENV_PY=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo [SectorVein] Backend virtualenv not found: %VENV_PY%
    echo Please create it and run: pip install -r backend\requirements.txt
    pause
    exit /b 1
)

"%VENV_PY%" "%~dp0scripts\dev.py" %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [SectorVein] Startup failed or exited abnormally ^(code %EXIT_CODE%^).
    pause
)
exit /b %EXIT_CODE%
