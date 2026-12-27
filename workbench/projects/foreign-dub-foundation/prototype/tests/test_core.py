"""Headless unit tests — no API key, no Qt required for core IO/providers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

# allow `python -m unittest discover -s tests` from prototype/
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.cues import Cue, SubtitleDocument  # noqa: E402
from app.providers import (  # noqa: E402
    GeminiTranslationProvider,
    MockTranslationProvider,
    ProviderError,
    TranslationRequest,
    get_provider,
)
from app.subtitle_io import (  # noqa: E402
    format_timestamp,
    load_subtitle_file,
    parse_srt,
    parse_vtt,
    render_srt,
    render_vtt,
    save_subtitle_file,
    validate_cue_integrity,
)


SRT_SAMPLE = """1
00:00:00,000 --> 00:00:01,500
Bonjour tout le monde

2
00:00:01,600 --> 00:00:03,200
Comment ça va ?

3
00:00:03,300 --> 00:00:05,000
Je suis ravi de vous rencontrer.
"""

VTT_SAMPLE = """WEBVTT

1
00:00:00.000 --> 00:00:01.500
Bonjour tout le monde

2
00:00:01.600 --> 00:00:03.200
Comment ça va ?
"""


class TestSrtRoundTrip(unittest.TestCase):
    def test_parse_preserves_ids_and_times(self) -> None:
        cues = parse_srt(SRT_SAMPLE)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0].id, "1")
        self.assertAlmostEqual(cues[0].start, 0.0)
        self.assertAlmostEqual(cues[0].end, 1.5)
        self.assertAlmostEqual(cues[2].start, 3.3)
        self.assertIn("rencontrer", cues[2].source_text)

    def test_render_target_only_keeps_timing(self) -> None:
        cues = parse_srt(SRT_SAMPLE)
        for c in cues:
            c.translated_text = f"[EN] {c.source_text}"
        text = render_srt(cues, mode="target_only")
        self.assertIn("00:00:00,000 --> 00:00:01,500", text)
        self.assertIn("[EN] Bonjour", text)
        self.assertNotIn("00:00:00,001", text)

    def test_validate_integrity_on_copy(self) -> None:
        cues = parse_srt(SRT_SAMPLE)
        copy = [Cue(**{**c.__dict__}) for c in cues]
        self.assertEqual(validate_cue_integrity(cues, copy), [])

    def test_validate_detects_timing_change(self) -> None:
        cues = parse_srt(SRT_SAMPLE)
        broken = [Cue(**{**c.__dict__}) for c in cues]
        broken[0].start = 9.9
        problems = validate_cue_integrity(cues, broken)
        self.assertTrue(any("timing" in p for p in problems))


class TestVtt(unittest.TestCase):
    def test_parse_and_render(self) -> None:
        cues = parse_vtt(VTT_SAMPLE)
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[1].end, 3.2)
        out = render_vtt(cues, mode="source_only")
        self.assertTrue(out.startswith("WEBVTT"))
        self.assertIn("00:00:01.600 --> 00:00:03.200", out)

    def test_format_timestamp_srt_vs_vtt(self) -> None:
        self.assertEqual(format_timestamp(1.5, "srt"), "00:00:01,500")
        self.assertEqual(format_timestamp(1.5, "vtt"), "00:00:01.500")


class TestFileIO(unittest.TestCase):
    def test_load_and_save(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "demo.srt"
            p.write_text(SRT_SAMPLE, encoding="utf-8")
            doc = load_subtitle_file(p)
            self.assertEqual(doc.source_format, "srt")
            self.assertEqual(len(doc), 3)
            for c in doc.cues:
                c.translated_text = "EN " + c.source_text
            out = Path(td) / "demo_en.srt"
            save_subtitle_file(out, doc.cues, mode="target_only")
            again = load_subtitle_file(out)
            self.assertEqual(len(again), 3)
            problems = validate_cue_integrity(doc.cues, again.cues)
            # source differs after target_only export (expected); ids/times must match
            for pr in problems:
                self.assertNotIn("timing", pr)
                self.assertNotIn("id", pr)


class TestProviders(unittest.TestCase):
    def test_mock_aligns_and_keeps_cues(self) -> None:
        cues = parse_srt(SRT_SAMPLE)
        snap = [Cue(**{**c.__dict__}) for c in cues]
        p = MockTranslationProvider()
        req = TranslationRequest(cues=cues, quality="medium")
        res = p.translate(req)
        self.assertEqual(len(res.translated), len(cues))
        self.assertTrue(all(t.startswith("[EN]") for t in res.translated))
        self.assertEqual(validate_cue_integrity(snap, cues), [])

    def test_get_provider_default_mock(self) -> None:
        self.assertIsInstance(get_provider("mock"), MockTranslationProvider)
        self.assertIsInstance(get_provider("nope"), MockTranslationProvider)

    def test_gemini_without_key_raises(self) -> None:
        p = GeminiTranslationProvider(api_key="")
        with self.assertRaises(ProviderError):
            p.translate(TranslationRequest(cues=parse_srt(SRT_SAMPLE)))

    def test_gemini_with_key_uses_mocked_network_error(self) -> None:
        """HTTP errors are surfaced without contacting Google in the test suite."""
        import urllib.error
        from unittest.mock import patch

        from app.cues import Cue
        from app.providers import ProviderError, TranslationRequest
        from app.providers.gemini_stub import GeminiTranslationProvider

        p = GeminiTranslationProvider(api_key="test-key-not-real", model="gemini-2.5-flash")
        req = TranslationRequest(
            cues=[Cue(id="1", start=0.0, end=1.0, source_text="Bonjour")]
        )
        with patch(
            "app.providers.gemini_stub.urllib.request.urlopen",
            side_effect=urllib.error.URLError("offline test"),
        ) as urlopen:
            with self.assertRaises(ProviderError) as ctx:
                p.translate(req)
        urlopen.assert_called_once()
        request = urlopen.call_args.args[0]
        self.assertIn("/models/gemini-2.5-flash:generateContent", request.full_url)
        self.assertEqual(request.get_method(), "POST")
        msg = str(ctx.exception)
        self.assertNotIn("not wired yet", msg)
        self.assertNotIn("M0 research spike", msg)
        self.assertTrue(
            "network" in msg or "HTTP" in msg or "Gemini" in msg,
            msg,
        )


if __name__ == "__main__":
    unittest.main()
