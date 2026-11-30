# Foreign → English Subtitle Studio — GUI prototype (P1)

Simple **PySide6** Windows-first GUI for milestone M1: translate SRT/VTT into natural English with bilingual review.

This is **foundation / proof UI**, not the full product. Live Interpreter (P2) and batch dub (P3) are stub tabs only.

## Prior art (patterns only — original code)

- UI shape inspired by [skychenqianhang-hub/Subtitle-translator](https://github.com/skychenqianhang-hub/Subtitle-translator) (MIT): two modes, local keys, cue table
- Context-chunk translation idea from [Huanshere/VideoLingo](https://github.com/Huanshere/VideoLingo) (Apache-2.0)
- See [RELATED_PROJECTS.md](../RELATED_PROJECTS.md)

## Run — web UI (Qt substitute, recommended)

Stdlib-only browser UI. **No PySide6, no `libGL`.** Same core and providers.

```bash
cd workbench/projects/foreign-dub-foundation/prototype
python3 run_web.py --host 0.0.0.0 --port 8765
# open http://127.0.0.1:8765/
```

Optional desktop shell (needs Qt + display libs):

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Without a display (CI / sandbox), run unit tests only:

```bash
python -m unittest discover -s tests -v
```

## Tabs

| Tab | Status |
|---|---|
| **Subtitles** | Working: open SRT/VTT, edit English, translate (mock or Gemini), export |
| **Listen** | Placeholder (M2 Live Translator) |
| **Dub** | Placeholder (P3 batch dub) |

## Translation providers

| Provider | When |
|---|---|
| `mock` | Default. Offline; copies/placeholder English so UI and export can be tested without keys |
| `gemini` | Optional. Uses `GEMINI_API_KEY` env var or Settings dialog. **Not wired to a live model call in this spike** — stub raises a clear error until M0 verifies model IDs |

Settings → API key is stored in `~/.foreign-dub-foundation/settings.json` (gitignored by habit; never commit real keys).

## Acceptance this prototype targets

- [x] Load SRT and VTT; preserve cue id/start/end
- [x] Bilingual table: source + editable English
- [x] Export English SRT/VTT without rewriting timestamps
- [x] Mock path needs no network / no API key
- [ ] Real Gemini translate after M0 research gate
- [ ] Video → subtitles, live audio, dub mix (later milestones)

## CI

GitHub Actions workflow `.github/workflows/subtitle-studio-web.yml`:

1. Compiles + unit tests **without Qt**
2. Asserts `PySide6` is not installed / not imported on the web path
3. HTTP smoke: sample → mock translate → export
4. Uploads artifact `subtitle-studio-web` (portable zip from `package_webui.py`)

That is how this project dodges the Qt/`libGL` problem in CI: **the product UI
runs in the browser; CI only needs Python.**
