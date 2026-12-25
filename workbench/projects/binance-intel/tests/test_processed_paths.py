"""Regression tests for processed-output filename handling."""

from __future__ import annotations

import argparse
from pathlib import Path
import tempfile
import unittest

from bintel import cli


class ProcessedPathTests(unittest.TestCase):
    def test_hostile_identifiers_stay_inside_processed_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(no_save=False, data_dir=tmp)
            path = cli.save_processed(
                args,
                {"kind": "crypto", "symbol": "../../outside", "as_of": "now"},
            )

            self.assertIsNotNone(path)
            root = Path(tmp).resolve()
            self.assertTrue(path.resolve().is_relative_to(root / "processed"))
            self.assertNotIn("/", path.name)
            self.assertNotIn("\\", path.name)
            self.assertFalse((Path(tmp) / "outside.json").exists())
            history = list((Path(tmp) / "processed").glob("history_*.csv"))
            self.assertEqual(len(history), 1)
            self.assertTrue(history[0].resolve().is_relative_to(root / "processed"))

    def test_normal_ticker_characters_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(no_save=False, data_dir=tmp)
            path = cli.save_processed(
                args,
                {"kind": "fundamentals", "ticker": "BRK.B", "as_of": "now"},
            )
            self.assertIn("BRK.B", path.name)


if __name__ == "__main__":
    unittest.main()
