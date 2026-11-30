"""File S2S pipeline scaffold (B16) — mock stages, no models."""
from __future__ import annotations

import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.s2st import MockAsrStage, MockTtsStage, run_file_s2st  # noqa: E402


class TestS2st(unittest.TestCase):
    def test_mock_pipeline_writes_srt_and_wav(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            media = Path(td) / "clip.wav"
            # minimal valid-ish wav via MockTts
            MockTtsStage().synthesize("x", 2.0, media)
            out = Path(td) / "out"
            r = run_file_s2st(
                media,
                out,
                translator_provider="mock",
                make_audio=True,
            )
            self.assertTrue(r.ok, r.message)
            self.assertGreaterEqual(r.cue_count, 1)
            self.assertTrue(Path(r.out_srt).is_file())
            self.assertIn("-->", Path(r.out_srt).read_text(encoding="utf-8-sig"))
            self.assertTrue(r.out_audio and Path(r.out_audio).is_file())
            # wav has frames
            with wave.open(r.out_audio, "rb") as w:
                self.assertGreater(w.getnframes(), 0)
            self.assertEqual(r.stages["mt"], "mock")

    def test_sidecar_srt_used_for_asr(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            media = Path(td) / "clip.wav"
            MockTtsStage().synthesize("x", 6.0, media)
            srt = Path(td) / "clip_en.srt"
            srt.write_text(
                "1\n00:00:00,000 --> 00:00:03,000\nPrivet\n\n"
                "2\n00:00:03,000 --> 00:00:06,000\nPoka\n",
                encoding="utf-8",
            )
            r = run_file_s2st(
                media,
                Path(td) / "o",
                translator_provider="mock",
                sidecar_srt=srt,
                make_audio=False,
            )
            self.assertTrue(r.ok, r.message)
            self.assertEqual(r.cue_count, 2)
            self.assertIn("Privet", r.srt_content or Path(r.out_srt).read_text())

    def test_missing_media(self) -> None:
        r = run_file_s2st(Path("/no/such/file.mp4"), Path(tempfile.mkdtemp()))
        self.assertFalse(r.ok)

    def test_mock_asr_segment_count(self) -> None:
        cues = MockAsrStage().transcribe(Path("x.wav"), 20.0)
        self.assertEqual(len(cues), 5)  # 20/4
        self.assertEqual(cues[0].id, "1")


if __name__ == "__main__":
    unittest.main()
