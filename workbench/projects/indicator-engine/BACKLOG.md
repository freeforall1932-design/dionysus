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
| **E-1** | 20 studies implemented from published maths | **done** | — | 41 tests; warm-up a null prefix per study |
| **E-2** | CP-1 behaviour catalogue (`docs/catalog/<indicator>.md`) | **none** | owner session | Needs reading defaults/plots/precision in our own account |
| **E-3** | CP-2 value probes, ≥5 per Tier-1 study | **partial** | E-2 | One synthetic fixture only; **no real-session probe yet** |
| **E-4** | CP-3 edge-case probes → closes `conventions.md` | **blocked** | E-3 | Four conventions still `open-question` (seeding, VWAP typical price, session reset, ADX zero-DI) |
| **E-5** | CP-4 specs (`specs/<indicator>.md` + JSON mirror) | **none** | E-4 | `fixtures/synthetic-btc-like-1h.json` already points at `specs/sma.md`, which does not exist |
| **E-6** | CP-5 `bars`/session module (sessions, intervals, gaps) | **none** | E-4 | Mirror TV's own split (`studylib.sdk`) — see the architecture page §4 |
| **E-7** | CP-6 unit tests for ATR/ADX/Supertrend/Ichimoku | **partial** | — | Only invariants today (range, DI ≥ 0, band sides); no reference values |
| **E-8** | CP-7 parity harness (`parity/run.py` → report) | **none** | E-3, E-1 | Contract is written in `parity/README.md`; no code |
| **E-9** | CP-8 parity pass, Tier 1 | **none** | E-8 | **No indicator is verified against anything yet** |
| **E-10** | Display-precision policy (2 dp vs full double) | **blocked** | owner | Decides the tolerance every fixture will carry |
| **E-11** | Study-limit policy layer (free = 2 studies is *their* number) | **none** | — | Ours is a product decision, not a cloned one; keep it outside `compute()` |

## B. Chart UI (Path B rebuild)

| ID | Feature | Status | Depends on | Notes |
|---|---|---|---|---|
| **U-1** | Candles, volume, pan/zoom/crosshair | **on-ui** | — | Apache-2.0 renderer, vendored with licence |
| **U-2** | 20 studies, add/remove, per-instance settings | **on-ui** | — | Chips open the generated dialog |
| **U-3** | Settings dialog generated from input schema | **on-ui** | — | `ui/src/settings.js`; add an input → a control appears |
| **U-4** | Horizontal line + trendline drawings | **on-ui** | — | Own SVG layer, re-projected on pan/zoom/resize |
| **U-5** | Oscillator pane with synced time scale + pinned range | **on-ui** | — | v4 has no pane API; second chart, two-way sync |
| **U-6** | Templates / named presets | **none** | — | Persist settings to `localStorage`, export/import JSON |
| **U-7** | Settings persistence across reload | **none** | U-6 | Arguably more valuable than templates |
| **U-8** | Fibonacci retracement tool | **none** | U-4 | Same projection path as the trendline |
| **U-9** | Ray, rectangle, text, measure tools | **none** | U-4 | |
| **U-10** | Chart-type switcher (line/area/bars) | **none** | — | Renderer supports it |
| **U-11** | Compare/symbol overlay | **none** | — | Needs a second series scaled to % |
| **U-12** | Live ticks (`subscribeBars`-style, proxied WS) | **none** | — | Public Binance stream via our server, one origin |
| **U-13** | Multi-symbol picker beyond BTC/ETH/SOL | **partial** | owner | Which four, and which default interval |
| **U-14** | Mobile layout pass | **partial** | — | Toolbar scrolls; legend overlaps at narrow widths |
| **U-15** | Real screenshot / visual regression | **blocked** | environment | Playwright CDN blocked here; needs a browser or CI runner with one |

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
| **P-3** | PR #8 review + merge | **review** | owner | CI green, mergeable |
| **P-4** | `specs/README.md` promise vs reality | **partial** | E-5 | The README lists files that do not exist yet; either write them or mark them `planned` |
| **P-5** | `THIRD-PARTY-NOTICE` for the vendored renderer | **partial** | — | Licence text sits beside the file; a notice file is the CP-10 requirement |
| **P-6** | CI job that runs the project's own gates | **none** | — | The repo gate does not run `node --test` today; PR #8's green is the repo gate, not ours |
| **P-7** | Screenshot/visual check in CI | **none** | U-15 | |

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
