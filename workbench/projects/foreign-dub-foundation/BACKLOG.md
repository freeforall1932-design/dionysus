# Backlog — features not on the shipping UI

**Owner rule (2026-11-30):** “Queued” means **keep for later**, not ship tabs now.  
**On UI today:** Subtitles · Video (play-to-verify + align offset).  
**Status legend:** `hidden` = module/API exists, tab removed · `stub` = UI only · `none` = not started · `gated` = waits on M0 Google research.

---

## A. Product features (app)

| ID | Feature | Status | Depends on | Notes |
|---|---|---|---|---|
| **B1** | Batch folder — many SRT/VTT, cache/resume, downloads | **on UI** (`/api/batch`) | M0 for real provider | Multi-file + download; mock works now |
| **B2** | Listen/live from local file — progressive English | **hidden** (`app/live.py`, `/api/live*`) | **M0** Live Translate for real S2S | Mock stream works; mic later |
| **B3** | Listen — Windows system audio loopback | **none** | B2 + M0 + hardware | Avoid self-capture feedback loop |
| **B4** | Batch dub (P3) — TTS English track, keep original | **stub** | M0 ASR+TTS | No voice clone |
| **B5** | Full CapCut-style multi-track timeline | **none** | after align proves useful | Offset + play-to-verify is the stand-in |
| **B6** | Glossary / names consistency | **on UI** (Settings) | providers use `glossary` | `Name=Form` lines |
| **B7** | Bilingual review polish (diff view) | partial | — | Cell edit exists |
| **B8** | Real Gemini quality (low/medium/high/xhigh) | **wired** (M0 text path) | Settings key | HTTP `generateContent`; **default still mock**; free=public media only |
| **B9** | Cloud Translation NMT fallback | **none** | **M0** | ~500k chars/mo secondary — verify |
| **B10** | Video → real ASR | **gated** (mock ASR) | **M0** | Swap `MockAsrProvider` |
| **B11** | True speech-to-speech Live Translate | **gated** | **M0** | Google claims **voice-preserving** (intonation/pitch/pacing) — **not** exact clone; model card: voice can shift. Virtual mic (Voicemod/etc) is **separate** from Live Translate |
| **B12** | Native Qt shell (`run.py` + windeployqt) | optional | M0 go | Web/exe already ships |
| **B13** | Windowed exe — browser **and** native Qt windeployqt path | **in progress** | gifscythe packaging note | Option A Widgets / Option B QWebEngine embed |
| **B14** | Tray / single-instance / autostart | **none** | polish | |
| **B15** | Android client | **WebView scaffold** (`android/`) | Android Studio on PC | Opens `http://10.0.2.2:8765`; ALAD patterns later |
| **B16** | Local S2ST cascade (Yandex-Dub-like files) | **scaffold on UI** (`app/s2st.py`, `/api/s2st`) | whisper/NLLB/Kokoro later | Mock ASR/MT/TTS + EN SRT/WAV; stages pluggable — `docs/s2st-cpu-stack.md` |
| **B17** | Burn English subs into video (ffmpeg) | **on UI** (`burn_subtitles`, `/api/burn`) | ffmpeg+libass on PATH | Video tab → Burn EN subs → `*_burned.mp4` |
| **B18** | Job history UI | partial (disk cache) | — | |

## B. Packaging / delivery

| ID | Item | Status |
|---|---|---|
| **P-1** | CI zip + offline HTML | **done** |
| **P-2** | Windows onefile `.exe` (no Qt) | **done** |
| **P-3** | Real-app folder zip win64 | **done** |
| **P-4** | Tag → draft GitHub Release | **done** (`v0.3.0`) |
| **P-5** | Publish release | **manual** — Releases → Publish |
| **P-6** | Code-sign exe | **none** (needs cert) |
| **P-7** | Audio 1 GiB / video unlimited + play-to-verify + index-only probe | **done** |
| **P-8** | Align offset CapCut-lite | **done** (global shift only) |

## C. Research (blocks many features)

| ID | Item | Status |
|---|---|---|
| **M0** | Model IDs, quotas, data terms | **open — 15 min path** in `docs/m0-runbook.md`; the subtitle HTTP adapter existing does not close this research |
| **M0b** | ffmpeg on PC **+ sandbox** | **sandbox: static via npm/pypi installed to `.local/bin`**; PC: winget install ffmpeg |

## Un-queue order — easiest → hardest

