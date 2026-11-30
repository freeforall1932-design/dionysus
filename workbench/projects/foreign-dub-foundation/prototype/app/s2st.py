"""File speech-to-speech pipeline (Yandex-Dub-like), offline-first.

Owner goal: Ukrainian/Russian (or any) audio → English speech + SRT for
**files** first; near-real-time later via the same stages + VAD.

Stages (docs/s2st-cpu-stack.md):
  media → ASR → MT (text) → TTS (EN) → align → EN SRT + English WAV

v1 scaffold: interfaces + **mock** stages so tests and UI work without
downloading models. Plug-ins later:
  ASR: faster-whisper (small/medium)
  MT:  NLLB-600M int8 / MADLAD-3B / Gemini (already have Gemini text)
  TTS: Kokoro-82M / Piper

Cue IDs/timestamps are app-owned end-to-end (same integrity rules as SRT).
"""
from __future__ import annotations

import math
import struct
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .cues import Cue, SubtitleDocument
from .media import find_ffmpeg, find_ffprobe, index_media
from .providers import ProviderError, TranslationRequest, get_provider
from .subtitle_io import save_subtitle_file


# ---------------------------------------------------------------------------
# Stage interfaces
# ---------------------------------------------------------------------------


class AsrStage(ABC):
    name = "asr"

    @abstractmethod
    def transcribe(self, audio_path: Path, duration_s: float) -> list[Cue]:
        """Return cues with source_text (app may fill times for mock)."""


class TtsStage(ABC):
    name = "tts"

    @abstractmethod
    def synthesize(self, text: str, duration_s: float, out_wav: Path) -> Path:
        """Write mono 16 kHz WAV for `text` (~duration_s long)."""


# ---------------------------------------------------------------------------
# Mock stages (no models — scaffold / CI)
# ---------------------------------------------------------------------------


