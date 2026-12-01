"""Headless tests for the web API layer (no Qt, no browser)."""
from __future__ import annotations

import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.web import STATE, create_server  # noqa: E402


class TestWebApi(unittest.TestCase):
    httpd = None
    base = ""

    @classmethod
    def setUpClass(cls) -> None:
        STATE.doc = None
        STATE.message = "reset"
        cls.httpd = create_server("127.0.0.1", 0)
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.httpd:
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def _get(self, path: str) -> dict:
        with urlopen(self.base + path, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))

    def _post(self, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload or {}).encode("utf-8")
        req = Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))

    def test_version_in_state(self) -> None:
        s = self._get("/api/state")
        self.assertTrue(s.get("version"))

    def test_index_served(self) -> None:
        with urlopen(self.base + "/", timeout=5) as r:
            body = r.read().decode("utf-8")
        self.assertIn("Subtitle Studio", body)
        self.assertIn("no Qt", body)

    def test_state_then_sample_then_translate(self) -> None:
        s = self._get("/api/state")
        self.assertIn("cues", s)
        s = self._post("/api/sample")
        self.assertTrue(s["has_doc"])
        self.assertGreater(s["cue_count"], 0)
        s = self._post("/api/translate", {"provider": "mock", "quality": "medium"})
        self.assertEqual(s["translated_count"], s["cue_count"])
        self.assertTrue(all(c["target"].startswith("[EN]") for c in s["cues"]))

    def test_edit_preserves_others(self) -> None:
        self._post("/api/sample")
        self._post("/api/translate", {"provider": "mock"})
        s = self._post("/api/edit", {"row": 0, "target": "Hello there"})
        self.assertEqual(s["cues"][0]["target"], "Hello there")
        self.assertNotEqual(s["cues"][1]["target"], "Hello there")

    def test_export_download(self) -> None:
        self._post("/api/sample")
        self._post("/api/translate", {"provider": "mock"})
        with urlopen(self.base + "/api/export?mode=target_only&format=srt", timeout=5) as r:
            self.assertEqual(r.status, 200)
            text = r.read().decode("utf-8-sig")
        self.assertIn("-->", text)
        self.assertIn("[EN]", text)

    def test_gemini_gated(self) -> None:
        self._post("/api/sample")
        with self.assertRaises(HTTPError) as ctx:
            self._post("/api/translate", {"provider": "gemini"})
        self.assertEqual(ctx.exception.code, 400)
        body = ctx.exception.read().decode("utf-8")
        # missing key is the expected denial after M0 wiring
        self.assertTrue("GEMINI_API_KEY" in body or "Gemini" in body, body)
        STATE.settings.provider = "mock"  # do not leak into later tests



    def test_s2st_json_path(self) -> None:
        from pathlib import Path as P

        from app.s2st import MockTtsStage
        from app.web import MEDIA_ROOT

        # sandbox: path must live under MEDIA_ROOT
        MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
        media = MEDIA_ROOT / "test_s2st_input.wav"
        MockTtsStage().synthesize("x", 3.0, media)
        try:
            s = self._post("/api/s2st", {"path": str(media), "provider": "mock"})
            self.assertTrue(s.get("s2st", {}).get("ok"), s.get("s2st"))
            self.assertGreaterEqual(s["s2st"]["cue_count"], 1)
            self.assertTrue(s["s2st"]["out_srt"])
        finally:
            media.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
