# Foreign → English Subtitles & Dubbing — Foundation Plan

**Status:** foundation + P1 GUI prototype; the Gemini subtitle provider is implemented, but live-service verification and M0 research remain open

**Date checked:** 2026-12-27

**Current implementation note:** the `gemini` subtitle provider makes an HTTP `generateContent` request when configured with an API key. Offline tests use an injected transport; no live Google request was made. Mock remains the default, and free-form chat, ASR, and speech-to-speech are not thereby enabled. The phase gates below describe the original research plan, not a claim that their live demos have passed.

**Target first platform:** Windows  
**Later platform:** Android (after Windows core is useful)  
**Owner of execution:** a GitHub coding/research agent  
**This repo role:** foundation docs, decision records, and `prototype/` shell under `workbench/projects/foreign-dub-foundation/`

---

## 1. Bottom line

**Feasible as a personal Windows app without training a neural network.**

It is three related products, not one “translate video” switch:

| Product | What it does | Neural path | Difficulty |
|---|---|---|---|
| **P1 — Subtitle Studio** | Translate SRT/VTT into natural English; later, local video → English subs | Text model (Gemini / Cloud Translation) | High feasibility |
| **P2 — Live Interpreter** | Stream foreign speech in → English speech out | Google Live Translate speech-to-speech | Medium; preview API |
| **P3 — Batch Dub** | Saved video → generic-voice English track on a timeline | ASR + translate + TTS + mix | Medium; do after P1 |

**Why YouTube may not show English audio:** the video simply may not have a published English audio track under Settings → Audio. Setting your preferred language does not create a missing dub. This app must translate accessible audio itself; it must not depend on YouTube.

**“Hydrogen at xhigh”:** treat any coding-model / reasoning-level choice as **agent tooling only**. Do not ship an app that depends on a coding model. Runtime translation should use documented provider APIs behind replaceable interfaces. If a text model exposes a quality/thinking level, expose it as an optional quality setting and measure quality vs latency; default to the cheapest setting that passes review.

---

## 2. Feasibility matrix

| Feature | Feasibility | v1 definition of done |
|---|---|---|
| Translate SRT/VTT → natural English | **High** | Preserve cue count, order, IDs, timestamps; bilingual preview/edit; export `*_en.srt` / `*_en.vtt` |
| Local video without subs → English subs | **High/medium** | Extract audio, transcribe with timestamps, translate, export; never modify the original |
| Live near-English voice-over from a local file | **Medium** | Stream audio through Live Translate; show lag; optional transcript |
| Live from Windows system audio | **Medium** | After P2 works; WASAPI loopback / process filter; no self-capture feedback |
| Exported generic-voice English dub | **Medium** | Segment TTS, fit to timeline, keep original track available |
| Match original speaker voice + lip-sync | **Hard / defer** | Out of MVP. Voice cloning and lip-sync are separate research problems. |
| Universal capture of protected streaming apps | **Out of scope** | No DRM bypass, no undocumented scraping |
| Android other-app playback capture | **Not guaranteed** | Permission + source-app policy; research later |

### P2 vs P3 (do not conflate)

- **P2 Live Interpreter:** Google documents speech-to-speech translation (e.g. `gemini-3.5-live-translate-preview` via Gemini Live API). This is the answer to “change the audio to English like YouTube live.” It is a streaming interpreter, typically a few seconds behind, **not** a perfectly synchronized studio dub.
- **P3 Batch Dub:** for a saved file you control the timeline. Pipeline: audio → speech recognition → natural English translation → English TTS → fit segments → mix. Use one generic voice first. Keep original audio available (optionally quieter under English). Clean dialogue-only separation (music/SFX preserved) is a separate harder task — not MVP.

---

## 3. Google provider map (verify on your project before promising $0)

All quotas, model IDs, and free/paid terms **must be re-checked on the user’s own Google project** during the research spike. Free tier ≠ unlimited; preview ≠ production.

