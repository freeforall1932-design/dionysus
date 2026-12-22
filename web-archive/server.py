"""Portable Web Archive server — zero external dependencies required."""

from __future__ import annotations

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

from crawler import (
    ARCHIVES_DIR,
    BIN_DIR,
    CrawlManager,
    build_zip_export,
    db_exec,
    db_query,
    ensure_storage,
    extract_urls_from_text,
    fetch_rss_urls,
    find_ytdlp,
    get_ytdlp_version,
)

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))

manager = CrawlManager()


def json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class ArchiveHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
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
        data = path.read_bytes()
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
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
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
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
                }
            )
            return

        if path == "/api/jobs":
            rows = db_query("SELECT * FROM jobs ORDER BY created_at DESC")
            for r in rows:
                r["options"] = json.loads(r.pop("options_json", "{}"))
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
                j["options"] = json.loads(j.pop("options_json", "{}"))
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
                job = rows[0]
                job["options"] = json.loads(job.pop("options_json", "{}"))
                pages = db_query(
                    "SELECT url, local_path, depth, content_type, status_code, title, size_bytes FROM pages WHERE job_id=? ORDER BY id ASC LIMIT 200",
                    (job_id,),
                )
                logs = db_query(
                    "SELECT ts, level, message FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 100",
                    (job_id,),
                )
                manifest_path = ARCHIVES_DIR / job_id / "manifest.json"
                entry_point = ""
                if manifest_path.is_file():
                    entry_point = json.loads(manifest_path.read_text(encoding="utf-8")).get("entry_point", "")
                elif pages:
                    entry_point = pages[0]["local_path"]
                media_dir = ARCHIVES_DIR / job_id / "media"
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
                session_path = ARCHIVES_DIR / job_id / "session.json"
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
            job_files = (ARCHIVES_DIR / job_id / "files").resolve()
            if not job_files.is_dir():
                self._send_json({"error": "Archive not found"}, status=404)
                return
            if not subpath:
                manifest = ARCHIVES_DIR / job_id / "manifest.json"
                if manifest.is_file():
                    subpath = json.loads(manifest.read_text(encoding="utf-8")).get("entry_point", "")
            target = (job_files / subpath).resolve()
            if not str(target).startswith(str(job_files)):
                self._send_json({"error": "Forbidden"}, status=403)
                return
            self._send_file(target, sandbox=True)
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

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
            options = {
                "engine": body.get("engine", "python"),
                "max_depth": max(0, min(int(body.get("max_depth", 2)), 10)),
                "max_pages": max(1, min(int(body.get("max_pages", 30)), 500)),
                "same_domain": bool(body.get("same_domain", True)),
                "save_assets": bool(body.get("save_assets", True)),
                "use_ytdlp": bool(body.get("use_ytdlp", False)),
                "tags": (body.get("tags") or "").strip(),
                "include_pattern": (body.get("include_pattern") or "").strip(),
                "exclude_pattern": (body.get("exclude_pattern") or "").strip(),
                "cookie_text": (body.get("cookie_text") or "").strip(),
                "mode": body.get("mode", "all"),
                "min_size_kb": max(0, int(body.get("min_size_kb", 0))),
                "delay_ms": max(0, min(int(body.get("delay_ms", 0)), 10000)),
                "dedup": bool(body.get("dedup", True)),
            }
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

            max_import = max(1, min(int(body.get("limit", 15)), 50))
            urls = urls[:max_import]
            options = {
                "engine": body.get("engine", "python"),
                "max_depth": max(0, min(int(body.get("max_depth", 0)), 5)),
                "max_pages": max(1, min(int(body.get("max_pages", 10)), 100)),
                "same_domain": bool(body.get("same_domain", True)),
                "save_assets": bool(body.get("save_assets", True)),
                "use_ytdlp": bool(body.get("use_ytdlp", False)),
                "tags": (body.get("tags") or "import").strip(),
                "include_pattern": "",
                "exclude_pattern": "",
            }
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
                body = self._read_json_body()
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
            try:
                res = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--user", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self._send_json(
                    {
                        "ok": res.returncode == 0 and bool(find_ytdlp()),
                        "version": get_ytdlp_version(),
                        "output": (res.stdout + "\n" + res.stderr)[-600:],
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=500)
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "jobs":
            job_id = parts[2]
            manager.cancel_job(job_id)
            db_exec("DELETE FROM pages WHERE job_id=?", (job_id,))
            db_exec("DELETE FROM logs WHERE job_id=?", (job_id,))
            db_exec("DELETE FROM jobs WHERE id=?", (job_id,))
            job_dir = ARCHIVES_DIR / job_id
            if job_dir.is_dir():
                shutil.rmtree(job_dir, ignore_errors=True)
            zip_file = ARCHIVES_DIR / f"{job_id}.zip"
            if zip_file.is_file():
                zip_file.unlink(missing_ok=True)
            self._send_json({"ok": True})
            return
        self._send_json({"error": "Not found"}, status=404)


def main() -> None:
    ensure_storage()
    server = ThreadingHTTPServer((HOST, PORT), ArchiveHandler)
    print(f"Portable Web Archive running at http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
