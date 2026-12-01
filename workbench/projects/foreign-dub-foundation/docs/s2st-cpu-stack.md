# Small accurate S2ST for **ukr/rus → eng** on **CPU / iGPU / old GPU**

**Date:** 2026-11-30 · **Owner goal:** Yandex-Dub-like **file** dub (not live-first); live optional later.  
**Target languages:** Ukrainian + Russian **→ English speech**.

---

## Verdict (what to build)

| Rank | Stack | Size on disk (approx) | RAM (CPU) | License | Fits weak HW? |
|---|---|---|---|---|---|
| **1 — ship first** | **faster-whisper `small`/`medium` → NLLB-200-distilled-600M (int8 CT2) → Kokoro-82M** | ~0.5 + **0.6** + ~0.3 GB | **~2–4 GB** total staged | MIT · **CC-BY-NC** · Apache | **Yes** — load stages one at a time |
| **1b — commercial-safe MT** | same, but **MADLAD-400-3B int8 CT2** (or Gemini free) instead of NLLB | +~3 GB | ~4–6 GB | **Apache-2.0** | Yes on 8 GB CPU; slower than NLLB-600M |
| **2 — one model** | SeamlessM4T v2 **medium** (~1.2B) S2ST | ~5–10 GB | 8–12+ GB | **CC-BY-NC 4.0** | **Marginal** on CPU/iGPU; slow; **non-commercial** |
| **Avoid as default** | SeamlessM4T v2 **large** (2.3B) | ~10 GB | **~12 GB** float32 CPU | CC-BY-NC | Not for weak machines |
| **Real-time later** | SeamlessStreaming / Kyutai Hibiki | large | GPU-class | often NC / conditions | **Not** first target |

**Do not expect Whisper or Kokoro alone to do S2S** — they are ASR and TTS components.

**Yandex-Dub-like = offline cascade** over a file: chunk → ASR → MT → TTS → align to timeline. Same code path can later stream chunks for near-real-time (1–3 s lag).

---

## Recommended pipeline (weak hardware)

```
audio file
  → ffmpeg split / VAD (10–30 s or sentence)
  → faster-whisper  [uk / ru detected]
  → NLLB-200-distilled-600M int8 (or MADLAD-3B / Gemini)  → English text
  → Kokoro-82M (EN voice)  → English WAV per segment
  → ffmpeg concat + align to original timing (strict | natural modes)
  → optional: export EN SRT for the Subtitles tab
```

### Stage picks (small **and** accurate for ukr/rus)

| Stage | Default (weak PC) | Step up | Notes |
|---|---|---|---|
| **ASR** | `faster-whisper` **`small`** (~466 MB, ~2 GB RAM) | **`medium`** / **`large-v3-turbo`** if RAM allows | **Ukrainian is harder** — use **medium+** for UK; Russian OK on small + fine-tune |
| **ASR fine-tune (optional)** | `DarlingCat/whisper-small-ru-100h` | — | RU WER ~**9.4%** vs stock small ~22% (self-reported) |
| **ASR fine-tune (optional)** | `Yehor/whisper-small-ukrainian` | — | UK WER ~**27%** vs stock ~31% — still weak; **prefer multilingual medium/large for UK** |
| **MT** | **NLLB-200-distilled-600M int8 CT2** (~**600 MB**, ~0.6 GB) | MADLAD-400-3B int8 (~3 GB) · Gemini free · Cloud NMT | **NLLB = CC-BY-NC** (personal/non-commercial OK; paid product → use MADLAD Apache or Google) |
| **TTS (EN out)** | **Kokoro-82M** Apache, CPU 3–5× RT | Piper (CPU, EN excellent) · Edge-TTS (online) | Output is **English only** — UK/RU TTS not needed for this direction |
| **Align** | ffmpeg atempo / pad | — | Same as our B4 fit rules (flag overruns) |

### Why not Seamless as the product default

- **License:** SeamlessM4T v2 weights **CC BY-NC 4.0** → fine for hobby, **not** for a commercial app without a deal.
- **Size:** large ≈ **12 GB RAM** CPU float32 (API notes); medium still heavy for iGPU/old 8 GB cards.
- **Speed:** real-time needs strong GPU; CPU “works but is slow”.
- **Quality:** good uk/ru→en coverage, but **cascade wins on inspectable subs + glossary + edit** (our product needs text mid-pipeline anyway).

