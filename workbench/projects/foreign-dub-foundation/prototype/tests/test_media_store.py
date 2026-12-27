"""Media storage housekeeping — quota, cleanup and scratch space.

The owner rule (audio 1 GiB, video uncapped) is untouched; these tests cover
the *total* quota and the sweep that reclaim scratch and work directories.
"""
from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import media_store  # noqa: E402


def _age(path: Path, hours: float) -> None:
    """Backdate a path's mtime so the sweep treats it as stale."""
    when = time.time() - hours * 3600
    os.utime(path, (when, when))


class TestMediaStore(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "media"
        self.root.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_quota_is_unlimited_by_default(self) -> None:
        self.assertEqual(media_store.quota_bytes({}), 0)
        self.assertEqual(media_store.quota_bytes({"FOREIGN_DUB_MAX_MEDIA_GB": "0"}), 0)
        self.assertEqual(media_store.quota_bytes({"FOREIGN_DUB_MAX_MEDIA_GB": "nonsense"}), 0)

    def test_quota_reads_the_environment_variable(self) -> None:
        self.assertEqual(
            media_store.quota_bytes({"FOREIGN_DUB_MAX_MEDIA_GB": "2"}),
            2 * (1024 ** 3),
        )
        self.assertEqual(
            media_store.quota_bytes({"FOREIGN_DUB_MAX_MEDIA_GB": "0.5"}),
            int(0.5 * (1024 ** 3)),
        )

    def test_retention_defaults_to_a_day(self) -> None:
        self.assertEqual(media_store.retention_hours({}), 24.0)
        self.assertEqual(
            media_store.retention_hours({"FOREIGN_DUB_MEDIA_RETENTION_HOURS": "2"}), 2.0
        )

    def test_sweep_removes_stale_scratch_and_work_directories(self) -> None:
        scratch = media_store.scratch_root(self.root)
        scratch.mkdir(parents=True)
        stale = scratch / "batch_in_old"
        stale.mkdir()
        (stale / "payload.srt").write_text("x" * 100, encoding="utf-8")
        fresh = scratch / "batch_in_new"
        fresh.mkdir()
        old_work = self.root / "work_old"
        old_work.mkdir()
        new_work = self.root / "work_new"
        new_work.mkdir()
        _age(stale, 48)
        _age(old_work, 48)

        report = media_store.sweep(self.root, hours=24)

        self.assertFalse(stale.exists())
        self.assertFalse(old_work.exists())
        self.assertTrue(fresh.exists())
        self.assertTrue(new_work.exists())
        self.assertEqual(sorted(report["removed"]), ["batch_in_old", "work_old"])
        self.assertGreaterEqual(report["freed_bytes"], 100)

    def test_sweep_never_touches_job_outputs(self) -> None:
        upload = self.root / "upload_1700000000000_input.mp4"
        upload.write_bytes(b"video" * 100)
        _age(upload, 720)
        media_store.sweep(self.root, hours=24)
        self.assertTrue(upload.exists())

    def test_enforce_quota_reports_over_quota(self) -> None:
        (self.root / "big.bin").write_bytes(b"x" * 4096)
        report = media_store.enforce_quota(self.root, limit=1024)
        self.assertTrue(report["over_quota"])
        self.assertEqual(report["quota_bytes"], 1024)
        self.assertGreaterEqual(report["used_bytes"], 4096)

    def test_enforce_quota_is_silent_when_unlimited(self) -> None:
        (self.root / "big.bin").write_bytes(b"x" * 4096)
        report = media_store.enforce_quota(self.root, limit=0)
        self.assertFalse(report["over_quota"])
        self.assertEqual(report["quota_bytes"], 0)

    def test_scratch_directories_live_under_the_media_root(self) -> None:
        # A scratch directory in the system temp folder is unreachable by the
        # sweep, which is exactly how they leaked before.
        path = media_store.new_scratch_dir("unit_", self.root)
        try:
            self.assertTrue(path.is_dir())
            self.assertTrue(str(path).startswith(str(self.root)))
        finally:
            import shutil

            shutil.rmtree(path, ignore_errors=True)


class TestBatchScratchIsReclaimed(unittest.TestCase):
    """A batch request must not leave a scratch directory behind."""

    def test_batch_request_leaves_no_scratch_directory(self) -> None:
        import json
        import tempfile
        import threading
        from urllib.request import Request, urlopen

        from app import media_store
        from app.web import STATE, create_server

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "media"
            root.mkdir()
            previous_root = media_store.media_root
            media_store.media_root = lambda: root  # type: ignore[assignment]
            try:
                STATE.doc = None
                httpd = create_server("127.0.0.1", 0)
                port = httpd.server_address[1]
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                try:
                    payload = {
                        "provider": "mock",
                        "files": [
                            {"name": "a.srt", "content": "1\n00:00:00,000 --> 00:00:01,000\nhi\n"},
                        ],
                    }
                    req = Request(
                        f"http://127.0.0.1:{port}/api/batch",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=10) as response:
                        body = json.loads(response.read())
                    # Regression: the scratch directory used to be deleted
                    # before the response was built, so every batch output
                    # came back with content="" and the Download button
                    # served an empty file.
                    outputs = body["batch"]["outputs"]
                    self.assertEqual(len(outputs), 1)
                    # "ok" on first run, "cached" when the translation cache
                    # already holds this exact file — both produce the file.
                    self.assertIn(outputs[0]["status"], ("ok", "cached"))
                    self.assertTrue(outputs[0]["content"].strip())
                    self.assertIn("-->", outputs[0]["content"])
                    scratch = root / media_store.SCRATCH_DIR_NAME
                    leftovers = list(scratch.iterdir()) if scratch.is_dir() else []
                    self.assertEqual(leftovers, [])
                finally:
                    httpd.shutdown()
                    httpd.server_close()
            finally:
                media_store.media_root = previous_root  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main()
