# Feasibility report (M0 research spike)

> **Execution checklist:** [m0-runbook.md](m0-runbook.md) — ordered steps, pass criteria, go/no-go.

**Date checked:** _fill when spike runs_  
**Account / project:** _fill_  
**Status legend:**

| Tag | Meaning |
|---|---|
| **Documented** | Seen in official Google/Microsoft/Android docs |
| **Tested** | Reproduced on this account/hardware with evidence |
| **Failed** | Tried and did not work |
| **Untested** | Not yet run (needs credentials, hardware, or time) |

> Until the spike completes, treat everything in [PLAN.md](../PLAN.md) §3 as **Documented (secondary sources) / Untested**.
>
> **Short path:** [m0-runbook.md](m0-runbook.md) (~15 min). **Privacy row:** [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) → Free Tier → “Used to improve our products: Yes”.

---

## 1. Subtitle text translation

| Item | Status | Evidence |
|---|---|---|
| Model id for natural dialogue (Gemini text class) | Untested | PLAN candidates only |
| Free-tier availability on this project | Untested | |
| Free-tier data-use terms (improve products?) | **Documented on [pricing](https://ai.google.dev/gemini-api/docs/pricing)** / Untested on account | Free=Yes improve; Paid=No. Owner: public/YouTube only on free |
| Quality: medium vs high vs xhigh on sample cues | Untested | Use `prototype/samples/demo_fr.srt` |
| Cloud Translation free character allowance | Documented (~500k/mo secondary) / Untested | Confirm on Cloud pricing page |
| Neighboring-cue context improves names/idioms | Hypothesis | A/B on same file |

**Sample protocol:**
1. Load `prototype/samples/demo_fr.srt` (and one real non-sensitive file).
2. Translate with mock (baseline UI), then real provider.
3. Bilingual review: names, negation, idioms, register.
4. Record latency, errors, characters used.

---

## 2. Live speech-to-speech (P2)

| Item | Status | Evidence |
|---|---|---|
| Model id (e.g. `gemini-3.5-live-translate-preview`) | Documented (secondary) / Untested | Verify on ai.google.dev |
| Free vs paid / preview pricing | Untested | |
| 16 kHz PCM in / 24 kHz PCM out / ~100 ms chunks | Documented (secondary) / Untested | |
| Source languages you care about → English | Untested | Not only EN mic demo |
| Local file → English audio works | Untested | Do this before system capture |
| Lag over 10–15 min recording (stable vs growing) | Untested | |
| Pause / music / multi-speaker behavior | Untested | |
| Windows process-filtered loopback without self-echo | Untested | Separate from translation |

**Go/no-go for full GUI:** subtitle demo **and** local-file Live Translate demo, or written decision to ship P1 only.

---

## 3. Transcription (P1b / P3)

| Item | Status | Evidence |
|---|---|---|
| Google ASR option with word timestamps | Untested | Gemini Transcribe class candidate |
| Free-tier + file size limits | Untested | |
| Language ID + speaker labels need? | Untested | Defer speakers if not needed for v1 |

---

## 4. Speech synthesis (P3)

| Item | Status | Evidence |
|---|---|---|
| Cloud TTS free character allowance | Documented (secondary ~4M/mo) / Untested | Confirm; billing often required |
| Segment fit rules (overrun → flag, don’t cut words) | Designed | `PLAN.md` P3 |
| One generic English voice quality | Untested | |

---

## 5. Android (later)

| Item | Status | Evidence |
|---|---|---|
| ML Kit on-device subtitle translate quality | Untested | |
| Playback capture permission + app policy limits | Documented / Untested on device | Not universal |

---

## 6. Stack validation

| Item | Status | Evidence |
|---|---|---|
| Python + PySide6 + FFmpeg on target Windows box | Partial | Prototype compiles; full window needs desktop GL — **Not verifiable in Linux sandbox** |
| Unit tests without API key | **Tested** | `prototype/tests` — 11 OK (2026-11-30) |
| Mock export preserves IDs/timestamps | **Tested** | same |

---

## 7. Cost & privacy snapshot

See `google-cost-privacy.md`. Spike must replace “secondary” with links + access date.

---

## 8. Decision after spike

- [ ] **Go** — build M1 CLI + wire real TranslationProvider  
- [ ] **Go P1 only** — skip live until later  
- [ ] **No-go** — document blockers; stop before GUI investment  

**Owner sign-off:** _______________  **Date:** ________
