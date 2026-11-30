"""Gemini text translation stub.

M0 research gate: verify free-tier model id, quotas, auth, and data-use terms
before enabling live calls. This class fails clearly until that lands.
"""
from __future__ import annotations

import os

from .base import (
    ProviderError,
    TranslationProvider,
    TranslationRequest,
    TranslationResult,
)

# Placeholder only — replace after docs/google-cost-privacy.md M0 report.
DEFAULT_MODEL = "verify-in-m0-gemini-flash-lite"


class GeminiTranslationProvider(TranslationProvider):
    name = "gemini"

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.model = model

    def translate(self, request: TranslationRequest) -> TranslationResult:
        if not self.api_key:
            raise ProviderError(
                "Missing GEMINI_API_KEY. Add it in Settings or the environment. "
                "Mock provider works offline without a key."
            )
        raise ProviderError(
            "Gemini live translate is not wired yet (M0 research spike). "
            f"Would call model={self.model!r} with {len(request.cues)} cues. "
            "See docs feasibility report before enabling."
        )
