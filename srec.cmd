@echo off
setlocal
cd /d "%~dp0"
if not exist "..\runtime\venv\Scripts\python.exe" (
    echo Run py -3.12 -X utf8 scripts\deploy.py first.
    exit /b 1
)
if "%~1"=="" (
    "..\runtime\venv\Scripts\python.exe" -X utf8 -m scripts.windows start
    if errorlevel 1 pause
) else (
    "..\runtime\venv\Scripts\python.exe" -X utf8 -m scripts.windows "%~1"
)
