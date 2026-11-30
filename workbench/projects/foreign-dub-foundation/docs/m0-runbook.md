# M0 research runbook — what to verify before live Google APIs

**Goal:** unlock B8–B11 with evidence, not guesses.  
**Rule:** no production traffic until §Go criteria pass.  
**Confidence note:** this checklist is **≥85%** on *what* to check and *how to record it*; exact free-tier numbers must be confirmed on the day you run it (Google changes them).

## How to record results

Copy each table row → set Status to `Tested` / `Failed` / `Still untested` and paste evidence (screenshot path, error string, model id, quota message).

Primary log: update [feasibility.md](feasibility.md) Status column.  
Secondary: `docs/m0-evidence/` folder (redacted).

## Order (about 1–2 hours first pass)

| Step | Action | Pass criterion | Unlocks |
|---|---|---|---|
| 1 | Create/use a **billing-free** Google AI Studio key for this project only | Key works on a 1-line text call | B8 |
| 2 | Text translate `prototype/samples/demo_fr.srt` with a **current Gemini Flash** model id | English quality ≥ mock usefulness; IDs/timestamps unchanged (app enforces) | B8 |
| 3 | Note **quota errors** at ~20 sequential calls | Know RPM/TPM free limits; app shows clear retry message | B8 UX |
| 4 | Confirm **data-use / free-tier terms** on the model card you chose | Acceptable for private media; else switch or stay mock | Privacy gate |
| 5 | ASR probe: short mp3 → word timestamps (if exposed on that API) | Word-level times present → timing table in BACKLOG stays “exact to ASR” | B10 |
| 6 | Live/speech model id check on ai.google.dev (docs only if no free test) | Model id + sample rate documented | B2/B11 later |
| 7 | Cloud Translation API: confirm ~500k char/mo free (docs) | N/A if billing required — mark Failed for free path | B9 |

## Go / no-go for shipping live calls

**Go (mock stays default):**
- Step 1–2 pass
- Step 4 acceptable or user signed off
- Key stored only in `~/.foreign-dub-foundation/settings.json` (0600) or env

**No-go (stay offline):**
- Any step fails or terms unacceptable → keep provider=mock; assistant/commands still work

## What we will NOT do in M0

- Enable system-audio capture demos
- Android
- Pay-by-default features
- Commit keys or private subtitle content to git

## After M0

1. Replace `GeminiTranslationProvider` stub (`app/providers/gemini_stub.py`) with real HTTP call  
2. Default provider stays `mock` until you flip Settings  
3. Update BACKLOG B8–B11 from `gated` → `ready`/`done`  
4. Re-run `python3 -m unittest discover -s tests` (40+ tests) + gate  

## Quick local smoke (no key)

```bash
cd prototype
python3 -m unittest discover -s tests -q
python3 run_web.py --host 0.0.0.0 --port 8765
# Subtitles → Load sample → Translate (mock) → Assistant → revise all
```
