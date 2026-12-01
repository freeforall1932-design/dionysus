# Local STT/TTS + Google S2S voice (research 2026-11-30)

## B16 — smaller Whisper / Kokoro (recommended)

| Pick | Size | RAM | License | Notes |
|---|---|---|---|---|
| **Whisper `base.en`** | ~142 MB | ~1 GB | MIT | Fast drafts, EN-only |
| **Whisper `small` / `small.en`** | ~466 MB | ~2 GB | MIT | **Sweet spot** ~3.4% WER EN; use for subs |
| distil-large-v3 | ~1.5 GB | ~4 GB | MIT | Near large accuracy, 6× faster — optional |
| **Kokoro-82M** | **~80–350 MB** ONNX | ~2–3 GB or CPU | **Apache-2.0** | **Best small TTS**; 54 voices EN-first; **no clone** |
| Piper | &lt;1 GB | CPU | GPL-3 | Edge/CPU alternative |
| Kitten TTS | 25–79 MB | CPU | Apache | Smallest, lower quality |

**Implement order:** Whisper **small.en** for video→SRT (B16/B10 offline path) → Kokoro for dub (B4) when Google TTS gated.

Engines: **whisper.cpp** (no Python, ggml) or **faster-whisper** (CTranslate2, 4× faster on GPU).

## Google speech-to-speech — same voice?

**Gemini 3.5 Live Translate** (public preview, Gemini Live API):

- **Goal:** keep speaker’s **intonation, pacing, pitch** (voice-*preserving*), streaming while you speak — **not** a generic robot voice.
- **Not guaranteed exact clone** — model card: voice replication may be inconsistent (shift after long pauses, multi-speaker issues).
- Output watermarked **SynthID**.
- Audio: **16 kHz PCM in → 24 kHz PCM out**, ~100 ms chunks; auto source-language detect; 70+ languages.

**vs your old voice-changer + virtual mic:** that path **replaces** your mic device with effects for apps. Live Translate is **different**: model outputs translated speech in a voice that *approximates* yours. Virtual mic is still useful to **route** that output into Discord/OBS/etc.

Refs: [ai.google.dev pricing](https://ai.google.dev/gemini-api/docs/pricing) · Live API model `gemini-3.5-live-translate-preview` (verify on ai.google.dev) · community OBS plugin pattern `weisunglee/obs-live-translate`.

## B13 — native Qt exe (your other-repo link)

Found: **`gifscythe` → `docs/notes/QT_WINDEPLOYQT_DESKTOP_PACKAGING.md`**  
(branch `arena/156d9f88-gifscythe`)

- **Option A:** Qt Widgets/CMake + `windeployqt --release` (true native window)
- **Option B:** keep HTML/JS in **QWebEngineView** + windeployqt (bigger ~100 MB+)
- Sidecars (**ffmpeg**) must be copied by the package script — windeployqt only bundles Qt DLLs
- CI: `jurplel/install-qt-action` on `windows-latest`

## ffmpeg in this sandbox

- apt/debian mirrors blocked → used **npm** static binaries → `~/.local/bin/ffmpeg` + `ffprobe`
- **Your PC:** `winget install ffmpeg` (you already have it)

---

**UK/RU → EN speech-to-speech on weak CPU/iGPU:** see [s2st-cpu-stack.md](s2st-cpu-stack.md).
