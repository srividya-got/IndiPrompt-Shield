@echo off
cd /d "%~dp0"

echo Starting IndiPrompt Shield...

start "IndiPrompt Backend" cmd /k ".\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

start "IndiPrompt Frontend" cmd /k "cd frontend && npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort"

timeout /t 5 /nobreak >nul

start "" "http://127.0.0.1:5173/"

echo IndiPrompt Shield launched.
