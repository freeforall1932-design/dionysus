# gdrive-pdf-rescue

Rebuild a PDF from a Google Drive / Docs / Classroom preview viewer that hides
**Download**, disables **Print**, or blocks **Copy** — and get back a file that is
searchable, correctly sized and complete.

One TypeScript engine, five deliverables: a **userscript** (Tampermonkey /
Violentmonkey / Greasemonkey), a **1DM Browser build for Android**, a
self-contained **console snippet**, a **bookmarklet**, and a **Chromium extension**.

> [!WARNING]
> **Only rescue documents you own or are explicitly allowed to copy.**
> A document being visible in your browser is not permission to download or
> redistribute it. View-only restrictions usually exist for a copyright,
> licensing or confidentiality reason. You are responsible for complying with
> the licence, your institution's rules, Google's terms of service and local law.
> This project is provided as-is, with no warranty, and the author accepts no
> liability for misuse.

---

## Quick start

### Android / 1DM Browser (the build this project exists for)

1. Open **Userscripts** in 1DM (main menu, or the **⋮** menu in 1DM Browser).
2. Tap **+** → **Install from clipboard** (copy `dist/gdrive-pdf-rescue.1dm.user.js`
   first), or **Install from url** / **Browse websites** if you host the file.
3. Review the information sheet and tap **Save**.
4. Open the Google Drive document in 1DM Browser and wait for page 1 to appear.
5. Tap the floating **Download PDF** button → **Start rescue**.
6. **Keep the tab in the foreground until the download dialog appears.** Android
   suspends background tabs, and the file is owned by this page while it saves.
   With *Allow download without confirmation* enabled in 1DM's userscript
   permissions, the download starts without the extra editor step.

### Desktop browser userscript

