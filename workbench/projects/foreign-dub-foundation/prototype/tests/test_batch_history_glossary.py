"""Batch re-enable, job history, glossary (B1/B6/B18)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.batch import list_cache_history, run_batch  # noqa: E402
from app.providers import get_provider  # noqa: E402
from app.settings import AppSettings  # noqa: E402


class TestBatchGlossaryHistory(unittest.TestCase):
    def test_batch_uses_glossary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.srt"
            src.write_text(
                "1\n00:00:00,000 --> 00:00:01,000\nBonjour Hero\n",
                encoding="utf-8",
            )
            out = Path(td) / "out"
            rep = run_batch(
                [src],
                get_provider("mock"),
                out,
                glossary={"Hero": "Aria"},
                use_cache=False,
            )
            self.assertEqual(rep.items[0].status, "ok")
            text = Path(rep.items[0].out_path).read_text(encoding="utf-8-sig")
            self.assertIn("Aria", text)

    def test_list_cache_history_shape(self) -> None:
        rows = list_cache_history()
        self.assertIsInstance(rows, list)
        if rows:
            self.assertIn("cue_count", rows[0])
            self.assertIn("mtime", rows[0])

    def test_settings_glossary_roundtrip(self) -> None:
        # AppSettings has glossary field
        s = AppSettings(glossary={"X": "Y"})
        self.assertEqual(s.glossary["X"], "Y")
        # asdict includes glossary
        from dataclasses import asdict

        self.assertIn("glossary", asdict(s))


if __name__ == "__main__":
    unittest.main()
