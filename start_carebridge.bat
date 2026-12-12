@echo off
title CAREBRIDGE AI Launcher
cd /d "%~dp0"

echo Starting Ollama service...
start "" /MIN "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve

echo Starting CAREBRIDGE AI Backend on http://127.0.0.1:8000 ...
start "CAREBRIDGE Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

echo Starting CAREBRIDGE AI Frontend on http://localhost:5173 ...
start "CAREBRIDGE Frontend" cmd /k "npm --prefix frontend run dev -- --port 5173"

echo.
echo Both servers are launching. Open http://localhost:5173 in your browser.
pause
