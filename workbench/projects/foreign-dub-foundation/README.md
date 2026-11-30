# Foreign → English Subtitle Studio (foreign-dub-foundation)

> **What this folder is for:** foundation for a personal **Windows-first** app that
> (1) translates foreign SRT/VTT into natural English, (2) near-live interprets
> foreign speech into English speech, and (3) later builds a generic-voice English
> dub for a local video — using documented Google APIs behind replaceable
> providers. Not a YouTube downloader; no DRM/scrape; no voice cloning in MVP.

> **Status (2026-11-30): foundation + P1 GUI prototype only.**
> Plan and verdict are written; M0 research (real Google model IDs, quotas,
> free-vs-paid data terms, Live Translate demo) is **open**. The prototype runs
> offline with a **mock** translator; the Gemini provider is intentionally
> **gated** until M0. Unit tests: **17 OK** headless. Full Qt window was **not
> verifiable in the Linux sandbox** (no `libGL`) — open `prototype/run.py` on a
> desktop. Committed on branch `arena/0ef3bf85-dionysus`.

## Open this when

- Executing or reviewing the M0 research spike / M1 subtitle translator
- Deciding P1 vs P2 vs P3 scope, Google provider choices, or privacy/consent UX
- Looking for the paste-ready agent issue briefs

## Skip when

- Unrelated workbench skills, Kobold/Colab, modding, or magnet-excavator tasks

## Try the prototype

```bash
cd workbench/projects/foreign-dub-foundation/prototype
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
python -m unittest discover -s tests -v              # no API key
```

Sample file: `prototype/samples/demo_fr.srt`. Settings stores a key only under
`~/.foreign-dub-foundation/settings.json` (never commit it).

## Contents

| Path | Role |
|---|---|
| [`PLAN.md`](PLAN.md) | Combined foundation plan (Output B + A interfaces), agent brief, M0–M5 phases |
| [`VERDICT.md`](VERDICT.md) | Scorecard: which of the two model answers won and why |
| [`RELATED_PROJECTS.md`](RELATED_PROJECTS.md) | GitHub survey 2026-11-30; what we borrow vs write |
| [`docs/feasibility.md`](docs/feasibility.md) | M0 fill-in: Documented / Tested / Failed / Untested |
| [`docs/architecture.md`](docs/architecture.md) | Layering, provider rules, cue contract |
| [`docs/google-cost-privacy.md`](docs/google-cost-privacy.md) | Quotas, consent, key handling |
| [`docs/decisions/0001-windows-first.md`](docs/decisions/0001-windows-first.md) | ADR: Windows first |
| [`docs/decisions/0002-live-translate-not-batch-for-live.md`](docs/decisions/0002-live-translate-not-batch-for-live.md) | ADR: Live Translate ≠ batch dub |
| [`docs/ISSUE_m0_research_spike.md`](docs/ISSUE_m0_research_spike.md) | Paste into execution repo as first issue |
| [`docs/ISSUE_m1_subtitle_translator.md`](docs/ISSUE_m1_subtitle_translator.md) | M1 acceptance criteria |
| [`prototype/`](prototype/) | PySide6 shell: Subtitles / Listen / Dub tabs, mock + gated Gemini |

## Products (do not conflate)

1. **P1 Subtitle Studio** — file → English subs (MVP; prototype UI exists)
2. **P2 Live Interpreter** — speech → near-live English speech (Live Translate; tab stub)
3. **P3 Batch Dub** — saved video → generic English track (tab stub)

## Next steps (not automatic)

1. Owner runs the prototype on a real desktop and reports GUI result.
2. Paste `docs/ISSUE_m0_research_spike.md` into the execution repo for the research agent; fill `docs/feasibility.md`.
3. After M0 **go** (or go-P1-only): wire a real `TranslationProvider` per `docs/ISSUE_m1_subtitle_translator.md`.
4. Only after local-file Live Translate works: Windows system-audio capture spike.

## Evidence / limits

- **Tested here:** 17 unit tests (SRT/VTT integrity, mock align, overrun, batching); code compiles; PySide6 installs in `.venv`.
- **Not verifiable here:** interactive Qt window (`libGL` missing); live Google quotas; Live Translate free/paid on your project; Windows loopback.
- **License:** original prototype code for this project. Prior art cited only (SubTranslator MIT patterns, VideoLingo Apache-2.0 chunking idea) — no AGPL/unknown-license code copied.
