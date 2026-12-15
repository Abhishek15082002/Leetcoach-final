@echo off
REM Double-click this file to start LeetCoach. It opens Docker, then your browser.
cd /d "%~dp0"

echo.
echo [1/3] Checking Docker...
docker info >nul 2>&1
if errorlevel 1 (
  echo       Opening Docker Desktop. This can take a minute or two.
  docker desktop start
)

echo.
echo [2/3] Starting the database, Redis and the worker...
docker compose up -d --wait
if errorlevel 1 (
  echo.
  echo  X  Docker isn't ready. Open Docker Desktop, wait for "Engine running",
  echo     then double-click this file again.
  pause
  exit /b 1
)

echo.
echo [3/3] Starting the website...
echo.
echo     It opens in your browser by itself:  http://127.0.0.1:8000
echo     Keep this window open. To stop LeetCoach, close it.
echo.
cd backend
.venv\Scripts\python -m alembic upgrade head
if errorlevel 1 (
  echo  X  Could not update the database. Copy the message above and ask for help.
  pause
  exit /b 1
)
start "" /min cmd /c "ping -n 7 127.0.0.1 >nul & start http://127.0.0.1:8000"
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
pause
