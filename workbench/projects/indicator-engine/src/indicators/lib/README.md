# lib/ — shared numeric primitives (CP-5)

Formulas here are the published definitions, written once and tested once:

| Primitive | Definition used | Why it is shared |
|---|---|---|
| `sma(values, n)` | arithmetic mean of the last `n` | basis for Bollinger, Keltner, SMA |
| `ema(values, n)` | `α = 2/(n+1)`, recursive | MACD, EMA overlay |
| `rma(values, n)` | Wilder: `α = 1/n`, recursive | RSI, ATR, ADX |
| `stdev(values, n)` | population stdev of the window | Bollinger |
| `trueRange(bar, prev)` | `max(h−l, |h−pc|, |l−pc|)` | ATR, Supertrend |
| `cumulative(pairs)` | running weighted sum | VWAP |

Each one has its own test file under `tests/lib/` proving the seed value, the
steady-state recursion and the null/warm-up prefix. The parity harness never tests
these directly — it tests indicators — so a primitive bug shows up as an indicator
failure and is traced back here.