Install `dist/gdrive-pdf-rescue.user.js` in Tampermonkey / Violentmonkey (or drag
it into the manager's install page), open the document, and use the same floating
button. A **Userscripts menu** entry offers "open the panel", "start now" and
"check what this viewer allows".

### No install: console or bookmarklet

- **Console:** open the document preview, open DevTools (`F12`), paste
  `dist/gdrive-pdf-rescue.console.js`, press Enter. Type `allow pasting` first if
  the browser asks. The panel appears; the console API is at
  `__gdrivePdfRescue` (`__gdrivePdfRescue.help()`).
- **Bookmarklet:** create a bookmark whose URL is the contents of
  `dist/bookmarklet.txt` (one long `javascript:` line). Click it on the document.

### Chromium extension

`chrome://extensions` → *Developer mode* → *Load unpacked* → select
`dist/extension` (build it first, see below). The toolbar popup opens the panel or
starts a run with a quality preset.

---

## What it actually does

Google's PDF viewer does not hand the browser a PDF file. It renders each page to
a raster and positions a text layer over it; that is why the download, print and
copy buttons can be switched off at all. Every script in this project's lineage —
see [docs/SOURCES.md](docs/SOURCES.md) — captures those rasters and staples them
into a PDF. This engine does the same job with the parts that were missing:

| Problem in the lineage | What this engine does |
|---|---|
| `getElementsByTagName("img")` + `src.startsWith("blob:")` sweeps in icons and avatars | page-identity scanning: Google-owned blob URLs only, minimum page size, dedupe by page number → container → src, document order |
| Only DOM-present pages get captured; long documents come out short | a page **plan** built from the toolbar total + page placeholders + rasters, then a sweep and a per-page seek so virtualised pages mount |
| A short capture is saved silently | the captured count is checked against the viewer's own total; the run fails with `INCOMPLETE_CAPTURE` instead of writing a truncated file |
| `drawImage(img, 0, 0, img.width, img.height)` captures the **CSS** size (≈600 px), so text is soft | the decoded bitmap is drawn at the raster's natural size (≈1200-2000 px), capped by a configurable long edge |
| `toDataURL("image/jpeg", 1.0)` → ~10 MB per page | JPEG at 0.85 by default, PNG available, quality and resolution exposed in the panel |
| PDF pages sized from pixel counts (Letter, or 1200×1600 pt) | page geometry comes from the viewer's page box, so the PDF prints at the document's real paper size |
| Rotated pages come out sideways or stretched | 90°/180°/270° is read from the viewer and the page box is transposed |
| Output is an image stack: no search, no copy, no Ctrl+F | the viewer's text layer is converted to PDF points and written as **invisible text** (`3 Tr`) behind the page image |
| `@require https://cdnjs…/jspdf.min.js` — offline, CDN and Trusted-Types failures | jsPDF is bundled; no `@require`, no CDN, no Trusted Types workaround needed |
| Same blob URL re-rendered at a new URL is counted twice | keys are stable across re-renders (page identity, not URL) |
| Mobile-unsafe UI, one giant in-memory PDF | 44 px tap targets, a bottom progress strip with Cancel, one page encoded at a time with its canvas released immediately |
| Android downloads silently swallowed by the WebView | the 1DM build saves through `GM_download` with a `blob:` URL, which 1DM routes to its own download dialog (verified against 1DM's userscript reference) |
| Only the raster path is ever tried | a **preflight** checks whether the real PDF is reachable first (Drive export link that actually returns `%PDF-`), and offers that when it works |

Two things it deliberately does **not** claim: it does not recover the original
PDF byte stream when Google will not serve it (the pixels are what the viewer
had), and it does not lift *copyright* restrictions — it only removes the
technical obstacle of "the button is hidden".

### Measured, not asserted

`npm run bench` runs the lineage's exact algorithm next to this engine on the same
fixture and reads both PDFs back with pdf.js. Snapshot in
[docs/MEASUREMENTS.md](docs/MEASUREMENTS.md): the legacy path renders a 600 px
page and yields **0** selectable characters; this engine renders the 1600 px
raster, matches the page shape to **1.00×**, and carries the full text layer —
`COMPLETE`, `fails` and `0` are not placeholders, they are test outcomes.

---

## Settings

| Setting | Default | What it changes |
|---|---|---|
| Quality mode | Fast | *High quality* re-renders each page (with zoom, if enabled) before capturing; slower, sharper on documents that lazy-render |
| Image format | JPEG | PNG is lossless and much larger |
| JPEG quality | 0.85 | 0.5-1.0; the panel clamps out-of-range input |
| Max resolution | 4000 px long edge | caps the raster; 0 would mean "raw", the cap keeps phones alive |
| Pages | all | `1-5, 8, 11-13`; reversed ranges are normalised, nonsense is ignored |
| Every Nth page | 1 | sampling for a quick look at a huge file |
| Searchable text | invisible | `off` = image only; `visible` = overlay drawn on top, for debugging alignment |
| Use the download manager | on | `GM_download` path (the reliable one on 1DM/Android); off = plain browser download |
| Zoom while capturing | off | high-quality mode only; the zoom is restored afterwards, even on failure |
| Try the original file first | off | probes Drive's export link and saves the real PDF when your account allows it |

Settings persist: through the userscript manager's value store when one exists,
otherwise `localStorage`.

---

## Install / build / test

Requires Node 20+.

```sh
npm install
npm run build           # dist/ artefacts
npm run build:release   # clean build + release gate (syntax, size, metadata, no @require)
npm test                # 24 unit tests, no browser needed
npm run smoke           # runs the *built* bundles against a simulated Drive viewer
npm run bench           # legacy-vs-engine measurements -> docs/MEASUREMENTS.md
npm run check           # build:release && test && smoke
```

Artefacts land in `dist/` and `dist/SHA256SUMS.txt` records every hash:

| File | Purpose |
|---|---|
| `gdrive-pdf-rescue.user.js` | desktop userscript |
| `gdrive-pdf-rescue.1dm.user.js` | Android / 1DM userscript |
| `gdrive-pdf-rescue.console.js` | paste into DevTools |
| `bookmarklet.txt` | one-line `javascript:` URL |
| `extension/` | Chromium MV3, load unpacked |

Only the two userscripts are committed (they are the installable deliverables);
the rest rebuilds in seconds. The release gate refuses to emit a bundle that has a
`@require`, uses `eval()`, exceeds the size budget, does not parse, or carries an
incomplete metadata block.

### Console API

```js
__gdrivePdfRescue.help()                    // what is available
__gdrivePdfRescue.ui()                      // open the panel
__gdrivePdfRescue.inspectViewer()           // viewer kind, page total, rasters seen
__gdrivePdfRescue.downloadPDF({ mode: "fast", text: "invisible", pages: [1,2,3] })
__gdrivePdfRescue.preflight({ probeRawBytes: true })   // can the real file be fetched?
__gdrivePdfRescue.fetchRawPdf(url)          // fetch a direct export that returned %PDF-
```

`downloadPDF` resolves with `{ filename, pageCount, degradedPages, bytes, textFidelity, transport, pages }`
and rejects with a typed `RescueError` whose `code` is one of `NO_PAGES_FOUND`,
`INCOMPLETE_CAPTURE`, `CAPTURE_FAILED`, `SAVE_FAILED`, `ABORTED`, `INVALID_OPTION`,
`SCROLL_CONTAINER_NOT_FOUND`, `TIMEOUT`, `UNKNOWN`.

---

## How it works

```
preflight ──► plan ──► [direct export?] ──► sweep/seek ──► capture ──► assemble ──► save
   │            │                              │             │           │          │
 viewer     page plan from               virtualised     bitmap at    jsPDF    GM_download
 kind +     toolbar total +               pages mount     native      + text   → blob:
 page       placeholders +                by scrolling    size       layer    → anchor
 total      rasters, merged               and seeking
```

| Module | Responsibility |
|---|---|
| `src/core/scanner.ts` | find page rasters and page placeholders, stable identity, document order |
| `src/core/planner.ts` | merge signals into a full page plan; aspect-ratio sanity check |
| `src/core/viewer.ts` | toolbar page total (locale-independent), scroll barrel, rotation, viewer kind |
| `src/core/scroller.ts` | `sweep()` (whole document) and `seek()` (one planned page) |
| `src/core/capturer.ts` | raster capture at natural size with a canvas cap and retries |
| `src/core/dom-pdf.ts` | capture straight from a viewer `<canvas>` when one exists |
| `src/core/text-layer.ts` | text spans → PDF points; text-fidelity estimate |
| `src/core/assembler.ts` | jsPDF writer: page geometry, JPEG/PNG, invisible text |
| `src/core/output.ts` | native download → anchor download, filenames, titles |
| `src/core/preflight.ts` | is the real PDF reachable? what does this viewer allow? |
| `src/core/rescue.ts` | the pipeline, completeness check, cleanup, progress events |
| `src/platform.ts` | capability detection: userscript manager, 1DM, Android, `GM_*` |
| `src/ui/*` | panel, progress strip, toast — mobile-first, namespaced CSS |

---

## Verification status

What is actually proven here, and how:

| Claim | Evidence |
|---|---|
| Every page is captured, in order, with real text | `tests/unit/engine.test.mjs` — builds a 3-page viewer, runs the engine, parses the PDF with pdf.js |
| A short capture fails instead of saving | same file: toolbar says 5, DOM has 3 → `INCOMPLETE_CAPTURE` |
| Page size follows the page box, not the pixels | `tests/unit/engine.test.mjs`, `tests/unit/quality.test.mjs` |
| JPEG quality, resolution cap, text off/on behave | `tests/unit/quality.test.mjs` |
| Page totals parse in several locales | `tests/unit/viewer-detection.test.mjs` |
| The shipped bundles work end to end | `tests/smoke.mjs` — loads `dist/*.user.js`, clicks the panel's Start button, parses the output, checks `GM_download` on the 1DM build |
| Everything compiles strictly | `npx tsc -p tsconfig.json` (strict + `noUncheckedIndexedAccess`) |

**Not verifiable here:** a real `drive.google.com` page. This environment has no
browser binary and no Google session, so the viewer DOM is a fixture shaped like
the real one. Before trusting it on a document you care about, install the 1DM or
userscript build and try it on a file you own. If Google changes its viewer DOM,
`inspectViewer()` and the `NO_PAGES_FOUND` message are the first things to read.

## Troubleshooting

| Symptom | Fix |
|---|---|
| The button never appears | wait for page 1 to render; the UI installs only on a real preview page. Menu command → "open the panel" installs it anyway |
| `NO_PAGES_FOUND` | the viewer has not rendered yet. Reload, scroll a little, retry |
| `INCOMPLETE_CAPTURE` | scroll to the last page once so every page mounts, then retry; or raise the delays via the console API (`scrollDelay`) |
| Some pages blank or soft | use *High quality* mode, and make sure the tab stayed in the foreground |
| Download does nothing on Android | enable *Use the download manager*; keep the tab in the foreground; allow downloads without confirmation in 1DM |
| Output is huge | lower *Max resolution* to 2500, or JPEG quality to 0.75; or use *Every Nth page* to check first |
| Pages sideways | the viewer reports the rotation; if it is wrong, capture with zoom off and report the document's URL shape in an issue |

## Collected sources

The eight links this project was built from, what each contributed, and which
parts were rejected are listed in [docs/SOURCES.md](docs/SOURCES.md) — with the
specific defect and the fix that replaced it.

## Licence

MIT (see [LICENSE](LICENSE)). Bundled jsPDF is MIT.
