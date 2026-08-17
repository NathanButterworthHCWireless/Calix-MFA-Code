@echo off
REM ============================================================
REM  calixcode launcher - double-click to start the watchdog.
REM  The watchdog owns the web server and tunnel and relaunches
REM  either one if it exits or repeatedly fails a health check.
REM ============================================================
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] Not installed yet. Double-click install.bat first.
  pause
  exit /b 1
)
if not exist ".env" (
  echo [ERROR] .env is missing. Copy .env.example to .env and fill it in.
  pause
  exit /b 1
)

echo.
echo ============================================
echo   calixcode watchdog is starting
echo   Server and tunnel will restart automatically.
echo   Leave this window open. Ctrl+C to stop.
echo ============================================
echo.
:start_watchdog
".venv\Scripts\python.exe" supervisor.py
set "CALIXCODE_EXIT=%ERRORLEVEL%"

if "%CALIXCODE_EXIT%"=="0" exit /b 0
if "%CALIXCODE_EXIT%"=="10" (
  echo.
  echo calixcode is already running. See logs\calixcode.log for details.
  timeout /t 5 >nul
  exit /b 0
)
if "%CALIXCODE_EXIT%"=="2" (
  echo.
  echo [ERROR] The watchdog found an invalid configuration.
  echo         See logs\calixcode.log for details.
  pause
  exit /b 2
)

echo.
echo [WARN] The watchdog stopped unexpectedly with exit code %CALIXCODE_EXIT%.
echo        Restarting it in 5 seconds. See logs\calixcode.log for details.
timeout /t 5 >nul
goto start_watchdog
