#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

mkdir -p bin archives

# Automatically install a pinned, checksum-verified portable yt-dlp if not present.
# The download is verified before it is made executable: see fetch_ytdlp.py.
if [ ! -x "$APP_DIR/bin/yt-dlp" ] && ! command -v yt-dlp >/dev/null 2>&1; then
  echo "Setting up portable yt-dlp (pinned, checksum-verified)..."
  python3 "$APP_DIR/fetch_ytdlp.py" --dest "$APP_DIR/bin" \
    || echo "Note: could not install yt-dlp right now; you can install it from the app's Tools tab."
fi

export HOST="${HOST:-127.0.0.1}"
export PORT="${PORT:-8080}"
echo "Starting Portable Web Archive at http://$HOST:$PORT"
exec python3 "$APP_DIR/server.py"