| Need | Candidate | Notes to verify |
|---|---|---|
| Contextual subtitle translation | Gemini text (e.g. Flash / Flash-Lite class) | Naturalness; free-tier data-use terms; send neighboring cues together; never ask the model to rewrite IDs/timestamps |
| Conventional text fallback | Cloud Translation Basic/Advanced NMT | Recurring free character allowance (commonly documented ~500k/month — confirm); billing often required |
| Transcribe local video/audio | Gemini Transcribe (or equivalent Google ASR) | Language ID, speaker labels, word timestamps; file size limits |
| Dub voice | Cloud Text-to-Speech Standard (and/or Gemini TTS if suitable) | Free character allowance (commonly documented in the millions/month — confirm); billing for overage |
| Live speech→speech | Gemini Live Translate preview | Model id, 16 kHz mono PCM in / 24 kHz mono PCM out / ~100 ms chunks (confirm); 70+ langs; **preview**; any dedicated preview pricing; free-tier content may be used to improve products |
| Offline subtitle translate (Android later) | ML Kit on-device translation | Casual/simple quality — test before relying on it |

**Privacy rule (non-negotiable):** Gemini free-tier content is commonly documented as used to improve products; paid tier as not used. Disclose before any upload. Do not send confidential media on free tier without consent. Never commit API keys.

**Default rule when providers disagree:** prefer the provider that preserves meaning and names correctly in bilingual review; if both pass, prefer the cheaper/free-quota path. Keep the loser as a configured fallback, not a silent switch.

---

## 4. Recommended architecture

Windows first. Prototype stack to **validate, not lock in:** Python + official Google GenAI SDK + PySide6 + FFmpeg. Keep UI and providers replaceable if research finds a better fit.

### Core interfaces (from Output A — keep these)

- `SubtitleParser` / `SubtitleWriter` (SRT, VTT)
- `TranscriptionProvider`
- `TranslationProvider`
- `SpeechSynthesisProvider`
- `LiveTranslationProvider`
- `AudioSource` / `AudioSink`

### Cue model (application-controlled)

```text
Cue {
  id: stable_id
  start: timestamp
  end: timestamp
  source_text: string
  translated_text: string | null
  speaker_id: optional
}
```

Rules:
- Never send timestamps/cue IDs to a model as things to regenerate.
- Translate **groups of adjacent cues** with surrounding context.
- Optional glossary for names, places, recurring terms.
- Detect missing / duplicated / reordered cues.
- Warn when English is too long for display duration.
- Cache completed work; resume interrupted jobs.
- Validate model JSON/text against expected cue IDs before accept.

### Pipelines

```text
P1 Subtitles
  SRT/VTT → parse → translate batches with context → validate →
  bilingual preview/edit → export *_en.srt|vtt

P1b Local video → subs
  video → extract audio → transcribe+timestamps → translate →
  export English subtitles (original file untouched)

P2 Live Interpreter
  local file first → resample → Live Translate → English playback +
  optional transcript → later: Windows loopback/process capture

P3 Batch dub
  (subs or ASR) → translate per utterance → TTS per segment →
  fit timeline → mix/export English track (original kept)
```

### Windows capture notes (P2 phase 2)

- Prefer process-tree include/exclude (e.g. Windows ApplicationLoopback-style capture) over raw loopback when possible.
- **Critical test:** do not capture the app’s own English playback and re-translate it (feedback loop).
- Loopback captures an output mix; routing and source volume need explicit tests.
- Android playback capture requires permission and can be blocked by the source app — not a universal promise.

---

## 5. Phased plan with go/no-go

### M0 — Research spike (first PR; no full GUI)

Create docs only:

- `docs/feasibility.md` — documented / tested / failed / untested
- `docs/architecture.md`
- `docs/google-cost-privacy.md`
- `docs/decisions/0001-windows-first.md`
- optional `docs/decisions/0002-live-translate-not-batch-for-live.md`

Tasks:
1. Verify current model IDs, quotas, billing requirements, language lists, file limits, preview status, auth method on the **user’s own project**.
2. Translate a small non-sensitive subtitle sample; try quality settings if exposed; record naturalness vs latency.
3. Stream a short foreign-language **local audio file** through Live Translate; record time-to-first-English-audio, typical/worst lag, omissions/inventions, pause/music/overlap behavior.
4. Test intended source languages, not only an English mic demo.
5. Spike Windows capture **separately** from translation.
6. Review licenses before adopting deps.
7. Record free-tier data-use implications.

**Go/no-go gate:** do not build the full GUI until (a) subtitle translation has a reproducible bilingual demo and (b) Live Translate has a reproducible local-file demo — or a written decision to ship P1 only.

