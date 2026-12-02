"""Turn raw Binance payloads into compact, comparable metrics.

Everything here is pure (no network) so it is unit-tested against fixtures.
"""

from __future__ import annotations

from . import indicators as ind


def f(x, default=None):
    """Binance sends most numbers as strings; convert defensively."""
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------- candles
def candles_from_binance(rows) -> dict:
    """Spot / futures / alpha kline rows: [openTime, o, h, l, c, v, closeTime, quoteVol, trades, takerBuyBase, ...]."""
    rows = rows or []
    return {
        "time": [int(r[0]) for r in rows],
        "open": [f(r[1]) for r in rows], "high": [f(r[2]) for r in rows],
        "low": [f(r[3]) for r in rows], "close": [f(r[4]) for r in rows],
        "volume": [f(r[5], 0.0) for r in rows],
        "taker_buy_volume": [f(r[9], 0.0) if len(r) > 9 else 0.0 for r in rows],
    }


def candles_from_tstock(data) -> dict:
    """tstock.kline: data.klineInfos rows [openTime, o, h, l, c, reserved, closeTime]."""
    rows = (data or {}).get("klineInfos") or []
    return {
        "time": [int(r[0]) for r in rows],
        "open": [f(r[1]) for r in rows], "high": [f(r[2]) for r in rows],
        "low": [f(r[3]) for r in rows], "close": [f(r[4]) for r in rows],
        "volume": [0.0 for _ in rows], "taker_buy_volume": [0.0 for _ in rows],
    }


def candles_from_dquery(payload) -> dict:
    """token.kline: {data: [[o, h, l, c, v, ts, count], ...]}."""
    rows = (payload or {}).get("data") or []
    return {
        "time": [int(r[5]) for r in rows],
        "open": [f(r[0]) for r in rows], "high": [f(r[1]) for r in rows],
        "low": [f(r[2]) for r in rows], "close": [f(r[3]) for r in rows],
        "volume": [f(r[4], 0.0) for r in rows], "taker_buy_volume": [0.0 for _ in rows],
    }


def technicals(c: dict, interval: str) -> dict:
    closes = [x for x in c.get("close", []) if x is not None]
    if len(closes) < 2:
        return {"candles": len(closes)}
    highs, lows, vols = c["high"], c["low"], c["volume"]
    e20, e50 = ind.ema(closes, 20), ind.ema(closes, 50)
    m_line, m_sig, m_hist = ind.macd(closes)
    mid, up, lo = ind.bollinger(closes)
    a = ind.last(ind.atr(highs, lows, closes))
    close = closes[-1]
    out = {
        "candles": len(closes),
        "interval": interval,
        "close": close,
        "window_change_pct": ind.pct_change(close, closes[0]),
        "high": max(highs), "low": min(lows),
        "sma20": ind.last(ind.sma(closes, 20)), "sma50": ind.last(ind.sma(closes, 50)),
        "sma200": ind.last(ind.sma(closes, 200)),
        "ema20": ind.last(e20), "ema50": ind.last(e50),
        "rsi14": ind.last(ind.rsi(closes)),
        "macd": ind.last(m_line), "macd_signal": ind.last(m_sig), "macd_hist": ind.last(m_hist),
        "bb_upper": ind.last(up), "bb_lower": ind.last(lo),
        "atr14": a, "atr_pct": (a / close * 100) if a and close else None,
        "realized_vol_annual_pct": (lambda v: v * 100 if v is not None else None)(ind.realized_vol(closes, interval)),
        "max_drawdown_pct": ind.max_drawdown(closes) * 100,
        "vwap": ind.vwap(highs, lows, closes, vols),
    }
    tb = c.get("taker_buy_volume") or []
    if sum(vols) and sum(tb):
        out["taker_buy_share_pct"] = sum(tb) / sum(vols) * 100
    bu, bl = out["bb_upper"], out["bb_lower"]
    if bu is not None and bl is not None and bu != bl:
        out["bb_position"] = (close - bl) / (bu - bl)  # 0 = lower band, 1 = upper band
    out["trend"] = trend_label(close, out["ema20"], out["ema50"])
    return out


def trend_label(close, ema20, ema50) -> str:
    if ema20 is None or ema50 is None:
        return "unknown"
    if close > ema20 > ema50:
        return "uptrend"
    if close < ema20 < ema50:
        return "downtrend"
    return "range/mixed"


# ------------------------------------------------------------------ order book
def orderbook_stats(depth, bands_pct=(0.5, 1.0, 2.0)) -> dict:
    bids = [(f(p), f(q)) for p, q, *_ in (depth or {}).get("bids", [])]
    asks = [(f(p), f(q)) for p, q, *_ in (depth or {}).get("asks", [])]
    if not bids or not asks:
        return {}
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = (best_bid + best_ask) / 2
    out = {"best_bid": best_bid, "best_ask": best_ask, "mid": mid,
           "spread_bps": (best_ask - best_bid) / mid * 1e4, "levels": min(len(bids), len(asks))}
    for b in bands_pct:
        lo, hi = mid * (1 - b / 100), mid * (1 + b / 100)
        bid_usd = sum(p * q for p, q in bids if p >= lo)
        ask_usd = sum(p * q for p, q in asks if p <= hi)
        tot = bid_usd + ask_usd
        out[f"bid_depth_{b}pct"] = bid_usd
        out[f"ask_depth_{b}pct"] = ask_usd
        out[f"imbalance_{b}pct"] = (bid_usd - ask_usd) / tot if tot else None  # +1 all bids, -1 all asks
    return out


