# Multi-Timeframe Indicator + Pattern-Recall + News Trading System
## Complete Options Catalog (Free, Open-Source & Paid) & Session Handoff Context

*Last updated: December 26, 2026*

---

## 1. Session Handoff Context (What You Actually Want)

If you continue this project in a new chat or hand it to a developer/coding agent, paste this section as context:

### Core Goal
Build or adopt a **24/7-style trading analysis and Buy/Sell/Hold signal model** that:
1. **Reads across 11 timeframes simultaneously:**
   `1mo`, `1w`, `1d`, `12h`, `8h`, `4h`, `2h`, `1h`, `30m`, `15m`, `5m` (evaluating on closed bars, e.g., every `5m` or `15m` plus event-driven interrupts for breaking news).
2. **Uses multiple technical indicators + cross-instrument context:**
   Not a single chart in isolation—reads indicators (StochRSI, RSI, MACD, EMA/Supertrend, ATR, Bollinger, ADX, volume spikes) across the target asset *and* correlated/leading instruments.
3. **Performs historical pattern recall ("have I seen this before?"):**
   Looks at the *candle-by-candle numerical shape* of indicators (e.g., StochRSI `%K/%D` sequence on `1d` or `4h`) across multi-year history, finds the most similar past patterns, and checks whether they resolved bullish or bearish—*while* handling conflicts when multiple indicators are split green vs. red.
4. **Incorporates news and situational awareness:**
   Either natively trained on news + indicators, OR uses a **bigger/more competent LLM ("teacher/translator")** to interpret breaking news/macro situations into structured JSON tags (`directional_bias`, `catalyst_type`, `urgency`, `expected_half_life_mins`, `regime_shift`) that condition or override the indicator model.
5. **Budget preference:** Strongly interested in **free / open-source ($0 software)** options, while keeping a complete reference of paid/commercial platforms for comparison.

### Key Architectural Reality Established in This Session
* **No single drop-in premade product or open-weight LLM** combines all 11 timeframes + exact multi-year indicator-shape recall + live breaking-news reasoning out of the box.
* **Best practical architecture:** A **two-tier / hybrid pipeline** (decoupling **offline training** from **live dual-clock inference**):
  1. **Pattern-Recall + Quantitative Core (Fast Loop, ms–1s):** Per-tier historical subsequence search (`STUMPY` / `DTW` / vector index) + multi-TF indicators + cross-instrument features + LightGBM/CatBoost/TFT (or `Kronos`/`TimesFM 3.0` + fusion).
  2. **Bigger LLM Translator (Event-Driven Loop):** Fires *only* on new deduplicated headlines or major cross-asset volatility spikes (>2.5× ATR), outputting cached time-decaying JSON.
* **Non-negotiable anti-leakage rules:**
  1. Align news by **ingestion/receipt time**, not publication time.
  2. Merge higher timeframes (`15m`–`1mo`) using **only the last closed candle**.
  3. Deduplicate overlapping candles in historical pattern recall and apply strict **causal cutoffs** (past analogs only).
  4. Use **purged walk-forward validation** and **Triple-Barrier labels** clearing round-trip fees + spread + slippage.
  5. Keep `1mo`/`1w` as **regime filters** (only ~96 `1mo` and ~417 `1w` candles in 8 years of 24/7 crypto).

---

## 2. Truly $0 Open-Source Frameworks & Pre-Trained Models (Self-Hosted)

No subscriptions or artificial caps (only local compute, hosting, or optional BYOK LLM API fees).

