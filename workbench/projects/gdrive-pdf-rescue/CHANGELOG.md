# Changelog

## Unreleased — 2027-01-02

### Fixed

- **Tracked deliverables rebuilt.** The committed `dist/gdrive-pdf-rescue.user.js`
  and `dist/gdrive-pdf-rescue.1dm.user.js` predated the 2026-12-27 engine-hardening
  commit (`src/` changed, `dist/` was not rebuilt), so installs ran the older build
  with an unchanged `@version`. Both userscripts are rebuilt from the current
  source; their hashes now match a fresh `npm run build:release` byte for byte.
- **CI guard.** The release workflow now fails when the tracked deliverables drift
  from a fresh release build, closing the false green that let the stale files ship
  (`.github/workflows/gdrive-pdf-rescue.yml`).

## 2.0.0 — 2026-12-10

First release of the merged engine (this repository). It replaces the eight
collected scripts and gists as a single implementation, with tests and a release
gate. Version 2.0.0 signals the behaviour break: page geometry, filename handling
and text output differ from every 1.x-era script.

### Added

- **Page plan + completeness check.** The viewer's toolbar total, page placeholders
  and discovered rasters are merged into one ordered plan; a run that captures
  fewer pages than the viewer reports fails with `INCOMPLETE_CAPTURE` instead of
  saving a truncated file.
- **Virtualisation handling.** `sweep()` walks the whole document and `seek()`
  revisits individual planned pages, so pages the viewer unmounted still get
  captured.
- **Searchable text.** The viewer's text layer is mapped into PDF points and written
  as invisible text (`3 Tr`); `text: "off" | "invisible" | "visible"`, plus a
  reported text-fidelity figure.
- **Real page geometry.** PDF pages are sized from the viewer's page box and
  rotation, not from raster pixel counts; 90°/180°/270° are handled.
- **Quality controls.** JPEG (default 0.85) or PNG, a configurable long-edge cap,
  page ranges (`1-5, 8`), every-Nth-page sampling.
- **1DM / Android build.** Saves through `GM_download` with a `blob:` URL, which
  1DM routes to its own download dialog; documents the foreground-tab requirement.
- **Four delivery shapes from one engine:** userscript, 1DM userscript, console
  snippet, bookmarklet, plus a Chromium MV3 extension.
- **Preflight.** Reports the viewer kind, page total and whether Drive's export link
  actually returns `%PDF-` (then offers to save the original file).
- **Mobile-first UI.** 44 px targets, viewport-capped panel, bottom progress strip
  with Cancel, dark-mode support, namespaced CSS.
- **Release gate** in `build/build.mjs --release`: syntax, size budget, metadata
  completeness, and a hard failure on `@require` or `eval(`.
- **Test suite:** 24 unit tests and an end-to-end smoke test that runs the built
  bundles; `npm run bench` measures the engine against the lineage's algorithm.

### Changed from the collected scripts

- jsPDF is bundled; no `@require`, CDN fetch or Trusted Types policy workaround.
- Pages are captured at the raster's natural size, not the CSS size.
- Output is named after the document instead of `download.pdf`.
- Abort/cancel is honoured in every phase; zoom and scroll are restored afterwards.
- Scanning is restricted to Google-owned blob URLs of page size, in document order,
  deduplicated by page identity (a re-rendered page is not a second page).

### Fixed

- Trailing blank page after the last image.
- Duplicate pages when the viewer swaps a page's blob URL on re-render.
- Icons, avatars and thumbnails being stapled into the PDF.
- Rotated documents producing sideways or stretched pages.
- Silent success on a partial capture.
- Settings lost between runs; filenames containing characters Android rejects.

### Known limits

- Not verified against a live `drive.google.com` page in this environment (no
  browser binary, no Google session); the viewer DOM is a fixture shaped like the
  real one. Field reports are the next verification step.
- The original PDF byte stream is only recovered when Drive's export link serves it.
- Copyright/licence restrictions are not addressed; see the warning in the README.
