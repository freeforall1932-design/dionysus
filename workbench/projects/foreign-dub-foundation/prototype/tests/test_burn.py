"""B17 burn-in via ffmpeg subtitles filter (skips if ffmpeg missing)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# sandbox static ffmpeg (optional)
_extra = Path.home() / ".local" / "bin"
if _extra.is_dir():
    import os
    os.environ["PATH"] = f"{_extra}{os.pathsep}" + os.environ.get("PATH", "")

from app.media import burn_subtitles, find_ffmpeg  # noqa: E402
from app.providers import ProviderError  # noqa: E402


def _make_video(path: Path) -> bool:
    ff = find_ffmpeg()
    if not ff:
        return False
    cmd = [
        ff,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=2:size=320x240:rate=10",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0 and path.is_file()


class TestBurn(unittest.TestCase):
    def test_missing_ffmpeg_message_or_success(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "v.mp4"
            srt = Path(td) / "s.srt"
            srt.write_text(
                "1\n00:00:00,000 --> 00:00:01,500\nHello burn\n\n",
                encoding="utf-8",
            )
            out = Path(td) / "o.mp4"
            if not find_ffmpeg():
                with self.assertRaises(ProviderError) as ctx:
                    burn_subtitles(video, srt, out)
                self.assertIn("ffmpeg", str(ctx.exception))
                return
            if not _make_video(video):
                self.skipTest("cannot encode test video on this host")
            burn_subtitles(video, srt, out)
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 1000)

    def test_missing_video(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            srt = Path(td) / "s.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n\n", encoding="utf-8")
            with self.assertRaises(ProviderError):
                burn_subtitles(Path(td) / "nope.mp4", srt, Path(td) / "o.mp4")

    def test_style_allowlist_rejects_filter_injection_before_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "v.mp4"
            srt = Path(td) / "s.srt"
            video.write_bytes(b"video")
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n\n", encoding="utf-8")
            with patch("app.media.find_ffmpeg", return_value="/fake/ffmpeg"), patch("subprocess.run") as run:
                with self.assertRaises(ProviderError):
                    burn_subtitles(video, srt, Path(td) / "o.mp4", style="FontSize=24':vflip")
                run.assert_not_called()

    def test_valid_style_reaches_ffmpeg_as_one_filter_argument(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "v.mp4"
            srt = Path(td) / "s.srt"
            out = Path(td) / "o.mp4"
            video.write_bytes(b"video")
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n\n", encoding="utf-8")

            def fake_run(cmd, **kwargs):
                out.write_bytes(b"encoded")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with patch("app.media.find_ffmpeg", return_value="/fake/ffmpeg"), patch("subprocess.run", side_effect=fake_run) as run:
                burn_subtitles(video, srt, out, style="FontSize=24,OutlineColour=&H000000&")
                command = run.call_args.args[0]
                self.assertIn("force_style='FontSize=24,OutlineColour=&H000000&'", command[command.index("-vf") + 1])


if __name__ == "__main__":
    unittest.main()
