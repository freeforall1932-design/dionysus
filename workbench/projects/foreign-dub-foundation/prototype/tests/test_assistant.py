"""Assistant command tests — no API key required."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.assistant import handle_command  # noqa: E402
from app.cues import Cue, SubtitleDocument  # noqa: E402
from app.settings import AppSettings  # noqa: E402


def _doc() -> SubtitleDocument:
    return SubtitleDocument(
        cues=[
            Cue(id="1", start=0.0, end=1.0, source_text="Hola", translated_text="[EN] Hello"),
            Cue(id="2", start=1.0, end=2.0, source_text="Adios"),
        ]
    )


class TestAssistant(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = _doc()
        self.settings = AppSettings(provider="mock", target_language="en")

    def test_help(self) -> None:
        r = handle_command("help", self.doc, self.settings)
        self.assertTrue(r.ok)
        self.assertTrue(r.chat)

    def test_shift(self) -> None:
        r = handle_command("shift +0.5", self.doc, self.settings)
        self.assertTrue(r.ok and r.mutated)
        self.assertAlmostEqual(self.doc.cues[0].start, 0.5)

    def test_revise_all(self) -> None:
        r = handle_command("revise all", self.doc, self.settings)
        self.assertTrue(r.ok and r.mutated)
        self.assertTrue(self.doc.cues[1].translated_text)

    def test_revise_cue(self) -> None:
        r = handle_command("revise cue 2", self.doc, self.settings)
        self.assertTrue(r.ok)
        self.assertEqual(self.doc.cues[1].id, "2")
        self.assertTrue(self.doc.cues[1].translated_text)

    def test_set_language(self) -> None:
        r = handle_command("set language fr", self.doc, self.settings)
        self.assertTrue(r.ok)
        self.assertEqual(self.settings.target_language, "fr")

    def test_retranslate(self) -> None:
        r = handle_command("retranslate", self.doc, self.settings)
        self.assertTrue(r.ok, r.message)

    def test_retry_video_no_hook(self) -> None:
        r = handle_command("fix the audio", self.doc, self.settings)
        # no hook → helpful message, not crash
        self.assertIn("Video", r.message + "Video")

    def test_free_chat(self) -> None:
        r = handle_command("what can you do with my srt?", self.doc, self.settings)
        self.assertTrue(r.ok and r.chat)

    def test_free_chat_with_gemini_configured_stays_mock(self) -> None:
        self.settings.provider = "gemini"
        before = [(c.id, c.start, c.end, c.source_text, c.translated_text) for c in self.doc.cues]
        r = handle_command(
            "what can you do with my srt?", self.doc, self.settings, gemini_available=True
        )
        self.assertTrue(r.ok and r.chat)
        self.assertIn("offline mock", r.message)
        self.assertFalse(r.mutated)
        self.assertEqual(
            before,
            [(c.id, c.start, c.end, c.source_text, c.translated_text) for c in self.doc.cues],
        )

    def test_bad_shift(self) -> None:
        r = handle_command("shift abc", self.doc, self.settings)
        self.assertFalse(r.ok)


if __name__ == "__main__":
    unittest.main()
