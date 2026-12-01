# STATUS — indicator-engine

**Date:** 2026-11-30 · **Next:** CP-1 · **Branch:** `arena/fdb116c6-dionysus`

## Where the project stands

CP-0 is done. There is a skeleton, three JSON Schemas, a stdlib validator that
can fail, a documentation consistency check, and one synthetic example fixture.
No indicator has been catalogued, probed, specified or implemented yet — that is
CP-1 through CP-6.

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
| Corrected three claims in the verification | Electron **45.2.1/Chrome 156** (not 41); the **MSIX is the more readable** artifact (9.0 MB source map vs none in the deb); the **Android chart is native Compose** (111 androidx markers) |

## Documents for the next session

| Doc | Purpose |
|---|---|
| [SESSION_HANDOFF.md](SESSION_HANDOFF.md) | what happened, the seven decisions **written but not reviewed** (`R-1`…`R-7`), what is not done, where the evidence lives |
| [BACKLOG.md](BACKLOG.md) | 38 items with IDs and a status legend; `E-` engine, `U-` UI, `D-` data, `P-` process. Checked by `workbench/projects/indicator-engine/tools/check_backlog.py` |
| [PLAN.md](PLAN.md) | the checkpoint gates |

> Owner-facing state: **PR #8 is open and green; nothing is merged.** Nothing in
> `specs/` has been written, no indicator is verified against real probes, and
> the parity harness does not exist — those are `E-5`, `E-8`, `E-9`.

## Gates you can run right now

```sh
cd workbench/projects/indicator-engine
python3 tools/validate_schemas.py --selftest
python3 tools/check_docs.py
python3 tools/check_backlog.py
node --test tests/*.test.js
node ui/server.mjs          # then open the preview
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
