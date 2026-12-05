# BACKLOG — indicator-engine

Every item not shipped. House format: **IDs**, a **status legend**, and a
**depends-on** column, so "queued" never quietly means "forgotten".

**Status legend**

| Status | Means |
|---|---|
| `done` | Shipped on this branch and tested |
| `on-ui` | Visible and usable in `ui/` right now |
| `partial` | Exists, incomplete or unproven |
| `scaffold` | Structure/interface only, no real behaviour |
| `none` | Not started |
| `blocked` | Waiting on the owner or on evidence |
| `review` | Written, awaiting owner sign-off |

---

## A. Engine + evidence (the checkpoints)

| ID | Item | Status | Depends on | Notes |
|---|---|---|---|---|
| **E-1** | 20 studies implemented from published maths | **done** | — | 91 tests, 123 with the session layer; warm-up a null prefix per study |
| **E-2** | CP-1 behaviour catalogue (`docs/catalog/<indicator>.md`) | **none** | owner session | Needs reading defaults/plots/precision in our own account |
| **E-3** | CP-2 value probes, ≥5 per Tier-1 study | **partial** | E-2 | 8 fixtures, 62 expectation points, but all `synthetic`; **no external probe yet** (needs an exchange feed or a consented reading) |
| **E-4** | CP-3 edge-case probes → closes `conventions.md` | **blocked** | E-3 | Session reset is no longer among them (`E-6` closed it). Still `open-question`: seeding, VWAP typical price, VWAP zero-volume, ADX zero-DI |
| **E-5** | CP-4 specs (`specs/<indicator>.md` + JSON mirror) | **done** | E-4 | 7 Tier-1 specs written + JSON mirrors; all validate against `spec.schema.json` and are checked against the engine registry. Values still `draft` until probes land |
| **E-6** | CP-5 `bars`/session module (sessions, intervals, gaps) | **done** | — | `src/bars.js`: intervals, tick→bar aggregation, gap reporting, sessions (equity, overnight, continuous), `sessionResetIndex`. 32 tests incl. both 2026 DST changes; [write-up](docs/sessions-2026-12-02.md). Did not need E-4 after all — it *closed* one of E-4's rows instead |
| **E-7** | CP-6 unit tests for ATR/ADX/Supertrend/Ichimoku | **partial** | — | ATR and Stochastic now have cross-implementation reference values; ADX/Supertrend/Ichimoku only invariants |
| **E-8** | CP-7 parity harness (`parity/run.mjs` → report) | **done** | E-3, E-1 | Loads fixtures, compares within each fixture's tolerance, writes a schema-valid report, exits non-zero on failure. **Reports `scope: self-consistency` while no external probe exists** |
| **E-9** | CP-8 parity pass, Tier 1 | **blocked** | E-8, E-3 | Harness green but self-consistency only: 62/62 values across 7 studies agree between the JS engine and an independent Python port. **Still no external ground truth** |
| **E-10** | Display-precision policy (2 dp vs full double) | **blocked** | owner | Decides the tolerance every fixture will carry |
| **E-11** | Study-limit policy layer (free = 2 studies is *their* number) | **none** | — | Ours is a product decision, not a cloned one; keep it outside `compute()` |
| **E-12** | Promote the 20 studies + primitives from `ui/src/indicators.js` into `src/`, so the package surface (`src/index.js`) is the engine | **none** | — | Today `package.json` exports a module that only carries the contract; the maths lives under `ui/`. `src/bars.js` shows the shape the rest should follow. Deliberately not bundled into E-6 |

## B. Chart UI (Path B rebuild)