### M1 — Subtitle translation engine (CLI first)

Import SRT/VTT → contextual batch translate → validate → export. Cache/resume. Quota errors must not lose completed work.

**Acceptance:**
- No missing/duplicated cues; timestamps unchanged by default.
- Bilingual review of representative dialogue (names, idioms, negation, technical terms).
- Overrun warnings for long English lines.
- Re-running a completed job hits cache.
- Unit tests use mocked providers; normal CI needs no API key.

### M2 — Live speech-to-speech prototype

Local-file streaming → English audio + optional transcript. Stop/cancel/reconnect. Bounded queues. Clear connection/quota status.

**Measure, do not assume:** time to first English audio; typical and worst lag; whether lag grows; omissions; pause/music/overlap; reconnect loss/repeat. Do not present transcript arrival times as accurate source subtitle timestamps without testing alignment.

### M3 — Small Windows app

Two tabs only:

1. **Subtitles** — open, quality setting, translate, preview/edit, export  
2. **Listen** — local file (then tested capture), output device, start/stop, status  

**Acceptance:** no self-capture feedback; clear silence/device/disconnect errors; no silent paid fallback; real Windows machine test report. CI mocks are not a substitute for real capture/playback tests.

### M4 — Batch dub (optional, after P1/M2 useful)

Prefer supplied subtitles when present; let user edit English before synthesis; shorten carefully when speech will not fit; flag overruns instead of truncating words; English-only or voice-over mix; original track preserved. Dialogue/background separation = separate enhancement.

### M5 — Android feasibility branch

Only after Windows engine is stable: local user-selected media first; prototype playback capture on a physical device; document which apps allow capture; foreground/background, headphones, interruptions, battery. Share fixtures/schemas with Windows; do not assume capture code transfers.

### Optional local path (cost/privacy fallback)

```text
multilingual Whisper → English text → local neural TTS (e.g. Kokoro-class)
```

Whisper translates to English **text**, not spoken English; turbo/small models are not the translation choice — pick a multilingual model. Investigate `ggml-org/whisper.cpp` for deployability. Benchmark on real hardware. Do not promise local real-time in v1.

---

## 6. Repo layout for the GitHub agent

```text
workbench/projects/foreign-dub-foundation/
  PLAN.md  VERDICT.md  RELATED_PROJECTS.md
  docs/
    feasibility.md              # M0 fill-in
    architecture.md
    google-cost-privacy.md
    decisions/
      0001-windows-first.md
      0002-live-translate-not-batch-for-live.md
    ISSUE_m0_research_spike.md  # paste into execution repo
    ISSUE_m1_subtitle_translator.md
  prototype/                    # P1 shell: web UI (Qt substitute) + optional PySide6
    app/  tests/  samples/  run.py
scripts/                        # future: spike_translate_subtitles.py
                                #         spike_live_translate_file.py
.env.example                    # in execution repo only; keys never committed
```

### Copy/paste agent brief (short form)

```text
# Project: Windows-first subtitle translator + near-live English interpreter

Build a local-first Windows app that translates foreign subtitles into natural
English and investigates near-live foreign-audio-to-English speech using
official Google APIs. Android is a later phase.

Treat the selected coding model (e.g. Gemini Hydrogen at xhigh) as agent
tooling only. Do not ship a dependency on that coding model. Use documented
runtime APIs behind replaceable providers.

## First PR: research spike + proof (no full app)
- docs/feasibility.md (documented / tested / failed / untested; date checked)
- docs/architecture.md
- docs/google-cost-privacy.md
- docs/decisions/0001-windows-first.md
- Small non-sensitive tests: subtitle translation + Live Translate on a local file
- Record quotas, auth, file limits, preview status, privacy terms, latency, errors

## Go/no-go
No full GUI until subtitle translation and local-file speech translation both
have reproducible demos (or a written decision to ship subtitles-only).

## Implementation order
1. SRT/VTT translator (CLI)
2. Local video → English subtitles
3. Live Interpreter from local file, then Windows capture
4. Generic-voice batch dub
5. Android evaluation

## Interfaces
SubtitleParser/Writer, TranscriptionProvider, TranslationProvider,
SpeechSynthesisProvider, LiveTranslationProvider, AudioSource/AudioSink.
Cues: id, start, end, source_text, translated_text, speaker_id?
Never ask a model to rewrite timestamps or cue IDs.

## MVP acceptance
- SRT/VTT translation preserves cue count, order, IDs, timestamps
- User can review/edit English before export
- Local video input produces English subs without modifying the original
- Dub (if built): generic voice, original track kept
- API errors, rate limits, missing credentials, network failures shown clearly
- Tests mocked; normal tests need no API key

## Guardrails
- No YouTube downloader, scraping, or DRM circumvention
- User-provided local files or permitted capture only
- Never commit API keys or real media samples; .env.example only
- Consent before sending audio/text to a cloud provider
- No voice cloning or lip-sync in MVP
- One milestone per pull request
- Disclose AI-generated audio (e.g. SynthID-class watermarks if present)
```

