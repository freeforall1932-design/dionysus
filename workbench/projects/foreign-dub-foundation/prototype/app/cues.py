"""Structured subtitle cues — application-controlled IDs and timestamps."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Cue:
    """One subtitle cue. Timestamps and ids are never sent to a model as rewrite targets."""

    id: str
    start: float
    end: float
    source_text: str
    translated_text: str = ""
    speaker_id: Optional[str] = None
    # reserved for future; kept so export round-trips stay honest
    meta: dict = field(default_factory=dict)

    @property
    def is_translated(self) -> bool:
        return bool(self.translated_text.strip())


@dataclass
class SubtitleDocument:
    cues: list[Cue]
    source_path: str = ""
    source_format: str = "srt"  # srt | vtt
    source_language_hint: str = ""

    def __len__(self) -> int:
        return len(self.cues)

    def translated_count(self) -> int:
        return sum(1 for c in self.cues if c.is_translated)
