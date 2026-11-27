"""Pure-Python technical indicators (no numpy/pandas needed).

All functions take plain lists of floats and return lists aligned to the input
(``None`` where there is not enough history yet) unless noted.
"""

from __future__ import annotations

import math

INTERVAL_SECONDS = {
    "1s": 1, "1m": 60, "1min": 60, "3m": 180, "3min": 180, "5m": 300, "5min": 300, "15m": 900, "15min": 900,
    "30m": 1800, "30min": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "8h": 28800, "12h": 43200,
    "1d": 86400, "3d": 259200, "1w": 604800, "1M": 2592000,
}


def sma(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = []
    run = 0.0
    for i, v in enumerate(values):
        run += v
        if i >= n:
            run -= values[i - n]
        out.append(run / n if i >= n - 1 else None)
    return out


def ema(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = []
    k = 2 / (n + 1)
    prev = None
    for i, v in enumerate(values):
        if i < n - 1:
            out.append(None)
            continue
        if prev is None:
            prev = sum(values[i - n + 1:i + 1]) / n  # seed with SMA
        else:
            prev = v * k + prev * (1 - k)
        out.append(prev)
    return out


def rsi(closes: list[float], n: int = 14) -> list[float | None]:
    """Wilder's RSI."""
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_g, avg_l = gains / n, losses / n

    def _val(g, l):
        if l == 0:
            return 100.0 if g > 0 else 50.0
        return 100 - 100 / (1 + g / l)

    out[n] = _val(avg_g, avg_l)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_g = (avg_g * (n - 1) + max(d, 0.0)) / n
        avg_l = (avg_l * (n - 1) + max(-d, 0.0)) / n
        out[i] = _val(avg_g, avg_l)
    return out


def macd(closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9):
    """Returns (macd_line, signal_line, histogram) lists."""
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [f - s if f is not None and s is not None else None for f, s in zip(ef, es)]
    first = next((i for i, v in enumerate(line) if v is not None), None)
    sig: list[float | None] = [None] * len(closes)
    if first is not None:
        tail = ema([v for v in line[first:]], signal)  # type: ignore[arg-type]
        sig[first:] = tail
    hist = [m - s if m is not None and s is not None else None for m, s in zip(line, sig)]
    return line, sig, hist


def bollinger(closes: list[float], n: int = 20, k: float = 2.0):
    """Returns (middle, upper, lower) lists."""
    mid = sma(closes, n)
    up: list[float | None] = []
    lo: list[float | None] = []
    for i, m in enumerate(mid):
        if m is None:
            up.append(None)
            lo.append(None)
            continue
        window = closes[i - n + 1:i + 1]
        sd = math.sqrt(sum((x - m) ** 2 for x in window) / n)
        up.append(m + k * sd)
        lo.append(m - k * sd)
    return mid, up, lo


def atr(highs: list[float], lows: list[float], closes: list[float], n: int = 14) -> list[float | None]:
    trs = []
    for i in range(len(closes)):
        if i == 0:
            trs.append(highs[0] - lows[0])
        else:
            trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    out: list[float | None] = [None] * len(closes)
    if len(trs) < n:
        return out
    prev = sum(trs[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(trs)):
        prev = (prev * (n - 1) + trs[i]) / n
        out[i] = prev
    return out


def vwap(highs, lows, closes, volumes) -> float | None:
    tot_v = sum(volumes)
    if not tot_v:
        return None
    return sum((h + l + c) / 3 * v for h, l, c, v in zip(highs, lows, closes, volumes)) / tot_v


def log_returns(closes: list[float]) -> list[float]:
    return [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]


def realized_vol(closes: list[float], interval: str) -> float | None:
    """Annualized realized volatility (fraction, e.g. 0.65 = 65%)."""
    r = log_returns(closes)
    if len(r) < 2:
        return None
    mean = sum(r) / len(r)
    var = sum((x - mean) ** 2 for x in r) / (len(r) - 1)
    per_year = 365 * 86400 / INTERVAL_SECONDS.get(interval, 3600)
    return math.sqrt(var) * math.sqrt(per_year)


def max_drawdown(closes: list[float]) -> float:
    """Most negative peak-to-trough move as a fraction (e.g. -0.23)."""
    peak, mdd = -math.inf, 0.0
    for c in closes:
        peak = max(peak, c)
        if peak > 0:
            mdd = min(mdd, c / peak - 1)
    return mdd


def last(values):
    for v in reversed(values):
        if v is not None:
            return v
    return None


def pct_change(new, old):
    if new is None or old in (None, 0):
        return None
    return (new / old - 1) * 100
