# Starts the calixcode watchdog, which owns and monitors the server and tunnel.
# Usage:  .\run.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Error "No venv found. Run: python -m venv .venv ; .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
}

if (-not (Test-Path ".\.env")) {
    Write-Error ".env is missing. Copy .env.example to .env and fill it in."
}

Write-Host "Starting the calixcode watchdog (Ctrl+C to stop)" -ForegroundColor Green
while ($true) {
    & .\.venv\Scripts\python.exe .\supervisor.py
    $watchdogExit = $LASTEXITCODE

    if ($watchdogExit -eq 0 -or $watchdogExit -eq 10) {
        exit 0
    }
    if ($watchdogExit -eq 2) {
        Write-Host "The watchdog found an invalid configuration. See logs\calixcode.log." -ForegroundColor Red
        exit 2
    }

    Write-Warning "The watchdog stopped unexpectedly (exit $watchdogExit). Restarting in 5 seconds."
    Start-Sleep -Seconds 5
}
