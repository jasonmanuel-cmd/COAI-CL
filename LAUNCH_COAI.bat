@echo off
title COAI Lead Scraper v5.0 - Bakersfield 661
color 0A
cls

echo ============================================================
echo   COAI Lead Scraper v5.0
echo   Chaotically Organized AI, LLC -- Bakersfield 661
echo ============================================================
echo.

:: Change to the folder where this BAT file lives (COAICL)
cd /d "%~dp0"

:: Check Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ from python.org
    pause
    exit /b 1
)

:: Install dependencies if needed
echo [1/3] Checking dependencies...
pip install -q -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)
echo       Done.
echo.

:: Give Flask 3 seconds to start before opening the browser
echo [2/3] Starting scraper engine...
start "" python coai_lead_scraper.py
timeout /t 3 /nobreak >nul

:: Open dashboard in browser -- localhost:5000 = same origin as API = NO CORS block
echo [3/3] Opening dashboard...
start "" "http://localhost:5000"

echo.
echo ============================================================
echo   Dashboard is running at: http://localhost:5000
echo   Close this window ONLY if you want to STOP the scraper.
echo ============================================================
echo.
pause