| ID | Feature | Status | Depends on | Notes |
|---|---|---|---|---|
| **U-1** | Candles, volume, pan/zoom/crosshair | **on-ui** | — | Apache-2.0 renderer, vendored with licence |
| **U-2** | 20 studies, add/remove, per-instance settings | **on-ui** | — | Chips open the generated dialog |
| **U-3** | Settings dialog generated from input schema | **on-ui** | — | `ui/src/settings.js`; add an input → a control appears |
| **U-4** | Horizontal line + trendline drawings | **on-ui** | — | Own SVG layer, re-projected on pan/zoom/resize |
| **U-5** | Oscillator pane with synced time scale + pinned range | **on-ui** | — | v4 has no pane API; second chart, two-way sync |
| **U-6** | Templates / named presets | **on-ui** | — | Save/load/delete named presets, export/import JSON (`ui/src/persist.js`) |
| **U-7** | Settings persistence across reload | **on-ui** | — | Studies + settings + symbol/interval restored on load; corrupt store discarded |
| **U-8** | Fibonacci retracement tool | **on-ui** | U-4 | 7 rungs, each labelled with its own price; geometry unit-tested and click-path smoke-tested |
| **U-9** | Ray, rectangle, text, measure tools | **done** | — | All four on-ui; measure reports Δprice, % and bars from the timeframe |
| **U-10** | Chart-type switcher (line/area/bars) | **on-ui** | — | Candles, hollow, bars and line shipped and pixel-gated; **area** is the one type left. This row said `none` while the handoff said `on-ui` — the handoff was right |
| **U-11** | Compare/symbol overlay | **none** | — | Needs a second series scaled to % |
| **U-16** | Fib levels from trendline endpoints | **done** | U-8 | Delivered together with U-8 |
| **U-17** | Text/annotation tool | **done** | U-9 | Single-click free text on the drawing layer |
| **U-12** | Live ticks (`subscribeBars`-style, proxied WS) | **none** | — | Public Binance stream via our server, one origin |
| **U-13** | Multi-symbol picker beyond BTC/ETH/SOL | **partial** | owner | Which four, and which default interval |
| **P-8** | Parity harness self-test (pass and fail both reachable) | **done** | E-8 | `workbench/projects/indicator-engine/tools/parity-selftest.mjs` — 9 assertions; the flip from self-consistency to parity is now demonstrated, not asserted |
| **U-18** | Headless UI smoke test in CI | **done** | — | `workbench/projects/indicator-engine/tools/smoke-ui.mjs`; found 2 real defects on first run. Appearance is still unchecked — see `U-15` |
| **U-14** | Mobile layout pass | **partial** | — | Toolbar scrolls; legend overlaps at narrow widths |
| **U-15** | Real screenshot / visual regression | **partial** | — | `P-7` covers the 5-scene golden gate (done); what remains is the HTML/CSS *chrome*, which needs a real layout engine | Chart + drawings render to PNG (sibling commit) **and** are now covered by a 5-scene golden-image gate with a 0.2% budget, proven to fail on a 2-colour change. The HTML/CSS chrome still needs a real layout engine | Playwright CDN blocked here; needs a browser or CI runner with one |

## C. Data plane

| ID | Item | Status | Depends on | Notes |
|---|---|---|---|---|
| **D-1** | UDF feed (`/config /symbols /search /history /time`) | **on-ui** | — | Over public candles; contract in the recipe §4 |
| **D-2** | Live exchange data | **blocked** | environment | All exchange hosts blocked from this sandbox; works on a normal network |
| **D-3** | Synthetic fallback, flagged end-to-end | **on-ui** | — | `SYNTH` badge + "not a quote"; see `SESSION_HANDOFF.md` R-3 |
| **D-4** | Second data source (e.g. another exchange) | **none** | — | Proves the UDF layer is source-agnostic |
| **D-5** | Candle cache to disk | **none** | — | Would let the UI run offline without the fixture |

## D. Process / repo

| ID | Item | Status | Depends on | Notes |
|---|---|---|---|---|
| **P-1** | Schemas + self-testing validator | **done** | — | `probe`, `spec`, `parity-report` |
| **P-2** | Plan/status consistency checker | **done** | — | `workbench/projects/indicator-engine/tools/check_docs.py` |
| **P-3** | PR #8 review + merge | **done** | — | Merged 2026-12-01 as `d87c77e`; PR #9 (the two stale branches) merged 2026-12-02 as `e0a9a76` |
| **P-4** | `specs/README.md` promise vs reality | **done** | E-5 | Specs now exist; the README marks Tier 2 as planned and Tier 1 as draft |
| **P-5** | `THIRD-PARTY-NOTICE` for the vendored renderer | **done** | — | Notice names the component, version, licence and the four things deliberately not included |
| **P-6** | CI job that runs the project's own gates | **done** | — | `.github/workflows/indicator-engine.yml`: tests, schemas, docs, backlog, parity report validation, and a check that no proprietary artifact is tracked |
| **P-7** | Screenshot/visual check in CI | **done** | U-15 | Two gates: `render-screenshot.mjs --check` (structural) and `visual-regression.mjs` (5 golden scenes, 0.2% budget, proven to fail on a two-colour change). Screenshots uploaded as a CI artifact | |

---

## Not on the backlog, on purpose

- **Copying their indicator source, bundles, `.asar`, dex, or assets.** Excluded by
  `docs/constraints.md`, not by lack of effort.
- **Cloning their UI skin** (colours, icons, fonts, layout files). The feel is
  reproduced with our own palette; the skin is theirs.
- **Bypassing entitlements or data limits locally.** Server-side by nature; also
  a licence violation.
- **Closed-source community scripts.** We cannot read them and will not
  redistribute their output; open equivalents that we can derive are the
  substitute.
