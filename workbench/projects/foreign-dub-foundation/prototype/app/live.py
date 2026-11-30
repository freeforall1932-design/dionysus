"""Near-live translation session from a local audio/video file (M2 scaffold)."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cues import Cue
from .providers import ProviderError, get_provider
from .media import MockAsrProvider, find_ffmpeg, extract_audio
import tempfile


@dataclass
class LiveSegment:
    index: int
    start: float
    end: float
    source: str
    target: str


@dataclass
class LiveSession:
    path: str = ""
    status: str = "idle"  # idle | running | done | error
    message: str = ""
    segments: list[LiveSegment] = field(default_factory=list)
    mode: str = "file"  # file | mic | system (latter two untested)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _thread: threading.Thread | None = field(default=None, repr=False)

    def to_json(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "path": self.path,
            "mode": self.mode,
            "segments": [s.__dict__ for s in self.segments],
            "ffmpeg": bool(find_ffmpeg()),
        }


SESSION = LiveSession()


def _simulate_stream(session: LiveSession, cues: list[Cue], delay: float = 0.05) -> None:
    """Push segments with small delay so UI can show progressive output.

    Real Gemini Live Translate replaces the inner translate call after M0.
    """
    provider = get_provider("mock")
    from .providers import TranslationRequest

    try:
        result = provider.translate(TranslationRequest(cues=list(cues)))
    except ProviderError as exc:
        session.status = "error"
        session.message = str(exc)
        return

    session.status = "running"
    session.message = f"Streaming {len(cues)} segments (mock live; M0 gates Gemini Live)"
    for i, (cue, en) in enumerate(zip(cues, result.translated)):
        if session._stop.is_set():
            session.status = "idle"
            session.message = "Stopped."
            return
        session.segments.append(
            LiveSegment(
                index=i + 1,
                start=cue.start,
                end=cue.end,
                source=cue.source_text,
                target=en,
            )
        )
        time.sleep(delay)
    session.status = "done"
    session.message = (
        f"Completed {len(session.segments)} segments. "
        "True speech-to-speech needs gemini-3.5-live-translate-preview (M0)."
    )


def start_file_session(path: Path) -> LiveSession:
    if SESSION.status == "running":
        raise ProviderError("A live session is already running.")
    if not path.is_file():
        raise ProviderError(f"File not found: {path}")

    # Build cue list: prefer sibling SRT, else mock ASR on extracted audio
    cues: list[Cue] = []
    for cand in (
        path.with_suffix(".srt"),
        path.with_suffix(".vtt"),
        path.parent / (path.stem + ".srt"),
    ):
        if cand.is_file():
            from .subtitle_io import load_subtitle_file

            cues = load_subtitle_file(cand).cues
            break

    if not cues:
        suffix = path.suffix.lower()
        if suffix in (".srt", ".vtt"):
            from .subtitle_io import load_subtitle_file

            cues = load_subtitle_file(path).cues
        else:
            # extract if needed then mock ASR
            tmp_audio = path
            if suffix != ".wav" and find_ffmpeg():
                with tempfile.TemporaryDirectory(prefix="live_") as td:
                    tmp = Path(td) / "a.wav"
                    extract_audio(path, tmp)
                    cues = MockAsrProvider().transcribe(str(tmp))
            elif suffix == ".wav":
                cues = MockAsrProvider().transcribe(str(path))
            else:
                cues = MockAsrProvider().transcribe(str(path))

    SESSION.path = str(path)
    SESSION.segments = []
    SESSION._stop.clear()
    SESSION.status = "running"
    SESSION.message = "Starting…"
    SESSION._thread = threading.Thread(
        target=_simulate_stream, args=(SESSION, cues), daemon=True
    )
    SESSION._thread.start()
    return SESSION


def stop_session() -> LiveSession:
    SESSION._stop.set()
    if SESSION.status == "running":
        SESSION.message = "Stop requested…"
    return SESSION


def get_session() -> LiveSession:
    return SESSION
