"""Recursive web archiving engine with Python BFS, wget mirror mode, search, and yt-dlp."""

from __future__ import annotations

import collections
from concurrent.futures import Future, ThreadPoolExecutor
import hashlib
import html
import html.parser
import json
import mimetypes
import os
import posixpath
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from utils import (
    get_app_base_path,
    prepare_cookie_header,
    sha256_bytes,
)

APP_DIR = get_app_base_path()
ARCHIVES_DIR = APP_DIR / "archives"
BIN_DIR = APP_DIR / "bin"
DB_PATH = ARCHIVES_DIR / "archive.db"

USER_AGENT = (
    "Mozilla/5.0 (compatible; PortableWebArchive/1.0; +https://localhost/web-archive)"
)


def find_ytdlp() -> str | None:
    """Return path to yt-dlp binary (portable bin/ first, then system PATH)."""
    for candidate in (BIN_DIR / "yt-dlp", BIN_DIR / "yt-dlp.exe"):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("yt-dlp")


def get_ytdlp_version() -> str | None:
    path = find_ytdlp()
    if not path:
        return None
    try:
        res = subprocess.run(
            [path, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return None


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def ensure_storage() -> None:
    ARCHIVES_DIR.mkdir(parents=True, exist_ok=True)
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                seed_url TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at REAL NOT NULL,
                finished_at REAL,
                options_json TEXT NOT NULL,
                pages_saved INTEGER DEFAULT 0,
                assets_saved INTEGER DEFAULT 0,
                media_saved INTEGER DEFAULT 0,
                errors INTEGER DEFAULT 0,
                queued INTEGER DEFAULT 0,
                bytes_saved INTEGER DEFAULT 0,
                title TEXT DEFAULT '',
                tags TEXT DEFAULT '',
                engine TEXT DEFAULT 'python'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                url TEXT NOT NULL,
                local_path TEXT NOT NULL,
                depth INTEGER NOT NULL,
                content_type TEXT DEFAULT '',
                status_code INTEGER DEFAULT 0,
                title TEXT DEFAULT '',
                size_bytes INTEGER DEFAULT 0,
                created_at REAL NOT NULL,
                text_excerpt TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                ts REAL NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS file_hashes (
                sha256 TEXT PRIMARY KEY,
                local_path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                hits INTEGER DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS external_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                source_url TEXT NOT NULL,
                target_url TEXT NOT NULL
            )
            """
        )
        # Safe migrations for existing databases
        _ensure_column(conn, "jobs", "tags", "TEXT DEFAULT ''")
        _ensure_column(conn, "jobs", "engine", "TEXT DEFAULT 'python'")
        _ensure_column(conn, "pages", "text_excerpt", "TEXT DEFAULT ''")
        conn.commit()


def db_exec(sql: str, params: tuple[Any, ...] = ()) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(sql, params)
        conn.commit()


def db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def add_log(job_id: str, level: str, message: str) -> None:
    db_exec(
        "INSERT INTO logs (job_id, ts, level, message) VALUES (?, ?, ?, ?)",
        (job_id, time.time(), level, message[:500]),
    )


def html_to_text(raw_html: str, max_len: int = 12000) -> str:
    """Strip scripts, styles, and tags into searchable plain text."""
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return " ".join(cleaned.split())[:max_len]


def normalize_url(raw: str) -> str | None:
    s = raw.strip()
    if not s:
        return None
    if not s.startswith(("http://", "https://")):
        if "." in s and " " not in s:
            s = "https://" + s
        else:
            return None
    parsed = urllib.parse.urlparse(s)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return urllib.parse.urldefrag(s)[0]


def extract_urls_from_text(content: str) -> list[str]:
    """Extract unique HTTP(S) URLs from plain text, Netscape bookmarks HTML, or RSS/Atom XML."""
    found: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        u = normalize_url(raw)
        if u and u not in seen:
            seen.add(u)
            found.append(u)

    stripped = content.strip()
    # Try RSS / Atom XML first if it looks like XML
    if stripped.startswith("<?xml") or "<rss" in stripped[:400].lower() or "<feed" in stripped[:400].lower():
        try:
            root = ET.fromstring(stripped)
            for elem in root.iter():
                tag = elem.tag.split("}")[-1].lower()
                if tag == "link":
                    href = elem.attrib.get("href")
                    if href:
                        _add(href)
                    elif elem.text:
                        _add(elem.text)
            if found:
                return found
        except ET.ParseError:
            pass

    # Extract href="..." (Netscape bookmarks / HTML)
    for m in re.finditer(r'href=["\'](https?://[^"\']+)["\']', content, flags=re.IGNORECASE):
        _add(m.group(1))

    # Extract bare URLs from plain text lines
    for m in re.finditer(r'https?://[^\s<>"\')]+', content):
        _add(m.group(0))

    return found


def fetch_rss_urls(feed_url: str) -> list[str]:
    norm = normalize_url(feed_url)
    if not norm:
        return []
    req = urllib.request.Request(norm, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read(5 * 1024 * 1024).decode("utf-8", errors="replace")
    return extract_urls_from_text(raw)


def url_matches_filters(url: str, include_pattern: str, exclude_pattern: str) -> bool:
    """Return True if URL passes include/exclude substring-or-regex patterns."""
    inc = (include_pattern or "").strip()
    exc = (exclude_pattern or "").strip()
    if inc:
        tokens = [t.strip() for t in inc.split(",") if t.strip()]
        if tokens and not any(t.lower() in url.lower() for t in tokens):
            return False
    if exc:
        tokens = [t.strip() for t in exc.split(",") if t.strip()]
        if any(t.lower() in url.lower() for t in tokens):
            return False
    return True


class LinkExtractor(html.parser.HTMLParser):
    """Extract page links, assets, and <title> from HTML."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: list[str] = []
        self.assets: list[str] = []
        self.media: list[str] = []
        self.in_title = False
        self.title_parts: list[str] = []

    def _resolve(self, raw: str | None) -> str | None:
        if not raw:
            return None
        raw = raw.strip()
        if not raw or raw.startswith(("#", "mailto:", "javascript:", "data:", "tel:")):
            return None
        joined = urllib.parse.urljoin(self.base_url, raw)
        parsed = urllib.parse.urlparse(joined)
        if parsed.scheme not in ("http", "https"):
            return None
        return urllib.parse.urldefrag(joined)[0]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        tag = tag.lower()
        if tag == "title":
            self.in_title = True
        elif tag == "a":
            u = self._resolve(attr_map.get("href"))
            if u:
                self.links.append(u)
        elif tag in ("img", "script"):
            u = self._resolve(attr_map.get("src"))
            if u:
                self.assets.append(u)
        elif tag == "link":
            rel = (attr_map.get("rel") or "").lower()
            if any(k in rel for k in ("stylesheet", "icon", "preload", "apple-touch-icon")):
                u = self._resolve(attr_map.get("href"))
                if u:
                    self.assets.append(u)
        elif tag in ("video", "audio", "source"):
            u = self._resolve(attr_map.get("src"))
            if u:
                self.media.append(u)
                self.assets.append(u)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)

    @property
    def title(self) -> str:
        return " ".join("".join(self.title_parts).split())[:180]


def safe_local_path(url: str, content_type: str = "", is_html: bool = False) -> str:
    """Map a URL to a clean, portable relative path inside files/."""
    parsed = urllib.parse.urlparse(url)
    host = re.sub(r"[^a-zA-Z0-9._-]", "_", parsed.netloc or "unknown")
    path = parsed.path or "/"
    if path.endswith("/"):
        path = path + "index.html"
    segments = [re.sub(r"[^a-zA-Z0-9._-]", "_", s) for s in path.split("/") if s and s != ".."]
    if not segments:
        segments = ["index.html"]
    rel = posixpath.join(host, *segments)
    _, ext = posixpath.splitext(rel)
    if not ext:
        if is_html or "text/html" in content_type:
            rel = rel + ".html"
        else:
            guessed = mimetypes.guess_extension((content_type or "").split(";")[0].strip())
            if guessed:
                rel = rel + guessed
    if parsed.query:
        qhash = hashlib.sha1(parsed.query.encode("utf-8")).hexdigest()[:8]
        b, e = posixpath.splitext(rel)
        rel = f"{b}_{qhash}{e}"
    return rel


def rewrite_html_links(
    content: str,
    page_url: str,
    page_local_path: str,
    url_to_local: dict[str, str],
) -> str:
    """Rewrite href/src attributes to relative local paths for offline browsing."""
    page_dir = posixpath.dirname(page_local_path)

    def _replace(match: re.Match[str]) -> str:
        attr = match.group(1)
        quote = match.group(2)
        raw_val = match.group(3)
        if not raw_val or raw_val.startswith(("#", "mailto:", "javascript:", "data:", "tel:")):
            return match.group(0)
        resolved = urllib.parse.urldefrag(urllib.parse.urljoin(page_url, html.unescape(raw_val)))[0]
        target = url_to_local.get(resolved)
        if not target:
            return match.group(0)
        rel = posixpath.relpath(target, page_dir) if page_dir else target
        return f"{attr}={quote}{rel}{quote}"

    pattern = re.compile(r'\b(href|src)=(["\'])([^"\']+)\2', re.IGNORECASE)
    return pattern.sub(_replace, content)


class CrawlManager:
    """Manages active background crawl jobs using a worker pool, pause/cancel events, and session state."""

    def __init__(self, max_workers: int | None = None) -> None:
        workers = max_workers or max(1, int(os.environ.get("MAX_WORKERS", "3")))
        self._executor = ThreadPoolExecutor(max_workers=workers)
        self._futures: dict[str, Future[Any]] = {}
        self._cancel_flags: dict[str, threading.Event] = {}
        self._pause_flags: dict[str, threading.Event] = {}
        self._procs: dict[str, subprocess.Popen[str]] = {}
        self._lock = threading.Lock()

    def create_crawl_worker(self, engine: str):
        """Engine factory — returns the worker method for the requested engine."""
        registry = {
            "python": self._run_crawl,
            "wget": self._run_wget_crawl,
        }
        return registry.get(engine, self._run_crawl)

    def start_job(self, seed_url: str, options: dict[str, Any]) -> str:
        ensure_storage()
        norm = normalize_url(seed_url)
        if not norm:
            raise ValueError("Invalid URL")
        seed_url = norm

        engine = options.get("engine", "python")
        if engine not in ("python", "wget"):
            engine = "python"
        tags = (options.get("tags") or "").strip()

        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(
            f"{seed_url}{time.time()}".encode()
        ).hexdigest()[:6]

        job_dir = ARCHIVES_DIR / job_id
        (job_dir / "files").mkdir(parents=True, exist_ok=True)
        (job_dir / "media").mkdir(parents=True, exist_ok=True)

        db_exec(
            """
            INSERT INTO jobs (id, seed_url, status, created_at, options_json, tags, engine)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, seed_url, "running", time.time(), json.dumps(options), tags, engine),
        )
        cancel_event = threading.Event()
        pause_event = threading.Event()
        worker_fn = self.create_crawl_worker(engine)
        future = self._executor.submit(worker_fn, job_id, seed_url, options, cancel_event, pause_event)
        with self._lock:
            self._cancel_flags[job_id] = cancel_event
            self._pause_flags[job_id] = pause_event
            self._futures[job_id] = future
        return job_id

    def pause_job(self, job_id: str) -> bool:
        with self._lock:
            ev = self._pause_flags.get(job_id)
            if ev:
                ev.set()
                db_exec("UPDATE jobs SET status='paused' WHERE id=?", (job_id,))
                add_log(job_id, "info", "Crawl paused by user.")
                return True
        return False

    def resume_job(self, job_id: str) -> bool:
        with self._lock:
            ev = self._pause_flags.get(job_id)
            if ev:
                ev.clear()
                db_exec("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
                add_log(job_id, "info", "Crawl resumed by user.")
                return True
        return False

    def resume_from_session(self, job_id: str) -> str | None:
        """Resume an interrupted Python crawl from archives/<job_id>/session.json."""
        session_path = ARCHIVES_DIR / job_id / "session.json"
        if not session_path.is_file():
            return None
        try:
            session = json.loads(session_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        remaining = session.get("remaining_queue") or []
        if not remaining:
            return None
        rows = db_query("SELECT seed_url, options_json FROM jobs WHERE id=?", (job_id,))
        if not rows:
            return None
        seed_url = rows[0]["seed_url"]
        options = json.loads(rows[0]["options_json"] or "{}")
        initial_queue = [(u, int(d)) for u, d in remaining]
        initial_visited = set(session.get("processed_urls") or [])
        # Remove queued URLs from visited so they actually get fetched
        for u, _ in initial_queue:
            initial_visited.discard(u)

        cancel_event = threading.Event()
        pause_event = threading.Event()
        db_exec("UPDATE jobs SET status='running', finished_at=NULL WHERE id=?", (job_id,))
        add_log(job_id, "info", f"Resuming session with {len(initial_queue)} queued URL(s).")
        future = self._executor.submit(
            self._run_crawl,
            job_id,
            seed_url,
            options,
            cancel_event,
            pause_event,
            initial_queue,
            initial_visited,
        )
        with self._lock:
            self._cancel_flags[job_id] = cancel_event
            self._pause_flags[job_id] = pause_event
            self._futures[job_id] = future
        return job_id

    def retry_failed(self, job_id: str) -> str | None:
        """Re-queue URLs that previously failed in this job."""
        rows = db_query("SELECT seed_url, options_json FROM jobs WHERE id=?", (job_id,))
        if not rows:
            return None
        err_logs = db_query(
            "SELECT message FROM logs WHERE job_id=? AND level='error' AND message LIKE 'Failed %'",
            (job_id,),
        )
        failed_urls: list[str] = []
        seen: set[str] = set()
        for r in err_logs:
            m = re.match(r"Failed\s+(https?://\S+):", r["message"])
            if m:
                u = m.group(1)
                if u not in seen:
                    seen.add(u)
                    failed_urls.append(u)
        if not failed_urls:
            return None

        seed_url = rows[0]["seed_url"]
        options = json.loads(rows[0]["options_json"] or "{}")
        retry_options = dict(options)
        retry_options["max_depth"] = 0
        retry_options["max_pages"] = max(len(failed_urls), int(options.get("max_pages", 30)))

        cancel_event = threading.Event()
        pause_event = threading.Event()
        db_exec("UPDATE jobs SET status='running', finished_at=NULL WHERE id=?", (job_id,))
        add_log(job_id, "info", f"Retrying {len(failed_urls)} failed URL(s).")
        future = self._executor.submit(
            self._run_crawl,
            job_id,
            seed_url,
            retry_options,
            cancel_event,
            pause_event,
            [(u, 0) for u in failed_urls],
            set(),
        )
        with self._lock:
            self._cancel_flags[job_id] = cancel_event
            self._pause_flags[job_id] = pause_event
            self._futures[job_id] = future
        return job_id

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            ev = self._cancel_flags.get(job_id)
            pev = self._pause_flags.get(job_id)
            proc = self._procs.get(job_id)
            if pev:
                pev.clear()
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            if ev:
                ev.set()
                return True
        return False

    def _fetch(self, url: str, timeout: int = 15, cookie_header: str = "") -> tuple[bytes, str, int]:
        headers = {"User-Agent": USER_AGENT}
        if cookie_header:
            headers["Cookie"] = cookie_header
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            status = getattr(resp, "status", 200)
            data = resp.read(15 * 1024 * 1024)
            return data, ctype, status

    def _run_ytdlp(self, job_id: str, url: str, media_dir: Path) -> bool:
        ytdlp = find_ytdlp()
        if not ytdlp:
            return False
        try:
            res = subprocess.run(
                [
                    ytdlp,
                    "--no-playlist",
                    "--max-filesize",
                    "100M",
                    "-o",
                    str(media_dir / "%(title).80s-%(id)s.%(ext)s"),
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
            if res.returncode == 0:
                add_log(job_id, "info", f"yt-dlp saved media from {url}")
                return True
        except Exception as exc:
            add_log(job_id, "warn", f"yt-dlp failed for {url}: {exc}")
        return False

    def _run_wget_crawl(
        self,
        job_id: str,
        seed_url: str,
        options: dict[str, Any],
        cancel_event: threading.Event,
        pause_event: threading.Event,
    ) -> None:
        wget_bin = shutil.which("wget")
        if not wget_bin:
            add_log(job_id, "error", "wget is not installed on this system.")
            db_exec(
                "UPDATE jobs SET status=?, finished_at=? WHERE id=?",
                ("failed", time.time(), job_id),
            )
            return

        max_depth = int(options.get("max_depth", 2))
        same_domain = bool(options.get("same_domain", True))
        save_assets = bool(options.get("save_assets", True))
        use_ytdlp = bool(options.get("use_ytdlp", False))
        include_pattern = options.get("include_pattern", "")
        exclude_pattern = options.get("exclude_pattern", "")

        job_dir = ARCHIVES_DIR / job_id
        files_dir = job_dir / "files"
        media_dir = job_dir / "media"

        cmd = [
            wget_bin,
            "--recursive",
            f"--level={max_depth if max_depth > 0 else 'inf'}",
            "--convert-links",
            "--adjust-extension",
            "--no-parent",
            "--execute",
            "robots=off",
            "--timeout=15",
            "--tries=2",
            "--user-agent=" + USER_AGENT,
            "--directory-prefix=" + str(files_dir),
        ]
        if save_assets:
            cmd.append("--page-requisites")
        if not same_domain:
            cmd.append("--span-hosts")
        if include_pattern.strip():
            cmd.append("--accept-regex=" + "|".join(re.escape(t.strip()) for t in include_pattern.split(",") if t.strip()))
        if exclude_pattern.strip():
            cmd.append("--reject-regex=" + "|".join(re.escape(t.strip()) for t in exclude_pattern.split(",") if t.strip()))
        cmd.append(seed_url)

        add_log(job_id, "info", f"Starting wget mirror: {seed_url} (depth={max_depth})")
        errors = 0
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            with self._lock:
                self._procs[job_id] = proc
            if proc.stdout:
                for line in proc.stdout:
                    line = line.strip()
                    if line and ("Saving to:" in line or "ERROR" in line or "FINISHED" in line):
                        lvl = "error" if "ERROR" in line else "info"
                        if lvl == "error":
                            errors += 1
                        add_log(job_id, lvl, line[:250])
                    if cancel_event.is_set():
                        proc.terminate()
                        break
            proc.wait(timeout=10)
        except Exception as exc:
            errors += 1
            add_log(job_id, "error", f"wget error: {exc}")
        finally:
            with self._lock:
                self._procs.pop(job_id, None)

        # Index downloaded files for offline viewer + full-text search
        pages_saved = 0
        assets_saved = 0
        media_saved = 0
        bytes_saved = 0
        job_title = ""
        entry_point = ""
        seed_host = urllib.parse.urlparse(seed_url).netloc

        for file_path in sorted(files_dir.rglob("*")):
            if not file_path.is_file():
                continue
            rel_path = file_path.relative_to(files_dir).as_posix()
            size = file_path.stat().st_size
            bytes_saved += size
            suffix = file_path.suffix.lower()
            if suffix in (".html", ".htm"):
                pages_saved += 1
                raw = file_path.read_text(encoding="utf-8", errors="replace")
                m_title = re.search(r"<title[^>]*>(.*?)</title>", raw, flags=re.IGNORECASE | re.DOTALL)
                title = html.unescape(" ".join(m_title.group(1).split()))[:180] if m_title else rel_path
                if not job_title and title:
                    job_title = title
                if not entry_point and (rel_path.endswith("index.html") or seed_host in rel_path):
                    entry_point = rel_path
                excerpt = html_to_text(raw)
                db_exec(
                    """
                    INSERT INTO pages (job_id, url, local_path, depth, content_type, status_code, title, size_bytes, created_at, text_excerpt)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        "https://" + rel_path,
                        rel_path,
                        0,
                        "text/html",
                        200,
                        title,
                        size,
                        time.time(),
                        excerpt,
                    ),
                )
            else:
                assets_saved += 1

        if use_ytdlp and find_ytdlp() and not cancel_event.is_set():
            if self._run_ytdlp(job_id, seed_url, media_dir):
                media_saved += 1

        manifest = {
            "id": job_id,
            "seed_url": seed_url,
            "title": job_title or seed_host,
            "engine": "wget",
            "options": options,
            "pages_saved": pages_saved,
            "assets_saved": assets_saved,
            "media_saved": media_saved,
            "errors": errors,
            "bytes_saved": bytes_saved,
            "entry_point": entry_point,
        }
        (job_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        final_status = "cancelled" if cancel_event.is_set() else "completed"
        self._update_stats(
            job_id, pages_saved, assets_saved, media_saved, errors, 0, bytes_saved, job_title
        )
        db_exec(
            "UPDATE jobs SET status=?, finished_at=? WHERE id=?",
            (final_status, time.time(), job_id),
        )
        add_log(
            job_id,
            "info",
            f"wget {final_status}: {pages_saved} pages, {assets_saved} assets, {media_saved} media.",
        )

    def _run_crawl(
        self,
        job_id: str,
        seed_url: str,
        options: dict[str, Any],
        cancel_event: threading.Event,
        pause_event: threading.Event,
    ) -> None:
        max_depth = int(options.get("max_depth", 2))
        max_pages = int(options.get("max_pages", 30))
        same_domain = bool(options.get("same_domain", True))
        save_assets = bool(options.get("save_assets", True))
        use_ytdlp = bool(options.get("use_ytdlp", False))
        include_pattern = options.get("include_pattern", "")
        exclude_pattern = options.get("exclude_pattern", "")
        mode = options.get("mode", "all")
        min_size_bytes = max(0, int(options.get("min_size_kb", 0))) * 1024
        delay_sec = max(0, int(options.get("delay_ms", 0))) / 1000.0
        use_dedup = bool(options.get("dedup", True))
        seed_host = urllib.parse.urlparse(seed_url).netloc.lower()
        cookie_header, _ = prepare_cookie_header(
            cookie_text=options.get("cookie_text", ""),
            app_dir=APP_DIR,
            target_domain=seed_host,
        )
        job_dir = ARCHIVES_DIR / job_id
        files_dir = job_dir / "files"
        media_dir = job_dir / "media"

        queue: collections.deque[tuple[str, int]] = collections.deque(
            initial_queue if initial_queue is not None else [(seed_url, 0)]
        )
        visited: set[str] = set(initial_visited) if initial_visited is not None else set()
        url_to_local: dict[str, str] = {}
        html_files_to_rewrite: list[tuple[str, str, Path]] = []

        pages_saved = 0
        assets_saved = 0
        media_saved = 0
        errors = 0
        bytes_saved = 0
        job_title = ""

        add_log(
            job_id,
            "info",
            f"Started recursive crawl: {seed_url} (depth={max_depth}, max_pages={max_pages})",
        )

        if use_ytdlp and not find_ytdlp():
            add_log(job_id, "warn", "yt-dlp not found — media extraction skipped.")
            use_ytdlp = False

        try:
            while queue and pages_saved < max_pages and not cancel_event.is_set():
                # Honor Pause button without terminating the crawl
                while pause_event.is_set() and not cancel_event.is_set():
                    time.sleep(0.4)
                if cancel_event.is_set():
                    break
                url, depth = queue.popleft()
                if url in visited:
                    continue
                visited.add(url)

                if depth > 0 and not url_matches_filters(url, include_pattern, exclude_pattern):
                    continue

                if delay_sec > 0:
                    time.sleep(delay_sec)

                try:
                    data, ctype, status = self._fetch(url, cookie_header=cookie_header)
                except Exception as exc:
                    errors += 1
                    add_log(job_id, "error", f"Failed {url}: {exc}")
                    self._update_stats(
                        job_id, pages_saved, assets_saved, media_saved, errors, len(queue), bytes_saved, job_title
                    )
                    continue

                is_html = "text/html" in ctype.lower() or data[:200].lstrip().lower().startswith(
                    (b"<!doctype", b"<html")
                )
                rel_path = safe_local_path(url, ctype, is_html=is_html)
                full_path = files_dir / rel_path
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_bytes(data)

                url_to_local[url] = rel_path
                bytes_saved += len(data)
                page_title = ""
                text_excerpt = ""

                if is_html:
                    pages_saved += 1
                    text = data.decode("utf-8", errors="replace")
                    text_excerpt = html_to_text(text)
                    extractor = LinkExtractor(url)
                    try:
                        extractor.feed(text)
                    except Exception:
                        pass
                    page_title = extractor.title
                    if not job_title and page_title:
                        job_title = page_title

                    html_files_to_rewrite.append((url, rel_path, full_path))
                    add_log(job_id, "info", f"[d={depth}] Saved page: {url}")

                    if save_assets and mode != "links_only":
                        for asset_url in list(dict.fromkeys(extractor.assets))[:60]:
                            if cancel_event.is_set():
                                break
                            if asset_url in url_to_local:
                                continue
                            try:
                                adata, actype, _ = self._fetch(asset_url, timeout=10, cookie_header=cookie_header)
                                if not asset_matches_mode(asset_url, actype, mode):
                                    continue
                                if min_size_bytes > 0 and len(adata) < min_size_bytes:
                                    continue
                                if use_dedup:
                                    digest = sha256_bytes(adata)
                                    existing = db_query(
                                        "SELECT local_path FROM file_hashes WHERE sha256=?",
                                        (digest,),
                                    )
                                    if existing:
                                        db_exec("UPDATE file_hashes SET hits = hits + 1 WHERE sha256=?", (digest,))
                                        url_to_local[asset_url] = existing[0]["local_path"]
                                        continue
                                arel = safe_local_path(asset_url, actype, is_html=False)
                                apath = files_dir / arel
                                apath.parent.mkdir(parents=True, exist_ok=True)
                                apath.write_bytes(adata)
                                if use_dedup:
                                    db_exec(
                                        "INSERT OR IGNORE INTO file_hashes (sha256, local_path, size_bytes, hits) VALUES (?, ?, ?, 0)",
                                        (sha256_bytes(adata), arel, len(adata)),
                                    )
                                url_to_local[asset_url] = arel
                                assets_saved += 1
                                bytes_saved += len(adata)
                            except Exception:
                                pass

                    if use_ytdlp and depth == 0:
                        if self._run_ytdlp(job_id, url, media_dir):
                            media_saved += 1

                    if depth < max_depth:
                        for next_url in extractor.links:
                            if next_url in visited:
                                continue
                            next_host = urllib.parse.urlparse(next_url).netloc.lower()
                            if next_host != seed_host:
                                db_exec(
                                    "INSERT INTO external_links (job_id, source_url, target_url) VALUES (?, ?, ?)",
                                    (job_id, url, next_url),
                                )
                                if same_domain:
                                    continue
                            if not url_matches_filters(next_url, include_pattern, exclude_pattern):
                                continue
                            queue.append((next_url, depth + 1))
                else:
                    assets_saved += 1

                db_exec(
                    """
                    INSERT INTO pages (job_id, url, local_path, depth, content_type, status_code, title, size_bytes, created_at, text_excerpt)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        url,
                        rel_path,
                        depth,
                        ctype,
                        status,
                        page_title,
                        len(data),
                        time.time(),
                        text_excerpt,
                    ),
                )
                self._update_stats(
                    job_id, pages_saved, assets_saved, media_saved, errors, len(queue), bytes_saved, job_title
                )

            for page_url, rel_path, full_path in html_files_to_rewrite:
                try:
                    raw = full_path.read_text(encoding="utf-8", errors="replace")
                    rewritten = rewrite_html_links(raw, page_url, rel_path, url_to_local)
                    full_path.write_text(rewritten, encoding="utf-8")
                except Exception:
                    pass

            manifest = {
                "id": job_id,
                "seed_url": seed_url,
                "title": job_title or seed_host,
                "engine": "python",
                "options": options,
                "pages_saved": pages_saved,
                "assets_saved": assets_saved,
                "media_saved": media_saved,
                "errors": errors,
                "bytes_saved": bytes_saved,
                "entry_point": url_to_local.get(seed_url, ""),
            }
            (job_dir / "manifest.json").write_text(
                json.dumps(manifest, indent=2), encoding="utf-8"
            )

            final_status = "cancelled" if cancel_event.is_set() else "completed"
            db_exec(
                "UPDATE jobs SET status=?, finished_at=?, queued=0 WHERE id=?",
                (final_status, time.time(), job_id),
            )
            add_log(
                job_id,
                "info",
                f"Crawl {final_status}: {pages_saved} pages, {assets_saved} assets, {media_saved} media, {errors} errors.",
            )
        except Exception as exc:
            db_exec(
                "UPDATE jobs SET status=?, finished_at=? WHERE id=?",
                ("failed", time.time(), job_id),
            )
            add_log(job_id, "error", f"Crawl crashed: {exc}")
        finally:
            try:
                session_path = job_dir / "session.json"
                session_path.write_text(
                    json.dumps(
                        {
                            "job_id": job_id,
                            "seed_url": seed_url,
                            "processed_urls": sorted(visited),
                            "remaining_queue": list(queue)[:500],
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            except Exception:
                pass
            with self._lock:
                self._cancel_flags.pop(job_id, None)
                self._pause_flags.pop(job_id, None)
                self._futures.pop(job_id, None)

    def _update_stats(
        self,
        job_id: str,
        pages_saved: int,
        assets_saved: int,
        media_saved: int,
        errors: int,
        queued: int,
        bytes_saved: int,
        title: str,
    ) -> None:
        db_exec(
            """
            UPDATE jobs
            SET pages_saved=?, assets_saved=?, media_saved=?, errors=?, queued=?, bytes_saved=?, title=?
            WHERE id=?
            """,
            (pages_saved, assets_saved, media_saved, errors, queued, bytes_saved, title, job_id),
        )


def build_zip_export(job_id: str) -> Path | None:
    job_dir = ARCHIVES_DIR / job_id
    if not job_dir.is_dir():
        return None
    zip_path = ARCHIVES_DIR / f"{job_id}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in job_dir.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(job_dir))
    return zip_path
