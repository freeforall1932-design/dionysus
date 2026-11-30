"""Provider interfaces (replaceable Google / local adapters)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..cues import Cue


@dataclass
class TranslationRequest:
    cues: list[Cue]
    target_language: str = "en"
    quality: str = "medium"  # low | medium | high (xhigh only if provider supports)
    glossary: dict[str, str] | None = None
    context_window: int = 2  # neighboring cues sent for context


@dataclass
class TranslationResult:
    translated: list[str]  # parallel to request.cues
    provider: str
    notes: str = ""


class TranslationProvider(ABC):
    name: str = "base"

    @abstractmethod
    def translate(self, request: TranslationRequest) -> TranslationResult:
        """Return English (or target) strings aligned to request.cues.

        Implementations must NOT rewrite cue ids or timestamps.
        """


class ProviderError(RuntimeError):
    """Shown to the user for quota, auth, network, and config failures."""


# Later milestones — declared so UI stubs can reference them.
class TranscriptionProvider(ABC):
    @abstractmethod
    def transcribe(self, audio_path: str) -> list[Cue]:
        raise NotImplementedError


class SpeechSynthesisProvider(ABC):
    @abstractmethod
    def synthesize_segment(self, text: str, out_path: str) -> str:
        raise NotImplementedError


class LiveTranslationProvider(ABC):
    @abstractmethod
    def start(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def stop(self) -> None:
        raise NotImplementedError
