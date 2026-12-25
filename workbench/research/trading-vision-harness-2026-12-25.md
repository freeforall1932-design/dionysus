# Trading data, chart, vision and agent-harness research — 2026-12-25

**Question:** which existing GitHub projects can support a trading research harness that pulls data, draws charts, reads indicator shapes and numbers, and coordinates a model, and what should be built first?

**Status:** research complete; implementation not started.
**Dionysus base:** `603a0cabf4d6a16c53f4d5d5af3359123d287c1c`
**Evidence:** public GitHub metadata, READMEs and static source inspected on 2026-12-25. No live market data, model provider, credentials, order submission, or remote harness execution was used.

## Executive finding

No candidate inspected here is a verified drop-in implementation of all 11 timeframes, exact multi-year indicator-shape recall, live breaking-news reasoning, and vision-based chart interpretation.

The safest first milestone is a small offline vertical slice:

1. Load one asset's closed OHLCV bars from a committed fixture or an explicitly approved public source.
2. Compute a few deterministic indicators from the raw bars.
3. Produce both raw JSON and a chart image with candles, indicator lines, and annotations.
4. Let an analyst model read the image and the raw numbers, but return structured observations rather than a trade.
5. Run a deterministic reviewer that checks the numbers, timestamps, and causal cutoffs before anything is accepted.

Vision should be an additional interpretation channel, not the source of truth for prices or indicator values. The raw OHLCV and indicator arrays remain authoritative.

## The proposed “office and staff” flow

```text
Data worker -> Chart worker -> Analyst model -> Deterministic reviewer
   OHLCV         candles +       raw JSON +         causality and
   closed bars   lines + image   image + numbers    numeric checks
```

- **Data worker:** deterministic fetching, normalization, provenance, closed-bar handling, and gap reporting.
- **Chart worker:** deterministic candles, indicator plots, drawings, and image export.
- **Analyst model:** optional LLM/vision component that describes the shape and reads values, returning JSON with uncertainty and source references.
- **Reviewer:** deterministic validation against raw data; rejects lookahead, invented values, and unsupported signals.
- **Execution:** disabled in the first version. Paper mode comes only after the offline slice and validation pass.

This keeps the model as one worker in the office instead of making the model responsible for data fetching, chart rendering, and execution.

## Owner direction and model split — 2026-12-25

The latest owner direction is **synthetic/offline first**: build the data/chart
contract before any live fetch. BTC/USDT spot is a later candidate, not an approved
live source. The owner leans toward **Vibe-Trading** for later office evaluation;
a thin custom office and Odysseus remain options, with no adoption decision.

