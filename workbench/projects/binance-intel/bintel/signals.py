"""Transparent rule-based signal scoring (the 'signal generation' workflow).

Every point added or removed comes with a plain-English reason, so you can see
exactly why a label was produced. This is a research aid, not trading advice.
"""

from __future__ import annotations


def score(tech: dict | None, deriv: dict | None = None, book: dict | None = None) -> dict:
    tech, deriv, book = tech or {}, deriv or {}, book or {}
    pts, reasons = 0, []

    def add(n, why):
        nonlocal pts
        pts += n
        reasons.append(f"{'+' if n > 0 else ''}{n} {why}")

    trend = tech.get("trend")
    if trend == "uptrend":
        add(2, "price > EMA20 > EMA50 (uptrend)")
    elif trend == "downtrend":
        add(-2, "price < EMA20 < EMA50 (downtrend)")

    r = tech.get("rsi14")
    if r is not None:
        if r >= 75:
            add(-1, f"RSI {r:.0f} overbought")
        elif r <= 25:
            add(1, f"RSI {r:.0f} oversold (mean-reversion bounce risk)")
        elif 50 < r < 70:
            add(1, f"RSI {r:.0f} bullish momentum")
        elif 30 < r < 50:
            add(-1, f"RSI {r:.0f} bearish momentum")

    h = tech.get("macd_hist")
    if h is not None:
        add(1 if h > 0 else -1, f"MACD histogram {'positive' if h > 0 else 'negative'}")

    fr = deriv.get("funding_rate_pct")
    if fr is not None:
        if fr > 0.05:
            add(-1, f"funding {fr:.3f}%/8h - longs crowded")
        elif fr < -0.03:
            add(1, f"funding {fr:.3f}%/8h - shorts crowded (squeeze fuel)")

    oi = deriv.get("oi_change_pct_window")
    chg = tech.get("window_change_pct")
    if oi is not None and chg is not None:
        if oi > 5 and chg > 0:
            add(1, f"OI +{oi:.1f}% with rising price (new longs)")
        elif oi > 5 and chg < 0:
            add(-1, f"OI +{oi:.1f}% with falling price (new shorts)")
        elif oi < -5:
            reasons.append(f"0 OI {oi:.1f}% - positions closing, move may be exhausting")

    tl = deriv.get("top_trader_long_short_pos")
    if tl is not None:
        if tl > 2.5:
            add(-1, f"top traders L/S {tl:.2f} - very long-heavy")
        elif tl < 0.7:
            add(1, f"top traders L/S {tl:.2f} - short-heavy")

    imb = book.get("imbalance_1.0pct")
    if imb is not None and abs(imb) > 0.25:
        add(1 if imb > 0 else -1, f"order book within 1% is {'bid' if imb > 0 else 'ask'}-heavy ({imb:+.2f})")

    label = ("strong bullish" if pts >= 4 else "bullish" if pts >= 2 else
             "strong bearish" if pts <= -4 else "bearish" if pts <= -2 else "neutral")
    return {"score": pts, "label": label, "reasons": reasons,
            "disclaimer": "Rule-based research signal, not financial advice."}
