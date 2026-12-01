"""Download endpoint + media path sandbox + assistant retry hook."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.web import MEDIA_ROOT, STATE, _safe_under_media, create_server  # noqa: E402


class TestSandboxDownload(unittest.TestCase):
    httpd = None
    base = ""

    @classmethod
    def setUpClass(cls) -> None:
        STATE.last_media_path = ""
        STATE.last_video_srt = ""
        cls.httpd = create_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        import threading

        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.httpd:
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def test_safe_under_media_rejects_outside(self) -> None:
        with self.assertRaises(ValueError):
            _safe_under_media("/etc/passwd")
        with self.assertRaises(ValueError):
            _safe_under_media(str(Path.home() / "secret.txt"))

    def test_safe_under_media_allows_media_root(self) -> None:
        MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
        p = _safe_under_media(str(MEDIA_ROOT / "x.mp4"))
        self.assertTrue(str(p).startswith(str(MEDIA_ROOT.resolve())))

    def test_burn_rejects_path_outside_media(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "evil.mp4"
            fake.write_bytes(b"x")
            body = json.dumps(
                {"video_path": str(fake), "srt_content": "1\n00:00:00,000 --> 00:00:01,000\nx\n\n"}
            ).encode()
            req = Request(
                self.base + "/api/burn",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 400)
            self.assertIn("media", ctx.exception.read().decode().lower())

    def test_download_and_reject(self) -> None:
        MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
        target = MEDIA_ROOT / "dl_test.bin"
        target.write_bytes(b"hello-bytes")
        with urlopen(
            self.base + "/api/download?path=" + str(target), timeout=5
        ) as r:
            data = r.read()
            cd = r.headers.get("Content-Disposition", "")
        self.assertEqual(data, b"hello-bytes")
        self.assertIn("dl_test.bin", cd)
        # outside path
        with self.assertRaises(HTTPError) as ctx:
            urlopen(
                self.base + "/api/download?path=/etc/hostname", timeout=5
            )
        self.assertEqual(ctx.exception.code, 400)

    def test_assistant_retry_without_job(self) -> None:
        STATE.last_media_path = ""
        body = json.dumps({"message": "retry video"}).encode()
        req = Request(
            self.base + "/api/assistant",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=5) as r:
            d = json.loads(r.read())
        msg = d["assistant"]["message"]
        self.assertTrue(d["assistant"]["ok"] or "No video" in msg, msg)
        self.assertIn("No video", msg)


if __name__ == "__main__":
    unittest.main()
