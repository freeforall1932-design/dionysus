"""Loopback-only regressions for caller-controlled paths and static files."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import media, web  # noqa: E402


class WebContainmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = web.create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)

    def _request(self, method: str, path: str, payload: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def test_media_index_rejects_outside_path_before_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "media"
            root.mkdir()
            outside = Path(tmp) / "outside.mp4"
            outside.write_bytes(b"video")
            probe = Mock()
            with patch.object(web, "MEDIA_ROOT", root), patch.object(media, "index_media", probe):
                status, _ = self._request("POST", "/api/media/index", {"path": str(outside)})
            self.assertEqual(status, 400)
            probe.assert_not_called()

    def test_video_and_live_start_reject_outside_paths_before_processing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "media"
            root.mkdir()
            outside = Path(tmp) / "outside.mp4"
            outside.write_bytes(b"video")
            video = Mock()
            live = Mock()
            with patch.object(web, "MEDIA_ROOT", root), patch.object(web, "video_to_english_srt", video), patch.object(web, "start_file_session", live):
                video_status, _ = self._request("POST", "/api/video", {"path": str(outside)})
                live_status, _ = self._request("POST", "/api/live/start", {"path": str(outside)})
            self.assertEqual((video_status, live_status), (400, 400))
            video.assert_not_called()
            live.assert_not_called()

    def test_static_sibling_prefix_is_not_served(self):
        with tempfile.TemporaryDirectory() as tmp:
            static = Path(tmp) / "static"
            static.mkdir()
            (static / "index.html").write_text("ok", encoding="utf-8")
            (static / "asset.txt").write_text("public", encoding="utf-8")
            sibling = Path(tmp) / "static_evil"
            sibling.mkdir()
            (sibling / "secret.txt").write_text("secret", encoding="utf-8")
            with patch.object(web, "STATIC_DIR", static):
                status, body = self._request("GET", "/../static_evil/secret.txt")
                self.assertEqual(status, 404)
                self.assertNotIn(b"secret", body)
                status, body = self._request("GET", "/asset.txt")
                self.assertEqual((status, body), (200, b"public"))


if __name__ == "__main__":
    unittest.main()
