# Architecture (foundation)

**Date:** 2026-11-30  
**Stack to validate:** Python 3.11+ · PySide6 · FFmpeg · official Google GenAI SDK  
**First code:** [prototype/](../prototype/README.md) (P1 shell + mocked providers)

## Products

```text
P1 Subtitle Studio     — file in → English subs out (MVP)
P2 Live Interpreter    — speech in → English speech out (near-live)
P3 Batch Dub           — saved video → generic English track
```

Do not merge P2 and P3 success criteria. Live lag ≠ export sync.

## Layering

```text
ui/                 PySide6 tabs, settings, dialogs
  │
core/
  cues.py           Cue, SubtitleDocument (ids/times app-owned)
  subtitle_io.py    SRT/VTT parse/write + integrity checks
  providers/        replaceable adapters
    base.py         TranslationProvider, TranscriptionProvider,
                    SpeechSynthesisProvider, LiveTranslationProvider
    mock.py         offline default
    gemini_stub.py  explicit keyed subtitle-HTTP adapter; mock stays default
settings.py         local JSON only — never git
```

## Provider rules

1. UI depends on **interfaces**, not Google SDK types.
2. Models never rewrite `id`, `start`, `end`.
3. Translate **batches of adjacent cues** with `context_window`.
4. Reject results with wrong length or changed timings.
5. Quota/auth/network → `ProviderError` → visible UI message.
6. No silent paid fallback.

## Cue contract

```text
Cue { id, start, end, source_text, translated_text, speaker_id?, meta }
```

Export modes: `target_only` | `bilingual` | `source_only`.  
Timestamp formatting: SRT `HH:MM:SS,mmm` · VTT `HH:MM:SS.mmm`.

## Provider wiring status

| Interface | Current state |
|---|---|
| TranslationProvider | Offline mock by default; explicit keyed Gemini subtitle adapter exists, live request untested |
| TranscriptionProvider / ASR | Mock only; separate future wiring |
| SpeechSynthesisProvider / TTS | Mock only; separate future wiring |
| LiveTranslationProvider / speech-to-speech | Not implemented; Gemini Live Translate is not the subtitle HTTP adapter |
| AudioSource | Local file input → later WASAPI loopback / process filter |
| Assistant free-form chat | Deterministic non-mutating mock by default; real model is a separate pending path |

## Out of MVP

Voice cloning · lip-sync · DRM/scrape · YouTube downloader · Android other-app capture guarantee.

## Prototype vs target

| Concern | Prototype | Target after M0 |
|---|---|---|
| Translate | mock default + opt-in Gemini subtitle adapter | live provider validation + cache/resume |
| Listen/Dub tabs | placeholders | M2 / P3 pipelines |
| Video input | none | FFmpeg extract → ASR |
| Tests | headless unit | + mocked provider contract tests |
