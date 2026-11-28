# binance-intel (`bintel`): free Binance data collection and processing

This is a do-it-yourself version of the data side of Binance AI Pro. It
gathers raw crypto and stock data from Binance's free public endpoints, plus
company financial statements from SEC EDGAR, saves it all, processes it
locally, and produces reports, signals and alerts. It needs no
subscription, no credits, no account and no third-party Python packages
(standard library only, Python 3.10+).

- **What Binance AI Pro and Bibi actually do, the plans, and the data they use:**
  [BINANCE_AI_PRO_FEATURES_2026-11-27.md](BINANCE_AI_PRO_FEATURES_2026-11-27.md)
- **Every endpoint this tool can call, for crypto and stocks:**
  [ENDPOINTS.md](ENDPOINTS.md) (70 endpoints in 6 groups)

> Note: Binance AI Pro's Basic plan is free (250K credits a month; strategies
> as previews). This project is for when you want the raw data yourself, with no
> credit limits, saved to disk and processed your own way.

## Quick start

```sh
cd workbench/projects/binance-intel
python3 -m bintel endpoints                 # what can be gathered
python3 -m bintel crypto BTCUSDT            # spot + futures snapshot, processed
python3 -m bintel perp TSLA                 # stock perpetual (TradFi) snapshot
python3 -m bintel tstock AAPL               # Ondo tokenized stock vs the real share price
python3 -m bintel fundamentals TSLA         # 5 years of financials + ratios + valuation (SEC EDGAR)
python3 -m bintel perp TSLA --fundamentals  # perp snapshot with a financials line
python3 -m bintel token CAKE --chain 56     # on-chain token + security audit
python3 -m bintel stocks                    # every stock market Binance lists
python3 -m bintel overview                  # movers, funding extremes, TradFi movers
python3 -m bintel onchain --chain 56        # trending, social hype, smart money
python3 -m bintel report                    # daily markdown report (watchlist from config)
python3 -m bintel watch                     # alert loop (Ctrl+C to stop)
python3 -m bintel raw fut.funding_rate symbol=ETHUSDT limit:=100   # any endpoint, raw JSON
```

Add `--json` to any command to get the processed metrics as JSON. Add
`--no-save` if you don't want files written.

### Raw parameters

`key=value` sends the value as a string. `key:=value` sends it as JSON (a
number, `true`, a list or an object). POST endpoints need the JSON form for
integers, for example `rank.token rankType:=40 chainId=56`.

## What each snapshot includes

| Command | Raw data gathered | Processed metrics |
|---|---|---|
| `crypto` | 24h ticker, 500-level order book, candles, mark/index/funding, open interest + history, long/short ratios (all accounts and top traders), taker buy/sell, funding history | trend (EMA20/50), RSI14, MACD, Bollinger position, ATR %, realized volatility, max drawdown, VWAP, spread in bps, ±0.5/1/2 % depth and imbalance, funding annualised, open-interest change, rule-based signal with the reason for each point |
| `perp` | the same data, on the TradFi perpetual (TSLA becomes TSLAUSDT) | the same metrics |
| `tstock` | tokenized-stock list, dynamic data, company metadata, market status, candles | price per share, **premium or discount to the US price**, P/E, implied TTM EPS, P/B, dividend yield and last dividend, market cap, shares outstanding, volume vs average (relative volume), turnover, distance from the 52-week high, company profile (CEO, industry, themes, homepage, attestation reports), session or corporate-action status, technicals |
| `fundamentals` | SEC ticker map, XBRL company facts, filing list | annual table (default 5 years) and quarterly table (default 8): revenue, gross/operating/net margin, net income, diluted EPS, free cash flow, FCF margin, ROE, ROA, debt/equity, share-count change, growth y/y; TTM; revenue CAGR; balance sheet (cash, debt, net cash, current ratio); valuation at the Binance price (P/E, P/S, P/B, P/FCF, EV/Sales, EV/EBIT, earnings/FCF/dividend/buyback yield); recent 10-K, 10-Q and 8-K earnings links |
| `token` | search, metadata, live flow, security audit, on-chain candles | net buy over 24h, liquidity, holders, audit risk and flags, technicals |
| `overview` | all spot tickers, all funding rates, futures exchange info, tokenized-stock market status | top gainers, losers and most-traded pairs, market breadth, most positive and negative funding, TradFi movers |
| `onchain` | trending and stock rankings, social hype, smart-money inflow and signals | compact leaderboards |

## Company financials (SEC EDGAR)

Binance only publishes price and trading data for stocks, plus a few ratios in
the Ondo feed. For full financial statements, bintel uses the SEC's official
XBRL API. It's free and needs no key, only a name and email in the User-Agent
(SEC rule; anonymous tools get HTTP 403):

```sh
export BINTEL_SEC_USER_AGENT="Your Name you@example.com"
python3 -m bintel fundamentals TSLA                   # valued at the TSLAUSDT TradFi perp price
python3 -m bintel fundamentals NVDA --price 180       # value it at your own price
python3 -m bintel fundamentals BRK.B --years 10 --quarters 12
python3 -m bintel tstock AAPL --fundamentals          # Ondo snapshot + EDGAR financials line
python3 -m bintel ask "Is NVDA expensive vs its growth?" fundamentals:NVDA stock_perp:NVDA
```

