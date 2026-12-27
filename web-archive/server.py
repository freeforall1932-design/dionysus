"""Portable Web Archive server — zero external dependencies required."""

from __future__ import annotations

import hmac
import ipaddress
from http.cookies import CookieError, SimpleCookie
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import crawler
import fetch_ytdlp
from crawler import (
    ARCHIVES_DIR,
    BIN_DIR,
    CONFIG,
    CrawlManager,
    build_zip_export,
    db_exec,
    db_query,
    ensure_storage,
    extract_urls_from_text,
    fetch_rss_urls,
    find_ytdlp,
    get_ytdlp_version,
    public_options,
    resolve_job_dir,
)
from fetch_ytdlp import YTDLP_VERSION

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
HOST = os.environ.get("HOST", str(CONFIG.get("host", "127.0.0.1")))
PORT = int(os.environ.get("PORT", str(CONFIG.get("port", 8080))))
MAX_BODY_BYTES = 8 * 1024 * 1024
AUTH_COOKIE = "ARCHIVE_API_TOKEN"

manager = CrawlManager()


def is_loopback_host(host: str) -> bool:
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def crawler_allows_private() -> bool:
    """True when the crawler may fetch non-public (loopback/LAN) addresses."""
    return bool(crawler.ALLOW_PRIVATE)


def int_field(
    body: dict[str, Any],
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    """Coerce a JSON field to a bounded int.

    Raises ValueError (never TypeError) for a non-numeric value so the route
    can answer 400. Without this a malformed body raised out of the handler and
    the client saw a dropped connection instead of a status code.
    """
    raw = body.get(key, default)
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be a number")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be a number") from exc
    return max(minimum, min(value, maximum))


class ArchiveHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _check_request_headers(self) -> bool:
        """Reject requests that could come from another web origin.

        Loopback binding alone is not an origin boundary: a malicious page can
        issue a simple cross-origin POST, and DNS rebinding can make its origin
        appear same-origin.  Check the authority before serving even the public
        UI shell, then check Origin when a browser supplies it.
        """
        host_header = self.headers.get("Host", "")
        try:
            host = urllib.parse.urlparse("//" + host_header)
            host_name = host.hostname
            # A Host header is an authority, not a URL with credentials/path.
            if (
                not host_header
                or not host_name
                or host.username
                or host.password
                or host.path
                or host.query
                or host.fragment
                or host.port is not None and not 1 <= host.port <= 65535
            ):
                raise ValueError("invalid Host header")
        except (ValueError, UnicodeError):
            self._send_json({"error": "Invalid Host header"}, status=403)
            return False

        if getattr(self.server, "loopback", True) and not is_loopback_host(host_name):
            self._send_json({"error": "Untrusted Host header"}, status=403)
            return False

        origin = self.headers.get("Origin")
        if origin:
            try:
                parsed_origin = urllib.parse.urlparse(origin)
                valid_origin = (
                    parsed_origin.scheme in ("http", "https")
                    and bool(parsed_origin.netloc)
                    and not parsed_origin.query
                    and not parsed_origin.fragment
                    and parsed_origin.path in ("", "/")
                )
            except ValueError:
                valid_origin = False
            if not valid_origin or parsed_origin.netloc.lower() != host_header.lower():
                self._send_json({"error": "Cross-origin request refused"}, status=403)
                return False
        return True

    def _check_auth(self) -> bool:
        if not self._check_request_headers():
            return False
        # The static shell remains readable so it can collect a token. API and
        # archived-content routes are protected whenever the server is non-loopback.
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            return True
        if path == "/api/auth" and self.command == "POST":
            return True
        if not getattr(self.server, "require_auth", False):
            return True
        expected = str(getattr(self.server, "api_token", "") or "")
        supplied = self.headers.get("Authorization", "")
        if supplied.startswith("Bearer ") and hmac.compare_digest(
            supplied[7:], expected
        ):
            return True
        if expected:
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except CookieError:
                cookie = SimpleCookie()
            morsel = cookie.get(AUTH_COOKIE)
            if morsel and hmac.compare_digest(morsel.value, expected):
                return True
        self._send_json({"error": "Authentication required"}, status=401)
        return False

    def _send_json(
        self, payload: Any, status: int = 200, headers: dict[str, str] | None = None
    ) -> None:
        body = json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_file(
        self,
        path: Path,
        content_type: str | None = None,
        download_name: str | None = None,
        sandbox: bool = False,
    ) -> None:
        if not path.is_file():
            self._send_json({"error": "File not found"}, status=404)
            return
        try:
            size = path.stat().st_size
        except OSError:
            self._send_json({"error": "File not found"}, status=404)
            return
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        if sandbox:
            # Prevent archived third-party JS from calling /api/* on this origin
            self.send_header(
                "Content-Security-Policy",
                "sandbox allow-same-origin; default-src 'self' 'unsafe-inline' data: blob:;",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        # Streamed, never read whole: an archived page, asset or media file can
        # be hundreds of megabytes, and ThreadingHTTPServer serves requests
        # concurrently.
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _read_json_body(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid Content-Length header") from exc
        if length < 0:
            raise ValueError("Invalid Content-Length header")
        if length <= 0:
            return {}
        if length > MAX_BODY_BYTES:
            raise ValueError("request body is too large")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError("request body is truncated")
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("JSON object expected")
        return value

    def do_GET(self) -> None:
        if not self._check_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return

        if path == "/api/status":
            ytdlp_path = find_ytdlp()
            total_bytes = 0
            if ARCHIVES_DIR.is_dir():
                for p in ARCHIVES_DIR.rglob("*"):
                    if p.is_file():
                        total_bytes += p.stat().st_size
            dedup_rows = db_query(
                "SELECT COALESCE(SUM(size_bytes * hits), 0) AS saved FROM file_hashes"
            )
            dedup_saved_bytes = int(dedup_rows[0]["saved"]) if dedup_rows else 0
            self._send_json(
                {
                    "ok": True,
                    "ytdlp_ready": bool(ytdlp_path),
                    "ytdlp_path": ytdlp_path,
                    "ytdlp_version": get_ytdlp_version(),
                    "wget_ready": bool(shutil.which("wget")),
                    "python_version": sys.version.split()[0],
                    "archives_dir": str(ARCHIVES_DIR),
                    "storage_bytes": total_bytes,
                    "dedup_saved_bytes": dedup_saved_bytes,
                    "allow_private_addresses": crawler_allows_private(),
                }
            )
            return

        if path == "/api/jobs":
            rows = db_query("SELECT * FROM jobs ORDER BY created_at DESC")
            for r in rows:
                r["options"] = public_options(json.loads(r.pop("options_json", "{}")))
            self._send_json({"jobs": rows})
            return

        # Full-text search across jobs & saved pages + tag filter
        if path == "/api/search":
            q = (qs.get("q", [""])[0] or "").strip()
            tag = (qs.get("tag", [""])[0] or "").strip().lower()
            like = f"%{q}%"

            jobs = db_query("SELECT * FROM jobs ORDER BY created_at DESC")
            matched_jobs = []
            for j in jobs:
                j["options"] = public_options(json.loads(j.pop("options_json", "{}")))
                jtags = (j.get("tags") or "").lower()
                if tag and tag not in [t.strip() for t in jtags.split(",") if t.strip()]:
                    continue
                if not q:
                    matched_jobs.append(j)
                elif (
                    q.lower() in (j.get("title") or "").lower()
                    or q.lower() in (j.get("seed_url") or "").lower()
                    or q.lower() in jtags
                ):
                    matched_jobs.append(j)

            matched_pages = []
            if q:
                page_rows = db_query(
                    """
                    SELECT p.job_id, p.url, p.local_path, p.depth, p.title, p.size_bytes,
                           substr(p.text_excerpt, 1, 220) AS snippet, j.tags
                    FROM pages p
                    JOIN jobs j ON j.id = p.job_id
                    WHERE p.title LIKE ? OR p.url LIKE ? OR p.text_excerpt LIKE ?
                    ORDER BY p.id DESC
                    LIMIT 50
                    """,
                    (like, like, like),
                )
                for p in page_rows:
                    ptags = (p.get("tags") or "").lower()
                    if tag and tag not in [t.strip() for t in ptags.split(",") if t.strip()]:
                        continue
                    matched_pages.append(p)

            self._send_json({"jobs": matched_jobs, "pages": matched_pages})
            return

        if path.startswith("/api/jobs/"):
            parts = path.strip("/").split("/")
            if len(parts) == 3:
                job_id = parts[2]
                rows = db_query("SELECT * FROM jobs WHERE id=?", (job_id,))
                if not rows:
                    self._send_json({"error": "Job not found"}, status=404)
                    return
                try:
                    job_dir = resolve_job_dir(job_id)
                except (OSError, ValueError, FileNotFoundError):
                    self._send_json({"error": "Job not found"}, status=404)
                    return
                job = rows[0]
                job["options"] = public_options(json.loads(job.pop("options_json", "{}")))
                pages = db_query(
                    "SELECT url, local_path, depth, content_type, status_code, title, size_bytes FROM pages WHERE job_id=? ORDER BY id ASC LIMIT 200",
                    (job_id,),
                )
                logs = db_query(
                    "SELECT ts, level, message FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 100",
                    (job_id,),
                )
                manifest_path = job_dir / "manifest.json"
                entry_point = ""
                if manifest_path.is_file():
                    entry_point = json.loads(manifest_path.read_text(encoding="utf-8")).get("entry_point", "")
                elif pages:
                    entry_point = pages[0]["local_path"]
                media_dir = job_dir / "media"
                media_files = (
                    [p.name for p in sorted(media_dir.iterdir()) if p.is_file()]
                    if media_dir.is_dir()
                    else []
                )
                ext_rows = db_query(
                    "SELECT DISTINCT target_url FROM external_links WHERE job_id=? ORDER BY id ASC LIMIT 200",
                    (job_id,),
                )
                external_links = [r["target_url"] for r in ext_rows]
                remaining_queue_count = 0
                session_path = job_dir / "session.json"
                if session_path.is_file():
                    try:
                        sdata = json.loads(session_path.read_text(encoding="utf-8"))
                        remaining_queue_count = len(sdata.get("remaining_queue") or [])
                    except Exception:
                        pass
                can_resume_session = (
                    job.get("status") not in ("running", "paused")
                    and remaining_queue_count > 0
                )
                self._send_json(
                    {
                        "job": job,
                        "entry_point": entry_point,
                        "pages": pages,
                        "logs": logs,
                        "media_files": media_files,
                        "external_links": external_links,
                        "can_resume_session": can_resume_session,
                        "remaining_queue_count": remaining_queue_count,
                    }
                )
                return
            if len(parts) == 4 and parts[3] == "export":
                job_id = parts[2]
                zip_path = build_zip_export(job_id)
                if not zip_path:
                    self._send_json({"error": "Job not found"}, status=404)
                    return
                self._send_file(zip_path, "application/zip", download_name=f"archive-{job_id}.zip")
                return

        if path.startswith("/view/"):
            rel = path[len("/view/") :]
            parts = rel.split("/", 1)
            job_id = parts[0]
            subpath = urllib.parse.unquote(parts[1]) if len(parts) > 1 else ""
            try:
                job_dir = resolve_job_dir(job_id)
                job_files = (job_dir / "files").resolve()
                if not job_files.is_relative_to(job_dir) or not job_files.is_dir():
                    raise FileNotFoundError("archive files directory missing")
            except (OSError, ValueError, FileNotFoundError):
                self._send_json({"error": "Archive not found"}, status=404)
                return
            if not subpath:
                manifest = job_dir / "manifest.json"
                if manifest.is_file():
                    subpath = json.loads(manifest.read_text(encoding="utf-8")).get("entry_point", "")
            target = (job_files / subpath).resolve()
            if not target.is_relative_to(job_files):
                self._send_json({"error": "Forbidden"}, status=403)
                return
            self._send_file(target, sandbox=True)
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        if not self._check_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/auth":
            expected = str(getattr(self.server, "api_token", "") or "")
            if not getattr(self.server, "require_auth", False) or not expected:
                self._send_json({"error": "Authentication is not enabled"}, status=404)
                return
            try:
                body = self._read_json_body()
            except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
                self._send_json({"error": f"Invalid JSON body: {exc}"}, status=400)
                return
            supplied = body.get("token")
            if not isinstance(supplied, str) or not hmac.compare_digest(supplied, expected):
                self._send_json({"error": "Invalid token"}, status=401)
                return
            cookie = SimpleCookie()
            cookie[AUTH_COOKIE] = expected
            cookie[AUTH_COOKIE]["path"] = "/"
            cookie[AUTH_COOKIE]["httponly"] = True
            cookie[AUTH_COOKIE]["samesite"] = "Strict"
            if self.headers.get("X-Forwarded-Proto", "").lower() == "https":
                cookie[AUTH_COOKIE]["secure"] = True
            self._send_json(
                {"ok": True},
                headers={"Set-Cookie": cookie.output(header="").strip()},
            )
            return

        if path == "/api/jobs":
            try:
                body = self._read_json_body()
            except Exception:
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            url = (body.get("url") or "").strip()
            if not url:
                self._send_json({"error": "Please enter a URL"}, status=400)
                return
            try:
                options = {
                    "engine": body.get("engine", "python"),
                    "max_depth": int_field(body, "max_depth", int(CONFIG.get("default_depth", 2)), 0, 10),
                    "max_pages": int_field(body, "max_pages", int(CONFIG.get("default_max_pages", 30)), 1, 500),
                    "same_domain": bool(body.get("same_domain", True)),
                    "save_assets": bool(body.get("save_assets", True)),
                    "use_ytdlp": bool(body.get("use_ytdlp", False)),
                    "tags": (body.get("tags") or "").strip(),
                    "include_pattern": (body.get("include_pattern") or "").strip(),
                    "exclude_pattern": (body.get("exclude_pattern") or "").strip(),
                    "cookie_text": (body.get("cookie_text") or "").strip(),
                    "mode": body.get("mode", "all"),
                    "min_size_kb": int_field(body, "min_size_kb", 0, 0, 1 << 30),
                    "delay_ms": int_field(body, "delay_ms", int(CONFIG.get("default_delay_ms", 0)), 0, 10000),
                    "dedup": bool(body.get("dedup", CONFIG.get("dedup_enabled", True))),
                }
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
                return
            try:
                job_id = manager.start_job(url, options)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
                return
            self._send_json({"id": job_id, "status": "running"}, status=201)
            return

        if path == "/api/import":
            try:
                body = self._read_json_body()
            except Exception:
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            raw_text = (body.get("text") or "").strip()
            rss_url = (body.get("rss_url") or "").strip()
            urls: list[str] = []
            try:
                if rss_url:
                    urls = fetch_rss_urls(rss_url)
                elif raw_text:
                    urls = extract_urls_from_text(raw_text)
            except Exception as exc:
                self._send_json({"error": f"Failed to parse/fetch URLs: {exc}"}, status=400)
                return

            if not urls:
                self._send_json({"error": "No valid URLs found in input."}, status=400)
                return

            try:
                max_import = int_field(body, "limit", 15, 1, 50)
                options = {
                    "engine": body.get("engine", "python"),
                    "max_depth": int_field(body, "max_depth", 0, 0, 5),
                    "max_pages": int_field(body, "max_pages", int(CONFIG.get("default_max_pages", 10)), 1, 100),
                    "same_domain": bool(body.get("same_domain", True)),
                    "save_assets": bool(body.get("save_assets", True)),
                    "use_ytdlp": bool(body.get("use_ytdlp", False)),
                    "tags": (body.get("tags") or "import").strip(),
                    "include_pattern": "",
                    "exclude_pattern": "",
                }
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
                return
            urls = urls[:max_import]
            created_ids = []
            for u in urls:
                try:
                    created_ids.append(manager.start_job(u, options))
                except Exception:
                    pass
            self._send_json({"ok": True, "count": len(created_ids), "job_ids": created_ids, "urls": urls}, status=201)
            return

        if path.startswith("/api/jobs/") and path.endswith("/tags"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                try:
                    body = self._read_json_body()
                except Exception:
                    self._send_json({"error": "Invalid JSON body"}, status=400)
                    return
                tags = (body.get("tags") or "").strip()
                db_exec("UPDATE jobs SET tags=? WHERE id=?", (tags, parts[2]))
                self._send_json({"ok": True, "tags": tags})
                return

        if path.startswith("/api/jobs/") and path.endswith("/pause"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                ok = manager.pause_job(parts[2])
                self._send_json({"ok": ok})
                return

        if path.startswith("/api/jobs/") and path.endswith("/resume"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                ok = manager.resume_job(parts[2])
                self._send_json({"ok": ok})
                return

        if path.startswith("/api/jobs/") and path.endswith("/resume-session"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                resumed = manager.resume_from_session(parts[2])
                if not resumed:
                    self._send_json({"ok": False, "error": "No saved queue to resume."}, status=400)
                    return
                self._send_json({"ok": True, "id": resumed})
                return

        if path.startswith("/api/jobs/") and path.endswith("/retry-failed"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                retried = manager.retry_failed(parts[2])
                if not retried:
                    self._send_json({"ok": False, "error": "No failed URLs found to retry."}, status=400)
                    return
                self._send_json({"ok": True, "id": retried})
                return

        if path.startswith("/api/jobs/") and path.endswith("/cancel"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                ok = manager.cancel_job(parts[2])
                self._send_json({"ok": ok})
                return

        if path == "/api/setup/ytdlp":
            BIN_DIR.mkdir(parents=True, exist_ok=True)
            ytdlp = find_ytdlp()
            if ytdlp:
                self._send_json({"ok": True, "path": ytdlp, "version": get_ytdlp_version()})
                return
            notes: list[str] = []
            # 1. the pinned release asset, verified against its published SHA-256
            try:
                fetch_ytdlp.install(BIN_DIR)
            except SystemExit as exc:
                notes.append(str(exc))
            except Exception as exc:  # noqa: BLE001 — reported to the UI
                notes.append(f"verified download failed: {exc}")
            if not find_ytdlp():
                # 2. the same pinned release from PyPI as a fallback
                try:
                    res = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "pip",
                            "install",
                            "--user",
                            f"yt-dlp=={YTDLP_VERSION}",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=180,
                    )
                    notes.append((res.stdout + "\n" + res.stderr)[-600:])
                except Exception as exc:  # noqa: BLE001
                    notes.append(f"pip install failed: {exc}")
            self._send_json(
                {
                    "ok": bool(find_ytdlp()),
                    "version": get_ytdlp_version(),
                    "output": "\n".join(notes)[-1200:],
                }
            )
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_DELETE(self) -> None:
        if not self._check_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "jobs":
            job_id = parts[2]
            try:
                job_dir = resolve_job_dir(job_id)
            except (OSError, ValueError, FileNotFoundError):
                self._send_json({"error": "Job not found"}, status=404)
                return
            manager.cancel_job(job_id)
            db_exec("DELETE FROM pages WHERE job_id=?", (job_id,))
            db_exec("DELETE FROM logs WHERE job_id=?", (job_id,))
            db_exec("DELETE FROM jobs WHERE id=?", (job_id,))
            if job_dir.is_dir():
                shutil.rmtree(job_dir, ignore_errors=True)
            zip_file = ARCHIVES_DIR / f"{job_id}.zip"
            if zip_file.is_file():
                zip_file.unlink(missing_ok=True)
            self._send_json({"ok": True})
            return
        self._send_json({"error": "Not found"}, status=404)


def create_server(host: str = HOST, port: int = PORT) -> ThreadingHTTPServer:
    require_auth = not is_loopback_host(host)
    token = os.environ.get("ARCHIVE_API_TOKEN", "")
    if require_auth and not token:
        raise ValueError(
            "Non-loopback archive serving requires ARCHIVE_API_TOKEN; "
            "use the default loopback bind or set a bearer token."
        )
    server = ThreadingHTTPServer((host, port), ArchiveHandler)
    server.require_auth = require_auth
    server.api_token = token
    server.loopback = is_loopback_host(host)
    return server


def main() -> None:
    ensure_storage()
    try:
        server = create_server()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"Portable Web Archive running at http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
