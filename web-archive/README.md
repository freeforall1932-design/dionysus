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

## Security model

Read this before putting the server anywhere other than your own machine.

### Binding and authentication

The server binds `127.0.0.1` by default, so only this machine can reach it.
Binding any other address (`HOST=0.0.0.0 ./run.sh`) **requires**
`ARCHIVE_API_TOKEN`; the server refuses to start without it:

```bash
ARCHIVE_API_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" \
HOST=0.0.0.0 ./run.sh
```

With a token set, the API and the archived-content routes require either
`Authorization: Bearer <token>` or the `ARCHIVE_API_TOKEN` cookie. The UI
exchanges the token once at `/api/auth`, keeps it in session storage, and gets
an `HttpOnly; SameSite=Strict` cookie back — the token never appears in the URL.
The static UI shell stays readable so it can collect the token; nothing else
does.

### The address policy (no SSRF)

The crawler fetches a URL you paste and every link it finds. It **refuses
loopback, private, link-local, CGNAT, multicast and other non-routable
addresses** — `127.0.0.1`, `10/8`, `172.16/12`, `192.168/16`, `169.254.169.254`
(cloud metadata), and friends — so the archiver cannot be used to reach a
service on your own network or on the host it runs on.

* The check runs on **every hop**: the seed URL, every linked page, every
  asset, and every redirect in between.
* To archive a host on your own network on purpose, set
  `ARCHIVE_ALLOW_PRIVATE=1`. The UI shows the current setting under
  *Tools → status* (`allow_private_addresses`).
* **External engines are fail-closed:** wget and yt-dlp perform their own
  redirects and resource discovery, so they cannot enforce the per-hop policy
  above. They are refused unless `ARCHIVE_ALLOW_PRIVATE=1` is explicitly set.
  Use the default **python** engine for a default-deny crawl, including when
  the server is reachable from another machine.

### Cookies

A cookie header you paste is scoped to the seed host only: it is never sent to
another host, and it is stripped from exported manifests and job options.

### yt-dlp

`run.sh` / `run.bat` install a **pinned** yt-dlp release and verify its
SHA-256 against the hash published with that release before making it
executable (`fetch_ytdlp.py`). A mismatch installs nothing. The Tools tab does
the same, falling back to the same pinned version from PyPI.

**License:** yt-dlp is published under the Unlicense (public domain). Nothing
in this repository changes that, and the pinned version plus its SHA-256 are
recorded so a redistributor can state exactly which build they shipped.
Downloaded *media* keeps its own rights — archiving it is not a grant to
redistribute it.

## Configuration

Environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | Bind address. Any non-loopback address requires `ARCHIVE_API_TOKEN`. |
| `PORT` | `8080` | Listen port. |
| `ARCHIVE_API_TOKEN` | *(unset)* | Bearer token / cookie value required for a non-loopback bind. |
| `ARCHIVE_ALLOW_PRIVATE` | *(unset)* | `1` allows loopback/private fetching and enables the external wget/yt-dlp engines. |
| `MAX_WORKERS` | from `config.json` | Concurrent crawl jobs. |

`config.json` (optional; missing keys fall back to the defaults):

| Key | Default | Meaning |
|---|---|---|
| `host` / `port` | `127.0.0.1` / `8080` | Same as the environment variables above. |
| `max_workers` | `3` | Concurrent crawl jobs. |
| `default_engine` | `python` | `python` (per-hop address checks) or `wget` (requires `ARCHIVE_ALLOW_PRIVATE=1`). |
| `default_depth` | `2` | Default link depth for a new job. |
| `default_max_pages` | `25` | Default page budget for a new job. |
| `default_delay_ms` | `150` | Pause between requests. |
| `dedup_enabled` | `true` | Store each asset once and copy it for later jobs. |

## Storage

| What | Where |
|---|---|
| Archives (pages, assets, media) | `web-archive/archives/<job-id>/` |
| Job database | `web-archive/archives/archive.db` |
| Portable yt-dlp | `web-archive/bin/yt-dlp` |
| Exports | `web-archive/archives/<job-id>.zip` |

A job directory holds `files/` (rewritten HTML and assets), `media/` (yt-dlp
output), `manifest.json` and `session.json`. Deleting a job in the UI removes
its directory, its database rows and its ZIP.

## Troubleshooting

- **"Refusing to fetch a non-public address"** — the URL resolves to a
  loopback or private address. Use a public URL, or set
  `ARCHIVE_ALLOW_PRIVATE=1` if that is what you meant.
- **"Non-loopback archive serving requires ARCHIVE_API_TOKEN"** — set the
  token (see *Security model*) or bind `127.0.0.1`.
- **"yt-dlp is not installed"** — the download is blocked or the checksum did
  not match. Install yt-dlp yourself and put it on `PATH`, or in `bin/`.
- **A crawl finished with errors** — open the job and read its log; each
  failed URL is logged with the reason.

## Planned / Notes
- **Wayback Snapshot Rescue (#2)**: Optional future mode to paste a `web.archive.org` URL, recursively download linked pages/assets from that snapshot, strip the Wayback toolbar/URL prefixes, and rewrite links for clean offline browsing (with fallback to nearby timestamps for missing/error captures).