Benchmark later on 10 real clips if you want; **do not block v1** on it.

---

## Hardware tiers

| Your machine | Suggested config |
|---|---|
| **8 GB RAM, no dGPU / old iGPU** | whisper **small** (RU) / **medium** (UK) · NLLB-600M int8 · Kokoro · load **one model at a time** |
| **16 GB + any GPU** | whisper **medium** or **turbo** · NLLB-600M · Kokoro · optional Seamless medium **offline experiment only** |
| **24 GB+ GPU** | large-v3-turbo ASR · NLLB-600M or MADLAD-3B · Kokoro · optional Seamless v2 medium |

**Disk budget v1:** ~1.5–4 GB models (no Seamless).  
**iGPU:** CTranslate2 **NVIDIA path is CUDA-only**; AMD/Intel iGPU → **CPU int8** (still OK for 600M MT). Whisper.cpp / faster-whisper CPU is fine for offline files.

---

## Real-time (optional phase)

1. VAD utterance boundaries  
2. Stream ASR (faster-whisper or streaming model)  
3. Sentence/clause MT (NLLB) — **don’t translate mid-word order** (uk/ru → en word order differs)  
4. Kokoro per sentence  
5. Target **1–3 s** delay; quality > word-perfect lag  

Google path stays: **Gemini Live Translate** after M0 (voice-preserving, not clone) for *live*; local cascade for *files* and privacy.

---

## Alternatives considered (fit = CPU/old GPU)

| Option | Verdict for weak HW |
|---|---|
| **Kokoro alone** | TTS only — no translate |
| **Whisper alone** | ASR only |
| **SeamlessM4T v2** | Too big / NC / slow on CPU — experiment only |
| **SeamlessStreaming / Hibiki** | Real-time, often large + license conditions — later |
| **PolyTalk** | AGPL — **no code copy** (Whisper+Piper pattern only) |
| **MeloTTS / KittenTTS** | Tiny TTS extras; Kokoro still default EN |
| **Vosk small** | Tiny RU ASR if even whisper small is too heavy |

---

## Implementation notes for *this* repo

- New optional module later: `app/s2st.py` (file path), **not** on the shipping UI until M0/local toggle exists.
- Reuse: cue integrity, overrun rules, `ffmpeg` on PATH (sandbox + your PC), Batch cache.
- License flags in Settings: `local_cascade` vs `gemini` (free-tier improve-products) vs `mock`.
- **Do not** add NLLB weights to git; document download URLs only.

### Citations (primary)

- NLLB-600M int8 ~600 MB / CT2 — community CT2 builds (e.g. Tushe/nllb-200-600M-ct2-int8)  
- MADLAD-400-3B Apache + CT2 — Nextcloud-AI / SoybeanMilk CT2 builds  
- Seamless large ~12 GB RAM CPU — axs03/SeamlessM4Tv2-API README  
- Seamless ukr/rus/eng speech support — Meta Seamless papers / model cards  
- Whisper RU fine-tune WER — DarlingCat/whisper-small-ru-100h  
- Whisper UK fine-tune WER — Yehor/whisper-small-ukrainian  
- Kokoro CPU / Apache-2.0 — hexgrad/Kokoro-82M (pip `kokoro-onnx`)  
- faster-whisper MIT — SYSTRAN/faster-whisper  
- licenses: NLLB **CC-BY-NC** · Seamless **CC-BY-NC** · MADLAD **Apache-2.0** · Kokoro **Apache-2.0** · Piper MIT/GPL voice-dependent  

---

## Bottom line

**For a Yandex-Dub-style app on a weak PC, UK/RU → EN:**

> **faster-whisper (small RU / medium UK) + NLLB-200-600M int8 (or MADLAD-3B if commercial) + Kokoro-82M**, chunked offline, optional VAD for later near-real-time.

Seamless is the “one model” academic answer — **wrong default** for CPU/iGPU and **non-commercial**.