- **Coverage:** every SEC filer. That means US-listed companies, plus foreign
  companies that file 20-F/40-F (for example TSM, BABA; those report
  annually and often in their home currency, in which case multiples are
  skipped). **Not covered:** stocks listed only abroad (Samsung 005930, SK
  Hynix, Tencent), ETFs, indices and commodities. Bare numbers are not read as
  CIKs; use `CIK320193` to pass one explicitly.
- **How it's computed:** quarterly figures come from 10-Qs. Fiscal Q4 is
  derived as full year minus Q1 to Q3 (marked `*`), because 10-Ks only report
  the year. 6- and 9-month year-to-date figures are ignored. When a figure is
  restated, the latest filing wins. TTM is the sum of the last four quarters.
  Old and new XBRL tags (for example `SalesRevenueNet` and
  `RevenueFromContractWithCustomer...`) are merged per period.
- **Caching:** the ticker map is cached for 24 h, company facts for 6 h and
  the filing list for 1 h, under `data/cache`. Repeated runs, and `watch`
  loops with `"fundamentals": true` items, don't re-download.
- **In reports and alerts:** set `"fundamentals": true` on a `stock_perp` or
  `tokenized_stock` watchlist item (or `"report": {"fundamentals": true}`).
  Alert rules can then use metrics such as `fundamentals.valuation.pe` or
  `fundamentals.ttm.revenue_growth_pct`.
- **Screening across companies:** `bintel raw sec.frames tag=Revenues unit=USD
  period=CY2024` returns one concept for every filer.

## Where files go

Files are written under the data folder (by default a `data` folder next to
this README, or `$BINTEL_DATA_DIR`). Git ignores it.

```
data/raw/<date>/<time>_<endpoint>_<hash>.json   every response, untouched, with URL and parameters
data/processed/<date>/<time>_<kind>_<symbol>.json   processed metrics
data/processed/history_<kind>_<symbol>.csv          one row per run, for building your own time series
data/reports/<date>_<time>.md                       daily reports
```

## Watchlist and alerts

Copy config.example.json to `config.json` (git-ignored) and edit it.

- Watchlist kinds: `crypto`, `stock_perp`, `tokenized_stock`, `token`.
- Each alert rule names a metric path from `--json` output, such as
  `derivatives.funding_rate_pct`, `technicals.rsi14`, `change_24h_pct` or
  `stock.premium_vs_stock_pct`, plus an operator and a value.
- A rule fires once when its condition becomes true, not on every poll.
- Notifications always go to the terminal. They also go to Telegram if
  `BINTEL_TELEGRAM_TOKEN` and `BINTEL_TELEGRAM_CHAT_ID` are set, and to any JSON
  webhook (Discord, Slack, ntfy) if `BINTEL_WEBHOOK_URL` is set.

## Ask an LLM about the data (optional, bring your own model)

```sh
export BINTEL_LLM_BASE_URL=http://localhost:5001/v1   # KoboldCpp; Ollama: http://localhost:11434/v1
export BINTEL_LLM_MODEL=your-model
python3 -m bintel ask "Is BTC overheated? Compare with TSLA." BTCUSDT stock_perp:TSLA --overview
```

Only compact processed metrics are sent, not raw dumps. If no endpoint is set,
the full prompt is printed so you can paste it into any chat.

## Network notes

- **API key:** none needed, except the three `equity.*` endpoints (Binance
  Stock Trading). For those, set `BINANCE_API_KEY` to a read-only key. No
  secret is used.
- **Blocked hosts:** if `api.binance.com` is blocked where you are, try
  `BINTEL_HOST_SPOT=https://data-api.binance.vision` (spot market data only)
  or `https://api1.binance.com`. Every host can be overridden with
  `BINTEL_HOST_<SPOT|FAPI|WWW|WEB3|DQUERY|SEC|SECDATA>`.
- **SEC limits:** at most 10 requests a second, with an identifying
  User-Agent (`BINTEL_SEC_USER_AGENT`). One `fundamentals` run makes 3 or 4
  requests.
- **Rate limits and errors:** requests are spaced at least 0.15 s apart per
  host. bintel retries on 418, 429 and 5xx. If a host is unreachable, the
  remaining calls to it are skipped right away and listed under `errors`.

## Tests

```sh
python3 -m unittest discover -s tests      # 57 offline tests against fake Binance + SEC servers
python3 -m bintel endpoints --markdown > ENDPOINTS.md   # regenerate the catalog (a test checks it is current)
```

## Status

- **Verified here:** 57 offline unit tests pass. Response shapes come from
  Binance's official docs, `binance-skills-hub` and `binance-connector-js`,
  and the SEC EDGAR API documentation (checked 2026-11-27). The EDGAR tests
  use synthetic company facts that include YTD noise, a restatement, a tag
  switch and 10-K-only Q4s.
- **Not verifiable here:** the build sandbox can't reach any Binance host or
  sec.gov (TLS connections were closed). No live call has been run yet. Run
  `python3 -m bintel crypto BTCUSDT` on your own machine first. If a field
  comes back empty, look at the raw JSON saved in the data folder.
- **Read-only by design:** bintel never places orders or touches funds.
