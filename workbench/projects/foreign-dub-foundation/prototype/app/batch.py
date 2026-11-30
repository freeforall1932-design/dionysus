"""Batch subtitle translation: many files, cache, resume."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .cues import Cue, SubtitleDocument
from .providers import ProviderError, TranslationProvider, TranslationRequest
from .subtitle_io import load_subtitle_file, save_subtitle_file, validate_cue_integrity


def cache_dir() -> Path:
    return Path.home() / ".foreign-dub-foundation" / "cache"


def _file_key(path: Path, text: str) -> str:
    h = hashlib.sha256()
    h.update(str(path.name).encode())
    h.update(b"\0")
    h.update(text.encode("utf-8", errors="replace"))
    return h.hexdigest()[:24]


@dataclass
class BatchItemResult:
    source: str
    out_path: str
    status: str  # ok | cached | error | skipped
    cue_count: int = 0
    translated: int = 0
    message: str = ""


@dataclass
class BatchReport:
    items: list[BatchItemResult] = field(default_factory=list)
    started: float = 0.0
    finished: float = 0.0

    def to_json(self) -> dict:
        return {
            "items": [i.__dict__ for i in self.items],
            "ok": sum(1 for i in self.items if i.status in ("ok", "cached")),
            "errors": sum(1 for i in self.items if i.status == "error"),
            "elapsed_s": round(self.finished - self.started, 3),
        }


def translate_document(
    doc: SubtitleDocument,
    provider: TranslationProvider,
    quality: str = "medium",
    target_language: str = "en",
    glossary: dict[str, str] | None = None,
) -> SubtitleDocument:
    before = [(c.id, c.start, c.end, c.source_text) for c in doc.cues]
    result = provider.translate(
        TranslationRequest(
            cues=list(doc.cues),
            quality=quality,
            target_language=target_language,
            glossary=glossary,
        )
    )
    if len(result.translated) != len(doc.cues):
        raise ProviderError("wrong cue count")
    after = [(c.id, c.start, c.end, c.source_text) for c in doc.cues]
    if before != after:
        raise ProviderError("cue integrity broken")
    for cue, en in zip(doc.cues, result.translated):
        cue.translated_text = en
    problems = validate_cue_integrity(doc.cues, doc.cues)
    if problems:
        raise ProviderError("; ".join(problems))
    return doc


def run_batch(
    paths: list[Path],
    provider: TranslationProvider,
    out_dir: Path,
    quality: str = "medium",
    target_language: str = "en",
    use_cache: bool = True,
    mode: str = "target_only",
    glossary: dict[str, str] | None = None,
) -> BatchReport:
    report = BatchReport(started=time.time())
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir()
    if use_cache:
        cache.mkdir(parents=True, exist_ok=True)

    for path in paths:
        item = BatchItemResult(source=str(path), out_path="", status="error")
        try:
            if not path.is_file():
                item.message = "missing file"
                report.items.append(item)
                continue
            if path.suffix.lower() not in (".srt", ".vtt"):
                item.status = "skipped"
                item.message = "not srt/vtt"
                report.items.append(item)
                continue
            raw = path.read_text(encoding="utf-8-sig", errors="replace")
            key = _file_key(path, raw)
            cache_file = cache / f"{key}.json"
            out_path = out_dir / f"{path.stem}_en{path.suffix.lower()}"
            item.out_path = str(out_path)

            if use_cache and cache_file.is_file():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    cues = [
                        Cue(
                            id=c["id"],
                            start=c["start"],
                            end=c["end"],
                            source_text=c["source"],
                            translated_text=c.get("target", ""),
                        )
                        for c in cached.get("cues", [])
                    ]
                    if cues and all(c.translated_text for c in cues):
                        doc = SubtitleDocument(
                            cues=cues, source_path=str(path), source_format=path.suffix[1:]
                        )
                        save_subtitle_file(out_path, doc.cues, mode=mode)
                        item.status = "cached"
                        item.cue_count = len(cues)
                        item.translated = len(cues)
                        item.message = "from cache"
                        report.items.append(item)
                        continue
                except (OSError, json.JSONDecodeError, KeyError):
                    pass

            doc = load_subtitle_file(path)
            item.cue_count = len(doc)
            translate_document(doc, provider, quality, target_language, glossary=glossary)
            save_subtitle_file(out_path, doc.cues, mode=mode)
            if use_cache:
                payload = {
                    "cues": [
                        {
                            "id": c.id,
                            "start": c.start,
                            "end": c.end,
                            "source": c.source_text,
                            "target": c.translated_text,
                        }
                        for c in doc.cues
                    ]
                }
                cache_file.write_text(json.dumps(payload), encoding="utf-8")
            item.status = "ok"
            item.translated = doc.translated_count()
            item.message = "translated"
        except ProviderError as exc:
            item.status = "error"
            item.message = str(exc)
        except OSError as exc:
            item.status = "error"
            item.message = str(exc)
        report.items.append(item)

    report.finished = time.time()
    return report


def list_cache_history(limit: int = 40) -> list[dict]:
    """Job history from translation cache (B18) — newest first."""
    cache = cache_dir()
    if not cache.is_dir():
        return []
    rows: list[dict] = []
    for f in sorted(cache.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            import json as _json
            import os

            data = _json.loads(f.read_text(encoding="utf-8"))
            cues = data.get("cues") or []
            rows.append(
                {
                    "id": f.stem,
                    "file": f.name,
                    "cue_count": len(cues),
                    "translated": sum(1 for c in cues if c.get("target")),
                    "mtime": f.stat().st_mtime,
                    "size": f.stat().st_size,
                }
            )
        except (OSError, ValueError):
            continue
    return rows
