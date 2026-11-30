"""Tests for overrun warnings and cue batching."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.cues import Cue  # noqa: E402
from app.review import batch_cues, overrun_level, overrun_message  # noqa: E402


class TestOverrun(unittest.TestCase):
    def test_ok_speed(self) -> None:
        cue = Cue(id="1", start=0.0, end=3.0, source_text="hi")
        self.assertEqual(overrun_level("Hello there friend", cue), "")

    def test_hard_overrun(self) -> None:
        cue = Cue(id="1", start=0.0, end=1.0, source_text="x")
        text = "a" * 60
        self.assertEqual(overrun_level(text, cue), "hard")
        self.assertIn("Cue 1", overrun_message(text, cue))

    def test_zero_duration(self) -> None:
        cue = Cue(id="9", start=1.0, end=1.0, source_text="x")
        self.assertEqual(overrun_level("short", cue), "hard")

    def test_empty_text(self) -> None:
        cue = Cue(id="1", start=0.0, end=1.0, source_text="")
        self.assertEqual(overrun_level("", cue), "")


class TestBatch(unittest.TestCase):
    def test_batch_indices_cover_all(self) -> None:
        cues = [
            Cue(id=str(i), start=float(i), end=float(i) + 0.5, source_text="t")
            for i in range(10)
        ]
        batches = batch_cues(cues, size=4, context=2)
        flat = [i for b in batches for i in b]
        self.assertEqual(flat, list(range(10)))
        self.assertEqual(len(batches), 3)
        self.assertEqual(len(batches[0]), 4)

    def test_empty(self) -> None:
        self.assertEqual(batch_cues([], size=5), [])


if __name__ == "__main__":
    unittest.main()
