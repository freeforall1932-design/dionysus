"""Markdown rendering for snapshots and the daily report."""

from __future__ import annotations


def fmt(x, nd=2, pct=False, money=False) -> str:
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    if money:
        for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
            if abs(x) >= div:
                return f"${x / div:.{nd}f}{unit}"
        return f"${x:,.{nd}f}"
    if pct:
        return f"{x:+.{nd}f}%"
    if abs(x) >= 1000:
        return f"{x:,.{nd}f}"
    if abs(x) < 1:
        return f"{x:.6g}"
    return f"{x:.{nd}f}"


def _signed(x) -> str:
    return "-" if x is None else f"{x:+.2f}"


def _table(rows: list[dict], cols: list[tuple[str, str, dict]]) -> str:
    if not rows:
        return "_no data_\n"
    head = "| " + " | ".join(c[1] for c in cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = "".join("| " + " | ".join(fmt(r.get(c[0]), **c[2]) for c in cols) + " |\n" for r in rows)
    return head + body


def big(x, cur: str | None = "USD", nd=2) -> str:
    """Money in the statement currency: $1.23B for USD, '1.23B TWD' otherwise."""
    if x is None:
        return "-"
    if not cur or cur == "USD":
        return fmt(x, nd, money=True) if abs(x) >= 1000 else f"${x:,.{nd}f}"
    for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(x) >= div:
            return f"{x / div:.{nd}f}{unit} {cur}"
    return f"{x:,.{nd}f} {cur}"


def _num(x, nd=1, suffix="") -> str:
    return "-" if x is None else f"{x:,.{nd}f}{suffix}"


def _fund_line(fu: dict) -> str:
    t, v = fu.get("ttm") or fu.get("last_fiscal_year") or {}, fu.get("valuation") or {}
    basis = "TTM" if fu.get("ttm") else (fu.get("last_fiscal_year") or {}).get("fiscal_year", "FY")
    cur = fu.get("currency")
    return (f"- Fundamentals (SEC EDGAR, {basis} to {fu.get('latest_period_end')}): revenue {big(t.get('revenue'), cur)} "
            f"({fmt(t.get('revenue_growth_pct'), 1, pct=True)} y/y) · net income {big(t.get('net_income'), cur)} · "
            f"EPS {_num(t.get('eps_diluted'), 2)} · FCF {big(t.get('free_cash_flow'), cur)} · "
            f"margins gross/op/net {_num(t.get('gross_margin_pct'))}/{_num(t.get('operating_margin_pct'))}/"
            f"{_num(t.get('net_margin_pct'))}% · ROE {_num(t.get('roe_pct'), 1, '%')} · D/E {_num(t.get('debt_to_equity'), 2)}"
            + (f" · P/E {_num(v.get('pe'))} · P/S {_num(v.get('ps'))} · P/FCF {_num(v.get('p_fcf'))} · "
               f"FCF yield {_num(v.get('fcf_yield_pct'), 2, '%')}" if v else ""))


ANNUAL_COLS = [("fiscal_year", "Year", "s"), ("revenue", "Revenue", "m"), ("revenue_growth_pct", "Rev y/y", "p"),
               ("gross_margin_pct", "Gross %", "n"), ("operating_margin_pct", "Op %", "n"),
               ("net_income", "Net income", "m"), ("net_margin_pct", "Net %", "n"), ("eps_diluted", "EPS (dil.)", "e"),
               ("eps_growth_pct", "EPS y/y", "p"), ("free_cash_flow", "FCF", "m"), ("fcf_margin_pct", "FCF %", "n"),
               ("roe_pct", "ROE %", "n"), ("debt_to_equity", "D/E", "r"), ("share_count_change_pct", "Shares y/y", "p")]
QUARTER_COLS = [("period_end", "Quarter end", "s"), ("revenue", "Revenue", "m"), ("revenue_growth_yoy_pct", "Rev y/y", "p"),
                ("gross_margin_pct", "Gross %", "n"), ("operating_margin_pct", "Op %", "n"),
                ("net_income", "Net income", "m"), ("eps_diluted", "EPS (dil.)", "e"),
                ("eps_growth_yoy_pct", "EPS y/y", "p"), ("free_cash_flow", "FCF", "m")]
BALANCE_ROWS = [("cash", "Cash & equivalents"), ("short_term_investments", "Short-term investments"),
                ("total_debt", "Total debt"), ("net_cash", "Net cash (cash+ST inv. - debt)"),
                ("total_assets", "Total assets"), ("total_liabilities", "Total liabilities"), ("equity", "Shareholders' equity"),
                ("current_ratio", "Current ratio"), ("inventory", "Inventory")]


def _fund_table(rows: list[dict], cols, cur) -> str:
    if not rows:
        return "_no data_\n"
    def cell(r, key, kind):
        x = r.get(key)
        if kind == "s":
            return str(x or "-") + ("*" if r.get("derived_q4") and key == "period_end" else "")
        return {"m": lambda: big(x, cur, 1), "p": lambda: fmt(x, 1, pct=True), "n": lambda: _num(x),
                "e": lambda: _num(x, 2), "r": lambda: _num(x, 2)}[kind]()
    head = "| " + " | ".join(c[1] for c in cols) + " |\n|" + "---|" * len(cols) + "\n"
    return head + "".join("| " + " | ".join(cell(r, k, kind) for k, _, kind in cols) + " |\n" for r in rows)


def render_fundamentals(m: dict) -> str:
    cur = m.get("currency")
    f = m.get("filings") or {}
    co = f.get("company") or {}
    out = [f"### {m.get('entity')} ({m.get('ticker')}) — financials", "",
           f"Source: SEC EDGAR XBRL (CIK {m.get('cik')}) · currency {cur} · latest period {m.get('latest_period_end')}"
           + (f" · {co.get('sicDescription')}" if co.get("sicDescription") else "")
           + (f" · FY ends {co['fiscalYearEnd'][:2]}/{co['fiscalYearEnd'][2:]}" if co.get("fiscalYearEnd") else ""), ""]
    v = m.get("valuation") or {}
    if v.get("market_cap"):
        out += [f"**Valuation** at {fmt(v.get('price'))} ({v.get('price_source') or 'given price'}, {v.get('basis')}): "
                f"market cap {big(v.get('market_cap'))} · EV {big(v.get('enterprise_value'))} · P/E {_num(v.get('pe'))} · "
                f"P/S {_num(v.get('ps'))} · P/B {_num(v.get('pb'))} · P/FCF {_num(v.get('p_fcf'))} · "
                f"EV/Sales {_num(v.get('ev_sales'))} · EV/EBIT {_num(v.get('ev_ebit'))} · "
                f"earnings yield {_num(v.get('earnings_yield_pct'), 2, '%')} · FCF yield {_num(v.get('fcf_yield_pct'), 2, '%')} · "
                f"dividend yield {_num(v.get('dividend_yield_pct'), 2, '%')} · buyback yield {_num(v.get('buyback_yield_pct'), 2, '%')}", ""]
    elif v.get("note"):
        out += [f"_Valuation: {v['note']}_", ""]
    else:
        out += ["_Valuation: no price (pass --price, or the ticker has no Binance TradFi perp)._", ""]
    t = m.get("ttm")
    if t:
        out += [f"**TTM** (4 quarters to {t['period_end']}): revenue {big(t.get('revenue'), cur)} "
                f"({fmt(t.get('revenue_growth_pct'), 1, pct=True)}) · gross margin {_num(t.get('gross_margin_pct'), 1, '%')} · "
                f"operating margin {_num(t.get('operating_margin_pct'), 1, '%')} · net income {big(t.get('net_income'), cur)} · "
                f"EPS {_num(t.get('eps_diluted'), 2)} ({fmt(t.get('eps_growth_pct'), 1, pct=True)}) · "
                f"FCF {big(t.get('free_cash_flow'), cur)} · ROE {_num(t.get('roe_pct'), 1, '%')} · "
                f"R&D {_num(t.get('rnd_pct_revenue'), 1, '%')} / SBC {_num(t.get('sbc_pct_revenue'), 1, '%')} of revenue", ""]
    if m.get("revenue_cagr_pct") is not None:
        out += [f"Revenue CAGR over {m['revenue_cagr_years']} years: {m['revenue_cagr_pct']:.1f}%/yr", ""]
    out += ["**Annual**", "", _fund_table(m.get("annual") or [], ANNUAL_COLS, cur),
            "**Quarterly**", "", _fund_table(m.get("quarterly") or [], QUARTER_COLS, cur)]
    if any(r.get("derived_q4") for r in m.get("quarterly") or []):
        out.append("\\* fiscal Q4 derived as full year minus Q1-Q3 (10-Ks report the year only); EPS there is approximate.\n")
    last = (m.get("quarterly") or m.get("annual") or [{}])[-1]
    out += [f"**Balance sheet** ({last.get('period_end')})", "", "| Item | Value |", "|---|---|"]
    for key, label in BALANCE_ROWS:
        x = last.get(key)
        if x is not None:
            out.append(f"| {label} | {_num(x, 2) if key == 'current_ratio' else big(x, cur)} |")
    if m.get("shares_outstanding"):
        out.append(f"| Shares outstanding ({m.get('shares_outstanding_date')}) | {m['shares_outstanding'] / 1e6:,.1f}M |")
    out.append("")
    if f.get("recent"):
        out += ["**Recent filings**", ""] + [f"- {r['filed']} {r['form']}" + (f" (period {r['period']})" if r.get("period") else "")
                                             + (" — earnings release" if r in f.get("earnings_releases", []) else "")
                                             + f": {r['url']}" for r in f["recent"][:8]] + [""]
    if m.get("concepts_missing"):
        out.append(f"_Not reported under standard tags: {', '.join(m['concepts_missing'])}._\n")
    return "\n".join(out)


def render_snapshot(m: dict) -> str:
    if m.get("kind") == "fundamentals":
        return render_fundamentals(m)
    title = m.get("symbol") or m.get("ticker") or m.get("keyword")
    lines = [f"### {title} ({m.get('kind')})", ""]
    lines.append(f"Price **{fmt(m.get('price'))}**  ·  24h {fmt(m.get('change_24h_pct'), pct=True)}"
                 + (f"  ·  24h volume {fmt(m.get('quote_volume_24h'), money=True)}" if m.get("quote_volume_24h") else ""))
    t = m.get("technicals") or {}
    if t.get("candles", 0) >= 2:
        lines.append(f"- Trend ({t.get('interval')}, {t.get('candles')} candles): **{t.get('trend')}** · "
                     f"RSI14 {fmt(t.get('rsi14'), 1)} · MACD hist {fmt(t.get('macd_hist'), 4)} · "
                     f"ATR {fmt(t.get('atr_pct'), 2)}% · realized vol {fmt(t.get('realized_vol_annual_pct'), 0)}%/yr · "
                     f"max DD {fmt(t.get('max_drawdown_pct'), 1)}%")
    d = m.get("derivatives") or {}
    if d:
        lines.append(f"- Futures: funding {fmt(d.get('funding_rate_pct'), 4)}%/8h "
                     f"({fmt(d.get('funding_annualized_pct'), 1)}%/yr) · OI {fmt(d.get('open_interest_usd'), money=True)} "
                     f"({fmt(d.get('oi_change_pct_window'), pct=True)}) · L/S all {fmt(d.get('global_long_short'))} · "
                     f"top-trader L/S {fmt(d.get('top_trader_long_short_pos'))} · taker B/S {fmt(d.get('taker_buy_sell_ratio'))}")
    b = m.get("orderbook") or {}
    if b:
        lines.append(f"- Order book: spread {fmt(b.get('spread_bps'), 2)} bps · ±1% depth bid "
                     f"{fmt(b.get('bid_depth_1.0pct'), money=True)} / ask {fmt(b.get('ask_depth_1.0pct'), money=True)} "
                     f"· imbalance {_signed(b.get('imbalance_1.0pct'))}")
    s = m.get("stock") or {}
    if s:
        lines.append(f"- Stock: US price {fmt(s.get('us_stock_price'))} · token/share {fmt(s.get('reference_price_per_share'))} "
                     f"(premium {fmt(s.get('premium_vs_stock_pct'), pct=True)}) · P/E {fmt(s.get('pe_ttm'))} · "
                     f"div {fmt(s.get('dividend_yield_pct'))}% · 52w {fmt(s.get('low_52w'))}-{fmt(s.get('high_52w'))} · "
                     f"status {s.get('market_status') or '-'} {s.get('reason') or ''}")
        lines.append(f"- Stock fundamentals (Ondo feed): mkt cap {fmt(s.get('stock_market_cap'), money=True)} · "
                     f"P/B {fmt(s.get('pb'))} · EPS(ttm, implied) {fmt(s.get('implied_eps_ttm'))} · "
                     f"last dividend {fmt(s.get('last_cash_dividend'))} · shares out "
                     f"{_num((s.get('shares_outstanding') or 0) / 1e6 or None, 1, 'M')} · volume "
                     f"{_num((s.get('stock_volume_shares') or 0) / 1e6 or None, 2, 'M')} sh "
                     f"(x{_num(s.get('relative_volume'), 2)} avg, {fmt(s.get('stock_volume_usd'), money=True)}) · "
                     f"turnover {fmt(s.get('turnover_rate_pct'))}% · {fmt(s.get('pct_below_52w_high'), 1)}% below 52w high")
    c = m.get("company") or {}
    if c.get("name"):
        lines.append(f"- Company: {c['name']} · {c.get('industry') or '-'} · CEO {c.get('ceo') or '-'}"
                     + (f" · themes: {', '.join(c['themes'][:6])}" if c.get("themes") else "")
                     + (f" · {c['homepage']}" if c.get("homepage") else ""))
    if m.get("fundamentals"):
        lines.append(_fund_line(m["fundamentals"]))
    a = m.get("audit")
    if a:
        lines.append(f"- Audit: {'risk ' + str(a.get('risk')) + ' (' + str(a.get('risk_level')) + ')' if a.get('available') else a.get('note')}"
                     + (f" · tax buy {fmt(a.get('buy_tax_pct'))}% / sell {fmt(a.get('sell_tax_pct'))}%" if a.get("available") else "")
                     + (f" · flags: {', '.join(h['title'] for h in a.get('hits', []))}" if a.get("hits") else ""))
    sig = m.get("signal")
    if sig:
        lines.append(f"- Signal: **{sig['label']}** (score {sig['score']})"
                     + (" — " + "; ".join(sig["reasons"]) if sig["reasons"] else " — not enough data"))
    if m.get("note"):
        lines.append(f"- Note: {m['note']}")
    return "\n".join(lines) + "\n"


def render_overview(o: dict) -> str:
    sp = o.get("spot") or {}
    out = ["## Market overview", ""]
    if sp.get("breadth_up_share") is not None:
        out.append(f"Spot USDT universe: {sp['universe']} liquid pairs, {sp['breadth_up_share'] * 100:.0f}% up in 24h.\n")
    cols = [("symbol", "Symbol", {}), ("last", "Last", {}), ("change_pct", "24h", {"pct": True}),
            ("quote_volume", "Volume", {"money": True})]
    out += ["**Top gainers**", "", _table(sp.get("gainers", []), cols),
            "**Top losers**", "", _table(sp.get("losers", []), cols),
            "**Most traded**", "", _table(sp.get("volume", []), cols)]
    fe = o.get("crypto_funding") or {}
    fcols = [("symbol", "Symbol", {}), ("funding_rate_pct", "Funding %/8h", {"nd": 4}), ("mark_price", "Mark", {})]
    out += ["**Highest funding (crowded longs)**", "", _table(fe.get("most_positive", []), fcols),
            "**Lowest funding (crowded shorts)**", "", _table(fe.get("most_negative", []), fcols)]
    tm = o.get("tradfi_movers") or {}
    out += [f"**TradFi perps (stocks/ETFs/commodities): {o.get('tradfi_perps_count', 0)} listed — biggest movers**", "",
            _table((tm.get("gainers", [])[:5] + tm.get("losers", [])[:5]), cols)]
    ts = o.get("tokenized_stock_market") or {}
    if ts:
        out.append(f"Tokenized-stock market open: {ts.get('openState')} (next open {ts.get('nextOpen')}, "
                   f"next close {ts.get('nextClose')})\n")
    return "\n".join(out)


def render_report(overview: dict | None, snapshots: list[dict], errors: dict, date: str) -> str:
    parts = [f"# Binance daily report — {date}", "",
             "_Generated by bintel from free public Binance endpoints. Research only, not advice._", ""]
    if overview:
        parts.append(render_overview(overview))
    if snapshots:
        parts += ["## Watchlist", ""] + [render_snapshot(s) for s in snapshots]
    if errors:
        parts += ["## Data gaps", ""] + [f"- `{k}`: {v[:160]}" for k, v in errors.items()]
    return "\n".join(parts) + "\n"
