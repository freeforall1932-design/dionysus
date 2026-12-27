"""Stdlib HTTP UI — Qt/PySide6 substitute for headless or browser-first use.

Same core as the desktop shell: cues, subtitle_io, providers, review.
No third-party web framework. Open in a browser (or Arena live preview).
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import shutil
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import __version__
from .assistant import handle_command
from .batch import run_batch
from .cues import SubtitleDocument
from .live import get_session, start_file_session, stop_session
from .media import burn_subtitles, video_to_english_srt
from .media_store import enforce_quota, new_scratch_dir, sweep
from .providers import ProviderError, TranslationRequest, get_provider
from .review import overrun_message
from .settings import AppSettings
from .s2st import run_file_s2st
from .subtitle_io import (
    load_subtitle_file,
    parse_srt,
    parse_vtt,
    validate_cue_integrity,
)

def _resolve_static() -> Path:
    candidates = [Path(__file__).resolve().parent / "static"]
    try:
        import sys

        me = getattr(sys, "_MEIPASS", None)
        if me:
            candidates.insert(0, Path(me) / "app" / "static")
            candidates.append(Path(me) / "static")
    except Exception:
        pass
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return candidates[0]


STATIC_DIR = _resolve_static()
MAX_BODY = 8 * 1024 * 1024  # 8 MiB for JSON/text bodies
# Owner rule: 1 GiB cap is for AUDIO only. Video has no size cap (streamed to disk).
MAX_AUDIO = 1024 * 1024 * 1024
MAX_VIDEO = 0  # 0 = unlimited
MEDIA_ROOT = Path.home() / ".foreign-dub-foundation" / "media"


def is_loopback_host(host: str) -> bool:
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


# keep MAX_MEDIA as alias for audio for older tests
MAX_MEDIA = MAX_AUDIO


def _safe_under_media(path_str: str) -> Path:
    """Resolve and require the path to live under MEDIA_ROOT (no traversal)."""
    if not path_str:
        raise ValueError("path required")
    raw = Path(path_str).expanduser()
    try:
        resolved = raw.resolve()
    except OSError as exc:
        raise ValueError(f"bad path: {exc}") from exc
    root = MEDIA_ROOT.resolve()
    # Also allow files that only *exist* under root after resolve
    if root != resolved and root not in resolved.parents:
        raise ValueError(
            "Path must be inside the media folder "
            f"({root}). Upload or process the file first."
        )
    return resolved


def _attachment_headers(handler: BaseHTTPRequestHandler, filename: str) -> None:
    safe = Path(filename).name or "download.bin"
    handler.send_header("Content-Type", "application/octet-stream")
    handler.send_header("Content-Disposition", f'attachment; filename="{safe}"')


class AppState:
    """Single-process session state (fine for personal local use)."""

    def __init__(self) -> None:
        self.settings = AppSettings.load()
        self.doc: SubtitleDocument | None = None
        self.message = "Load a sample or paste/upload SRT/VTT."
        # Last video job inputs (assistant retry_video)
        self.last_media_path: str = ""
        self.last_video_srt: str = ""  # last EN srt content from process

    def ensure_doc(self) -> SubtitleDocument:
        if self.doc is None:
            raise ProviderError("No subtitle document loaded.")
        return self.doc

    def to_json(self) -> dict[str, Any]:
        doc = self.doc
        cues = []
        warnings = []
        if doc:
            for c in doc.cues:
                cues.append(
                    {
                        "id": c.id,
                        "start": c.start,
                        "end": c.end,
                        "source": c.source_text,
                        "target": c.translated_text,
                    }
                )
                if c.translated_text:
                    w = overrun_message(c.translated_text, c)
                    if w:
                        warnings.append(w)
        return {
            "version": __version__,
            "message": self.message,
            "provider": self.settings.provider,
            "quality": self.settings.quality,
            "export_mode": self.settings.export_mode,
            "target_language": self.settings.target_language,
            "glossary": dict(self.settings.glossary or {}),
            "has_doc": doc is not None,
            "source_path": doc.source_path if doc else "",
            "source_format": doc.source_format if doc else "",
            "cue_count": len(doc) if doc else 0,
            "translated_count": doc.translated_count() if doc else 0,
            "cues": cues,
            "warnings": warnings[:12],
        }


STATE = AppState()


def _json_response(handler: BaseHTTPRequestHandler, code: int, payload: dict) -> None:
    def _default(o):
        if hasattr(o, "to_json"):
            return o.to_json()
        if hasattr(o, "__dict__"):
            return {k: v for k, v in o.__dict__.items() if not k.startswith("_")}
        return str(o)

    body = json.dumps(payload, ensure_ascii=False, default=_default).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _text_response(handler: BaseHTTPRequestHandler, code: int, text: str, ctype: str) -> None:
    body = text.encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _stream_body_to_file(
    handler: BaseHTTPRequestHandler, dest: Path, max_size: int | None = None
) -> int:
    """Write request body to dest in chunks (no full-RAM buffer)."""
    if max_size is None:
        max_size = MAX_MEDIA
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        raise ValueError("Empty upload")
    if max_size and length > max_size:
        limit_gb = max_size / (1024**3)
        raise ValueError(
            f"File too large ({length} bytes). Limit is {limit_gb:.0f} GiB for this type."
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    remaining = length
    chunk = 1024 * 1024
    with dest.open("wb") as f:
        while remaining > 0:
            buf = handler.rfile.read(min(chunk, remaining))
            if not buf:
                break
            f.write(buf)
            remaining -= len(buf)
    if remaining:
        dest.unlink(missing_ok=True)
        raise ValueError("Upload truncated")
    return length


def _read_json(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    if length > MAX_BODY:
        raise ValueError("Body too large")
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JSON object expected")
    return data


def _sample_candidates() -> list[Path]:
    here = Path(__file__).resolve().parent  # app/
    roots = [here.parent, here, Path(here.parent.parent)]  # bundle root, app, parent
    # frozen onefile: datas land under sys._MEIPASS/samples and .../app/static
    try:
        import sys

        me = getattr(sys, "_MEIPASS", None)
        if me:
            roots.insert(0, Path(me))
    except Exception:
        pass
    out: list[Path] = []
    for r in roots:
        out.append(r / "samples" / "demo_fr.srt")
        out.append(r / "app" / "samples" / "demo_fr.srt")
        out.append(here.parent / "samples" / "demo_fr.srt")
    # unique, existing first
    seen: set[Path] = set()
    uniq: list[Path] = []
    for c in out:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq


def _load_sample() -> SubtitleDocument:
    for sample in _sample_candidates():
        if sample.is_file():
            return load_subtitle_file(sample)
    text = (
        "1\n00:00:00,000 --> 00:00:01,500\nBonjour tout le monde\n\n"
        "2\n00:00:01,600 --> 00:00:03,200\nComment ca va ?\n"
    )
    return SubtitleDocument(
        cues=parse_srt(text), source_path="<sample>", source_format="srt"
    )


def handle_api(handler: BaseHTTPRequestHandler, method: str, path: str, query: dict) -> None:
    try:
        if method == "GET" and path == "/api/state":
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/sample":
            STATE.doc = _load_sample()
            STATE.message = f"Loaded sample ({len(STATE.doc)} cues)."
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/paste":
            data = _read_json(handler)
            text = str(data.get("text") or "")
            fmt = str(data.get("format") or "").lower()
            if not text.strip():
                raise ValueError("Empty subtitle text")
            if fmt not in ("srt", "vtt"):
                fmt = "vtt" if text.lstrip().startswith("WEBVTT") else "srt"
            cues = parse_vtt(text) if fmt == "vtt" else parse_srt(text)
            if not cues:
                raise ValueError("No cues parsed")
            STATE.doc = SubtitleDocument(
                cues=cues, source_path="<pasted>", source_format=fmt
            )
            STATE.message = f"Pasted {len(cues)} cues ({fmt})."
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/upload":
            length = int(handler.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                raise ValueError("Empty or oversized upload")
            raw = handler.rfile.read(length)
            name = str(query.get("name") or ["upload.srt"])[0]
            text = raw.decode("utf-8-sig", errors="replace")
            p = Path(name)
            fmt = (
                "vtt"
                if p.suffix.lower() == ".vtt" or text.lstrip().startswith("WEBVTT")
                else "srt"
            )
            cues = parse_vtt(text) if fmt == "vtt" else parse_srt(text)
            if not cues:
                raise ValueError("No cues parsed from upload")
            STATE.doc = SubtitleDocument(
                cues=cues, source_path=name, source_format=fmt
            )
            STATE.message = f"Uploaded {name} ({len(cues)} cues)."
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/translate":
            data = _read_json(handler)
            if data.get("provider"):
                STATE.settings.provider = str(data["provider"])
            if data.get("quality"):
                STATE.settings.quality = str(data["quality"])
            doc = STATE.ensure_doc()
            provider = get_provider(
                STATE.settings.provider,
                api_key=STATE.settings.gemini_api_key or None,
            )
            before = [(c.id, c.start, c.end, c.source_text) for c in doc.cues]
            req = TranslationRequest(
                cues=list(doc.cues),
                target_language=STATE.settings.target_language or "en",
                quality=STATE.settings.quality,
                glossary=dict(STATE.settings.glossary or {}) or None,
            )
            result = provider.translate(req)
            if len(result.translated) != len(doc.cues):
                raise ProviderError("Provider returned wrong cue count; discarded.")
            after = [(c.id, c.start, c.end, c.source_text) for c in doc.cues]
            if before != after:
                raise ProviderError("Cue ids/timings/source changed; discarded.")
            for cue, en in zip(doc.cues, result.translated):
                cue.translated_text = en
            STATE.settings.save()
            STATE.message = (
                f"Translated with {result.provider} ({STATE.settings.quality}). "
                f"{doc.translated_count()}/{len(doc)} cues. {result.notes}"
            )
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/edit":
            data = _read_json(handler)
            row = int(data.get("row", -1))
            target = str(data.get("target", ""))
            doc = STATE.ensure_doc()
            if row < 0 or row >= len(doc.cues):
                raise ValueError("Bad row")
            doc.cues[row].translated_text = target
            w = overrun_message(target, doc.cues[row])
            STATE.message = (
                f"Edited cue {doc.cues[row].id}." + (f" {w}" if w else "")
            )
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/settings":
            data = _read_json(handler)
            for key in ("provider", "quality", "export_mode", "target_language"):
                if key in data and data[key] is not None:
                    setattr(STATE.settings, key, str(data[key]))
            if "gemini_api_key" in data:
                STATE.settings.gemini_api_key = str(data["gemini_api_key"] or "")
            if "glossary" in data and data["glossary"] is not None:
                g = data["glossary"]
                if isinstance(g, str):
                    # "A=B\nC=D" lines
                    parsed = {}
                    for line in g.splitlines():
                        if "=" in line:
                            k, v = line.split("=", 1)
                            if k.strip():
                                parsed[k.strip()] = v.strip()
                    STATE.settings.glossary = parsed
                elif isinstance(g, dict):
                    STATE.settings.glossary = {str(k): str(v) for k, v in g.items()}
            STATE.settings.save()
            STATE.message = "Settings saved locally."
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "GET" and path == "/api/export":
            doc = STATE.ensure_doc()
            mode = str(query.get("mode") or [STATE.settings.export_mode])[0]
            if mode not in ("target_only", "bilingual", "source_only"):
                mode = "target_only"
            fmt = str(query.get("format") or [doc.source_format or "srt"])[0]
            if fmt not in ("srt", "vtt"):
                fmt = "srt"
            from .subtitle_io import render_srt, render_vtt

            text = (
                render_vtt(doc.cues, mode) if fmt == "vtt" else render_srt(doc.cues, mode)
            )
            snap = list(doc.cues)
            problems = validate_cue_integrity(snap, doc.cues)
            if problems:
                STATE.message = "Export warnings: " + "; ".join(problems[:5])
            else:
                STATE.message = f"Exported {fmt} ({mode}); ids/timings preserved."
            filename = "translated_en." + fmt
            body = text.encode("utf-8-sig")
            handler.send_response(200)
            handler.send_header(
                "Content-Type", "application/octet-stream; charset=utf-8"
            )
            handler.send_header("Content-Length", str(len(body)))
            handler.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
            handler.end_headers()
            handler.wfile.write(body)
            return

        if method == "POST" and path == "/api/batch":
            data = _read_json(handler)
            if data.get("provider"):
                STATE.settings.provider = str(data["provider"])
            if data.get("quality"):
                STATE.settings.quality = str(data["quality"])
            files = data.get("files") or []
            if not isinstance(files, list) or not files:
                raise ValueError("files: [{name, content}] required")
            from pathlib import Path as P

            provider = get_provider(
                STATE.settings.provider,
                api_key=STATE.settings.gemini_api_key or None,
            )
            # Scratch directories live under the media root so the sweep can
            # reclaim them; they used to be created in the system temp folder
            # and were never removed.
            tmp_root = new_scratch_dir("batch_in_")
            out_root = new_scratch_dir("batch_out_")
            outputs: list[dict] = []
            try:
                paths = []
                for i, f in enumerate(files):
                    name = str(f.get("name") or f"in{i}.srt")
                    content = str(f.get("content") or "")
                    safe = P(name).name or f"in{i}.srt"
                    fp = tmp_root / safe
                    fp.write_text(content, encoding="utf-8")
                    paths.append(fp)
                report = run_batch(
                    paths,
                    provider,
                    out_root,
                    quality=STATE.settings.quality,
                    target_language=STATE.settings.target_language or "en",
                    use_cache=bool(data.get("use_cache", True)),
                    mode=str(data.get("export_mode") or STATE.settings.export_mode),
                    glossary=dict(STATE.settings.glossary or {}) or None,
                )
                # Read the generated files back *while out_root still exists*.
                # Reading them after the `finally` below deleted the directory
                # made every batch Download button serve an empty file.
                for item in report.items:
                    item_content = (
                        Path(item.out_path).read_text(encoding="utf-8-sig")
                        if item.out_path and Path(item.out_path).is_file()
                        else ""
                    )
                    outputs.append(
                        {
                            "name": Path(item.out_path).name if item.out_path else "",
                            "content": item_content,
                            **{k: item.__dict__[k] for k in item.__dict__ if k != "out_path"},
                        }
                    )
            finally:
                shutil.rmtree(tmp_root, ignore_errors=True)
                shutil.rmtree(out_root, ignore_errors=True)
            STATE.message = (
                f"Batch: {report.to_json()['ok']}/{len(files)} ok, "
                f"{report.to_json()['errors']} errors"
            )
            _json_response(
                handler,
                200,
                {
                    **STATE.to_json(),
                    "batch": {
                        **report.to_json(),
                        "outputs": outputs,
                    },
                },
            )
            return

        if method == "POST" and path == "/api/video":
            data = _read_json(handler)
            # accepts either {path} on server or {name, content} upload
            from pathlib import Path as P

            scratch = None
            payload = {}
            try:
                if data.get("path"):
                    video = _safe_under_media(str(data["path"]))
                elif data.get("content") is not None:
                    name = str(data.get("name") or "input.mp4")
                    scratch = new_scratch_dir("vid_")
                    tmp = scratch / P(name).name
                    # content is base64? keep raw string for text; binary via upload endpoint preferred
                    if data.get("encoding") == "base64":
                        import base64

                        tmp.write_bytes(base64.b64decode(str(data["content"])))
                    else:
                        tmp.write_text(str(data["content"]), encoding="utf-8")
                    video = tmp
                else:
                    raise ValueError("path or name+content required")
                out = (scratch or new_scratch_dir("vidout_")) / (video.stem + "_en.srt")
                result = video_to_english_srt(
                    video,
                    out,
                    translator_provider=STATE.settings.provider or "mock",
                    quality=STATE.settings.quality,
                )
                payload = {**STATE.to_json(), "video": result.__dict__}
                if result.ok and result.out_path:
                    payload["video"]["content"] = Path(result.out_path).read_text(
                        encoding="utf-8-sig"
                    )
                    STATE.last_video_srt = payload["video"]["content"]
            finally:
                if scratch is not None:
                    shutil.rmtree(scratch, ignore_errors=True)
            STATE.message = result.message
            if not result.ok:
                _json_response(handler, 400, payload)
                return
            _json_response(handler, 200, payload)
            return

        if method == "POST" and path == "/api/video/upload":
            # Streamed raw body (max 1 GiB), name in query — no full RAM buffer
            from pathlib import Path as P

            name = P(str(query.get("name") or ["input.mp4"])[0]).name
            MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
            tmp = MEDIA_ROOT / f"upload_{int(time.time() * 1000)}_{name}"
            from .media import classify

            # One classification, from the name the caller chose.
            kind = classify(P(name))
            # The owner rule (2026-11-30) is unchanged: audio is capped at
            # 1 GiB, video has no per-file cap because it is streamed to disk
            # and never held in RAM. UNLIMITED is the explicit "no cap"
            # sentinel the streaming helper understands.
            UNLIMITED = 0
            cap = MAX_AUDIO if kind == "audio" else UNLIMITED
            # A total quota across everything stored under the media root.
            # Unset (the default) means unlimited, so the behaviour above is
            # unchanged; set FOREIGN_DUB_MAX_MEDIA_GB to bound the disk.
            quota = enforce_quota()
            if quota.get("over_quota"):
                _json_response(
                    handler,
                    400,
                    {
                        **STATE.to_json(),
                        "error": (
                            "Media storage is over its quota "
                            f"({quota.get('used_bytes', 0)} of {quota.get('quota_bytes', 0)} bytes). "
                            "Free space before uploading."
                        ),
                        "quota": quota,
                    },
                )
                return
            size = _stream_body_to_file(handler, tmp, max_size=cap)
            # For audio enforce after knowing name-based kind when cap set
            if kind == "audio" and size > MAX_AUDIO:
                tmp.unlink(missing_ok=True)
                raise ValueError("Audio exceeds 1 GiB limit.")

            out = MEDIA_ROOT / f"{tmp.stem}_en.srt"
            work = MEDIA_ROOT / f"work_{tmp.stem}"
            # INDEX first (ffprobe metadata only — no full decode)
            from .media import index_media

            idx = index_media(tmp)
            # If this is video, process (strip audio) — keep original on disk until done
            result = None
            try:
                result = video_to_english_srt(
                    tmp,
                    out,
                    translator_provider=STATE.settings.provider or "mock",
                    quality=STATE.settings.quality,
                    work_dir=work,
                    make_preview=True,
                )
            finally:
                # Keep work_audio + preview under work/; drop only huge source after success
                # Keep source video for B17 burn-in (owner: no video size cap).
                # Cleanup is manual / future job-history GC.
                _ = (result, tmp)  # intentionally no unlink
            if result is None:
                raise ProviderError("processing failed before result")
            STATE.last_media_path = str(tmp)
            payload = {
                **STATE.to_json(),
                "video": result.__dict__,
                "index": idx.to_json(),
                "bytes": size,
                "media_path": str(tmp),
                "limit_note": (
                    "audio max 1 GiB; video unlimited (streamed)"
                    if kind == "video"
                    else "audio max 1 GiB"
                ),
                "quota": enforce_quota(),
            }
            # serialize index nested in result
            if payload.get("video") and isinstance(payload["video"].get("index"), object):
                if payload["video"].get("index") is not None and hasattr(
                    payload["video"]["index"], "to_json"
                ):
                    payload["video"]["index"] = payload["video"]["index"].to_json()
            if result.ok and result.out_path:
                payload["video"]["content"] = Path(result.out_path).read_text(
                    encoding="utf-8-sig"
                )
                STATE.last_video_srt = payload["video"]["content"]
            # preview proxy: expose as base64 only if small; else path note
            if result.preview_path:
                pp = Path(result.preview_path)
                if pp.is_file() and pp.stat().st_size <= 8 * 1024 * 1024:
                    import base64

                    payload["video"]["preview_b64"] = base64.b64encode(
                        pp.read_bytes()
                    ).decode("ascii")
                    payload["video"]["preview_name"] = "preview_proxy.mp4"
            STATE.message = result.message
            if not result.ok:
                _json_response(handler, 400, payload)
                return
            _json_response(handler, 200, payload)
            return

        if method == "POST" and path == "/api/media/index":
            # Index-only: probe a server-side path without full decode / without upload
            data = _read_json(handler)
            from .media import index_media as _idx

            path_s = str(data.get("path") or "")
            if not path_s:
                raise ValueError("path required")
            idx = _idx(_safe_under_media(path_s))
            _json_response(handler, 200, {**STATE.to_json(), "index": idx.to_json()})
            return

        if method == "POST" and path == "/api/align/apply":
            # Simple CapCut-lite: shift all cue times by offset_seconds, optional export
            data = _read_json(handler)
            offset = float(data.get("offset_seconds") or 0.0)
            doc = STATE.ensure_doc()
            for cue in doc.cues:
                cue.start = max(0.0, cue.start + offset)
                cue.end = max(cue.start + 0.05, cue.end + offset)
            STATE.message = f"Applied offset {offset:+.3f}s to {len(doc)} cues."
            _json_response(handler, 200, STATE.to_json())
            return

        if method == "POST" and path == "/api/align/preview":
            # Return shifted copy without mutating (for scrub preview)
            data = _read_json(handler)
            offset = float(data.get("offset_seconds") or 0.0)
            doc = STATE.ensure_doc()
            cues = []
            for c in doc.cues:
                cues.append(
                    {
                        "id": c.id,
                        "start": max(0.0, c.start + offset),
                        "end": max(0.0, c.end + offset),
                        "source": c.source_text,
                        "target": c.translated_text,
                    }
                )
            _json_response(
                handler,
                200,
                {"offset_seconds": offset, "cues": cues, "count": len(cues)},
            )
            return

        if method == "POST" and path == "/api/live/start":
            data = _read_json(handler)
            file_path = str(data.get("path") or "")
            if not file_path:
                raise ValueError("path required (local audio/video/srt)")
            sess = start_file_session(_safe_under_media(file_path))
            _json_response(handler, 200, {**STATE.to_json(), "live": sess.to_json()})
            return

        if method == "POST" and path == "/api/live/stop":
            sess = stop_session()
            _json_response(handler, 200, {**STATE.to_json(), "live": sess.to_json()})
            return

        if method == "GET" and path == "/api/live":
            _json_response(
                handler, 200, {**STATE.to_json(), "live": get_session().to_json()}
            )
            return

        if method == "GET" and path == "/api/download":
            # Stream a file from MEDIA_ROOT only (burned mp4, s2st wav, …)
            from urllib.parse import parse_qs as _pq

            qs = _pq(urlparse(handler.path).query)
            target = str((qs.get("path") or [""])[0])
            file_path = _safe_under_media(target)
            if not file_path.is_file():
                raise ValueError("file not found under media folder")
            size = file_path.stat().st_size
            handler.send_response(200)
            _attachment_headers(handler, file_path.name)
            handler.send_header("Content-Length", str(size))
            handler.end_headers()
            with file_path.open("rb") as f:
                while True:
                    chunk = f.read(1024 * 1024)
                    if not chunk:
                        break
                    handler.wfile.write(chunk)
            return

        if method == "POST" and path == "/api/burn":
            # B17: burn EN SRT onto a server-side video path (ffmpeg libass)
            from pathlib import Path as P

            data = _read_json(handler)
            video = _safe_under_media(str(data.get("video_path") or ""))
            if not video.is_file():
                raise ValueError("video_path required and must exist under media folder")
            srt_content = str(data.get("srt_content") or "")
            if data.get("srt_path"):
                srt = _safe_under_media(str(data["srt_path"]))
                if not srt.is_file():
                    raise ValueError("srt_path not found")
            elif srt_content.strip():
                MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
                srt = MEDIA_ROOT / f"burn_{int(time.time() * 1000)}.srt"
                srt.write_text(srt_content, encoding="utf-8")
            else:
                raise ValueError("srt_path or srt_content required")
            out = MEDIA_ROOT / f"{video.stem}_burned.mp4"
            style = str(data.get("style") or "")
            try:
                out_path = burn_subtitles(video, srt, out, style=style)
            except ProviderError as exc:
                _json_response(
                    handler,
                    400,
                    {**STATE.to_json(), "burn": {"ok": False, "message": str(exc)}},
                )
                return
            STATE.message = f"Burned subs → {out_path.name}"
            _json_response(
                handler,
                200,
                {
                    **STATE.to_json(),
                    "burn": {
                        "ok": True,
                        "message": STATE.message,
                        "out_path": str(out_path),
                        "size_bytes": out_path.stat().st_size,
                        "video_path": str(video),
                    },
                },
            )
            return

        if method == "POST" and path == "/api/s2st":
            # File speech-to-speech scaffold (B16): ASR→MT→TTS→SRT+WAV
            from pathlib import Path as P

            from .media import classify as _classify

            ctype = (handler.headers.get("Content-Type") or "").lower()
            sidecar = None
            if "application/json" in ctype:
                data = _read_json(handler)
                if not data.get("path"):
                    raise ValueError("path required in JSON body")
                media = _safe_under_media(str(data["path"]))
                size = media.stat().st_size if media.is_file() else 0
                if data.get("sidecar_srt"):
                    sidecar = _safe_under_media(str(data["sidecar_srt"]))
                    if not sidecar.is_file():
                        sidecar = None
                if data.get("provider"):
                    STATE.settings.provider = str(data["provider"])
            else:
                name = P(str(query.get("name") or ["input.mp4"])[0]).name
                kind = _classify(P(name))
                # The owner rule is unchanged: audio 1 GiB, video uncapped.
                UNLIMITED = 0
                cap = MAX_AUDIO if kind == "audio" else UNLIMITED
                quota = enforce_quota()
                if quota.get("over_quota"):
                    _json_response(
                        handler,
                        400,
                        {
                            **STATE.to_json(),
                            "error": (
                                "Media storage is over its quota "
                                f"({quota.get('used_bytes', 0)} of {quota.get('quota_bytes', 0)} bytes). "
                                "Free space before uploading."
                            ),
                            "quota": quota,
                        },
                    )
                    return
                MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
                tmp = MEDIA_ROOT / f"s2st_{int(time.time() * 1000)}_{name}"
                size = _stream_body_to_file(
                    handler, tmp, max_size=cap
                )
                media = tmp
                for cand in (
                    tmp.with_suffix(".srt"),
                    tmp.parent / f"{tmp.stem}_en.srt",
                    tmp.parent / f"{tmp.stem}.srt",
                ):
                    if cand.is_file():
                        sidecar = cand
                        break

            out_root = MEDIA_ROOT / f"s2st_out_{int(time.time() * 1000)}"
            result = run_file_s2st(
                media,
                out_root,
                translator_provider=STATE.settings.provider or "mock",
                api_key=STATE.settings.gemini_api_key or None,
                target_language=STATE.settings.target_language or "en",
                quality=STATE.settings.quality,
                glossary=dict(STATE.settings.glossary or {}) or None,
                sidecar_srt=sidecar,
                make_audio=str(query.get("audio", ["1"])[0]) != "0",
            )
            payload = {
                **STATE.to_json(),
                "s2st": result.to_json(),
                "bytes": size,
            }
            STATE.message = result.message[:200]
            _json_response(handler, 200 if result.ok else 400, payload)
            return

        if method == "POST" and path == "/api/assistant":
            data = _read_json(handler)
            message = str(data.get("message") or "")
            # optional cue context from UI
            # The keyed adapter is for subtitle translation only; live service
            # verification is pending and free-form chat remains offline mock.
            gemini_ok = bool(STATE.settings.gemini_api_key)
            def _retry_video() -> str:
                if not STATE.last_media_path:
                    return (
                        "No video job to retry yet. Process a file on the Video tab first."
                    )
                from .media import video_to_english_srt as _v2s

                out = MEDIA_ROOT / f"{Path(STATE.last_media_path).stem}_retry_en.srt"
                res = _v2s(
                    _safe_under_media(STATE.last_media_path),
                    out,
                    translator_provider=STATE.settings.provider or "mock",
                    quality=STATE.settings.quality,
                )
                if not res.ok:
                    raise ProviderError(res.message)
                if res.out_path:
                    STATE.last_video_srt = Path(res.out_path).read_text(
                        encoding="utf-8-sig"
                    )
                STATE.message = res.message
                return res.message

            reply = handle_command(
                message,
                STATE.doc,
                STATE.settings,
                provider_name=str(data.get("provider") or STATE.settings.provider),
                retry_video=_retry_video,
                gemini_available=gemini_ok,
            )
            STATE.message = reply.message.split("\n")[0][:200]
            _json_response(
                handler,
                200 if reply.ok else 400,
                {**STATE.to_json(), "assistant": reply.to_json()},
            )
            return

        if method == "GET" and path == "/api/history":
            from .batch import list_cache_history

            _json_response(
                handler,
                200,
                {**STATE.to_json(), "history": list_cache_history()},
            )
            return

        _json_response(handler, 404, {"error": f"No route {method} {path}"})
    except ProviderError as exc:
        _json_response(handler, 400, {"error": str(exc), **STATE.to_json()})
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc), **STATE.to_json()})
    except json.JSONDecodeError as exc:
        _json_response(handler, 400, {"error": f"Bad JSON: {exc}", **STATE.to_json()})
    except Exception as exc:  # noqa: BLE001 — surface to UI for local tool
        traceback.print_exc()
        _json_response(
            handler,
            500,
            {"error": f"{type(exc).__name__}: {exc}", **STATE.to_json()},
        )


class Handler(BaseHTTPRequestHandler):
    server_version = "ForeignDubWeb/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _check_auth(self) -> bool:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return True
        # App CSS/JS/images are public static assets; user media is always
        # served through authenticated /api/download routes.
        if self.command == "GET" and not path.startswith("/api/"):
            return True
        host_header = self.headers.get("Host", "")
        host_name = urlparse("//" + host_header).hostname if host_header else ""
        if getattr(self.server, "loopback", True) and host_name and not is_loopback_host(host_name):
            _json_response(self, 403, {"error": "Untrusted Host header"})
            return False
        origin = self.headers.get("Origin")
        if origin and host_header:
            origin_host = urlparse(origin).netloc
            if origin_host.lower() != host_header.lower():
                _json_response(self, 403, {"error": "Cross-origin request refused"})
                return False
        if not getattr(self.server, "require_auth", False):
            return True
        expected = str(getattr(self.server, "api_token", "") or "")
        supplied = self.headers.get("Authorization", "")
        if supplied.startswith("Bearer ") and hmac.compare_digest(supplied[7:], expected):
            return True
        _json_response(self, 401, {"error": "Authentication required"})
        return False

    def _route(self, method: str) -> None:
        if not self._check_auth():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if method in ("GET", "POST") and path.startswith("/api/"):
            handle_api(self, method, path, query)
            return
        if method == "GET":
            if path in ("/", "/index.html"):
                index = STATIC_DIR / "index.html"
                if index.is_file():
                    _text_response(
                        self,
                        200,
                        index.read_text(encoding="utf-8"),
                        "text/html; charset=utf-8",
                    )
                    return
                _text_response(
                    self,
                    200,
                    "<h1>static/index.html missing</h1>",
                    "text/html; charset=utf-8",
                )
                return
            rel = path.lstrip("/")
            static_root = STATIC_DIR.resolve()
            target = (static_root / rel).resolve()
            if target.is_relative_to(static_root) and target.is_file():
                ctype = "text/plain; charset=utf-8"
                if target.suffix == ".css":
                    ctype = "text/css; charset=utf-8"
                elif target.suffix == ".js":
                    ctype = "application/javascript; charset=utf-8"
                _text_response(self, 200, target.read_text(encoding="utf-8"), ctype)
                return
        _text_response(self, 404, "Not found", "text/plain; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        self._route("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._route("POST")


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    import os

    require_auth = not is_loopback_host(host)
    token = os.environ.get("FOREIGN_DUB_API_TOKEN", "")
    if require_auth and not token:
        raise ValueError("Non-loopback Subtitle Studio serving requires FOREIGN_DUB_API_TOKEN")
    server = ThreadingHTTPServer((host, port), Handler)
    server.require_auth = require_auth
    server.api_token = token
    server.loopback = is_loopback_host(host)
    return server


def _open_browser(url: str) -> None:
    import threading
    import webbrowser

    def _go() -> None:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Timer(0.4, _go).start()


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(
        description="Foreign -> English Subtitle Studio (web UI, no Qt)"
    )
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the system browser on start",
    )
    p.add_argument(
        "--no-browser-on-error",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    args = p.parse_args(argv)
    host = args.host
    # Prefer 127.0.0.1 for local exe/zip use; still allow 0.0.0.0 for preview.
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{display_host}:{args.port}/"
    try:
        httpd = create_server(host, args.port)
    except ValueError as exc:
        print(str(exc))
        return 2
    # Reclaim scratch and work directories left behind by an earlier session.
    try:
        report = sweep()
        removed = report.get("removed") or []
        if removed:
            print(f"Media cleanup: removed {len(removed)} stale directory(ies).")
    except Exception:  # noqa: BLE001 — housekeeping must never stop the server
        pass
    print(f"Subtitle Studio (web) v{__version__} listening on {url}")
    print("Ctrl+C to stop. Same mock/gemini providers as the desktop shell.")
    if not args.no_browser:
        _open_browser(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
