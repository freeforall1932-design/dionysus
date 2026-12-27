"""Local video/audio → work audio + optional preview proxy + English SRT.

Design (owner 2026-11-30):
- Audio uploads: max 1 GiB. Video: no size cap (streamed to disk).
- Large video is *indexed* (ffprobe metadata) without decoding the whole file.
- Working path strips audio for subtitle/dub work; a low-res *preview proxy*
  is optional so the browser can play something light while we work on audio.
- Subtitle timestamps from an existing SRT/VTT are app-owned and exact.
  From ASR they are only as precise as the ASR word timings (mock is fake).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cues import Cue, SubtitleDocument
from .providers import ProviderError, TranslationRequest, get_provider
from .subtitle_io import save_subtitle_file

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".opus", ".wma"}
VIDEO_SUFFIXES = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".ts", ".mts", ".wmv"}


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    return shutil.which("ffprobe")


@dataclass
class MediaIndex:
    """Lightweight index of a media file — metadata only, no full decode."""

    path: str
    size_bytes: int = 0
    kind: str = "unknown"  # audio | video | unknown
    duration_s: float | None = None
    has_audio: bool = False
    has_video: bool = False
    video_codec: str = ""
    audio_codec: str = ""
    width: int = 0
    height: int = 0
    indexed: bool = False
    notes: str = ""

    def to_json(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class VideoJobResult:
    ok: bool
    message: str
    out_path: str = ""
    cue_count: int = 0
    stage: str = ""
    index: MediaIndex | None = None
    audio_work_path: str = ""
    preview_path: str = ""
    extra: dict = field(default_factory=dict)


def classify(path: Path) -> str:
    s = path.suffix.lower()
    if s in AUDIO_SUFFIXES:
        return "audio"
    if s in VIDEO_SUFFIXES:
        return "video"
    return "unknown"


def index_media(path: Path) -> MediaIndex:
    """ffprobe/index without loading the whole file into RAM."""
    idx = MediaIndex(path=str(path), kind=classify(path))
    try:
        idx.size_bytes = path.stat().st_size
    except OSError as exc:
        idx.notes = str(exc)
        return idx

    ffprobe = find_ffprobe()
    if not ffprobe:
        # still a valid index from filename + size (queue entry, not full load)
        idx.notes = "ffprobe not installed — size/kind only (no duration)"
        return idx

    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            idx.notes = f"ffprobe failed: {(proc.stderr or '')[:300]}"
            return idx
        data = json.loads(proc.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        idx.notes = f"ffprobe error: {exc}"
        return idx

    fmt = data.get("format") or {}
    try:
        idx.duration_s = float(fmt.get("duration")) if fmt.get("duration") else None
    except (TypeError, ValueError):
        idx.duration_s = None

    for st in data.get("streams") or []:
        ctype = st.get("codec_type")
        if ctype == "audio":
            idx.has_audio = True
            idx.audio_codec = str(st.get("codec_name") or "")
        elif ctype == "video":
            idx.has_video = True
            idx.video_codec = str(st.get("codec_name") or "")
            try:
                idx.width = int(st.get("width") or 0)
                idx.height = int(st.get("height") or 0)
            except (TypeError, ValueError):
                pass

    if idx.kind == "unknown":
        if idx.has_video:
            idx.kind = "video"
        elif idx.has_audio:
            idx.kind = "audio"
    idx.indexed = True
    return idx


def extract_audio(video: Path, out_wav: Path) -> None:
    """Strip audio only (streams; does not decode video frames into RAM)."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise ProviderError(
            "ffmpeg not found on PATH. Install ffmpeg to strip audio from video, "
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
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if proc.returncode != 0 or not out_wav.is_file():
        tail = (proc.stderr or "")[-800:]
        raise ProviderError(f"ffmpeg audio strip failed ({proc.returncode}): {tail}")


def make_preview_proxy(video: Path, out_mp4: Path, max_height: int = 360) -> Path | None:
    """Low-res preview so the browser can play while we work on audio.

    Optional: returns None if ffmpeg missing or already-small video.
    """
    ffmpeg = find_ffmpeg()
    if not ffmpeg or not video.is_file():
        return None
    if classify(video) == "audio":
        return None
    # scale so height <= max_height, keep aspect, fast preset; strip audio to shrink
    vf = f"scale=-2:'min({max_height},ih)'"
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video),
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "28",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        return None
    if proc.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        return None
    # only keep proxy if smaller than original
    try:
        if out_mp4.stat().st_size >= video.stat().st_size:
            out_mp4.unlink(missing_ok=True)
            return None
    except OSError:
        pass
    return out_mp4


class MockAsrProvider:
    """Deterministic placeholder ASR — real word timestamps wait on M0."""

    name = "mock-asr"

    def transcribe(self, audio_path: str) -> list[Cue]:
        p = Path(audio_path)
        return [
            Cue(id="1", start=0.0, end=2.0, source_text=f"[mock asr of {p.name}]"),
            Cue(
                id="2",
                start=2.1,
                end=4.0,
                source_text="Replace with Gemini Transcribe (word timestamps) after M0.",
            ),
        ]


