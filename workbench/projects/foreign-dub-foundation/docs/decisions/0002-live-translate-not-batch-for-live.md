# 0002 — Live speech uses Live Translate; export dub is a separate pipeline

**Status:** accepted  
**Date:** 2026-11-30

## Context

User asked for “dubbing like YouTube” and live translation. Assembling ASR→MT→TTS for live is higher risk than Google’s dedicated speech-to-speech Live Translate API. Exported, synchronized dubs still need timeline control that a streaming interpreter does not provide.

## Decision

1. **P2 Live Interpreter:** primary path = Gemini Live Translate (preview model id to verify in M0). Product language: **near-live voice-over**, seconds behind, not studio dub.  
2. **P3 Batch Dub:** separate pipeline (subs/ASR → translate → TTS → fit → mix). Generic voice; keep original track.  
3. Do not use Live Translate as the source of accurate exported subtitle timestamps without a dedicated alignment test.

## Consequences

- Two milestones, two acceptance criteria, one shared TranslationProvider where useful.
- UI: **Listen** tab ≠ **Dub** tab (already stubbed in prototype).
- M0 must prove local-file Live Translate before Windows system capture work.

## Alternatives considered

- **Only batch TTS for everything live:** high lag, no streaming interpreter benefits.  
- **Only Live Translate for exports:** poor timeline control for files.  
- **Voice clone + lip-sync MVP:** deferred; consent and quality risk.
