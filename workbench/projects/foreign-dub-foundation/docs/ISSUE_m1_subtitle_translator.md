# M1 subtitle translator (agent brief)

Depends on M0 go (or go-P1-only).

## Goal

CLI (then wire prototype tab): SRT/VTT → natural English → export.

## Acceptance

- [ ] Cue count, order, IDs, timestamps unchanged  
- [ ] Contextual batches (neighbor cues)  
- [ ] Bilingual review path before final export  
- [ ] Overrun warnings (English too long for duration)  
- [ ] Cache/resume; quota errors keep completed work  
- [ ] Mocked provider tests; no API key in CI  

## Prototype hooks

- `app/subtitle_io.py` integrity validators  
- `app/providers/base.py` `TranslationProvider`  
- `app/ui/subtitles_tab.py`  

## Explicitly out

Listen live, video→subs, dub mix, Android.
