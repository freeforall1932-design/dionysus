# binance-intel (`bintel`): free Binance data collection and processing

This is a do-it-yourself version of the data side of Binance AI Pro. It
gathers raw crypto and stock data from Binance's free public endpoints, saves
it, processes it locally, and produces reports, signals and alerts. It needs no
subscription, no credits, no account and no third-party Python packages
(standard library only, Python 3.10+).

- **What Binance AI Pro and Bibi actually do, the plans, and the data they use:**
  [BINANCE_AI_PRO_FEATURES_2026-11-27.md](BINANCE_AI_PRO_FEATURES_2026-11-27.md)
- **Every endpoint this tool can call, for crypto and stocks:**
  [ENDPOINTS.md](ENDPOINTS.md) (65 endpoints in 5 groups)

> Note: Binance AI Pro's Basic plan is free (250K credits a month, with paper
> trading). This project is for when you want the raw data yourself, with no
> credit limits, saved to disk and processed your own way.

## Quick start

```sh
cd workbench/projects/binance-intel
python3 -m bintel endpoints                 # what can be gathered
python3 -m bintel crypto BTCUSDT            # spot + futures snapshot, processed
python3 -m bintel perp TSLA                 # stock perpetual (TradFi) snapshot
python3 -m bintel tstock AAPL               # Ondo tokenized stock vs the real share price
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
| `tstock` | tokenized-stock list, dynamic data, company metadata, market status, candles | price per share, **premium or discount to the US price**, P/E, dividend yield, position in the 52-week range, session or corporate-action status, technicals |
| `token` | search, metadata, live flow, security audit, on-chain candles | net buy over 24h, liquidity, holders, audit risk and flags, technicals |
| `overview` | all spot tickers, all funding rates, futures exchange info, tokenized-stock market status | top gainers, losers and most-traded pairs, market breadth, most positive and negative funding, TradFi movers |
| `onchain` | trending and stock rankings, social hype, smart-money inflow and signals | compact leaderboards |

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
  `BINTEL_HOST_<SPOT|FAPI|WWW|WEB3|DQUERY>`.
- **Rate limits and errors:** requests are spaced at least 0.15 s apart per
  host. bintel retries on 418, 429 and 5xx. If a host is unreachable, the
  remaining calls to it are skipped right away and listed under `errors`.

## Tests

```sh
python3 -m unittest discover -s tests      # 40 offline tests against a fake Binance
python3 -m bintel endpoints --markdown > ENDPOINTS.md   # regenerate the catalog (a test checks it is current)
```

## Status

- **Verified here:** 40 offline unit tests pass. Response shapes come from
  Binance's official docs, `binance-skills-hub` and `binance-connector-js`
  (checked 2026-11-27).
- **Not verifiable here:** the build sandbox can't reach any Binance host
  (TLS connections were closed). No live call has been run yet. Run
  `python3 -m bintel crypto BTCUSDT` on your own machine first. If a field
  comes back empty, look at the raw JSON saved in the data folder.
- **Read-only by design:** bintel never places orders or touches funds.
