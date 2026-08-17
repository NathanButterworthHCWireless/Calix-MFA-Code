@echo off
REM ============================================================
REM  calixcode installer  -  run once on the mini PC
REM  Double-click this file. It sets up Python deps in a venv.
REM ============================================================
setlocal
cd /d "%~dp0"

echo ============================================
echo   calixcode installer
echo ============================================
echo.

REM --- 1. Check Python is available -------------------------------------
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python is not installed or not on PATH.
  echo.
  echo Install it, then run this installer again:
  echo     winget install -e --id Python.Python.3.12
  echo   or download: https://www.python.org/downloads/
  echo   IMPORTANT: tick "Add python.exe to PATH" during setup.
  echo.
  pause
  exit /b 1
)
for /f "delims=" %%v in ('python --version') do echo Found %%v

REM --- 2. Create the virtual environment -------------------------------
if exist ".venv\Scripts\python.exe" (
  echo Virtual environment already exists - reusing it.
) else (
  echo Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Failed to create the virtual environment.
    pause
    exit /b 1
  )
)

REM --- 3. Install dependencies -----------------------------------------
echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [ERROR] Dependency install failed. Check your internet connection.
  pause
  exit /b 1
)

REM --- 4. Make sure .env exists ----------------------------------------
if not exist ".env" (
  echo.
  echo No .env found - creating one from the template.
  copy ".env.example" ".env" >nul
  echo *** EDIT .env NOW *** and set CALIX_TOTP_SECRET and SLACK_SIGNING_SECRET.
)

REM --- 5. ngrok: check it's installed and configure the authtoken ------
where ngrok >nul 2>nul
if errorlevel 1 (
  echo.
  echo [NOTE] ngrok is not installed on this PC. Install it with:
  echo     winget install -e --id ngrok.ngrok
  echo   then run this installer again.
) else (
  echo ngrok is installed.
  REM Load .env to pick up the authtoken, then configure ngrok if present.
  for /f "usebackq tokens=1,* delims==" %%a in (`findstr /v "^#" ".env"`) do set "%%a=%%b"
  if not "%NGROK_AUTHTOKEN%"=="" (
    echo Configuring ngrok authtoken...
    ngrok config add-authtoken %NGROK_AUTHTOKEN%
  ) else (
    echo [NOTE] NGROK_AUTHTOKEN is blank in .env.
    echo   If you haven't already, run once:  ngrok config add-authtoken YOUR_TOKEN
  )
)

echo.
echo ============================================
echo   Install complete.
echo   Next: make sure .env is filled in, then
echo   double-click run.bat to start the watchdog.
echo ============================================
echo.
pause
