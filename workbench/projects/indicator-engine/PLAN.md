# PLAN — Multi-Timeframe Trading Analysis System

**Status:** proposed plan; no implementation has been completed.

**Source:** [SESSION_HANDOFF.md](SESSION_HANDOFF.md)

**Date:** 2026-12-25

## 1. Core goal

Build or adopt a trading analysis and Buy/Sell/Hold signal model that evaluates
closed bars across `1mo`, `1w`, `1d`, `12h`, `8h`, `4h`, `2h`, `1h`, `30m`, `15m`,
and `5m`, combines indicators and cross-instrument context, recalls historical
patterns, and incorporates breaking-news context.

The handoff explicitly establishes that no single drop-in product or open-weight
model provides all of these capabilities. The preferred architecture is therefore
a hybrid pipeline rather than a single pretrained model.

## 2. Two-loop architecture

### Fast quantitative loop

Run on a short interval or on a new closed bar:

1. Load aligned OHLCV and indicator features for the target and correlated or
   leading instruments.
2. Evaluate StochRSI, RSI, MACD, EMA/Supertrend, ATR, Bollinger Bands, ADX, and
   volume-spike features as appropriate.
3. Search historical subsequences for similar indicator shapes using STUMPY, DTW,
   FAISS, or another explicitly evaluated approach.
4. Fuse pattern-recall features with multi-timeframe and cross-asset features in
   a candidate model such as LightGBM, CatBoost, TFT, Kronos, or TimesFM, selected
   through evidence rather than assumed suitability.

### Event-driven news loop

Trigger only on deduplicated new headlines or major cross-asset volatility events
(the handoff suggests a threshold above 2.5× ATR as a starting hypothesis). A
larger LLM translator may produce structured JSON with fields such as:

- `directional_bias`
- `catalyst_type`
- `urgency`
- `expected_half_life_mins`
- `regime_shift`

The resulting context must be cached with time decay and must not silently
replace quantitative validation.

## 3. Data and causality contract

These rules come from the handoff and are mandatory design constraints:

- Keep news publication time and ingestion/receipt time in separate fields; align
  event news by ingestion/receipt time.
- Record source, symbol, interval, timezone, bar-open time, bar-close time, and
  bar-close semantics in separate explicit fields for every dataset.
- Merge higher timeframes using only the last closed candle.
- Deduplicate overlapping candles in historical pattern recall.
- Use strict causal cutoffs so every analog comes from the past relative to the
  prediction point.
- Keep `1mo` and `1w` as regime filters; their limited candle counts make them
  unsuitable as independent intraday signals.

## 4. Validation requirements

Before any live use, evaluate the complete pipeline with:

- purged walk-forward validation;
- Triple-Barrier labels;
- round-trip fees, spread, and slippage;
- conflict handling when indicators disagree;
- dry-run/paper trading before considering execution; and
- explicit comparison against a simple baseline.

No performance claim is made by this plan.

## 5. Phases

| Phase | Deliverable | State |
|---|---|---|
| P0 | Confirm target asset, exchange, signal semantics, and adoption versus custom build | Owner decision pending |
| P1 | Build a causal, closed-bar multi-timeframe data pipeline | Not started |
| P2 | Implement and test indicator and cross-instrument features | Not started |
| P3 | Prototype historical pattern recall with past-only analogs | Not started |
| P4 | Add deduplicated news ingestion and structured translator output | Not started |
| P5 | Run purged walk-forward and fee/slippage-aware validation | Not started |
| P6 | Dry-run the selected architecture before any live execution | Not started |

## 6. Adoption candidates

The handoff catalogues Freqtrade + FreqAI, NautilusTrader, QuantConnect LEAN,
OctoBot, TradingAgents/TauricResearch, FinRL, Qlib, Kronos, TimesFM, STUMPY/DTW/
FAISS, and other frameworks. Their licenses, asset coverage, data requirements,
and maintenance costs must be checked before adoption. The full comparison and
its caveats are in [SESSION_HANDOFF.md](SESSION_HANDOFF.md).

## 7. Office and staff operating model (proposal — 2026-12-25)

The **office is a deterministic local orchestrator, not an LLM**. It owns the
data contract, permissions, logs, and the rule that no model can submit an
order. The first version can be a small CLI/service with MCP tools; no Odysseus,
Vibe-Trading, or dsh-Go installation is required for the first offline slice.

| Staff member | Implementation | Input → output | Model? |
|---|---|---|---|
| Data clerk | Source adapters, immutable raw store, normalization, provenance | OHLCV/news → normalized closed bars + source metadata | No |
| Chart clerk | Deterministic renderer | Bars + indicator arrays → PNG/SVG with candles and lines | No |
| Quantitative analyst | Python indicators and, later, STUMPY/DTW/vector search | Bars → features and past-only analogs | No initially |
| Vision analyst | Optional vision-capable model served by Ollama, LM Studio, or a compatible API | Chart PNG + compact numeric JSON → structured observations with uncertainty | Yes |
| News translator | Optional text model, triggered only by new/deduplicated headlines | Headline + receipt/publication times → structured context | Yes, event-driven |
| Reviewer | Deterministic validator | Model observations + raw arrays → accept/reject/uncertainty verdict | No |
| Execution clerk | Paper/research mode only after validation | Validated report → simulated result | **Disabled initially** |

