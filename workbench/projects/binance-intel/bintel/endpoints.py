"""Declarative registry of every free Binance data endpoint this project uses.

Each entry says which host it lives on, the HTTP method, the path, whether an
API key is needed, which parameters are required, and what the data is good
for. ``bintel raw <name> key=value ...`` can call any of them directly, so the
registry doubles as the "what can I gather?" catalog (see ENDPOINTS.md).

Sources (verified 2026-11-27):
  * Binance Spot / USD-M Futures public REST docs (developers.binance.com)
  * binance/binance-connector-js (alpha, stocks, usds-futures clients)
  * SEC EDGAR APIs (https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
  * binance/binance-skills-hub (the official skills Binance AI Pro / Agent OS
    agents use: query-token-info, crypto-market-rank, trading-signal,
    query-token-audit, meme-rush, query-address-info,
    binance-tokenized-securities-info)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# Hosts can be overridden per environment, e.g. if api.binance.com is blocked
# where you are, BINTEL_HOST_SPOT=https://data-api.binance.vision (spot market
# data only) or https://api1.binance.com ... api4.binance.com.
DEFAULT_HOSTS = {
    "spot": "https://api.binance.com",
    "fapi": "https://fapi.binance.com",
    "www": "https://www.binance.com",
    "web3": "https://web3.binance.com",
    "dquery": "https://dquery.sintral.io",
    "sec": "https://www.sec.gov",
    "secdata": "https://data.sec.gov",
}


def host_url(key: str) -> str:
    return os.environ.get(f"BINTEL_HOST_{key.upper()}", DEFAULT_HOSTS[key]).rstrip("/")


# Headers the official skills send to the web3 / bapi hosts.
WEB3_HEADERS = {"Accept-Encoding": "identity", "User-Agent": "binance-web3/2.0 (Skill)"}

# chainId -> platform name used by the on-chain kline host.
CHAIN_ID_TO_PLATFORM = {"1": "ethereum", "56": "bsc", "8453": "base", "CT_501": "solana"}
CHAIN_NAMES = {"1": "Ethereum", "56": "BSC", "8453": "Base", "CT_501": "Solana"}


@dataclass(frozen=True)
class Endpoint:
    name: str
    group: str
    host: str
    method: str
    path: str
    desc: str
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    defaults: dict = field(default_factory=dict)
    auth: str = "none"  # "none" | "apikey" (X-MBX-APIKEY header, no signature)
    headers: dict = field(default_factory=dict)
    envelope: str = "raw"  # "raw" (plain JSON) | "bapi" ({code:"000000", data, success})
    cache_ttl: int = 0  # seconds; >0 = reuse a cached copy from <data>/cache (big, slow-changing files)


def _e(*args, **kw) -> Endpoint:
    return Endpoint(*args, **kw)


_W3 = "/bapi/defi/v1/public/wallet-direct"

ENDPOINTS: dict[str, Endpoint] = {e.name: e for e in [
    # ---------------------------------------------------------------- spot
    _e("spot.ping", "spot", "spot", "GET", "/api/v3/ping", "Connectivity test"),
    _e("spot.time", "spot", "spot", "GET", "/api/v3/time", "Server time"),
    _e("spot.exchange_info", "spot", "spot", "GET", "/api/v3/exchangeInfo",
       "All spot symbols, status, filters, permissions", optional=("symbol", "symbols", "permissions")),
    _e("spot.ticker_24hr", "spot", "spot", "GET", "/api/v3/ticker/24hr",
       "24h rolling stats (price change, high/low, volume, quote volume, trade count). Omit symbol = all pairs",
       optional=("symbol", "symbols", "type")),
    _e("spot.ticker_window", "spot", "spot", "GET", "/api/v3/ticker",
       "Rolling-window stats with custom windowSize (1m..7d)", optional=("symbol", "symbols", "windowSize", "type")),
    _e("spot.ticker_price", "spot", "spot", "GET", "/api/v3/ticker/price", "Latest price", optional=("symbol", "symbols")),
    _e("spot.book_ticker", "spot", "spot", "GET", "/api/v3/ticker/bookTicker", "Best bid/ask", optional=("symbol", "symbols")),
    _e("spot.avg_price", "spot", "spot", "GET", "/api/v3/avgPrice", "Current average price", required=("symbol",)),
    _e("spot.depth", "spot", "spot", "GET", "/api/v3/depth", "Order book (up to 5000 levels)",
       required=("symbol",), optional=("limit",), defaults={"limit": 100}),
    _e("spot.trades", "spot", "spot", "GET", "/api/v3/trades", "Recent trades", required=("symbol",), optional=("limit",)),
    _e("spot.agg_trades", "spot", "spot", "GET", "/api/v3/aggTrades", "Aggregated trades",
       required=("symbol",), optional=("fromId", "startTime", "endTime", "limit")),
    _e("spot.klines", "spot", "spot", "GET", "/api/v3/klines", "OHLCV candles (1s..1M, max 1000/request)",
       required=("symbol", "interval"), optional=("startTime", "endTime", "limit", "timeZone"), defaults={"limit": 500}),
    _e("spot.ui_klines", "spot", "spot", "GET", "/api/v3/uiKlines", "OHLCV candles tuned for charting",
       required=("symbol", "interval"), optional=("startTime", "endTime", "limit")),

    # ------------------------------------------------------ USD-M futures
    _e("fut.exchange_info", "futures", "fapi", "GET", "/fapi/v1/exchangeInfo",
       "All USD-M contracts incl. TradFi perps (contractType=TRADIFI_PERPETUAL: US/KR/HK stocks, ETFs, commodities, FX)"),
    _e("fut.trading_schedule", "futures", "fapi", "GET", "/fapi/v1/tradingSchedule",
       "Session schedule of TradFi-perp underlyings (US/KR/HK/CN equity, commodity, FX markets)"),
    _e("fut.ticker_24hr", "futures", "fapi", "GET", "/fapi/v1/ticker/24hr", "24h stats per contract", optional=("symbol",)),
    _e("fut.ticker_price", "futures", "fapi", "GET", "/fapi/v2/ticker/price", "Latest price", optional=("symbol",)),
    _e("fut.book_ticker", "futures", "fapi", "GET", "/fapi/v1/ticker/bookTicker", "Best bid/ask", optional=("symbol",)),
    _e("fut.depth", "futures", "fapi", "GET", "/fapi/v1/depth", "Order book",
       required=("symbol",), optional=("limit",), defaults={"limit": 100}),
    _e("fut.agg_trades", "futures", "fapi", "GET", "/fapi/v1/aggTrades", "Aggregated trades",
       required=("symbol",), optional=("fromId", "startTime", "endTime", "limit")),
    _e("fut.klines", "futures", "fapi", "GET", "/fapi/v1/klines", "Contract OHLCV",
       required=("symbol", "interval"), optional=("startTime", "endTime", "limit"), defaults={"limit": 500}),
    _e("fut.mark_klines", "futures", "fapi", "GET", "/fapi/v1/markPriceKlines", "Mark-price OHLC",
       required=("symbol", "interval"), optional=("startTime", "endTime", "limit")),
    _e("fut.index_klines", "futures", "fapi", "GET", "/fapi/v1/indexPriceKlines", "Index-price OHLC",
       required=("pair", "interval"), optional=("startTime", "endTime", "limit")),
    _e("fut.premium_klines", "futures", "fapi", "GET", "/fapi/v1/premiumIndexKlines", "Premium-index OHLC",
       required=("symbol", "interval"), optional=("startTime", "endTime", "limit")),
    _e("fut.premium_index", "futures", "fapi", "GET", "/fapi/v1/premiumIndex",
       "Mark price, index price, last funding rate, next funding time. Omit symbol = all", optional=("symbol",)),
    _e("fut.funding_rate", "futures", "fapi", "GET", "/fapi/v1/fundingRate", "Funding-rate history",
       optional=("symbol", "startTime", "endTime", "limit")),
    _e("fut.funding_info", "futures", "fapi", "GET", "/fapi/v1/fundingInfo", "Funding caps/intervals for adjusted symbols"),
    _e("fut.open_interest", "futures", "fapi", "GET", "/fapi/v1/openInterest", "Current open interest", required=("symbol",)),
    _e("fut.open_interest_hist", "futures", "fapi", "GET", "/futures/data/openInterestHist",
       "Open interest history (last 30 days)", required=("symbol", "period"),
       optional=("limit", "startTime", "endTime"), defaults={"period": "1h", "limit": 48}),
    _e("fut.global_long_short", "futures", "fapi", "GET", "/futures/data/globalLongShortAccountRatio",
       "All-accounts long/short ratio", required=("symbol", "period"),
       optional=("limit", "startTime", "endTime"), defaults={"period": "1h", "limit": 48}),
    _e("fut.top_long_short_accounts", "futures", "fapi", "GET", "/futures/data/topLongShortAccountRatio",
       "Top-trader long/short ratio (accounts)", required=("symbol", "period"),
       optional=("limit", "startTime", "endTime"), defaults={"period": "1h", "limit": 48}),
    _e("fut.top_long_short_positions", "futures", "fapi", "GET", "/futures/data/topLongShortPositionRatio",
       "Top-trader long/short ratio (positions)", required=("symbol", "period"),
       optional=("limit", "startTime", "endTime"), defaults={"period": "1h", "limit": 48}),
    _e("fut.taker_buy_sell", "futures", "fapi", "GET", "/futures/data/takerlongshortRatio",
       "Taker buy/sell volume ratio", required=("symbol", "period"),
       optional=("limit", "startTime", "endTime"), defaults={"period": "1h", "limit": 48}),
    _e("fut.basis", "futures", "fapi", "GET", "/futures/data/basis", "Futures basis vs index",
       required=("pair", "contractType", "period"), optional=("limit", "startTime", "endTime"),
       defaults={"contractType": "PERPETUAL", "period": "1h", "limit": 48}),
    _e("fut.constituents", "futures", "fapi", "GET", "/fapi/v1/constituents",
       "Index price constituents (TradFi constituent prices are hidden as -1)", required=("symbol",)),
    _e("fut.insurance_balance", "futures", "fapi", "GET", "/fapi/v1/insuranceBalance", "Insurance fund snapshot",
       optional=("symbol",)),

    # --------------------------------------------- Binance Alpha (CEX side)
    _e("alpha.token_list", "alpha", "www", "GET", f"{_W3}/buw/wallet/cex/alpha/all/token/list",
       "All Binance Alpha tokens (ids used to build ALPHA_<id>USDT symbols)", envelope="bapi"),
    _e("alpha.exchange_info", "alpha", "www", "GET", "/bapi/defi/v1/public/alpha-trade/get-exchange-info",
       "Alpha trading rules / symbols", envelope="bapi"),
    _e("alpha.ticker", "alpha", "www", "GET", "/bapi/defi/v1/public/alpha-trade/ticker", "Alpha 24h ticker",
       required=("symbol",), envelope="bapi"),
    _e("alpha.klines", "alpha", "www", "GET", "/bapi/defi/v1/public/alpha-trade/klines", "Alpha OHLCV",
       required=("symbol", "interval"), optional=("limit", "startTime", "endTime"), envelope="bapi"),
    _e("alpha.depth", "alpha", "www", "GET", "/bapi/defi/v1/public/alpha-trade/fullDepth", "Alpha order book",
       required=("symbol",), optional=("limit",), envelope="bapi"),
    _e("alpha.agg_trades", "alpha", "www", "GET", "/bapi/defi/v1/public/alpha-trade/agg-trades", "Alpha trades",
       required=("symbol",), optional=("fromId", "startTime", "endTime", "limit"), envelope="bapi"),

    # ------------------------------------- Tokenized US stocks (Ondo, on-chain)
    _e("tstock.list", "stocks", "www", "GET", f"{_W3}/buw/wallet/market/token/rwa/stock/detail/list/ai",
       "All Ondo tokenized US stocks/ETFs on Binance Web3 (ticker, chain, contract, shares multiplier)",
       optional=("type",), headers=WEB3_HEADERS, envelope="bapi"),
    _e("tstock.meta", "stocks", "www", "GET", f"{_W3}/buw/wallet/market/token/rwa/meta/ai",
       "Company info, CEO, industry, concept tags, attestation reports", required=("chainId", "contractAddress"),
       headers=WEB3_HEADERS, envelope="bapi"),
    _e("tstock.market_status", "stocks", "www", "GET", f"{_W3}/buw/wallet/market/token/rwa/market/status/ai",
       "Is the tokenized-stock market open; next open/close", headers=WEB3_HEADERS, envelope="bapi"),
    _e("tstock.asset_status", "stocks", "www", "GET", f"{_W3}/buw/wallet/market/token/rwa/asset/market/status/ai",
       "Per-asset session + corporate-action pauses (dividend, split, earnings, merger)",
       required=("chainId", "contractAddress"), headers=WEB3_HEADERS, envelope="bapi"),
    _e("tstock.dynamic", "stocks", "www", "GET",
       "/bapi/defi/v2/public/wallet-direct/buw/wallet/market/token/rwa/dynamic/ai",
       "Token price/holders/supply + US stock price, P/E, dividend yield, 52w range, market cap",
       required=("chainId", "contractAddress"), headers=WEB3_HEADERS, envelope="bapi"),
    _e("tstock.kline", "stocks", "www", "GET", f"{_W3}/buw/wallet/dex/market/token/kline/ai",
       "Tokenized-stock OHLC (1m,5m,15m,1h,4h,12h,1d; max 300)",
       required=("chainId", "contractAddress", "interval"), optional=("limit", "startTime", "endTime"),
       headers=WEB3_HEADERS, envelope="bapi"),

    # ------------------- Binance Stocks (brokerage equities) - API KEY, no signature
    _e("equity.exchange_info", "stocks", "spot", "GET", "/sapi/v1/equity/market/exchangeInfo",
       "Tradable US-equity symbols + rules on Binance Stock Trading (needs API key, read-only is fine)",
       optional=("symbol",), auth="apikey"),
    _e("equity.quote", "stocks", "spot", "GET", "/sapi/v1/equity/market/quote", "Latest US-equity quote (API key)",
       required=("symbol",), auth="apikey"),
    _e("equity.tokenized_assets", "stocks", "spot", "GET", "/sapi/v1/equity/market/tokenized-assets",
       "bStocks: tokenized assets available for mint/redeem + multiplier (API key)", auth="apikey"),

    # --------------------------------------------- on-chain token intelligence
    _e("token.search", "onchain", "web3", "GET", "/bapi/defi/v5/public/wallet-direct/buw/wallet/market/token/search/ai",
       "Find tokens by name/symbol/contract across ETH/BSC/Base/Solana",
       required=("keyword",), optional=("chainIds", "orderBy"), headers=WEB3_HEADERS, envelope="bapi"),
    _e("token.meta", "onchain", "web3", "GET", f"{_W3}/buw/wallet/dex/market/token/meta/info/ai",
       "Token name, links (website/whitepaper/socials), creator, decimals",
       required=("chainId", "contractAddress"), headers=WEB3_HEADERS, envelope="bapi"),
    _e("token.dynamic", "onchain", "web3", "GET",
       "/bapi/defi/v4/public/wallet-direct/buw/wallet/market/token/dynamic/info/ai",
       "Price, liquidity, holders, buy/sell volume 5m/1h/4h/24h incl. Binance-routed flow",
       required=("chainId", "contractAddress"), headers=WEB3_HEADERS, envelope="bapi"),
    _e("token.kline", "onchain", "dquery", "GET", "/u-kline/v1/k-line/candles",
       "On-chain token OHLCV (pass chainId + contractAddress; translated to platform/address)",
       required=("platform", "address", "interval"), optional=("limit", "from", "to", "pm"), headers=WEB3_HEADERS),
    _e("token.audit", "onchain", "web3", "POST", f"{_W3}/security/token/audit",
       "Security scan: honeypot, rug/scam flags, buy/sell tax, verified contract",
       required=("binanceChainId", "contractAddress"), headers={**WEB3_HEADERS, "source": "agent"}, envelope="bapi"),
    _e("rank.token", "onchain", "web3", "POST", f"{_W3}/buw/wallet/market/token/pulse/unified/rank/list/ai",
       "Unified rank: rankType 10=Trending 11=TopSearch 20=Alpha 40=Stock",
       optional=("rankType", "chainId", "period", "sortBy", "orderAsc", "page", "size"),
       defaults={"rankType": 10, "page": 1, "size": 50}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("rank.social_hype", "onchain", "web3", "GET", f"{_W3}/buw/wallet/market/token/pulse/social/hype/rank/leaderboard/ai",
       "Social buzz leaderboard with sentiment + AI summary",
       required=("chainId", "targetLanguage", "timeRange"), optional=("sentiment", "socialLanguage"),
       defaults={"targetLanguage": "en", "timeRange": 1}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("rank.smart_money_inflow", "onchain", "web3", "POST", f"{_W3}/tracker/wallet/token/inflow/rank/query/ai",
       "Tokens ranked by smart-money net inflow (BSC/Solana/Base)", required=("chainId",),
       optional=("period", "tagType"), defaults={"period": "24h", "tagType": 2}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("rank.meme", "onchain", "web3", "GET", f"{_W3}/buw/wallet/market/token/pulse/exclusive/rank/list/ai",
       "Top-100 Pulse launchpad memes scored for breakout potential (BSC)", required=("chainId",),
       defaults={"chainId": "56"}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("rank.trader_pnl", "onchain", "web3", "GET", f"{_W3}/market/leaderboard/query/ai",
       "Top on-chain trader PnL leaderboard (7d/30d/90d)", required=("chainId", "period", "tag"),
       optional=("sortBy", "orderBy", "pageNo", "pageSize"), defaults={"period": "30d", "tag": "ALL", "pageSize": 25},
       headers=WEB3_HEADERS, envelope="bapi"),
    _e("signal.smart_money", "onchain", "web3", "POST", f"{_W3}/buw/wallet/web/signal/smart-money/ai",
       "Smart-money buy/sell signals with trigger price, max gain, exit rate (BSC/Solana)",
       required=("chainId",), optional=("page", "pageSize", "smartSignalType"),
       defaults={"page": 1, "pageSize": 50}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("meme.rush", "onchain", "web3", "POST", f"{_W3}/buw/wallet/market/token/pulse/rank/list/ai",
       "Launchpad lifecycle: rankType 10=New 20=Finalizing 30=Migrated", required=("chainId", "rankType"),
       optional=("limit",), defaults={"rankType": 10, "limit": 40}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("meme.topics", "onchain", "web3", "GET",
       "/bapi/defi/v2/public/wallet-direct/buw/wallet/market/token/social-rush/rank/list/ai",
       "AI hot-topic discovery with associated tokens", required=("chainId", "rankType", "sort"),
       optional=("asc",), defaults={"rankType": 10, "sort": 10}, headers=WEB3_HEADERS, envelope="bapi"),
    _e("wallet.positions", "onchain", "web3", "GET",
       "/bapi/defi/v3/public/wallet-direct/buw/wallet/address/pnl/active-position-list/ai",
       "Any public wallet's token holdings + 24h change (BSC/Base/Solana)",
       required=("address", "chainId", "offset"), defaults={"offset": 0},
       headers={**WEB3_HEADERS, "clienttype": "web", "clientversion": "1.2.0"}, envelope="bapi"),

    # ------------------------- company financials: SEC EDGAR (free, official, no key)
    # SEC asks for a User-Agent with contact info: set BINTEL_SEC_USER_AGENT="Your Name you@mail.com".
    _e("sec.tickers", "fundamentals", "sec", "GET", "/files/company_tickers.json",
       "Ticker -> CIK map for every SEC filer (~10k companies)", cache_ttl=86400),
    _e("sec.submissions", "fundamentals", "secdata", "GET", "/submissions/CIK{cik}.json",
       "Company profile (SIC industry, fiscal year end, exchanges) + recent filings (10-K, 10-Q, 8-K earnings)",
       required=("cik",), cache_ttl=3600),
    _e("sec.company_facts", "fundamentals", "secdata", "GET", "/api/xbrl/companyfacts/CIK{cik}.json",
       "Every reported financial figure (income statement, balance sheet, cash flow, EPS, shares) for all years",
       required=("cik",), cache_ttl=21600),
    _e("sec.company_concept", "fundamentals", "secdata", "GET",
       "/api/xbrl/companyconcept/CIK{cik}/{taxonomy}/{tag}.json",
       "Full history of one XBRL concept for one company, e.g. taxonomy=us-gaap tag=Revenues",
       required=("cik", "taxonomy", "tag"), defaults={"taxonomy": "us-gaap"}, cache_ttl=21600),
    _e("sec.frames", "fundamentals", "secdata", "GET", "/api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json",
       "One concept across ALL companies for one period (screening), e.g. tag=Revenues unit=USD period=CY2024",
       required=("taxonomy", "tag", "unit", "period"), defaults={"taxonomy": "us-gaap", "unit": "USD"},
       cache_ttl=86400),
]}


def groups() -> list[str]:
    seen: list[str] = []
    for e in ENDPOINTS.values():
        if e.group not in seen:
            seen.append(e.group)
    return seen


def get(name: str) -> Endpoint:
    try:
        return ENDPOINTS[name]
    except KeyError:
        close = [n for n in ENDPOINTS if name.split(".")[-1] in n]
        hint = f" Did you mean: {', '.join(close[:5])}?" if close else ""
        raise KeyError(f"unknown endpoint {name!r}.{hint} Run `bintel endpoints` for the list.") from None