| # | Item | Why this difficulty |
|---|---|---|
| 1 | **B1 Batch re-enable** | Code/tests already exist; UI tab only |
| 2 | **B7 bilingual polish** / **B18 job history** | UI over existing cache |
| 3 | **B6 Glossary** | Prompt + settings JSON |
| 4 | **B17 Burn-in subs** | One ffmpeg command once SRT trusted |
| 5 | **M0 research** (do early — validates provider terms and models) | Docs + small paid/free tests, no UI |
| 6 | **B8 Real Gemini translate** | Subtitle adapter exists behind explicit key/provider selection; verify live quality and credentials |
| 7 | **B10 Real ASR** | Swap mock; need word timestamps for timing |
| 8 | **B9 Cloud NMT fallback** | Second provider adapter |
| 9 | **B2 Listen file (real Live Translate)** | Streaming + lag UX after M0 |
| 10 | **B11 Speech-to-speech polish** | Reconnect, quotas, audio out |
| 11 | **B4 Dub (TTS + fit)** | Duration fitting, mix, overruns |
| 12 | **B3 System audio capture** | Windows loopback + feedback tests |
| 13 | **B5 Full timeline editor** | Hardest UI |
| 14 | **B16 Local Whisper/Kokoro** | Models, RAM, speed on your PC |
| 15 | **B15 Android** | Separate platform |
| — | B12–B14 packaging polish | After product works |

**Queue without loading 1–4 GB files:** index-only path = `POST /api/media/index` (ffprobe metadata). Process path streams upload to disk, strips audio, optional low-res preview proxy — never decodes full video into RAM for the index.

## Timing & dub answers (owner questions)

### Will subtitles be timing-precise when generated?

| Path | Timing precision |
|---|---|
| **Translate existing SRT/VTT** | **Exact** — app owns IDs/timestamps; model never rewrites them (enforced in code). |
| **Video → ASR (current mock)** | **Not real** — synthetic cues for pipeline tests only. |
| **Video → ASR (after M0)** | **As precise as Google word timestamps** — use word-level timing, not arrival time of text. Global drift → Align offset. |
| **Live Listen** | Interpreter lags seconds; **not** export-grade timestamps without a separate alignment test. |

### Do we need to adjust generated audio for dubbing?

**Yes — assume you must fit TTS audio to each cue window** (speed/stretch, regenerate shorter, or flag overrun). Skipping fit means English track drifts off lips/sync. MVP rules already in PLAN: don’t truncate words; flag overruns; keep original track. **Not implemented yet** (B4 backlog).

### File size rules (updated)

- **Audio:** max **1 GiB**  
- **Video:** **no size cap** — streamed to disk; **index only** for queue/metadata; strip audio to work; optional **preview proxy** (low-res) for watching while we work on audio/subtitles.

## Not on the app by design now

Batch · Listen · Dub · full timeline · Android · native Qt · mic live — all **backlog**.  
Python modules for Batch/Listen already exist; re-enable is mostly UI.


## Assistant feasibility (owner ask)

| Need | Feasible? | How |
|---|---|---|
| Button/chat to re-run API on bad audio/subs | **Yes** | `retry video` / `retranslate` commands |
| Fix wrong language / off timing by typing | **Yes** | `revise …`, `shift ±s`, Align offset |
| Ask for revised dub/sub version | **Yes** (text revise now; TTS re-dub = B4) | `revise all` |
| Free chat controlling features | **Yes, allowlisted only** | parse commands; no shell/exec |
| Real LLM answers in chat | **Separate pending provider path** | default is deterministic, non-mutating mock |

Safety: assistant may only mutate cues/settings via known verbs — it cannot run arbitrary code.


## Owner decisions (2026-11-30)

| Item | Decision |
|---|---|
| **B15 Android** | **Now** — start scaffold |
| **B16 local STT/TTS** | Prefer **small** models — Whisper small/base.en + Kokoro-82M (see research) |
| **B5 timeline** | Later |
| **B13 real Qt exe** | Do it — browser path **and** native windeployqt (gifscythe note) |
| **B11/B2 voice** | Owner has prior voice-changer / virtual-mic experience — fine for Listen experiments later |
| **M0 length** | **15 min** path only (not 1–2 h) |
| **Privacy** | Sign-off = accept pricing-page free-tier improve-products rule for **public/YouTube** media only |

**Review fixes (PR #7 follow-up):** `GET /api/download` (MEDIA_ROOT only); path sandbox on burn/s2st; assistant `retry video` uses last media job.
