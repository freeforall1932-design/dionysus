"""Display heuristics: cue overrun and batch helpers (no network)."""
from __future__ import annotations

from .cues import Cue

# Rough reading-speed thresholds (chars per second). Subtitle tools vary;
# these are conservative warnings, not hard rejects.
CPS_SOFT = 17.0  # mild
CPS_HARD = 25.0  # likely unreadable


def duration_seconds(cue: Cue) -> float:
    return max(0.0, cue.end - cue.start)


def chars_per_second(text: str, cue: Cue) -> float:
    dur = duration_seconds(cue)
    if dur <= 0:
        return float("inf") if text else 0.0
    return len(text) / dur


def overrun_level(text: str, cue: Cue) -> str:
    """'' | 'soft' | 'hard'"""
    if not text.strip():
        return ""
    cps = chars_per_second(text, cue)
    if cps >= CPS_HARD:
        return "hard"
    if cps >= CPS_SOFT:
        return "soft"
    return ""


def overrun_message(text: str, cue: Cue) -> str:
    level = overrun_level(text, cue)
    if not level:
        return ""
    cps = chars_per_second(text, cue)
    return (
        f"Cue {cue.id}: English ~{cps:.1f} chars/s "
        f"({'likely too fast' if level == 'hard' else 'a bit fast'}) "
        f"over {duration_seconds(cue):.1f}s"
    )


def batch_cues(cues: list[Cue], size: int = 8, context: int = 2) -> list[list[int]]:
    """Return batches of primary indices; `context` neighbors are for prompts only.

    IDs/timestamps stay on the Cue objects; batches never merge text into one blob
    that a model must re-split with timings.
    """
    if size < 1:
        size = 1
    if not cues:
        return []
    out: list[list[int]] = []
    for start in range(0, len(cues), size):
        out.append(list(range(start, min(start + size, len(cues)))))
    _ = context  # callers attach neighbor text when building prompts
    return out