# ----------------------------------------------------------------- derivatives
def _ratio_series(rows, key="longShortRatio"):
    return [f(r.get(key)) for r in rows or [] if f(r.get(key)) is not None]


def derivatives_stats(premium=None, oi=None, oi_hist=None, global_ls=None, top_ls_pos=None,
                      taker=None, funding_hist=None) -> dict:
    out: dict = {}
    if premium:
        mark, index = f(premium.get("markPrice")), f(premium.get("indexPrice"))
        fr = f(premium.get("lastFundingRate"))
        out.update(mark_price=mark, index_price=index, next_funding_time=premium.get("nextFundingTime"))
        if fr is not None:
            out["funding_rate_pct"] = fr * 100
            out["funding_annualized_pct"] = fr * 3 * 365 * 100  # 8h funding
        if mark and index:
            out["mark_premium_pct"] = (mark / index - 1) * 100
    if oi:
        out["open_interest"] = f(oi.get("openInterest"))
    if oi_hist:
        vals = [f(r.get("sumOpenInterestValue")) for r in oi_hist if f(r.get("sumOpenInterestValue")) is not None]
        if vals:
            out["open_interest_usd"] = vals[-1]
            out["oi_change_pct_window"] = ind.pct_change(vals[-1], vals[0])
            out["oi_window_points"] = len(vals)
    for label, rows in (("global_long_short", global_ls), ("top_trader_long_short_pos", top_ls_pos)):
        s = _ratio_series(rows)
        if s:
            out[label] = s[-1]
            out[f"{label}_change"] = s[-1] - s[0]
    s = _ratio_series(taker, "buySellRatio")
    if s:
        out["taker_buy_sell_ratio"] = s[-1]
        out["taker_buy_sell_avg"] = sum(s) / len(s)
    if funding_hist:
        rates = [f(r.get("fundingRate")) for r in funding_hist if f(r.get("fundingRate")) is not None]
        if rates:
            out["funding_avg_pct"] = sum(rates) / len(rates) * 100
            out["funding_positive_share"] = sum(1 for r in rates if r > 0) / len(rates)
    return out


# ------------------------------------------------------------ tokenized stocks
def tokenized_stock_stats(dynamic) -> dict:
    """Ondo tokenized stock dynamic data -> flat stats.

    Field semantics (binance-tokenized-securities-info skill): stockInfo.volume /
    averageVolume are in SHARES; tokenInfo.volume24h is the US stock volume in USD
    (not on-chain volume); dividendYield / turnoverRate / amplitude are percent values.
    """
    d = dynamic or {}
    t, s, st = d.get("tokenInfo") or {}, d.get("stockInfo") or {}, d.get("statusInfo") or {}
    lim = d.get("limitInfo") or {}
    token_price, mult, stock_price = f(t.get("price")), f(t.get("sharesMultiplier"), 1.0) or 1.0, f(s.get("price"))
    ref = token_price / mult if token_price is not None else None
    px = stock_price or ref
    vol, avg_vol = f(s.get("volume")), f(s.get("averageVolume"))
    eps_ttm = None
    pe = f(s.get("priceToEarnings"))
    if pe and px and pe > 0:
        eps_ttm = px / pe
    out = {
        "symbol": d.get("symbol"), "ticker": d.get("ticker"),
        "token_price": token_price, "shares_multiplier": mult, "reference_price_per_share": ref,
        "token_change_24h_pct": f(t.get("priceChangePct24h")),
        "holders": f(t.get("totalHolders")), "onchain_market_cap": f(t.get("marketCap")),
        "token_fdv": f(t.get("fdv")), "token_circulating_supply": f(t.get("circulatingSupply")),
        "us_stock_price": stock_price,
        "premium_vs_stock_pct": ind.pct_change(ref, stock_price),
        # stock fundamentals / valuation as published by Binance (source: Ondo feed)
        "pe_ttm": pe, "implied_eps_ttm": eps_ttm, "pb": f(s.get("priceToBook")),
        "dividend_yield_pct": f(s.get("dividendYield")), "last_cash_dividend": f(s.get("lastCashAmount")),
        "high_52w": f(s.get("priceHigh52w")), "low_52w": f(s.get("priceLow52w")),
        "stock_market_cap": f(s.get("marketCap")), "shares_outstanding": f(s.get("sharesOutstanding")),
        "stock_volume_shares": vol, "stock_avg_volume_shares": avg_vol,
        "relative_volume": vol / avg_vol if vol is not None and avg_vol else None,
        "stock_volume_usd": f(t.get("volume24h")) or (vol * px if vol is not None and px else None),
        "turnover_rate_pct": f(s.get("turnoverRate")), "amplitude_pct": f(s.get("amplitude")),
        "market_status": st.get("marketStatus"), "reason": st.get("reasonCode"), "reason_msg": st.get("reasonMsg"),
        "order_max_notional_usd": f(lim.get("maxActiveNotionalValue")),
    }
    if out["dividend_yield_pct"] is None and out["last_cash_dividend"] and px:
        out["last_dividend_yield_pct_single"] = out["last_cash_dividend"] / px * 100
    hi, lo = out["high_52w"], out["low_52w"]
    if hi and lo and px and hi != lo:
        out["pos_in_52w_range"] = (px - lo) / (hi - lo)
        out["pct_below_52w_high"] = (1 - px / hi) * 100
    return out


