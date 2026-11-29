@echo off
REM Double-click this file to start LeetCoach's backend.
REM Needs Docker Desktop open ("Engine running") first.
cd /d "%~dp0"

echo.
echo [1/2] Starting database, Redis and worker in Docker...
docker compose up -d --wait
if errorlevel 1 (
  echo.
  echo  X  Docker isn't running. Open Docker Desktop, wait for "Engine running",
  echo     then double-click this file again.
  pause
  exit /b 1
)

echo.
echo [2/2] Starting the API...
echo.
echo     Open this in your browser:  http://127.0.0.1:8000/docs
echo     To stop: close this window, or press Ctrl+C
echo.
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
pause
