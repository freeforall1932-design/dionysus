"""Offline archive security and crawl-state regressions.

All filesystem fixtures are temporary and all HTTP servers bind to loopback.
"""
from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import crawler  # noqa: E402
import server  # noqa: E402
import utils  # noqa: E402


JOB_A = "20261225-010101-aaaaaa"
JOB_B = "20261225-010102-bbbbbb"


class ArchiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "archives"
        self.root.mkdir()
        self.old = {
            "archives": crawler.ARCHIVES_DIR,
            "db": crawler.DB_PATH,
            "bin": crawler.BIN_DIR,
            "app": crawler.APP_DIR,
            "server_archives": server.ARCHIVES_DIR,
            "server_bin": server.BIN_DIR,
        }
        crawler.ARCHIVES_DIR = self.root
        crawler.DB_PATH = self.root / "archive.db"
        crawler.BIN_DIR = self.root / "bin"
        crawler.APP_DIR = self.root
        server.ARCHIVES_DIR = self.root
        server.BIN_DIR = self.root / "bin"
        crawler.ensure_storage()
        self.httpd = None

    def tearDown(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
        crawler.ARCHIVES_DIR = self.old["archives"]
        crawler.DB_PATH = self.old["db"]
        crawler.BIN_DIR = self.old["bin"]
        crawler.APP_DIR = self.old["app"]
        server.ARCHIVES_DIR = self.old["server_archives"]
        server.BIN_DIR = self.old["server_bin"]
        self.tmp.cleanup()

    def make_job(self, job_id: str = JOB_A, options: dict | None = None) -> None:
        options = options or {"engine": "python", "max_depth": 0, "max_pages": 1}
        (self.root / job_id / "files").mkdir(parents=True)
        (self.root / job_id / "media").mkdir()
        crawler.db_exec(
            "INSERT INTO jobs (id, seed_url, status, created_at, options_json) VALUES (?, ?, ?, ?, ?)",
            (job_id, "https://seed.example/", "completed", 1.0, json.dumps(options)),
        )

    def start_http(self) -> int:
        self.httpd = server.create_server("127.0.0.1", 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self.httpd.server_address[1]

    def request(self, port: int, method: str, path: str, payload=None, headers=None):
        status, body, _ = self.request_full(port, method, path, payload, headers)
        return status, body

    def request_full(self, port: int, method: str, path: str, payload=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        request_headers = dict(headers or {})
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        response_body = response.read()
        response_headers = dict(response.getheaders())
        connection.close()
        return response.status, response_body, response_headers

    def test_crawl_accepts_resume_arguments_and_marks_initialization_failure(self):
        options = {"engine": "python", "max_depth": 0, "max_pages": 1, "cookie_text": "secret"}
        self.make_job(options=options)
        manager = crawler.CrawlManager(max_workers=1)
        self.addCleanup(manager._executor.shutdown, wait=True)
        manager._run_crawl_guarded(
            JOB_A, "https://seed.example/", options,
            threading.Event(), threading.Event(), [],
        )
        row = crawler.db_query("SELECT status FROM jobs WHERE id=?", (JOB_A,))[0]
        self.assertEqual(row["status"], "completed")
        manifest = json.loads((self.root / JOB_A / "manifest.json").read_text())
        self.assertNotIn("cookie_text", manifest["options"])

        self.make_job(JOB_B, {"max_depth": "not-a-number"})
        manager._run_crawl_guarded(
            JOB_B, "https://seed.example/", {"max_depth": "not-a-number"},
            threading.Event(), threading.Event(),
        )
        row = crawler.db_query("SELECT status FROM jobs WHERE id=?", (JOB_B,))[0]
        self.assertEqual(row["status"], "failed")

    def test_resume_submits_queue_and_visited_without_signature_mismatch(self):
        self.make_job()
        session = self.root / JOB_A / "session.json"
        session.write_text(json.dumps({
            "remaining_queue": [["https://seed.example/next", 1]],
            "processed_urls": ["https://seed.example/"],
        }))
        manager = crawler.CrawlManager(max_workers=1)
        manager._executor.shutdown(wait=True)
        captured = []

        class Executor:
            def submit(self, fn, *args):
                captured.append((fn, args))
                return object()

        manager._executor = Executor()
        self.assertEqual(manager.resume_from_session(JOB_A), JOB_A)
        self.assertEqual(len(captured), 1)
        args = captured[0][1]
        self.assertEqual(args[-2], [("https://seed.example/next", 1)])
        self.assertEqual(args[-1], {"https://seed.example/"})

    def test_submit_failure_does_not_leave_job_running(self):
        class Executor:
            def submit(self, *args):
                raise RuntimeError("executor stopped")

        manager = crawler.CrawlManager(max_workers=1)
        manager._executor.shutdown(wait=True)
        manager._executor = Executor()
        with self.assertRaises(RuntimeError):
            manager.start_job("https://seed.example/", {"engine": "python"})
        rows = crawler.db_query("SELECT status FROM jobs")
        self.assertEqual(rows[0]["status"], "failed")

    def test_delete_rejects_traversal_and_only_deletes_existing_job(self):
        self.make_job()
        outside = self.root / "outside.txt"
        outside.write_text("keep", encoding="utf-8")
        port = self.start_http()
        status, _ = self.request(port, "DELETE", "/api/jobs/..")
        self.assertEqual(status, 404)
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep")
        status, _ = self.request(port, "DELETE", f"/api/jobs/{JOB_A}")
        self.assertEqual(status, 200)
        self.assertFalse((self.root / JOB_A).exists())
        self.assertEqual(crawler.db_query("SELECT id FROM jobs WHERE id=?", (JOB_A,)), [])

    def test_zip_export_requires_job_and_scrubs_cookie_manifest(self):
        options = {"engine": "python", "max_depth": 0, "max_pages": 1, "cookie_text": "do-not-export"}
        self.make_job(options=options)
        manager = crawler.CrawlManager(max_workers=1)
        self.addCleanup(manager._executor.shutdown, wait=True)
        manager._run_crawl_guarded(
            JOB_A, "https://seed.example/", options,
            threading.Event(), threading.Event(), [], set(),
        )
        self.assertIsNone(crawler.build_zip_export(".."))
        archive = crawler.build_zip_export(JOB_A)
        self.assertIsNotNone(archive)
        with zipfile.ZipFile(archive) as zf:
            payload = b"".join(zf.read(name) for name in zf.namelist())
        self.assertNotIn(b"do-not-export", payload)
        manifest = json.loads((self.root / JOB_A / "manifest.json").read_text())
        self.assertNotIn("cookie_text", manifest["options"])

    def test_dedup_copies_asset_and_scopes_seed_cookie(self):
        asset_url = "https://cdn.example/asset.png"
        asset_bytes = b"same-image"
        rel = crawler.safe_local_path(asset_url, "image/png")
        self.make_job(JOB_A)
        source = self.root / JOB_A / "files" / rel
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(asset_bytes)
        digest = crawler.sha256_bytes(asset_bytes)
        crawler.db_exec(
            "INSERT INTO file_hashes (sha256, local_path, size_bytes, hits, job_id) VALUES (?, ?, ?, 0, ?)",
            (digest, rel, len(asset_bytes), JOB_A),
        )
        options = {
            "engine": "python", "max_depth": 0, "max_pages": 1,
            "save_assets": True, "dedup": True, "mode": "all",
            "cookie_text": "seed=secret",
        }
        self.make_job(JOB_B, options)
        calls = []

        def fake_fetch(url, timeout=15, cookie_header=""):
            calls.append((url, cookie_header))
            if url == "https://seed.example/":
                return b'<html><img src="https://cdn.example/asset.png"></html>', "text/html", 200
            if url == asset_url:
                return asset_bytes, "image/png", 200
            raise AssertionError(url)

        manager = crawler.CrawlManager(max_workers=1)
        self.addCleanup(manager._executor.shutdown, wait=True)
        manager._fetch = fake_fetch
        manager._run_crawl_guarded(
            JOB_B, "https://seed.example/", options,
            threading.Event(), threading.Event(),
        )
        self.assertEqual(crawler.db_query("SELECT status FROM jobs WHERE id=?", (JOB_B,))[0]["status"], "completed")
        copied = self.root / JOB_B / "files" / rel
        self.assertTrue(copied.exists(), crawler.db_query("SELECT message FROM logs WHERE job_id=?", (JOB_B,)))
        self.assertEqual(copied.read_bytes(), asset_bytes)
        self.assertIn((asset_url, ""), calls)
        self.assertIn(("https://seed.example/", "seed=secret"), calls)
        rewritten = next((self.root / JOB_B / "files").rglob("*.html")).read_text()
        self.assertNotIn("https://cdn.example/asset.png", rewritten)

    def test_crawl_asset_modes_filter_fetches_and_files(self):
        html = (
            b'<html><img src="https://cdn.example/a.png">'
            b'<video src="https://cdn.example/b.mp4"></video></html>'
        )
        calls = []

        def fake_fetch(url, timeout=15, cookie_header=""):
            calls.append(url)
            if url == "https://seed.example/":
                return html, "text/html", 200
            if url.endswith(".png"):
                return b"png", "image/png", 200
            if url.endswith(".mp4"):
                return b"mp4", "video/mp4", 200
            raise AssertionError(url)

        manager = crawler.CrawlManager(max_workers=1)
        self.addCleanup(manager._executor.shutdown, wait=True)
        manager._fetch = fake_fetch
        options = {
            "engine": "python", "max_depth": 0, "max_pages": 1,
            "save_assets": True, "dedup": False, "mode": "images",
        }
        self.make_job(JOB_A, options)
        manager._run_crawl_guarded(
            JOB_A, "https://seed.example/", options,
            threading.Event(), threading.Event(),
        )
        self.assertTrue((self.root / JOB_A / "files" / crawler.safe_local_path("https://cdn.example/a.png", "image/png")).is_file())
        self.assertFalse((self.root / JOB_A / "files" / crawler.safe_local_path("https://cdn.example/b.mp4", "video/mp4")).exists())

        calls.clear()
        options["mode"] = "links_only"
        self.make_job(JOB_B, options)
        manager._run_crawl_guarded(
            JOB_B, "https://seed.example/", options,
            threading.Event(), threading.Event(),
        )
        self.assertEqual(calls, ["https://seed.example/"])

    def test_cookie_domain_boundaries_and_header_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            cookie_file = Path(tmp) / "cookies.txt"
            cookie_file.write_text(
                "example.com\tFALSE\t/\tFALSE\t0\tseed\tyes\n"
                ".example.com\tTRUE\t/\tFALSE\t0\tdomain\tyes\n"
                "notexample.com\tFALSE\t/\tFALSE\t0\tother\tyes\n",
                encoding="utf-8",
            )
            loaded = utils.load_cookies_from_netscape_file(cookie_file, "example.com:8080")
            self.assertEqual(loaded, {"seed": "yes", "domain": "yes"})
            unrelated = utils.load_cookies_from_netscape_file(cookie_file, "notexample.com")
            self.assertEqual(unrelated, {"other": "yes"})
            self.assertNotIn("seed", unrelated)
            self.assertNotIn("domain", unrelated)
            with self.assertRaises(ValueError):
                utils.prepare_cookie_header("good=value\nInjected: yes")

    def test_asset_mode_matrix_is_explicit(self):
        self.assertTrue(crawler.asset_matches_mode("https://x/a.png", "image/png", "images"))
        self.assertFalse(crawler.asset_matches_mode("https://x/a.mp4", "video/mp4", "images"))
        self.assertTrue(crawler.asset_matches_mode("https://x/a.mp4", "video/mp4", "videos"))
        self.assertTrue(crawler.asset_matches_mode("https://x/a.mp3", "audio/mpeg", "audio"))
        self.assertTrue(crawler.asset_matches_mode("https://x/a.zip", "application/zip", "archives"))
        self.assertFalse(crawler.asset_matches_mode("https://x/a.png", "image/png", "links_only"))
        self.assertFalse(crawler.asset_matches_mode("https://x/a.png", "image/png", "typo"))

    def test_resume_and_retry_submit_failures_mark_job_failed(self):
        class Executor:
            def submit(self, *args):
                raise RuntimeError("executor stopped")

        self.make_job()
        (self.root / JOB_A / "session.json").write_text(json.dumps({
            "remaining_queue": [["https://seed.example/next", 1]],
            "processed_urls": [],
        }))
        manager = crawler.CrawlManager(max_workers=1)
        manager._executor.shutdown(wait=True)
        manager._executor = Executor()
        with self.assertRaises(RuntimeError):
            manager.resume_from_session(JOB_A)
        self.assertEqual(crawler.db_query("SELECT status FROM jobs WHERE id=?", (JOB_A,))[0]["status"], "failed")

        self.make_job(JOB_B)
        crawler.db_exec(
            "INSERT INTO logs (job_id, level, message, ts) VALUES (?, 'error', ?, ?)",
            (JOB_B, "Failed https://seed.example/bad: boom", 1.0),
        )
        with self.assertRaises(RuntimeError):
            manager.retry_failed(JOB_B)
        self.assertEqual(crawler.db_query("SELECT status FROM jobs WHERE id=?", (JOB_B,))[0]["status"], "failed")

    def test_auth_cookie_supports_browser_navigation_and_bearer_auth(self):
        port = self.start_http()
        self.httpd.require_auth = True
        self.httpd.api_token = "secret"
        status, _, headers = self.request_full(
            port, "POST", "/api/auth", {"token": "secret"}
        )
        self.assertEqual(status, 200)
        set_cookie = headers.get("Set-Cookie", "")
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Strict", set_cookie)
        cookie = set_cookie.split(";", 1)[0]
        status, _, _ = self.request_full(port, "GET", "/api/status", headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        status, _, _ = self.request_full(
            port, "GET", "/api/status", headers={"Authorization": "Bearer secret"}
        )
        self.assertEqual(status, 200)
        status, _, _ = self.request_full(port, "POST", "/api/auth", {"token": "wrong"})
        self.assertEqual(status, 401)

    def test_non_loopback_server_requires_token(self):
        with self.assertRaises(ValueError):
            server.create_server("0.0.0.0", 0)


if __name__ == "__main__":
    unittest.main()
