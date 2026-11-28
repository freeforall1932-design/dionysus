# Binance AI Pro and Bibi: what they do and what data they use (checked 2026-11-27)

This page records what Binance's AI products can do, what they cost, and which
Binance data they can read for crypto and stocks. It also says which parts you
can rebuild for free with the endpoints in [ENDPOINTS.md](ENDPOINTS.md), and
which parts you can't.

Sources are listed at the bottom. Binance changes these products often, so
check again before relying on a detail.

---

## 1. The product names

| Name | What it is | Cost |
|---|---|---|
| **Bibi** (launched Nov 2025) | Binance's AI assistant inside the app and in Binance Square. It offers AI chat, whitepaper summaries in under 30 seconds, "AI token reports", a token sentiment signal, a token popularity score, price and trend lookups, and `@Bibi` in Square comments to summarise posts or fact-check them. | Free |
| **Binance AI** (part of "Binance Intelligence", announced 5 Oct 2026) | The free AI layer in the app: a personalised "For You" tab, **Market Brief** (an AI summary of crypto, stocks and macro, refreshed every 4 h, in text or audio), smart tooltips, widgets (Stock Tracker, ETF Tracker, Indices, Market Buzz, Macro Insight, Hot Sector, Smart Tracker, Smart Alert, PnL Recap), and "Master Trade" profiles. It only answers questions. It can't run agents or operate a wallet. | Free |
| **Binance AI Pro** (new version launched 19 Oct 2026) | An agent that turns plain-language ideas into workflows: research reports, monitoring, alerts, signals and trading automation. It writes Python code for the strategy and shows it as a visual "Strategy Canvas". | Free Basic plan, or Premium at 19.99 USDC/month |
| **Binance AI Pro Beta (Legacy)** (25 Mar 2026) | The earlier version, built on OpenClaw. It used ChatGPT, Claude, Qwen, Kimi and others, with a dedicated AI account and isolated API key, spot and perp orders, on-chain queries and custom strategies. | $9.99/month beta price (normally $29.99). Existing buyers keep it. |
| **Binance Agent OS** | Developer infrastructure: Binance APIs, Wallet Agentic Hub, x402 payments, **Binance Skills Hub**, and MCP. It lets ChatGPT, Claude Code, Codex, Cursor and similar tools read market data, view your account and trade, within the permissions you set. | Free; you supply the AI model |

> When people say "Binance AI Pro (Bibi)" they usually mean the assistant
> together with the Pro agent. Bibi or Binance AI is the free question-answering
> layer. **AI Pro** is the agent that builds and runs workflows.

## 2. Plans: you may not need the subscription

From the official FAQ (updated 16 Nov 2026):

| | Basic / Standard (free) | Premium (19.99 USDC/month) |
|---|---|---|
| Monthly credits | 250,000 | 10,000,000 (plus top-up packs that expire after 12 months) |
| AI models | Default model only (DeepSeek at launch) | All listed models, including Claude and GPT frontier models |
| Chat and market analysis | Yes | Yes |
| Generate and preview strategies | Yes | Yes |
| Paper trading | Yes | Yes |
| Live deployment | Yes | Yes |
| Payment | – | Binance Pay only. No refunds. Cancelling only stops the next billing cycle. |

The 5 Oct announcement said paper and live trading would be Premium-only. The
19 Oct launch press release and the FAQ say both plans get them. **The free
plan already covers analysis, reports, alerts and paper trading, within 250K
credits.** Premium mainly gives you more credits and better models. When you
run out of credits, your strategies pause; open positions stay open.

## 3. Full feature list (Binance AI Pro)

**Analysis and research**
- Chat-based market analysis, with no need to deploy anything.
- Uses "Binance's market data and research along with selected third-party
  sources". It runs an LLM inside a finance-specific agent harness built by
  Binance, with guardrails.

**Workflow and strategy builder**
- Describe the assets, conditions, parameters, risk limits and goals in plain
  language. AI Pro fills gaps, then produces a **workflow plus Python code**.
- Strategy Canvas (website only): a flowchart of modules. You can click a
  module to inspect it, change parameters, add or remove components, or add
  notes for the AI. On mobile you refine the strategy through chat.
- Workflow types:
  - **Spot** trading strategies
  - **USDS-M Futures** trading strategies
  - **daily reports**
  - **market monitoring**
  - **subscription alerts**
  - **signals**
- Versions: you can edit a deployed strategy by chatting, or restore an
  earlier version.

**Testing**
- Automated code testing with internal scripts.
- Paper trading with virtual funds.
- **No historical backtesting** in the current release.

**Deployment and safety**
- Going live needs a separate review-and-approve step.
- Each live strategy runs in an **AI Strategy Account**. This is a virtual
  sub-account that only you can fund, by manual transfer.