| Name | Category | Multi-TF / Multi-Asset | Indicator / Pattern Recall | News / LLM Integration | Pros | Cons |
|---|---|---|---|---|---|---|
| **Freqtrade + FreqAI** | Live Bot + ML Engine (Python, GPL-3.0) | **Yes** (`include_timeframes` + `include_corr_pairlist`) | Rolling ML retraining (`LightGBM`, `XGBoost`, `CatBoost`, PyTorch, RL) + **`DI_values` dissimilarity index** ("have I seen this before?") | Manual hook (must inject LLM news JSON into feature table) | Best `$0` crypto execution + ML foundation; built-in `lookahead-analysis`, dry-run, WebUI, Telegram, 2 GB RAM min | Crypto-only; requires Python 3.12+/Docker; no built-in news/LLM reader |
| **NautilusTrader** | Institutional Production Engine | **Multi-asset** (crypto, equities, FX, futures) | Bring your own ML / pattern-recall pipeline | Bring your own | Ultra-fast, serious production execution, active maintenance | Steep learning curve; not plug-and-play for beginners |
| **QuantConnect LEAN** | Full-Stack Quant Platform (Apache-2.0) | **Multi-asset** (stocks, options, futures, FX, crypto) | Python/C# indicators + custom ML + free cloud backtesting | External data / custom integrations | Broadest multi-asset ecosystem; free cloud backtesting + live broker support | Cloud live tiers & premium datasets cost extra; steeper ecosystem curve |
| **OctoBot** | Visual Bot + LLM Mode (Python/Docker) | Multi-exchange crypto (15+ exchanges) | Grid, DCA, TA webhooks | **Built-in ChatGPT / local Ollama LLM mode** | Easiest no-code/low-code UI + Telegram; self-hosted `$0` | Prompting only (not multi-year pattern-recall ML); small review footprint |
| **TauricResearch / TradingAgents** | Multi-Agent LLM Terminal (Apache-2.0) | Equities/macro (community forks add crypto) | Quant agent reads technicals, correlations, beta | **Yes** — Macro, News/Sentiment, Risk specialist agents; BYOK / Ollama / vLLM | True multi-agent news + technical synthesis | **Research only** (no trade execution); slow for 5m loops; Tauric key needed for some bundled news/filings |
| **FinRL / FinRL-X** | RL Trading Framework (Apache-2.0) | Equities & simulated multi-asset | DQN, PPO, A2C, SAC RL agents; `FinRL-X` adds modular risk overlay | `benstaf/FinRL_DeepSeek` adds LLM news sentiment/risk scores (daily Nasdaq-100) | Strong starting point for RL & research; MIT/Apache-2.0 | RL policies are unstable live; `FinRL_DeepSeek` retraining is heavy (recommends 128 GB RAM CPU) |
| **Microsoft Qlib** | Quant ML Research (MIT) | Primarily equities | 40+ built-in ML models + LLM factor discovery (`RD-Agent`) | Custom factor ingestion | Massive research toolkit & active Microsoft backing | **Research only** (generates predictions, does not execute trades) |
| **NeoQuasar / Kronos** (`mini` 4.1M, `small` 24.7M, `base` 102.3M) | Open K-line Foundation Model (MIT) | Multi-horizon incl. **5m–1d** (stocks & crypto) | Pure OHLCV candlestick sequence modeling | **None** (blind to news) | Fast on laptop GPU/CPU; public fine-tuning scripts | Price/volume only; no built-in news or live execution UI |
| **TimesFM 3.0** | Time-Series Foundation Model (Aug 2026) | Multivariate + covariates | Strong multi-series forecasting | Supports covariates (must supply news series) | Native multivariate + covariate support | Non-commercial weights license (`timesfm-non-commercial-license-v1.0`); heavier than `Kronos` |
| **STUMPY / DTW / FAISS** | Pattern-Recall Libraries | Any (time-series agnostic) | Exact **multi-dimensional subsequence motif search** (`mstump`, `gpu_stump`) | Condition/filter analogs externally | Solves exact candle-by-candle indicator shape recall cleanly | Must be wired into your own Python data pipeline |
| **FinGPT-Forecaster** (`dow30_llama2-7b_lora`) | Open Financial LLM (HF) | **Weekly** Dow 30 US stocks | Basic price changes | **Yes** (company news + basic financials) | Open LoRA weights; generates structured outlook text | Weekly equities only; not a 5m–1d technical indicator engine |
| **SUFE-AIFLM-Lab / Fin-R1** | Open 7B Financial Reasoning LLM | General finance | Financial math/reasoning | Text-based reasoning | Strong open 7B (`Qwen2.5-7B-Instruct` base) | Not trained for live intraday trade timing |
| **Jesse / VectorBT / Lumibot / Backtrader** | Backtesting & Strategy Engines | Crypto (`Jesse`), multi-asset (`VectorBT`, `Lumibot`) | Fast parameter sweeps (`VectorBT`) & Python backtests | Bring your own | Great for rapid indicator hypothesis testing | `VectorBT` has no live trading; `Jesse` live tier is paid; `Backtrader` is dated/avoid for new builds |
| **Experimental HF Repos** (`afzalur/Qwen-Market-Prediction-Model`, `kbatyshchev/thesis-llm-financial-forecaster`) | Community/Thesis Uploads | NIFTY 50 (`afzalur`); select stocks/crypto (`kbatyshchev`) | Technicals (`afzalur`); BERT+headlines (`kbatyshchev`) | Minimal/experimental | Free to inspect as code references | Unbenchmarked / low trust—do not deploy live without full validation |

