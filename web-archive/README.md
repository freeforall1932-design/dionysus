# Portable Web Archive

A simple, self-contained, all-in-one web archiver with a clean browser UI, recursive link crawling, offline replay, ZIP export, and optional **yt-dlp** media extraction.

## Features
- **Recursive crawling**: Paste a link and follow linked pages, links of linked pages, and so on (configurable depth, max pages, and same-domain filter).
- **Offline replay**: Saves HTML, CSS, JS, and images locally and rewrites links so you can browse saved archives offline.
- **Portable yt-dlp**: Automatically checks `bin/yt-dlp` first (and falls back to system `yt-dlp`), with a one-click status/install tab in the UI.
- **Zero Python dependencies**: Runs on Python 3.10+ standard library only (`sqlite3`, `http.server`, `urllib`, `html.parser`, `zipfile`).
- **One-click ZIP export**: Download any archive job as a portable `.zip` file.

## Run
```bash
chmod +x web-archive/run.sh
./web-archive/run.sh
```
Or directly:
```bash
python3 web-archive/server.py
```
Then open `http://localhost:8080`.

## Planned / Notes
- **Wayback Snapshot Rescue (#2)**: Optional future mode to paste a `web.archive.org` URL, recursively download linked pages/assets from that snapshot, strip the Wayback toolbar/URL prefixes, and rewrite links for clean offline browsing (with fallback to nearby timestamps for missing/error captures).
