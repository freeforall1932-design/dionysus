@echo off
setlocal
cd /d "%~dp0"

if not exist bin mkdir bin
if not exist archives mkdir archives

where yt-dlp >nul 2>nul
if errorlevel 1 (
  if not exist "bin\yt-dlp.exe" (
    echo Installing portable yt-dlp.exe ^(pinned, checksum-verified^)...
    python fetch_ytdlp.py --dest bin
    if errorlevel 1 echo Note: could not install yt-dlp right now; you can install it from the app's Tools tab.
  )
)

if "%HOST%"=="" set HOST=127.0.0.1
if "%PORT%"=="" set PORT=8080
echo Starting Portable Web Archive at http://%HOST%:%PORT%
python server.py
