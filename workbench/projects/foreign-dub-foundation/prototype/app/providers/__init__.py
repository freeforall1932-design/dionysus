from .base import (
    LiveTranslationProvider,
    ProviderError,
    SpeechSynthesisProvider,
    TranscriptionProvider,
    TranslationProvider,
    TranslationRequest,
    TranslationResult,
)
from .gemini_stub import GeminiTranslationProvider
from .mock import MockTranslationProvider

__all__ = [
    "GeminiTranslationProvider",
    "LiveTranslationProvider",
    "MockTranslationProvider",
    "ProviderError",
    "SpeechSynthesisProvider",
    "TranscriptionProvider",
    "TranslationProvider",
    "TranslationRequest",
    "TranslationResult",
]


def get_provider(name: str, **kwargs) -> TranslationProvider:
    name = (name or "mock").lower()
    if name == "gemini":
        return GeminiTranslationProvider(**kwargs)
    return MockTranslationProvider()