A vision-capable Qwen2.5-VL or LLaVA-family model is a **candidate example only**,
not a selected or tested model. The owner must choose a model after checking its
model card, license, image-input support, local hardware, and harness compatibility.
The existing `binance-intel` OpenAI-compatible client and the local-model presets
documented in earlier Odysseus research are reusable adapter patterns, not proof
of an installed integration. Vibe-Trading is the leading evaluation candidate, not
an adopted or validated harness. Its README describes API/MCP and an image-attachment
path, but candlestick/indicator-shape and vision-model capability still require a
separate audit. Odysseus is a self-hosted workspace with local/API model options
(AGPL-3.0; its fork also contains a Hermes reference). Neither is installed or
validated here. dsh-Go's remote-control surface is not appropriate for the first
harness.

**No manual data handoff:** after the owner approves a live source (`O-1`), the
data clerk must acquire approved OHLCV/news directly and pass artifact references
through the office's local tools/API to the chart, quantitative, vision/news, and
reviewer staff. The user must not need to download, upload, paste, or manually
transfer data between steps. The offline fixture must exercise the same artifact
interface before any live request.

**Owner direction recorded 2026-12-25 (evaluation preferences, not trade
instructions):** start with a synthetic offline fixture; BTC/USDT spot is a later
candidate only. Vibe-Trading is the leading office evaluation candidate, while
custom and Odysseus remain options. The model must be evaluated for
candlestick/indicator capability, and news may be handled by the same staff role
or a separate event-driven translator. The intended holding horizon is primarily
weeks/months, while day/short-term trading remains in scope; exact horizon and
Buy/Sell/Hold semantics remain open task `O-3`.

For the candlestick requirement, [Kronos](https://github.com/shiyu-coder/Kronos)
is a candidate quantitative component, not a complete answer. Its README describes
OHLCV tokenization and Transformer forecasting; it does not establish indicator
shape recall, vision, news interpretation, or all 11 timeframes. STUMPY is a
candidate for nearest-neighbor motif/discord discovery, with causal validation
still required. A vision LLM can explain a chart, but deterministic indicator
arrays remain the numeric authority. No specific model has been selected or run.

## 8. Raw data acquisition and processing (proposal)

### Start offline

Use a small committed synthetic fixture for the first data contract and chart test
(BACKLOG `F-1`). BTC/USDT spot is a later candidate only; no live source is
approved. The fixture must use the same artifact handoff interface planned for
automatic acquisition and staff coordination. Do not make a live request until the
fixture and contract are accepted and the owner confirms `O-1`.

### Candidate public sources after `O-1`

| Market | Candidate source | Required verification before use |
|---|---|---|
| Crypto spot | Binance Spot public `GET /api/v3/klines`; historical `data.binance.vision` bulk archives | Symbol/interval coverage, rate limits, timestamp units, UTC/timezone, archive layout, current terms |
| Crypto USD-M futures | Binance USD-M `GET /fapi/v1/klines` | Contract versus index/mark price, funding, session and bar-close semantics |
| Equities/ETFs | Official exchange data, a maintained Stooq/Yahoo client, or Fincept's free Data API | Account/terms, corporate actions, session calendar, interval coverage; paid hosted MCP is not assumed |
| News | Official RSS/Atom feeds and SEC EDGAR for US filings | Source list, receipt versus publication time, deduplication, terms and licensing |

The existing `binance-intel` project is a useful reference: its endpoint registry
already describes spot and futures kline adapters and its indicator functions are
pure Python. Its README explicitly says no live Binance call was verified in that
sandbox. Reuse the adapter pattern; do not claim a live connection.

Do not blindly make eleven independent requests. Establish canonical closed bars,
then derive or fetch higher timeframes with explicit timezone and session rules.
For 24/7 crypto, use a suitable intraday base plus daily history; for equities,
use session-aware aggregation. Keep `1mo` and `1w` as regime filters, not
independent intraday signals. Related instruments need an explicit symbol list,
UTC/session alignment, and a recorded correlation window.

Store raw JSON/CSV immutably, normalized bars separately, indicator arrays as
separate artifacts, and news as JSONL with `received_at`, `published_at`,
`source_url`, and a content hash. Normalized bars must separately retain
`bar_open_at` and `bar_close_at` plus timezone. A model receives compact evidence,
not raw credential or unrestricted network access.

## 9. Task order and owner decisions

1. `F-1`: build the synthetic offline fixture and data/chart contract; no live request.
   Use the same artifact interface planned for automatic acquisition and staff handoff.
2. `D-1`/`D-2`: test the offline closed-bar contract, canonical timeframe
   aggregation, related-instrument alignment, and provenance.
3. `Q-1`: add a small deterministic indicator set and chart/reviewer tests.
4. `E-1`: define the machine-readable evidence, separate timestamp, image-inventory,
   transcription, and reviewer-verdict contracts.
5. `O-1`/`O-3`: only after the offline gate, confirm the live target asset/exchange
   and holding/signal semantics; BTC/USDT spot remains a later candidate, not an
   approved live source.
6. Research `T-2`/`S-2`: add the vision analyst and select a model/harness only
   after the offline slice works; evaluate Kronos/STUMPY for the quantitative
   candlestick/pattern roles rather than assuming a vision LLM can do them.
7. Add news, pattern recall, walk-forward validation, and paper mode later; complete
   `V-3` for scorecard/track-record sample-size, calibration, cost, and drawdown
   checks before making performance claims.

This is a proposed operating model, not an implemented harness or a trading
signal. No live market data, model, credentials, or execution has been tested.

The explicit V2 review is recorded in
[V2_PLAN_COMPARISON.md](V2_PLAN_COMPARISON.md), followed by the sanitized generic
agent contract in [V2_HARNESS_SPEC.md](V2_HARNESS_SPEC.md). Both exclude personal
financial state and do not replace the `F-1` offline-first task or authorize live access.
