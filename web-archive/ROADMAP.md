# Portable Web Archive — Full Architecture & Roadmap

Informed by proven open-source archivers (`ArchiveBox`, `HTTrack`, `Browsertrix`, `Wayback-Archive`, `VoxDroid/KemonoDownloader`, and `Yuvi9587/Kemono-Downloader`).

## Implemented (Current v1.5)
- Clean, zero-dependency Python 3 server (`server.py`) + portable browser UI (`static/index.html`)
- Two crawler engines: **Built-in Recursive BFS (Python)** and **`wget` Mirror Mode**
- Offline link rewriting + built-in offline viewer (`/view/<job_id>/...`)
- SQLite metadata index + full-text search across titles, URLs, and extracted body text
- Tags, inline tag editing, and URL include/exclude filters
- Bulk / RSS / Netscape bookmarks import
- Portable `yt-dlp` detection (`bin/yt-dlp` first, then system `PATH`) + one-click install button
- One-click `.zip` export per archive job
- Portable launcher (`run.sh`)

## Phase 1 — Rock-Solid Core (Zero New Dependencies)
- **Worker queue & concurrency cap**: Prevent bulk imports from hammering the network simultaneously
- **Pause / Resume / Retry failed URLs**: Persist crawl queue in SQLite for session recovery
- **SHA-256 content deduplication**: Skip identical files across pages/archives (optional keep-duplicates toggle)
- **File-type modes**: `All`, `Images/GIFs`, `Videos`, `Archives`, `Audio`, `Links Only` (from Kemono-Downloader)
- **Skip by keyword & min file size**: e.g. exclude files smaller than X KB/MB or matching keywords
- **Cookies / auth support**: Paste cookie header or upload `cookies.txt`
- **External links log**: Separate view for discovered external links
- **Rate limiting, redirects, canonical URL dedup, `srcset` & CSS `url(...)` rewriting**
- **Offline viewer sandboxing**: Serve archived HTML with CSP / sandboxed `<iframe>`
- **Windows launcher (`run.bat`) & `config.json`** for true cross-platform portability

## Phase 2 — Complete Media & Gallery Support
- **`yt-dlp` presets**: Best MP4, 720p, Audio MP3, subtitles toggle, cookies, run on discovered media links
- **Built-in Media gallery** inside each archive detail view
- **`ffmpeg` check** for stream merging
- **Optional `gallery-dl` plugin** (inspired by `downloader_factory.py` pattern)

## Phase 3 — Pro Archiving (Optional Heavy Tools)
- **Headless browser mode** (Playwright/Chromium) for JS-heavy SPAs, PDF, and PNG screenshots
- **SingleFile HTML & WARC/WACZ** export
- **Scheduled re-crawls** & change detection
- **Wayback Snapshot Rescue (#2)**: Download & clean `web.archive.org` snapshots for offline browsing
- **Browser extension hook** (inspired by `VoxDroid/KemonoDownloader`)
