# Related projects (researched 2026-11-30)

Goal overlap: foreign → English subtitles, video dubbing, live/near-live translation.
Sources: GitHub search + `gh api` repo metadata. Star counts are approximate at check time.

## Closest matches

| Project | Stars | Stack | License | Overlap with our plan | Gap vs our plan |
|---|---:|---|---|---|---|
| [skychenqianhang-hub/Subtitle-translator](https://github.com/skychenqianhang-hub/Subtitle-translator) | ~144 | **Python + PySide6 + ffmpeg** (Windows) | **MIT** | **Best structural match.** Video→subs, live PC-audio overlay, glossary, own API keys, two-mode main window (Live / Video) | Uses OpenAI/Anthropic ASR+MT, not Gemini Live Translate; no batch TTS dub export as first-class product |
| [Huanshere/VideoLingo](https://github.com/Huanshere/VideoLingo) | ~19.4k | Python + **Streamlit** | Apache-2.0 | Full pipeline: ASR, contextual translate, segment, TTS dub, burn-in | Streamlit web UI not a native Windows app; YouTube download path; heavier than MVP |
| [buxuku/SmartSub](https://github.com/buxuku/SmartSub) | ~6.2k | **TypeScript / Electron** desktop | MIT | Generate / translate / dub / burn subtitles; offline Whisper; cross-platform | Electron stack (not our Python/PySide6 plan); local models vs Google free APIs |
| [liuzhao1225/YouDub-Desktop](https://github.com/liuzhao1225/YouDub-Desktop) | ~5.9k | TypeScript / Next + Python backend | Apache-2.0 | Video localization + dubbing desktop | Split web/desktop stack; voice cloning heavier than MVP |
| [R3gm/SoniTranslate](https://github.com/R3gm/SoniTranslate) | ~1.4k | Python + **Gradio** | Apache-2.0 | Synchronized translation / dubbing UI | Gradio notebook-style; RVC/voice-clone extras |
| [gnehs/subtitle-translator-electron](https://github.com/gnehs/subtitle-translator-electron) | ~1.7k | TypeScript / Electron | MIT | LLM subtitle translate with timing preserved | Electron; no live speech path |
| [rockbenben/subtitle-translator](https://github.com/rockbenben/subtitle-translator) | ~1.2k | TypeScript / web + desktop | MIT | Season batch SRT/ASS/VTT/LRC, 27 LLM providers, timing untouched | Web-oriented; no audio/live |
| [timoncool/dub-studio](https://github.com/timoncool/dub-studio) | ~324 | **Rust / Tauri** Windows offline | **NOASSERTION** — verify before reuse | Offline Windows dubbing studio | Custom/unclear license; local LLM path not Google free APIs |
| [DubbieHQ/dubbie](https://github.com/DubbieHQ/dubbie) | ~210 | TypeScript | **AGPL-3.0** | Cheap cloud dubbing studio | AGPL — avoid copying code into a proprietary/personal app without compliance plan |
| [YaoFANGUK/video-subtitle-translator](https://github.com/YaoFANGUK/video-subtitle-translator) | ~97 | Python | Apache-2.0 | Local deep-learning subtitle translate, no third-party API | Different provider path than Google free tier |
| [viking-man/subtitles_translator](https://github.com/viking-man/subtitles_translator) | ~118 | Python | Apache-2.0 | Whisper + translate + FFmpeg burn | CLI/batch oriented |

## What we borrow vs write ourselves

### Borrow patterns (ideas / small utilities, with credit)

From **SubTranslator (MIT)** — closest neighbor:
- Two top-level modes: **Live** vs **Video/Files**
- Own API keys stored locally; free app, user pays provider
- Simple `SubtitleLine(start, end, source, target)` cue model
- SRT read/write with UTF-8-SIG and bilingual export modes
- Settings gear + page stack main window
- PySide6 + ffmpeg credit line in README

From **VideoLingo (Apache-2.0)**:
- Translate **chunks with neighboring context**, not isolated lines
- Glossary / terminology hook
- Progress + resume mindset for long jobs

From **SmartSub / YouDub**:
- Desktop is the right shell for local media + capture
- Keep ASR / MT / TTS / UI as separate stages

### Do **not** copy

- Any **AGPL** code (dubbie) without a deliberate license strategy
- **dub-studio** until license text is confirmed (NOASSERTION)
- Full Electron/Streamlit apps (wrong stack for our Windows-first plan)
- YouTube downloaders / DRM / scrape paths from any of the above

### Write ourselves

- Provider interfaces targeting **Google free/preview APIs** (Gemini text, Transcribe, Live Translate, Cloud TTS) behind mocks
- P1 Subtitle Studio MVP GUI (this prototype)
- P2 Live Interpreter (after M0 gate) — no mature open-source twin that is *exactly* Gemini Live Translate + Windows loopback + our constraints
- Decision records, feasibility report structure, consent/quota UX

## Recommendation

1. **Do not fork a full competitor** — stacks and scopes diverge fast (Streamlit, Electron, Gradio, AGPL).
2. **Keep SubTranslator as the UI/UX north star** (MIT, Python, PySide6, Windows, two modes).
3. **Implement our own thin prototype** under `prototype/` with mocked providers so M1 can start before Google credentials exist.
4. For production quality later, optionally study (not wholesale copy) Apache-2.0 pipeline ideas from VideoLingo/SoniTranslate for chunking, alignment, and dub mixing.

## License safety note

| License | Use in this personal foundation |
|---|---|
| MIT | OK to copy with attribution |
| Apache-2.0 | OK with NOTICE/attribution |
| AGPL-3.0 | Avoid code copy unless app will be AGPL |
| NOASSERTION / unknown | Do not copy until license file is read |

This prototype’s original code is written fresh for this project; third-party projects are cited as prior art only.

## Hermes + speech-to-speech neighbors (added 2026-11-30)

There is **no single “Hermes”** — several unrelated projects share the name:

| Project | Stars | License | What it is | Fit for us |
|---|---:|---|---|---|
| [CcQunResearch/Hermes](https://github.com/CcQunResearch/Hermes) | research | check repo | **Hermes the Polyglot** (WWW ’26): LLM **interlingual subtitling** — speaker diarization + terms + expressiveness (Qwen2.5-14B). ArXiv:2602.00597 | **Ideas only** (glossary/TI, speaker-aware lines) — trains its own 14B model; not our free-API path |
| [Digueti/Hermes-voice-proxy](https://github.com/Digueti/Hermes-voice-proxy) | 0 | **none** | Real-time **voice proxy**: system audio → AssemblyAI + Gemini translate → **VB-Audio virtual mic** back into Zoom/Teams; live subs | **Architecture twin for B2/B11** (virtual mic + loopback) — **do not copy code** (no license) |
| [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) | ~267k | MIT | General **agent** (CLI/Discord) with STT/TTS voice mode — **not** subtitle localization | Different product; TTS provider patterns only if needed |
| [vokasug/hermes-skill…](https://github.com/vokasug/hermes-skill-translated-video-subtitles) | 0 | MIT | “Hermes Agent” skill: whisper → translate → **burn-in** SRT | Burn-in script ideas (B17) |

### Closest **subtitle + speech-to-speech** peers (not named Hermes)

| Project | Stars | License | Overlap |
|---|---:|---|---|
| [VUILabsAI/Luna-Translator](https://github.com/VUILabsAI/Luna-Translator) | ~2.6k | Apache-2.0 | Self-hosted **live captions + translated audio** (S2S) |
| [FaQxD233/gemini-live-translate](https://github.com/FaQxD233/gemini-live-translate) | ~56 | none | **Windows** floating live subs via Gemini Live; WASAPI loopback; TTS optional |
| [navidseyedain/ALAD-Mobile](https://github.com/navidseyedain/ALAD-Mobile) | ~76 | **MIT** | **Android** system-audio → Gemini Live Translate → **dub + dual subs** (B15 north star) |
| [luoxiaoxin123/live-translate](https://github.com/luoxiaoxin123/live-translate) | ~43 | **Apache-2.0** | **Android** live subs; media/mic capture; overlay; ~10 min WS reconnect; export MD |
| [google-gemini/gemini-live-translate-livekit](https://github.com/google-gemini/gemini-live-translate-livekit) | ~52 | Apache-2.0 | Official-ish **Live Translate + LiveKit** sample |
| [weisunglee/obs-live-translate](https://github.com/weisunglee/obs-live-translate) | ~20 | **GPL-2.0** | OBS plugin S2S — **pattern only**, GPL: no code copy into proprietary |
| [PolyTalkIO/polytalk](https://github.com/PolyTalkIO/polytalk) | ~79 | **AGPL-3.0** | Privacy S2S (Whisper+Piper) — **AGPL: no code copy** |
| [kensonhui/Realtime-Speech-to-Speech-Translation](https://github.com/kensonhui/Realtime-Speech-to-Speech-Translation) | ~72 | none | Socket S2S + **virtual mic** (older) |

### Borrow vs avoid

- **Borrow patterns (MIT/Apache):** ALAD (Android capture + Live Translate), luoxiaoxin live-translate (session resume every ~10 min), Luna-Translator UX, Subtitle-translator (already our UI north star).
- **Do not copy code:** PolyTalk (AGPL), obs-live-translate (GPL-2), Hermes-voice-proxy (no license), FaQxD233 (no license).
- **Hermes academic paper:** cite for terminology/diarization ideas; not a drop-in product.

### B15 Android recommendation

1. **Ship first:** Android **WebView** shell over our existing web UI (fast, reuses API).
2. **Then (M0+):** patterns from **ALAD-Mobile (MIT)** + **luoxiaoxin/live-translate (Apache-2.0)** for MediaProjection + Gemini Live — not a full fork unless license-checked.
