"""SRT / VTT parse and write. Preserve cue ids, order, and timestamps."""
from __future__ import annotations

import re
from pathlib import Path

from .cues import Cue, SubtitleDocument

_TIME_SRT = re.compile(
    r"(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})[,.](?P<ms>\d{1,3})"
)
_TIME_VTT = re.compile(
    r"(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})\.(?P<ms>\d{1,3})"
)


def _parse_timestamp(raw: str, fmt: str) -> float:
    pat = _TIME_VTT if fmt == "vtt" else _TIME_SRT
    m = pat.search(raw.strip())
    if not m:
        raise ValueError(f"Bad timestamp: {raw!r}")
    ms = m.group("ms").ljust(3, "0")
    return (
        int(m.group("h")) * 3600
        + int(m.group("m")) * 60
        + int(m.group("s"))
        + int(ms) / 1000.0
    )


def format_timestamp(seconds: float, fmt: str = "srt") -> str:
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    sep = "." if fmt == "vtt" else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _strip_vtt_settings(line: str) -> str:
    # drop "00:00:01.000 --> 00:00:02.000 align:start position:0%"
    if "-->" in line:
        return line.split("-->")[0].strip()
    return line.strip()


def parse_srt(text: str) -> list[Cue]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    blocks = re.split(r"\n\s*\n", text)
    cues: list[Cue] = []
    auto = 0
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip() != "" or True]
        lines = block.split("\n")
        # drop pure empty leading
        while lines and not lines[0].strip():
            lines.pop(0)
        if not lines:
            continue
        idx = 0
        cue_id = ""
        # optional numeric id line
        if lines[0].strip().isdigit():
            cue_id = lines[0].strip()
            idx = 1
        if idx >= len(lines) or "-->" not in lines[idx]:
            # some files omit ids and start with timing
            if idx < len(lines) and "-->" in lines[idx]:
                pass
            else:
                # try find timing line
                found = None
                for i, ln in enumerate(lines):
                    if "-->" in ln:
                        found = i
                        break
                if found is None:
                    continue
                idx = found
        timing = lines[idx]
        left, _, right = timing.partition("-->")
        start = _parse_timestamp(left, "srt")
        # right may include position settings
        end_raw = right.strip().split()[0] if right.strip() else right
        end = _parse_timestamp(end_raw, "srt")
        body = "\n".join(lines[idx + 1 :]).strip()
        auto += 1
        if not cue_id:
            cue_id = str(auto)
        cues.append(
            Cue(id=cue_id, start=start, end=end, source_text=body, translated_text="")
        )
    return cues


def parse_vtt(text: str) -> list[Cue]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.lstrip().startswith("WEBTV") or text.lstrip().startswith("WEBVTT"):
        # drop header until first blank after WEBVTT line
        parts = re.split(r"\n\s*\n", text.lstrip(), maxsplit=1)
        text = parts[1] if len(parts) > 1 else ""
    text = text.strip("\n")
    blocks = re.split(r"\n\s*\n", text)
    cues: list[Cue] = []
    auto = 0
    for block in blocks:
        lines = block.split("\n")
        while lines and not lines[0].strip():
            lines.pop(0)
        if not lines:
            continue
        # NOTE lines
        if lines[0].strip().startswith("NOTE"):
            continue
        idx = 0
        cue_id = ""
        if "-->" not in lines[0]:
            cue_id = lines[0].strip()
            idx = 1
        if idx >= len(lines) or "-->" not in lines[idx]:
            continue
        timing = lines[idx]
        left, _, right = timing.partition("-->")
        start = _parse_timestamp(left, "vtt")
        end_raw = right.strip().split()[0] if right.strip() else right
        end = _parse_timestamp(end_raw, "vtt")
        body = "\n".join(lines[idx + 1 :]).strip()
        auto += 1
        if not cue_id:
            cue_id = str(auto)
        cues.append(
            Cue(id=cue_id, start=start, end=end, source_text=body, translated_text="")
        )
    return cues


def detect_format(path: str | Path, text: str | None = None) -> str:
    p = Path(path)
    if p.suffix.lower() == ".vtt":
        return "vtt"
    if p.suffix.lower() == ".srt":
        return "srt"
    head = (text or "")[:64].lstrip()
    if head.startswith("WEBVTT"):
        return "vtt"
    return "srt"


def load_subtitle_file(path: str | Path) -> SubtitleDocument:
    p = Path(path)
    raw = p.read_text(encoding="utf-8-sig", errors="replace")
    fmt = detect_format(p, raw)
    cues = parse_vtt(raw) if fmt == "vtt" else parse_srt(raw)
    if not cues:
        raise ValueError(f"No cues parsed from {p}")
    return SubtitleDocument(cues=cues, source_path=str(p), source_format=fmt)


def render_srt(cues: list[Cue], mode: str = "target_only") -> str:
    """mode: target_only | source_only | bilingual. Timestamps from cue objects only."""
    blocks: list[str] = []
    n = 0
    for cue in cues:
        if mode == "source_only":
            text = cue.source_text
        elif mode == "bilingual":
            text = (
                cue.source_text
                if not cue.translated_text
                else f"{cue.source_text}\n{cue.translated_text}"
            )
        else:
            text = cue.translated_text or cue.source_text
        text = text.strip()
        if not text:
            continue
        n += 1
        # keep original id in body numbering for SRT validity; timing unchanged
        start = format_timestamp(cue.start, "srt")
        end = format_timestamp(cue.end, "srt")
        blocks.append(f"{cue.id if cue.id.isdigit() else n}\n{start} --> {end}\n{text}\n")
    return "\n".join(blocks)


def render_vtt(cues: list[Cue], mode: str = "target_only") -> str:
    lines = ["WEBVTT", ""]
    for cue in cues:
        if mode == "source_only":
            text = cue.source_text
        elif mode == "bilingual":
            text = (
                cue.source_text
                if not cue.translated_text
                else f"{cue.source_text}\n{cue.translated_text}"
            )
        else:
            text = cue.translated_text or cue.source_text
        text = text.strip()
        if not text:
            continue
        start = format_timestamp(cue.start, "vtt")
        end = format_timestamp(cue.end, "vtt")
        if cue.id and not cue.id.isdigit():
            lines.append(cue.id)
        lines.append(f"{start} --> {end}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def save_subtitle_file(
    path: str | Path, cues: list[Cue], fmt: str | None = None, mode: str = "target_only"
) -> Path:
    p = Path(path)
    fmt = fmt or detect_format(p)
    text = render_vtt(cues, mode) if fmt == "vtt" else render_srt(cues, mode)
    p.write_text(text, encoding="utf-8-sig")
    return p


def validate_cue_integrity(before: list[Cue], after: list[Cue]) -> list[str]:
    """Return list of problems; empty means ids/order/timings preserved."""
    problems: list[str] = []
    if len(before) != len(after):
        problems.append(f"cue count {len(before)} -> {len(after)}")
        return problems
    for i, (a, b) in enumerate(zip(before, after)):
        if a.id != b.id:
            problems.append(f"cue[{i}] id {a.id!r} -> {b.id!r}")
        if abs(a.start - b.start) > 1e-6 or abs(a.end - b.end) > 1e-6:
            problems.append(f"cue[{i}] timing changed")
        if a.source_text != b.source_text:
            problems.append(f"cue[{i}] source text changed")
    return problems