---

## 3. Free Tiers of Commercial Platforms (Zero Code, Hard Caps)

| Platform | Free Allowance | Key Limits on Free Tier | Best Use |
|---|---|---|---|
| **TradingView Basic** | `$0` — global screener + **26-indicator Technical Ratings** summary (incl. StochRSI, RSI, ADX, Ichimoku) | 2 indicators/chart, 1 chart/tab, **daily-only replay**, ads, ratings show *current/past state* (no predictions or news) | Quick manual multi-TF confluence check |
| **altFINS Free API / Basic** | `$0` — **1,000 credits/mo**, 30 req/min, 150+ indicators, 130+ signals, 26 AI chart patterns, **free MCP server** | Only **1 month of history** (no multi-year recall); credits burn per symbol | Connecting an external LLM via MCP on demand |
| **Danelfin Free** | `$0` — **10 stock/ETF reports/mo** (Technical + Fundamental + Sentiment AI score), top-10 lists, 1 portfolio (5 tickers) | Stocks & ETFs only (no crypto); **~3-month horizon** | Longer-term US/EU equity screening |
| **Tickeron Beginner** | `$0` — basic portfolio, limited pattern recognition, limited AI insights/scans | **No intraday AI Robots (5m/15m/60m)**, no Daily Signals | Previewing classical chart-pattern UI |
| **AInvest (Aime)** | `$0` tiered plan — conversational AI stock & crypto analysis with backtest access | Advanced scanning/limits gated behind paid tiers | Quick conversational Q&A on tickers |
| **Intellectia.AI** | Partial free tier — daily pre-market picks & technical analysis | Full real-time momentum alerts gated | Light daily stock research |

---

## 4. Paid Commercial Platforms (Reference Comparison)