class MockAsrStage(AsrStage):
    """Synthetic cues from duration (or sidecar SRT if present)."""

    name = "mock_asr"

    def __init__(self, sidecar_srt: Path | None = None) -> None:
        self.sidecar_srt = sidecar_srt

    def transcribe(self, audio_path: Path, duration_s: float) -> list[Cue]:
        if self.sidecar_srt and self.sidecar_srt.is_file():
            from .subtitle_io import load_subtitle_file

            doc = load_subtitle_file(self.sidecar_srt)
            # keep times/ids; text becomes source (foreign) if empty target
            out: list[Cue] = []
            for c in doc.cues:
                src = c.source_text or c.translated_text or ""
                out.append(
                    Cue(id=c.id, start=c.start, end=c.end, source_text=src)
                )
            if out:
                return out
        dur = max(duration_s, 1.0)
        # ~4 s mock lines
        n = max(1, min(50, int(dur // 4) or 1))
        step = dur / n
        cues: list[Cue] = []
        for i in range(n):
            start = i * step
            end = min(dur, start + step * 0.9)
            cues.append(
                Cue(
                    id=str(i + 1),
                    start=round(start, 3),
                    end=round(end, 3),
                    source_text=f"[mock-asr segment {i + 1}]",
                )
            )
        return cues


class MockTtsStage(TtsStage):
    """Silence (or soft tone) WAV sized to the cue window — no model."""

    name = "mock_tts"

    def __init__(self, sample_rate: int = 16000, tone: bool = False) -> None:
        self.sample_rate = sample_rate
        self.tone = tone

    def synthesize(self, text: str, duration_s: float, out_wav: Path) -> Path:
        sr = self.sample_rate
        n = max(1, int(sr * max(0.05, duration_s)))
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            frames = bytearray()
            # Very quiet 220 Hz blip if tone=True so "something" is audible;
            # default pure silence (scaffold — Kokoro replaces this).
            amp = 800 if self.tone else 0
            for i in range(n):
                if amp:
                    v = int(amp * math.sin(2 * math.pi * 220 * (i / sr)))
                else:
                    v = 0
                frames += struct.pack("<h", v)
            w.writeframes(bytes(frames))
        return out_wav


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


@dataclass
class S2stResult:
    ok: bool
    message: str
    out_srt: str = ""
    out_audio: str = ""
    cue_count: int = 0
    stages: dict[str, str] = field(default_factory=dict)
    duration_s: float = 0.0
    index: dict[str, Any] | None = None
    srt_content: str = ""
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        d = self.__dict__.copy()
        return d


def _concat_wavs(parts: list[Path], out_wav: Path, sample_rate: int = 16000) -> Path:
    """Concatenate mono 16-bit WAVs in order (stdlib only)."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        for p in parts:
            with wave.open(str(p), "rb") as src:
                if src.getsampwidth() != 2 or src.getnchannels() != 1:
                    # resample path via ffmpeg later; skip odd files
                    continue
                out.writeframes(src.readframes(src.getnframes()))
    return out_wav


def _ffmpeg_resample_concat(parts: list[Path], out_wav: Path) -> Path | None:
    ff = find_ffmpeg()
    if not ff or not parts:
        return None
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    list_file = out_wav.with_suffix(".txt")
    lines = []
    for p in parts:
        # escape single quotes for concat demuxer
        q = str(p).replace("'", "'\\''")
        lines.append(f"file '{q}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import subprocess

    cmd = [
        ff,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-ar",
        "16000",
        "-ac",
        "1",
        str(out_wav),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode == 0 and out_wav.is_file():
            return out_wav
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None


def run_file_s2st(
    media_path: Path,
    out_dir: Path,
    *,
    translator_provider: str = "mock",
    api_key: str | None = None,
    target_language: str = "en",
    quality: str = "medium",
    glossary: dict[str, str] | None = None,
    asr: AsrStage | None = None,
    tts: TtsStage | None = None,
    sidecar_srt: Path | None = None,
    make_audio: bool = True,
) -> S2stResult:
    """Run ASR → MT → TTS → align on a media file. Mock stages by default."""
    media_path = Path(media_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not media_path.is_file():
        return S2stResult(False, f"Media not found: {media_path}")

    idx = index_media(media_path)
    duration = idx.duration_s or 0.0
    warnings: list[str] = []
    if not idx.duration_s:
        warnings.append("No duration from ffprobe — using 8s mock timeline.")
        duration = 8.0
    if idx.kind == "video":
        warnings.append("Video: extracting duration only; audio work uses stripped track when available.")

    # Optional: strip audio first (reuse media.extract_audio) for real pipeline
    audio_in = media_path
    if idx.kind == "video" and find_ffmpeg():
        from .media import extract_audio

        stripped = out_dir / "work_audio.wav"
        try:
            extract_audio(media_path, stripped)
            audio_in = stripped
        except ProviderError as exc:
            warnings.append(f"Audio strip skipped: {exc}")

    # --- ASR ---
    asr = asr or MockAsrStage(sidecar_srt=sidecar_srt)
    try:
        cues = asr.transcribe(audio_in, duration)
    except Exception as exc:  # stage isolation
        return S2stResult(False, f"ASR failed: {exc}", stages={"asr": "error"})
    if not cues:
        return S2stResult(False, "ASR returned no cues", stages={"asr": "empty"})

    # --- MT (text) — integrity: never touch times ---
    before = [(c.id, c.start, c.end, c.source_text) for c in cues]
    try:
        provider = get_provider(translator_provider, api_key=api_key)
        result = provider.translate(
            TranslationRequest(
                cues=cues,
                target_language=target_language,
                quality=quality,
                glossary=glossary or None,
            )
        )
    except ProviderError as exc:
        return S2stResult(
            False,
            f"Translate failed: {exc}",
            cue_count=len(cues),
            stages={"asr": asr.name, "mt": "error"},
            duration_s=duration,
            index=idx.to_json(),
            warnings=warnings,
        )
    if len(result.translated) != len(cues):
        return S2stResult(False, "MT length mismatch — discarded", stages={"mt": "bad"})
    after = [(c.id, c.start, c.end, c.source_text) for c in cues]
    if before != after:
        return S2stResult(False, "Cue integrity broken — discarded", stages={"mt": "bad"})
    for cue, en in zip(cues, result.translated):
        cue.translated_text = en

    doc = SubtitleDocument(cues=cues, source_path=str(media_path), source_format="srt")
    srt_path = out_dir / "dub_en.srt"
    save_subtitle_file(srt_path, doc.cues, mode="target_only")
    srt_content = srt_path.read_text(encoding="utf-8-sig") if srt_path.is_file() else ""

    # --- TTS EN + align (one WAV per cue at cue duration) ---
    audio_out = ""
    tts = tts or MockTtsStage()
    if make_audio:
        parts: list[Path] = []
        for cue in cues:
            dur = max(0.1, cue.end - cue.start)
            part = out_dir / f"seg_{cue.id}.wav"
            try:
                tts.synthesize(cue.translated_text or cue.source_text, dur, part)
                parts.append(part)
            except Exception as exc:
                warnings.append(f"TTS seg {cue.id}: {exc}")
        if parts:
            merged = out_dir / "dub_en.wav"
            cat = _ffmpeg_resample_concat(parts, merged)
            if cat is None:
                try:
                    _concat_wavs(parts, merged)
                    audio_out = str(merged)
                except OSError as exc:
                    warnings.append(f"Audio concat: {exc}")
            else:
                audio_out = str(cat)

    return S2stResult(
        ok=True,
        message=(
            f"S2S done: {len(cues)} cues · asr={asr.name} · "
            f"mt={result.provider} · tts={tts.name}"
            + (f" · audio={Path(audio_out).name}" if audio_out else " · audio=skipped")
        ),
        out_srt=str(srt_path),
        out_audio=audio_out,
        cue_count=len(cues),
        stages={"asr": asr.name, "mt": result.provider, "tts": tts.name},
        duration_s=duration,
        index=idx.to_json(),
        srt_content=srt_content,
        warnings=warnings,
    )
