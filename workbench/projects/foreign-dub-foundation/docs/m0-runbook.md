# M0 — short runbook (~15 minutes)

**Goal:** one working free-tier translate call + privacy checkbox. Everything else is optional.

## Privacy sign-off (where it lives)

| What | Where |
|---|---|
| Free tier uses content to improve products | [ai.google.dev/gemini-api/docs/pricing](https://ai.google.dev/gemini-api/docs/pricing) — row **“Used to improve our products: Yes”** under Free Tier |
| Create key | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| Your live rate limits | AI Studio → API key page (RPM / TPM / RPD per project) |

**Your rule (recommended):** free tier = public/YouTube subtitles only; private files stay **mock**. Paid tier = not used to improve products.

**Sign-off:** “I accept free-tier content may improve Google products for non-private media.” → type `ACCEPT` in chat or tick when we add the checkbox.

## 15-minute path

| # | Action (minutes) | Pass |
|---|---|---|
| 1 | Open AI Studio → **Create API key** (no card) | Key copied into app **Settings** (never git) |
| 2 | Settings → provider **Gemini** → Subtitles → Load sample → Translate | English text; cues **IDs/times unchanged** |
| 3 | If 429/error: note the message; stay on mock | Clear error, no crash |
| 4 | Read pricing row above → say **ACCEPT** or **REJECT** | Written decision |
| — | **Optional later:** ASR/Live/TTS probes | Only if translate worked |

## After ACCEPT — **DONE 2026-11-30**

- **B8 text translate wired** (`app/providers/gemini_stub.py` → `generateContent` HTTP). Default provider stays **mock**.
- ASR (B10) and Live (B2/B11) still need their own probes.

## Not required for 15-min path

System audio, Android, voice changer, ffmpeg on PC, Cloud Translation billing.

## Local smoke (no key)

```bash
cd prototype && python3 -m unittest discover -s tests -q
python3 run_web.py --host 0.0.0.0 --port 8765
```