| Platform | Approximate Pricing *(2026)* | Asset Coverage | Core Strength | Gap vs. Your Spec |
|---|---|---|---|---|
| **Tickeron** | `$60/yr` daily signals; `~$30–$90/mo` pattern/screener modules; `$80–$250+/mo` AI Robots | Stocks, ETFs, FX, Crypto | Classical chart pattern odds + `5m`/`15m`/`60m` AI Robots + Time Machine replay | Classical patterns only; no custom 11-TF StochRSI recall or deep news LLM |
| **altFINS Paid / API** | From `~$20/mo` app; API: `Startup $99/mo`, `Standard $299/mo`, `Pro $699/mo` | 2,000+ crypto, 500 stocks, 25 FX | 150+ indicators, multi-TF screeners (`15m, 1h, 4h, 12h, 1d`), AI Trade Setups, MCP | Missing `5m/2h/8h/1w/1mo` setup intervals; no custom news-trained model |
| **TrendSpider** | `~$52–$59/mo` annual (`~$82–$321/mo` monthly list); Sidekick AI add-on `$49–$349/mo` | Stocks, ETFs, FX, Crypto, Futures | Automated multi-TF technicals, 200+ indicators, bots, backtester | Rule-based TA confluence—not historical oscillator-shape recall or breaking-news ML |
| **Trade Ideas (Holly AI)** | `$127/mo` Standard; `$254/mo` Premium (AI Signals) | **U.S. stocks only** | 70+ overnight-tested algorithms emitting live intraday setups (`1m–60m`) | No crypto/FX; Windows-centric; no LLM news comprehension |
| **Kavout (Kai Score / InvestGPT)** | Custom enterprise/plan pricing | US stocks, ETFs, crypto (11,000+ instruments) | Institutional-grade quantitative daily scoring + `InvestGPT` | Daily scoring focus; custom pricing; no free tier |
| **3Commas / Pionex** | Free tier / paid plans (Pionex built-in exchange bots) | Crypto | Turnkey 24/7 Grid/DCA/webhook execution | Not pattern-recall ML or news-interpreting AI |
| **Santiment / LunarCrush** | Freemium / paid subscriptions | Crypto | Dedicated **social + on-chain + sentiment divergence** signals | Data/sentiment feed only—no multi-TF execution model |
| **Token Metrics / Nansen** | Paid tiers | Crypto | AI coin ratings & narrative intelligence (`Token Metrics`); on-chain wallet tracking (`Nansen`) | Longer-term research / wallet flow, not 5m–4h indicator recall |
| **Prospero.ai / Zen Ratings / VectorVest** | Freemium / subscription | Primarily US stocks/ETFs | Multi-factor AI/quant scoring, momentum & sentiment overlays | Equity swing/investing focus; no crypto or custom 11-TF oscillator recall |
| **Horizon.Trade** | Custom (no free tier) | Growing (stocks) | End-to-end agentic workflow (monitoring → research → execution) | Custom access; not open-source or customizable at oscillator level |

---

## 5. Open Datasets for Multi-Year Training (Free)

* **OHLCV (all 11 timeframes: `1mo, 1w, 1d, 12h, 8h, 4h, 2h, 1h, 30m, 15m, 5m`):**
  * **Binance Public Data (`data.binance.vision`)** — Spot & USD-M Futures bulk CSV/ZIP archives (note: Spot timestamps switched to microseconds on Jan 1, 2025).
  * `tradecatlabs/binance-futures-ohlcv-2018-2026` (Hugging Face).
* **News & Sentiment Datasets:**
  * `maryamfakhari/crypto-news-coindesk-2020-2025` (HF, 229k rows — pair with Binance klines).
  * `Zihan1004/FNSPID` (`arXiv:2402.06698`, >30 GB, daily US equities news + sentiment).
  * `benstaf/nasdaq_2013_2023` + `benstaf/nasdaq_news_sentiment` + `benstaf/risk_nasdaq` (HF, pre-scored daily Nasdaq-100).
  * `FinGPT/fingpt-forecaster-dow30-202305-202405` (HF, weekly Dow 30 prices + news).

---

## 6. Recommended Starting Paths

1. **Zero-Cost, Zero-Code Preview:**
   **TradingView Free** (multi-TF summary ratings) + **altFINS Free MCP** (`1,000` credits/mo) + **free-tier LLM chat** (manual news summary on major moves only).
2. **Best $0 Automated Build (Matches ~90% of Your Spec):**
   **Freqtrade + FreqAI** (multi-TF + correlated pairs + `DI_values` similarity confidence in `dry-run` mode) + optional **STUMPY/FAISS** per-timeframe StochRSI pattern-recall feature + **local Ollama LLM** (or API) triggered *only* on deduplicated breaking news.
3. **Best Equities/Multi-Asset $0 Research Path:**
   **QuantConnect LEAN** (free cloud backtesting) or **Microsoft Qlib** + **TauricResearch/TradingAgents** (on Ollama/BYOK) for deep narrative/news research.

---

### Research Caveats
* Pricing snapshots for commercial platforms (`TrendSpider`, `altFINS`, `Tickeron`, `Trade Ideas`) reflect 2026 published/promo pages and can change at checkout.
* Backtest/marketing returns reported by vendors or academic papers (e.g., `FinRL_DeepSeek`, `Tickeron`, `Janus-Q`) vary sharply after realistic fees, spread, and slippage. Always verify via `dry-run` / paper trading first.