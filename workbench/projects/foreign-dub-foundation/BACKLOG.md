# Backlog — features not on the shipping UI

**Owner rule (2026-11-30):** “Queued” means **keep for later**, not ship tabs now.  
**On UI today:** Subtitles · Video (play-to-verify + align offset).  
**Status legend:** `hidden` = module/API exists, tab removed · `stub` = UI only · `none` = not started · `gated` = waits on M0 Google research.

---

## A. Product features (app)

| ID | Feature | Status | Depends on | Notes |
|---|---|---|---|---|
| **B1** | Batch folder — many SRT/VTT, cache/resume, downloads | **hidden** (`app/batch.py`, `/api/batch`) | M0 for real provider | Re-enable is mostly one tab; mock works now |
| **B2** | Listen/live from local file — progressive English | **hidden** (`app/live.py`, `/api/live*`) | **M0** Live Translate for real S2S | Mock stream works; mic later |
| **B3** | Listen — Windows system audio loopback | **none** | B2 + M0 + hardware | Avoid self-capture feedback loop |
| **B4** | Batch dub (P3) — TTS English track, keep original | **stub** | M0 ASR+TTS | No voice clone |
| **B5** | Full CapCut-style multi-track timeline | **none** | after align proves useful | Offset + play-to-verify is the stand-in |
| **B6** | Glossary / names consistency | **none** | M1 polish | |
| **B7** | Bilingual review polish (diff view) | partial | — | Cell edit exists |
| **B8** | Real Gemini quality (low/medium/high/xhigh) | **gated** | **M0** | Stub until quotas verified |
| **B9** | Cloud Translation NMT fallback | **none** | **M0** | ~500k chars/mo secondary — verify |
| **B10** | Video → real ASR | **gated** (mock ASR) | **M0** | Swap `MockAsrProvider` |
| **B11** | True speech-to-speech Live Translate | **gated** | **M0** | Verify preview model id |
| **B12** | Native Qt shell (`run.py` + windeployqt) | optional | M0 go | Web/exe already ships |
| **B13** | Windowed exe / pywebview (no browser chrome) | **none** | product choice | |
| **B14** | Tray / single-instance / autostart | **none** | polish | |
| **B15** | Android client | **none** | M5 after Windows stable | |
| **B16** | Local Whisper + Kokoro (no Google) | **none** | cost/privacy need | |
| **B17** | Burn English subs into video (ffmpeg) | **none** | ffmpeg on target | |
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
| **P-7** | 1 GiB stream + play-to-verify | **done** |
| **P-8** | Align offset CapCut-lite | **done** (global shift only) |

## C. Research (blocks many features)

| ID | Item | Status |
|---|---|---|
| **M0** | Model IDs, quotas, data terms, Live/ASR/TTS demos | **open** — `docs/feasibility.md` |
| **M0b** | ffmpeg on your PC for non-wav process | **your environment** |

## Suggested un-queue order

1. **M0** (unlocks B8–B11)  
2. **B1 Batch** re-enable  
3. **B10 real ASR**  
4. **B2 + B11 Listen** (file first)  
5. **B4 Dub**  
6. B3 · B5 · B15 · B16  

## Not on the app by design now

Batch · Listen · Dub · full timeline · Android · native Qt · mic live — all **backlog**.  
Python modules for Batch/Listen already exist; re-enable is mostly UI.
