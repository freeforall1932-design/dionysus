"""Offline security regressions for the magnet GUI and bounded fetchers."""
from __future__ import annotations

import base64
import gzip
import http.server
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import magnet_excavator as mx
import magnet_excavator_gui as gui


MAGNET = "magnet:?xt=urn:btih:" + "a" * 40


class MagnetSecurityTests(unittest.TestCase):
    def test_path_allowlist_rejects_outside_and_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "allowed"
            root.mkdir()
            outside = Path(tmp) / "outside.txt"
            outside.write_text("secret")
            with self.assertRaises(ValueError):
                gui.validate_allowed_path(outside, [root])
            (root / "link.txt").symlink_to(outside)
            with self.assertRaises(ValueError):
                gui.validate_allowed_path(root / "link.txt", [root])
            self.assertEqual(gui.validate_allowed_path(root / "new.txt", [root]), str((root / "new.txt").resolve()))

    def test_directory_walk_revalidates_symlink_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "allowed"
            root.mkdir()
            outside = Path(tmp) / "outside.txt"
            outside.write_text(MAGNET + "\noutside-secret", encoding="utf-8")
            (root / "link.txt").symlink_to(outside)
            with self.assertRaises(ValueError):
                gui.process([], [str(root)], {}, allowed_path_roots=[str(root)])

    def test_private_url_policy_and_qbt_url_validation(self):
        with self.assertRaises(ValueError):
            gui.validate_http_url("http://127.0.0.1:8080/a", allow_private=False)
        with self.assertRaises(ValueError):
            gui.validate_http_url("file:///etc/passwd")
        with self.assertRaises(ValueError):
            gui.validate_qbt_host("http://user:pass@example.com")
        self.assertEqual(gui.validate_http_url("https://8.8.8.8/a", allow_private=False), "https://8.8.8.8/a")

    def test_upload_total_is_bounded_before_processing(self):
        files = [
            {"name": "a", "b64": base64.b64encode(b"123456").decode()},
            {"name": "b", "b64": base64.b64encode(b"123456").decode()},
        ]
        with patch.object(gui, "MAX_TOTAL_UPLOAD_BYTES", 10):
            with self.assertRaises(ValueError):
                gui.process(files, [], {})

    def test_job_config_and_magnet_limits_are_enforced(self):
        with self.assertRaises(ValueError):
            gui.start_add({"host": "http://localhost:8080", "batch": -1}, [MAGNET])
        with self.assertRaises(ValueError):
            gui.start_add({"host": "http://localhost:8080"}, ["not-a-magnet"])
        with patch.object(gui, "MAX_JOBS", 0):
            with self.assertRaises(ValueError):
                gui.start_add({"host": "http://localhost:8080"}, [MAGNET])

    def test_fetch_size_limit_is_enforced(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b"x" * 100
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/"
            with self.assertRaises(ValueError):
                list(mx.fetch_chunks(url, 2, max_bytes=10))
        finally:
            server.shutdown()
            server.server_close()

    def test_redirect_policy_and_gzip_expansion_are_enforced(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:%d/private" % self.server.server_address[1])
                    self.end_headers()
                    return
                body = b"private"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/redirect"
            def validator(target):
                if target.endswith("/private"):
                    raise ValueError("private redirect blocked")
                return target

            with self.assertRaises(ValueError):
                list(mx.fetch_chunks(url, 2, url_validator=validator))
            with self.assertRaises(ValueError):
                mx.decode_bytes(gzip.compress(b"x" * 100), max_bytes=10)
        finally:
            server.shutdown()
            server.server_close()

    def test_qbt_response_is_bounded_and_redirects_fail_closed(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1/private")
                    self.end_headers()
                    return
                body = b"x" * 100
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = mx.QBittorrent(f"http://127.0.0.1:{server.server_address[1]}")
            with self.assertRaises(ValueError):
                client._request("/large", max_bytes=10)
            with self.assertRaises((ValueError, urllib.error.URLError)):
                client._request("/redirect")
        finally:
            server.shutdown()
            server.server_close()


class MagnetHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gui.Handler)
        self.server.allowed_path_roots = [gui.HERE]
        self.server.allow_private_urls = False
        self.server.allow_private_qbt = False
        self.server.require_auth = False
        self.server.api_token = ""
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def post(self, path, payload, token=None, headers=None):
        request_headers = {"Content-Type": "application/json"}
        if token:
            request_headers["Authorization"] = f"Bearer {token}"
        request_headers.update(headers or {})
        request = urllib.request.Request(
            self.base + path, data=json.dumps(payload).encode(), headers=request_headers
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def test_http_rejects_outside_paths_and_private_urls(self):
        status, _ = self.post("/api/extract", {"paths": ["/etc/passwd"], "options": {}})
        self.assertEqual(status, 400)
        status, _ = self.post(
            "/api/extract", {"paths": [], "options": {"urls": ["http://127.0.0.1:9/"]}}
        )
        self.assertEqual(status, 400)

    def test_loopback_rejects_untrusted_host_and_cross_origin_requests(self):
        payload = {"files": [], "paths": [], "options": {}}
        for headers in (
            {"Host": "evil.example"},
            {"Origin": "http://evil.example"},
            {"Host": "evil.example", "Origin": "http://evil.example"},
        ):
            with self.subTest(headers=headers):
                status, _ = self.post("/api/extract", payload, headers=headers)
                self.assertEqual(status, 403)
        status, _ = self.post("/api/extract", payload)
        self.assertEqual(status, 200)

    def test_http_directory_symlink_cannot_read_outside_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "allowed"
            root.mkdir()
            outside = Path(tmp) / "outside.txt"
            outside.write_text(MAGNET + "\noutside-secret", encoding="utf-8")
            (root / "link.txt").symlink_to(outside)
            self.server.allowed_path_roots = [str(root)]
            status, body = self.post(
                "/api/extract", {"paths": [str(root)], "options": {}}
            )
            self.assertEqual(status, 400)
            self.assertNotIn("outside-secret", json.dumps(body))

    def test_non_loopback_auth_is_enforced_when_enabled(self):
        self.server.require_auth = True
        self.server.api_token = "secret"
        status, _ = self.post("/api/extract", {"files": [], "paths": [], "options": {}})
        self.assertEqual(status, 401)
        status, _ = self.post(
            "/api/extract", {"files": [], "paths": [], "options": {}}, token="secret"
        )
        self.assertEqual(status, 200)

    def test_non_loopback_factory_fails_closed_without_token(self):
        with patch.dict(os.environ, {"MAGNET_GUI_TOKEN": ""}):
            with self.assertRaises(ValueError):
                gui.create_server("0.0.0.0", 0)


if __name__ == "__main__":
    unittest.main()
