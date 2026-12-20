"""Offline tests for the library index and hand-drop indexer.

Run from the project folder: python3 -m unittest discover -s tests -q
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soundboard_porter import library as lib  # noqa: E402


class IndexTests(unittest.TestCase):
    def test_load_missing_returns_empty_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            index = lib.load_index(tmp)
            self.assertEqual(index["schema_version"], lib.SCHEMA_VERSION)
            self.assertEqual(index["sounds"], [])

    def test_save_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            index = lib.load_index(tmp)
            record = lib.make_record(
                sound_id="111",
                name="Yay",
                guild_id="613",
                relpath="sounds/613/111.mp3",
                sha256="abc",
                source="capture",
            )
            self.assertTrue(lib.upsert_sound(index, record))
            lib.save_index(tmp, index)
            reloaded = lib.load_index(tmp)
            self.assertEqual(len(reloaded["sounds"]), 1)
            self.assertEqual(reloaded["sounds"][0]["name"], "Yay")
            # The on-disk file is committed JSON with no trailing garbage.
            parsed = json.loads((Path(tmp) / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(parsed["schema_version"], lib.SCHEMA_VERSION)

    def test_upsert_merges_by_key_and_is_idempotent(self) -> None:
        index = {"schema_version": 1, "sounds": []}
        base = lib.make_record(
            sound_id="111",
            name="Yay",
            guild_id="613",
            volume=1.0,
            relpath="sounds/613/111.mp3",
            sha256="abc",
            source="capture",
        )
        self.assertTrue(lib.upsert_sound(index, base))
        self.assertFalse(lib.upsert_sound(index, dict(base)))
        self.assertEqual(len(index["sounds"]), 1)
        louder = {**base, "volume": 0.4}
        self.assertTrue(lib.upsert_sound(index, louder))
        self.assertEqual(len(index["sounds"]), 1)
        self.assertEqual(index["sounds"][0]["volume"], 0.4)

    def test_record_key_prefers_sound_id_then_content_hash(self) -> None:
        self.assertEqual(lib.record_key({"sound_id": "42"}), "42")
        sha = "f" * 64
        self.assertEqual(lib.record_key({"sha256": sha}), "local-" + sha[:12])


class HandDropTests(unittest.TestCase):
    def _write(self, tmp: str, name: str, data: bytes) -> Path:
        path = Path(tmp) / name
        path.write_bytes(data)
        return path

    def test_handdrop_copies_indexes_and_dedupes_by_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first = self._write(tmp, "airhorn.mp3", b"content-a")
            second = self._write(tmp, "renamed-copy.mp3", b"content-a")  # same bytes
            third = self._write(tmp, "bonk.mp3", b"content-b")

            summary = lib.index_hand_drop(tmp, [first, second, third], guild_id="613")
            self.assertEqual(summary["files"], 3)
            self.assertEqual(summary["changed"], 2)  # identical content deduped
            self.assertEqual(summary["total"], 2)

            index = lib.load_index(tmp)
            names = sorted(s["name"] for s in index["sounds"])
            self.assertEqual(names, ["airhorn", "bonk"])
            for sound in index["sounds"]:
                self.assertEqual(sound["source"], "hand-drop")
                self.assertIsNone(sound["sound_id"])
                self.assertTrue((Path(tmp) / sound["relpath"]).is_file())
                self.assertTrue(sound["relpath"].startswith("sounds/613/"))

            # Re-running the same files changes nothing.
            again = lib.index_hand_drop(tmp, [first, third], guild_id="613")
            self.assertEqual(again["changed"], 0)
            self.assertEqual(again["total"], 2)

    def test_handdrop_move_removes_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = self._write(tmp, "airhorn.mp3", b"content-move")
            lib.index_hand_drop(tmp, [source], guild_id="g1", move=True)
            self.assertFalse(source.exists())
            index = lib.load_index(tmp)
            self.assertTrue((Path(tmp) / index["sounds"][0]["relpath"]).is_file())

    def test_missing_file_is_reported_by_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code = lib.main(
                ["handdrop", str(Path(tmp) / "absent.mp3"), "--library", tmp]
            )
            self.assertEqual(code, 2)

    def test_cli_handdrop_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = self._write(tmp, "airhorn.mp3", b"content-cli")
            import io
            from contextlib import redirect_stdout

            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = lib.main(
                    [
                        "handdrop",
                        str(source),
                        "--library",
                        tmp,
                        "--guild",
                        "613",
                        "--guild-name",
                        "Test Guild",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("1 new/updated", buffer.getvalue())
            index = lib.load_index(tmp)
            self.assertEqual(index["sounds"][0]["guild_name"], "Test Guild")


if __name__ == "__main__":
    unittest.main()
