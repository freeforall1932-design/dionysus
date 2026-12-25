"""Offline regressions for hostile sound IDs and library index paths."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soundboard_porter import extract, library  # noqa: E402


class LibraryContainmentTests(unittest.TestCase):
    def test_absolute_and_traversing_sound_ids_do_not_fetch_or_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            root.mkdir()
            outside = Path(tmp) / "outside.mp3"
            for sound_id in (str(outside.with_suffix("")), "../../escape"):
                with self.subTest(sound_id=sound_id):
                    calls = []

                    def fetcher(url: str) -> bytes:
                        calls.append(url)
                        return b"ID3 hostile"

                    ref = extract.SoundRef(sound_id=sound_id, name="hostile", guild_id="613")
                    ok, failed = extract.download_sounds([ref], root, fetcher=fetcher)
                    self.assertEqual(ok, [])
                    self.assertEqual(len(failed), 1)
                    self.assertEqual(calls, [])
                    self.assertFalse(outside.exists())
                    self.assertFalse((Path(tmp) / "escape.mp3").exists())

    def test_absolute_index_path_is_unavailable_to_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            root.mkdir()
            outside = Path(tmp) / "outside.mp3"
            outside.write_bytes(b"ID3 outside")
            index = library.load_index(root)
            index["sounds"].append(
                library.make_record(
                    sound_id="111",
                    name="outside",
                    guild_id="613",
                    relpath=str(outside),
                    sha256="a" * 64,
                    source="capture",
                )
            )
            row = library.LibraryView(root, index).rows[0]
            self.assertFalse(row.exists)
            self.assertNotEqual(row.abspath, outside)

    def test_traversal_and_symlink_escape_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            root.mkdir()
            outside = Path(tmp) / "library_evil"
            outside.mkdir()
            secret = outside / "secret.mp3"
            secret.write_bytes(b"ID3 secret")
            for relpath in ("../library_evil/secret.mp3", str(secret)):
                with self.subTest(relpath=relpath):
                    row = library.sound_rows(root, {"sounds": [{"relpath": relpath}]})[0]
                    self.assertFalse(row.exists)
                    self.assertNotEqual(row.abspath, secret)

            (root / "sounds").mkdir()
            (root / "sounds" / "linked").symlink_to(outside, target_is_directory=True)
            row = library.sound_rows(
                root, {"sounds": [{"relpath": "sounds/linked/secret.mp3"}]}
            )[0]
            self.assertFalse(row.exists)

    def test_handdrop_rejects_hostile_guild_before_creating_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            source = Path(tmp) / "sound.mp3"
            source.write_bytes(b"ID3")
            with self.assertRaises(ValueError):
                library.index_hand_drop(root, [source], guild_id="../escape")
            self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
