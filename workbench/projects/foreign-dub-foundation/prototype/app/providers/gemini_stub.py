"""Optional Gemini subtitle-translation HTTP adapter (no network by default).

Live subtitle translation and free-form assistant chat are separate paths;
this adapter runs only for an explicitly selected, keyed subtitle provider.
Live Translate, ASR, and speech-to-speech remain separate, unimplemented paths.

Owner accepted free-tier data-use for **public/YouTube** media only.
Default provider in the UI stays **mock**; flip Settings → Gemini + API key.
Free tier: content may be used to improve Google products — do not send
private media on free tier (see docs/m0-runbook.md).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from .base import (
    ProviderError,
    TranslationProvider,
    TranslationRequest,
    TranslationResult,
)

# Free-tier Flash class — override with GEMINI_MODEL. Verify live id in AI Studio.
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
API_BASE = os.environ.get(
    "GEMINI_API_BASE",
    "https://generativelanguage.googleapis.com/v1beta",
)

# Recorded data-use decision only; this does not verify live model IDs/quotas.
# Public/YouTube media on free tier only.
M0_ACCEPTED = True


class GeminiTranslationProvider(TranslationProvider):
    name = "gemini"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        *,
        transport: Callable[[str, dict], dict] | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.model = model or DEFAULT_MODEL
        self._transport = transport  # injectable for tests

    def translate(self, request: TranslationRequest) -> TranslationResult:
        if not self.api_key:
            raise ProviderError(
                "Missing Gemini API key. Add it in Settings (or GEMINI_API_KEY). "
                "Mock provider works offline without a key."
            )
        if not request.cues:
            return TranslationResult(translated=[], provider=self.name, notes="empty")

        # Preserve integrity: never send mutators that rewrite times — text only.
        before = [(c.id, c.start, c.end, c.source_text) for c in request.cues]
        after = [(c.id, c.start, c.end, c.source_text) for c in request.cues]
        if before != after:
            raise ProviderError("cue integrity broken before send")

        prompt = self._build_prompt(request)
        data = self._call_api(prompt)
        lines = self._parse_lines(data, expected=len(request.cues))
        if [(c.id, c.start, c.end, c.source_text) for c in request.cues] != after:
            raise ProviderError("cue integrity broken after receive")

        notes = (
            f"model={self.model} cues={len(lines)} "
            f"free-tier: content may improve Google products (public media only)"
        )
        usage = data.get("usageMetadata") or {}
        if usage:
            notes += f" tokens_in={usage.get('promptTokenCount', '?')}"
        return TranslationResult(translated=lines, provider=self.name, notes=notes)

    @staticmethod
    def _build_prompt(request: TranslationRequest) -> str:
        lang = request.target_language or "en"
        gloss = request.glossary or {}
        g_lines = "\n".join(f"- {k} → {v}" for k, v in gloss.items()) or "(none)"
        numbered = "\n".join(
            f"{i + 1}. {c.source_text}" for i, c in enumerate(request.cues)
        )
        quality = request.quality or "medium"
        style = {
            "low": "concise",
            "medium": "natural dialogue",
            "high": "polished natural dialogue",
            "xhigh": "broadcast-quality natural dialogue",
        }.get(quality, "natural dialogue")
        return (
            "You are a subtitle translator. Translate each numbered line into "
            f"{lang} ({style}). "
            "Output ONLY the translations, one per line, same order and count. "
            "Do not renumber, merge, or add commentary. "
            "Keep names consistent with the glossary.\n"
            f"Glossary:\n{g_lines}\n"
            f"Lines:\n{numbered}"
        )

    def _call_api(self, prompt: str) -> dict[str, Any]:
        if self._transport is not None:
            return self._transport(self.model, {"prompt": prompt})
        url = (
            f"{API_BASE}/models/{self.model}:generateContent"
            f"?key={urllib.parse.quote(self.api_key, safe='')}"
        )
        body = json.dumps(
            {
                "contents": [
                    {
                        "parts": [{"text": prompt}],
                    }
                ],
                "generationConfig": {
                    "temperature": 0.2,
                    "maxOutputTokens": 8192,
                },
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            if exc.code in (400, 401, 403):
                raise ProviderError(
                    f"Gemini auth/config HTTP {exc.code}: {detail}"
                ) from exc
            if exc.code == 429:
                raise ProviderError(
                    "Gemini free-tier rate limit (HTTP 429). Wait and retry, "
                    "or use mock. Limits: AI Studio → API key page."
                ) from exc
            raise ProviderError(f"Gemini HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(
                f"Cannot reach Gemini API (network): {exc.reason}. "
                "Use mock offline."
            ) from exc
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ProviderError(f"Gemini bad JSON: {raw[:200]}") from exc

    @staticmethod
    def _parse_lines(data: dict[str, Any], expected: int) -> list[str]:
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                f"Unexpected Gemini response shape: {str(data)[:300]}"
            ) from exc
        lines = [ln.strip() for ln in text.splitlines()]
        # drop empty leading/trailing; keep interior empties out
        lines = [ln for ln in lines if ln]
        # strip accidental "1." prefixes
        cleaned = []
        for ln in lines:
            # A one-character line is valid model output (or malformed output),
            # but it must not be indexed as though it had a numeric prefix.
            if len(ln) >= 2 and ln[:2].rstrip(".").isdigit() and (
                ". " in ln[:6] or ln[1] in ".)"
            ):
                ln = ln.split(". ", 1)[-1] if ". " in ln[:6] else ln[2:].lstrip("). ")
            cleaned.append(ln)
        lines = cleaned
        if len(lines) == expected:
            return lines
        # Sometimes model merges — fail clearly (caller keeps timestamps safe)
        raise ProviderError(
            f"Gemini returned {len(lines)} lines, expected {expected}. "
            "No cues were modified. Retry or use mock."
        )


# Back-compat alias
GeminiProvider = GeminiTranslationProvider