The requested model must be evaluated for candlestick/indicator capability. For
that requirement, [Kronos](https://github.com/shiyu-coder/Kronos) is a candidate
quantitative staff component: its README describes OHLCV tokenization and
Transformer forecasting, and the repository reports MIT licensing (inspected at
`67b630e67f6a18c9e9be918d9b4337c960db1e9a`). It does **not** establish
indicator-shape recall, chart vision, news interpretation, or support for all 11
timeframes. [STUMPY](https://github.com/stumpy-dev/stumpy) describes nearest-neighbor
motif/discord discovery (inspected at `bc093573a647acd6fda00cc3e5d45c118368af7f`);
it still needs past-only causal validation. A vision LLM may explain a chart, but
raw OHLCV and indicator arrays remain authoritative. News interpretation may be
the same staff role or a separate event-driven translator; that choice is open.
The answer also mentions a weeks/months holding preference while allowing day or
short-term trading; the horizon and Buy/Sell/Hold semantics remain open task `O-3`.

The detailed staff-role, source-adapter, and ordered-task proposal is recorded in
[the indicator-engine plan](../projects/indicator-engine/PLAN.md) §§7–9 and
[its backlog](../projects/indicator-engine/BACKLOG.md). The V2 draft was compared
with that plan in
[V2_PLAN_COMPARISON.md](../projects/indicator-engine/V2_PLAN_COMPARISON.md), then
reduced to a sanitized specification in
[V2_HARNESS_SPEC.md](../projects/indicator-engine/V2_HARNESS_SPEC.md); the full
paste and personal financial state were not archived. It remains a proposal:
the live asset/exchange, exact vision model, and harness have not been selected.

## Candidate findings from GitHub

| Candidate | Verified source facts | Fit and decision |
|---|---|---|
| [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) | MIT; FastAPI/React; research teams, runnable backtests, paper portfolios, API/MCP, charts, and an `analyze_image` attachment path are described in the README. Current `main` inspected at `47e1b89f3c5428e65f332a5e3d38603f652bc783`. | Closest existing “office” candidate. It needs a separate audit for the exact 11-timeframe, shape-recall, vision, and leakage requirements. Do not adopt it blindly. |
| [Odysseus upstream](https://github.com/odysseus-dev/odysseus) and [owner fork](https://github.com/freeforall1932-design/odysseus-fork-but-api-dev) | AGPL-3.0; self-hosted AI workspace with agents, tools, MCP, files, and local/API models. The fork's `docs/HERMES_HARNESS.md` describes a LiteLLM ReAct loop, bounded tools, pacing, PII handling, and architect/implementer/reviewer roles. Fork `main` inspected at `e5238b9258219f01eaca14bd9b993026892fbabd`. | Useful orchestration reference, not a trading data/vision harness. The fork is not a clean mirror of current upstream. Its key-rotation and rate-limit behavior is not approved for quota evasion; only bounded tool-loop and review ideas should be considered after owner review. |
| [dsh-Go fork](https://github.com/freeforall1932-design/dsh-Go-fork) | AGPL-3.0; community multi-agent client for mobile/desktop, with SSH/remote control, MCP/plugins, shared model channels, and optional device automation. Fork `main` inspected at `9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2`. | Too much remote-control and credential surface for the first harness. Do not install or enable it without a dedicated security review. |
| [PineTS](https://github.com/LuxAlgo/PineTS) | Pine Script v5/v6 runtime for JavaScript/TypeScript; executes indicator plots and supports multi-timeframe `request.security()`. AGPL-3.0 with a commercial-license option. `main` inspected at `607c95113eab4b450cdd329929504fe5f670ff43`. | Useful for running existing Pine indicators locally. It is a runtime, not an agent harness, data pipeline, or vision model. License review is required before reuse. |
| [DegenView](https://github.com/degenview/degenview) | GPL-3.0; charting, Pine Script v6, MCP, multiple markets, alerts, and paper trading are described in the README. `main` inspected at `8ed1884acd1a3ad26954a0ebcf1682ef08d449e3`. | Potential charting/UI reference or alternative front end. No verified exact indicator-shape recall or live-news model was found; it is not a drop-in answer. |
| AI-Supertrend community script | The inspected Pine copy is Pine v5 with an MPL-2.0 header and KNN inputs using SuperTrend, moving averages, RSI, CHOP, and PCA. A separate [Tea example](https://github.com/longsurf-ai/tea/tree/main/examples/strategy/ai-supertrend-knn) describes a KNN conversion. | This is a community indicator, not an official TradingView built-in or a vision model. Use only as a feature-engineering reference after checking provenance, license, and causal labels. |
| [NeuraLib](https://github.com/AlienAlgorithms/NeuraLib-A-Native-AI-and-Deep-Learning-Runtime-for-TradingView) | Pine Script v6 tensor and automatic-differentiation runtime for custom models inside TradingView. Its README states CC BY-NC-SA 4.0 for non-commercial use. `main` inspected at `fafb5d74fd4f613e31660a64779c42c292458878`. | Potentially useful for a custom Pine model, but the non-commercial license and the need for independent validation are material constraints. It is not an official built-in indicator. |
| [Lightweight Charts](https://github.com/tradingview/lightweight-charts) and [Vela](https://github.com/LuxAlgo/Vela) | Both repositories report Apache-2.0 licenses and provide chart-rendering foundations. | Optional rendering choices for the first vertical slice. The separate `deepentropy/lightweight-charts-indicators` repository reports no clear license assertion, so hold it pending license review. |

### Important corrections and boundaries

- The local [trading-stack manifest](../projects/trading-stack/manifest.json) pins Vibe-Trading at `c7cd7c46a82762206e60f6db00f437e9456f9cdd` (2026-12-11). Current upstream `main` is newer. Do not silently re-pin or replace the local pointer.
- The Odysseus fork documentation contains provider/key-pool and rate-limit behavior. This research does not approve credential rotation, quota evasion, or sending private market data to free endpoints.
- AI-Supertrend and NeuraLib are community Pine libraries/scripts, not official TradingView features. Their names should not be presented as built-in TradingView capabilities.
- The pasted commercial pricing audit was not used as verified pricing evidence. Official pricing and licenses must be checked before any paid subscription.

## Tasks — one at a time

| ID | Task | Acceptance gate | State |
|---|---|---|---|
| R-0 | Write this research handoff and register it in the workbench indexes. | This file exists; JSON/local-link checks pass; the root README checks pass. | **Done** |
| T-1 / F-1 | Define the first data contract and offline vertical slice. | Use the synthetic fixture first; closed bars, provenance, raw OHLCV JSON, two or three deterministic indicators, a chart image, and offline tests all work without credentials, live requests, or orders. Live asset/source remains `O-1`. | **Next** |
| T-2 | Add chart/vision evidence and numeric readout. | The analyst receives the image plus raw JSON and returns structured observations; a deterministic reviewer checks values and timestamps and marks uncertainty. Depends on T-1. | Blocked |
| T-3 | Add causal shape recall. | Past-only STUMPY/DTW/FAISS analogs, deduplication, purged walk-forward validation, and fee/slippage-aware labels. Depends on T-2. | Blocked |
| T-4 | Evaluate a harness integration in isolation. | Compare Vibe-Trading and the Odysseus Hermes pattern using bounded tools, paper mode, logs, and no live credentials. Depends on T-3. | Blocked |
| T-5 | Evaluate news and paid alternatives. | Official documentation, license, cost, privacy, and data-leakage review before any subscription or API key. Depends on T-4. | Blocked |

## Definition of done for the first working harness

A person can run one offline command and see: raw closed bars, computed indicator values, a chart image with lines, a structured analyst observation, and a reviewer verdict. The repository contains the fixture, source, tests, and run instructions. No live exchange, broker, credential, or order path is enabled.

## Not verifiable here

No live exchange or news feed, image-model accuracy, model-provider quota, remote repository execution, legal/license review, backtest performance, or real trading result was verified. GitHub default branches can change; the commit IDs above are the inspected revisions, not a claim about a future tip.
