@echo off
title COAI — First Time Setup
color 0B

echo.
echo  ============================================================
echo   COAI SETUP — Creating COAICL Folder on Desktop
echo   Chaotically Organized AI ^| Jason Robert Manuel ^| 661
echo  ============================================================
echo.

:: ── SET DESTINATION ──────────────────────────────────────────
set "DEST=%USERPROFILE%\Desktop\COAICL"
set "SRC=%~dp0"

echo  Destination : %DEST%
echo  Source      : %SRC%
echo.

:: ── CREATE FOLDER ─────────────────────────────────────────────
if not exist "%DEST%" (
    mkdir "%DEST%"
    echo  [OK] Created Desktop\COAICL
) else (
    echo  [OK] Desktop\COAICL already exists
)

:: ── COPY ALL FILES ────────────────────────────────────────────
echo.
echo  [COPY] Copying files...

set FILES=coai_lead_scraper.py coai_dashboard.html LAUNCH_COAI.bat requirements.txt COAI_SCRAPER_SETUP.md

for %%F in (%FILES%) do (
    if exist "%SRC%%%F" (
        copy /Y "%SRC%%%F" "%DEST%\%%F" >nul
        echo    Copied: %%F
    ) else (
        echo    [SKIP] Not found: %%F
    )
)

:: ── COPY CREDENTIALS IF PRESENT ───────────────────────────────
if exist "%SRC%google_credentials.json" (
    copy /Y "%SRC%google_credentials.json" "%DEST%\google_credentials.json" >nul
    echo    Copied: google_credentials.json
) else (
    echo    [NOTE] google_credentials.json not found yet.
    echo          Add it to Desktop\COAICL when ready ^(see Setup Guide^).
)

:: ── CREATE DESKTOP SHORTCUT ───────────────────────────────────
echo.
echo  [SHORTCUT] Creating desktop shortcut for LAUNCH_COAI.bat...

set "SHORTCUT=%USERPROFILE%\Desktop\COAI Launch.lnk"
set "TARGET=%DEST%\LAUNCH_COAI.bat"
set "ICON=%SystemRoot%\System32\shell32.dll"

powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell; ^
   $sc = $ws.CreateShortcut('%SHORTCUT%'); ^
   $sc.TargetPath = '%TARGET%'; ^
   $sc.WorkingDirectory = '%DEST%'; ^
   $sc.Description = 'COAI Lead Scraper — Chaotically Organized AI'; ^
   $sc.IconLocation = '%ICON%,13'; ^
   $sc.Save()" 2>nul

if exist "%SHORTCUT%" (
    echo  [OK] Shortcut created: "COAI Launch" on Desktop
) else (
    echo  [SKIP] Shortcut creation skipped ^(run as admin to enable^)
)

:: ── DONE ─────────────────────────────────────────────────────
echo.
echo  ============================================================
echo   SETUP COMPLETE
echo.
echo   Folder  : %DEST%
echo   Launch  : Double-click "COAI Launch" on your Desktop
echo             OR open Desktop\COAICL\LAUNCH_COAI.bat
echo.
echo   Next step: Add google_credentials.json to COAICL folder
echo              then double-click COAI Launch to go live.
echo  ============================================================
echo.

:: Open the folder so Jay can see it
explorer "%DEST%"

pause >nul
