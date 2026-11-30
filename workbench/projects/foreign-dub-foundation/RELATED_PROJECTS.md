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
