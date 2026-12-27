"""Command / chat assistant over the loaded document.

Feasibility (owner question):
- Deterministic commands (shift timing, set language, retry translate) work OFFLINE
  with no API key — always available.
- Free-form “revise this line / explain / fix audio job” needs a text model.
  Offline: mock revisions. Subtitle retranslation can use the live Gemini
  provider with an API key; free-form chat remains a separate mock path.
- Safety: only allowlisted actions mutate app state. Chat cannot run shell.

Commands (also parsed from chat text):
  revise [cue N|all] [in <lang>]     rewrite English (or target) text
  shift <±seconds>                   move all cue times
  retranslate                        re-run provider translate on all cues
  retry video                        re-run last video job message (if any)
  set language <code>                change target language then retranslate
  help                               list commands
  anything else                      free chat → mock reply (subtitle Gemini is separate)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .cues import SubtitleDocument
from .providers import (
    ProviderError,
    TranslationRequest,
    get_provider,
)
from .review import overrun_message

HELP_TEXT = (
    "Commands:\n"
    "  revise all | revise cue 3 | revise all in Spanish\n"
    "  shift +0.5 | shift -1\n"
    "  retranslate\n"
    "  set language fr\n"
    "  retry video\n"
    "  help\n"
    "Or type free text (mock chat; Gemini is used for subtitle translation)."
)


@dataclass
class AssistantReply:
    ok: bool
    message: str
    actions: list[str] = field(default_factory=list)
    mutated: bool = False
    chat: bool = False  # pure free-form chat, no state change

    def to_json(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "message": self.message,
            "actions": self.actions,
            "mutated": self.mutated,
            "chat": self.chat,
        }


def _revise_mock(text: str, lang: str) -> str:
    """Deterministic pseudo-revision without an API key."""
    t = text.strip()
    if not t:
        return ""
    # light “polish”: strip mock markers, title-case request, add note
    t2 = t.replace("[EN] ", "").replace("[en] ", "")
    if lang and lang.lower() not in ("en", "eng", "english"):
        return f"[{lang}] {t2}"
    # avoid全是 caps
    if t2.isupper() and len(t2) > 4:
        t2 = t2.capitalize()
    return f"{t2}" if t2.endswith((".", "!", "?")) else f"{t2}."


def _shift_doc(doc: SubtitleDocument, offset: float) -> int:
    n = 0
    for cue in doc.cues:
        cue.start = max(0.0, cue.start + offset)
        cue.end = max(cue.start + 0.05, cue.end + offset)
        n += 1
    return n


def _parse_cue_id(s: str) -> int | None:
    m = re.search(r"cue\s*#?(\d+)", s, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"#(\d+)", s)
    if m:
        return int(m.group(1))
    return None


def handle_command(
    text: str,
    doc: SubtitleDocument | None,
    settings,  # AppSettings
    *,
    provider_name: str | None = None,
    retry_video: Callable[[], str] | None = None,
    gemini_available: bool = False,
) -> AssistantReply:
    raw = (text or "").strip()
    if not raw:
        return AssistantReply(False, "Empty command. Try `help`.")
    low = raw.lower()

    # --- help ---
    if low in ("help", "?", "commands"):
        return AssistantReply(True, HELP_TEXT, chat=True)

    # --- shift ---
    m = re.match(
        r"shift\s+([+-]?\d+(?:\.\d+)?)\s*s(?:ec(?:onds?)?)?\b",
        low,
    ) or re.match(r"shift\s+([+-]?\d+(?:\.\d+)?)\b", low)
    if m or low.startswith("shift "):
        if not m:
            return AssistantReply(
                False, "Usage: shift +0.5  or  shift -1"
            )
        if doc is None or not doc.cues:
            return AssistantReply(False, "Load subtitles first.")
        off = float(m.group(1))
        n = _shift_doc(doc, off)
        return AssistantReply(
            True,
            f"Shifted {n} cues by {off:+.3f}s. Export or play video to verify timing.",
            actions=["shift"],
            mutated=True,
        )

    # --- set language ---
    if low.startswith("set language") or low.startswith("set target"):
        parts = raw.split()
        if len(parts) < 3:
            return AssistantReply(False, "Usage: set language fr")
        lang = parts[-1].strip().lower()
        settings.target_language = lang
        settings.save()
        # optional auto retranslate
        if doc and doc.cues:
            try:
                _retranslate(doc, settings, provider_name)
                return AssistantReply(
                    True,
                    f"Target language → {lang}. Re-translated {len(doc)} cues (mock/provider).",
                    actions=["set_language", "retranslate"],
                    mutated=True,
                )
            except ProviderError as exc:
                return AssistantReply(
                    True,
                    f"Target language → {lang}. Retranslate deferred: {exc}",
                    actions=["set_language"],
                    mutated=True,
                )
        return AssistantReply(
            True, f"Target language → {lang}.", actions=["set_language"], mutated=True
        )

    # --- retranslate ---
    if low in ("retranslate", "re-translate", "translate again", "retry translate"):
        if doc is None or not doc.cues:
            return AssistantReply(False, "Load subtitles first.")
        try:
            n = _retranslate(doc, settings, provider_name)
        except ProviderError as exc:
            return AssistantReply(False, str(exc), actions=["retranslate"])
        return AssistantReply(
            True,
            f"Re-translated {n} cues with provider "
            f"'{provider_name or settings.provider}'.",
            actions=["retranslate"],
            mutated=True,
        )

    # --- retry video ---
    if low in ("retry video", "retry last video", "reprocess video", "fix audio", "fix the audio"):
        if retry_video is None:
            return AssistantReply(
                False,
                "No video retry hook in this session. Use Video tab → Process again.",
                actions=["retry_video"],
            )
        try:
            msg = retry_video()
        except ProviderError as exc:
            return AssistantReply(False, str(exc), actions=["retry_video"])
        return AssistantReply(
            True, msg or "Video job re-queued.", actions=["retry_video"], mutated=True
        )

    # --- revise ---
    if low.startswith("revise") or low.startswith("fix cue") or low.startswith("rewrite"):
        if doc is None or not doc.cues:
            return AssistantReply(False, "Load subtitles first.")
        lang = settings.target_language or "en"
        mlang = re.search(r"\bin\s+([A-Za-z]{2,8})\b", raw, re.I)
        if mlang:
            lang = mlang.group(1).lower()
        cue_id = _parse_cue_id(raw)
        targets = []
        if cue_id is not None:
            targets = [c for c in doc.cues if str(c.id) == str(cue_id) or c.id == str(cue_id)]
            # also match by index if id is numeric position
            if not targets and 1 <= cue_id <= len(doc.cues):
                # prefer explicit id match by position when ids are 1..n
                targets = [doc.cues[cue_id - 1]]
            if not targets:
                return AssistantReply(False, f"No cue matching id {cue_id}.")
        else:
            # revise all (or only those with translation)
            targets = list(doc.cues)

        for cue in targets:
            base = cue.translated_text or cue.source_text
            cue.translated_text = _revise_mock(base, lang)

        # overrun warnings
        warns = [
            w
            for c in targets
            if (w := overrun_message(c.translated_text or "", c))
        ]
        note = (" " + " | ".join(warns[:3])) if warns else ""
        # Revise is deliberately offline even when subtitle translation has a
        # live provider; say so instead of implying that it called Gemini.
        if (provider_name or settings.provider) == "gemini":
            note += (
                " (Gemini subtitle translation is available; this revise command uses offline polish.)"
                if gemini_available
                else " (Gemini API key unavailable; applied offline polish only.)"
            )
        return AssistantReply(
            True,
            f"Revised {len(targets)} cue(s) → lang={lang}.{note}",
            actions=["revise"],
            mutated=True,
        )

    # --- free chat ---
    # If user clearly wants model rewrite of a single line: "make X natural"
    if re.search(r"\b(make|rewrite|improve|more natural)\b", low) and doc and doc.cues:
        cue_id = _parse_cue_id(raw)
        cue = None
        if cue_id is not None and 1 <= cue_id <= len(doc.cues):
            cue = doc.cues[cue_id - 1]
        elif doc.cues:
            cue = doc.cues[0]
        if cue is not None:
            base = cue.translated_text or cue.source_text
            cue.translated_text = _revise_mock(base, settings.target_language or "en")
            return AssistantReply(
                True,
                f"Revised cue {cue.id}: “{cue.translated_text}” "
                "(offline polish; free-form Gemini chat is not wired).",
                actions=["revise"],
                mutated=True,
            )

    # generic free chat
    if gemini_available:
        return AssistantReply(
            True,
            "Gemini is available for subtitle translation, but free-form chat remains offline mock. Try a command from `help`.",
            chat=True,
        )
    return AssistantReply(
        True,
        (
            f"Offline assistant (free-form chat is mock). I understood: “{raw[:120]}”.\n"
            "I can run allowlisted commands: revise, shift, retranslate, set language, "
            "retry video. Type `help`."
        ),
        chat=True,
    )


def _retranslate(doc: SubtitleDocument, settings, provider_name: str | None) -> int:
    name = provider_name or settings.provider
    provider = get_provider(name, api_key=getattr(settings, "gemini_api_key", "") or None)
    before = [(c.id, c.start, c.end, c.source_text) for c in doc.cues]
    result = provider.translate(
        TranslationRequest(
            cues=list(doc.cues),
            target_language=settings.target_language or "en",
            quality=settings.quality,
            glossary=getattr(settings, "glossary", None) or None,
        )
    )
    if len(result.translated) != len(doc.cues):
        raise ProviderError("provider length mismatch")
    after = [(c.id, c.start, c.end, c.source_text) for c in doc.cues]
    if before != after:
        raise ProviderError("cue integrity broken — discarded")
    for cue, en in zip(doc.cues, result.translated):
        cue.translated_text = en
    return len(doc.cues)
