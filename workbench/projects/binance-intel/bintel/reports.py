"""Markdown rendering for snapshots and the daily report."""

from __future__ import annotations


def fmt(x, nd=2, pct=False, money=False) -> str:
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    if money:
        for unit, div in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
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


def render_snapshot(m: dict) -> str:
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
