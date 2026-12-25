#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

mkdir -p bin archives

# Automatically download portable yt-dlp if not present
if [ ! -x "$APP_DIR/bin/yt-dlp" ] && ! command -v yt-dlp >/dev/null 2>&1; then
  echo "Setting up portable yt-dlp..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp -o "$APP_DIR/bin/yt-dlp" && chmod +x "$APP_DIR/bin/yt-dlp" || echo "Note: could not download yt-dlp right now; you can install it from the app's Tools tab."
  fi
fi

export HOST="${HOST:-127.0.0.1}"
export PORT="${PORT:-8080}"
echo "Starting Portable Web Archive at http://$HOST:$PORT"
exec python3 "$APP_DIR/server.py"