def video_to_english_srt(
    video: Path,
    out_srt: Path,
    asr=None,
    translator_provider: str = "mock",
    quality: str = "medium",
    work_dir: Path | None = None,
    make_preview: bool = True,
) -> VideoJobResult:
    if not video.is_file():
        return VideoJobResult(False, f"missing media: {video}", stage="index")

    idx = index_media(video)  # metadata only — no full load
    if not idx.has_audio and idx.kind == "video" and not video.suffix.lower() == ".wav":
        # may still have audio not detected if ffprobe missing
        if idx.indexed and not idx.has_audio:
            return VideoJobResult(
                False,
                "No audio stream found (indexed without full decode).",
                stage="index",
                index=idx,
            )

    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="dubwork_"))
    work.mkdir(parents=True, exist_ok=True)

    audio_out = work / "work_audio.wav"
    preview_out = work / "preview_proxy.mp4"

    try:
        if idx.kind == "audio" and video.suffix.lower() == ".wav":
            stage_audio = video
        elif find_ffmpeg():
            extract_audio(video, audio_out)
            stage_audio = audio_out
        elif video.suffix.lower() == ".wav":
            stage_audio = video
        else:
            return VideoJobResult(
                False,
                "ffmpeg required to strip audio from this container (not installed). "
                "File was indexed only.",
                stage="extract",
                index=idx,
            )
    except ProviderError as exc:
        return VideoJobResult(False, str(exc), stage="extract", index=idx)

    preview_path = ""
    if make_preview and idx.kind == "video":
        proxy = make_preview_proxy(video, preview_out)
        if proxy:
            preview_path = str(proxy)

    asr = asr or MockAsrProvider()
    try:
        cues = asr.transcribe(str(stage_audio))
    except ProviderError as exc:
        return VideoJobResult(
            False, str(exc), stage="asr", index=idx, audio_work_path=str(stage_audio)
        )
    if not cues:
        return VideoJobResult(
            False, "ASR returned no cues", stage="asr", index=idx, audio_work_path=str(stage_audio)
        )

    doc = SubtitleDocument(cues=cues, source_path=str(video), source_format="srt")
    provider = get_provider(translator_provider)
    try:
        result = provider.translate(TranslationRequest(cues=doc.cues, quality=quality))
    except ProviderError as exc:
        return VideoJobResult(
            False, str(exc), stage="translate", index=idx, audio_work_path=str(stage_audio)
        )
    if len(result.translated) != len(doc.cues):
        return VideoJobResult(
            False, "translator length mismatch", stage="translate", index=idx
        )
    for cue, en in zip(doc.cues, result.translated):
        cue.translated_text = en

    out_srt.parent.mkdir(parents=True, exist_ok=True)
    try:
        save_subtitle_file(out_srt, doc.cues, fmt="srt", mode="target_only")
    except OSError as exc:
        return VideoJobResult(False, f"write failed: {exc}", stage="write", index=idx)

    dur = f"{idx.duration_s:.1f}s" if idx.duration_s else "?"
    return VideoJobResult(
        True,
        (
            f"Indexed {idx.kind} ({idx.size_bytes} bytes, {dur}) without full load → "
            f"stripped audio → {asr.name} → wrote {out_srt.name} "
            f"({len(doc)} cues). Preview proxy: "
            + ("yes" if preview_path else "no")
            + ". ASR timing is mock until M0."
        ),
        out_path=str(out_srt),
        cue_count=len(doc),
        stage="write",
        index=idx,
        audio_work_path=str(stage_audio),
        preview_path=preview_path,
        extra={"timing_note": "existing SRT timings are exact; ASR timings need M0 word timestamps"},
    )


def burn_subtitles(
    video: Path,
    srt: Path,
    out_mp4: Path,
    *,
    style: str = "",
    keep_audio: bool = True,
) -> Path:
    """Render SRT onto video with ffmpeg `subtitles` (libass) — B17.

    Optional `style` is ASS force_style e.g. `FontSize=24,OutlineColour=&H000000&`.
    Raises ProviderError if ffmpeg/libass missing or command fails.
    """
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise ProviderError(
            "ffmpeg not found on PATH — install ffmpeg to burn subtitles (B17)."
        )
    if not video.is_file():
        raise ProviderError(f"video missing: {video}")
    if not srt.is_file():
        raise ProviderError(f"srt missing: {srt}")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Escape path for filter graph: backslashes and colons (Windows drive)
    def _esc(path: Path) -> str:
        s = str(path.resolve())
        s = s.replace("\\", "/")
        s = s.replace(":", "\\:")
        s = s.replace("'", "\\'")
        return s

    vf = f"subtitles={_esc(srt)}"
    if style:
        # `style` comes from the /api/burn JSON body and is spliced into the
        # filtergraph. The SRT path gets _esc() treatment; without the same
        # discipline here a single quote or backslash breaks the filter
        # quoting (or rewrites the filter chain). Commas are structural —
        # they separate force_style properties — so they stay allowed.
        disallowed = sorted(set(style) - set(
            "abcdefghijklmnopqrstuvwxyz"
            "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            "0123456789=,.&#%-_"
        ))
        if disallowed:
            raise ProviderError(
                "style may only contain letters, digits and =,.&#%-_ "
                f"(offending: {''.join(disallowed)!r})"
            )
        # libass force_style — escape commas carefully inside filter
        vf += f":force_style='{style}'"

    cmd = [ffmpeg, "-y", "-i", str(video), "-vf", vf]
    if keep_audio:
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-an"]
    # re-encode video (required for filter)
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", str(out_mp4)]

    import subprocess

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise ProviderError("burn-in timed out") from exc
    if proc.returncode != 0 or not out_mp4.is_file():
        tail = (proc.stderr or "")[-500:]
        raise ProviderError(f"burn-in failed: {tail}")
    return out_mp4