- Limits: up to 10 strategies (paper, live and signals combined) and up to 10
  strategy accounts.
- Binance creates an AI API key for the account automatically. You can't use
  your own key.
- The agent **can't withdraw** funds. Transfers only move between your own
  accounts.
- **Pause** stops the code and leaves positions untouched.
- **Deactivate** stops the code, closes Futures positions and cancels orders.
- "My Strategies" dashboard: status, balances, daily summaries, profit and loss.
- Restrictions:
  - main account only; sub-accounts can't use it
  - no Portfolio Margin
  - regional limits
  - you can't subscribe from inside the iOS app

**Agentic Wallet (Web3) inside AI Pro**
- Skills and the `baw` CLI are built in.
- You can sign in to or create the wallet, check balances, send tokens (only to
  Address Book entries) and swap.
- It resolves Agent ID, `.eth` and `.bnb` names before sending. Every action
  needs your confirmation.

## 4. What it can gather from Binance: crypto

These are the data families that Binance's own agent skills (Skills Hub) and
public APIs expose. AI Pro draws on the same Binance data. **Every row is
available for free** through `bintel`:

| Data | Free source (bintel endpoint) | Processed by bintel into |
|---|---|---|
| Last price, 24h change, high/low, volume, trade count (all pairs) | spot.ticker_24hr, spot.ticker_window | market movers, breadth |
| Candles from 1s to 1M | spot.klines, fut.klines, alpha.klines | EMA/SMA, RSI, MACD, Bollinger, ATR, VWAP, realized volatility, drawdown, trend |
| Order book, trades | spot.depth, fut.depth, spot.agg_trades | spread, ±0.5/1/2 % depth, bid/ask imbalance |
| Funding rate (now and history), mark/index price | fut.premium_index, fut.funding_rate | funding %/8h, annualised, crowding |
| Open interest (now and 30-day history) | fut.open_interest, fut.open_interest_hist | open interest in USD and its change |
| Long/short ratios (all accounts, top traders), taker buy/sell | fut.global_long_short, fut.top_long_short_*, fut.taker_buy_sell | positioning signals |
| Basis, premium index, index constituents | fut.basis, fut.premium_klines, fut.constituents | raw data |
| Binance Alpha tokens (ticker, candles, order book) | alpha.* | raw data |
| On-chain token search, metadata, links, creator | token.search, token.meta | token research |
| On-chain live flow: buy/sell volume 5m–24h, Binance-routed flow, holders, liquidity | token.dynamic | net buy |
| On-chain candles (ETH/BSC/Base/Solana) | token.kline | technicals |
| **Security audit** (honeypot, scam, tax, verified contract) | token.audit | risk summary |
| Trending, Top Search, Alpha and **Stock** rankings | rank.token (rankType 10/11/20/40) | on-chain overview |
| **Social hype + sentiment + AI summary** | rank.social_hype | on-chain overview |
| Smart-money net inflow and smart-money buy/sell signals | rank.smart_money_inflow, signal.smart_money | on-chain overview |
| Meme launchpad lifecycle and AI hot topics | meme.rush, meme.topics | raw data |
| Top trader PnL leaderboard; any wallet's holdings | rank.trader_pnl, wallet.positions | raw data |

## 5. What it can gather from Binance: stocks

Binance lists stock exposure in **three different ways**. Each has its own data:

1. **TradFi perpetual futures** on USDⓈ-M Futures
   (`contractType=TRADIFI_PERPETUAL`).
   - **Coverage:** US stocks (TSLA, NVDA, MSTR, COIN, XOM, PFE, MELI…), Korean
     stocks (Samsung, SK Hynix, Hyundai), ETFs (including the iShares MSCI
     Indonesia ETF, `EIDO`), commodities and FX. About 130 contracts by July
     2026, with new ones added almost weekly.
   - **Terms:** USDT-settled, 24/7, up to 20x, funding every 8 h capped at ±2 %.
     You don't own the shares and get no dividends.
   - **Data:** every futures endpoint above, plus fut.trading_schedule (the
     sessions of the underlying markets).
   - **bintel:** `bintel perp TSLA`, `bintel stocks`.
2. **Ondo tokenized US stocks** on Binance Web3 (tokens with an `on` suffix,
   on Ethereum and BSC). Data available:
   - token price, holders, supply and shares multiplier
   - **US stock price, P/E, dividend yield, 52-week range, market cap**
   - market session (pre-market, regular, post-market, overnight)
   - **corporate-action pauses**: dividend, split, earnings, merger
   - company profile and concept tags, attestation reports, candles

   - also in the feed: P/B, last cash dividend per share, shares
     outstanding, volume and average volume (in shares), turnover rate and
     intraday amplitude

   bintel calculates the token's **premium or discount to the real share
   price**: `token price ÷ multiplier` compared with the US price. Run
   `bintel tstock AAPL`.
