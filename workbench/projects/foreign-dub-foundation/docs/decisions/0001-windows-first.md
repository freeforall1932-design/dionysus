# 0001 — Windows first

**Status:** accepted  
**Date:** 2026-11-30

## Context

Personal app for foreign → English subtitles and near-live/dub audio. Need audio capture for live mode and local media processing (FFmpeg). Android playback capture is permission- and policy-limited; not universal.

## Decision

Ship **Windows desktop first** (Python + PySide6 prototype). Android is a later feasibility branch after P1/P2 engines are stable.

## Consequences

- WASAPI loopback / process-tree capture available for system audio experiments.
- Easier local FFmpeg + file dialogs for personal use.
- Android work (ML Kit, playback capture) deferred; do not block M0–M3.
- Prototype targets Windows path conventions; keep core IO portable.

## Alternatives considered

- **Android first:** capture guarantees weaker; harder offline packaging for personal MVP.
- **Electron/web:** heavier; diverges from MIT PySide6 neighbor and plan stack.
- **Both at once:** split focus before go/no-go gate.
