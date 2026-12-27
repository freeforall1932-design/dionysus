"""Injected-transport Gemini subtitle tests — no network."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.cues import Cue  # noqa: E402
from app.providers import ProviderError, TranslationRequest  # noqa: E402
from app.providers.gemini_stub import (  # noqa: E402
    GeminiTranslationProvider,
    M0_ACCEPTED,
)


def _req(n: int = 2) -> TranslationRequest:
    cues = [
        Cue(id=str(i + 1), start=float(i), end=float(i) + 1, source_text=f"Privet {i}")
        for i in range(n)
    ]
    return TranslationRequest(cues=cues, target_language="en", glossary={"Hero": "Aria"})


class TestGeminiProvider(unittest.TestCase):
    def test_m0_accepted_flag(self) -> None:
        self.assertTrue(M0_ACCEPTED)

    def test_missing_key(self) -> None:
        p = GeminiTranslationProvider(api_key="", model="m")
        with self.assertRaises(ProviderError) as ctx:
            p.translate(_req())
        self.assertIn("GEMINI_API_KEY", str(ctx.exception))

    def test_happy_path_preserves_count(self) -> None:
        def transport(model: str, payload: dict) -> dict:
            self.assertEqual(model, "m")
            self.assertIn("Glossary", payload["prompt"])
            self.assertIn("Hero → Aria", payload["prompt"])
            n = payload["prompt"].count("\n")  # not exact count
            # return 2 lines matching request
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "Hello 0\nHello 1\n"}]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 42},
            }

        p = GeminiTranslationProvider(api_key="k", model="m", transport=transport)
        r = p.translate(_req(2))
        self.assertEqual(r.provider, "gemini")
        self.assertEqual(r.translated, ["Hello 0", "Hello 1"])
        self.assertIn("42", r.notes)

    def test_wrong_line_count_raises(self) -> None:
        def transport(model: str, payload: dict) -> dict:
            return {
                "candidates": [
                    {"content": {"parts": [{"text": "only one line"}]}}
                ]
            }

        p = GeminiTranslationProvider(api_key="k", model="m", transport=transport)
        with self.assertRaises(ProviderError) as ctx:
            p.translate(_req(3))
        self.assertIn("expected 3", str(ctx.exception))

    def test_strip_number_prefix(self) -> dict:
        def transport(model: str, payload: dict) -> dict:
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "1. First\n2. Second\n"}]
                        }
                    }
                ]
            }

        p = GeminiTranslationProvider(api_key="k", model="m", transport=transport)
        r = p.translate(_req(2))
        self.assertEqual(r.translated, ["First", "Second"])

    def test_short_lines_are_handled_as_provider_errors(self) -> None:
        for text in ("1", "2", "1\n2"):
            with self.subTest(text=text):
                data = {
                    "candidates": [
                        {"content": {"parts": [{"text": text}]}}
                    ]
                }
                with self.assertRaises(ProviderError):
                    GeminiTranslationProvider._parse_lines(data, expected=3)


if __name__ == "__main__":
    unittest.main()
