# STATUS — indicator-engine

**Date:** 2026-12-02 · **Next:** CP-1 · **Branch:** `arena/9297a0a2-dionysus`
**Last merged:** `e0a9a76` (PR #9) — the engine itself landed in `d87c77e` (PR #8).

## Where the project stands

CP-0, CP-4 and the CP-7 harness are done, the chart runs, and the layer under
every cumulative study now exists. **20 studies** are implemented on our own
renderer, **11 studies have written specs** (`specs/*.md` + JSON mirrors) with
**cross-implementation fixtures**, and **`src/bars.js`** (`E-6`) builds bars,
reports gaps and answers "where does the session start" — including overnight
windows and both 2026 DST changes. **123 tests** green; units, contract, session,
schema, docs and backlog gates all pass, and `npm run check` is clean locally
(smoke 39 assertions, parity self-test 9, 5 golden scenes at 0/504,000 px).

The one thing that has **not** moved is external truth: every expectation in
`fixtures/` is either synthetic or computed by our own second implementation. So
the parity harness reports `scope: self-consistency`, deliberately, and will keep
doing so until an external probe exists (`E-3`). Nothing in this session changed
that, and the session layer is arithmetic, not evidence: it says *where* a reset
happens, not that a real chart resets there.

## Last actions taken

| Action | Result |
|---|---|
| Verified the Windows-msix vs Linux-deb claim | Substantially true; Windows-is-more-inspectable is wrong, Linux is. See [docs/verification-2026-11-30.md](docs/verification-2026-11-30.md) |
| Attempted to fetch the two TradingView packages | Not possible: egress filter blocks `tvd-packages.tradingview.com` (TLS reset). See [docs/dispatch-2026-11-30.md](docs/dispatch-2026-11-30.md) |
| Declined asset extraction and commit | Same page, "Declined" table |
| Built CP-0 skeleton | `schemas/`, `tools/`, `fixtures/`, `docs/`, `specs/`, `src/indicators/`, `tests/`, `parity/` |
| Inspected the owner's Drive archive (`source.7z.001…011`, 263 MB → 843 MB) | Extracted to `/tmp` only. MSIX + deb + expanded Android base APK. **Neither desktop artifact contains the indicator code** — the shell loads `tradingview.com`. Findings: [docs/artifact-inspection-2026-11-30.md](docs/artifact-inspection-2026-11-30.md) |
| Path B, rebuilt from scratch | Owner chose to rebuild rather than license Advanced Charts. Added: **20 studies** (SMA/EMA/WMA/HMA/VWMA, BB/KC/Donchian, RSI/Stoch/MACD/CCI/%R/Momentum/ROC, ADX+DMI/Supertrend/Ichimoku(4 lines)/ATR/VWAP), a **generated settings dialog**, and **drawing tools** (horizontal + trendline on our own SVG layer). 41 tests green. |
| Made the chart runnable offline | Exchange hosts are blocked from this sandbox, so `/api/klines` falls back to a committed synthetic fixture and flags it end-to-end (`SYNTH` badge + status line). Oscillator pane added with two-way time-scale sync. |
| Built the first running chart (`ui/`) | TradingView's Apache-2.0 `lightweight-charts` 4.2.3 (vendored with licence) + our own toolbar/legend/CSS + a UDF data feed over public Binance candles. SMA/EMA/BB/RSI/MACD computed from published math; 9 new indicator tests green. Recipe: [docs/ui-recipe-2026-11-30.md](docs/ui-recipe-2026-11-30.md) |
| Researched how TV actually works from the artifacts | [docs/how-tradingview-works-2026-11-30.md](docs/how-tradingview-works-2026-11-30.md): desktop = thin sandboxed shell (3 IPC-backed globals, 13 channels, zero study code); Android = native Compose + protocol clients, and its only study-named package (`studylib.sdk`, 62 classes) is the **bar/session layer**, not indicators; entitlements ship as `benefits.json` data (free = 2 indicators, 5,000 bars) |
| Wrote the 7 Tier-1 specs (`E-5`) | `specs/{sma,ema,rsi,macd,bb,atr,vwap}.{md,json}` — inputs, outputs, warm-up, algorithm steps, each tagged with its evidence class, plus the open convention questions (EMA seed, MACD signal smoothing, BB stdev denominator, VWAP typical price and session reset) |
| Built the parity harness (`E-8`) | `parity/run.mjs` refuses `source.kind: engine-self`, blocks unimplemented studies, takes tolerance from the fixture only, writes a schema-valid report and exits non-zero on failure. Green: **7/7 studies, 62/62 values**, max \|err\| 4.9e-7 |
| Added the honesty guard | The report carries `scope` and `external_probes`; a run with no external source can only reach `self-consistent`, never `pass`, and the console prints a note saying so |
| Wired persistence and presets (`U-6`, `U-7`) | `ui/src/persist.js` — versioned `localStorage` key, named presets, JSON export/import, corrupt-store defence. Restored on load, saved on change, save/delete/pick in the header |
| Added ray, rectangle and measure tools (`U-9`) | `ui/src/drawings.js`; measure shows Δprice, % and bar count from the timeframe |
| Added a pixel regression gate on top of the sibling renderer | The renderer answers "did anything get painted"; `workbench/projects/indicator-engine/tools/visual-regression.mjs` answers "is it the same picture as last time" — five scenes, deterministic to 0/504,000 px, failing at 7.1% when candle colours change. [docs/screenshots-2026-11-30.md](docs/screenshots-2026-11-30.md) |
| Got rendered pixels without a browser | `@napi-rs/canvas` (prebuilt Skia) + `@resvg/resvg-js` plugged into the jsdom harness: the real chart rasterises to PNG. Five deterministic golden scenes, a 0.2% pixel budget, and a proof that the gate fails when candle colours change (4.3–4.8% of pixels). See [docs/screenshots-2026-11-30.md](docs/screenshots-2026-11-30.md) |
| Proved the parity gate both ways | `workbench/projects/indicator-engine/tools/parity-selftest.mjs`: a matching external probe → `parity: PASS`; the same probe with values off by 5 → `FAIL` exit 1; synthetic-only → `self-consistent`; an external fixture for an unimplemented study **cannot** promote the scope. The harness also no longer mistakes a report JSON dropped in `fixtures/` for a fixture |
| Wrote the Tier-2 specs | `stoch`, `adx`, `supertrend`, `ichimoku` — 11 specs in total. Deliberately **no fixtures** for ADX/Supertrend/Ichimoku: the published variants (flip rule, displacement axis, RMA seed) differ enough that a self-built fixture would record our choices as facts. The disagreement is written into each spec's open questions instead |
| Added Fibonacci, text, chart types, and a headless UI test | `U-8`, `U-17`, `U-10`: Fibonacci retracement (7 rungs, labelled with prices), text labels, and a candles/hollow/bars/line switcher that rebuilds the price series without reloading. `workbench/projects/indicator-engine/tools/smoke-ui.mjs` boots the real page in jsdom and drives it — **it found two real defects on first run** (a global `Event` used as a change signal, and a bare `prompt` call). See [docs/smoke-test-2026-11-30.md](docs/smoke-test-2026-11-30.md) |
| Added `THIRD-PARTY-NOTICE.md` and our own CI (`P-5`, `P-6`) | Notice names the single Apache-2.0 component and the four things excluded; `.github/workflows/indicator-engine.yml` runs tests, schemas, docs, backlog, parity-report validation and a "no proprietary artifact tracked" check |
| Corrected three claims in the verification | Electron **45.2.1/Chrome 156** (not 41); the **MSIX is the more readable** artifact (9.0 MB source map vs none in the deb); the **Android chart is native Compose** (111 androidx markers) |
| Landed this project on `dionysus` | PR #8 merged 2026-12-01 as `d87c77e`; the two October branches (`opera-sync-export`, `binance-intel`) ported forward in PR #9, merged 2026-12-02 as `e0a9a76` |
| Reconciled the tracking docs with what is actually merged | `P-3` said `review` for a merged PR, `E-1` claimed 41 tests, `U-10` said `none` while the UI shipped four chart types, `STATUS`/`SESSION_HANDOFF` were dated to a branch that no longer exists. All corrected; this row exists so the next reader does not trust a stale tick again |
| Built the session layer (`E-6`) | [`src/bars.js`](src/bars.js) + 32 tests: interval parsing and epoch-anchored buckets, tick→OHLCV aggregation that invents no bar, gap reporting with a cross-session flag, session specs for equities / overnight futures / 24-7 crypto, `sessionResetIndex`, chart adapters. Write-up: [docs/sessions-2026-12-02.md](docs/sessions-2026-12-02.md); it closes the "VWAP reset boundary" row in `docs/conventions.md` §4 |

## Documents for the next session

| Doc | Purpose |
|---|---|
| [SESSION_HANDOFF.md](SESSION_HANDOFF.md) | what happened, the seven decisions **written but not reviewed** (`R-1`…`R-7`), what is not done, where the evidence lives |
| [BACKLOG.md](BACKLOG.md) | 43 items with IDs and a status legend; `E-` engine, `U-` UI, `D-` data, `P-` process. Checked by `workbench/projects/indicator-engine/tools/check_backlog.py` |
| [docs/sessions-2026-12-02.md](docs/sessions-2026-12-02.md) | the session/interval layer: what it proves (DST, overnight windows, reset points), what it deliberately does not |
| [PLAN.md](PLAN.md) | the checkpoint gates |

> Owner-facing state: **merged.** `d87c77e` (PR #8) and `e0a9a76` (PR #9) are on
> `dionysus`. Specs, the parity harness and the session layer exist (`E-5`, `E-8`,
> `E-6` done), but **no indicator is verified against anything outside this
> repository** (`E-9` blocked on `E-3`), and the rendered HTML/CSS chrome has still
> never been seen by a human (`U-15`) — the chart *content* is pixel-gated, the
> page around it is not.

## Gates you can run right now

```sh
cd workbench/projects/indicator-engine
python3 tools/validate_schemas.py --selftest
python3 tools/check_docs.py
python3 tools/check_backlog.py
node --test tests/*.test.js          # 85 tests
node --test tests/bars.test.js       # the session layer, 32 tests
node tools/smoke-ui.mjs              # boots the page in jsdom, 39 assertions
node tools/visual-regression.mjs     # rendered-pixel goldens (no browser)
node parity/run.mjs                  # 7/7 studies, self-consistent
node ui/server.mjs                   # then open the preview
npm run check                        # all of the above in one command
```

## Open questions for the owner

1. **Probe consent.** If you want values from your own session committed as
   fixtures, say so; each one needs `consented_by_owner: true` and a plan tier,
   and goes in as a handful of reference points, not a dataset.
2. **Symbol and timeframe targets.** Which markets matter first? Binance spot
   `BTCUSDT` 1h is the cheap default (public, continuous, no session gaps). If you
   need equities or a session-reset behaviour, VWAP needs a trading-calendar
   decision early — tell me the exchange and session hours.
3. **Precision target.** Parity at the display precision (e.g. 2 dp) or at full
   double precision? Display precision is the honest target; full-precision
   equality across implementations is not achievable and chasing it wastes time.
4. **CP-R.** If you place an artifact in the workspace privately, the plan allows a
   *private read for one convention*, written up as a finding. Say whether you want
   that; nothing extracted would be committed.

## Not verifiable here

- Which studies the Android build computes locally (would need dex decompilation, which is out of scope).
- The Electron version inside the MSIX (no version string in its asar).
- Whether the Windows and Linux builds share an Electron version on this date.
- Android APK internal architecture.
- Any indicator's real behaviour beyond public documentation — that starts at CP-1.
