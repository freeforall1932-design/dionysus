# Rendered pixels without a browser — how, and how far it goes

`U-15` and `P-7` were blocked on "no browser in this sandbox". That was true of
*Chrome*, not of *rendering*. This documents the route that works, and the part
of it that still does not.

## What failed, and why

| Attempt | Outcome |
|---|---|
| `npx playwright install chromium` | `cdn.playwright.dev` and `storage.googleapis.com` are both unreachable (HTTP 000) |
| `apt-get install chromium` | `deb.debian.org` unreachable; no root anyway (uid 1001) |
| `@sparticuz/chromium` (binary shipped *inside* the npm tarball, 78 MB) | Installs and extracts a 227 MB Chromium — then dies on `libnspr4.so` |
| Supplying NSS from npm | no package ships `libnspr4`/`libnss3`; the three missing libs are unobtainable here |

So a real browser is genuinely out. What is not out is **the renderer**.

## What works

Three npm packages, all prebuilt binaries, all reachable through the registry:

- `jsdom` — runs the actual `ui/index.html` modules, unmodified;
- `@napi-rs/canvas` — a Skia-backed `Canvas2D`, so jsdom's no-op canvas becomes a
  real raster surface;
- `@resvg/resvg-js` — rasterises the drawing layer's SVG.

`workbench/projects/indicator-engine/tools/render-screenshot.mjs` wires them together:

1. boot the real modules with `LightweightCharts` from the vendored bundle;
2. back every `<canvas>` with Skia, sized from a stand-in box model (jsdom has no
   layout engine);
3. drive the drawing layer through **real click events** at canvas coordinates;
4. composite: price pane, oscillator pane, price scale on the right, time axis at
   the bottom, then the rasterised SVG on top;
5. write a PNG.

Output: `artifacts/chart-{candles,hollow,bars,line}.png`, ~50–90 KB each,
reproducible from a fixed synthetic series.

## What it found that nothing else did

**The Fibonacci ladder was unusable on a tight range.** Seven rungs 4 px apart
rendered as a striped smear — the labels were legible but the drawing was not.
91 unit tests, the jsdom smoke test and every schema check passed; only looking
at the pixels showed it. Fixed with `spreadLevels()` (minimum 18 px between rungs)
plus `staggerLabels()`, both pure functions with unit tests.

That is the argument for this tool in one paragraph: the failure was visual, and
only a picture could catch it.

## `--check`: a regression gate, not just a picture

`npm run render:check` asserts, not just draws:

- the price pane is painted (background pixels > 20% of the canvas);
- candles appear in both directions (or, for `line`, that the line is drawn);
- the pane has content beyond its background;
- a requested drawing puts accent-coloured ink on the canvas.

Negative control: forcing the "painted" assertion to fail produces
`RENDER FAIL`, exit 1 — the gate can fail. It runs in CI for all four chart
types, and the PNGs are uploaded as build artifacts.

## What this still does not prove

- **The HTML/CSS chrome.** The toolbar, legend chips, settings dialog and status
  line are styled by `style.css`, which needs a CSS layout engine. jsdom has none,
  so **the chrome is still unverified** — no screenshot of the dialog exists.
  `U-15` is therefore *partly* satisfied: chart pane yes, chrome no.
- **Axis label placement is approximate.** The renderer positions its canvases
  with an HTML table; jsdom computes no table geometry, so every canvas reports
  `left:0/top:0` and placement is derived from role. Visible consequence in the
  PNGs: duplicate axis numbers on the right edge (two scale layers offset by the
  same amount instead of stacking). That is a harness artifact, not a product
  defect — a browser stacks them correctly.
- **Interactions** (hover, pan, zoom, drag) are not exercised; the smoke test
  covers click-driven tool selection only.
- Fonts come from a fallback; typography differs from a browser.
