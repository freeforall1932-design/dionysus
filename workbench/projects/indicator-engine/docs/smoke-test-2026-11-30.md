# The UI smoke test — what it proves, and what it does not

`workbench/projects/indicator-engine/tools/smoke-ui.mjs` boots `ui/index.html`'s modules inside jsdom with the
vendored renderer, then drives the parts we wrote. It runs in `npm run check` and
in CI.

## Why it exists

Everything in `ui/` was verified by `curl` (the file is served, it is the right
size) and by `node --check` (it parses). Neither touches the wiring: a click
handler bound to the wrong id, a preset picker that never refreshes, a drawing
tool that swallows its second click — all of those parse perfectly and are
broken. The first run of this test found two real defects:

- `renderAll()` signalled changes by dispatching a global `Event` on `document`.
  It worked in a browser and broke the moment the module ran anywhere else.
  Replaced with a plain hook.
- `prompt(...)` was called as a bare global, so the Save-preset button threw in
  any context where `prompt` is not defined.

Both are the sort of thing only an execution test catches.

## What it checks

- The page boots with the vendored Apache-2.0 renderer and fetches bars through
  the same path the browser uses (a stubbed feed, flagged synthetic).
- 7 drawing tools and 4 chart types are in the toolbar, and **every one of them
  responds to a click without throwing**, with the button's active state
  following.
- The drawing layer mounts, and against a known projection (not the renderer's
  pixel math): Fibonacci draws one line and one label per rung, ray extends a
  line, rectangle draws a `<rect>`, measure produces a `Δprice (%) · bars` label
  and releases the tool afterwards, shapes survive a re-projection, and clear
  empties the layer.
- Presets: Save adds a name to the picker and selects it; Delete empties the
  picker without touching the chart.
- A saved state round-trips through `localStorage`.

Result on 2026-11-30: **SMOKE PASS**, 39 assertions.

## What it does not prove

- **It is not a visual check.** jsdom has no layout, so the real renderer cannot
  project prices to pixels; the drawing assertions therefore run against a
  stand-in projection. Geometry and event handling are covered; *appearance* is
  not. `U-15`/`P-7` remain blocked on a real browser.
- The renderer itself is exercised only enough to build a chart — its canvas is
  stubbed. Rendering bugs in `lightweight-charts` are out of scope.
- No live data, no WebSocket, no touch/mobile interaction, no keyboard shortcuts
  beyond what the unit tests cover.
