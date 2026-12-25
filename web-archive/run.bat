@echo off
setlocal
cd /d "%~dp0"

if not exist bin mkdir bin
if not exist archives mkdir archives

where yt-dlp >nul 2>nul
if errorlevel 1 (
  if not exist "bin\yt-dlp.exe" (
    echo Downloading portable yt-dlp.exe...
    curl -fsSL https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe -o "bin\yt-dlp.exe"
  )
)

if "%HOST%"=="" set HOST=127.0.0.1
if "%PORT%"=="" set PORT=8080
echo Starting Portable Web Archive at http://%HOST%:%PORT%
python server.py
