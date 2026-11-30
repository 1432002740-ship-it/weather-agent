@echo off
title Weather Agent - close this window to stop
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Creating virtual environment...
    python -m venv .venv
    echo [2/2] Installing dependencies, please wait...
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)

echo.
echo Starting server... browser will open in a few seconds
echo Close this window to stop the server.
echo.

start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000"

.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

echo.
echo Server stopped. Press any key to close.
pause >nul