3. **Binance Stock Trading / bStocks** (equity brokerage, `/sapi/v1/equity`).
   - **Data:** tradable symbol list, latest quote, and tokenized assets with
     their multipliers.
   - **Needs:** a Binance API key (a read-only key is enough, with no secret or
     signature). Availability depends on your region.

## 6. What you can't get for free (and the substitutes)

| AI Pro / Bibi feature | Free substitute |
|---|---|
| The LLM itself (DeepSeek, Claude, GPT) | `bintel ask` sends the *processed* metrics to any OpenAI-compatible endpoint: a local KoboldCpp, Ollama or LM Studio server, or a free API tier. With nothing configured it prints the prompt so you can paste it into any chat. |
| Binance's internal research and curated third-party sources | Not public. The social-hype summaries and on-chain tags are the closest free feeds. |
| Bibi whitepaper summaries and AI narratives | Not exposed as an API. Feed the whitepaper link from token.meta to your own LLM. |
| Strategy Canvas and code generation | You (or your coding agent) write the rules. signals.py is a transparent rule-based example. |
| Paper trading and AI Strategy Account execution | Out of scope here; bintel is read-only by design. If you want automation, use your own API key on a sub-account with trade-only permission and no withdrawals. That copies AI Pro's isolation model. |
| Company financial statements (income statement, balance sheet, cash flow, multi-year history) | Binance doesn't publish them. Its stock data is price, trading, and a few Ondo ratios (P/E, P/B, dividend yield, market cap). `bintel fundamentals TSLA` pulls them free from SEC EDGAR's XBRL API, covering US-listed companies and foreign 20-F/40-F filers. Stocks listed only outside the US (for example Samsung) aren't covered. |
| Personalised Market Brief | `bintel report` (daily markdown) and `bintel watch` (alerts to the terminal, Telegram or a webhook). |

## 7. How AI Pro features map to bintel commands

| AI Pro workflow | bintel |
|---|---|
| Market analysis by chat | `bintel crypto BTCUSDT`, `bintel perp NVDA`, `bintel tstock AAPL`, `bintel token CAKE`, then `bintel ask "..." BTCUSDT` |
| Daily reports | `bintel report` (writes a dated markdown report to the data folder) |
| Market monitoring and subscription alerts | `bintel watch` plus the `alerts` rules in config.json |
| Signal generation | the `signal` block in every snapshot (score, label and the reason for each point) |
| Stock research ("is NVDA cheap?") | `bintel fundamentals NVDA`, `bintel tstock NVDA --fundamentals`, then `bintel ask "..." fundamentals:NVDA` |
| Gathering raw data | `bintel raw <endpoint> ...`; every response is saved as raw JSON |

## Sources

- Binance AI Pro FAQ (updated 2026-11-16): https://www.binance.com/en/support/faq/detail/252ea010e543488f87292c1ab27f82b2
- Launch press release (2026-10-19): https://www.manilatimes.net/2026/10/19/tmt-newswire/pr-newswire/binance-launches-binance-ai-pro-bringing-conversational-ai-strategy-building-to-users/2448894 and https://news.webindia123.com/news/Articles/Business/20261019/4512876.html
- SEC EDGAR APIs (company facts, submissions, frames): https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- Binance Intelligence announcement (2026-10-05): https://www.prnewswire.com/news-releases/binance-launches-binance-intelligence-to-close-the-financial-knowledge-gap-302898416.html
- Independent review: https://coinsutra.com/binance-ai-pro/
- AI Pro Beta launch post (2026-03-24): https://x.com/binance/status/2036390795343962458
- Agentic Wallet in AI Pro (dev docs): https://web3.binance.com/en/dev-docs/products/agentic-wallet/ai-pro
- Bibi launch coverage (Nov 2025): https://coinfomania.com/binance-bibi-ai-whitepaper-summarizer-launch-2025/ and https://cryptonews.net/news/market/32048582/
- Binance Square and Bibi: https://bsc.news/post/binance-square-explained-guide
- Official agent skills (endpoint shapes used here): https://github.com/binance/binance-skills-hub
- Official connectors (alpha, stocks, usds-futures paths): https://github.com/binance/binance-connector-js
- TradFi perps coverage: https://www.chaincatcher.com/en/article/2277613, https://www.bitbase.com/news/binance-adds-four-tradfi-perpetuals-20x-leverage, https://cryptobriefing.com/binance-tradfi-perpetual-futures-stocks/
