"""Offline tests for the capture parser and CDN downloader.

Run from the project folder: python3 -m unittest discover -s tests -q
No network: every download goes through an injected fake fetcher.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soundboard_porter import extract as ex  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "capture_frame.json"

MP3_BYTES = b"ID3\x04fake-mp3-payload"
OGG_BYTES = b"OggS\x00fake-ogg-payload"


def fetcher_for(mapping: dict[str, bytes], fail_ids: set[str] | None = None):
    fail_ids = fail_ids or set()

    def fetch(url: str) -> bytes:
        sound_id = url.rsplit("/", 1)[-1]
        if sound_id in fail_ids:
            raise OSError("simulated network failure")
        if sound_id not in mapping:
            raise KeyError(f"unexpected url {url}")
        return mapping[sound_id]

    return fetch


class ParseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_parse_full_gateway_frame(self) -> None:
        refs = ex.parse_capture(self.payload)
        self.assertEqual(len(refs), 2)
        first = refs[0]
        self.assertEqual(first.sound_id, "1106714396018884649")
        self.assertEqual(first.name, "Yay")
        self.assertEqual(first.guild_id, "613425648685547541")
        self.assertEqual(first.volume, 1.0)
        self.assertIsNone(first.emoji)
        self.assertEqual(first.emoji_id, "989193655938064464")
        self.assertTrue(first.available)
        second = refs[1]
        self.assertEqual(second.emoji, "\U0001f624")
        self.assertEqual(second.volume, 0.5)
        self.assertFalse(second.available)

    def test_parse_bare_d_object(self) -> None:
        refs = ex.parse_capture(self.payload["d"])
        self.assertEqual([r.sound_id for r in refs], [
            "1106714396018884649",
            "1234567890123456789",
        ])

    def test_parse_items_wrapper(self) -> None:
        refs = ex.parse_capture({"items": self.payload["d"]["soundboard_sounds"]})
        self.assertEqual(len(refs), 2)

    def test_parse_bare_list(self) -> None:
        refs = ex.parse_capture(self.payload["d"]["soundboard_sounds"])
        self.assertEqual(len(refs), 2)

    def test_parse_dump_containing_the_op31_request(self) -> None:
        dump = [
            {"op": 31, "d": {"guild_ids": ["613425648685547541"]}},
            self.payload,
        ]
        refs = ex.parse_capture(dump)
        self.assertEqual(len(refs), 2)

    def test_request_only_raises_targeted_error(self) -> None:
        with self.assertRaisesRegex(ex.ExtractError, "opcode 31"):
            ex.parse_capture({"op": 31, "d": {"guild_ids": ["1"]}})

    def test_garbage_raises(self) -> None:
        for garbage in ("nope", 42, {"unrelated": True}, [], [1, 2]):
            with self.subTest(garbage=garbage):
                with self.assertRaises(ex.ExtractError):
                    ex.parse_capture(garbage)

    def test_invalid_entries_are_skipped_not_fatal(self) -> None:
        payload = {
            "guild_id": "555",
            "soundboard_sounds": [
                {"name": "ok", "sound_id": "111"},
                {"name": "no id"},
                "not a dict",
            ],
        }
        refs = ex.parse_capture(payload)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].guild_id, "555")

    def test_duplicate_sound_ids_dedupe(self) -> None:
        sound = {"name": "dup", "sound_id": "42", "guild_id": "1"}
        refs = ex.parse_capture([sound, dict(sound), {"d": sound}])
        self.assertEqual(len(refs), 1)

    def test_cdn_url(self) -> None:
        ref = ex.SoundRef(sound_id="1106714396018884649", name="Yay")
        self.assertEqual(
            ref.cdn_url,
            "https://cdn.discordapp.com/soundboard-sounds/1106714396018884649",
        )

    def test_volume_is_clamped(self) -> None:
        refs = ex.parse_capture([{"sound_id": "9", "name": "x", "volume": 7}])
        self.assertEqual(refs[0].volume, 1.0)


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.refs = [
            ex.SoundRef(sound_id="111", name="a", guild_id="613"),
            ex.SoundRef(sound_id="222", name="b", guild_id="613"),
        ]
        self.mapping = {"111": MP3_BYTES, "222": OGG_BYTES}

    def test_download_writes_files_and_sniffs_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok, failed = ex.download_sounds(self.refs, tmp, fetcher=fetcher_for(self.mapping))
            self.assertEqual(failed, [])
            self.assertEqual(len(ok), 2)
            by_id = {item.ref.sound_id: item for item in ok}
            self.assertEqual(by_id["111"].relpath, "sounds/613/111.mp3")
            self.assertEqual(by_id["222"].relpath, "sounds/613/222.ogg")
            self.assertEqual(
                by_id["111"].sha256, hashlib.sha256(MP3_BYTES).hexdigest()
            )
            written = Path(tmp) / "sounds" / "613" / "111.mp3"
            self.assertEqual(written.read_bytes(), MP3_BYTES)

    def test_failures_are_collected_not_fatal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok, failed = ex.download_sounds(
                self.refs, tmp, fetcher=fetcher_for(self.mapping, fail_ids={"222"})
            )
            self.assertEqual(len(ok), 1)
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0][0].sound_id, "222")

    def test_existing_file_is_reused_without_network(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sounds" / "613" / "111.mp3"
            path.parent.mkdir(parents=True)
            path.write_bytes(MP3_BYTES)

            def must_not_fetch(url: str) -> bytes:
                raise AssertionError(f"network called for {url}")

            ok, failed = ex.download_sounds(self.refs, tmp, fetcher=must_not_fetch)
            # 111 comes from disk untouched; 222 has no file, so the
            # no-network fetcher must have failed it instead of being called
            # for 111.
            self.assertEqual(len(ok), 1)
            self.assertEqual(ok[0].ref.sound_id, "111")
            self.assertEqual(ok[0].sha256, hashlib.sha256(MP3_BYTES).hexdigest())
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0][0].sound_id, "222")

    def test_sounds_without_guild_land_in_default(self) -> None:
        ref = ex.SoundRef(sound_id="333", name="c")
        with tempfile.TemporaryDirectory() as tmp:
            ok, failed = ex.download_sounds([ref], tmp, fetcher=fetcher_for({"333": MP3_BYTES}))
            self.assertEqual(failed, [])
            self.assertEqual(ok[0].relpath, "sounds/default/333.mp3")


class CliTests(unittest.TestCase):
    def test_dry_run_lists_sounds_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            import io
            from contextlib import redirect_stdout

            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = ex.main([str(FIXTURE), "--library", tmp, "--dry-run"])
            self.assertEqual(code, 0)
            self.assertIn("2 sound(s)", buffer.getvalue())
            self.assertFalse((Path(tmp) / "index.json").exists())
            self.assertFalse((Path(tmp) / "sounds").exists())

    def test_missing_capture_file_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code = ex.main([str(Path(tmp) / "absent.json"), "--library", tmp])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
