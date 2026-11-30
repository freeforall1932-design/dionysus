# Google cost & privacy notes

**Access date for claims below:** 2026-11-30 (secondary/web sources; **confirm on official pricing/docs during M0**).  
**Rule:** never promise “$0 forever” to the user until the spike logs official pages with this project’s billing state.

## Privacy (non-negotiable UX)

| Topic | Rule |
|---|---|
| Free-tier Gemini content | Commonly documented as **used to improve products** — disclose before upload |
| Paid-tier Gemini content | Commonly documented as **not used** for improvement — still disclose |
| Consent | Explicit before sending audio/subtitles to cloud |
| Secrets | API keys only in env or `~/.foreign-dub-foundation/settings.json` — never in git |
| Samples | Synthetic / non-sensitive media in tests and issues |
| AI audio | If Live Translate / TTS output is watermarked (e.g. SynthID-class), disclose AI-generated audio in UI/export notes when applicable |

Prototype already: Settings dialog warning + mock default.

## Candidates (verify quotas on **your** project)

| Service | Secondary claim (untested here) | M0 check |
|---|---|---|
| Gemini text (Flash / Lite class) | Free tier available; data-use differs free vs paid | Model list, RPM/TPM, free flag |
| Gemini Live Translate preview | Free input/output listed in some guides; **preview**; possible dedicated $/min | Official model card + pricing |
| Cloud Translation NMT | ~500k chars/month free credit; billing often required for API | Console billing + quota page |
| Cloud TTS Standard | Multi-million chars/month free tier (figures vary by source) | Official TTS pricing |
| Gemini Transcribe / ASR | Free tier claimed for some models | File size, languages, timestamps |

## App policy

1. Show provider + quality before a paid/unknown-quota run.  
2. On quota/auth failure: stop, keep completed work, do not switch providers silently.  
3. Optional: local Whisper path later for cost/privacy (see PLAN §5).  
4. Log characters/seconds used per job (helps estimate post-free cost).

## Links to refresh in M0

- https://ai.google.dev/gemini-api/docs/pricing  
- https://ai.google.dev/gemini-api/docs/live-api  
- https://cloud.google.com/translate/pricing  
- https://cloud.google.com/text-to-speech/pricing  
- Free tier data terms on the same pages  

Replace this section with dated excerpts after the spike.
