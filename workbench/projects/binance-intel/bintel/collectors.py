"""Gather -> process pipelines. Each returns {"raw": {...}, "metrics": {...}, "errors": {...}}.

Partial failures never abort a snapshot: a symbol that has no futures market,
or an endpoint blocked in your region, just shows up under ``errors``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import analytics as an
from . import fundamentals as fun
from . import signals
from .endpoints import CHAIN_NAMES
from .http import Client


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _derivatives(client: Client, symbol: str, period: str, errors: dict, raw: dict) -> dict:
    raw["premium"] = client.try_call("fut.premium_index", errors, symbol=symbol)
    if raw["premium"] is None:
        return {}
    raw["open_interest"] = client.try_call("fut.open_interest", errors, symbol=symbol)
    raw["oi_hist"] = client.try_call("fut.open_interest_hist", errors, symbol=symbol, period=period)
    raw["global_ls"] = client.try_call("fut.global_long_short", errors, symbol=symbol, period=period)
    raw["top_ls_pos"] = client.try_call("fut.top_long_short_positions", errors, symbol=symbol, period=period)
    raw["taker"] = client.try_call("fut.taker_buy_sell", errors, symbol=symbol, period=period)
    raw["funding_hist"] = client.try_call("fut.funding_rate", errors, symbol=symbol, limit=30)
    return an.derivatives_stats(raw["premium"], raw["open_interest"], raw["oi_hist"], raw["global_ls"],
                                raw["top_ls_pos"], raw["taker"], raw["funding_hist"])


def crypto_snapshot(client: Client, symbol: str, interval: str = "1h", limit: int = 300,
                    period: str = "1h") -> dict:
    """Spot + USD-M futures picture of one pair, e.g. BTCUSDT."""
    symbol = symbol.upper()
    errors: dict = {}
    raw: dict = {}
    raw["ticker"] = client.try_call("spot.ticker_24hr", errors, symbol=symbol)
    raw["depth"] = client.try_call("spot.depth", errors, symbol=symbol, limit=500)
    raw["klines"] = client.try_call("spot.klines", errors, symbol=symbol, interval=interval, limit=limit)
    market = "spot"
    if raw["klines"] is None:  # not on spot -> try the perp
        raw["klines"] = client.try_call("fut.klines", errors, symbol=symbol, interval=interval, limit=limit)
        raw["ticker"] = raw["ticker"] or client.try_call("fut.ticker_24hr", errors, symbol=symbol)
        raw["depth"] = raw["depth"] or client.try_call("fut.depth", errors, symbol=symbol, limit=500)
        market = "futures"
    tech = an.technicals(an.candles_from_binance(raw["klines"]), interval)
    book = an.orderbook_stats(raw["depth"])
    deriv = _derivatives(client, symbol, period, errors, raw)
    t = raw["ticker"] or {}
    metrics = {
        "kind": "crypto", "symbol": symbol, "market": market, "as_of": _now(),
        "price": an.f(t.get("lastPrice")) or tech.get("close"),
        "change_24h_pct": an.f(t.get("priceChangePercent")),
        "quote_volume_24h": an.f(t.get("quoteVolume")),
        "technicals": tech, "orderbook": book, "derivatives": deriv,
    }
    metrics["signal"] = signals.score(tech, deriv, book)
    return {"raw": raw, "metrics": metrics, "errors": errors}


# ------------------------------------------------------------ SEC EDGAR financials
NOT_ON_EDGAR = ("is not in the SEC ticker list. EDGAR only covers SEC filers: US-listed companies and "
                "foreign companies filing 20-F/40-F (often under their ADR ticker). Non-US-listed stocks "
                "(e.g. Samsung, SK Hynix, Tencent), ETFs, indices and commodities have no EDGAR financials.")


def resolve_cik(client: Client, ticker: str, errors: dict) -> dict | None:
    """'TSLA' / 'TSLAUSDT' / 'TSLAon' / 'BRK.B' / 'CIK1318605' -> {"cik", "ticker", "title"}.

    Bare numbers are NOT treated as CIKs: Asian exchange codes (005930 = Samsung) would
    silently hit an unrelated US filer.
    """
    t = str(ticker).strip().upper()
    if t.startswith("CIK") and t[3:].isdigit():
        return {"cik": int(t.removeprefix("CIK")), "ticker": None, "title": None}
    for suffix in ("USDT", "ON"):
        if t.endswith(suffix) and len(t) > len(suffix):
            t = t[: -len(suffix)]
            break
    table = client.try_call("sec.tickers", errors)
    if table is None:
        return None
    rows = table.values() if isinstance(table, dict) else table
    want = {t, t.replace(".", "-"), t.replace("-", ".")}
    for r in rows:
        if str(r.get("ticker", "")).upper() in want:
            return {"cik": int(r["cik_str"]), "ticker": r["ticker"], "title": r.get("title")}
    errors["sec.lookup"] = f"{ticker!r} {NOT_ON_EDGAR}"
    return None


def fundamentals_snapshot(client: Client, ticker: str, years: int = 5, quarters: int = 8,
                          price: float | None = None, price_source: str | None = None,
                          with_filings: bool = True, fetch_price: bool = True) -> dict:
    """Financial statements + ratios from SEC EDGAR, valued at a Binance price when one is available."""
    errors: dict = {}
    raw: dict = {}
    hit = resolve_cik(client, ticker, errors)
    metrics: dict = {"kind": "fundamentals", "ticker": str(ticker).upper(), "as_of": _now(), "source": "SEC EDGAR XBRL"}
    if not hit:
        return {"raw": raw, "metrics": {}, "errors": errors}
    raw["lookup"] = hit
    raw["facts"] = client.try_call("sec.company_facts", errors, cik=hit["cik"])
    if with_filings:
        raw["submissions"] = client.try_call("sec.submissions", errors, cik=hit["cik"])
    if not raw["facts"]:
        return {"raw": raw, "metrics": {}, "errors": errors}
    fa = fun.analyze(raw["facts"], years=years, quarters=quarters)
    if price is None and fetch_price and hit.get("ticker"):
        sym = hit["ticker"].replace("-", "").replace(".", "").upper() + "USDT"
        t = client.try_call("fut.ticker_24hr", {}, symbol=sym)  # TradFi perp; missing perp is not an error
        if isinstance(t, dict) and an.f(t.get("lastPrice")):
            price, price_source = an.f(t["lastPrice"]), f"Binance TradFi perp {sym}"
    val = fun.valuation(fa, price)
    if val:
        val["price_source"] = price_source
    metrics.update({
        "ticker": hit.get("ticker") or metrics["ticker"], "entity": fa.get("entity") or hit.get("title"),
        "cik": hit["cik"], "currency": fa.get("currency"), "price": price,
        "annual": fa["annual"], "quarterly": fa["quarterly"], "ttm": fa["ttm"],
        "shares_outstanding": fa["shares_outstanding"], "shares_outstanding_date": fa["shares_outstanding_date"],
        "revenue_cagr_pct": fa["revenue_cagr_pct"], "revenue_cagr_years": fa["revenue_cagr_years"],
        "latest_period_end": fa["latest_period_end"], "valuation": val,
        "summary": fun.summary(fa, val),
    })
    if fa["concepts_missing"]:
        metrics["concepts_missing"] = fa["concepts_missing"]
    if raw.get("submissions"):
        metrics["filings"] = fun.filings(raw["submissions"])
    return {"raw": raw, "metrics": metrics, "errors": errors}


def attach_fundamentals(client: Client, snap: dict, ticker: str, price: float | None, source: str) -> dict:
    """Add a compact EDGAR block (TTM, last FY, valuation at the snapshot price) to a stock snapshot."""
    res = fundamentals_snapshot(client, ticker, years=5, quarters=8, price=price, price_source=source,
                                with_filings=False, fetch_price=False)
    for k, v in res["errors"].items():
        snap["errors"][f"fundamentals/{k}"] = v
    m = res["metrics"]
    if m:
        snap["metrics"]["fundamentals"] = {"entity": m["entity"], "cik": m["cik"], **m["summary"]}
    return snap


def stock_perp_snapshot(client: Client, ticker: str, interval: str = "1h", limit: int = 300,
                        period: str = "1h", fundamentals: bool = False) -> dict:
    """TradFi perpetual on a stock/ETF/commodity, e.g. TSLA -> TSLAUSDT on USD-M futures."""
    symbol = ticker.upper()
    if not symbol.endswith("USDT"):
        symbol += "USDT"
    errors: dict = {}
    raw: dict = {}
    raw["ticker"] = client.try_call("fut.ticker_24hr", errors, symbol=symbol)
    raw["klines"] = client.try_call("fut.klines", errors, symbol=symbol, interval=interval, limit=limit)
    raw["depth"] = client.try_call("fut.depth", errors, symbol=symbol, limit=500)
    tech = an.technicals(an.candles_from_binance(raw["klines"]), interval)
    book = an.orderbook_stats(raw["depth"])
    deriv = _derivatives(client, symbol, period, errors, raw)
    t = raw["ticker"] or {}
    metrics = {
        "kind": "stock_perp", "symbol": symbol, "as_of": _now(),
        "price": an.f(t.get("lastPrice")) or tech.get("close"),
        "change_24h_pct": an.f(t.get("priceChangePercent")),
        "quote_volume_24h": an.f(t.get("quoteVolume")),
        "technicals": tech, "orderbook": book, "derivatives": deriv,
        "note": "TradFi perp: tracks the share price, no ownership/dividends; trades 24/7 even when the stock market is shut.",
    }
    metrics["signal"] = signals.score(tech, deriv, book)
    snap = {"raw": raw, "metrics": metrics, "errors": errors}
    if fundamentals:
        attach_fundamentals(client, snap, symbol, metrics["price"], f"Binance TradFi perp {symbol}")
    return snap


def find_tokenized_stock(stock_list, ticker: str, chain_id: str | None = None) -> dict | None:
    ticker = ticker.upper().removesuffix("ON")
    matches = [s for s in stock_list or [] if str(s.get("ticker", "")).upper() == ticker
               or str(s.get("symbol", "")).upper() in (ticker + "ON", ticker)]
    if chain_id:
        matches = [s for s in matches if str(s.get("chainId")) == str(chain_id)] or matches
    # prefer BSC (cheaper gas) when the same stock exists on several chains
    matches.sort(key=lambda s: 0 if str(s.get("chainId")) == "56" else 1)
    return matches[0] if matches else None


def tokenized_stock_snapshot(client: Client, ticker: str, chain_id: str | None = None,
                             interval: str = "1d", limit: int = 200, fundamentals: bool = False) -> dict:
    """Ondo tokenized US stock on Binance Web3, e.g. NVDA -> NVDAon."""
    errors: dict = {}
    raw: dict = {"list": client.try_call("tstock.list", errors, type=1)}
    hit = find_tokenized_stock(raw["list"], ticker, chain_id)
    if not hit:
        errors.setdefault("lookup", f"{ticker!r} is not in the tokenized stock list")
        return {"raw": raw, "metrics": {"kind": "tokenized_stock", "ticker": ticker.upper(), "as_of": _now()},
                "errors": errors}
    ids = {"chainId": str(hit["chainId"]), "contractAddress": hit["contractAddress"]}
    raw["dynamic"] = client.try_call("tstock.dynamic", errors, **ids)
    raw["meta"] = client.try_call("tstock.meta", errors, **ids)
    raw["market_status"] = client.try_call("tstock.market_status", errors)
    raw["kline"] = client.try_call("tstock.kline", errors, interval=interval, limit=min(limit, 300), **ids)
    stats = an.tokenized_stock_stats(raw["dynamic"])
    tech = an.technicals(an.candles_from_tstock(raw["kline"]), interval)
    metrics = {
        "kind": "tokenized_stock", "ticker": hit.get("ticker"), "token_symbol": hit.get("symbol"),
        "chain": CHAIN_NAMES.get(str(hit["chainId"]), str(hit["chainId"])), "contract": hit["contractAddress"],
        "as_of": _now(), "price": stats.get("token_price"), "change_24h_pct": stats.get("token_change_24h_pct"),
        "stock": stats, "technicals": tech,
        "company": an.company_profile(raw["meta"]),
        "market_open": (raw["market_status"] or {}).get("openState"),
    }
    metrics["signal"] = signals.score(tech)
    snap = {"raw": raw, "metrics": metrics, "errors": errors}
    if fundamentals:
        px = stats.get("us_stock_price") or stats.get("reference_price_per_share")
        attach_fundamentals(client, snap, hit.get("ticker") or ticker, px, "Ondo/Binance US stock price")
    return snap


def list_stocks(client: Client) -> dict:
    """Everything stock-like Binance lists, from the free endpoints."""
    errors: dict = {}
    info = client.try_call("fut.exchange_info", errors)
    perps = an.tradfi_perps(info)
    tokenized = client.try_call("tstock.list", errors, type=1) or []
    out = {"tradfi_perps": perps,
           "tokenized": [{"ticker": t.get("ticker"), "symbol": t.get("symbol"),
                          "chain": CHAIN_NAMES.get(str(t.get("chainId")), t.get("chainId")),
                          "multiplier": an.f(t.get("multiplier"))} for t in tokenized]}
    if client.api_key:
        eq = client.try_call("equity.exchange_info", errors)
        out["equities"] = (eq or {}).get("symbols", eq) if isinstance(eq, dict) else eq
    return {"metrics": out, "errors": errors}


def market_overview(client: Client, top: int = 10, min_quote_volume: float = 5_000_000) -> dict:
    errors: dict = {}
    raw = {
        "spot_24h": client.try_call("spot.ticker_24hr", errors),
        "fut_premium": client.try_call("fut.premium_index", errors),
        "fut_24h": client.try_call("fut.ticker_24hr", errors),
        "fut_info": client.try_call("fut.exchange_info", errors),
        "tstock_status": client.try_call("tstock.market_status", errors),
    }
    perps = an.tradfi_perps(raw["fut_info"])
    perp_syms = {p["symbol"] for p in perps}
    crypto_perp_syms = {s.get("symbol") for s in (raw["fut_info"] or {}).get("symbols", [])
                        if s.get("contractType") == "PERPETUAL"}
    metrics = {
        "as_of": _now(),
        "spot": an.top_movers(raw["spot_24h"], n=top, min_quote_volume=min_quote_volume),
        "crypto_funding": an.funding_extremes(raw["fut_premium"], n=top, symbols=crypto_perp_syms or None),
        "tradfi_perps_count": len(perps),
        "tradfi_movers": an.top_movers([t for t in raw["fut_24h"] or [] if t.get("symbol") in perp_syms],
                                       n=top, min_quote_volume=0),
        "tokenized_stock_market": raw["tstock_status"],
    }
    return {"raw": raw, "metrics": metrics, "errors": errors}


def onchain_overview(client: Client, chain_id: str = "56", top: int = 10) -> dict:
    errors: dict = {}
    raw = {
        "trending": client.try_call("rank.token", errors, rankType=10, chainId=chain_id, size=top),
        "stock_rank": client.try_call("rank.token", errors, rankType=40, chainId=chain_id, size=top),
        "social_hype": client.try_call("rank.social_hype", errors, chainId=chain_id),
        "smart_inflow": client.try_call("rank.smart_money_inflow", errors, chainId=chain_id),
        "signals": client.try_call("signal.smart_money", errors, chainId=chain_id, pageSize=top),
    }

    def tok(rows, *keys):
        return [{k: r.get(k) for k in keys} for r in (rows or [])[:top]]

    hype = ((raw["social_hype"] or {}).get("leaderBoardList") or [])[:top]
    metrics = {
        "as_of": _now(), "chain": CHAIN_NAMES.get(chain_id, chain_id),
        "trending": tok((raw["trending"] or {}).get("tokens"), "symbol", "price", "percentChange24h",
                        "volume24h", "marketCap", "holders"),
        "stock_tokens": tok((raw["stock_rank"] or {}).get("tokens"), "symbol", "price", "percentChange24h", "volume24h"),
        "social_hype": [{"symbol": (h.get("metaInfo") or {}).get("symbol"),
                         "sentiment": (h.get("socialHypeInfo") or {}).get("sentiment"),
                         "hype": (h.get("socialHypeInfo") or {}).get("socialHype"),
                         "summary": (h.get("socialHypeInfo") or {}).get("socialSummaryBrief")} for h in hype],
        "smart_money_inflow": tok(raw["smart_inflow"] if isinstance(raw["smart_inflow"], list) else [],
                                  "tokenName", "inflow", "traders", "priceChangeRate", "tokenRiskLevel"),
        "smart_money_signals": tok(raw["signals"] if isinstance(raw["signals"], list) else [],
                                   "ticker", "direction", "smartMoneyCount", "maxGain", "exitRate", "status"),
    }
    return {"raw": raw, "metrics": metrics, "errors": errors}


def token_research(client: Client, keyword: str, chain_id: str = "56", interval: str = "1h") -> dict:
    """Search an on-chain token, then pull meta, live flow, security audit and candles."""
    errors: dict = {}
    raw: dict = {"search": client.try_call("token.search", errors, keyword=keyword, chainIds=chain_id)}
    results = raw["search"] if isinstance(raw["search"], list) else []
    if not results:
        errors.setdefault("lookup", f"no token found for {keyword!r} on chain {chain_id}")
        return {"raw": raw, "metrics": {"kind": "token", "keyword": keyword, "as_of": _now()}, "errors": errors}
    best = sorted(results, key=lambda r: an.f(r.get("volume24h"), 0.0), reverse=True)[0]
    cid, ca = str(best.get("chainId") or chain_id), best.get("contractAddress")
    raw["meta"] = client.try_call("token.meta", errors, chainId=cid, contractAddress=ca)
    raw["dynamic"] = client.try_call("token.dynamic", errors, chainId=cid, contractAddress=ca)
    raw["audit"] = client.try_call("token.audit", errors, chainId=cid, contractAddress=ca)
    raw["kline"] = client.try_call("token.kline", errors, chainId=cid, contractAddress=ca, interval=interval, limit=300)
    d = raw["dynamic"] or {}
    tech = an.technicals(an.candles_from_dquery(raw["kline"]), interval)
    vb, vs = an.f(d.get("volume24hBuy"), 0.0), an.f(d.get("volume24hSell"), 0.0)
    metrics = {
        "kind": "token", "symbol": best.get("symbol"), "name": best.get("name"),
        "chain": CHAIN_NAMES.get(cid, cid), "contract": ca, "as_of": _now(),
        "price": an.f(d.get("price")) or an.f(best.get("price")),
        "change_24h_pct": an.f(best.get("percentChange24h")),
        "liquidity": an.f(d.get("liquidity")) or an.f(best.get("liquidity")),
        "holders": an.f(d.get("holders")), "market_cap": an.f(best.get("marketCap")),
        "volume_24h": an.f(d.get("volume24h")) or an.f(best.get("volume24h")),
        "net_buy_24h": vb - vs if (vb or vs) else None,
        "links": [l.get("link") for l in (raw["meta"] or {}).get("links") or []],
        "audit": an.audit_summary(raw["audit"]), "technicals": tech,
        "tags": best.get("tagsInfo"),
    }
    metrics["signal"] = signals.score(tech)
    return {"raw": raw, "metrics": metrics, "errors": errors}


def snapshot_for(client: Client, item: dict) -> dict:
    """Dispatch a watchlist entry {"kind": ..., "symbol": ...}."""
    kind, sym = item.get("kind", "crypto"), item["symbol"]
    interval = item.get("interval")
    if kind == "crypto":
        return crypto_snapshot(client, sym, interval=interval or "1h")
    fund = bool(item.get("fundamentals"))
    if kind == "stock_perp":
        return stock_perp_snapshot(client, sym, interval=interval or "1h", fundamentals=fund)
    if kind == "tokenized_stock":
        return tokenized_stock_snapshot(client, sym, item.get("chainId"), interval=interval or "1d", fundamentals=fund)
    if kind == "fundamentals":
        return fundamentals_snapshot(client, sym, years=item.get("years", 5), quarters=item.get("quarters", 8))
    if kind == "token":
        return token_research(client, sym, item.get("chainId", "56"), interval=interval or "1h")
    raise ValueError(f"unknown watchlist kind {kind!r}")
