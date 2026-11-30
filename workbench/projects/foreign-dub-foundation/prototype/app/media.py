"""Local video/audio → English SRT (ffmpeg extract + ASR provider)."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .cues import Cue, SubtitleDocument
from .providers import ProviderError, TranslationRequest, get_provider
from .subtitle_io import save_subtitle_file


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


@dataclass
class VideoJobResult:
    ok: bool
    message: str
    out_path: str = ""
    cue_count: int = 0
    stage: str = ""  # extract | asr | translate | write


class MockAsrProvider:
    """Deterministic placeholder ASR — replaces real Google ASR after M0."""

    name = "mock-asr"

    def transcribe(self, audio_path: str) -> list[Cue]:
        # Synthetic cues so the pipeline can be bug-hunted without cloud ASR.
        p = Path(audio_path)
        return [
            Cue(id="1", start=0.0, end=2.0, source_text=f"[mock asr of {p.name}]"),
            Cue(id="2", start=2.1, end=4.0, source_text="Replace with Gemini Transcribe after M0."),
        ]


def extract_audio(video: Path, out_wav: Path) -> None:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise ProviderError(
            "ffmpeg not found on PATH. Install ffmpeg to extract audio from video, "
            "or use the Subtitles tab with an existing SRT/VTT."
        )
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "wav",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not out_wav.is_file():
        tail = (proc.stderr or "")[-800:]
        raise ProviderError(f"ffmpeg failed ({proc.returncode}): {tail}")


def video_to_english_srt(
    video: Path,
    out_srt: Path,
    asr=None,
    translator_provider: str = "mock",
    quality: str = "medium",
) -> VideoJobResult:
    if not video.is_file():
        return VideoJobResult(False, f"missing video: {video}", stage="extract")
    suffix = video.suffix.lower()
    if suffix not in (
        ".mp4",
        ".mkv",
        ".mov",
        ".webm",
        ".avi",
        ".m4v",
        ".mp3",
        ".wav",
        ".m4a",
        ".flac",
        ".ogg",
    ):
        return VideoJobResult(
            False, f"unsupported container {suffix or '(none)'}", stage="extract"
        )

    with tempfile.TemporaryDirectory(prefix="dubvid_") as td:
        audio = Path(td) / "audio.wav"
        try:
            # Audio-only inputs skip extract when possible; still normalize via ffmpeg if present
            if find_ffmpeg() and suffix not in (".wav",):
                extract_audio(video, audio)
                stage_audio = audio
            elif suffix == ".wav":
                stage_audio = video
            else:
                # no ffmpeg: only allow already-wav; else clear error
                return VideoJobResult(
                    False,
                    "ffmpeg required for non-wav media (not installed)",
                    stage="extract",
                )
        except ProviderError as exc:
            return VideoJobResult(False, str(exc), stage="extract")

        asr = asr or MockAsrProvider()
        try:
            cues = asr.transcribe(str(stage_audio))
        except ProviderError as exc:
            return VideoJobResult(False, str(exc), stage="asr")
        if not cues:
            return VideoJobResult(False, "ASR returned no cues", stage="asr")

        doc = SubtitleDocument(
            cues=cues, source_path=str(video), source_format="srt"
        )
        provider = get_provider(translator_provider)
        try:
            result = provider.translate(
                TranslationRequest(cues=doc.cues, quality=quality)
            )
        except ProviderError as exc:
            return VideoJobResult(False, str(exc), stage="translate")
        if len(result.translated) != len(doc.cues):
            return VideoJobResult(False, "translator length mismatch", stage="translate")
        for cue, en in zip(doc.cues, result.translated):
            cue.translated_text = en

        out_srt.parent.mkdir(parents=True, exist_ok=True)
        try:
            save_subtitle_file(out_srt, doc.cues, fmt="srt", mode="target_only")
        except OSError as exc:
            return VideoJobResult(False, f"write failed: {exc}", stage="write")

    return VideoJobResult(
        True,
        f"Wrote {out_srt.name} ({len(doc)} cues) via {asr.name} + mock translate "
        "(ASR/translate real path waits on M0)",
        out_path=str(out_srt),
        cue_count=len(doc),
        stage="write",
    )