def company_profile(meta) -> dict:
    """Ondo meta/ai companyInfo + attestation links (relative paths -> absolute)."""
    m = meta or {}
    c = m.get("companyInfo") or {}
    cdn = "https://bin.bnbstatic.com"
    absu = lambda p: (cdn + p if p and p.startswith("/") else p)  # noqa: E731
    return {
        "name": c.get("companyName"), "ceo": c.get("ceo"), "industry": c.get("industry"),
        "homepage": c.get("homepageUrl"), "themes": c.get("conceptsEn") or [],
        "description": c.get("description"),
        "token_name": m.get("name"),
        "attestation_daily": absu(m.get("dailyAttestationReports")),
        "attestation_monthly": absu(m.get("monthlyAttestationReports")),
    }


# --------------------------------------------------------------------- audit
def audit_summary(audit) -> dict:
    a = audit or {}
    if not a.get("hasResult") or not a.get("isSupported"):
        return {"available": False, "note": "Security audit data is not available for this token on this chain."}
    hits = []
    for item in a.get("riskItems") or []:
        for d in item.get("details") or []:
            if d.get("isHit"):
                hits.append({"category": item.get("id"), "title": d.get("title"), "type": d.get("riskType")})
    extra = a.get("extraInfo") or {}
    return {"available": True, "risk_level": a.get("riskLevel"), "risk": a.get("riskLevelEnum"),
            "buy_tax_pct": f(extra.get("buyTax")), "sell_tax_pct": f(extra.get("sellTax")),
            "verified": extra.get("isVerified"), "hits": hits}


# ------------------------------------------------------------- market-wide
def top_movers(tickers, quote="USDT", n=10, min_quote_volume=1_000_000) -> dict:
    rows = []
    for t in tickers or []:
        sym = t.get("symbol", "")
        if not sym.endswith(quote):
            continue
        qv = f(t.get("quoteVolume"), 0.0)
        if qv < min_quote_volume:
            continue
        rows.append({"symbol": sym, "last": f(t.get("lastPrice")), "change_pct": f(t.get("priceChangePercent"), 0.0),
                     "quote_volume": qv, "trades": t.get("count")})
    return {
        "universe": len(rows),
        "gainers": sorted((r for r in rows if r["change_pct"] > 0), key=lambda r: r["change_pct"], reverse=True)[:n],
        "losers": sorted((r for r in rows if r["change_pct"] < 0), key=lambda r: r["change_pct"])[:n],
        "volume": sorted(rows, key=lambda r: r["quote_volume"], reverse=True)[:n],
        "breadth_up_share": (sum(1 for r in rows if r["change_pct"] > 0) / len(rows)) if rows else None,
    }


def funding_extremes(premium_all, n=10, symbols: set | None = None) -> dict:
    rows = []
    for p in premium_all or []:
        if symbols is not None and p.get("symbol") not in symbols:
            continue
        fr = f(p.get("lastFundingRate"))
        if fr is None:
            continue
        rows.append({"symbol": p.get("symbol"), "funding_rate_pct": fr * 100, "mark_price": f(p.get("markPrice"))})
    pos = [r for r in rows if r["funding_rate_pct"] > 0]
    neg = [r for r in rows if r["funding_rate_pct"] < 0]
    return {"most_positive": sorted(pos, key=lambda r: r["funding_rate_pct"], reverse=True)[:n],
            "most_negative": sorted(neg, key=lambda r: r["funding_rate_pct"])[:n]}


def tradfi_perps(exchange_info) -> list[dict]:
    """Stock / ETF / commodity / FX perpetuals from fut.exchange_info."""
    out = []
    for s in (exchange_info or {}).get("symbols", []):
        if s.get("contractType") == "TRADIFI_PERPETUAL":
            out.append({"symbol": s.get("symbol"), "base": s.get("baseAsset"), "status": s.get("status"),
                        "underlying_type": s.get("underlyingType"), "underlying_sub_type": s.get("underlyingSubType"),
                        "onboard_date": s.get("onboardDate")})
    return out
