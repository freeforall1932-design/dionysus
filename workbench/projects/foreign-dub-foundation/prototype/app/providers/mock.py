"""Offline mock translator — no network, no API key."""
from __future__ import annotations

from ..cues import Cue
from .base import TranslationProvider, TranslationRequest, TranslationResult


class MockTranslationProvider(TranslationProvider):
    name = "mock"

    def translate(self, request: TranslationRequest) -> TranslationResult:
        out: list[str] = []
        for cue in request.cues:
            src = cue.source_text.strip()
            if not src:
                out.append("")
                continue
            # Deterministic pseudo-translation good enough for UI/export tests.
            # Context window is accepted so the interface matches real providers.
            _ = request.context_window
            gloss = request.glossary or {}
            text = src
            for k, v in gloss.items():
                if k in text:
                    text = text.replace(k, v)
            out.append(f"[EN] {text}")
        return TranslationResult(
            translated=out,
            provider=self.name,
            notes=f"mock quality={request.quality} lang={request.target_language}",
        )


def sample_cues() -> list[Cue]:
    return [
        Cue(id="1", start=0.0, end=1.5, source_text="Bonjour tout le monde"),
        Cue(id="2", start=1.6, end=3.2, source_text="Comment ça va ?"),
        Cue(id="3", start=3.3, end=5.0, source_text="Je suis ravi de vous rencontrer."),
    ]
