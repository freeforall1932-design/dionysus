# Foreign → English Subtitle Studio (foreign-dub-foundation)

> **What this folder is for:** foundation for a personal **Windows-first** app that
> (1) translates foreign SRT/VTT into natural English, (2) near-live interprets
> foreign speech into English speech, and (3) later builds a generic-voice English
> dub for a local video — using documented Google APIs behind replaceable
> providers. Not a YouTube downloader; no DRM/scrape; no voice cloning in MVP.

> **Status (2026-11-30): foundation + P1 GUI prototype only (v0.2.0 web/exe).**
> Plan and verdict are written; M0 research (real Google model IDs, quotas,
> free-vs-paid data terms, Live Translate demo) is **open**. The prototype runs
> offline with a **mock** translator; the Gemini provider is intentionally
> **gated** until M0. Unit tests: **23 OK** headless. Full Qt window was **not
> verifiable in the Linux sandbox** (no `libGL`) — open `prototype/run.py` on a
> desktop. Committed on branch `arena/0ef3bf85-dionysus`.

## Open this when

- Executing or reviewing the M0 research spike / M1 subtitle translator
- Deciding P1 vs P2 vs P3 scope, Google provider choices, or privacy/consent UX
- Looking for the paste-ready agent issue briefs

## Skip when

- Unrelated workbench skills, Kobold/Colab, modding, or magnet-excavator tasks

## Try the prototype

**Web UI (Qt substitute — no PySide6 / no libGL):**

```bash
cd workbench/projects/foreign-dub-foundation/prototype
python3 run_web.py --host 0.0.0.0 --port 8765
# browser: http://127.0.0.1:8765/
python3 -m unittest discover -s tests -v   # 67 tests, no API key
```

**Desktop shell (optional, needs Qt + display):**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Sample file: `prototype/samples/demo_fr.srt`. Settings stores a key only under
`~/.foreign-dub-foundation/settings.json` (never commit it).

## Features in prototype (v0.3.x — owner scope)

| Tab | Status |
|---|---|
| Subtitles | Load/upload/paste, mock translate, edit, export |
| Video | **Local play-to-verify** (video unlimited / audio 1 GiB), process → English SRT, **align offset** |
| Assistant | Chat/command bar: revise, shift timing, retranslate, retry video, free chat (mock; Gemini after M0) |
| Batch | Multi-file SRT/VTT → English, cache/resume, **job history**, **glossary** in Settings |

**Backlog (not on UI):** Listen/live · Dub · full CapCut timeline · system audio · Android.  
Owner clarified “queued” = later, not shipped tabs.

**Limits:** **audio max 1 GiB** · **video no size cap** (stream to disk; index via ffprobe without full decode). JSON/text bodies 8 MiB. See BACKLOG for timing/dub answers.

**Verify workflow:** pick file → *Play for verify* (browser local preview, no upload) → if subs early/late, *Align offset* → *Export shifted SRT* → play again.

Gemini stays **gated** until M0.

## Download formats (CI artifacts)

| Artifact | What it is | Needs |
|---|---|---|
| `subtitle-studio-web` (zip) | Portable source: `python3 run_web.py` | Python 3 only |
| `subtitle-studio-offline.html` | **Double-click HTML** — mock translate, load/edit/export in the browser | Nothing (no server) |
| `subtitle-studio-web-windows-exe` | **`SubtitleStudioWeb.exe`** — PyInstaller onefile; starts local server + opens browser | Windows; **no Qt** |

Qt is never linked into the exe (`excludes=PySide6` in the spec). The exe is a
local web server + browser UI, which is the deliberate workaround for missing
OpenGL/Qt on CI and locked-down PCs.

## How the web UI solves the Qt problem

| | Desktop (`run.py`) | Web (`run_web.py`) |
|---|---|---|
| UI toolkit | PySide6 (Qt) | Browser + one HTML file |
| System deps | `libGL`, display server, Qt libs | **None** (Python stdlib only) |
| Headless CI / sandbox | Import fails without GL | **Works** — HTTP API tests |
| Window | Native widgets | Tabs in the browser |
| Same core? | Yes — `cues`, `subtitle_io`, providers | Yes — identical |

**CI artifact:** `.github/workflows/subtitle-studio-web.yml` runs on changes to
this project. It byte-compiles, runs all unit tests **without installing Qt**,
proves `PySide6` is not required for the web path, smoke-tests
sample → translate → export over HTTP, then uploads a portable zip
(`subtitle-studio-web`) you can unpack and run with `python3 run_web.py`.

A Windows Qt packaging job is stubbed with `if: false` so web CI never depends
on OpenGL. Enable it only after M0 go if you still want a native shell.

Local package (same as CI):

```bash
cd workbench/projects/foreign-dub-foundation/prototype
python3 package_webui.py --out DIST
```

## Contents

| Path | Role |
|---|---|
| [`BACKLOG.md`](BACKLOG.md) | Full backlog: hidden modules, gated Google features, packaging, M0 |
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
| [`prototype/`](prototype/) | **Web UI (Qt substitute)** + optional PySide6 shell; mock + gated Gemini |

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

- **Tested here:** 67 unit tests (SRT/VTT integrity, mock, overrun, batching, web API, download sandbox, containment); web index + sample/translate/export paths hit headless; PySide6 installs in `.venv`.
- **Not verifiable here:** interactive Qt window (`libGL` missing); live Google quotas; Live Translate free/paid on your project; Windows loopback. Web UI **is** verified headless (HTTP smoke + tests).
- **License:** original prototype code for this project. Prior art cited only (SubTranslator MIT patterns, VideoLingo Apache-2.0 chunking idea) — no AGPL/unknown-license code copied.

- **Local dub stack (researched):** [docs/s2st-cpu-stack.md](docs/s2st-cpu-stack.md) — faster-whisper + NLLB-600M + Kokoro for UK/RU→EN on weak CPUs.

- **Local S2S scaffold (B16):** Video tab → Run local S2S (`app/s2st.py`) — mock ASR/MT/TTS until models installed.

## Android (B15)

WebView shell lives in [`android/`](android/README.md). Open in Android Studio; points at `http://10.0.2.2:8765` (emulator) or your PC LAN IP.

- **Burn-in (B17):** Video tab → Burn EN subs (ffmpeg libass).
- **Android (B15):** WebView shell in [`android/`](android/README.md).