---

## 7. Guardrails (non-negotiable)

1. Bring-your-own key; never embed shared secrets in repo or app package.
2. Documented APIs only — no scraped Google Translate web endpoints.
3. Local media and permitted capture only; no DRM bypass.
4. Model IDs, thinking/quality settings, and providers stay configurable.
5. Clear consent + privacy disclosure before cloud upload.
6. No silent paid fallback when free quota ends — stop or ask.
7. No voice cloning / lip-sync in MVP.
8. One milestone per PR; mark untested items explicitly when credentials/hardware are missing.

---

## 8. Open questions for M0 (agent must answer with evidence)

1. Exact Live Translate model ID, free vs paid status, and any preview pricing on this project?
2. Does free-tier Live Translate accept non-English → English as intended source languages?
3. Gemini text vs Cloud Translation: which is more natural for dialogue on a side-by-side sample?
4. Transcription: which Google option gives usable word timestamps for local files under free quota?
5. TTS free allowance and whether billing must be enabled for the intended dub volume?
6. Windows: can process-filtered loopback avoid capturing the app’s own English output?
7. Is lag stable over a 10–15 minute local recording, or does it grow?
8. licenses for FFmpeg build flags, PySide6, Whisper, Kokoro, and any example code copied from Google samples?

---

## 9. Source comparison used for this foundation

- **Output A:** better ticket skeleton, interfaces, MVP criteria; weaker on Live Translate as the live answer and on research gating.
- **Output B:** better feasibility/research plan, Live Translate pipeline, go/no-go, measurement list, local fallback; weaker as a single paste-ready issue.

**Combined choice:** ship B’s plan + A’s interfaces/acceptance criteria + M0 repo layout above.

External claims (model IDs, quotas, pricing, privacy terms) are **documentation-based and untested on this account** until M0 completes.

---

## 10. Related open-source projects & GUI choice

Full survey: [`RELATED_PROJECTS.md`](RELATED_PROJECTS.md).

| Decision | Choice |
|---|---|
| Closest prior art | **skychenqianhang-hub/Subtitle-translator** (MIT, Python, PySide6, Windows) — two modes, local keys, cue table |
| Other heavyweights | VideoLingo (Apache-2.0, Streamlit), SmartSub (MIT, Electron), YouDub (Apache-2.0), SoniTranslate (Apache-2.0, Gradio) |
| Fork a full app? | **No** — wrong stack / scope / license mix |
| Copy AGPL or unknown-license code? | **No** (dubbie AGPL; dub-studio NOASSERTION) |
| GUI approach | **Write our own simple PySide6 GUI** under `prototype/`, patterns credited to SubTranslator + VideoLingo chunking idea |
| Prototype status | P1 Subtitles tab works with **mock** by default and has an implemented Gemini subtitle provider (API key required; live verification pending); free-form chat and Listen/Dub remain separate/mock or placeholders |

### Prototype entry

```bash
cd workbench/projects/foreign-dub-foundation/prototype
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py
python -m unittest discover -s tests -v   # 80 tests in the 2026-12-27 run; no key/Qt needed for core
```

**Sandbox note:** core tests pass headless. Full Qt window needs desktop libs (`libGL` etc.) — verified compile + dependency install here; interactive window must be opened on a normal Windows/Linux desktop.

### Next action after this foundation

Complete the **M0 research spike** (verify Google model IDs, quotas, and privacy terms), then run a real-key, non-sensitive subtitle demo through the existing provider. Keep Live Translate and free-form chat as separate verification items; mocked tests do not close them.
